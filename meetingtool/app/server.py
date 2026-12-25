"""The web server of the application: only this machine, and only its own page.

- It listens on 127.0.0.1 only, and refuses a request whose peer is not a
  loopback address.
- Every request needs the session cookie. The server makes a random token at
  each start and opens the browser on /open?token=...; that address sets the
  cookie (SameSite=Strict, HttpOnly), so a page of another site, which cannot
  know the token, never has it, and the browser does not send it with a
  request that page makes.
- A request whose Host is not the server's own address (a DNS rebinding), whose
  Origin is another, or whose Sec-Fetch-Site says another site made it, is
  refused before anything is read.
- A change is accepted only with the X-MeetingTool header and, for POST, a JSON
  body: a form of another site can send neither, and a script of another site
  cannot send them without a CORS permission the server never gives.
- Pages forbid being framed and run no inline script (Content-Security-Policy).

Every refusal happens in `refusal`, before any route runs. Everything the
server says is an entry of meetingtool.texts, in the application's language
(INGOL D-188, WI17).
"""

import hmac
import http.cookies
import http.server
import ipaddress
import json
import os
import re
import secrets
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from meetingtool import models, spending, texts
from meetingtool.app import company, jobs, library, media, memory, memory_pages, pages, review_pages, reviews
from meetingtool.channels import chatgpt
from meetingtool.memory import records, requirements
from meetingtool.projects import store
from meetingtool.reading import gemini
from meetingtool.review import ReviewError, proposal, versions
from meetingtool.summary import providers


# What changes a project's memory: every one is written whole or not at all, and answers the same.
MEMORY_CHANGES = {"/api/findings/review": memory.review, "/api/finding": memory.change, "/api/finding/add": memory.add,
                  "/api/finding/report": memory.after_report, "/api/conflict": memory.settle,
                  "/api/conflict/reopen": memory.reopen, "/api/meeting/class": memory.set_class,
                  "/api/requirements": memory.create_document}

# Characters Windows does not allow in a file name, and the names it reserves.
# Also DEL and the marks that reverse the direction of the text, which could disguise the extension.
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f‪-‮⁦-⁩]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{name}{number}" for name in ("COM", "LPT") for number in "123456789¹²³")}


def report_name(title):
    """The Word report's name for the person: the meeting's title, as a file name."""
    name = " ".join(_UNSAFE.sub(" ", title or "").split()).strip(" .")
    if name.lower().endswith(".docx"):
        name = name[:-5]
    name = name[:120].strip(" .")
    # Windows reserves the base name even with an extension after it ("CON.report").
    if not name or name.split(".")[0].strip().upper() in _RESERVED:
        name = "summary"
    return f"{name}.docx"


def attachment(name):
    """A Content-Disposition for a download: the name in ASCII, and the same name in UTF-8 for the browser."""
    ascii_name = name.encode("ascii", "replace").decode("ascii").replace("?", "_").replace('"', "'")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"

HOST = "127.0.0.1"
COOKIE = "meetingtool_session"
STATIC = Path(__file__).resolve().parent / "static"
STATIC_TYPES = {"app.js": "text/javascript; charset=utf-8", "style.css": "text/css; charset=utf-8"}
JSON_LIMIT = 1_000_000
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXAMPLE_NAME = pages.EXAMPLE_NAME
UPLOAD_LIMITS = {"transcript": 50_000_000, "template": 50_000_000,
                 "logo": company.LOGO_LIMIT, "notes": 20_000_000}
UPLOAD_SUFFIXES = {"transcript": jobs.TRANSCRIPT_SUFFIXES,
                   "template": (".docx", ".dotx"), "logo": company.LOGO_SUFFIXES, "notes": jobs.NOTES_SUFFIXES}
# Uploads of the settings, each to its own address; a meeting's go to /api/upload.
SETTING_UPLOADS = {"/api/template": "template", "/api/logo": "logo"}
CHUNK = 1 << 20
# A logo refused for being over 1 MB is still read up to this, so that the page says why.
LOGO_DROP_LIMIT = 32 * CHUNK
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                               "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}
CHANGES = ("POST", "PUT", "DELETE")


class Refused(texts.Failure):
    def __init__(self, status, key, **params):
        super().__init__(key, **params)
        self.status = status


def refusal(app, peer, method, path, headers):
    """Why the request is refused, as (status, the key of its message), or
    None."""
    try:
        if not ipaddress.ip_address(peer).is_loopback:
            return 403, "app.refused.not_local"
    except ValueError:
        return 403, "app.refused.not_local"
    if headers.get("Host", "") not in app.hosts:
        return 403, "app.refused.not_this_app"
    origin = headers.get("Origin")
    if origin is not None and origin not in app.origins:
        return 403, "app.refused.other_site"
    site = headers.get("Sec-Fetch-Site")
    if site is not None and site not in ("same-origin", "none"):
        return 403, "app.refused.other_site"
    if path == "/open" and method == "GET":
        return None
    cookie = http.cookies.SimpleCookie()
    try:
        cookie.load(headers.get("Cookie", ""))
    except http.cookies.CookieError:
        return 403, "app.refused.session"
    session = cookie.get(COOKIE)
    if session is None or not hmac.compare_digest(session.value.encode(), app.token.encode()):
        return 403, "app.refused.session"
    if method in CHANGES:
        if headers.get("X-MeetingTool") != "1":
            return 403, "app.refused.change_page"
        if method == "POST" and headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            return 415, "app.refused.json_only"
    elif method not in ("GET", "HEAD"):
        return 405, "app.refused.method"
    return None


def _segments(path):
    parts = [unquote(part) for part in path.split("/")[1:]]
    if any(part in ("", ".", "..") or "/" in part or "\\" in part for part in parts) and path != "/":
        raise library.NotFound(path)
    return parts if path != "/" else []


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "MeetingTool"
    sys_version = ""

    def log_message(self, *args):
        pass

    @property
    def app(self):
        return self.server.app

    def view(self, session=True):
        """What every screen needs from the settings: the application's
        language and, for a request of the session, the company (a request
        refused before the session is checked learns nothing of the data
        folder but its language)."""
        language = company.language(self.app.data_dir, self.app.default_language)
        if not session:
            return pages.View(language)
        owner = company.company(self.app.data_dir)
        return pages.View(language, owner.name, owner.logo is not None)

    # ── Answers ──────────────────────────────────────────────────────────────

    def _send(self, status, body, content_type, extra=()):
        self.send_response(status)
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _html(self, text, status=200, extra=()):
        self._send(status, text.encode("utf-8"), "text/html; charset=utf-8", extra)

    def _json(self, data, status=200):
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status, message, session=True):
        """Answer with what failed, in the application's language: `message`
        is a texts.Message (what came from outside it goes as `detail`), or
        text said as it is."""
        view = self.view(session)
        text, details = texts.said(message, view.language)
        if self.path.startswith("/api/"):
            self._json({"error": text, "detail": details}, status)
        else:
            self._html(pages.message_page(view, view.say("app.error.cannot_show"), text, details), status)

    def _file(self, path, download_name=None):
        if path.name in company.LOGO_TYPES:
            self._send(200, path.read_bytes(), company.LOGO_TYPES[path.name])
        elif path.suffix == ".docx":
            self._send(200, path.read_bytes(), DOCX_TYPE, [("Content-Disposition", attachment(download_name or path.name))])
        else:
            self._send(200, path.read_bytes(), "image/jpeg")

    # ── Dispatch ─────────────────────────────────────────────────────────────

    def _handle(self):
        self._body_read = False
        address = urlsplit(self.path)
        refused = refusal(self.app, self.client_address[0], self.command, address.path, self.headers)
        if refused is not None:
            self._discard_body()
            return self._error(refused[0], texts.Message(refused[1]), session=False)
        try:
            if self.command in ("GET", "HEAD"):
                self._get(address)
            elif self.command == "POST":
                self._post(address.path, self._read_json())
            elif self.command == "PUT":
                self._put(address.path, parse_qs(address.query))
            else:
                raise library.NotFound(address.path)
        except library.NotFound:
            self._error(404, texts.Message("app.not_found"))
        except Refused as error:
            self._discard_body()
            self._error(error.status, error.message)
        except texts.Failure as error:
            self._error(400, error.message)
        except Exception as error:  # the page says what failed; the server keeps running
            self._error(500, texts.Message("app.unexpected", detail=texts.External(str(error))))

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_OPTIONS = do_PATCH = _handle

    def _discard_body(self):
        """Read and drop what a refused request sent, when it is small, so the
        answer arrives instead of a reset connection; a bigger one is not read,
        and the connection is closed after the answer."""
        self.close_connection = True
        if getattr(self, "_body_read", False):
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if 0 < length <= JSON_LIMIT:
            self.rfile.read(length)
        self._body_read = True

    def _drop(self, length):
        """Read and drop a body that is refused for its size but not huge, so
        that the page gets the reason instead of a cut connection (a reset on
        Windows, the independent review of 5d4c63a, P1-1)."""
        left = length
        while left:
            chunk = self.rfile.read(min(CHUNK, left))
            if not chunk:
                break
            left -= len(chunk)
        self._body_read = True

    def _read_json(self):
        self._body_read = True
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Refused(411, "app.refused.no_length") from None
        if not 0 <= length <= JSON_LIMIT:
            raise Refused(413, "app.refused.too_big")
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            raise Refused(400, "app.refused.not_json") from None
        if not isinstance(data, dict):
            raise Refused(400, "app.refused.not_object")
        return data

    # ── GET ──────────────────────────────────────────────────────────────────

    def _get(self, address):
        app, data_dir = self.app, self.app.data_dir
        path = address.path
        if path == "/open":
            token = parse_qs(address.query).get("token", [""])[0]
            if not hmac.compare_digest(token.encode(), app.token.encode()):
                return self._error(403, texts.Message("app.refused.stale_link"), session=False)
            cookie = f"{COOKIE}={app.token}; Path=/; HttpOnly; SameSite=Strict"
            return self._send(303, b"", "text/plain", [("Location", "/"), ("Set-Cookie", cookie)])
        parts = _segments(path)
        view = self.view()
        if not parts:
            return self._html(pages.projects_page(view, library.projects(data_dir), library.loose(data_dir)))
        head = parts[0]
        if head == "static" and len(parts) == 2 and parts[1] in STATIC_TYPES:
            return self._send(200, (STATIC / parts[1]).read_bytes(), STATIC_TYPES[parts[1]])
        if head == "company" and parts[1:] == ["logo"]:
            logo = company.logo_path(data_dir)
            if logo is None:
                raise library.NotFound(path)
            return self._file(logo)
        if head == "settings" and len(parts) == 1:
            lengths = {name: len(found) if found else 0 for name, found in app.saved_keys().items()}
            try:
                template, problem = app.template_info(data_dir), ""
            except app.report_error as error:
                template, problem = None, error.text(view.language)
            return self._html(pages.settings_page(view, lengths, company.company(data_dir), template, problem,
                                                  self._models(), self._payment(),
                                                  company.caps(data_dir), self._month(view),
                                                  company.caps_problem(data_dir),
                                                  (company.reviews_mode(data_dir), reviews.MOST_AUTOMATIC,
                                                   reviews.way_to_pay(data_dir)["company"]),
                                                  memory_pages.person_block(view, company.person(data_dir),
                                                                            company.PERSON_LIMIT)))
        if path == "/" + EXAMPLE_NAME:
            name = view.say("app.template.example_file")
            return self._send(200, app.example_template(), DOCX_TYPE,
                              [("Content-Disposition", f"attachment; filename=\"{name}\"")])
        if head == "job" and len(parts) == 2 and parts[1] in app.runner.jobs:
            return self._html(pages.job_page(view, parts[1]))
        if head == "api" and parts[1:2] == ["jobs"] and len(parts) == 3 and parts[2] in app.runner.jobs:
            job = app.runner.jobs[parts[2]]
            said = job.as_dict(view.language)
            if said["pause"] is not None:
                said["pause"]["key"] = app.runner.offers_key(job)
            return self._json(said)
        if head == "api" and parts[1:] == ["running"]:
            job = app.runner.running()
            return self._json({"job": job.as_dict(view.language) if job else None})
        if head == "p" and len(parts) >= 2:
            project_id = parts[1]
            project = library.project(data_dir, project_id)
            if len(parts) == 2:
                listed = library.meetings(data_dir, project_id)
                return self._html(pages.project_page(view, project, listed, library.knowledge(data_dir, project_id),
                                                     jobs.kept_runs(data_dir, project_id),
                                                     shared=library.shared_knowledge(data_dir, project_id),
                                                     **self._project_memory(view, project, listed)))
            if len(parts) == 3 and parts[2] in ("findings", "conflicts", "document"):
                return self._get_memory(view, project, parts[2], self._query(address))
            if parts[2:] == ["new"]:
                return self._html(pages.new_meeting_page(view, project, pages.meeting_types(), pages.languages(),
                                                         company.caps(data_dir), self._spent(view, project_id),
                                                         memory_pages.new_meeting_block(
                                                             view, memory.way_to_pay(data_dir)),
                                                         {kind: records.class_of({"meeting_type": kind})
                                                          for kind in pages.meeting_types()}))
            if parts[2] == "m" and len(parts) == 4:
                entry = library.meeting(data_dir, project_id, parts[3])
                record = entry["record"]
                base = f"/p/{quote(project_id)}/m/{quote(record['id'])}/f/"
                return self._html(pages.result_page(view, record["title"], pages.project_crumbs(view, project),
                                                    record, entry["result"], base, f"{project_id}/{record['id']}",
                                                    project_id, media.video(record),
                                                    **self._review(view, project_id, record["id"])))
            if parts[2] == "m" and len(parts) >= 5 and parts[4] in ("review", "edit", "at"):
                return self._get_review(view, reviews.open_meeting(data_dir, project_id, parts[3]), parts[4:],
                                        self._query(address))
            if parts[2] == "m" and len(parts) == 5 and parts[4] in ("findings", "said"):
                meeting = reviews.open_meeting(data_dir, project_id, parts[3])
                if parts[4] == "said":
                    turns, at, second = memory.said_around(meeting, self._query(address).get("second"))
                    return self._html(memory_pages.said_page(
                        view, meeting, turns, at, second, media.video(meeting.record)["state"] in ("there", "changed")))
                held, pays = memory.read(data_dir, project_id), memory.way_to_pay(data_dir)
                asked = not held.searched(meeting.record["id"]) and not held.pending(meeting.record["id"])
                return self._html(memory_pages.meeting_page(
                    view, meeting, held, pays, memory.most_cost(pays, meeting, held) if asked else 0.0))
            if parts[2] == "m" and len(parts) == 6 and parts[4] == "f":
                name = report_name(library.meeting_record(data_dir, project_id, parts[3])["title"]) \
                    if parts[5] == library.REPORT_NAME else None
                return self._file(library.meeting_file(data_dir, project_id, parts[3], parts[5]), name)
        if head == "r" and len(parts) >= 2:
            if len(parts) == 2:
                entry = library.loose_result(data_dir, parts[1])
                return self._html(pages.result_page(view, parts[1], pages.loose_crumbs(view), None, entry["result"],
                                                    f"/r/{quote(parts[1])}/f/", parts[1]))
            if len(parts) == 4 and parts[2] == "f":
                # A result outside a project is named after its folder, as a meeting is after its title.
                name = report_name(parts[1]) if parts[3] == library.REPORT_NAME else None
                return self._file(library.loose_file(data_dir, parts[1], parts[3]), name)
        raise library.NotFound(path)

    @staticmethod
    def _query(address):
        return {name: values[0] for name, values in parse_qs(address.query).items()}

    def _project_memory(self, view, project, listed):
        """What a project's own screen says of its memory; one that cannot
        be read is said, and the meetings are shown all the same."""
        held, problem = memory.readable(self.app.data_dir, project["id"])
        said = f"<p class=\"bad\">{pages.e(problem.text(view.language))}</p>" if problem else ""
        names = {one["record"]["id"]: one for one in listed}
        return {"tabs": memory_pages.tabs(view, project, len(listed), held, "meetings") + said,
                "classes": {name: view.t(memory_pages.CLASS_KEYS[records.class_of(one["record"])]) for name, one in names.items()},
                "findings": {name: memory_pages.meeting_cell(view, project, one["record"], bool(one["result"]), held)
                             for name, one in names.items()},
                "images": {name: memory_pages.images_hint(view, memory.using_images(held, name)) for name in names}
                if held is not None else {}}

    def _get_memory(self, view, project, what, query):
        """The parts of a project that are its memory: /findings, /conflicts and /document."""
        data_dir, project_id = self.app.data_dir, project["id"]
        held, listed = memory.read(data_dir, project_id), store.list_meetings(data_dir, project_id)
        if what == "conflicts":
            return self._html(memory_pages.conflicts_page(view, project, listed, held))
        if what == "document":
            return self._html(memory_pages.document_page(view, project, listed, held, requirements.contents(held)))
        folders = {record["id"]: library.meeting_folder(data_dir, project_id, record) for record in listed}
        frames = {}
        for one in held.findings:
            folder = folders.get(one["source"].get("meeting"))
            frames[one["id"]] = bool(one.get("frame") and folder and library.FRAME_NAME.fullmatch(one["frame"])
                                     and (folder / one["frame"]).is_file())
        return self._html(memory_pages.findings_page(view, project, listed, held, query, frames))

    def _review(self, view, project_id, meeting_id):
        """What a meeting's screen says of its reviews and versions; a
        meeting without a report of its own says nothing."""
        try:
            meeting = reviews.open_meeting(self.app.data_dir, project_id, meeting_id)
            shown = reviews.shown(meeting)
        except library.NotFound:
            return {}
        except ReviewError as error:
            return {"review": f"<section class=\"card\"><p class=\"bad\">{pages.e(error.message.text(view.language))}</p></section>"}
        found = {"review": review_pages.meeting_block(view, meeting, shown), "edit": review_pages.address(meeting, "edit")}
        held, problem = memory.readable(self.app.data_dir, project_id)
        if held is None:
            return found | {"findings": f"<section class=\"card\"><p class=\"bad\">{pages.e(problem.text(view.language))}</p></section>"}
        return found | {"findings": memory_pages.changed_block(view, meeting.project, held, meeting_id)
                        + memory_pages.meeting_block(view, meeting, held),
                        "used": memory_pages.images_hint(view, memory.using_images(held, meeting_id))}

    def _get_review(self, view, meeting, parts, query):
        """The screens under a meeting's: /review, /review/<id>[/image], /edit and /at."""
        if parts == ["at"]:
            return self._send(200, reviews.video_image(meeting, query.get("second")), "image/jpeg")
        if parts == ["edit"]:
            sections, rows = versions.sections(meeting.text), versions.listed(meeting.folder)
            chosen = query.get("section", "")
            editing = int(chosen) if chosen.isascii() and chosen.isdigit() and len(chosen) < 6 else None
            held, _ = memory.readable(self.app.data_dir, meeting.project["id"])
            return self._html(review_pages.edit_page(
                view, meeting, sections, rows, versions.changed_outside(meeting.folder, rows),
                editing if editing is not None and editing < len(sections) else None,
                memory_pages.changed_block(view, meeting.project, held, meeting.record["id"]) if held is not None else ""))
        if parts == ["review"]:
            if not query.get("alert") and not query.get("from"):
                question = " ".join(query.get("ask", "").split())[:proposal.QUESTION_CHARS]
                if not question:
                    raise ReviewError("review.needs_question")
                return self._html(review_pages.moments_page(view, meeting, question, reviews.moments(meeting, question)))
            asked, turns, pays = reviews.choose(meeting, query), meeting.turns, reviews.way_to_pay(self.app.data_dir)
            cost, agreed = (reviews.most_cost(pays, meeting, asked, turns),
                            reviews.agreed(self.app.data_dir, meeting, asked, turns))
            return self._html(review_pages.confirm_page(
                view, meeting, asked, versions.sections(meeting.text), reviews.said_at(turns, asked.second), pays,
                cost, agreed, media.video(meeting.record)["state"] in ("there", "changed")))
        if parts[0] == "review" and len(parts) in (2, 3):
            review, image = reviews.review_of(meeting, parts[1]), proposal.image(meeting.folder, parts[1])
            if len(parts) == 2:
                return self._html(review_pages.result_page(view, meeting, review, image is not None,
                                                           len(versions.listed(meeting.folder))))
            if parts[2] == "image" and image is not None:
                return self._file(image)
        raise library.NotFound("/".join(parts))

    def _models(self):
        """What Settings shows of the models: the one of each task, and what
        the last search found."""
        data_dir = self.app.data_dir
        return {"chosen": {task: company.task_model(data_dir, task) for task in models.TASKS},
                "found": company.models_found(data_dir), "lost": company.lost(data_dir)}

    def _payment(self):
        """What Settings shows of how the AI is paid; Codex is looked for only
        when the way chosen uses it."""
        chosen = company.payment(self.app.data_dir)
        return {"chosen": chosen, "training_off": company.training_off(self.app.data_dir),
                "status": self.app.runner.codex.status() if chosen in ("combined", "chatgpt") else None}

    def _month(self, view):
        """What Settings shows of this month's spending."""
        found = {"month": spending.this_month(), "projects": []}
        names = {project["id"]: project["name"] for project in library.projects(self.app.data_dir)}
        try:
            lines = spending.month(self.app.data_dir, found["month"])
            spending.used_by(self.app.data_dir, "")  # another month's record that is damaged stops what pays too
        except spending.SpendingError as error:
            return found | {"problem": error.text(view.language)}
        found["projects"] = sorted(((names.get(project, project), line) for project, line in lines.items()),
                                   key=lambda row: (-row[1]["spent"], row[0]))
        return found

    def _spent(self, view, project_id):
        try:
            return spending.month(self.app.data_dir).get(project_id, {"spent": 0.0})["spent"]
        except spending.SpendingError as error:
            return error.text(view.language)

    # ── POST ─────────────────────────────────────────────────────────────────

    def _post(self, path, data):
        app, data_dir = self.app, self.app.data_dir
        if path == "/api/projects":
            name, client = data.get("name", ""), data.get("client", "")
            if not isinstance(name, str) or not isinstance(client, str):
                raise jobs.JobError("app.request.project_not_text")
            record = store.create_project(data_dir, name, client)
            return self._json({"id": record["id"]})
        if path == "/api/project/context":
            project_id, context = data.get("project", ""), data.get("context", "")
            if not isinstance(project_id, str) or not isinstance(context, str):
                raise jobs.JobError("app.request.context_not_text")
            library.project(data_dir, project_id)  # NotFound for a project that does not exist
            store.set_context(data_dir, project_id, context)
            return self._json({"saved": True})
        if path == "/api/key":
            provider = app.key_provider(data.get("provider", "gemini"))
            key = data.get("key", "")
            if not isinstance(key, str) or not key.strip():
                raise jobs.JobError("app.key.paste")
            gemini.check_key(key.strip())
            if provider is providers.GEMINI:
                app.save_key(key.strip())
            else:
                app.save_key(key.strip(), provider.key_name)
            return self._json({"saved": True})
        if path == "/api/key/delete":
            provider = app.key_provider(data.get("provider", "gemini"))
            deleted = app.delete_key() if provider is providers.GEMINI else app.delete_key(provider.key_name)
            return self._json({"deleted": bool(deleted)})
        if path == "/api/models":
            company.set_models(data_dir, {task: data[task] for task in models.TASKS if task in data})
            return self._json({"saved": True})
        if path == "/api/models/recommended":
            company.recommended_models(data_dir)
            return self._json({"saved": True})
        if path == "/api/models/find":
            if app.runner.running():
                raise jobs.JobError("app.run.busy")
            company.find_models(data_dir, app.read_key, app.fetch_models, app.runner.idle)
            return self._json({"found": True})
        if path == "/api/caps":
            company.set_caps(data_dir, data)
            return self._json({"caps": company.caps(data_dir)})
        if path == "/api/payment":
            company.set_payment(data_dir, data.get("payment"))
            return self._json({"payment": data["payment"]})
        if path == "/api/reviews":
            company.set_reviews_mode(data_dir, data.get("reviews"))
            return self._json({"saved": True})
        if path == "/api/review/offset":
            return self._json({"offset": reviews.set_offset(data_dir, data.get("project"), data.get("meeting"),
                                                            data.get("offset"))})
        if path == "/api/review/start":
            return self._json({"job": app.runner.start(reviews.check_request(data, data_dir)).id})
        if path == "/api/review/accept":
            return self._json({"version": reviews.accept(data_dir, data)})
        if path == "/api/review/discard":
            reviews.discard(data_dir, data)
            return self._json({"discarded": True})
        if path == "/api/report/section":
            return self._json({"version": reviews.save_section(data_dir, data)})
        if path in MEMORY_CHANGES:
            MEMORY_CHANGES[path](data_dir, data)
            return self._json({"saved": True})
        if path == "/api/findings/search":
            return self._json({"job": app.runner.start(memory.check_request(data, data_dir)).id})
        if path == "/api/person":
            company.set_person(data_dir, data.get("name"))
            return self._json({"saved": True})
        if path == "/api/chatgpt/check":
            return self._json({"state": app.runner.codex.status(fresh=True).state})
        if path == "/api/chatgpt/training":
            company.set_training_off(data_dir, data.get("training_off"))
            return self._json({"training_off": company.training_off(data_dir)})
        if path == "/api/job/decide":
            app.runner.decide(data.get("job"), data.get("choice"), data.get("question"))
            return self._json({"decided": True})
        if path == "/api/template/remove":
            return self._json({"removed": app.remove_template(data_dir)})
        if path == "/api/company":
            return self._json({"name": company.set_company_name(data_dir, data.get("name", ""))})
        if path == "/api/logo/remove":
            return self._json({"removed": company.remove_logo(data_dir)})
        if path == "/api/language":
            company.set_language(data_dir, data.get("language"))
            return self._json({"language": data["language"]})
        if path == "/api/kept/discard":
            app.runner.discard(data.get("project"), data.get("run"))
            return self._json({"discarded": True})
        if path == "/api/process":
            try:
                request = jobs.check_request(data, data_dir, app.uploads, pages.meeting_types(), pages.languages(),
                                             app.videos)
                over, allowed = jobs.over_the_month(data_dir, request, data.get("over_the_month"))
                if over:  # nothing was sent: the page asks, and sends it all again if the person allows it
                    app.uploads.discard([data.get("transcript"), data.get("notes")])
                    return self._json({"over": [cap.as_dict() for cap in over]})
                request["over_the_month"] = allowed
                job = app.runner.start(request)
            except (jobs.JobError, chatgpt.ChannelError, media.MediaError, spending.SpendingError,
                    company.SettingsError):
                app.uploads.discard([data.get("transcript"), data.get("notes")])
                raise
            return self._json({"job": job.id})
        if path == "/api/video/choose":
            chosen = app.videos.pick(self.view().say("app.video.choose_title"))
            return self._json({"video": app.videos.add(chosen) if chosen else "", "path": str(chosen or "")})
        if path in ("/api/meeting/video", "/api/meeting/video/same", "/api/images/delete"):
            project_id, meeting_id = data.get("project"), data.get("meeting")
            if not isinstance(project_id, str):
                raise library.NotFound(path)
            if path == "/api/images/delete":
                media.delete_images(data_dir, project_id, data.get("meetings"))
                return self._json({"deleted": True})
            library.meeting_record(data_dir, project_id, meeting_id)  # NotFound before a dialog is opened
            if path == "/api/meeting/video/same":
                media.accept_video(data_dir, project_id, meeting_id)
                return self._json({"changed": True})
            chosen = app.videos.pick(self.view().say("app.video.choose_title"))
            if chosen:
                media.set_video(data_dir, project_id, meeting_id, chosen)
            return self._json({"changed": bool(chosen)})
        if path == "/api/open":
            target = data.get("target", "")
            if not isinstance(target, str):
                raise library.NotFound(path)
            parts = target.split("/")
            if len(parts) == 3 and parts[1] == "document":  # the project's requirements
                library.project(data_dir, parts[0])
                word = requirements.word(data_dir, parts[0], parts[2])
                if word is None:
                    raise library.NotFound(target)
                app.opener(word)
                return self._json({"opened": True})
            if len(parts) == 3:  # a version of a meeting's report
                meeting = reviews.open_meeting(data_dir, parts[0], parts[1])
                word = versions.word_of(meeting.folder, int(parts[2])) if re.fullmatch(r"[0-9]{1,4}", parts[2]) else None
                if word is None:
                    raise library.NotFound(target)
                app.opener(word)
                return self._json({"opened": True})
            report = (library.meeting_file(data_dir, parts[0], parts[1], library.REPORT_NAME) if len(parts) == 2
                      else library.loose_file(data_dir, parts[0], library.REPORT_NAME))
            app.opener(report)
            return self._json({"opened": True})
        raise library.NotFound(path)

    # ── PUT ──────────────────────────────────────────────────────────────────

    def _put(self, path, query):
        app = self.app
        kind = SETTING_UPLOADS[path] if path in SETTING_UPLOADS else (
            query.get("kind", [""])[0] if path == "/api/upload" else None)
        if kind not in UPLOAD_LIMITS or (path == "/api/upload" and kind in SETTING_UPLOADS.values()):
            raise library.NotFound(path)
        name = query.get("name", [""])[0]
        suffix = Path(name).suffix.lower()
        if kind == "logo" and suffix == ".svg":
            raise Refused(415, "app.logo.svg")
        if suffix not in UPLOAD_SUFFIXES[kind]:
            raise Refused(415, "app.refused.bad_file", kinds=", ".join(UPLOAD_SUFFIXES[kind]))
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Refused(411, "app.refused.no_file_length") from None
        if kind == "logo" and length > UPLOAD_LIMITS[kind]:
            if length <= LOGO_DROP_LIMIT:
                self._drop(length)
            raise Refused(413, "app.logo.too_big")
        if not 0 < length <= UPLOAD_LIMITS[kind]:
            raise Refused(413, "app.refused.empty_or_big")
        target = app.uploads.new_path(suffix)
        self._body_read = True  # from here on, a failure closes the connection
        try:
            with open(target, "wb") as handle:
                left = length
                while left:
                    chunk = self.rfile.read(min(CHUNK, left))
                    if not chunk:
                        raise Refused(400, "app.refused.cut")
                    handle.write(chunk)
                    left -= len(chunk)
            if kind == "template":
                app.set_template(target, app.data_dir, name=name)
                return self._json({"template": Path(name).name})
            if kind == "logo":
                company.set_logo(app.data_dir, target.read_bytes(), name)
                return self._json({"logo": True})
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        finally:
            if kind in SETTING_UPLOADS.values():
                target.unlink(missing_ok=True)
        return self._json({"upload": target.name})


class Server(http.server.ThreadingHTTPServer):
    """No other process may take the same port while this one holds it
    (Windows lets one with SO_REUSEADDR do so)."""

    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class DataFolderInUse(texts.Failure):
    """Another MeetingTool application holds this data folder."""


class DataFolderLock:
    """One application per data folder: the lock is held by an open file for
    the life of the process, and the system drops it when the process ends,
    however it ends."""

    NAME = ".meetingtool-app.lock"

    def __init__(self, data_dir):
        self.path = Path(data_dir) / self.NAME
        self.handle = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise DataFolderInUse("app.data_folder_in_use", folder=str(self.path.parent)) from None
        self.handle = handle
        return self

    def release(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None


class App:
    """The server and what it needs. Everything that touches the key, Gemini or
    the machine can be replaced, so the tests need no key and no network."""

    def __init__(self, data_dir, *, port=0, token=None, read_key=None, save_key=None, delete_key=None,
                 endpoint=gemini.ENDPOINT, sleep=time.sleep, retry_delays=None, opener=None,
                 default_language=texts.DEFAULT_LANGUAGE, endpoints=None, codex=None, choose_video=None,
                 fetch_models=None):
        from meetingtool.reading import credentials
        from meetingtool.report import document

        self.data_dir = store.check_data_dir(Path(data_dir))
        providers.use(models.load(self.data_dir))
        self.fetch_models = fetch_models or models.get
        # The language until someone chooses one in Settings: the installer's, in the window (WI18).
        self.default_language = default_language
        self.token = token or secrets.token_urlsafe(32)
        self.read_key = read_key or credentials.read_key
        self.save_key = save_key or credentials.save_key
        self.delete_key = delete_key or credentials.delete_key
        self.report_error = document.ReportError
        self.template_info, self.set_template = document.template_info, document.set_template
        self.remove_template, self.example_template = document.remove_template, document.example_template
        self.opener = opener or open_with_the_system
        self.uploads = jobs.Uploads(self.data_dir)
        self.videos = media.Videos(self.data_dir, choose_video)
        self.runner = jobs.Runner(self.data_dir, self.read_key, endpoint=endpoint, sleep=sleep,
                                  retry_delays=retry_delays, endpoints=endpoints, codex=codex)
        self.httpd = Server((HOST, port), Handler)
        self.httpd.app = self
        self.port = self.httpd.server_address[1]
        self.hosts = {f"{HOST}:{self.port}", f"localhost:{self.port}"}
        self.origins = {f"http://{host}" for host in self.hosts}
        self.thread = None

    def saved_keys(self):
        """Each provider's saved key (or None), by provider name: Gemini's
        through the credential functions' default, the others by name."""
        return {name: self.read_key() if provider is providers.GEMINI else self.read_key(provider.key_name)
                for name, provider in providers.PROVIDERS.items()}

    @staticmethod
    def key_provider(name):
        if not isinstance(name, str) or name not in providers.PROVIDERS:
            raise jobs.JobError("app.key.unknown_provider", value=str(name)[:40])
        return providers.PROVIDERS[name]

    @property
    def url(self):
        return f"http://{HOST}:{self.port}"

    @property
    def launch_url(self):
        return f"{self.url}/open?token={self.token}"

    def start(self):
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def open_with_the_system(path):
    if not hasattr(os, "startfile"):
        raise jobs.JobError("app.open.windows_only")
    os.startfile(str(path))  # nosec: a report of the data folder, found by identifiers


def serve(data_dir=None, port=0, open_browser=True):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    data_dir = Path(data_dir or store.default_data_dir())
    language = company.language(data_dir)  # the application's window speaks the application's language

    def say(key, **params):
        return texts.Message(key, **params).text(language)

    def fail(error):
        text, details = texts.said(texts.outside(error), language)
        print(say("app.console.error", error=text), file=sys.stderr)
        for detail in details:
            print(say("app.detail", detail=detail), file=sys.stderr)
        return 2

    try:
        store.check_data_dir(data_dir)
        lock = DataFolderLock(data_dir).acquire()
    except (store.ProjectError, DataFolderInUse, OSError) as error:
        return fail(error)
    try:
        # What a session closed during a run, or its unused uploads, left.
        jobs.clear_leftovers(data_dir)
        app = App(data_dir, port=port)
    except (store.ProjectError, OSError) as error:
        lock.release()
        return fail(error)
    print(say("app.console.open", url=app.url))
    print(say("app.console.paste", url=app.launch_url))
    print(say("app.console.keep"), flush=True)  # a console that is not a terminal would keep them
    if open_browser:
        webbrowser.open(app.launch_url)
    try:
        app.httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.httpd.server_close()
        lock.release()
    return 0
