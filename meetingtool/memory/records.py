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
import functools
import hashlib
import json
import re
import secrets
import unicodedata
from pathlib import Path

from meetingtool import disk, spending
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
# "discovery", which is not offered any more, was for presales too: the person says it if it was one.
COMMERCIAL_TYPES = ("presale", "negotiation")
# What a finding is about: the deal between the two companies, or the work itself.
TOPICS = ("commercial", "work")
_NOT_OF_A_SYSTEM = "".join(f"(?<!{word} )" for word in (
    "error", "refresh", "sample", "sampling", "frame", "conversion", "success", "failure", "growth", "exchange", "tax",
    "interest", "heart"))
# Words of a price, a cost, a margin or a payment, as they are without accents
# or capitals. They are the usual ones, not all: the person has the last word.
_MONEY = re.compile(
    r"(?<![a-z])(?:precios?|cuest[ae]n?|cost(?:o|os|e|es|s|ar[a-z]*|ab[a-z]+|ando|ing|ly)?|margen(?:es)?|margins?"
    r"|descuentos?|descont(?!ent|in|rol|ext)[a-z]+|descuent[ae]n?|discount[a-z]*|rebaj[a-z]+|bonific[a-z]+|honorarios?|tarifas?|tarifari[a-z]+|fees?|"
    # "el rate", "los rates", but not those of a system
    + _NOT_OF_A_SYSTEM + r"rates?(?! limit)"
    r"|valor(?: de la| por)? hora|valen?(?= ?(?:[$0-9]|us[$d]))|salen?(?= (?:a |unos )?(?:[$0-9]|us[$d])| en [0-9.,]+ (?:mil|k)(?![a-z]))|worth|inversion(?:es)?"
    r"|presupuest[a-z]+|budget[a-z]*|cotiz[a-z]+|quotations?|pric(?:e|es|ed|ing|ey)"
    r"|pag(?:o|os|a|as|an|ar[a-z]*|ab[a-z]+|ad[oa]s?|ando|amos|ue|ues|uen|uemos)|pay(?:s|ments?|ing|able)?|paid"
    r"|cobr(?!e(?![a-z]))[a-z]+|(?:nos|les|le|me|se) cobre|charg(?:e|es|ed|ing)|abon(?:o|os|a|an|ar[a-z]*|amos|ado)|factur(?:amos|an|ar[a-z]+|ad[oa]|ando|emos)|invoiced"
    r"|anticipos?|adelantos?(?! de l)|mensualidad(?:es)?|sin cargo|cuotas?|instal?lments?|financi[a-z]+|rentabilidad|profit[a-z]*|comision(?:es)?|commissions?"
    r"|dolar(?:es)?|dollars?|bucks?|pesos|euros?|usd|ars|eur|u[$]s)(?![a-z])|[$\u20ac\u00a3]")
# Of the deal with the client also in a consulting meeting, where money is mostly the client's own.
_DEAL = re.compile(
    r"(?<![a-z])(?:" + _NOT_OF_A_SYSTEM + r"rates?(?= (?:del?|por|senior|semi|junior|se|es|son|is|are|for|per)(?![a-z]))|(?:el|los|un|nuestros?|our) rates?"
    r"|(?:hourly|daily|day) rates?|honorarios|fees?|(?:valor|tarifa|costo|precio)(?: de la| por| la)? hora|por hora|per hour"
    r"|(?:proyecto|propuesta|project|proposal) (?:cuesta|costaria|costara|costo|sale|costs?|prices?)|cobramos|rates?(?= ?:)"
    r"|tarifas? (?:senior|semi|junior)|(?:precio|costo|valor|price|cost)(?: final| de venta| total)*(?: de la| del?| of the| for the) (?:este |this )?(?:proyecto|project|propuesta|proposal))"
    r"(?![a-z])|[0-9] ?/ ?(?:h|hs|hr|hora|hour)(?![a-z])")
# What a summary's sentence is taken out for besides, since nobody looks at each one: amounts that do not say of what...
_AMOUNT = re.compile(
    r"(?<![a-z])(?:mil|k|millon(?:es)?|thousand|millions?|lucas|(?:por|la|x) hora|per hour|an hour|(?:por|al) mes|per month"
    r"|montos?|importes?|iva|vat|bill(?:ed|ing|able)|quot(?:e|es|ed)|upfront"
    r"|retainer|contra entrega|net (?=[0-9]))(?![a-z])|[0-9](?:k|m|mm)(?![a-z])|[0-9] ?/ ?(?:h|hs|hr|hora|hour|mes|month)(?![a-z])")
# ...what is billed or done each month, with a figure...
_BILLED = re.compile(r"(?<![a-z])(?:factur[a-z]+|invoic[a-z]+|mensual(?:es)?|monthly)(?![a-z])")
# ...and a big figure or a percentage beside what a price is said with.
_OFFER = re.compile(r"(?<![a-z])(?:propuestas?|ofertas?|offer(?:s|ed)?|proposals?|cerr(?:o|amos|ado|aron|ar)|closed|acord[a-z]+"
                    r"|agreed|total|inicio|firma|entrega|signing|delivery|venta|vend[a-z]+|sold|sell|due)(?![a-z])")
_FIGURE = re.compile(r"[0-9]{1,3}(?:[.,][0-9]{3})+(?![0-9])|(?<![0-9])(?!(?:19|20)[0-9]{2}(?![0-9]))[0-9]{4,}|[0-9] ?%")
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
        """The contradiction that says the state of a finding, or None: one it lost, if it lost any."""
        found = [one for one in self.conflicts if one["state"] == "one"
                 and identifier in [side["finding"] for side in one["sides"]]]
        return next((one for one in found if one["winner"] != identifier), found[0] if found else None)

    def reasons(self, identifier, only_work=False):
        """What the person wrote of the contradictions of a finding where both
        hold, in different cases; with `only_work`, not of one with a commercial finding."""
        return [one["why"] for one in self.conflicts if one["state"] == "both" and one["why"]
                and identifier in [side["finding"] for side in one["sides"]]
                and not (only_work and any(topic_of(self.finding(side["finding"])) == TOPICS[0] for side in one["sides"]))]

    def seen(self, conflict):
        """What a page showed of a contradiction and of both its findings (seen())."""
        return seen(conflict, *(self.finding(side["finding"]) for side in conflict["sides"]))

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


def seen(*rows):
    """A mark of what a page showed of some findings or contradictions: a
    change asked for with another one was made on something that is not there."""
    shown = [[row["id"], row["state"], row.get("text"), row.get("topic"), row.get("changed"), len(row["history"])]
             for row in rows]
    return hashlib.sha256(json.dumps(shown).encode()).hexdigest()[:16]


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
            and row.get("topic", TOPICS[0]) in TOPICS and isinstance(source["type"], str) and isinstance(source.get("note", ""), str) and said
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
                    and _ID.fullmatch(row["id"]) and type(row["subscription"]) is bool
                    and all(type(row[name]) is int for name in ("found", "left_out", "uncompared"))
                    and all(spending.amount(row[name]) for name in ("cost_usd", "unknown_usd"))
                    for row in record["searches"])
            and all(_texts(row, "id", "utc", "name") and _ID.fullmatch(row["id"]) and type(row["count"]) is int for row in record["documents"]))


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
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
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


def confirmed_lines(data_dir, project_id, work_of=None):
    """What the person confirmed, a line each, for the project's knowledge;
    [] if it cannot be read: a damaged memory does not stop a meeting. With
    `work_of`, the project's meetings, only what is of the work, with no title
    of a commercial meeting: what a consulting meeting's report may read."""
    try:
        memory = read(data_dir, project_id)
    except MemoryFailure:
        return []
    states, lines, size = memory.states(), [], 0
    named = None if work_of is None else {record["id"] for record in work_of if class_of(record) != CLASSES[0]}
    for one in reversed(memory.findings):
        if states[one["id"]] == "confirmed" and (named is None or topic_of(one) != TOPICS[0]):
            source = one["source"]
            title = source.get("title") if named is None or source.get("meeting") in named else ""
            title = "" if named is not None and has_money(title or "") else title
            where = ", ".join(part for part in (one.get("speaker"), title, source.get("date")) if part)
            apart = "; ".join(why for why in memory.reasons(one["id"], only_work=named is not None)
                              if named is None or not has_money(why))  # two that hold in different cases: which is each
            lines.append(f"{one['text']}{f' ({where})' if where else ''}{f' [{apart}]' if apart else ''}")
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
            now = {"meeting_class": CLASSES[0]}  # what was paid is kept, also if its record cannot be read
            with contextlib.suppress(store.ProjectError):
                now = _meeting(data_dir, project_id, meeting["id"])  # its class may have changed while the answer came
            named = {}
            for item in found.findings:
                record = {"id": secrets.token_hex(8), "utc": utc, "state": "pending", "history": [], "by": label,
                          "source": {"type": "meeting", "meeting": meeting["id"], "title": meeting["title"],
                                     "date": meeting["date"]}} | item
                _set_apart(record, now)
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


def _seen(shown, now):
    """Refuse a change made on what the page showed before another one."""
    if shown != now:
        raise MemoryFailure("memory.changed_meanwhile")


def _found(row):
    if row is None:
        raise MemoryFailure("memory.gone")
    return row


def _put(memory, row, by, *, state=None, text=None, topic=None, why=""):
    if topic is not None and topic != topic_of(row):
        row["topic"] = topic
        _note(row, by, "topic", topic)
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
    [(id, shown (seen()), state or None, text or None, and its topic if it is
    said)]. Returns how many are left."""
    with changing(data_dir, project_id) as memory:
        for identifier, shown, state, text, *topic in asked:
            row = _found(memory.finding(identifier))
            if row["source"].get("meeting") != meeting_id:
                raise MemoryFailure("memory.gone")
            _seen(shown, seen(row))
            _put(memory, row, by, state=_wanted(state, CHOICES[row["kind"]]) if state else None,
                 text=_text(text) if text is not None else None,
                 topic=_wanted(topic[0], TOPICS) if topic and topic[0] is not None else None)
        return len(memory.pending(meeting_id))


def change(data_dir, project_id, identifier, shown, by, *, state=None, text=None, topic=None, why=""):
    """Correct a finding, or change its state or its topic."""
    with changing(data_dir, project_id) as memory:
        row = _found(memory.finding(identifier))
        _seen(shown, seen(row))
        _put(memory, row, by, state=_wanted(state, CHOICES[row["kind"]]) if state is not None else None,
             text=_text(text) if text is not None else None, topic=_wanted(topic, TOPICS) if topic is not None else None,
             why=one_line(why, WHY_CHARS))


def add(data_dir, project_id, kind, state, text, note, by, topic="work"):
    """A finding the person writes. Returns its identifier."""
    kind = _wanted(kind, KINDS)
    state = "open" if kind == "question" else state  # nobody confirms a question
    row = {"id": secrets.token_hex(8), "utc": store._now_utc(), "kind": kind, "text": _text(text), "topic": _wanted(topic, TOPICS),
           "state": _wanted(state, ("open",) if kind == "question" else CHOICES[kind][:2]),
           "source": {"type": "person", "note": one_line(note, SOURCE_CHARS)}, "by": by, "history": []}
    _note(row, by, "state", row["state"])
    with changing(data_dir, project_id) as memory:
        if any(one["kind"] == kind and same(one["text"]) == same(row["text"]) for one in memory.live()):
            raise MemoryFailure("memory.already_there")
        memory.findings.append(row)
    return row["id"]


def settle(data_dir, project_id, identifier, shown, outcome, by, why=""):
    """What the person says of a contradiction: `outcome` is the finding that
    holds, "both", "not" (they do not contradict each other) or "open" (left
    pending, with a note)."""
    with changing(data_dir, project_id) as memory:
        row = _found(memory.conflict(identifier))
        _seen(shown, memory.seen(row))
        if row not in memory.open_conflicts():
            raise MemoryFailure("memory.conflict_ended")
        sides = [side["finding"] for side in row["sides"]]
        _wanted(outcome, (*sides, "both", "not", "open"))
        row |= {"state": "one" if outcome in sides else outcome, "winner": outcome if outcome in sides else "",
                "why": one_line(why, WHY_CHARS), "by": by, "utc": store._now_utc()}
        _note(row, by, "settle", outcome, row["why"])


def reopen(data_dir, project_id, identifier, shown, by):
    """Undo what was said of a contradiction: both data get back the state they had."""
    with changing(data_dir, project_id) as memory:
        row = _found(memory.conflict(identifier))
        _seen(shown, memory.seen(row))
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


@functools.lru_cache(maxsize=4)  # each finding of a meeting asks for the same report
def _said_in(report):
    """[(plain, the words that tell what it says)] of _lines."""
    return tuple((plain, frozenset(search.words(line))) for plain, line in _lines(report))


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
    may say it with other words, or the one that clearly says it."""
    asked = search.words(text)
    best, score = "", 0.0
    for plain, words in _said_in(report):
        found = len(asked & words) / len(asked) if asked else 0
        if found > score:
            best, score = plain, found
    number = re.fullmatch(r"\[?R([1-9][0-9]{0,4})\]?", named)
    if number and int(number.group(1)) <= len(_said_in(report)):
        plain, words = _said_in(report)[int(number.group(1)) - 1]
        shared = len(asked & words)
        if shared and (score < 0.75 or shared * 2 >= len(asked)):
            return plain
    return best if score >= 0.75 else ""


def report_changed(data_dir, project_id, meeting_id, before, after):
    """Notice the findings whose line of the report is not there any more:
    the person says whether the finding changes too. It can be done again:
    `before` only helps to tell which line is the one that changed."""
    old, new = _lines(before), _lines(after)
    there, was = {plain for plain, _ in new}, [plain for plain, _ in old]
    with store.data_lock(data_dir):
        if not any(one.get("line") for one in read(data_dir, project_id).of_meeting(meeting_id)):
            return
        with changing(data_dir, project_id) as memory:
            states = memory.states()
            changes = difflib.SequenceMatcher(None, was, [plain for plain, _ in new], autojunk=False).get_opcodes()
            for one in memory.of_meeting(meeting_id):
                if not one["line"] or one["line"] in there or states[one["id"]] in ENDED:
                    continue
                words, now = search.words(one["line"]), ("", "")
                at = was.index(one["line"]) if one["line"] in was else -1
                if at < 0 and new:
                    now = max(new, key=lambda line: len(words & search.words(line[1])))
                    if len(words & search.words(now[1])) * 2 < len(words):
                        now = ("", "")
                for kind, first, last, start, end in changes:
                    if kind == "replace" and first <= at < last:
                        now = max(new[start:end], key=lambda line: len(words & search.words(line[1])))
                        if not words & search.words(now[1]):
                            now = ("", "")
                first = (one.get("changed") or {}).get("was", one["line"])
                # put back as it was, or as the finding already says: there is nothing to decide
                settled = now[0] and now[0] in (first, same(one["text"]))
                one["line"], one["changed"] = now[0], None if settled else {"now": now[1], "was": first}


def after_report(data_dir, project_id, identifier, shown, by, choice):
    """What the person says of a finding whose line of the report was
    corrected: "update" takes what the report says now, "leave" keeps the
    finding as it is, and "discard" discards it."""
    with changing(data_dir, project_id) as memory:
        row = _found(memory.finding(identifier))
        _seen(shown, seen(row))
        if not row.get("changed"):
            raise MemoryFailure("memory.changed_meanwhile")
        now = row["changed"]["now"]
        _wanted(choice, ("leave", "discard", "update") if now else ("leave", "discard"))
        row["changed"] = None
        meeting = _meeting(data_dir, project_id, row["source"].get("meeting"))
        spoke = speaks_of_money(row) if class_of(meeting) == CLASSES[0] else _of_the_deal(row)
        _put(memory, row, by, text=_text(now) if choice == "update" else None,
             state="discarded" if choice == "discard" else None)
        if choice == "update":
            _set_apart(row, meeting, new=not spoke)


def value_of(side, finding):
    """What one side of a contradiction says: its datum, or the whole finding
    if the person corrected it since and it does not say that datum any more."""
    return side["value"] if holds(side["value"], finding["text"]) else finding["text"]


# ── The class of a meeting, and the topic of a finding ────────────────────────

def topic_of(one):
    """What a finding is about: "commercial" or "work"; one that does not say is commercial, which stays apart."""
    return one.get("topic", TOPICS[0])


def topic_said(one):
    """True if a person said what a finding is about."""
    return one["source"]["type"] != "meeting" or any(row["did"] == "topic" for row in one["history"])


def speaks_of_money(one):
    """True if a finding, or the words it comes from, has a usual word of prices, costs, margins or payments."""
    return any(has_money(text) for text in _said_of(one))


def _of_the_deal(one):
    """True if it speaks of the price or the rates of the project itself."""
    return any(_DEAL.search(_plain(text)) for text in _said_of(one))


def _said_of(one):
    return one["text"], one.get("quote", ""), (one.get("reply") or {}).get("quote", "")


def _plain(text):
    """A text without capitals or accents."""
    return "".join(letter for letter in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(letter))


def has_money(text):
    """True if a sentence of a summary, a key point or a title speaks of money, or of an amount."""
    plain = _plain(text)
    return bool(_MONEY.search(plain) or _AMOUNT.search(plain) or _BILLED.search(plain) and re.search(r"[0-9]", plain)
                or _OFFER.search(plain) and _FIGURE.search(plain))


_LISTED = re.compile(r"\s*(?:[-*+] |[0-9]+[.)] |[|])")


def _said_without_money(lines):
    """[each line without its sentences that speak of money, or None if
    nothing is left of it]. The figures that go on with one are not left
    either: in the sentences right after it, in the list or the table right
    under it, and in the rows of its own table."""
    found, block, lines = [], "", list(lines)
    for at, line in enumerate(lines):
        kind, opens = "row" if line.lstrip().startswith("|") else "item", line.rstrip("*_ \t").endswith(":")
        if block == "row" and kind != "row" or (
                block == "item" and kind == "item" and line.strip() and not opens and not re.search(r"[0-9]", line)):
            block = ""
        if kind == "row":
            if block or has_money(line):
                block = "row"
                found.append(None)
            else:
                found.append(line)
            continue
        said, after = [], bool(block)
        for sentence in re.split(r"(?<=[.!?])\s+(?![\sa-z\u00e1\u00e9\u00ed\u00f3\u00fa\u00f10-9])", line):
            after = has_money(sentence) or after and bool(re.search(r"[0-9]", sentence))
            if not after:
                said.append(sentence)
        under = next((one.lstrip() for one in lines[at + 1:at + 3] if one.strip()), "")
        if after and (opens or not _LISTED.match(line) and _LISTED.match(under)):
            block = "item"
        found.append(" ".join(said) if said else None)
    return found


def without_money(text):
    """A summary without what speaks of money. It takes out too much before
    too little: what is of the work is in the findings a person confirmed."""
    return "\n".join(line for line in _said_without_money(text.splitlines()) if line is not None).strip()


def points_without_money(points):
    """The key points that do not speak of money, whole."""
    same = [" ".join(point.split()) for point in points]
    return [point for point, whole, said in zip(points, same, _said_without_money(same)) if said == whole]


def _set_apart(row, meeting, new=False):
    """What speaks of money in a commercial meeting, or of the price or the
    rates of the project in any, is commercial whatever the model said, unless
    a person said its topic; `new` is that it did not speak of it when they did."""
    apart = speaks_of_money(row) if class_of(meeting) == CLASSES[0] else _of_the_deal(row)
    if apart and topic_of(row) != TOPICS[0] and (new or not topic_said(row)):
        row["topic"] = TOPICS[0]
        _note(row, "", "apart", TOPICS[0])


def _meeting(data_dir, project_id, meeting_id):
    """The record of a finding's meeting as it is now; one that is not there may have been commercial."""
    return store.read_meeting(data_dir, project_id, meeting_id) or {"meeting_class": CLASSES[0]}


def was_set_apart(one):
    """True if the program, and not the model or a person, is who last said that a finding is commercial."""
    return next((row["did"] for row in reversed(one["history"]) if row["did"] in ("topic", "apart")), "") == "apart"


def class_changed(data_dir, project_id, meeting):
    """A meeting that is commercial now: its findings that speak of money are too."""
    if class_of(meeting) == CLASSES[0] and read(data_dir, project_id).of_meeting(meeting["id"]):
        with changing(data_dir, project_id) as memory:
            for row in memory.of_meeting(meeting["id"]):
                _set_apart(row, meeting)


def class_of(record):
    """Whether a meeting is commercial or consulting: what the person said, or what its type says."""
    chosen = record.get("meeting_class")
    if chosen in CLASSES:
        return chosen
    return CLASSES[0] if (record.get("meeting_type") or "").strip().casefold() in COMMERCIAL_TYPES else CLASSES[1]
