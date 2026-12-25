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

import contextlib
import dataclasses
import io
import json
import re
import unicodedata
from pathlib import Path

from PIL import Image

from meetingtool import disk, models, spending, texts
from meetingtool.projects import store
from meetingtool.summary import providers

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


# How the AI is paid (WI-3.0.0-2 and -5; meetingtool.models.WAYS): Google's key for the frames and the register and
# the person's ChatGPT for the summary; ChatGPT alone; one Anthropic key; or a key for each task. The list of models
# in use says which of them can be offered.
def payment(data_dir):
    """The way chosen in Settings; keys, as always, until one is."""
    return _payment(_read(data_dir))


def _payment(settings):
    chosen = settings.get("payment")
    return chosen if isinstance(chosen, str) and chosen in providers.CATALOG.ways() else "keys"


def set_payment(data_dir, value):
    if not isinstance(value, str) or value not in providers.CATALOG.ways():
        raise SettingsError("app.settings.unknown_payment", value=str(value)[:40])
    _change(data_dir, lambda settings: settings.update(payment=value))


def _chosen(settings, way, task):
    """What the person chose for a task, or None: with that way of paying, or
    the summary's in a version that kept one for all."""
    kept = settings.get("models")
    kept = kept.get(way) if isinstance(kept, dict) else None
    if isinstance(kept, dict) and task in kept:
        return kept[task]
    return settings.get("summary_model") if task == "summary" else None


def task_model(data_dir, task):
    """The model that does a task: the one chosen in Settings for the way of
    paying in use, or the recommended one if none was chosen or that one
    cannot do it."""
    way = payment(data_dir)
    return providers.CATALOG.choice(way, task, _chosen(_read(data_dir), way, task))


def lost(data_dir):
    """What was chosen and the list in use does not have, so that the person
    has to choose again before a meeting is sent: {"payment": True} for the
    way of paying, or {task: the id chosen}. Taking the recommended ones
    without asking could send the meeting to another company."""
    return _lost(_read(data_dir))


def _lost(settings):
    chosen, catalog = settings.get("payment"), providers.CATALOG
    if isinstance(chosen, str) and chosen in models.WAYS and chosen not in catalog.ways():
        return {"payment": True}
    way, found = _payment(settings), {}
    kept = settings.get("models")
    kept = kept.get(way) if isinstance(kept, dict) else None
    kept = kept if isinstance(kept, dict) else {}
    if way == "keys":  # where an earlier version's choice could be of any company
        kept = {"summary": settings.get("summary_model")} | kept
    for task in models.TASKS:
        model_id = kept.get(task)
        if isinstance(model_id, str) and catalog.successors.get(model_id, model_id) not in catalog.options(way, task):
            found[task] = model_id[:80]
    return found


def check_choices(data_dir):
    """SettingsError if what was chosen is not in the list any more (lost)."""
    found = lost(data_dir)
    if "payment" in found:
        raise SettingsError("app.model.payment_lost")
    if found:
        raise SettingsError("app.model.lost", model=", ".join(sorted(set(found.values()))))


def summary_model(data_dir):
    return task_model(data_dir, "summary")


def _keep_models(settings, way, chosen):
    kept = settings.get("models")
    kept = dict(kept) if isinstance(kept, dict) else {}
    kept[way] = (kept[way] if isinstance(kept.get(way), dict) else {}) | chosen
    settings["models"] = kept


def set_models(data_dir, chosen):
    """Keep the model of each task named in `chosen` ({task: id}), for the
    way of paying in use."""
    catalog, way = providers.CATALOG, payment(data_dir)
    if not isinstance(chosen, dict) or not chosen:
        raise SettingsError("app.settings.unknown_model", value="")
    for task, model_id in chosen.items():
        if task not in models.TASKS or not isinstance(model_id, str) or model_id not in catalog.options(way, task):
            raise SettingsError("app.settings.unknown_model", value=str(model_id)[:80])
    _change(data_dir, lambda settings: _keep_models(settings, way, chosen))


def recommended_models(data_dir):
    """Go back to the recommended models for the way of paying in use."""

    def change(settings):
        way, kept = _payment(settings), settings.get("models")
        kept = {name: value for name, value in kept.items() if name != way} if isinstance(kept, dict) else {}
        old = settings.pop("summary_model", None)
        if isinstance(old, str):  # one for every way, in an earlier version: the others that can use it keep it
            catalog = providers.CATALOG
            for name in catalog.ways():
                if name != way and catalog.successors.get(old, old) in catalog.options(name, "summary"):
                    kept[name] = {"summary": old} | (kept[name] if isinstance(kept.get(name), dict) else {})
        settings["models"] = kept

    _change(data_dir, change)


def find_models(data_dir, read_key, fetcher=models.get, idle=contextlib.nullcontext):
    """Bring the published list of models, and ask the providers whose key is
    saved which ones they have that nobody has reviewed. What each task uses
    does not change: where another model comes to be recommended, the one in
    use is kept as the person's choice. For one the new list no longer has,
    what took its place is shown if it is of the same company; if not, the
    person has to choose (lost). A list without the way of paying in
    use is refused, because another way sends the meetings to other companies.
    What was found is kept to be shown.
    `idle` gives a context in which no meeting is being processed: the list
    changes inside it."""
    caps(data_dir, paying=True)  # settings that cannot be read are not written over: say so before anything
    before = providers.CATALOG
    found, text = models.fetch(before, fetcher)
    news = [{"way": name, "task": task, "id": model_id} for name in found.ways() for task in models.TASKS
            for model_id in found.options(name, task) if found.tested(name, task, model_id)
            if name not in before.ways() or model_id not in before.options(name, task)
            or model_id == found.recommended[name][task] != before.recommended[name][task]]
    untested, asked, failed = [], [], []
    for name, provider in providers.PROVIDERS.items():
        key = read_key() if provider is providers.GEMINI else read_key(provider.key_name)
        if not key:
            continue
        try:
            untested += [{"provider": name, "id": model_id}
                         for model_id in models.unreviewed(found, name, key, fetcher)[:20]]
            asked.append(name)
        except models.CatalogError:
            failed.append(name)

    def change(settings):
        # Read here, and not before the requests: the person may have chosen something while they were made.
        way = _payment(settings)
        if way not in found.ways():
            raise SettingsError("app.model.way_gone")
        old = settings.get("models_found")
        old = old if isinstance(old, dict) else {}

        def earlier(name):  # what an earlier search brought and the person did not take is still new to them
            return [item for item in old[name] if isinstance(item, dict)
                    and all(isinstance(value, str) for value in item.values())] if isinstance(old.get(name), list) else []

        stay, replaced, waiting = {}, [], _lost(settings)
        for task in models.TASKS:
            if task in waiting:
                continue  # the person still has to choose: what is recommended meanwhile is not their choice
            chosen = _chosen(settings, way, task)
            used, now = providers.CATALOG.choice(way, task, chosen), found.choice(way, task, chosen)
            if used == now:
                continue
            if used in found.options(way, task):
                stay[task] = used
                continue
            now = found.choice(way, task, used)
            if found.models[now].provider != providers.CATALOG.models[used].provider:
                stay[task] = used  # another company is the person's to choose (lost)
            else:
                stay[task] = now
                replaced.append({"way": way, "task": task, "id": now, "old": providers.MODELS[used].label})
        if stay:
            _keep_models(settings, way, stay)
        settings["models_found"] = {
            "utc": store._now_utc(), "news": [item for item in earlier("news") if item not in news] + news,
            "replaced": [item for item in earlier("replaced") if (item.get("way"), item.get("task"))
                         not in {(one["way"], one["task"]) for one in replaced}] + replaced,
            "untested": untested, "asked": asked, "failed": failed}
        if text is not None:  # last, and before the settings are written: if it fails, neither changes
            models.keep(data_dir, text)

    with idle():
        if providers.CATALOG is not before:  # another search ended first
            raise SettingsError("app.model.search_again")
        path = Path(data_dir) / models.FETCHED_NAME
        previous = path.read_bytes() if path.is_file() else None
        try:
            _change(data_dir, change)
        except BaseException:  # the list goes back too: a new one without its settings would change models by itself
            if previous is not None:
                disk.write_bytes(path, previous)
            else:
                path.unlink(missing_ok=True)
            raise
        providers.use(found)


def models_found(data_dir):
    """What the last search found, for the screen: {"utc", "news": [(task,
    id)] for the way of paying in use and not in use yet, "replaced": [(task,
    id, the name of the one the list no longer has)], "untested":
    [(provider, id)], "asked", "failed"}, or None if none was made."""
    kept = _read(data_dir).get("models_found")
    if not isinstance(kept, dict):
        return None
    catalog, way = providers.CATALOG, payment(data_dir)

    def rows(name, *fields):
        items = kept.get(name)
        return [tuple(item[field] for field in fields) for item in (items if isinstance(items, list) else ())
                if isinstance(item, dict) and all(isinstance(item.get(field), str) for field in fields)]

    return {"utc": str(kept.get("utc", "")),
            "news": [(task, model_id) for name, task, model_id in rows("news", "way", "task", "id")
                     if name == way and task in models.TASKS and model_id in catalog.options(way, task)
                     and model_id != task_model(data_dir, task)],
            "replaced": [(task, model_id, label[:60]) for name, task, model_id, label
                         in rows("replaced", "way", "task", "id", "old")
                         if name == way and task in models.TASKS and model_id == task_model(data_dir, task)
                         and task not in lost(data_dir)],
            "untested": [(name, model_id) for name, model_id in rows("untested", "provider", "id")
                         if name in providers.PROVIDERS and model_id not in catalog.models],
            **{name: [value for value in kept.get(name, ()) if isinstance(value, str) and value in providers.PROVIDERS]
               if isinstance(kept.get(name), list) else [] for name in ("asked", "failed")}}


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


# What is done with what a new report says it could not know (WI-3.0.0-6): the person is told, or it is looked at.
REVIEW_MODES = ("ask", "auto")


def reviews_mode(data_dir):
    chosen = _read(data_dir).get("reviews")
    return chosen if chosen in REVIEW_MODES else REVIEW_MODES[0]


def set_reviews_mode(data_dir, value):
    if value not in REVIEW_MODES:
        raise SettingsError("app.settings.unknown_reviews", value=str(value)[:40])
    _change(data_dir, lambda settings: settings.update(reviews=value))


PERSON_LIMIT = 60


def person(data_dir):
    """The name of who uses the application, for what they confirm or correct (WI-3.0.0-7); "" if they gave none."""
    name = _read(data_dir).get("person_name")
    return name if isinstance(name, str) else ""


def set_person(data_dir, name):
    if (not isinstance(name, str) or len(" ".join(name.split())) > PERSON_LIMIT
            or any(unicodedata.category(char) in ("Cc", "Cf", "Co", "Cs") for char in " ".join(name.split()))):
        raise SettingsError("app.person.bad_name", limit=PERSON_LIMIT)
    _change(data_dir, lambda settings: settings.update(person_name=" ".join(name.split())))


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
