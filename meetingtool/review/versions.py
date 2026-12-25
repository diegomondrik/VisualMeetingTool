"""A report's versions and its sections (WI-3.0.0-6).

The current version is, as always, summary.md and summary.docx in the
meeting's folder. The ones before are copies in its `versions` folder, vN.md
and vN.docx, and versions.json says what each one was. A new version is built
whole apart and then put in place: if anything fails, or the process dies, the
one there stays (settle).
Making it uses no AI.
"""

import contextlib
import dataclasses
import datetime
import hashlib
import json
import os
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

from meetingtool import disk
from meetingtool.projects import store
from meetingtool.review import ReviewError
from meetingtool.summary import writer

DIR = "versions"
RECORD = "versions.json"
SAVING = "saving.json"  # while a version is being put in place
KINDS = ("original", "edit", "review")
BODY_LIMIT = 100_000
_BUILDING = "building-"
_LATE = 120  # seconds after the run ended from which the first version's Word was changed by hand


@dataclasses.dataclass(frozen=True)
class Section:
    index: int
    level: int
    heading: str
    body: str
    first: int  # the body's first line, and the one after its last, in the text's lines
    last: int


def sections(text):
    """The report's sections: each heading and what follows it up to the next one."""
    from meetingtool.report.document import HEADING

    lines, found = text.splitlines(), []
    heads = [(at, HEADING.match(line)) for at, line in enumerate(lines) if HEADING.match(line)]
    for number, (at, match) in enumerate(heads):
        start = at + 1
        end = heads[number + 1][0] if number + 1 < len(heads) else len(lines)
        found.append(Section(number, len(match.group(1)), match.group(2), "\n".join(lines[start:end]).strip("\n"),
                             start, end))
    return found


def with_body(text, section, body):
    """The text with a section's body replaced, and every other line as it was."""
    lines = text.splitlines()
    held = lines[section.first:section.last]
    filled = [at for at, line in enumerate(held) if line.strip()]
    lead, tail = (held[:filled[0]], held[filled[-1] + 1:]) if filled else (held[:1] or [""], held[1:])
    middle = [*lead, *body.strip("\n").split("\n"), *tail] if body.strip() else held[:0] + (tail or [""])
    if section.last < len(lines) and middle[-1].strip():
        middle.append("")  # the next heading keeps its distance
    return "\n".join(lines[:section.first] + middle + lines[section.last:]) + "\n"


def read(folder):
    """The report's text as it is now."""
    try:
        return (Path(folder) / writer.OUTPUT_NAME).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        raise ReviewError("review.no_report") from None


def _digest(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def _original(folder):
    """What the first version is, for a meeting that has only that one."""
    try:
        ended = json.loads((folder / "run.json").read_text(encoding="utf-8"))["finished_utc"]
    except (OSError, ValueError, KeyError, TypeError):
        ended = ""
    return {"n": 1, "kind": "original", "utc": ended if isinstance(ended, str) else "", "sha256": ""}


def _whole(row, number):
    return (isinstance(row, dict) and row.get("n") == number and row.get("kind") in KINDS
            and all(isinstance(row.get(name), str) for name in ("utc", "sha256"))
            and all(type(row.get(name, 0)) is int for name in ("from", "to")))


def listed(folder):
    """The versions, oldest first; the last one is the current. {"n", "kind",
    "utc", "sha256" of its Word, and "from" and "to" for a review}."""
    folder = Path(folder)
    try:
        rows = json.loads((folder / DIR / RECORD).read_text(encoding="utf-8"))["versions"]
        if rows and all(_whole(row, number) for number, row in enumerate(rows, start=1)):
            return rows
    except FileNotFoundError:
        return [_original(folder)]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise ReviewError("review.versions_unreadable", path=str(folder / DIR / RECORD))


def changed_outside(folder, rows):
    """True if the current Word is not the one this program made."""
    from meetingtool.report.document import OUTPUT_NAME

    word, current = Path(folder) / OUTPUT_NAME, rows[-1]
    if current["sha256"]:
        return _digest(word) not in ("", current["sha256"])
    try:
        ended = datetime.datetime.fromisoformat(current["utc"].replace("Z", "+00:00")).timestamp()
        return word.stat().st_mtime > ended + _LATE
    except (OSError, ValueError):
        return False


def word_of(folder, number):
    """The Word of a version, or None."""
    from meetingtool.report.document import OUTPUT_NAME

    rows = listed(folder)
    if type(number) is not int or not 1 <= number <= len(rows):
        return None
    path = Path(folder) / OUTPUT_NAME if number == len(rows) else Path(folder) / DIR / f"v{number}.docx"
    return path if path.is_file() else None


def _bring_images(text, folder, building):
    """The frames `text` names, for the Word: the ones kept in the meeting's
    folder and, for those the person deleted, the copy a Word of the meeting
    has, the current one first."""
    from meetingtool.report import document

    missing = []
    for name in dict.fromkeys(match.group(1) for match in document.FRAME_REF.finditer(text)):
        if (folder / name).is_file():
            shutil.copyfile(folder / name, building / name)
        else:
            missing.append(name)
    words = [folder / document.OUTPUT_NAME,
             *(folder / DIR / f"v{row['n']}.docx" for row in reversed(listed(folder)))] if missing else []
    for word in words:
        held = document.embedded_frames(word) if missing and word.is_file() else {}
        for name in [name for name in missing if name in held]:
            (building / name).write_bytes(held[name])
            missing.remove(name)


def settle(folder):
    """Undo a saving that did not end (a failure, or a process that died): the
    report goes back to the version there was, unless it was written down as
    made. SAVING says what was being put in place. A file somebody changed
    after that stays, and the copy of the version is kept next to it."""
    from meetingtool.report.document import OUTPUT_NAME

    folder = Path(folder)
    kept = folder / DIR
    note = kept / SAVING
    try:
        doing = json.loads(note.read_text(encoding="utf-8"))
        number, made = doing["n"], {name: doing[name] for name in (OUTPUT_NAME, writer.OUTPUT_NAME)}
        image, there_was = doing["image"], doing["there_was"]
    except FileNotFoundError:
        return
    except (OSError, ValueError, KeyError, TypeError):
        raise ReviewError("review.versions_unreadable", path=str(note)) from None
    if number == len(listed(folder)):
        failed = None
        for name, suffix in ((OUTPUT_NAME, "docx"), (writer.OUTPUT_NAME, "md")):
            current, before = folder / name, kept / f"v{number}.{suffix}"
            try:
                now = hashlib.sha256(current.read_bytes()).hexdigest() if current.exists() else ""
                if now == made[name] and before.is_file():
                    disk.replace(before, current)
                elif now == made[name] and suffix == "docx" and there_was is False:
                    current.unlink()
                elif before.is_file() and now == _digest(before):
                    before.unlink()
                elif before.is_file():
                    disk.replace(before, kept / f"v{number}-{_digest(before)[:8]}.{suffix}")
            except OSError as error:  # one that is open does not stop the other
                failed = error
        if failed is not None:
            raise failed
        if isinstance(image, list) and len(image) == 2 and writer.FRAME_REF.fullmatch(f"[{image[0]}]") \
                and _digest(folder / image[0]) == image[1]:
            (folder / image[0]).unlink(missing_ok=True)
    note.unlink(missing_ok=True)


def save(folder, text, kind, *, base, build, image=None, **about):
    """Make `text` the report's new version. `base` is the version the person
    was looking at: ReviewError if it is not the current one any more. `build`
    makes the Word of a folder that holds the text and its frames (what
    document.build_report needs of the meeting already in it); `image` is
    (name, bytes) of a frame that comes in with this version. The caller holds
    the data folder's lock."""
    from meetingtool.report import document

    folder = Path(folder)
    try:
        settle(folder)
    except OSError:
        raise ReviewError("review.close_word") from None
    rows = listed(folder)
    if base != len(rows):
        raise ReviewError("review.another_version")
    kept, number = folder / DIR, len(rows)
    kept.mkdir(exist_ok=True)
    for left in kept.glob(f"{_BUILDING}*"):  # by a process that died
        shutil.rmtree(left, ignore_errors=True)
    building = Path(tempfile.mkdtemp(prefix=_BUILDING, dir=kept))
    word, current = folder / document.OUTPUT_NAME, folder / writer.OUTPUT_NAME
    try:
        disk.write_text(building / writer.OUTPUT_NAME, text)
        if image is not None:
            (building / image[0]).write_bytes(image[1])
        _bring_images(text, folder, building)
        build(building)
        made = building / document.OUTPUT_NAME
        rows = [*rows, {"n": number + 1, "kind": kind, "utc": store._now_utc(), "sha256": _digest(made)} | about]
        disk.write_text(kept / SAVING, json.dumps({
            "n": number, document.OUTPUT_NAME: _digest(made), "there_was": word.is_file(),
            "image": [image[0], _digest(building / image[0])] if image is not None else None,
            writer.OUTPUT_NAME: _digest(building / writer.OUTPUT_NAME)}) + "\n")
        try:
            disk.write_bytes(kept / f"v{number}.md", current.read_bytes())
            if word.is_file():
                disk.write_bytes(kept / f"v{number}.docx", word.read_bytes())
            if image is not None:
                shutil.copyfile(building / image[0], folder / image[0])
            try:
                os.replace(made, word)
            except PermissionError:
                raise ReviewError("review.close_word") from None
            disk.replace(building / writer.OUTPUT_NAME, current)
            disk.write_text(kept / RECORD, json.dumps({"versions": rows}, ensure_ascii=False, indent=2) + "\n")
        except BaseException:
            with contextlib.suppress(OSError, ReviewError):  # what cannot be undone now is when the meeting is next opened
                settle(folder)
            raise
        with contextlib.suppress(OSError):
            (kept / SAVING).unlink()
    finally:
        shutil.rmtree(building, ignore_errors=True)
    return rows


# Every character that some reader takes as the end of a line, and those a Word or a file cannot hold.
_BREAKS = re.compile("\r\n|[\r\x0b\x0c\x1c-\x1e\x85\u2028\u2029]")
_NOT_TEXT = re.compile("[\x00-\x08\x0e-\x1b\x1f\x7f\ud800-\udfff\ufffe\uffff]")


def clean(text):
    """Text from outside with one kind of line end, so that every check sees
    the lines the report will have, and nothing that cannot be saved."""
    return _NOT_TEXT.sub("", _BREAKS.sub("\n", text))


_UNSEEN = "\u034f\u115f\u1160\u3164\uffa0" + "".join(map(chr, range(0xfe00, 0xfe10)))  # no width either


def visible(text):
    """Text without the characters nobody sees (a space of no width between
    two figures makes them look like another one)."""
    return "".join(one for one in text if unicodedata.category(one) != "Cf" and one not in _UNSEEN)


def check_body(body, section, known):
    """What the person wrote for a section, as it is kept, or ReviewError.
    `known` are the frames that may be named."""
    from meetingtool.report import document

    if not isinstance(body, str) or len(body) > BODY_LIMIT:
        raise ReviewError("review.body_too_long", limit=BODY_LIMIT)
    body = clean(body)
    if any(line.lstrip().startswith("#") for line in body.split("\n")):
        raise ReviewError("review.body_heading")
    unknown = [name for name, *_ in document.FRAME_REF.findall(body) if name not in known]
    if unknown or document.FRAME_LIKE.search(document.FRAME_REF.sub("", body)):
        raise ReviewError("review.body_frame")
    return body.strip("\n")
