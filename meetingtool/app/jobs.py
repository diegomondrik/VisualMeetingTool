"""Processing a meeting from start to end, as the commands do it in order.

The stages are the commands' functions: the frames of the recording
(meetingtool.frames, only with a recording, read where it is and never
copied, and not when the person asked for the conversation only), their reading (meetingtool.reading,
only for the summary, which needs it), the summary or the register with what
the project knows (meetingtool.summary), and the Word report
(meetingtool.report). One spending meter is shared by the stages that pay, so
one cap covers the whole run; what could go over it, or over the month's caps,
is asked of the person first (WI-3.0.0-4, meetingtool.spending).

Nothing is added to the project until the report is built: the run works in
<project>/processing/<run>, moves it to <project>/results/<run> and only then
adds the meeting, naming that folder. If anything fails, the meeting is not
added and the job says which stage failed, why, and what was spent.

What was paid is not thrown away (WI20, the external review's R03, a rule the
owner approved on 2026-10-05 in place of "if anything fails, nothing is left
of the run"): every accepted answer of a paid request is kept in the working
folder (gemini.KEPT_DIR, and the register's qa.PARTS_DIR), and a run that
fails holding one keeps its folder, with KEPT_RECORD saying what it was
asked. Processing the same meeting again (the same transcript and format, in
the same project) continues in that folder and pays only what is missing; the
folder goes when that run succeeds or when the person discards it. A run that
paid nothing leaves nothing. One run at a time.
"""

import contextlib
import datetime
import functools
import hashlib
import json
import os
import secrets
import shutil
import threading
import time
from pathlib import Path

from meetingtool import disk, models, spending, texts
from meetingtool.app import company, library, media
from meetingtool.channels import chatgpt
from meetingtool.frames import transcript as transcript_module
from meetingtool.memory import records
from meetingtool.projects import store
from meetingtool.reading import gemini
from meetingtool.summary import providers, qa

FORMATS = ("summary", "qa")
TRANSCRIPT_SUFFIXES = (".docx", ".txt")
NOTES_SUFFIXES = TRANSCRIPT_SUFFIXES  # a participant's notes (WI-2.0.0), read as a transcript is
NOTES_BY_LIMIT = 80
# What a run uses of the meeting (WI-3.0.0-3): the conversation and the screen, or the conversation alone, whose
# video is not even opened.
USES = ("screen", "conversation")
# In a run's working folder: what it was asked, so that the same meeting processed again continues in it.
KEPT_RECORD = "kept.json"
STAGE_KEYS = {"frames": "app.stage.frames", "reading": "app.stage.reading", "summary": "app.stage.summary",
              "qa": "app.stage.qa", "report": "app.stage.report", "preparing": "app.stage.preparing",
              "saving": "app.stage.saving", "looking": "app.stage.looking", "review": "app.stage.review",
              "reviews": "app.stage.reviews", "findings": "app.stage.findings"}
# What is asked of a meeting already saved: the stages of its job.
ALONE = {"review": ("looking", "review"), "findings": ("findings",)}


# A run going on, or waiting for the person: no other one starts.
ACTIVE = ("running", "paused")


class JobError(texts.Failure):
    """A request to process that cannot be started; nothing was done."""


def label(name, language):
    return texts.Message(STAGE_KEYS[name]).text(language) if name in STAGE_KEYS else ""


# What each stage did, as the difference of the run's counters (gemini.new_counters).
COUNTED = ("attempts", "images", "refused", "unanswered", "failed", "unknown")


class Stage:
    def __init__(self, name):
        self.name = name
        self.state = "pending"  # pending, running, paused, done, skipped, failed
        self.seconds = 0.0  # set when the stage ends, or waits for the person
        self.started = None  # time.monotonic() when it began, for the seconds of a stage still running
        self.cost_usd = 0.0  # with what is not known at the most it could be, which is unknown_usd
        self.done = {name: 0 for name in COUNTED}
        self.subscription = False  # done with the person's ChatGPT: no cost to show
        self.seen = {}  # the run's counters when they were last added to this stage

    def begin(self, counters):
        self.started, self.state = time.monotonic(), "running"
        self.seen = {name: counters[name] for name in ("spent", *COUNTED)}

    def add(self, counters):
        """Add what was done and spent since begin(), or since this was last called."""
        now = time.monotonic()
        self.seconds += now - self.started
        self.started = now
        self.cost_usd += counters["spent"] - self.seen["spent"]
        for name in COUNTED:
            self.done[name] += counters[name] - self.seen[name]
        self.seen = {name: counters[name] for name in ("spent", *COUNTED)}

    def as_dict(self, language=texts.DEFAULT_LANGUAGE):
        # While it runs, the time since it began (the page showed 0 s until the stage ended, WI24);
        # when it ends, its final seconds.
        running = self.state == "running" and self.started is not None
        seconds = self.seconds + (time.monotonic() - self.started if running else 0.0)
        return {"name": self.name, "label": label(self.name, language), "state": self.state,
                "seconds": round(seconds, 1), "cost_usd": round(self.cost_usd, 4),
                "subscription": self.subscription, "unknown_usd": round(self.done["unknown"], 4),
                **{name: self.done[name] for name in COUNTED if name != "unknown"}}


class Job:
    def __init__(self, request):
        self.id = secrets.token_hex(8)
        self.request = request
        self.state = "running"  # running, paused, done, failed
        names = ALONE.get(request.get("kind")) or (
            "frames", "reading", request["format"], "report", *(("findings",) if request.get("findings") else ()),
            *(("reviews",) if request.get("auto_reviews") else ()))
        self.stages = [Stage(name) for name in names]
        self.counters = gemini.new_counters()
        self.error = ""  # the message of what failed: a texts.Message, or text
        self.failed_stage = ""
        self.meeting_id = ""
        self.run_id = ""
        self.note = ""  # what could not be done after the meeting was saved: a texts.Message
        self.review_id = ""  # what a review of a stretch found (meetingtool.review.proposal)
        self.before = 0.0  # what earlier attempts at this meeting used
        self.pause = None  # while the subscription cannot go on, or a cap could be passed (see Runner._wait)
        self.decision = None  # what the person chose then: again, key, allow, stop
        self.decided = threading.Event()
        self.kept = None  # after a failure that kept what was paid: {"run", "paid_usd"}
        self.started = time.monotonic()
        self.waiting = None  # time.monotonic() when it began to wait for the person
        self.seconds = 0.0

    def as_dict(self, language=texts.DEFAULT_LANGUAGE):
        """The job as the page reads it, in the application's language: what
        failed is said in it, and what came from outside comes as `detail`."""
        seconds = self.seconds if self.state not in ACTIVE else (self.waiting or time.monotonic()) - self.started
        error, detail = texts.said(self.error, language)
        pause, state = self.pause, self.state
        if state == "paused" and pause is None:
            state = "running"  # it was answered right now
        return {"id": self.id, "state": state, "project": self.request["project"],
                "title": self.request["title"], "stages": [stage.as_dict(language) for stage in self.stages],
                "spent_usd": round(self.counters["spent"], 4), "before_usd": round(self.before, 4),
                "max_cost_usd": self.request["max_cost"], "seconds": round(seconds, 1), "error": error, "detail": detail,
                "failed_stage": label(self.failed_stage, language), "failed_stage_name": self.failed_stage,
                "kind": self.request.get("kind", "meeting"), "review": self.review_id,
                "note": texts.said(self.note, language)[0] if self.note else "",
                "meeting": self.meeting_id, "kept": self.kept, "pause": self._pause_as_dict(pause, language)}

    @staticmethod
    def _pause_as_dict(pause, language):
        if pause is None:
            return None
        said, detail = texts.said(pause["message"], language)
        if pause["kind"] == "cap":
            return {"id": pause["id"], "kind": "cap", "error": said.rstrip("."), "detail": detail, "worst_usd": pause["worst_usd"],
                    "over": pause["over"], "stage": label(pause["stage"], language)}
        return {"id": pause["id"], "kind": "subscription", "until": pause["until"], "quota": pause["quota"],
                "error": said.rstrip("."), "detail": detail, "cost_usd": pause["cost_usd"]}


def _date(value):
    try:
        if len(value) == 10 and datetime.date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise JobError("app.request.bad_date", value=value)


def check_request(data, data_dir, uploads, meeting_types, languages, videos=None):
    """The processing request, checked before anything is done. `recording` is
    the identifier of a video picked in this session (media.Videos)."""
    def text(name):
        value = data.get(name, "")
        if not isinstance(value, str):
            raise JobError("app.request.not_text", name=name)
        return value.strip()

    project_id = text("project")
    try:
        project = library.project(data_dir, project_id)
    except library.NotFound:
        raise JobError("app.request.no_project", project=project_id) from None
    title = text("title")
    if not title:
        raise JobError("app.request.needs_title")
    date = _date(text("date"))
    meeting_type = text("meeting_type")
    if meeting_type and meeting_type not in meeting_types:
        raise JobError("app.request.no_type", value=meeting_type)
    language = text("language")
    if language and language not in languages:
        raise JobError("app.request.no_language", value=language)
    kind = text("format") or "summary"
    if kind not in FORMATS:
        raise JobError("app.request.no_format", value=kind)
    transcript = uploads.get(text("transcript"), TRANSCRIPT_SUFFIXES)
    if transcript is None:
        raise JobError("app.request.no_transcript")
    recording = recording_file = None
    if text("recording"):
        recording = videos.get(text("recording")) if videos is not None else None
        recording_file = media.look(recording) if recording is not None else None
        if recording_file is None:
            raise JobError("app.request.video_gone")
        media.check_place(data_dir, recording)
    use = text("use") or ("screen" if kind == "summary" or recording is not None else "conversation")
    if use not in USES:
        raise JobError("app.request.no_use", value=use)
    if use == "screen" and recording is None:
        raise JobError("app.request.screen_needs_video")
    notes = None
    if text("notes"):
        if kind != "summary":
            raise JobError("app.request.notes_only_summary")
        notes = uploads.get(text("notes"), NOTES_SUFFIXES)
        if notes is None:
            raise JobError("app.request.notes_gone")
    notes_by = text("notes_by")
    if len(notes_by) > NOTES_BY_LIMIT:
        raise JobError("app.request.notes_by_too_long", limit=NOTES_BY_LIMIT)
    if kind == "qa":
        try:
            nobody = transcript_module.names_no_one(transcript)
        except transcript_module.TranscriptError:
            nobody = False  # an unreadable transcript fails where it always did, in the run
        if nobody:
            raise JobError("app.request.qa_needs_speakers")
    # Each task's model is the one chosen in Settings when the run is asked for.
    company.check_choices(data_dir)
    payment = company.payment(data_dir)
    chosen = {task: company.task_model(data_dir, task) for task in models.TASKS}
    # Only a meeting whose screens are sent is looked at again without asking (WI-3.0.0-6).
    auto = use == "screen" and company.reviews_mode(data_dir) == "auto"
    findings = text("findings") == "yes"  # looked for at the end of the report (WI-3.0.0-7)
    if findings and text("findings_with") not in ("", chosen["summary"]):  # the page named another company
        raise JobError("review.other_terms")
    meeting_class = text("meeting_class")
    if meeting_class and meeting_class not in records.CLASSES:
        raise JobError("memory.unknown_choice", value=meeting_class[:40])
    if (uses_chatgpt(payment, kind) or auto and uses_chatgpt(payment, "review")
            or findings and uses_chatgpt(payment, "findings")) and not company.training_off(data_dir):
        raise JobError("app.request.training")
    max_cost = data.get("max_cost", company.caps(data_dir)["meeting"])
    if (isinstance(max_cost, bool) or not isinstance(max_cost, (int, float))
            or not 0 < max_cost <= spending.CAP_TOP["meeting"]):
        raise JobError("app.request.bad_ceiling")
    return {"project": project_id, "project_name": project["name"], "client": project.get("client") or "",
            "title": title, "date": date,
            "meeting_type": meeting_type or None, "language": language or None, "format": kind,
            "transcript": transcript, "recording": recording, "recording_file": recording_file, "use": use,
            "notes": notes,
            "notes_by": notes_by if notes is not None else "", "max_cost": float(max_cost), "models": chosen,
            "model": chosen["summary" if kind == "summary" else "register"],
            "payment": payment, "auto_reviews": auto, "findings": findings, "meeting_class": meeting_class}


# Whose model does what is asked of a meeting already saved.
ALONE_TASKS = {"review": "review", "findings": "summary"}


def uses_chatgpt(payment, kind):
    """True if that way of paying does something of a run with ChatGPT: with
    the combined one, the summary, the findings and the reviews."""
    if kind in ALONE:
        return models.WAYS[payment][ALONE_TASKS[kind]][0] == "chatgpt"
    return payment == "chatgpt" or (payment == "combined" and kind == "summary")


def tasks_of(request):
    """What a run asks of a model (models.TASKS)."""
    if request["format"] in ALONE_TASKS:
        return (ALONE_TASKS[request["format"]],)
    looks = () if request.get("use") == "conversation" else ("reading",)
    return (*looks, "summary" if request["format"] == "summary" else "register")


def model_for(request, task):
    """The model that does a task of a run: the one it was asked with."""
    chosen = request.get("models", {}).get(task) or (request.get("model") if task == "summary" else None)
    return chosen or providers.CATALOG.recommended[request.get("payment", "keys")][task]


def check_models(request):
    """JobError if the list changed since the request was made and does not
    have a model of it."""
    way = request.get("payment", "keys")
    for task in tasks_of(request):
        if way not in providers.CATALOG.ways() or model_for(request, task) not in providers.CATALOG.options(way, task):
            raise JobError("app.run.models_changed")


def paid_providers(request):
    """The providers whose key a run needs, Google's first."""
    ways = models.WAYS[request.get("payment", "keys")]
    needed = {providers.MODELS[model_for(request, task)].provider.name for task in tasks_of(request)
              if ways[task][0] == "key"}
    return [providers.PROVIDERS[name] for name in ("gemini", "openai", "anthropic") if name in needed]


def pays(request):
    """True if a run asks for something paid with a key."""
    return bool(paid_providers(request))


def over_the_month(data_dir, request, allowed=None):
    """The month's caps that a run could go over, before anything of it is
    sent (spending.Over): those the person has to be asked about, and the
    names of those they allowed seeing that much (`allowed`: {cap: the total
    they saw}). None of either if it pays nothing."""
    if not pays(request):
        return [], []
    fingerprint = request_fingerprint(request)
    most = request["max_cost"] - already_used(data_dir, fingerprint,
                                              _kept_for(Path(data_dir) / request["project"], fingerprint))
    allowed = allowed if isinstance(allowed, dict) else {}

    def seen(over):
        total = allowed.get(over.cap)
        return spending.amount(total) and over.total <= total + 0.0001  # it is shown rounded

    found = spending.before_a_run(data_dir, company.caps(data_dir, paying=True), request["project"], most)
    return [over for over in found if not seen(over)], [over.cap for over in found if seen(over)]


class Uploads:
    """Files uploaded by the page, kept in <data>/.meetingtool-uploads until a
    run takes them. Named by the server, never by the page."""

    def __init__(self, data_dir):
        self.folder = Path(data_dir) / media.UPLOADS_DIR
        self.lock = threading.Lock()

    def clear(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def new_path(self, suffix):
        store.check_data_dir(self.folder.parent)
        self.folder.mkdir(parents=True, exist_ok=True)
        return self.folder / f"{secrets.token_hex(12)}{suffix}"

    def get(self, name, suffixes):
        if not name or "/" in name or "\\" in name or not name.endswith(suffixes):
            return None
        stem = name.rsplit(".", 1)[0]
        if len(stem) != 24 or any(c not in "0123456789abcdef" for c in stem):
            return None
        path = self.folder / name
        return path if path.is_file() else None

    def discard(self, names):
        """Remove the uploads of a request that was refused."""
        for name in names:
            path = (self.get(name, TRANSCRIPT_SUFFIXES + NOTES_SUFFIXES)
                    if isinstance(name, str) else None)
            if path is not None:
                path.unlink(missing_ok=True)


def forget_meeting(data_dir, project_id, folder_name):
    """Remove a meeting record that names folder_name, if one was left by a
    save that failed, and rebuild the project's knowledge, so a failed save
    leaves no meeting behind. A record that cannot be read is not this run's
    (its own was written whole) and is left as it is. Never raises: it runs
    while a failure is being settled."""
    try:
        meetings = Path(data_dir) / project_id / "meetings"
        removed = False
        with store.data_lock(data_dir):
            for record in meetings.glob("*/meeting.json") if meetings.is_dir() else ():
                try:
                    named = json.loads(record.read_text(encoding="utf-8")).get("folder")
                except (OSError, ValueError, AttributeError):
                    continue
                if named == folder_name:
                    shutil.rmtree(record.parent, ignore_errors=True)
                    removed = True
            if removed:
                store.rebuild_knowledge(data_dir, project_id)
    except Exception:  # noqa: BLE001 - the failure being settled is what the job reports
        pass


def holds_paid(folder):
    """True if a run's folder holds an accepted answer that was paid for."""
    folder = Path(folder)
    return any((folder / gemini.KEPT_DIR).glob("*.json")) or any((folder / qa.PARTS_DIR).glob("part-*.json"))


def kept_cost(folder):
    """What the answers kept in a run's folder cost, as each one recorded it:
    known even when the process that paid for them died before saying so."""
    total = 0.0
    for kept in (Path(folder) / gemini.KEPT_DIR).glob("*.json"):
        try:
            cost = json.loads(kept.read_text(encoding="utf-8")).get("cost_usd")
        except (OSError, ValueError, AttributeError):
            continue
        total += cost if spending.amount(cost) else 0.0
    return total


def paid_before(folder):
    """What the earlier attempts of a kept run paid."""
    paid = (_kept_record(folder) or {}).get("paid_usd")
    return max(float(paid) if spending.amount(paid) else 0.0, kept_cost(folder))


def already_used(data_dir, fingerprint, kept=None):
    """What the earlier attempts at a meeting used of its cap: what the
    record of spending says, or its kept folder (`kept`) if it says more, as
    one of an earlier version does."""
    return max(spending.used_by(data_dir, fingerprint), paid_before(kept) if kept is not None else 0.0)


def request_fingerprint(request):
    """What makes two requests the same meeting for continuing a kept run:
    the project, the format and the transcript's bytes. Each kept answer is
    used only for the exact same request to Gemini (gemini.call_checked), so
    anything else that changed (the title, the recording) pays again. A summary
    of the conversation alone is another one, which leaves alone what a run
    with the screen kept."""
    kind = request["format"]
    if kind == "summary" and request.get("use") == "conversation":
        kind += "-conversation"
    digest = hashlib.sha256(f"{request['project']}\n{kind}\n".encode("utf-8"))
    with open(request["transcript"], "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _kept_record(folder):
    try:
        record = json.loads((Path(folder) / KEPT_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def kept_runs(data_dir, project_id):
    """The runs of a project that failed (or were cut short) keeping what was
    paid, newest first: {"run", "title", "date", "format", "failed_stage",
    "paid_usd", "failed_utc"}."""
    folder = Path(data_dir) / project_id / library.PROCESSING_DIR
    found = []
    for run in sorted(folder.iterdir()) if folder.is_dir() else ():
        record = _kept_record(run)
        if record is None or not library.is_slug(run.name) or not holds_paid(run):
            continue
        found.append({"run": run.name, "title": str(record.get("title", "")), "date": str(record.get("date", "")),
                      "format": str(record.get("format", "")), "failed_stage": str(record.get("failed_stage", "")),
                      "use": str(record.get("use", "")),
                      "paid_usd": round(paid_before(run), 4),
                      "unknown_usd": record["unknown_usd"] if spending.amount(record.get("unknown_usd")) else 0.0,
                      "failed_utc": str(record.get("failed_utc", ""))})
    return sorted(found, key=lambda run: run["failed_utc"], reverse=True)


def _kept_for(project_dir, fingerprint):
    """The folder of the newest kept run of the same meeting, or None."""
    for run in kept_runs(project_dir.parent, project_dir.name):
        folder = project_dir / library.PROCESSING_DIR / run["run"]
        if (_kept_record(folder) or {}).get("fingerprint") == fingerprint:
            return folder
    return None


def discard_kept(data_dir, project_id, run):
    """Remove what a failed run kept, at the person's request; NotFound if
    there is no such kept run."""
    if not all(isinstance(value, str) and library.is_slug(value) for value in (project_id, run)):
        raise library.NotFound(str(run))
    if run not in {kept["run"] for kept in kept_runs(data_dir, project_id)}:
        raise library.NotFound(run)
    processing = Path(data_dir) / project_id / library.PROCESSING_DIR
    shutil.rmtree(processing / run)
    try:
        processing.rmdir()
    except OSError:
        pass


def _named_folders(project_dir):
    """The results folders the project's meeting records name, read as they
    are: an unreadable record names none."""
    named = set()
    for record in (project_dir / "meetings").glob("*/meeting.json"):
        try:
            named.add(json.loads(record.read_text(encoding="utf-8")).get("folder"))
        except (OSError, ValueError, AttributeError):
            continue
    return named


def _settle_cut_saves(data_dir):
    """A process that died while saving a run leaves a results folder still
    holding KEPT_RECORD: if a meeting names it, the save had ended and the
    record goes; if none does, the folder goes back to being a kept run."""
    for results in data_dir.glob(f"*/{library.RESULTS_DIR}"):
        project_dir = results.parent
        if not (project_dir / "project.json").is_file():
            continue
        cut = [run for run in results.iterdir() if (run / KEPT_RECORD).is_file()]
        if not cut:
            continue
        named = _named_folders(project_dir)
        for run in cut:
            if f"{library.RESULTS_DIR}/{run.name}" in named:
                fingerprint = (_kept_record(run) or {}).get("fingerprint")
                if isinstance(fingerprint, str):
                    spending.finish(data_dir, fingerprint, run.name)
                (run / KEPT_RECORD).unlink()
            else:
                (project_dir / library.PROCESSING_DIR).mkdir(exist_ok=True)
                os.replace(run, project_dir / library.PROCESSING_DIR / run.name)


def clear_leftovers(data_dir):
    """What a run cut short by closing the window left: a save cut half way
    (_settle_cut_saves), a knowledge file one meeting behind (a process that
    died between saving a meeting's record and rewriting it), the working
    folders of every project that hold nothing paid (one that does is kept,
    as a failed run's), and the uploads no run took. Called at start, while
    this session holds the data folder's lock."""
    chatgpt.clear_leftovers()
    data_dir = Path(data_dir)
    with store.data_lock(data_dir):
        _settle_cut_saves(data_dir)
        for project in data_dir.glob("*/project.json"):
            try:
                store.rebuild_knowledge(data_dir, project.parent.name)
            except store.ProjectError:
                pass  # an unreadable record: listing the project names it
    for folder in data_dir.glob(f"*/{library.PROCESSING_DIR}"):
        if not (folder.parent / "project.json").is_file():
            continue
        for run in folder.iterdir():
            if not run.is_dir():
                run.unlink(missing_ok=True)
            elif not holds_paid(run):
                shutil.rmtree(run, ignore_errors=True)
        try:
            folder.rmdir()
        except OSError:
            pass
    Uploads(data_dir).clear()


class Runner:
    """Starts one run at a time in a thread of its own and keeps every job of
    this session, to be asked how it goes."""

    def __init__(self, data_dir, read_key, endpoint=gemini.ENDPOINT, sleep=time.sleep, retry_delays=None,
                 endpoints=None, codex=None):
        self.data_dir = Path(data_dir)
        # read_key() is Gemini's key, the credential functions' default; read_key(name) another provider's.
        self.read_key = read_key
        self.endpoint = endpoint
        # The other providers' addresses for the summary (the tests' fake servers); by default their own.
        self.endpoints = endpoints or {}
        self.codex = codex or chatgpt.Codex()
        self.sleep = sleep
        self.retry_delays = gemini.RETRY_DELAYS if retry_delays is None else retry_delays
        self.jobs = {}
        self.lock = threading.Lock()
        # Closing the window (WI18): no run saves its meeting after close(); one saving then ends first.
        self.saving = threading.Lock()
        self.closed = False

    def running(self):
        with self.lock:
            return next((job for job in self.jobs.values() if job.state in ACTIVE), None)

    def discard(self, project_id, run):
        """Discard a kept run, never while a run is going on: it may be
        continuing in that very folder. Under the same lock that starts a run,
        so a run cannot start between the check and the removal (WI20's
        review, P3-2)."""
        with self.lock:
            if any(job.state in ACTIVE for job in self.jobs.values()):
                raise JobError("app.run.busy")
            discard_kept(self.data_dir, project_id, run)

    def close(self):
        """After this no run joins its meeting to a project: a run being
        processed fails like any other, so its meeting is not added and what
        it paid stays in the project's working folder (WI20); what paid
        nothing is cleared at the next start (clear_leftovers). A meeting being
        saved right now is saved whole first."""
        with self.saving:
            self.closed = True
        with self.lock:
            for job in self.jobs.values():
                if job.state == "paused":
                    job.decision, job.pause, job.state = "closed", None, "running"
                    job.decided.set()
        self.codex.stop()

    def start(self, request, wait=False):
        check_models(request)
        keys = self._keys(request)
        if request.get("findings"):  # said now, and not when the meeting ends
            for provider in paid_providers({"format": "findings", "payment": request["payment"], "models": request["models"]}):
                if not (self.read_key() if provider is providers.GEMINI else self.read_key(provider.key_name)):
                    raise JobError("memory.no_key", provider=provider.label)
        if uses_chatgpt(request.get("payment", "keys"), request["format"]):
            self.codex.check()
        with self.lock:
            if any(job.state in ACTIVE for job in self.jobs.values()):
                raise JobError("app.run.busy")
            check_models(request)  # from here on the list cannot change (idle)
            job = Job(request)
            self.jobs[job.id] = job
        work = {"review": self._run_review, "findings": self._run_findings}.get(request.get("kind"), self._run)
        thread = threading.Thread(target=work, args=(job, keys), daemon=True)
        thread.start()
        if wait:
            thread.join()
        return job

    def _keys(self, request):
        """Every key the run needs, before anything is spent."""
        keys = {}
        for provider in paid_providers(request):
            keys[provider.name] = self.read_key() if provider is providers.GEMINI else self.read_key(provider.key_name)
            if not keys[provider.name]:
                raise JobError("app.run.no_key") if provider is providers.GEMINI else JobError(
                    "app.run.no_key_for", provider=provider.label)
        return keys

    @contextlib.contextmanager
    def idle(self):
        """While no meeting is being processed, and none can start: the list
        of models changes only then."""
        with self.lock:
            if any(job.state in ACTIVE for job in self.jobs.values()):
                raise JobError("app.run.busy")
            yield

    def _channel(self, request, task, keys):
        """How a task written in Gemini's shape reaches its model."""
        model_id = model_for(request, task)
        if models.WAYS[request.get("payment", "keys")][task][0] == "chatgpt":
            return self.codex.channel(model_id)
        provider = providers.MODELS[model_id].provider
        endpoint = self.endpoint if provider is providers.GEMINI else self.endpoints.get(provider.name)
        return providers.key_channel(model_id, keys[provider.name], endpoint)

    def _stage(self, job, name, call):
        stage = next(s for s in job.stages if s.name == name)
        stage.begin(job.counters)
        try:
            value = call()
        except BaseException:
            stage.state = "failed"
            job.failed_stage = name
            raise
        finally:
            # Added: a stage that waited because the plan's quota ran out is called again.
            stage.add(job.counters)
        stage.state = "done"
        return value

    def decide(self, job_id, choice, question=None):
        """What the person chose for a run that waits, answering `question`,
        the one they saw (a page left open may show an earlier one). Because the plan's
        quota ran out or Codex failed: try again, finish the summary with
        their OpenAI key (only here is a key used in the subscription's
        place), or stop. Because a request could go over a cap: allow that
        request, or stop."""
        with self.lock:
            job = self.jobs.get(job_id) if isinstance(job_id, str) else None
            if job is None or job.state != "paused" or question != job.pause["id"] or choice not in (
                    ("allow", "stop") if job.pause["kind"] == "cap" else ("again", "key", "stop")):
                raise JobError("app.run.not_paused")
            if choice == "key" and not self.offers_key(job):
                raise JobError("app.run.no_key_for", provider=providers.OPENAI.label)
            if choice == "again" and not company.training_off(self.data_dir):
                raise JobError("app.request.training")
            job.decision, job.pause, job.state = choice, None, "running"
            job.decided.set()

    def offers_key(self, job):
        """True if a paused run could go on with the person's OpenAI key: only
        the summary, and only with one saved (now, not when it paused)."""
        return bool(job.pause and job.pause.get("summary") and self.read_key(providers.OPENAI.key_name))

    def _paid_stage(self, job, name, channel, call):
        """A stage that may be done with the person's ChatGPT: call(channel),
        None for the summary's own way of using a key. If the subscription
        cannot go on, the run waits; it never goes on to a paid key by itself."""
        stage = next(s for s in job.stages if s.name == name)
        while True:
            stage.subscription = channel is not None and channel.free
            try:
                return self._stage(job, name, functools.partial(call, channel))
            except chatgpt.Interrupted as error:
                if channel is None:
                    raise
                pause = {"kind": "subscription", "until": error.until,
                         "quota": isinstance(error, chatgpt.QuotaExhausted), "message": error.message,
                         "summary": stage.name == "summary",
                         "cost_usd": round(providers.shown_cost(job.request["model"]), 4)}
            self._wait(job, stage, pause)
            if job.decision == "key":
                channel = None

    def _wait(self, job, stage, pause):
        """Pause the run until the person decides; JobError if they leave it,
        or close the window."""
        with self.lock:
            if self.closed:
                raise JobError("app.run.closed")
            job.decided.clear()
            stage.state, job.failed_stage = "paused", ""
            job.pause, job.state = pause | {"id": secrets.token_hex(8)}, "paused"
        job.waiting = time.monotonic()
        job.decided.wait()
        job.started, job.waiting = job.started + time.monotonic() - job.waiting, None  # that time is the person's
        if job.decision in ("closed", "stop"):
            stage.state, job.failed_stage = "failed", stage.name
            if job.decision == "closed":
                raise JobError("app.run.closed")
            if pause["kind"] == "cap":
                raise JobError("app.run.stopped_at_cap")
            raise JobError("app.run.stopped")

    def _ask(self, job, over, worst, what, why):
        """A request that could go over a cap waits here, inside its stage:
        the page shows what it did until now, and its time does not count the
        wait."""
        stage = next(s for s in job.stages if s.state == "running")
        stage.add(job.counters)
        try:
            self._wait(job, stage, {"kind": "cap", "message": why, "worst_usd": round(worst, 4), "stage": stage.name,
                                    "over": [cap.as_dict() for cap in over]})
        finally:
            stage.started = time.monotonic()
        stage.state = "running"

    def _alone(self, job, call, failed=lambda: None):
        """What is asked of a meeting already saved: call() does it, and the
        job ends saying why if it fails."""
        done = False
        try:
            call()
            done = True
        except library.NotFound:
            job.error = texts.Message("app.not_found")
        except Exception as error:  # every failure ends the job with its reason
            job.error = error.message if isinstance(error, texts.Failure) else texts.Message(
                "app.unexpected", detail=texts.External(str(error) or error.__class__.__name__))
        finally:
            job.failed_stage = "" if done else job.failed_stage or job.stages[0].name
            job.meeting_id = job.request["meeting"]
            if not done:
                with contextlib.suppress(Exception):  # the run ends whatever happens with this count
                    failed()
            job.seconds = time.monotonic() - job.started
            job.state = "done" if done else "failed"

    def _meter(self, job, run):
        return spending.Meter(self.data_dir, job.request["project"], run, job.request["max_cost"],
                              lambda: company.caps(self.data_dir, paying=True), functools.partial(self._ask, job))

    def _run_review(self, job, keys):
        """Look at a stretch of a meeting for the person: what it finds is
        kept next to the report, which does not change."""
        from meetingtool.app import reviews
        from meetingtool.review import proposal, stretch

        request, opened = job.request, []

        def cost():
            return {"by": "person", "cost_usd": job.counters["spent"], "unknown_usd": job.counters["unknown"],
                    "subscription": job.stages[1].subscription}

        def look():
            meeting = reviews.open_meeting(self.data_dir, request["project"], request["meeting"])
            opened.append(meeting)
            asked, path, turns = request["asked"], reviews.video_path(meeting), meeting.turns
            meter = job.counters["meter"] = self._meter(job, meeting.folder.name)
            screens = self._stage(job, "looking", lambda: stretch.screens(path, asked.start, asked.end, meeting.offset))
            if not screens:
                job.failed_stage = "looking"
                raise JobError("review.no_screens")
            language = reviews.language_of(meeting.text)
            found = self._paid_stage(job, "review", self._channel(request, "review", keys), lambda channel: proposal.ask(
                asked, turns, screens, language, channel=channel, counters=job.counters,
                max_cost_usd=request["max_cost"], retry_delays=self.retry_delays, sleep=self.sleep))
            record = proposal.keep(meeting.folder, asked, found, screens, **cost())
            if job.stages[1].subscription:
                spending.note_subscription(self.data_dir, meter.month, request["project"], meeting.folder.name)
            job.review_id = record["id"]

        self._alone(job, look, lambda: opened and proposal.keep_failed(opened[0].folder, request["asked"], **cost()))

    def _run_findings(self, job, keys):
        """Look for the findings of a meeting the person chose (WI-3.0.0-7)."""
        from meetingtool.app import memory, reviews

        request = job.request

        def look():
            run = reviews.open_meeting(self.data_dir, request["project"], request["meeting"]).folder.name
            meter = job.counters["meter"] = self._meter(job, run)
            self._paid_stage(job, "findings", self._channel(request, "summary", keys), lambda channel: memory.search(
                self.data_dir, request["project"], request["meeting"], channel=channel, counters=job.counters,
                max_cost_usd=request["max_cost"], retry_delays=self.retry_delays, sleep=self.sleep))
            if job.stages[0].subscription:
                spending.note_subscription(self.data_dir, meter.month, request["project"], run)

        self._alone(job, look)

    def _not_asked(self, *_):
        """What does not fit a cap after a meeting is saved is not asked: it stays for the person."""
        raise JobError("app.run.stopped_at_cap")

    def _automatic_findings(self, job):
        """At the end of a meeting already saved, look for its findings,
        within that meeting's cap. It never asks and fails nothing: the
        meeting's screen offers the search again, and the job says why."""
        from meetingtool.app import memory

        stage = next(one for one in job.stages if one.name == "findings")
        asked, counters = job.request, gemini.new_counters()
        stage.begin(counters)
        try:
            request = {"format": "findings", "payment": asked["payment"], "models": asked["models"]}
            channel = self._channel(request, "summary", self._keys(request))
            stage.subscription = channel.free
            if channel.free and not company.training_off(self.data_dir):
                raise JobError("app.request.training")
            used = job.before + job.counters["spent"]
            meter = counters["meter"] = spending.Meter(
                self.data_dir, asked["project"], job.run_id, asked["max_cost"],
                lambda: company.caps(self.data_dir, paying=True), self._not_asked, used,
                granted=dict.fromkeys(asked.get("over_the_month", ()), asked["max_cost"] - used))
            if self.closed:
                raise JobError("app.run.closed")
            memory.search(self.data_dir, asked["project"], job.meeting_id, channel=channel, counters=counters,
                          max_cost_usd=asked["max_cost"], retry_delays=self.retry_delays, sleep=self.sleep, optional=True)
            if channel.free:
                spending.note_subscription(self.data_dir, meter.month, asked["project"], job.run_id)
            stage.state = "done"
        except Exception as error:  # noqa: BLE001 - the meeting is saved, and the search can be asked for in it
            stage.state = "failed"
            job.note = texts.Message("app.findings.not_done", reason=texts.outside(error))
        stage.add(counters)
        # The page adds up the stages under the meeting's total.
        job.counters["spent"] += counters["spent"]
        job.counters["unknown"] += counters["unknown"]

    def _automatic_reviews(self, job):
        """At the end of a meeting already saved, look at what its report says
        it could not know (the person chose so in Settings). It never asks:
        what does not fit the cap of the automatic reviews, or the plan's
        quota, stays for the person. Whatever fails here fails nothing else."""
        from meetingtool.app import reviews
        from meetingtool.review import proposal

        stage = next(one for one in job.stages if one.name == "reviews")
        counters, made = gemini.new_counters(), []
        stage.begin(counters)
        try:
            request = {"format": "review", "payment": job.request["payment"], "models": job.request["models"]}
            channel = self._channel(request, "review", self._keys(request))
            stage.subscription = channel.free
            if channel.free and not company.training_off(self.data_dir):
                raise JobError("app.request.training")
            caps = company.caps(self.data_dir, paying=True)

            meter = counters["meter"] = spending.Meter(
                self.data_dir, job.request["project"], job.run_id, caps["reviews"],
                lambda: company.caps(self.data_dir, paying=True), self._not_asked)

            def review(meeting, asked, screens, turns):
                if self.closed:
                    raise JobError("app.run.closed")
                before = counters["spent"], counters["unknown"]

                def cost():
                    return {"by": "application", "cost_usd": counters["spent"] - before[0],
                            "unknown_usd": counters["unknown"] - before[1], "subscription": channel.free}

                try:
                    found = proposal.ask(asked, turns, screens, reviews.language_of(meeting.text), channel=channel,
                                         counters=counters, max_cost_usd=caps["reviews"],
                                         retry_delays=self.retry_delays, sleep=self.sleep, optional=True)
                except Exception:
                    proposal.keep_failed(meeting.folder, asked, **cost())
                    raise
                proposal.keep(meeting.folder, asked, found, screens, **cost())
                made.append(asked)

            try:
                reviews.automatic(self.data_dir, job.request["project"], job.meeting_id, review)
            finally:
                if made and channel.free:
                    spending.note_subscription(self.data_dir, meter.month, job.request["project"], job.run_id)
        except Exception:  # noqa: BLE001 - the meeting is saved, and what was not looked at is listed in it
            pass
        stage.add(counters)
        stage.state = "done" if made else "skipped"

    def _run(self, job, keys):
        # Imported here: the frames need av and numpy, the report python-docx.
        from meetingtool.frames.extract import extract_frames
        from meetingtool.report import document
        from meetingtool.summary import writer

        request = job.request
        payment = request.get("payment", "keys")
        project_dir = self.data_dir / request["project"]
        work = final = None
        folder_name = ""
        added, moved, saving, phase = False, False, False, "preparing"
        try:
            reader = self._channel(request, "reading", keys) if "reading" in tasks_of(request) else None
            store.check_data_dir(project_dir)
            fingerprint = request_fingerprint(request)
            work = _kept_for(project_dir, fingerprint)
            kept = _kept_record(work) if work is not None else None
            if work is not None:
                # Only what was paid goes on: anything else of the attempt before (its frames, its
                # readings, a copy of its recording) is not this run's (WI20's review, P3-4).
                for entry in work.iterdir():
                    if entry.name in (KEPT_RECORD, gemini.KEPT_DIR, qa.PARTS_DIR):
                        continue
                    if entry.is_dir():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()
            else:
                run_id = f"{request['date']}-{store.slugify(request['title'], fallback='meeting')[:40].strip('-')}-" \
                         f"{secrets.token_hex(3)}"
                work = project_dir / library.PROCESSING_DIR / run_id
                work.mkdir(parents=True)
                kept = {"paid_usd": 0.0}
            try:
                already = already_used(self.data_dir, fingerprint, work)
                unknown = spending.used_by(self.data_dir, fingerprint, unknown=True)
            except spending.SpendingError:
                if pays(request):
                    raise
                unknown, already = 0.0, paid_before(work)  # a damaged record does not stop what is not paid
            kept["paid_usd"], job.before = round(already, 6), already
            unknown = max(kept["unknown_usd"] if spending.amount(kept.get("unknown_usd")) else 0.0, unknown)
            kept["unknown_usd"] = round(unknown, 6)
            job.run_id = work.name
            meter = job.counters["meter"] = spending.Meter(
                self.data_dir, request["project"], work.name, request["max_cost"],
                lambda: company.caps(self.data_dir, paying=True), functools.partial(self._ask, job), already,
                granted=dict.fromkeys(request.get("over_the_month", ()), request["max_cost"] - already),
                meeting=fingerprint)
            final = project_dir / library.RESULTS_DIR / work.name
            folder_name = f"{library.RESULTS_DIR}/{work.name}"
            kept.update(fingerprint=fingerprint, title=request["title"], date=request["date"],
                        format=request["format"], use=request.get("use", "screen"), started_utc=store._now_utc())
            disk.write_text(work / KEPT_RECORD, json.dumps(kept, ensure_ascii=False, indent=2) + "\n")
            transcript = work / f"transcript{request['transcript'].suffix.lower()}"
            os.replace(request["transcript"], transcript)
            notes = None
            if request.get("notes") is not None:
                notes = work / f"notes{request['notes'].suffix.lower()}"
                os.replace(request["notes"], notes)
            conversation_only = request.get("use") == "conversation"
            if request["recording"] is not None and not conversation_only:
                # Read where it is: the meeting keeps its frames and where the video is, not a copy of it.
                extracted = self._stage(job, "frames", lambda: extract_frames(request["recording"], work,
                                                                               transcript=str(transcript)))
            else:
                job.stages[0].state = "skipped"
                extracted = None
            def summary_cost(readings):
                """What the summary will need, with the frames read as `readings`."""
                read = "\n\n".join(readings.values())
                try:
                    return writer.worst_cost(
                        request["model"], transcript, read, request["language"], notes, title=request["title"],
                        date=request["date"], meeting_type=request["meeting_type"], notes_author=request["notes_by"],
                        conversation_only=conversation_only,
                        knowledge=store.knowledge_for(self.data_dir, request["project"], request["meeting_type"],
                                                      request.get("meeting_class")))
                except (texts.Failure, OSError):
                    return float("inf")  # the summary will say what is wrong; nothing more is spent before

            if request["format"] == "summary" and conversation_only:
                job.stages[1].state = "skipped"
            elif request["format"] == "summary":
                self._paid_stage(job, "reading", reader, lambda channel: gemini.read_frames(
                    work, "", retry_delays=self.retry_delays, sleep=self.sleep,
                    max_cost_usd=request["max_cost"], counters=job.counters, channel=channel,
                    reserve=summary_cost if models.WAYS[payment]["summary"][0] == "key" else None))
            else:
                job.stages[1].state = "skipped"
            later = {}

            def record_later(*args, **kwargs):
                later["args"], later["kwargs"] = args, kwargs
                return {"id": ""}

            if request["format"] == "qa":
                write, asked = qa.write_register, self._channel(request, "register", keys)
                chosen = {"frames_channel": reader, "conversation_only": conversation_only}
            else:  # the model chosen in Settings, with its provider's key and address (amendment 1)
                model_id = model_for(request, "summary")
                provider = providers.MODELS[model_id].provider
                write = writer.write_summary
                asked = self.codex.channel(model_id) if uses_chatgpt(payment, "summary") else None
                chosen = {"model": model_id, "endpoint": self.endpoint if provider is providers.GEMINI
                          else self.endpoints.get(provider.name), "conversation_only": conversation_only}

            def write_key(channel):
                if channel is not None:
                    return ""
                if asked:  # the quota ran out and the person chose their key
                    return self.read_key(providers.OPENAI.key_name) or ""
                return keys[provider.name]

            written = self._paid_stage(job, request["format"], asked, lambda channel: write(
                work, transcript, write_key(channel), data_dir=self.data_dir, project=request["project"],
                title=request["title"], date=request["date"], meeting_type=request["meeting_type"],
                meeting_class=request.get("meeting_class"), language=request["language"], max_cost_usd=request["max_cost"], retry_delays=self.retry_delays,
                sleep=self.sleep, counters=job.counters, add_meeting=record_later, channel=channel, **chosen,
                **({"notes": notes, "notes_author": request["notes_by"]} if notes is not None else {})))
            report = self._stage(job, "report", lambda: document.build_report(
                work, title=request["title"], date=request["date"], project_name=request["project_name"],
                client=request["client"], meeting_type=request["meeting_type"], data_dir=self.data_dir))
            phase = "saving"
            run = {"format": request["format"], "use": request.get("use", "screen"), "language": written.language,
                   "meeting_type": request["meeting_type"] or "", "payment": payment,
                   "max_cost_usd": request["max_cost"],
                   # what the person allowed when it could go over its cap, or the same
                   "allowed_usd": round(meter.limit, 4), "unknown_usd": round(job.counters["unknown"], 4),
                   "cost_usd": round(job.counters["spent"], 4), "seconds": round(time.monotonic() - job.started, 1),
                   # what earlier attempts that failed paid for this meeting (WI20's review, P3-5)
                   "paid_before_usd": round(already, 4), "unknown_before_usd": round(unknown, 4),
                   "stages": [stage.as_dict() for stage in job.stages if stage.name not in ("findings", "reviews")],
                   "models": sorted(job.counters["models"]), "requests": job.counters["attempts"],
                   "frames_kept": len(extracted.kept) if extracted else 0,
                   "frames_read": written.frames_read if request["format"] == "qa" else
                   (len(extracted.kept) if extracted else 0),
                   "report_images": report.images, "finished_utc": store._now_utc()}
            disk.write_text(work / library.RUN_NAME, json.dumps(run, indent=2, ensure_ascii=False) + "\n")
            # Held until what a failed saving made is undone: the window closes only after that.
            self.saving.acquire()
            saving = True
            if self.closed:
                raise JobError("app.run.closed")
            final.parent.mkdir(parents=True, exist_ok=True)
            if final.exists():
                raise JobError("app.run.folder_taken", folder=folder_name)
            os.replace(work, final)
            moved = True
            later["kwargs"]["transcript"] = str(final / transcript.name)
            if request["recording"] is not None:
                later["kwargs"].update(recording=str(request["recording"]), recording_file=request["recording_file"])
            if notes is not None:
                later["kwargs"]["notes"] = str(final / notes.name)
            if request.get("meeting_class"):
                later["kwargs"]["meeting_class"] = request["meeting_class"]
            record = store.add_meeting(*later["args"], **later["kwargs"], meeting_folder=folder_name)
            added = True
            job.meeting_id = record["id"]
            (final / KEPT_RECORD).unlink(missing_ok=True)  # a result now, not a kept run
            spending.finish(self.data_dir, fingerprint, work.name)
            if any(stage.subscription for stage in job.stages):
                spending.note_subscription(self.data_dir, meter.month, request["project"], work.name)
        except Exception as error:  # every failure ends the job with its reason
            job.error = error.message if isinstance(error, texts.Failure) else texts.Message(
                "app.unexpected", detail=texts.External(str(error) or error.__class__.__name__))
            job.failed_stage = job.failed_stage or phase
        finally:
            try:
                if not added:
                    self._settle_failure(job, project_dir, work, final, folder_name, moved)
                try:
                    (project_dir / library.PROCESSING_DIR).rmdir()
                except OSError:
                    pass
            except Exception as error:  # noqa: BLE001 - the job must end, and say why
                job.error = job.error or texts.Message("app.unexpected", detail=texts.External(str(error)))
            finally:
                if saving:
                    self.saving.release()
            if added and request.get("findings"):
                self._automatic_findings(job)
            if added and request.get("auto_reviews"):
                self._automatic_reviews(job)
            # Said last: a page told the run failed finds it settled.
            job.seconds = time.monotonic() - job.started
            job.state = "done" if added else "failed"

    def _settle_failure(self, job, project_dir, work, final, folder_name, moved):
        """After a failure: no meeting added, no results folder left, and the
        working folder kept if it holds something paid, removed otherwise."""
        request = job.request
        if moved:  # the save failed after the folder became a result: it goes back to being worked on
            forget_meeting(self.data_dir, request["project"], folder_name)
            try:
                os.replace(final, work)
            except OSError:
                shutil.rmtree(final, ignore_errors=True)  # never a folder this run did not make
        if work is not None and work.is_dir():
            if holds_paid(work):
                record = _kept_record(work) or {}
                paid = record.get("paid_usd") if spending.amount(record.get("paid_usd")) else 0.0
                record.update(paid_usd=round(max(paid + job.counters["spent"], kept_cost(work)), 4),
                              unknown_usd=round((record["unknown_usd"] if spending.amount(record.get("unknown_usd"))
                                                 else 0.0) + job.counters["unknown"], 4),
                              failed_stage=job.failed_stage, failed_utc=store._now_utc())
                disk.write_text(work / KEPT_RECORD, json.dumps(record, ensure_ascii=False, indent=2) + "\n")
                job.kept = {"run": work.name, "paid_usd": record["paid_usd"], "unknown_usd": record["unknown_usd"]}
            else:
                shutil.rmtree(work, ignore_errors=True)
        for leftover in (request["transcript"], request.get("notes")):  # never the recording: it is the person's
            if leftover is not None and leftover.exists():
                leftover.unlink()
