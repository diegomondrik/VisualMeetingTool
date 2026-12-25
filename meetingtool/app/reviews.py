"""Reviewing a stretch of a meeting, and correcting its report, from the
application (WI-3.0.0-6): what the screens show and the changes they ask for.

The page sends minutes, a section and what is asked; the video, the
transcript and the report are found from the meeting's record. The request to
the AI is a job of jobs.Runner, one at a time like a meeting's.
"""

import contextlib
import dataclasses
import re
from pathlib import Path

from meetingtool import models, spending
from meetingtool.app import company, library, media
from meetingtool.frames import transcript as transcript_module
from meetingtool.memory import MemoryFailure, records
from meetingtool.projects import store
from meetingtool.review import ReviewError, proposal, search, stretch, versions
from meetingtool.summary import providers, qa, writer

MOST_OFFSET = 4 * 3600
_FRAMES = re.compile(r"[ \t]*" + writer.FRAME_REF.pattern)
MOST_AUTOMATIC = 3  # stretches the automatic mode looks at in a meeting


@dataclasses.dataclass
class Meeting:
    data_dir: Path
    project: dict
    record: dict
    folder: Path
    use: str

    @property
    def offset(self):
        """Seconds to add to a time of the transcript to reach the video's."""
        value = self.record.get("video_offset", 0)
        return value if type(value) is int and abs(value) <= MOST_OFFSET else 0

    @property
    def turns(self):
        path = self.record.get("transcript")
        try:
            if not isinstance(path, str) or not Path(path).name:
                raise ReviewError("review.no_transcript")
            return transcript_module.read_turns(self.folder / Path(path).name)  # its own copy, wherever the record points
        except transcript_module.TranscriptError:
            raise ReviewError("review.no_transcript") from None

    @property
    def text(self):
        return versions.read(self.folder)


def open_meeting(data_dir, project_id, meeting_id):
    """A meeting the application made; NotFound for any other."""
    project = library.project(data_dir, project_id)
    record = library.meeting_record(data_dir, project_id, meeting_id)
    folder = library.meeting_folder(data_dir, project_id, record)
    if folder is None or not (folder / writer.OUTPUT_NAME).is_file():
        raise library.NotFound(meeting_id)
    if (folder / versions.DIR / versions.SAVING).is_file():
        with contextlib.suppress(OSError), store.data_lock(data_dir):  # a file that is open: the next time
            versions.settle(folder)
    # A record that cannot be read does not say that images may be sent. One made before the choice existed says nothing.
    run = library._read_json(folder / library.RUN_NAME)
    screen = isinstance(run, dict) and run.get("use", "screen") == "screen"
    return Meeting(Path(data_dir), project, record, folder, "screen" if screen else "conversation")


def language_of(text):
    from meetingtool.report import document

    return document.summary_language(text)


# ── Choosing what to look at ──────────────────────────────────────────────────

def moments(meeting, question):
    return search.moments(meeting.turns, question)


def _number(value, top):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= top else None


def choose(meeting, asked):
    """The proposal.Asked a request means: {"alert"} alone, or "ask" with
    "from" and "to" (as M:SS or H:MM:SS), and optionally "second" and
    "section" (its position)."""
    sections = versions.sections(meeting.text)
    alert = next((one for one in proposal.alerts(meeting.folder) if one["id"] == asked.get("alert")), None)
    question = asked.get("ask") if isinstance(asked.get("ask"), str) else ""
    question = " ".join(versions.clean(question).split())[:proposal.QUESTION_CHARS] or (alert["text"] if alert else "")
    if not question:
        raise ReviewError("review.needs_question")
    if alert and not asked.get("from"):
        start, end = stretch.around(alert["second"])
    else:
        start, end = proposal.check_range(qa.parse_clock(asked.get("from")), qa.parse_clock(asked.get("to")))
    second = _number(asked.get("second"), end)
    if second is None or second < start:
        second = alert["second"] if alert and start <= alert["second"] <= end else start
    at = _number(asked.get("section"), len(sections) - 1)
    if at is None:
        at = next((one.index for one in sections if alert and one.heading.casefold() == alert["section"].casefold()), None)
    if at is None:
        turns = proposal.said_in(meeting.turns, start, end)
        at = search.section(sections, question, " ".join(text for _, _, text in turns))
    return proposal.Asked(question, sections[at], start, end, second, alert["id"] if alert else "")


def said_at(turns, second):
    """The turn going on at a second of the meeting, or None."""
    before = [turn for turn in turns if turn[0] <= second]
    return before[-1] if before else None


def way_to_pay(data_dir):
    """{"model", "label", "company", "chatgpt"} of who would look at a stretch now."""
    model = providers.MODELS[company.task_model(data_dir, "review")]
    route = models.WAYS[company.payment(data_dir)]["review"][0]
    return {"model": model.id, "label": model.label, "company": model.provider.label, "chatgpt": route == "chatgpt"}


def video_path(meeting):
    """The meeting's video, there now, or ReviewError."""
    found = media.video(meeting.record)
    if found["state"] not in ("there", "changed"):
        raise ReviewError("review.no_video")
    return found["path"]


def video_image(meeting, second):
    """What the video shows at a second of the meeting, as a JPEG."""
    number = _number(second, 100 * 3600)
    image = stretch.image_at(video_path(meeting), number + meeting.offset) if number is not None else None
    if image is None:
        raise library.NotFound(str(second))
    return image


def set_offset(data_dir, project_id, meeting_id, offset):
    if type(offset) is not int:
        try:
            offset = int(offset)
        except (TypeError, ValueError):
            raise ReviewError("review.bad_offset") from None
    if abs(offset) > MOST_OFFSET:
        raise ReviewError("review.bad_offset")
    meeting = open_meeting(data_dir, project_id, meeting_id)
    store.change_meeting(data_dir, project_id, meeting.record["id"], video_offset=offset)
    return offset


def check_request(data, data_dir):
    """The request of a review, checked before anything is sent."""
    company.check_choices(data_dir)
    meeting = open_meeting(data_dir, data.get("project"), data.get("meeting"))
    asked, turns = choose(meeting, data), meeting.turns
    if meeting.use == "conversation" and data.get("images") != "yes":
        raise ReviewError("review.needs_permission")
    video_path(meeting)
    pays = way_to_pay(data_dir)
    if data.get("agreed") != agreed(data_dir, meeting, asked, turns):
        raise ReviewError("review.other_terms")
    if pays["chatgpt"] and not company.training_off(data_dir):
        raise ReviewError("app.request.training")
    return {"kind": "review", "project": meeting.project["id"], "title": meeting.record["title"],
            "meeting": meeting.record["id"], "asked": asked, "format": "review", "model": pays["model"],
            "models": {"review": pays["model"]}, "payment": company.payment(data_dir), "chatgpt": pays["chatgpt"],
            "max_cost": most_cost(pays, meeting, asked, turns)}


def most_cost(pays, meeting, asked, turns):
    """The most that a review can cost, whichever the section chosen, rounded
    up to the cent it is shown at; 0 with the subscription."""
    if pays["chatgpt"]:
        return 0.0
    most = max(proposal.most_cost(pays["model"], dataclasses.replace(asked, section=one), turns)
               for one in versions.sections(meeting.text))
    return -(-most * 100 // 1) / 100


def agreed(data_dir, meeting, asked, turns):
    """What the page says of who looks and what it costs, sent back with the
    request: if it changed since, the person sees it again first."""
    pays = way_to_pay(data_dir)
    return f"{pays['model']} {pays['chatgpt']} {most_cost(pays, meeting, asked, turns):.2f}"


# ── Changing the report ───────────────────────────────────────────────────────

def _builder(meeting):
    from meetingtool.report import document

    record, project = meeting.record, meeting.project
    return lambda folder: document.build_report(
        folder, title=record["title"], date=record["date"], project_name=project["name"],
        client=project.get("client") or "", meeting_type=record.get("meeting_type") or None, data_dir=meeting.data_dir)


def _save(meeting, text, kind, base, image=None, **about):
    return versions.save(meeting.folder, text, kind, base=base, build=_builder(meeting), image=image, **about)


def _remember(meeting, before):
    """Bring what the project knows of the meeting up to date with its
    report, which said `before`. It can be done again."""
    text = meeting.text
    language, fields = language_of(text), {}
    if (meeting.folder / qa.REGISTER_NAME).is_file():
        fields["summary"], fields["key_points"] = qa.remembered(text, language)
    else:  # a section left empty says nothing, and one that is not there leaves what was known
        if writer.has_heading(text, writer.SECTIONS[language][0]):
            fields["summary"] = writer.section_text(text, writer.SECTIONS[language][0])
        if writer.has_heading(text, writer.KEY_POINTS[language]):
            fields["key_points"] = writer.key_points(text, language) or [  # as a person may write them
                re.sub(r"^\s*\d+[.)]\s+", "", line).strip()
                for line in writer.section_text(text, writer.KEY_POINTS[language]).splitlines() if re.search(r"\w", line)]
    if "summary" in fields:
        fields["summary"] = _FRAMES.sub("", fields["summary"])
    if "key_points" in fields:
        fields["key_points"] = [_FRAMES.sub("", point) for point in fields["key_points"]]
    project_id = meeting.project["id"]
    with store.data_lock(meeting.data_dir):
        store.change_meeting(meeting.data_dir, project_id, meeting.record["id"], **fields)
        store.rebuild_knowledge(meeting.data_dir, project_id)
        with contextlib.suppress(MemoryFailure):  # a memory that cannot be read does not stop correcting the report
            records.report_changed(meeting.data_dir, project_id, meeting.record["id"], before, text)


def save_section(data_dir, data):
    """A section as the person wrote it. Returns the version it made."""
    with store.data_lock(data_dir):
        meeting = open_meeting(data_dir, data.get("project"), data.get("meeting"))
        text, rows = meeting.text, versions.listed(meeting.folder)
        base, sections = _number(data.get("version"), len(rows)), versions.sections(text)
        at = _number(data.get("section"), len(sections) - 1)
        if base != len(rows) or at is None:
            raise ReviewError("review.another_version")
        known = set(writer.FRAME_REF.findall(text)) | {path.name for path in library.images(meeting.folder)}
        body = versions.check_body(data.get("body"), sections[at], known)
        if body != sections[at].body:
            rows = _save(meeting, versions.with_body(text, sections[at], body), "edit", base)
        _remember(meeting, text)
        return len(rows)


def review_of(meeting, identifier):
    found = proposal.read(meeting.folder, identifier)
    if found is None or found["state"] == "failed":
        raise library.NotFound(str(identifier))
    return found


def _decided(data_dir, data):
    meeting = open_meeting(data_dir, data.get("project"), data.get("meeting"))
    review = review_of(meeting, data.get("review"))
    if review["state"] != "proposed":
        raise ReviewError("review.already_decided")
    return meeting, review


def accept(data_dir, data):
    """Put a proposal in the report. Returns the version it made."""
    with store.data_lock(data_dir):
        meeting, review = _decided(data_dir, data)
        # Already in the report, if what comes after making the version failed: it is not put twice.
        number = next((row["n"] for row in versions.listed(meeting.folder) if row.get("review") == review["id"]), None)
        shown, image = proposal.image(meeting.folder, review["id"]), None
        if number is None and shown is not None:
            second = review.get("screen_second")
            second = second if type(second) is int and second >= 0 else review["second"]
            image = (proposal.frame_name(meeting.folder, second), shown.read_bytes())
        before = meeting.text
        if number is None:
            text = proposal.apply(before, review, image[0] if image else "")
            number = len(_save(meeting, text, "review", len(versions.listed(meeting.folder)), image,
                               **{"from": review["from"], "to": review["to"], "review": review["id"]}))
        _remember(meeting, before)
        proposal.write(meeting.folder, review | {"state": "accepted", "version": number})
        return number


def discard(data_dir, data):
    """Leave the report as it is."""
    with store.data_lock(data_dir):
        meeting, review = _decided(data_dir, data)
        if any(row.get("review") == review["id"] for row in versions.listed(meeting.folder)):
            accept(data_dir, data)  # it was already in the report: accepting it had not ended
            raise ReviewError("review.already_decided")
        proposal.write(meeting.folder, review | {"state": "discarded"})
        shown = proposal.image(meeting.folder, review["id"])
        if shown is not None:
            shown.unlink(missing_ok=True)


def shown(meeting):
    """What the meeting's screen says of its report: {"pending", "versions", "changed", "spent"}."""
    rows = versions.listed(meeting.folder)
    made, pending = proposal.listed(meeting.folder), proposal.pending(meeting.folder)
    seen = {last["id"] for _, last in pending if last}
    return {"pending": pending, "versions": rows,
            "changed": versions.changed_outside(meeting.folder, rows), "count": len(made),
            "others": [one for one in made if one["id"] not in seen and one["state"] == "proposed"],
            "spent": sum(one["cost_usd"] for one in made if spending.amount(one.get("cost_usd"))),
            "chatgpt": sum(one.get("subscription") is True for one in made)}


def automatic(data_dir, project_id, meeting_id, review):
    """Look at what a new report says it could not know, without asking:
    `review(meeting, asked, screens, turns)` makes each one and keeps it. One
    whose answers do not serve does not stop the others.
    Never for a meeting whose images were not sent."""
    meeting = open_meeting(data_dir, project_id, meeting_id)
    if meeting.use == "conversation":
        return 0
    path, turns, done = video_path(meeting), meeting.turns, 0
    for alert in proposal.alerts(meeting.folder)[:MOST_AUTOMATIC]:
        asked = choose(meeting, {"alert": alert["id"]})
        screens = stretch.screens(path, asked.start, asked.end, meeting.offset)
        if screens:
            with contextlib.suppress(qa.QAError, writer.SummaryError):
                review(meeting, asked, screens, turns)
                done += 1
    return done
