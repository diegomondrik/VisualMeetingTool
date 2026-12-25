"""The findings of a project, and the contradictions among them (WI-3.0.0-7).

They are one file, <data>/<project>/memory/findings.json, written whole
holding the data folder's lock. What the person said of a finding is kept with
who said it and when, and nothing is deleted: a discarded one, or one that a
contradiction left without effect, stays with its state.

A finding's state is what was said of it ("state") and what the
contradictions it is in say (Memory.state): a contradiction that is open again
gives both back the state they had. Where it comes from is its "source": a
meeting, or a person who wrote it.
"""

import contextlib
import dataclasses
import difflib
import json
import re
import secrets
from pathlib import Path

from meetingtool import disk
from meetingtool.memory import MemoryFailure
from meetingtool.projects import store
from meetingtool.review import search, versions
from meetingtool.summary import qa, writer

DIR = "memory"
NAME = "findings.json"
SCHEMA_VERSION = 1
KINDS = ("requirement", "rule", "fact", "question")
# What a person may say of a finding, by its kind; "pending" is what nobody said anything of.
CHOICES = {kind: ("confirmed", "proposed", "discarded") for kind in KINDS} | {
    "question": ("open", "answered", "discarded")}
STATES = ("pending", "confirmed", "proposed", "open", "answered", "discarded")
ENDED = ("answered", "discarded", "replaced")  # no longer of the project; shown only when asked for
OUTCOMES = ("open", "one", "both", "not")
CLASSES = ("commercial", "consulting")
COMMERCIAL_TYPES = ("presale", "negotiation")
TEXT_CHARS = 500
WHY_CHARS = 500
SOURCE_CHARS = 200
KNOWN_CHARS = 15_000  # of what is confirmed, in the project's knowledge
_ID = re.compile(r"[0-9a-f]{16}")


# ── Reading and writing ───────────────────────────────────────────────────────

@dataclasses.dataclass
class Memory:
    findings: list
    conflicts: list
    searches: list
    documents: list

    def finding(self, identifier):
        return next((one for one in self.findings if one["id"] == identifier), None)

    def conflict(self, identifier):
        return next((one for one in self.conflicts if one["id"] == identifier), None)

    def _held(self):
        """(the findings a contradiction left without effect, those that hold because of one)"""
        won = {one["winner"] for one in self.conflicts if one["state"] == "one"}
        lost = {side["finding"] for one in self.conflicts if one["state"] == "one" for side in one["sides"]
                if side["finding"] != one["winner"]}
        return lost, won - lost

    def states(self):
        """{id: the state each finding shows}: STATES, "replaced" or "conflict"."""
        lost, won = self._held()
        found = {}
        for one in self.findings:
            state = one["state"]
            if state != "discarded" and one["id"] in lost:
                state = "replaced"
            elif state != "discarded" and one["id"] in won:
                state = "confirmed"
            found[one["id"]] = state
        reviewed = {name for name, state in found.items() if state in ("confirmed", "proposed")}
        for one in self.conflicts:
            sides = {side["finding"] for side in one["sides"]}
            if one["state"] == "open" and sides <= reviewed:
                found |= dict.fromkeys(sides, "conflict")
        return found

    def decided_by(self, identifier):
        """The contradiction that says the state of a finding, or None."""
        return next((one for one in self.conflicts if one["state"] == "one"
                     and identifier in [side["finding"] for side in one["sides"]]), None)

    def open_conflicts(self):
        """The contradictions the person has not settled, with both data still standing."""
        states = self.states()
        return [one for one in self.conflicts if one["state"] == "open"
                and all(states[side["finding"]] not in ENDED for side in one["sides"])]

    def settled(self):
        return [one for one in self.conflicts if one["state"] != "open"]

    def live(self):
        """The findings that are still of the project, in the order they were said."""
        states = self.states()
        return [one for one in self.findings if states[one["id"]] not in ENDED]

    def of_meeting(self, meeting_id):
        return [one for one in self.findings if one["source"].get("meeting") == meeting_id]

    def pending(self, meeting_id=None):
        states = self.states()
        return [one for one in self.findings if states[one["id"]] == "pending"
                and meeting_id in (None, one["source"].get("meeting"))]

    def searched(self, meeting_id):
        """The last search of a meeting that ended, or None."""
        return next((one for one in reversed(self.searches) if one["meeting"] == meeting_id and one["done"]), None)


def _path(data_dir, project_id):
    return store._project_dir(data_dir, project_id) / DIR / NAME


def _texts(row, *names):
    return all(isinstance(row[name], str) for name in names)


def _whole_finding(row):
    source = row["source"]
    said = source["type"] != "meeting" or (
        _texts(source, "meeting", "title", "date") and _texts(row, "speaker", "quote", "line", "frame")
        and type(row["second"]) is int and row["second"] >= 0
        and (row["reply"] is None or _texts(row["reply"], "speaker", "quote") and type(row["reply"]["second"]) is int))
    changed = row.get("changed")
    return (_texts(row, "id", "text", "utc") and _ID.fullmatch(row["id"]) and row["kind"] in KINDS and row["state"] in STATES
            and isinstance(source["type"], str) and isinstance(source.get("note", ""), str) and said
            and all(isinstance(one, str) for one in row.get("unquoted", []))
            and (changed is None or _texts(changed, "now")) and _history(row))


def _history(row):
    return all(_texts(one, "utc", "by", "did", "to", "why") for one in row["history"])


def _whole_conflict(row, known):
    sides = [side["finding"] for side in row["sides"]]
    return (_texts(row, "id", "question", "winner", "why", "by", "utc") and _ID.fullmatch(row["id"])
            and row["state"] in OUTCOMES and len(sides) == 2 and len(set(sides)) == 2 and set(sides) <= known
            and (row["state"] != "one" or row["winner"] in sides) and all(_texts(side, "value") for side in row["sides"])
            and _history(row))


def _whole(record):
    known = {row["id"] for row in record["findings"]}
    return (record["schema_version"] == SCHEMA_VERSION and len(known) == len(record["findings"])
            and all(_whole_finding(row) for row in record["findings"])
            and all(_whole_conflict(row, known) for row in record["conflicts"])
            and all(_texts(row, "id", "meeting", "utc", "label") and type(row["done"]) is bool
                    and all(type(row[name]) is int for name in ("found", "left_out", "uncompared"))
                    for row in record["searches"])
            and all(_texts(row, "id", "utc", "name") and type(row["count"]) is int for row in record["documents"]))


def read(data_dir, project_id):
    """The project's memory; MemoryFailure if there is one that cannot be
    read: it is never taken for an empty one, which would be written over it."""
    path = _path(data_dir, project_id)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if _whole(record):
            return Memory(record["findings"], record["conflicts"], record["searches"], record["documents"])
    except FileNotFoundError:
        return Memory([], [], [], [])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise MemoryFailure("memory.unreadable", path=str(path))


@contextlib.contextmanager
def changing(data_dir, project_id):
    """The memory to be changed: it is written back whole when the block
    ends, with what the next summary reads of it, and not at all if it fails."""
    with store.data_lock(data_dir):
        memory = read(data_dir, project_id)
        yield memory
        disk.write_text(_path(data_dir, project_id), json.dumps(
            {"schema_version": SCHEMA_VERSION} | dataclasses.asdict(memory), ensure_ascii=False, indent=1) + "\n")
        store.rebuild_knowledge(data_dir, project_id)


def confirmed_lines(data_dir, project_id):
    """What the person confirmed, a line each, for the project's knowledge;
    [] if it cannot be read: a damaged memory does not stop a meeting."""
    try:
        memory = read(data_dir, project_id)
    except MemoryFailure:
        return []
    states, lines, size = memory.states(), [], 0
    for one in reversed(memory.findings):
        if states[one["id"]] == "confirmed":
            source = one["source"]
            where = ", ".join(part for part in (one.get("speaker"), source.get("title"), source.get("date")) if part)
            lines.append(f"{one['text']}{f' ({where})' if where else ''}")
            size += len(lines[-1])
            if size > KNOWN_CHARS:  # the newest ones; every summary of the project reads this
                break
    return lines[::-1]


# ── Texts ─────────────────────────────────────────────────────────────────────

def one_line(text, limit):
    """Text from outside on one line, without what cannot be seen or saved."""
    return " ".join(versions.visible(versions.clean(text)).split())[:limit].strip() if isinstance(text, str) else ""


def _wanted(value, options):
    if value not in options:
        raise MemoryFailure("memory.unknown_choice", value=str(value)[:40])
    return value


def _text(value):
    if isinstance(value, str) and len(" ".join(value.split())) > TEXT_CHARS:
        raise MemoryFailure("memory.text_too_long", limit=TEXT_CHARS)
    found = one_line(value, TEXT_CHARS)
    if not re.search(r"\w", found):
        raise MemoryFailure("memory.needs_text")
    return found


def same(text):
    """A text as it is compared with another: its words, without marks."""
    return " ".join(qa.plain_words(text))


def holds(value, text):
    """True if the words of a datum are in a text, together."""
    wanted = same(value)
    return bool(wanted) and f" {wanted} " in f" {same(text)} "


# ── What a search found ───────────────────────────────────────────────────────

def add_search(data_dir, project_id, meeting, found, *, label, cost_usd, unknown_usd, subscription):
    """Keep what a model found in a meeting (finding.Found; None for a search
    that failed after paying), to be reviewed by the person."""
    search_id, utc = secrets.token_hex(8), store._now_utc()
    with changing(data_dir, project_id) as memory:
        if found is not None:
            if memory.searched(meeting["id"]):
                raise MemoryFailure("memory.already_searched")
            named = {}
            for item in found.findings:
                record = {"id": secrets.token_hex(8), "utc": utc, "state": "pending", "history": [], "by": label,
                          "source": {"type": "meeting", "meeting": meeting["id"], "title": meeting["title"],
                                     "date": meeting["date"]}} | item
                named[id(item)] = record["id"]
                memory.findings.append(record)
            for item, known, question, here, there in found.conflicts:
                if memory.finding(known) is not None:
                    memory.conflicts.append({
                        "id": secrets.token_hex(8), "utc": utc, "question": question, "state": "open", "winner": "",
                        "why": "", "by": "", "history": [], "sides": [
                            {"finding": known, "value": there}, {"finding": named[id(item)], "value": here}]})
        memory.searches.append({
            "id": search_id, "meeting": meeting["id"], "utc": utc, "label": label, "done": found is not None,
            "found": len(found.findings) if found else 0, "left_out": found.left_out if found else 0,
            "uncompared": found.uncompared if found else 0, "cost_usd": round(cost_usd, 6),
            "unknown_usd": round(unknown_usd, 6), "subscription": bool(subscription)})


# ── What the person says ──────────────────────────────────────────────────────

def _note(row, by, did, to, why=""):
    row["history"].append({"utc": store._now_utc(), "by": by, "did": did, "to": to, "why": why})


def _seen(row, seen):
    """Refuse a change made on what the page showed before another one."""
    if str(seen) != str(len(row["history"])):
        raise MemoryFailure("memory.changed_meanwhile")


def _found(row):
    if row is None:
        raise MemoryFailure("memory.gone")
    return row


def _put(memory, row, by, *, state=None, text=None, why=""):
    if text is not None and text != row["text"]:
        row.setdefault("first_text", row["text"])
        row["text"] = text
        row["unquoted"] = []  # the person's own words are not compared with the quote
        _note(row, by, "text", text)
    if state is not None and state != row["state"]:
        if memory.decided_by(row["id"]) is not None:
            raise MemoryFailure("memory.decided_by_conflict")
        row["state"] = state
        _note(row, by, "state", state, why)


def review(data_dir, project_id, meeting_id, asked, by):
    """What the person decided of a meeting's findings, all or none:
    [(id, seen, state or None, text or None)]. Returns how many are left."""
    with changing(data_dir, project_id) as memory:
        for identifier, seen, state, text in asked:
            row = _found(memory.finding(identifier))
            if row["source"].get("meeting") != meeting_id:
                raise MemoryFailure("memory.gone")
            _seen(row, seen)
            _put(memory, row, by, state=_wanted(state, CHOICES[row["kind"]]) if state else None,
                 text=_text(text) if text is not None else None)
        return len(memory.pending(meeting_id))


def change(data_dir, project_id, identifier, seen, by, *, state=None, text=None, why=""):
    """Correct a finding, or change its state."""
    with changing(data_dir, project_id) as memory:
        row = _found(memory.finding(identifier))
        _seen(row, seen)
        _put(memory, row, by, state=_wanted(state, CHOICES[row["kind"]]) if state is not None else None,
             text=_text(text) if text is not None else None, why=one_line(why, WHY_CHARS))


def add(data_dir, project_id, kind, state, text, note, by):
    """A finding the person writes. Returns its identifier."""
    kind = _wanted(kind, KINDS)
    row = {"id": secrets.token_hex(8), "utc": store._now_utc(), "kind": kind, "text": _text(text),
           "state": _wanted(state, CHOICES[kind][:2] if kind != "question" else ("open",)),
           "source": {"type": "person", "note": one_line(note, SOURCE_CHARS)}, "by": by, "history": []}
    _note(row, by, "state", row["state"])
    with changing(data_dir, project_id) as memory:
        if any(one["kind"] == kind and same(one["text"]) == same(row["text"]) for one in memory.live()):
            raise MemoryFailure("memory.already_there")
        memory.findings.append(row)
    return row["id"]


def settle(data_dir, project_id, identifier, seen, outcome, by, why=""):
    """What the person says of a contradiction: `outcome` is the finding that
    holds, "both", "not" (they do not contradict each other) or "open" (left
    pending, with a note)."""
    with changing(data_dir, project_id) as memory:
        row = _found(memory.conflict(identifier))
        _seen(row, seen)
        if row not in memory.open_conflicts():
            raise MemoryFailure("memory.conflict_ended")
        sides = [side["finding"] for side in row["sides"]]
        _wanted(outcome, (*sides, "both", "not", "open"))
        row |= {"state": "one" if outcome in sides else outcome, "winner": outcome if outcome in sides else "",
                "why": one_line(why, WHY_CHARS), "by": by, "utc": store._now_utc()}
        _note(row, by, "settle", outcome, row["why"])


def reopen(data_dir, project_id, identifier, seen, by):
    """Undo what was said of a contradiction: both data get back the state they had."""
    with changing(data_dir, project_id) as memory:
        row = _found(memory.conflict(identifier))
        _seen(row, seen)
        if row["state"] == "open":
            raise MemoryFailure("memory.conflict_ended")
        row |= {"state": "open", "winner": ""}
        _note(row, by, "settle", "open")


# ── The report changes after ──────────────────────────────────────────────────

def _bare(line):
    """A line of a report as a person reads it: no marks of a list, a table or a screen."""
    line = writer.FRAME_REF.sub("", line).strip()
    if line.startswith("|"):
        line = " · ".join(cell.strip() for cell in line.strip("|").split("|") if cell.strip())
    line = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", line)
    return " ".join(re.sub(r"\*\*|__|`", "", line).split())


def _lines(report):
    """[(plain, as it is read)] of the lines of a report that say something, without its headings."""
    bare = [_bare(line) for line in report.splitlines() if not line.lstrip().startswith("#")]
    return [(same(line), line) for line in bare if same(line)]


def numbered(report):
    """The report with a number, "[R3]", before each line line_of can name."""
    lines, number = [], 0
    for line in report.splitlines():
        if _lines(line):
            number += 1
            line = f"[R{number}] {line}"
        lines.append(line)
    return "\n".join(lines)


def line_of(report, text, named=""):
    """The line of the report that says what a finding says, as it is
    compared (same()), or "" if none does: the one `named` ("R3", as
    numbered() writes it) if it has any word of the finding, since a report
    may say it with other words, or the one that says most of it."""
    asked = search.words(text)
    number = re.fullmatch(r"\[?R([1-9][0-9]{0,4})\]?", named)
    if number and int(number.group(1)) <= len(_lines(report)):
        plain, line = _lines(report)[int(number.group(1)) - 1]
        if asked & search.words(line):
            return plain
    best, score = "", 0.0
    for plain, line in _lines(report):
        found = len(asked & search.words(line)) / len(asked) if asked else 0
        if found > score:
            best, score = plain, found
    return best if score >= 0.75 else ""


def report_changed(data_dir, project_id, meeting_id, before, after):
    """Notice the findings whose line of the report is not there any more:
    the person says whether the finding changes too."""
    old, new = _lines(before), _lines(after)
    there, was = {plain for plain, _ in new}, [plain for plain, _ in old]
    with store.data_lock(data_dir):
        if not any(one.get("line") for one in read(data_dir, project_id).of_meeting(meeting_id)):
            return
        with changing(data_dir, project_id) as memory:
            states = memory.states()
            for one in memory.of_meeting(meeting_id):
                if not one["line"] or one["line"] in there or one["line"] not in was or states[one["id"]] in ENDED:
                    continue
                at, now = was.index(one["line"]), ("", "")
                for kind, first, last, start, end in difflib.SequenceMatcher(
                        None, was, [plain for plain, _ in new], autojunk=False).get_opcodes():
                    if kind == "replace" and first <= at < last:
                        words = search.words(old[at][1])
                        now = max(new[start:end], key=lambda line: len(words & search.words(line[1])))
                        if not words & search.words(now[1]):
                            now = ("", "")
                one["line"], one["changed"] = now[0], {"now": now[1]}


def after_report(data_dir, project_id, identifier, seen, by, choice):
    """What the person says of a finding whose line of the report was
    corrected: "update" takes what the report says now, "leave" keeps the
    finding as it is, and "discard" discards it."""
    with changing(data_dir, project_id) as memory:
        row = _found(memory.finding(identifier))
        _seen(row, seen)
        if not row.get("changed"):
            raise MemoryFailure("memory.changed_meanwhile")
        now = row["changed"]["now"]
        _wanted(choice, ("leave", "discard", "update") if now else ("leave", "discard"))
        row["changed"] = None
        _put(memory, row, by, text=_text(now) if choice == "update" else None,
             state="discarded" if choice == "discard" else None)


def value_of(side, finding):
    """What one side of a contradiction says: its datum, or the whole finding
    if the person corrected it since and it does not say that datum any more."""
    return side["value"] if holds(side["value"], finding["text"]) else finding["text"]


# ── The class of a meeting ────────────────────────────────────────────────────

def class_of(record):
    """Whether a meeting is commercial or consulting: what the person said, or what its type says."""
    chosen = record.get("meeting_class")
    if chosen in CLASSES:
        return chosen
    return CLASSES[0] if record.get("meeting_type") in COMMERCIAL_TYPES else CLASSES[1]
