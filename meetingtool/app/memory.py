"""The project's memory from the application (WI-3.0.0-7): what the screens
show of the findings, and the changes they ask for.

The page sends identifiers and choices; the report, the transcript and the
findings are read from the data folder. The request to the AI is a job of
jobs.Runner, one at a time like a meeting's.
"""

import bisect
import contextlib

from meetingtool import models
from meetingtool.app import company, library, reviews
from meetingtool.memory import MemoryFailure, finding, records, requirements
from meetingtool.projects import store
from meetingtool.review import ReviewError
from meetingtool.summary import providers

SAID_BEFORE, SAID_AFTER = 60, 120  # seconds of the conversation shown around a finding
CHOSEN = "state-"
WRITTEN = "text-"
TOPIC = "topic-"
SEEN = "seen-"
MOST_REVIEWED = 400


def read(data_dir, project_id):
    """The project's memory; NotFound for a project that does not exist."""
    library.project(data_dir, project_id)
    return records.read(data_dir, project_id)


def readable(data_dir, project_id):
    """(the project's memory, "") or (None, why it cannot be read), for the
    screens that show something else too."""
    try:
        return records.read(data_dir, project_id), ""
    except MemoryFailure as error:
        return None, error.message


# ── Asking for a meeting's findings ───────────────────────────────────────────

def way_to_pay(data_dir):
    """{"model", "label", "company", "chatgpt"} of who would look for findings
    now: the one that writes the summaries, which is work of the same kind."""
    model = providers.MODELS[company.task_model(data_dir, "summary")]
    route = models.WAYS[company.payment(data_dir)]["summary"][0]
    return {"model": model.id, "label": model.label, "company": model.provider.label, "chatgpt": route == "chatgpt"}


def most_cost(pays, meeting, memory):
    """The most the search can cost, with the second try of an answer that is
    refused, rounded up to the cent; 0 with the subscription."""
    if pays["chatgpt"]:
        return 0.0
    known, _ = finding.compared(memory)
    payload = finding.build_payload(meeting.record, meeting.text, meeting.turns, known, "es")
    return -(-2 * finding.worst_cost(pays["model"], payload) * 100 // 1) / 100


def agreed(pays, cost):
    """What the page says of who looks and what it costs, sent back with the
    request: if it changed since, the person sees it again first."""
    return f"{pays['model']} {pays['chatgpt']} {cost:.2f}"


def check_request(data, data_dir):
    """The request to look for a meeting's findings, checked before anything is sent."""
    company.check_choices(data_dir)
    meeting = reviews.open_meeting(data_dir, data.get("project"), data.get("meeting"))
    memory = records.read(data_dir, meeting.project["id"])
    if memory.searched(meeting.record["id"]):
        raise MemoryFailure("memory.already_searched")
    pays = way_to_pay(data_dir)
    cost = most_cost(pays, meeting, memory)
    if data.get("agreed") != agreed(pays, cost):
        raise ReviewError("review.other_terms")
    if pays["chatgpt"] and not company.training_off(data_dir):
        raise ReviewError("app.request.training")
    return {"kind": "findings", "project": meeting.project["id"], "title": meeting.record["title"],
            "meeting": meeting.record["id"], "format": "findings", "model": pays["model"],
            "models": {"summary": pays["model"]}, "payment": company.payment(data_dir), "chatgpt": pays["chatgpt"],
            "max_cost": cost}


def search(data_dir, project_id, meeting_id, *, channel, counters, max_cost_usd, retry_delays, sleep, optional=False):
    """Look for a meeting's findings and keep them, to be reviewed. A search
    that fails after paying keeps what it cost."""
    meeting = reviews.open_meeting(data_dir, project_id, meeting_id)
    memory, before = records.read(data_dir, project_id), (counters["spent"], counters["unknown"])

    def keep(found):
        spent, unknown = counters["spent"] - before[0], counters["unknown"] - before[1]
        if found is not None or spent or unknown:
            records.add_search(data_dir, project_id, meeting.record, found, label=channel.label, cost_usd=spent,
                               unknown_usd=unknown, subscription=channel.free)

    try:
        text = meeting.text
        found = finding.ask(meeting.record, text, meeting.turns, memory, reviews.language_of(text), channel=channel,
                            counters=counters, max_cost_usd=max_cost_usd, retry_delays=retry_delays, sleep=sleep,
                            optional=optional)
    except Exception:
        with contextlib.suppress(Exception):  # the failure being told is the search's
            keep(None)
        raise
    with store.data_lock(data_dir):
        keep(found)
        now = meeting.text
        if now != text:  # corrected while the answer was on its way
            records.report_changed(data_dir, project_id, meeting_id, text, now)
    return found


# ── What the person says ──────────────────────────────────────────────────────

def _project(data_dir, data):
    return library.project(data_dir, data.get("project"))["id"]


def review(data_dir, data):
    """The whole form of a meeting's findings to review: "state-<id>",
    "text-<id>", "topic-<id>" and "seen-<id>" of each. Returns how many are left."""
    project_id = _project(data_dir, data)
    meeting_id = library.meeting_record(data_dir, project_id, data.get("meeting"))["id"]
    memory, wanted = records.read(data_dir, project_id), []
    for key in [key for key in data if key.startswith(SEEN)][:MOST_REVIEWED]:
        identifier = key[len(SEEN):]
        seen, state, text = data[key], data.get(CHOSEN + identifier), data.get(WRITTEN + identifier)
        row = memory.finding(identifier)
        if row is not None and isinstance(text, str) and " ".join(text.split()) == row["text"]:
            text = None
        topic = data.get(TOPIC + identifier)
        if row is not None and topic == records.topic_of(row):
            topic = None
        if row is None or state or text is not None or topic is not None:
            wanted.append((identifier, seen, state, text, topic))
    if not wanted:
        raise MemoryFailure("memory.nothing_marked")
    return records.review(data_dir, project_id, meeting_id, wanted, company.person(data_dir))


def change(data_dir, data):
    """Correct a finding ("text", "topic") or change its state ("state", "why")."""
    records.change(data_dir, _project(data_dir, data), data.get("finding"), data.get("seen"), company.person(data_dir),
                   state=data.get("state"), text=data.get("text"), topic=data.get("topic"), why=data.get("why", ""))


def add(data_dir, data):
    return records.add(data_dir, _project(data_dir, data), data.get("kind"), data.get("state"), data.get("text"),
                       data.get("note", ""), company.person(data_dir), data.get("topic", "work"))


def settle(data_dir, data):
    records.settle(data_dir, _project(data_dir, data), data.get("conflict"), data.get("seen"), data.get("outcome"),
                   company.person(data_dir), data.get("why", ""))


def reopen(data_dir, data):
    records.reopen(data_dir, _project(data_dir, data), data.get("conflict"), data.get("seen"), company.person(data_dir))


def after_report(data_dir, data):
    records.after_report(data_dir, _project(data_dir, data), data.get("finding"), data.get("seen"), company.person(data_dir),
                         data.get("choice"))


def set_class(data_dir, data):
    """Say whether a meeting is commercial or consulting."""
    project_id = _project(data_dir, data)
    meeting_id = library.meeting_record(data_dir, project_id, data.get("meeting"))["id"]
    if data.get("meeting_class") not in records.CLASSES:
        raise MemoryFailure("memory.unknown_choice", value=str(data.get("meeting_class"))[:40])
    with store.data_lock(data_dir):
        record = store.change_meeting(data_dir, project_id, meeting_id, meeting_class=data["meeting_class"])
        with contextlib.suppress(MemoryFailure):  # one that cannot be read gives no report anything
            records.class_changed(data_dir, project_id, record)


def create_document(data_dir, data):
    return requirements.create(data_dir, _project(data_dir, data), data.get("commercial") == "yes")


# ── What the screens show ─────────────────────────────────────────────────────

def filtered(memory, query):
    """The findings a search asks for: what is written ("find"), and the
    "kind", the "topic", the "state" and the "meeting" chosen. Without a state, those that
    are still of the project."""
    states, words = memory.states(), records.same(query.get("find", "")).split()
    state = query.get("state") if query.get("state") in (*records.STATES, "conflict", "replaced") else None
    found = []
    for one in memory.findings:
        text = records.same(" ".join((one["text"], one.get("quote", ""), one.get("speaker", ""),
                                      one["source"].get("title", ""), one["source"].get("note", ""))))
        if ((states[one["id"]] == state if state else states[one["id"]] not in records.ENDED)
                and query.get("kind") in (None, "", one["kind"])
                and query.get("topic") in (None, "", records.topic_of(one))
                and query.get("meeting") in (None, "", one["source"].get("meeting"))
                and all(word in text for word in words)):
            found.append(one)
    return found


def using_images(memory, meeting_id):
    """How many findings of a meeting have one of its images as their proof."""
    states = memory.states()
    return sum(bool(one["frame"]) and states[one["id"]] != "discarded" for one in memory.of_meeting(meeting_id))


def said_around(meeting, second):
    """(the turns around a second of the meeting, the position of the one going on then)."""
    second = reviews._number(second, 100 * 3600)
    if second is None:
        raise library.NotFound("")
    turns = meeting.turns
    at = max(0, bisect.bisect_right([turn[0] for turn in turns], second) - 1)
    first = next((i for i, turn in enumerate(turns) if turn[0] >= second - SAID_BEFORE), at)
    last = max((i for i, turn in enumerate(turns) if turn[0] <= second + SAID_AFTER), default=at)
    first, last = min(first, at), max(last, at)
    return turns[first:last + 1], at - first, second
