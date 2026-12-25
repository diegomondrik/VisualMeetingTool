"""Projects, their meetings, and the knowledge each project builds up.

Layout of the data folder (outside any git repository, see check_data_dir):

    <data>/<project id>/project.json
    <data>/<project id>/meetings/<meeting id>/meeting.json
    <data>/<project id>/memory/findings.json   (meetingtool.memory.records)
    <data>/<project id>/knowledge.md

Only paths to recordings and transcripts are stored; their content is never
read or copied here.

Every write is whole or not at all, and every change happens holding the data
folder's lock, which holds between the application and the terminal commands
(meetingtool.disk; WI20, the external review's R01): two meetings added at
once get two identifiers, and a process that dies while saving leaves every
record readable. A record that still cannot be read (edited by hand, or left
by a version before WI20) is named in an error, never skipped: skipping would
hide the damage.
"""

import contextlib
import datetime
import json
import os
import re
import shutil
import unicodedata
from pathlib import Path

from meetingtool import disk, texts

SCHEMA_VERSION = 1
MEETING_FIELDS = ("id", "title", "date", "added_utc")  # the text fields a meeting record must hold
DATA_DIR_ENV = "MEETINGTOOL_DATA_DIR"
DEFAULT_DATA_DIR_NAME = "VisualMeetingTool-data"


class ProjectError(texts.Failure):
    """A project or meeting operation that cannot be carried out."""


def default_data_dir():
    """The data folder used when none is given: the environment variable, or a
    folder in the user's home directory."""
    configured = os.environ.get(DATA_DIR_ENV)
    if configured:
        return Path(configured)
    return Path.home() / DEFAULT_DATA_DIR_NAME


def enclosing_git_work_tree(path):
    """Return the folder holding .git that contains path, or None."""
    current = Path(path).resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def check_data_dir(data_dir):
    """Refuse a data folder inside a git work tree: meeting data is client
    data and must never sit where a repository could track it."""
    work_tree = enclosing_git_work_tree(data_dir)
    if work_tree is not None:
        raise ProjectError("projects.inside_repository", folder=str(Path(data_dir).resolve()),
                           work_tree=str(work_tree))
    return Path(data_dir)


def slugify(text, fallback="item"):
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = "-".join(re.findall(r"[a-z0-9]+", normalized.lower()))
    return slug or fallback


def _write_json(path, data):
    disk.write_text(path, json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n", newline="\n")


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _read_record(path, needed):
    """A record holding the text fields `needed`, or ProjectError naming the file."""
    try:
        record = _read_json(path)
    except ValueError as error:  # not JSON, or not UTF-8
        raise ProjectError("projects.unreadable", file=str(path), detail=texts.External(str(error))) from None
    if not isinstance(record, dict) or any(not isinstance(record.get(name), str) for name in needed):
        raise ProjectError("projects.unreadable", file=str(path),
                           detail=texts.External("missing " + ", ".join(needed)))
    return record


@contextlib.contextmanager
def data_lock(data_dir):
    """Hold the data folder's lock (meetingtool.disk.locked); ProjectError if
    another writer keeps it too long."""
    try:
        with disk.locked(data_dir):
            yield
    except disk.LockTimeout as error:
        raise ProjectError(error.message) from None


def _left_by_a_cut(folder):
    """True if folder holds nothing but what a write cut short leaves (the
    hidden temporary files of meetingtool.disk): the creation of a project or
    a meeting that never got its record. A folder holding anything else (a
    result made with the commands, say) is not taken over (WI20's review,
    P2-1)."""
    return folder.is_dir() and all(entry.name.startswith(".") and entry.name.endswith(".partial")
                                   for entry in folder.iterdir())


def _now_utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _project_dir(data_dir, project_id):
    # A project id is a slug, never a path: "../repo/x" or an absolute path
    # would write outside the data folder. The final folder is checked too,
    # in case a link inside the data folder points into a repository.
    if project_id != slugify(project_id, fallback=""):
        raise ProjectError("projects.bad_identifier", project=project_id)
    folder = Path(data_dir) / project_id
    check_data_dir(folder)
    if not (folder / "project.json").is_file():
        raise ProjectError("projects.missing", project=project_id, folder=str(Path(data_dir).resolve()))
    return folder


def create_project(data_dir, name, client, context=""):
    """Create a project and return its record."""
    data_dir = check_data_dir(data_dir)
    if not name.strip():
        raise ProjectError("projects.needs_name")
    project_id = slugify(name, fallback="project")
    folder = data_dir / project_id
    record = {
        "schema_version": SCHEMA_VERSION,
        "id": project_id,
        "name": name.strip(),
        "client": client.strip(),
        "context": context.strip(),
        "created_utc": _now_utc(),
    }
    with data_lock(data_dir):
        # The folder reserves the identifier: made exclusively, under the lock.
        # One holding nothing is what a creation cut short left.
        try:
            folder.mkdir(parents=True)
        except FileExistsError:
            if not _left_by_a_cut(folder):
                raise ProjectError("projects.exists", project=project_id, folder=str(data_dir.resolve())) from None
        _write_json(folder / "project.json", record)
        rebuild_knowledge(data_dir, project_id)
    return record


# The longest context a project keeps (WI-2.0.0): every summary of the project reads it.
CONTEXT_LIMIT = 4000


def set_context(data_dir, project_id, context):
    """Change a project's context (what every summary of it reads first) and
    rebuild its knowledge; ProjectError when it is longer than CONTEXT_LIMIT."""
    folder = _project_dir(data_dir, project_id)
    context = "\n".join(line.rstrip() for line in context.replace("\r\n", "\n").split("\n")).strip()
    if len(context) > CONTEXT_LIMIT:
        raise ProjectError("projects.context_too_long", length=len(context), limit=CONTEXT_LIMIT)
    with data_lock(data_dir):
        record = _read_record(folder / "project.json", ("id", "name"))
        record["context"] = context
        _write_json(folder / "project.json", record)
        rebuild_knowledge(data_dir, project_id)
    return record


def list_projects(data_dir):
    """Return every project record, sorted by identifier."""
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        return []
    return [
        _read_record(entry / "project.json", ("id", "name"))
        for entry in sorted(data_dir.iterdir())
        if (entry / "project.json").is_file()
    ]


def _parse_date(value):
    try:
        return datetime.date.fromisoformat(value).isoformat() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else None
    except ValueError:
        return None


def add_meeting(data_dir, project_id, title, date, meeting_type="", recording="", transcript="",
                summary="", key_points=(), meeting_folder="", notes="", notes_by="", recording_file=None,
                meeting_class=""):
    """Add a meeting to a project, rebuild its knowledge file, and return the
    meeting record. _project_dir checks the project's own folder, which also
    covers a data folder inside a git work tree. `meeting_folder`, the meeting's
    own folder relative to the project's (the application's results), is
    recorded only when given: a meeting added from the terminal has none. So
    are a participant's notes (`notes`, their file) and who took them
    (`notes_by`), WI-2.0.0, and the recording's size and date when it was used
    (`recording_file`, meetingtool.app.media.signature), WI-3.0.0-3, and
    whether it is commercial or consulting (`meeting_class`, one of
    meetingtool.memory.records.CLASSES), WI-3.0.0-7."""
    folder = _project_dir(data_dir, project_id)
    iso_date = _parse_date(date)
    if iso_date is None:
        raise ProjectError("meeting.bad_date", date=date)
    if not title.strip():
        raise ProjectError("projects.needs_title")
    meetings = folder / "meetings"
    base_id = f"{iso_date}-{slugify(title, fallback='meeting')}"
    record = {
        "schema_version": SCHEMA_VERSION,
        "title": title.strip(),
        "date": iso_date,
        "meeting_type": meeting_type.strip(),
        # With its size known (the application's), its place is whole already: asking its disk again could wait long.
        "recording": "" if not recording else str(recording) if recording_file else str(Path(recording).resolve()),
        "transcript": str(Path(transcript).resolve()) if transcript else "",
        "summary": summary.strip(),
        "key_points": [point.strip() for point in key_points if point.strip()],
        "added_utc": _now_utc(),
    }
    if recording_file:
        record["recording_file"] = recording_file
    if meeting_folder:
        record["folder"] = meeting_folder
    if meeting_class:
        record["meeting_class"] = meeting_class
    if notes:
        record["notes"] = str(Path(notes).resolve())
        record["notes_by"] = notes_by.strip()
    with data_lock(data_dir):
        # The meeting's folder reserves its identifier, made exclusively under
        # the lock; one holding nothing is what a save cut short left.
        meeting_id, counter = base_id, 2
        while True:
            try:
                (meetings / meeting_id).mkdir(parents=True)
                break
            except FileExistsError:
                if _left_by_a_cut(meetings / meeting_id):
                    break
            meeting_id, counter = f"{base_id}-{counter}", counter + 1
        record = {"id": meeting_id, **record}
        _write_json(meetings / meeting_id / "meeting.json", record)
        try:
            rebuild_knowledge(data_dir, project_id)
        except BaseException:
            # Whole or not at all: a meeting the knowledge cannot take is not kept.
            shutil.rmtree(meetings / meeting_id, ignore_errors=True)
            raise
    return record


def change_meeting(data_dir, project_id, meeting_id, **fields):
    """Change fields of a meeting's record that its project's knowledge does
    not say (where its video is, its images deleted); the changed record."""
    with data_lock(data_dir):
        record = read_meeting(data_dir, project_id, meeting_id)
        if record is None:
            raise ProjectError("projects.no_meeting", meeting=meeting_id)
        record.update(fields)
        _write_json(_project_dir(data_dir, project_id) / "meetings" / meeting_id / "meeting.json", record)
    return record


def list_meetings(data_dir, project_id):
    """Return a project's meetings in date order, then by time added and
    identifier. The sort is explicit: folder listing order differs between
    file systems."""
    folder = _project_dir(data_dir, project_id)
    meetings = folder / "meetings"
    if not meetings.is_dir():
        return []
    records = [
        _read_record(entry / "meeting.json", MEETING_FIELDS)
        for entry in meetings.iterdir()
        if (entry / "meeting.json").is_file()
    ]
    return sorted(records, key=lambda m: (m["date"], m["added_utc"], m["id"]))


def read_meeting(data_dir, project_id, meeting_id):
    """One meeting's record, read from its own folder alone, or None if the
    project has no meeting by that identifier. The identifier is a slug, never
    a path; a record that cannot be read is ProjectError, as in list_meetings,
    but only for the meeting asked for."""
    folder = _project_dir(data_dir, project_id)
    if not isinstance(meeting_id, str) or not meeting_id or meeting_id != slugify(meeting_id, fallback=""):
        return None
    path = folder / "meetings" / meeting_id / "meeting.json"
    if not path.is_file():
        return None
    record = _read_record(path, MEETING_FIELDS)
    return record if record["id"] == meeting_id else None


def render_knowledge(project, meetings, confirmed=(), apart=()):
    """The knowledge text for a project and its meetings, in date order, and
    what a person `confirmed` of its findings, a line each. Of the meetings
    named in `apart` it says only that there was one."""
    # A meeting comes here with its `summary` and `key_points` as whoever reads this may see them.
    lines = [f"# Knowledge: {project['name']}", "", f"Client: {project.get('client') or '(not set)'}", "",
             "## Context", "", project.get("context") or "(none)", "", "## Meetings", ""]
    if not meetings:
        lines += ["(no meetings yet)", ""]
    for meeting in meetings:
        if meeting["id"] in apart:
            lines += [f"### {meeting['date']}: a commercial meeting", "", "(what it said is kept apart)", ""]
            continue
        heading = f"### {meeting['date']}: {meeting['title']}"
        if meeting.get("meeting_type"):
            heading += f" ({meeting['meeting_type']})"
        lines += [heading, "", meeting.get("summary") or "(no summary yet)", ""]
        if meeting.get("key_points"):
            lines += ["Key points:", ""] + [f"- {point}" for point in meeting["key_points"]] + [""]
    if confirmed:
        lines += ["## Confirmed by the project", ""] + [f"- {line}" for line in confirmed] + [""]
    return "\n".join(lines)


def _without_money(meeting):
    """A meeting's record with nothing that speaks of money in what it says:
    prices and rates are spoken of in consulting meetings too."""
    from meetingtool.memory import records  # which imports this module

    summary, title = meeting.get("summary") or "", meeting["title"]
    return meeting | {
        "title": title if records.without_money(title) == title.strip() else "a meeting",
        "summary": records.without_money(summary) or ("(what it said is kept apart)" if summary else ""),
        "key_points": [point for point in meeting.get("key_points") or () if records.without_money(point) == point.strip()]}


def _rendered(data_dir, project_id, only_work=False):
    from meetingtool.memory import records  # which imports this module

    meetings = list_meetings(data_dir, project_id)
    shown = [_without_money(one) for one in meetings] if only_work else meetings
    return render_knowledge(
        _read_record(_project_dir(data_dir, project_id) / "project.json", ("name",)), shown,
        records.confirmed_lines(data_dir, project_id, meetings if only_work else None),
        {one["id"] for one in meetings if only_work and records.class_of(one) == records.CLASSES[0]})


def rebuild_knowledge(data_dir, project_id):
    """Rewrite a project's knowledge file from all of its meetings."""
    folder = _project_dir(data_dir, project_id)
    with data_lock(data_dir):
        text = _rendered(data_dir, project_id)
        disk.write_text(folder / "knowledge.md", text, newline="\n")
    return text


def knowledge_for(data_dir, project_id, meeting_type="", meeting_class=""):
    """The knowledge the report of a meeting reads. A commercial meeting's
    reads everything. Any other one's reads nothing of the commercial meetings
    but the findings that are of the work, and the summaries of the others
    without what speaks of money (WI-3.0.0-7): consultants who take no part in
    the commercial side read it."""
    from meetingtool.memory import records  # which imports this module

    if records.class_of({"meeting_type": meeting_type, "meeting_class": meeting_class}) == records.CLASSES[0]:
        return knowledge_context(data_dir, project_id)
    return _rendered(data_dir, project_id, only_work=True)


def knowledge_context(data_dir, project_id):
    """All the accumulated knowledge: knowledge.md, or, if a creation cut
    short left none, the same text made from the records (WI20)."""
    folder = _project_dir(data_dir, project_id)
    try:
        with open(folder / "knowledge.md", encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return _rendered(data_dir, project_id)
