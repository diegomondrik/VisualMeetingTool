"""The project's requirements document (WI-3.0.0-7): a Word with the company's
template, made on this machine from what the person said of the findings. It
uses no AI. Each one is a new file; the ones before, with whatever was changed
in them in Word, are not touched.
"""

import contextlib
import dataclasses
import datetime
import secrets
import shutil
import tempfile
from pathlib import Path

from meetingtool import disk, texts
from meetingtool.memory import MemoryFailure, records
from meetingtool.projects import store
from meetingtool.summary import qa, writer

FOLDER = "documents"
_BUILDING = "building-"


@dataclasses.dataclass
class Contents:
    """What the document would say today."""
    confirmed: list
    conflicts: list  # [(contradiction, [(value, finding or None if it is commercial)])]
    proposed: list
    questions: list
    pending: int  # not reviewed, so not in it
    against: int  # contradictions between something of the document and something not reviewed
    commercial: int  # reviewed, and left out for being of a commercial topic
    notes: dict  # {finding: [what the person wrote when two data hold, in different cases]}

    @property
    def count(self):
        shown = {one["id"] for _, sides in self.conflicts for _, one in sides if one is not None}
        return len(self.confirmed) + len(self.proposed) + len(self.questions) + len(shown)


def contents(memory, commercial=False):
    """`commercial` is whether the findings of a commercial topic are included."""
    states = memory.states()

    def kept(one):
        return commercial or records.topic_of(one) != records.TOPICS[0]

    def of(state):
        found = [one for one in memory.findings if states[one["id"]] == state and kept(one)]
        return sorted(found, key=lambda one: records.KINDS.index(one["kind"]))  # and in the order they were found

    conflicts, against, notes = [], 0, {}
    for one in memory.open_conflicts():
        both = [(side, memory.finding(side["finding"])) for side in one["sides"]]
        sides = [(records.value_of(side, finding), finding) for side, finding in both]
        if any(states[finding["id"]] == "pending" for _, finding in sides):
            against += any(states[finding["id"]] != "pending" and kept(finding) for _, finding in sides)
        elif any(kept(finding) for _, finding in sides):
            conflicts.append((one, [(value, finding) if kept(finding) else ("", None) for value, finding in sides]))
    for one in memory.conflicts:
        sides = [memory.finding(side["finding"]) for side in one["sides"]]
        if one["state"] == "both" and one["why"] and all(kept(finding) for finding in sides):
            for finding in sides:
                notes.setdefault(finding["id"], []).append(one["why"])
    reviewed = [one for one in memory.findings if states[one["id"]] in ("confirmed", "proposed", "open", "conflict")]
    return Contents(of("confirmed"), conflicts, of("proposed"), of("open"), len(memory.pending()), against,
                    sum(not kept(one) for one in reviewed), notes)


def _flat(text):
    """Text to be read as it is: nothing in it is taken for a mark of the
    report's writing (bold, a frame's name) by document.build_report."""
    text = records.one_line(str(text), 10_000).replace("*", "\u2217").replace("`", "'").replace("__", "_ _")
    return writer.FRAME_LIKE.sub(lambda match: match.group(0)[:-1] + " ", text).replace("[VERIFICAR", "[ VERIFICAR")


def origin(one, language, named=None):
    """Who said it, in which meeting and when; what the person wrote, for one
    added by hand. A meeting that is not in `named`, if it is given, is told
    by its date: its title may say something commercial."""
    source = one["source"]
    if source["type"] != "meeting":
        return source.get("note", "")
    title = source["title"] if named is None or source["meeting"] in named else texts.Message(
        "memory.document.a_meeting", date=source["date"]).text(language)
    return ", ".join(part for part in (one["speaker"], title, qa.minute(one["second"])) if part)


def markdown(found, language, named=None):
    """The document's text, as build_report reads it; `named` as in origin()."""
    def say(key, **params):
        return texts.Message(key, **params).text(language)

    def item(one):
        lines = [f"- {_flat(one['text'])}"]
        if origin(one, language, named):
            lines.append(f"  - {_flat(origin(one, language, named))}")
        lines += [f"  - {_flat(say('memory.document.both', why=why))}" for why in found.notes.get(one["id"], ())]
        return lines

    def chapter(number, key, lines):
        return [f"## {number}. {say(key)}", "", *(lines or [say("memory.document.nothing")]), ""]

    disputed = []
    for conflict, sides in found.conflicts:
        seen = [one for _, one in sides if one is not None]
        # the question may say something of what is left out
        disputed.append(f"- {_flat(conflict['question'] if len(seen) == len(sides) else seen[0]['text'])}")
        for value, one in sides:
            disputed.append(f"  - {say('memory.document.commercial')}" if one is None else
                            f"  - {_flat(value)}: {_flat(origin(one, language, named))}")
    return "\n".join(
        chapter(1, "memory.document.confirmed", [line for one in found.confirmed for line in item(one)])
        + chapter(2, "memory.document.conflicts", disputed)
        + chapter(3, "memory.document.proposed", [line for one in found.proposed for line in item(one)])
        + chapter(4, "memory.document.questions", [line for one in found.questions for line in item(one)]))


def _folder(data_dir, project_id):
    return store._project_dir(data_dir, project_id) / records.DIR / FOLDER


def create(data_dir, project_id, commercial=False):
    """Make the document and return its record."""
    from meetingtool.report import document

    with records.changing(data_dir, project_id) as memory:
        project = store._read_record(store._project_dir(data_dir, project_id) / "project.json", ("id", "name"))
        found = contents(memory, commercial)
        if not found.count:
            raise MemoryFailure("memory.document.empty")
        named = None if commercial else {record["id"] for record in store.list_meetings(data_dir, project_id)
                                         if records.class_of(record) != records.CLASSES[0]}
        language = writer.detect_language(" ".join(one["text"] for one in memory.findings))
        folder, today = _folder(data_dir, project_id), datetime.date.today().isoformat()
        folder.mkdir(parents=True, exist_ok=True)
        for left in folder.glob(f"{_BUILDING}*"):  # by a process that died
            shutil.rmtree(left, ignore_errors=True)
        building = Path(tempfile.mkdtemp(prefix=_BUILDING, dir=folder))
        try:
            disk.write_text(building / document.SUMMARY_NAME, markdown(found, language, named))
            made = document.build_report(
                building, title=texts.Message("memory.document.title").text(language), date=today,
                project_name=project["name"], client=project.get("client") or "", data_dir=data_dir, language=language, origins=True)
            base, number = f"{project_id[:60]}-{today}", 1
            while (folder / (name := f"{base}{f'-{number}' if number > 1 else ''}.docx")).exists():
                number += 1
            disk.replace(made.output, folder / name)
        finally:
            shutil.rmtree(building, ignore_errors=True)
        record = {"id": secrets.token_hex(8), "utc": store._now_utc(), "name": name, "count": found.count}
        memory.documents.append(record)
    return record


def word(data_dir, project_id, identifier):
    """The file of a document made before, or None."""
    with contextlib.suppress(StopIteration):
        name = next(one["name"] for one in records.read(data_dir, project_id).documents if one["id"] == identifier)
        path = _folder(data_dir, project_id) / Path(name).name
        return path if path.suffix == ".docx" and path.is_file() else None
    return None
