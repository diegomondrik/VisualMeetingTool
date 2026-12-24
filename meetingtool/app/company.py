"""The installation's own settings of the application (INGOL D-188, WI17):
the language it speaks, and the company that owns it, with its name and
logo. They are kept in the data folder, next to the company's Word template:
app-settings.json, and the logo as company-logo.png or company-logo.jpg.

A logo is a PNG or a JPG of at most 1 MB, and a real one: the file is decoded,
whatever its name says, and what is kept is the image written again, so that
nothing else the file carried (text appended to it, metadata) is kept or
served. An SVG is refused whatever its name: it can carry a script, which
would run inside the application.
"""

import dataclasses
import io
import json
import re
import unicodedata
from pathlib import Path

from PIL import Image

from meetingtool import disk, spending, texts
from meetingtool.projects import store

SETTINGS_NAME = "app-settings.json"
LOGO_NAMES = {"PNG": "company-logo.png", "JPEG": "company-logo.jpg"}
LOGO_TYPES = {"company-logo.png": "image/png", "company-logo.jpg": "image/jpeg"}
LOGO_SUFFIXES = (".png", ".jpg", ".jpeg")
LOGO_LIMIT = 1024 * 1024
LOGO_SIDE = 4000
NAME_LIMIT = 80


class SettingsError(texts.Failure):
    """A setting that cannot be kept; nothing was changed."""


@dataclasses.dataclass
class Company:
    name: str
    logo: Path | None
    NAME_LIMIT = NAME_LIMIT


def _read(data_dir):
    try:
        with open(Path(data_dir) / SETTINGS_NAME, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _readable(data_dir):
    """False if there are settings and they cannot be read."""
    try:
        return isinstance(json.loads((Path(data_dir) / SETTINGS_NAME).read_text(encoding="utf-8")), dict)
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False


def caps_problem(data_dir):
    """Why nothing is paid until the caps are saved again, or None."""
    try:
        caps(data_dir, paying=True)
    except SettingsError as error:
        return error


def _write(data_dir, settings):
    folder = store.check_data_dir(Path(data_dir))
    disk.write_text(folder / SETTINGS_NAME, json.dumps(settings, ensure_ascii=False, indent=2) + "\n")


def _change(data_dir, change, repair=False):
    """Read the settings, change them and write them back holding the data
    folder's lock, so two changes at once keep both (WI20, R01). Settings
    that cannot be read are written anew only by saving the caps (`repair`):
    any other change would put the owner's caps in the place of the person's
    without a word."""
    folder = store.check_data_dir(Path(data_dir))
    with store.data_lock(folder):
        if not repair:
            caps(folder, paying=True)
        settings = _read(folder)
        change(settings)
        _write(folder, settings)


def language(data_dir, default=texts.DEFAULT_LANGUAGE):
    """The application's language; `default` if none was chosen or the record
    was edited by hand into something else. The installed application's
    default is the language its installer was read in (WI18)."""
    chosen = _read(data_dir).get("language")
    if chosen in texts.LANGUAGES:
        return chosen
    return default if default in texts.LANGUAGES else texts.DEFAULT_LANGUAGE


def set_language(data_dir, code):
    if code not in texts.LANGUAGES:
        raise SettingsError("app.settings.unknown_language", value=code)
    _change(data_dir, lambda settings: settings.update(language=code))


def summary_model(data_dir):
    """The model that writes the summary (WI-2.0.0, amendment 1): the one
    chosen in Settings, or providers.DEFAULT_MODEL if none was chosen or the
    record names a model that is not on the list."""
    from meetingtool.summary import providers
    settings = _read(data_dir)
    chosen = settings.get("summary_model")
    chosen = providers.SUCCESSORS.get(chosen, chosen) if isinstance(chosen, str) else None
    if chosen not in providers.MODELS:
        return providers.DEFAULT_MODEL
    if payment(data_dir) != "keys" and providers.MODELS[chosen].provider is not providers.OPENAI:
        return providers.DEFAULT_MODEL  # the subscription only writes with OpenAI's
    return chosen


def set_summary_model(data_dir, model_id):
    from meetingtool.summary import providers
    if not isinstance(model_id, str) or model_id not in providers.MODELS:
        raise SettingsError("app.settings.unknown_model", value=str(model_id)[:80])
    _change(data_dir, lambda settings: settings.update(summary_model=model_id))


# How the AI is paid (WI-3.0.0-2): Google's key for the frames and the register and the person's ChatGPT for the
# summary; keys alone, as before; or ChatGPT alone.
PAYMENTS = ("combined", "keys", "chatgpt")


def payment(data_dir):
    """The way chosen in Settings; keys alone, as always, until one is."""
    chosen = _read(data_dir).get("payment")
    return chosen if isinstance(chosen, str) and chosen in PAYMENTS else "keys"


def set_payment(data_dir, value):
    if not isinstance(value, str) or value not in PAYMENTS:
        raise SettingsError("app.settings.unknown_payment", value=str(value)[:40])
    _change(data_dir, lambda settings: settings.update(payment=value))


def caps(data_dir, paying=False):
    """The spending caps of Settings (WI-3.0.0-4); the owner's until others
    are kept, and in the place of each one that is not valid. `paying`, for
    what is about to spend, raises when the settings cannot be read: the caps
    kept there may be lower than the owner's."""
    if paying and not _readable(data_dir):
        raise SettingsError("app.caps.unreadable", path=str(Path(data_dir) / SETTINGS_NAME))
    kept = _read(data_dir).get("caps")
    found = dict(spending.CAPS)
    for name in found if isinstance(kept, dict) else ():
        try:
            found |= {name: spending.check_caps(spending.CAPS | {name: kept.get(name)})[name]}
        except spending.SpendingError:
            pass
    return found


def set_caps(data_dir, values):
    kept = spending.check_caps(values)
    _change(data_dir, lambda settings: settings.update(caps=kept), repair=True)


def training_off(data_dir):
    """True if the person said that OpenAI does not train on what their
    account sends (a personal plan does unless it is turned off, and no
    program can see it)."""
    return _read(data_dir).get("chatgpt_training_off") is True


def set_training_off(data_dir, value):
    _change(data_dir, lambda settings: settings.update(chatgpt_training_off=value == "yes"))


def logo_path(data_dir):
    for name in LOGO_NAMES.values():
        path = Path(data_dir) / name
        if path.is_file():
            return path
    return None


def company(data_dir):
    name = _read(data_dir).get("company_name")
    return Company(name if isinstance(name, str) else "", logo_path(data_dir))


def check_name(name):
    """The company's name as it is kept: its spaces collapsed; SettingsError
    for one that is not text, too long, or holds characters that cannot be
    shown (control characters)."""
    if not isinstance(name, str):
        raise SettingsError("app.company.name_not_text")
    name = " ".join(name.split())
    if len(name) > NAME_LIMIT:
        raise SettingsError("app.company.name_too_long", limit=NAME_LIMIT)
    if any(unicodedata.category(char) in ("Cc", "Cf", "Co", "Cs") for char in name):
        raise SettingsError("app.company.name_unprintable")
    return name


def set_company_name(data_dir, name):
    """Keep the company's name; an empty one removes it."""
    name = check_name(name)

    def change(settings):
        if name:
            settings["company_name"] = name
        else:
            settings.pop("company_name", None)

    _change(data_dir, change)
    return name


def _looks_like_svg(data):
    head = data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return head.startswith(b"<?xml") or head.startswith(b"<svg") or b"<svg" in head


def check_logo(data, name=""):
    """(file name to keep it as, the image written again) for a logo, or
    SettingsError saying why it cannot be one."""
    suffix = Path(name).suffix.lower()
    if suffix == ".svg" or _looks_like_svg(data):
        raise SettingsError("app.logo.svg")
    if suffix not in LOGO_SUFFIXES:
        raise SettingsError("app.logo.kind")
    if len(data) > LOGO_LIMIT:
        raise SettingsError("app.logo.too_big")
    try:
        with Image.open(io.BytesIO(data)) as image:
            kind = image.format
            if kind not in LOGO_NAMES:
                raise SettingsError("app.logo.kind")
            if max(image.size) > LOGO_SIDE or min(image.size) < 1:
                raise SettingsError("app.logo.too_many_pixels", limit=LOGO_SIDE)
            image.verify()  # the structure and, in a PNG, every chunk's checksum
        with Image.open(io.BytesIO(data)) as image:
            image.load()  # every pixel: a cut image fails here
            out = io.BytesIO()
            # Only the pixels travel: no colour profile, text or metadata of the file (review P2-4).
            transparency = image.info.get("transparency")
            image.info.clear()
            if transparency is not None:
                image.info["transparency"] = transparency
            if kind == "PNG":
                image.save(out, "PNG", icc_profile=None)
            else:
                (image if image.mode in ("RGB", "L", "CMYK") else image.convert("RGB")).save(
                    out, "JPEG", quality=92, icc_profile=None)
    except SettingsError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        said = re.sub(r"\s*<[^<>]* object at 0x[0-9A-Fa-f]+>", "", str(error))  # no memory address (review P3)
        raise SettingsError("app.logo.not_image", detail=texts.External(said)) from None
    return LOGO_NAMES[kind], out.getvalue()


def set_logo(data_dir, data, name=""):
    target_name, clean = check_logo(data, name)
    folder = store.check_data_dir(Path(data_dir))
    with store.data_lock(folder):
        disk.write_bytes(folder / target_name, clean)
        for other in LOGO_NAMES.values():
            if other != target_name:
                (folder / other).unlink(missing_ok=True)
    return folder / target_name


def remove_logo(data_dir):
    """Remove the logo; True if there was one."""
    removed = False
    with store.data_lock(store.check_data_dir(Path(data_dir))):
        for name in LOGO_NAMES.values():
            path = Path(data_dir) / name
            if path.is_file():
                path.unlink()
                removed = True
    return removed
