"""The screens, as HTML. Everything that comes from a file (a summary written
by Gemini from a client's meeting, a project's name, the company's name) is
escaped before it is placed; the pages carry no inline script, and the
actions are done by static/app.js.

Every text of a screen is an entry of meetingtool.texts, in the language the
application is set to (INGOL D-188, WI17): a View says them. The texts the
page's script needs (those whose key starts with "js.") travel with the page,
in the data-texts attribute of its body."""

import html
import json
import re
from urllib.parse import quote

from meetingtool import __version__, models, spending, texts
from meetingtool.app.jobs import NOTES_BY_LIMIT, STAGE_KEYS
from meetingtool.projects.store import CONTEXT_LIMIT
from meetingtool.summary import providers, writer

EXAMPLE_NAME = "plantilla-de-ejemplo.docx"
BRAND = "MeetingTool"
FIELD_KEYS = {"client": "app.field.client", "project": "app.field.project", "meeting": "app.field.meeting",
              "date": "app.field.date", "type": "app.field.type"}
TYPE_KEYS = {"presale": "app.type.presale", "negotiation": "app.type.negotiation",
             "requirements": "app.type.requirements", "kickoff": "app.type.kickoff", "status": "app.type.status",
             "technical": "app.type.technical", "training": "app.type.training", "discovery": "app.type.discovery"}
FORMAT_KEYS = {"summary": "app.format.summary", "qa": "app.format.qa"}
STATE_KEYS = {"pending": "app.state.pending", "running": "app.state.running", "done": "app.state.done",
              "skipped": "app.state.skipped", "failed": "app.state.failed"}
TESTED_KEYS = {"tested": "app.model.tested", "untested": "app.model.untested"}
NEWS_KEYS = {"best": "app.model.news.best", "tested": "app.model.news.tested"}
FAILED_KEYS = {"refused": "app.cost.refused", "unanswered": "app.cost.unanswered", "failed": "app.cost.failed"}
MONTH_KEYS = ("app.month.1", "app.month.2", "app.month.3", "app.month.4", "app.month.5", "app.month.6", "app.month.7",
              "app.month.8", "app.month.9", "app.month.10", "app.month.11", "app.month.12")
LANGUAGE_KEYS = {"es": "app.language.es", "en": "app.language.en"}
DROPPED_KEYS = {("index", True): "app.template.dropped_index_one", ("index", False): "app.template.dropped_index",
                ("marker", True): "app.template.dropped_marker_one", ("marker", False): "app.template.dropped_marker"}

_HEADING = re.compile(r"^(#{1,6})\s*(\S(?:.*[^\s#])?)[\s#]*$")
_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_NUMBERED = re.compile(r"^(\s*)\d+[.)]\s+(.*)$")
_RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_SEPARATOR = re.compile(r"[\s:|-]+")
_FRAME = re.compile(r"\[(frame_\d+_t(\d{2})-(\d{2})-(\d{2})\.jpg)\]")


def e(value):
    return html.escape(str(value), quote=True)


class View:
    """What every screen needs: the language it speaks and the company it
    shows (a name, and whether there is a logo)."""

    def __init__(self, language=texts.DEFAULT_LANGUAGE, company_name="", has_logo=False):
        self.language = language if language in texts.LANGUAGES else texts.DEFAULT_LANGUAGE
        self.company_name = company_name or ""
        self.has_logo = has_logo

    def say(self, key, **params):
        """An entry as plain text, not escaped."""
        return texts.Message(key, **params).text(self.language)

    def t(self, key, **params):
        """An entry, escaped for a page."""
        return e(self.say(key, **params))

    def markup(self, key, **params):
        """An entry that holds markup of its own: the data is escaped, the
        entry is not."""
        return self.say(key, **{name: _Markup(e(value)) for name, value in params.items()})

    def name(self, keys, value, fallback="—"):
        """The name of a known value (a type, a format...), or the fallback."""
        return self.say(keys[value]) if value in keys else fallback

    def money(self, value):
        if 0 < value < 0.005:
            return "<" + self.money(0.01)
        text = f"US${value:,.2f}"
        if self.language == "es":
            text = text.replace(",", "_").replace(".", ",").replace("_", ".")
        return text

    def day(self, utc):
        """'2026-09-30T12:57:00Z' as its language writes a day; '?' for a
        record edited by hand."""
        try:
            year, month, day = (int(part) for part in utc[:10].split("-"))
        except ValueError:
            return "?"
        return self.say("app.day", day=day, month=month, year=year)

    def script_texts(self):
        """The entries the page's script says, as they are written: it puts
        their data in ({percent}...) itself."""
        return json.dumps({key: text for key, text in texts.catalog(self.language).items() if key.startswith("js.")},
                          ensure_ascii=False)


class _Markup(texts.External):
    """Escaped data for an entry that holds markup: placed as it is."""


def clock(hours, minutes, seconds):
    hours = int(hours)
    return f"{hours}:{minutes}:{seconds}" if hours else f"{int(minutes)}:{seconds}"


def _inline(view, text, frame_url, seen):
    escaped = e(text)
    escaped = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", escaped)
    escaped = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)\*(?!\w)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)

    def frame(match):
        name = match.group(1)
        if frame_url is None or name not in frame_url:
            return match.group(0)
        if name not in seen and frame_url[name]:  # one deleted is named, with nothing to show
            seen.append(name)
        return f'<span class="frame-ref">[{view.t("app.frame.mention", clock=clock(*match.groups()[1:]))}]</span>'

    return _FRAME.sub(frame, escaped)


def markdown(view, text, frame_url=None):
    """A summary's Markdown as HTML: headings, lists, tables, rules and
    paragraphs, with each named frame after the block that first names it
    (as in the Word report). `frame_url` maps a frame's name to its address;
    a frame not in it stays as text, and one whose address is "" is named by
    its minute without an image."""
    out, paragraph, lists, table, shown = [], [], [], [], []

    def figures(names):
        placed = []
        for name in names:
            if name not in shown:
                shown.append(name)
                minute = clock(*_FRAME.fullmatch(f"[{name}]").groups()[1:])
                placed.append(f'<figure><img src="{e(frame_url[name])}" '
                              f'alt="{view.t("app.frame.mention", clock=minute)}" loading="lazy">'
                              f"<figcaption>{view.t('app.frame.caption', clock=minute)}</figcaption></figure>")
        return "".join(placed)

    def block(open_tag, inner_lines, close_tag, joiner="<br>"):
        seen = []
        inner = joiner.join(_inline(view, line, frame_url, seen) for line in inner_lines)
        return f"{open_tag}{inner}{close_tag}", figures(seen)

    def close_paragraph():
        if paragraph:
            html_block, placed = block("<p>", paragraph, "</p>")
            out.append(html_block + placed)
            paragraph.clear()

    def close_lists(depth=0):
        while len(lists) > depth:
            out.append(f"</{lists.pop()}>")

    def close_table():
        if not table:
            return
        header = len(table) > 1 and _SEPARATOR.fullmatch(table[1])
        rows = [row for row in table if not _SEPARATOR.fullmatch(row)]
        seen, cells_html = [], []
        for number, row in enumerate(rows):
            tag = "th" if number == 0 and header else "td"
            cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
            cells_html.append("<tr>" + "".join(f"<{tag}>{_inline(view, c, frame_url, seen)}</{tag}>" for c in cells)
                              + "</tr>")
        out.append('<div class="table"><table>' + "".join(cells_html) + "</table></div>" + figures(seen))
        table.clear()

    for line in text.splitlines():
        if line.strip().startswith("|"):
            close_paragraph()
            close_lists()
            table.append(line)
            continue
        close_table()
        heading, bullet, numbered = _HEADING.match(line), _BULLET.match(line), _NUMBERED.match(line)
        if not line.strip():
            close_paragraph()
        elif heading and not line.startswith(" "):
            close_paragraph()
            close_lists()
            level = min(len(heading.group(1)) + 1, 6)
            html_block, placed = block(f"<h{level}>", [heading.group(2)], f"</h{level}>")
            out.append(html_block + placed)
        elif _RULE.fullmatch(line):
            close_paragraph()
            close_lists()
            out.append("<hr>")
        elif bullet or numbered:
            close_paragraph()
            match = bullet or numbered
            tag = "ul" if bullet else "ol"
            depth = min(len(match.group(1).expandtabs(4)) // 2, 3) + 1
            close_lists(depth)
            if len(lists) == depth and lists[-1] != tag:
                close_lists(depth - 1)
            while len(lists) < depth:
                out.append(f"<{tag}>")
                lists.append(tag)
            html_block, placed = block("<li>", [match.group(2)], "")
            out.append(html_block + placed + "</li>")
        else:
            close_lists()
            paragraph.append(line.strip())
    close_paragraph()
    close_table()
    close_lists()
    return "\n".join(out)


def layout_page(view, title, body, active=""):
    nav = "".join(f'<a href="{href}"{" class=active" if active == key else ""}>{view.t(label)}</a>'
                  for key, href, label in (("projects", "/", "app.nav.projects"),
                                           ("settings", "/settings", "app.nav.settings")))
    company = ""
    if view.has_logo:
        company += '<img class="logo" src="/company/logo" alt="">'
    if view.company_name:
        company += f'<span class="company">{e(view.company_name)}</span>'
    brand = f'<span class="product">{BRAND}</span>' if company else BRAND
    tab = " · ".join(part for part in (title, view.company_name, BRAND) if part)
    return (f"<!doctype html>\n<html lang=\"{view.language}\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{e(tab)}</title><link rel=\"stylesheet\" href=\"/static/style.css\">"
            "<script src=\"/static/app.js\" defer></script></head>"
            f"<body data-texts=\"{e(view.script_texts())}\">"
            f"<header><a class=\"brand\" href=\"/\">{company}{brand}</a><nav>{nav}</nav></header>"
            "<div id=\"running\" class=\"banner\" hidden></div>"
            f"<main>{body}</main><footer>{view.t('app.footer')} "
            f"<span class=\"version\">{view.t('app.version', version=__version__)}</span></footer></body></html>")


def _result_cells(view, result):
    if not result:
        return "<td>—</td><td>—</td>"
    run = result.get("run") or {}
    cost = "—"
    if isinstance(run.get("cost_usd"), (int, float)):
        cost = e(_known(view, {name: run[name] for name in ("cost_usd", "unknown_usd") if spending.amount(run.get(name))}))
    return f"<td>{e(view.name(FORMAT_KEYS, result['format']))}</td><td>{cost}</td>"


def projects_page(view, projects, loose):
    rows = "".join(
        f'<tr><td><a href="/p/{quote(p["id"])}">{e(p["name"])}</a></td><td>{e(p.get("client") or "—")}</td></tr>'
        for p in projects) or f'<tr><td colspan="2" class="empty">{view.t("app.projects.none")}</td></tr>'
    body = (f"<h1>{view.t('app.projects.title')}</h1><table class=\"list\"><tr><th>{view.t('app.col.project')}</th>"
            f"<th>{view.t('app.col.client')}</th></tr>{rows}</table>"
            f"<section class=\"card\"><h2>{view.t('app.projects.new')}</h2>"
            "<form data-api=\"/api/projects\" data-then=\"project\">"
            f"<label>{view.t('app.projects.name')} <input name=\"name\" required maxlength=\"120\"></label>"
            f"<label>{view.t('app.projects.client')} <input name=\"client\" maxlength=\"120\"></label>"
            f"<button type=\"submit\">{view.t('app.projects.create')}</button>"
            "<p class=\"message\" role=\"status\"></p></form></section>")
    if loose:
        items = "".join(
            f'<tr><td><a href="/r/{quote(item["name"])}">{e(item["name"])}</a></td>'
            f'{_result_cells(view, item["result"])}</tr>' for item in loose)
        body += (f"<section><h2>{view.t('app.loose.title')}</h2><p class=\"hint\">{view.t('app.loose.hint')}</p>"
                 f"<table class=\"list\"><tr><th>{view.t('app.col.folder')}</th><th>{view.t('app.col.format')}</th>"
                 f"<th>{view.t('app.col.cost')}</th></tr>{items}</table></section>")
    return layout_page(view, view.say("app.projects.title"), body, "projects")


def _kept_block(view, project, kept):
    """What failed runs kept of what was paid (WI20), each with a button to
    discard it."""
    if not kept:
        return ""
    rows = "".join(
        f'<tr><td>{e(k["date"])}</td><td>{e(k["title"])}</td><td>{e(view.name(FORMAT_KEYS, k["format"]))}'
        f'{" · " + view.t("app.use.conversation") if k.get("use") == "conversation" else ""}</td>'
        f'<td>{e(view.name(STAGE_KEYS, k["failed_stage"]))}</td>'
        f'<td>{e(_known(view, {"cost_usd": k["paid_usd"], "unknown_usd": k["unknown_usd"]}))}</td>'
        f'<td><form data-api="/api/kept/discard" data-confirm="{view.t("app.kept.confirm", title=k["title"])}">'
        f'<input type="hidden" name="project" value="{e(project["id"])}">'
        f'<input type="hidden" name="run" value="{e(k["run"])}">'
        f'<button type="submit">{view.t("app.kept.discard")}</button><p class="message" role="status"></p>'
        "</form></td></tr>" for k in kept)
    return (f"<section><h2>{view.t('app.kept.title')}</h2><p class=\"hint\">{view.t('app.kept.hint')}</p>"
            f"<table class=\"list\"><tr><th>{view.t('app.col.date')}</th><th>{view.t('app.col.meeting')}</th>"
            f"<th>{view.t('app.col.format')}</th><th>{view.t('app.col.stage')}</th><th>{view.t('app.col.paid')}</th>"
            f"<th></th></tr>{rows}</table></section>")


def project_page(view, project, meetings, knowledge, kept=(), *, shared="", tabs="", classes=None, findings=None,
                 images=None):
    """A project's meetings and what it has besides. `tabs` are its parts
    (memory_pages.tabs); `classes`, `findings` and `images` say, by meeting,
    its class, its findings and what deleting its images takes from them."""
    pid, classes, findings = quote(project["id"]), classes or {}, findings or {}
    rows = "".join(
        f'<tr><td>{e(view.day(m["record"]["date"]))}</td><td><a href="/p/{pid}/m/{quote(m["record"]["id"])}">'
        f'{e(m["record"]["title"])}</a></td><td>{classes.get(m["record"]["id"], "—")}</td>'
        f'<td>{findings.get(m["record"]["id"], "—")}</td></tr>' for m in meetings) \
        or f'<tr><td colspan="4" class="empty">{view.t("app.project.no_meetings")}</td></tr>'
    body = (f"<p class=\"crumbs\"><a href=\"/\">{view.t('app.nav.projects')}</a> ›</p><h1>{e(project['name'])}</h1>"
            f"<p class=\"hint\">{view.t('app.project.client', client=project.get('client') or '—')}</p>{tabs}"
            f"<p><a class=\"button\" href=\"/p/{pid}/new\">{view.t('app.project.new_meeting')}</a></p>"
            f"<table class=\"list meetings\"><tr><th>{view.t('app.col.date')}</th>"
            f"<th>{view.t('app.col.meeting')}</th><th>{view.t('app.col.class')}</th>"
            f"<th>{view.t('app.col.findings')}</th></tr>{rows}</table>"
            f"<p class=\"hint\">{view.t('app.findings.what')}</p>"
            f"{_kept_block(view, project, kept)}"
            f"{_images_block(view, project, meetings, images or {})}"
            f"{_context_block(view, project)}"
            f"<section><h2>{view.t('app.project.knowledge')}</h2>"
            f"<p class=\"hint\">{view.t('app.project.knowledge_hint')}</p>"
            f"<details><summary>{view.t('app.project.knowledge_shared')}</summary>"
            f"<p class=\"hint\">{view.t('app.project.knowledge_shared_hint')}</p>"
            f"<div class=\"summary knowledge\">{markdown(view, shared)}</div></details>"
            f"<div class=\"summary knowledge\">{markdown(view, knowledge)}</div></section>")
    return layout_page(view, project["name"], body, "projects")


def _images_block(view, project, meetings, used):
    """What the meetings' images take, and which to delete (WI-3.0.0-3)."""
    held = [m for m in meetings if m["result"] and m["result"]["frames_total"]]
    if not held:
        return ""
    rows = "".join(
        f'<tr><td><input type="checkbox" name="meetings" value="{e(m["record"]["id"])}" data-list="1" '
        f'data-mb="{m["result"]["images_mb"]}" aria-label="{e(m["record"]["title"])}"></td>'
        f'<td>{e(m["record"]["date"])}</td><td>{e(m["record"]["title"])}{used.get(m["record"]["id"], "")}</td>'
        f'<td>{m["result"]["frames_total"]}</td>'
        f'<td>{view.t("app.images.mb", mb=m["result"]["images_mb"])}</td></tr>' for m in held)
    total = view.t("app.images.total_one" if len(held) == 1 else "app.images.total", count=len(held),
                   mb=sum(m["result"]["images_mb"] for m in held))
    return (f"<section class=\"card\"><h2>{view.t('app.images.space')}</h2><p>{total}</p>"
            f"<form id=\"images\" data-api=\"/api/images/delete\">"
            f"<input type=\"hidden\" name=\"project\" value=\"{e(project['id'])}\">"
            f"<table class=\"list images\"><tr><th></th><th>{view.t('app.col.date')}</th><th>{view.t('app.col.meeting')}</th>"
            f"<th>{view.t('app.images.title')}</th><th>{view.t('app.col.space')}</th></tr>{rows}</table>"
            f"<p class=\"actions\"><button type=\"submit\" class=\"danger\" disabled>{view.t('app.images.delete')}</button>"
            "<span class=\"message\" role=\"status\"></span></p>"
            f"<p class=\"hint\">{view.t('app.images.space_hint')}</p></form></section>")


def _media_block(view, record, result, project_id, video, used=""):
    """A meeting's video and images (WI-3.0.0-3): where the video is, and the
    images it kept, to delete."""
    ids = (f'<input type="hidden" name="project" value="{e(project_id)}">'
           f'<input type="hidden" name="meeting" value="{e(record["id"])}">')

    def button(address, key):
        return (f'<form data-api="{address}">{ids}<button type="submit" class="secondary">{view.t(key)}</button>'
                '<p class="message" role="status"></p></form>')

    path = f"<code>{e(video['path'])}</code>"
    search = button("/api/meeting/video", "app.video.search")
    said = {
        "unknown": f"{view.t('app.video.unknown')}{search}",
        "missing": f"<span class=\"bad\">✕ {view.t('app.video.missing')}</span> {path}"
                   f"<p class=\"hint\">{view.t('app.video.missing_hint')}</p>{search}",
        "changed": f"<span class=\"bad\">▲ {view.t('app.video.changed')}</span> · {path}"
                   f"<p class=\"hint\">{view.t('app.video.changed_hint')}</p><div class=\"actions\">"
                   f"{button('/api/meeting/video/same', 'app.video.same')}{search}</div>",
        "there": f"<span class=\"good\">✓ {view.t('app.video.there')}</span> · {path}"
                 f"{button('/api/meeting/video', 'app.video.change')}",
    }[video["state"]]
    rows = f"<div class=\"media\"><b>{view.t('app.new.recording')}</b><div>{said}</div></div>"
    if result:
        count, mb = result["frames_total"], result["images_mb"]
        deleted = record.get("images_deleted_utc")
        if count:
            said = (f"<p>{view.t('app.images.count', count=count, mb=mb)}</p>"
                    f"<button type=\"button\" class=\"secondary\" data-show=\"delete-images\">{view.t('app.images.delete')}"
                    "</button><form id=\"delete-images\" data-api=\"/api/images/delete\" hidden>"
                    f'<input type="hidden" name="project" value="{e(project_id)}">'
                    f'<input type="hidden" name="meetings" value="{e(record["id"])}" data-list="1">'
                    f"<div class=\"notice\"><p><b>{view.t('app.images.ask', count=count, title=record['title'])}</b></p>"
                    f"<p>{view.t('app.images.ask_frees', mb=mb)}</p><p>{view.t('app.images.ask_stays')}</p>"
                    f"<p>{view.t('app.images.ask_changes')}</p>{used}</div><p class=\"actions\">"
                    f"<button type=\"submit\" class=\"danger\">{view.t('app.images.delete')}</button>"
                    f"<button type=\"button\" class=\"secondary\" data-hide=\"delete-images\">{view.t('app.images.cancel')}"
                    "</button><span class=\"message\" role=\"status\"></span></p></form>")
        elif isinstance(deleted, str) and deleted:
            said = f"<p>{view.t('app.images.deleted', day=view.day(deleted))}</p>"
        else:
            said = f"<p>{view.t('app.images.none')}</p>"
        rows += f"<div class=\"media\"><b>{view.t('app.images.title')}</b><div>{said}</div></div>"
    return f"<section class=\"card\"><h2>{view.t('app.media.title')}</h2>{rows}</section>"


def _context_block(view, project):
    """The project's context, which every summary of it reads first, to read
    and change (WI-2.0.0)."""
    return (f"<section class=\"card\"><h2>{view.t('app.project.context')}</h2>"
            f"<p class=\"hint\">{view.t('app.project.context_hint')}</p>"
            "<form data-api=\"/api/project/context\" data-then=\"reload\">"
            f"<input type=\"hidden\" name=\"project\" value=\"{e(project['id'])}\">"
            f"<textarea name=\"context\" rows=\"6\" maxlength=\"{CONTEXT_LIMIT}\" "
            f"aria-label=\"{view.t('app.project.context')}\">{e(project.get('context') or '')}</textarea>"
            f"<button type=\"submit\">{view.t('app.project.context_save')}</button>"
            "<p class=\"message\" role=\"status\"></p></form></section>")


def stage_label(view, stage):
    """A stage's name in the page's language; a stage the application does not
    know keeps the label its record has."""
    name = stage.get("name")
    return view.say(STAGE_KEYS[name]) if name in STAGE_KEYS else str(stage.get("label", name or ""))


def _known(view, stage):
    """What a stage, or a run, cost; what is not known is said, never shown
    as nothing."""
    cost, unknown = float(stage.get("cost_usd", 0)), float(stage.get("unknown_usd", 0))
    known = max(0.0, cost - unknown)
    if not unknown:
        return view.money(cost)
    return view.say("js.cost.and_unknown", known=view.money(known)) if known >= 0.005 else view.say("js.cost.unknown")


def _duration(seconds):
    seconds = round(float(seconds))
    return f"{seconds // 60} min {seconds % 60} s" if seconds >= 60 else f"{seconds} s"


def _stage_row(view, stage):
    """What a stage sent, how many requests it made and what it cost; a run
    of an earlier version did not count them."""
    counted, asked = "attempts" in stage, stage.get("attempts", 0)
    failed = ", ".join(view.say(key, count=stage[name]) for name, key in FAILED_KEYS.items() if stage.get(name))
    cost = (view.say("js.with_chatgpt") if stage.get("subscription") else
            view.say("app.cost.free") if counted and not asked else _known(view, stage))
    ran = stage.get("state") not in ("skipped", "pending")
    return (stage_label(view, stage), str(stage.get("images") or "—"),
            (f"{asked} ({failed})" if failed else str(asked)) if asked else "—",
            _duration(stage.get("seconds", 0)) if ran else view.name(STATE_KEYS, stage.get("state")),
            cost if ran else "—")


def _table(heads, rows, total=None):
    """A table whose first column names each row and the others are amounts;
    on a narrow screen each row becomes a block, with its heads inside."""
    def line(cells, mark=""):
        return f"<tr{mark}>" + "".join(
            f"<td{' class=number' if at else ''} data-head=\"{e(heads[at])}\">{e(cell)}</td>"
            for at, cell in enumerate(cells)) + "</tr>"

    return ("<table class=\"list amounts\"><tr>" + "".join(f"<th{' class=number' if at else ''}>{e(head)}</th>"
                                                          for at, head in enumerate(heads)) + "</tr>"
            + "".join(map(line, rows)) + (line(total, " class=\"total\"") if total else "") + "</table>")


def _cost_block(view, run):
    if not run:
        return ""
    stages = [stage for stage in run.get("stages", []) if isinstance(stage, dict)]
    notes = []
    if any(stage.get("refused") and not stage.get("subscription") for stage in stages):
        notes.append(view.t("app.cost.refused_hint"))
    if run.get("unknown_usd"):
        notes.append(view.t("app.cost.unknown_hint", unknown=view.money(float(run["unknown_usd"]))))
    if run.get("paid_before_usd"):
        notes.append(view.t("app.cost.before", paid=view.money(float(run["paid_before_usd"]))))
    if run.get("unknown_before_usd"):
        notes.append(view.t("app.cost.unknown_before", unknown=view.money(float(run["unknown_before_usd"]))))
    if float(run.get("allowed_usd", 0)) > float(run.get("max_cost_usd", 0)):
        notes.append(view.t("app.cost.allowed", allowed=view.money(float(run["allowed_usd"]))))
    total = view.markup("app.cost.total_html", spent=_known(view, run),
                        ceiling=view.money(float(run.get("max_cost_usd", 0))),
                        seconds=f"{float(run.get('seconds', 0)):.0f}")
    return (f"<section class=\"card\"><h2>{view.t('app.cost.title')}</h2><p>{total}</p>"
            + _table([view.say(key) for key in ("app.col.stage", "app.cost.col.images", "app.cost.col.requests",
                                                "app.col.time", "app.col.cost")],
                     [_stage_row(view, stage) for stage in stages])
            + "".join(f"<p class=\"hint\">{note}</p>" for note in notes) + "</section>")


def _caps_block(view, caps, problem=None):
    rows = "".join(
        f"<label class=\"cap\"><b>{view.t(key)}</b><span>US$ <input name=\"{name}\" type=\"number\" required "
        f"min=\"{0.01 if name == 'meeting' else 0}\" max=\"{spending.CAP_TOP[name]:.0f}\" step=\"0.01\" "
        f"value=\"{caps[name]:.2f}\"></span><span class=\"hint\">{view.t(hint)}</span></label>"
        for name, key, hint in (("meeting", "app.caps.meeting", "app.caps.meeting_hint"),
                                ("reviews", "app.caps.reviews", "app.caps.reviews_hint"),
                                ("project", "app.caps.project", "app.caps.project_hint"),
                                ("month", "app.caps.month", "app.caps.month_hint")))
    return (f"<section class=\"card\"><h2>{view.t('app.caps.title')}</h2><p class=\"hint\">{view.t('app.caps.hint')}</p>"
            + (f"<p class=\"bad\">{e(problem.text(view.language))}</p>" if problem is not None else "") +
            f"<form data-api=\"/api/caps\" data-then=\"reload\">{rows}"
            f"<button type=\"submit\">{view.t('app.caps.save')}</button>"
            "<p class=\"message\" role=\"status\"></p></form></section>")


def _month_block(view, caps, month):
    """`month` is {"month": "YYYY-MM", "projects": [(name, what it spent)]},
    or {"problem": why it cannot be read}."""
    year, number = month["month"].split("-")
    title = view.t("app.month.title", month=view.say(MONTH_KEYS[int(number) - 1]), year=year)
    if month.get("problem"):
        body = f"<p class=\"bad\">{e(month['problem'])}</p>"
    elif not month["projects"]:
        body = f"<p>{view.t('app.month.none')}</p>"
    else:
        def left(cap, spent):
            return view.money(cap - spent) if spent <= cap else view.say("app.month.over")

        lines = [line for _, line in month["projects"]]
        spent, unknown = (sum(line[name] for line in lines) for name in ("spent", "unknown"))
        body = (f"<p>{view.markup('app.month.total_html', spent=view.money(spent), limit=view.money(caps['month']))}</p>"
                f"<progress max=\"{max(caps['month'], 0.01):.2f}\" value=\"{min(spent, caps['month']):.2f}\" "
                f"aria-label=\"{title}\"></progress>"
                + _table([view.say(key) for key in ("app.month.col.project", "app.month.col.paid",
                                                    "app.month.col.subscription", "app.col.cost", "app.month.col.left")],
                         [(name, line["paid"] or "—", line["subscription"] or "—",
                           view.money(line["spent"]) if line["spent"] else view.say("app.cost.free"),
                           left(caps["project"], line["spent"])) for name, line in month["projects"]],
                         (view.say("app.month.all"), sum(line["paid"] for line in lines) or "—",
                          sum(line["subscription"] for line in lines) or "—", view.money(spent),
                          left(caps["month"], spent)))
                + (f"<p>{view.t('app.month.unknown', unknown=view.money(unknown))}</p>" if unknown else "")
                + f"<p class=\"hint\">{view.t('app.month.hint')}</p>")
    return f"<section class=\"card\"><h2>{title}</h2>{body}</section>"


def project_crumbs(view, project):
    return (f"<a href=\"/\">{view.t('app.nav.projects')}</a> › <a href=\"/p/{quote(project['id'])}\">"
            f"{e(project['name'])}</a> ›")


def loose_crumbs(view):
    return f"<a href=\"/\">{view.t('app.nav.projects')}</a> › {view.t('app.loose.title')} ›"


def result_page(view, title, crumbs, record, result, file_base, open_target, project_id="", video=None, review="",
                edit="", findings="", used=""):
    """A meeting's screen: `record` is its project record (None for a loose
    result), `result` what its folder holds (None when it has no folder),
    `video` what media.video says of it, `review` the block of what can be
    looked at again and `edit` where its report is corrected (review_pages),
    `findings` the block of its findings and `used` what deleting its images
    takes from them (memory_pages)."""
    parts = [f"<p class=\"crumbs\">{crumbs}</p><h1>{e(title)}</h1>"]
    if record is not None:
        facts = [record.get("date", ""), view.name(TYPE_KEYS, record.get("meeting_type"), "")]
        if result:
            facts.append(view.name(FORMAT_KEYS, result["format"], ""))
            if (result.get("run") or {}).get("use") == "conversation":
                facts.append(view.say("app.use.conversation"))
        parts.append(f"<p class=\"hint\">{e(' · '.join(fact for fact in facts if fact))}</p>")
    if result and result["report"]:
        parts.append(
            f"<p class=\"actions\"><button type=\"button\" data-open=\"{e(open_target)}\">"
            f"{view.t('app.result.open_word')}</button> "
            f"<a class=\"button secondary\" href=\"{e(file_base)}summary.docx\" download>"
            f"{view.t('app.result.download_word')}</a>"
            + (f"<a class=\"button secondary\" href=\"{e(edit)}\">{view.t('app.edit.title')}</a>" if edit else "") +
            "<span class=\"message\" role=\"status\"></span></p>")
    if record is not None and video is not None:
        parts += [findings, review, _media_block(view, record, result, project_id, video, used)]
    if result:
        parts.append(_cost_block(view, result.get("run")))
        frame_url = {name: f"{file_base}{name}" for name in result["frames"]}
        if record is not None and record.get("images_deleted_utc"):
            frame_url = {match.group(1): "" for match in _FRAME.finditer(result["summary"])} | frame_url
        if result["summary"]:
            parts.append(f"<section class=\"summary\">{markdown(view, result['summary'], frame_url)}</section>")
        if result["frames_total"] and not (record or {}).get("images_deleted_utc"):
            shown = view.t("app.result.images", shown=len(result["frames"]), total=result["frames_total"])
            parts.append(f"<p class=\"hint\">{shown}</p>")
    elif record is not None:
        points = "".join(f"<li>{e(point)}</li>" for point in record.get("key_points", []))
        parts.append(f"<p class=\"hint\">{view.t('app.result.from_terminal')}</p>"
                     f"<section class=\"summary\"><p>{e(record.get('summary') or view.say('app.result.no_summary'))}"
                     "</p>" + (f"<h3>{view.t('app.result.key_points')}</h3><ul>{points}</ul>" if points else "")
                     + "</section>")
    return layout_page(view, title, "".join(parts), "projects")


def _use_choices(view):
    """What is used of the meeting (WI-3.0.0-3): the screen too, or the conversation alone."""
    return "".join(
        f"<label class=\"way\"><input type=\"radio\" name=\"use\" value=\"{value}\"{checked}>"
        f"<b>{view.t(name)}</b><span class=\"hint\">{view.t(what)}</span></label>"
        for value, checked, name, what in (
            ("screen", " checked", "app.use.screen", "app.use.screen_what"),
            ("conversation", "", "app.use.conversation", "app.use.conversation_what")))


def new_meeting_page(view, project, meeting_types, languages, caps, spent, memory="", classes=None):
    """`memory` is the block of the project's memory (memory_pages) and
    `classes` the class each type of meeting has; `spent` is what the project spent this month, or why it is not known."""
    so_far = (f"<p class=\"bad\">{e(spent)}</p>" if isinstance(spent, str) else
              f"<p>{view.markup('app.new.spent_html', spent=view.money(spent), limit=view.money(caps['project']))}</p>")
    pid = e(project["id"])
    types = "".join(f'<option value="{e(t)}" data-class="{e((classes or {}).get(t, ""))}">{e(view.name(TYPE_KEYS, t, t))}</option>' for t in meeting_types)
    langs = "".join(f'<option value="{e(code)}">{e(view.name(LANGUAGE_KEYS, code, code))}</option>'
                    for code in languages)
    body = (f"<p class=\"crumbs\">{project_crumbs(view, project)}</p><h1>{view.t('app.new.title')}</h1>"
            f"<form id=\"process\" class=\"card\" data-project=\"{pid}\">"
            f"<label>{view.t('app.new.meeting_title')} <input name=\"title\" required maxlength=\"160\"></label>"
            f"<label>{view.t('app.new.date')} <input name=\"date\" type=\"date\" required></label>"
            f"<label>{view.t('app.new.transcript')} <small>{view.t('app.new.transcript_hint')}</small>"
            "<input name=\"transcript\" type=\"file\" accept=\".docx,.txt\" required></label>"
            f"<fieldset><legend>{view.t('app.use.title')}</legend>{_use_choices(view)}</fieldset>"
            f"<div class=\"notice\" data-use=\"conversation\" hidden>{view.t('app.use.unverified')}</div>"
            f"<p class=\"field\"><b>{view.t('app.new.recording')}</b> "
            f"<small data-use=\"conversation\" hidden>{view.t('app.new.recording_optional')}</small></p>"
            "<input type=\"hidden\" name=\"recording\" value=\"\"><p class=\"actions\">"
            f"<button type=\"button\" class=\"secondary\" id=\"choose-video\">{view.t('app.video.choose')}</button>"
            f"<code id=\"video-path\" data-none=\"{view.t('app.video.not_chosen')}\">{view.t('app.video.not_chosen')}</code>"
            f"<button type=\"button\" class=\"secondary\" id=\"clear-video\" hidden>{view.t('app.video.clear')}</button></p>"
            f"<p class=\"hint\" data-use=\"screen\">{view.t('app.new.recording_read')}</p>"
            f"<p class=\"hint\" data-use=\"conversation\" hidden>{view.t('app.new.recording_unopened')}</p>"
            f"<label>{view.t('app.new.type')} <select name=\"meeting_type\"><option value=\"\">"
            f"{view.t('app.new.no_type')}</option>{types}</select></label>"
            f"<label>{view.t('app.new.language')} <select name=\"language\"><option value=\"\">"
            f"{view.t('app.new.meeting_language')}</option>{langs}</select></label>"
            f"<fieldset><legend>{view.t('app.col.format')}</legend>"
            "<label class=\"inline\"><input type=\"radio\" name=\"format\" value=\"summary\" checked> "
            f"{view.t('app.format.summary')}</label>"
            "<label class=\"inline\"><input type=\"radio\" name=\"format\" value=\"qa\"> "
            f"{view.t('app.format.qa')} <small>{view.t('app.new.qa_hint')}</small></label></fieldset>"
            f"<fieldset><legend>{view.t('app.new.optional')}</legend>"
            f"<label>{view.t('app.new.notes')} <small>{view.t('app.new.notes_hint')}</small>"
            "<input name=\"notes\" type=\"file\" accept=\".docx,.txt\"></label>"
            f"<label>{view.t('app.new.notes_by')} <input name=\"notes_by\" maxlength=\"{NOTES_BY_LIMIT}\">"
            f"</label></fieldset>{memory}"
            f"<label>{view.t('app.new.ceiling')} <input name=\"max_cost\" type=\"number\" min=\"0.01\" "
            f"max=\"{spending.CAP_TOP['meeting']:.0f}\" step=\"0.01\" value=\"{caps['meeting']:.2f}\" required> "
            f"<small>{view.t('app.new.ceiling_hint')}</small></label>{so_far}"
            f"<p data-use=\"screen\">{view.markup('app.new.sent_screen_html')}</p>"
            f"<p data-use=\"conversation\" hidden>{view.markup('app.new.sent_conversation_html')}</p>"
            f"<button type=\"submit\">{view.t('app.new.process')}</button><p class=\"message\" role=\"status\"></p>"
            "</form>")
    return layout_page(view, view.say("app.new.title"), body, "projects")


def job_page(view, job_id):
    body = (f"<h1>{view.t('app.job.title')}</h1>"
            f"<div id=\"job\" data-job=\"{e(job_id)}\" class=\"card\"><p class=\"hint\">{view.t('app.job.loading')}</p>"
            f"</div><p class=\"hint\">{view.t('app.job.hint')}</p>")
    return layout_page(view, view.say("app.job.title"), body, "projects")


def _template_block(view, info, problem):
    if problem:
        return (f"<p>{view.t('app.template.unusable', problem=problem)}</p>"
                f"<p class=\"hint\">{view.t('app.template.unusable_hint')}</p>")
    if info is None:
        return f"<p>{view.t('app.template.none')}</p>"
    if info.name:
        named = view.markup("app.template.named_html", name=info.name, day=view.day(info.set_utc or ""))
    else:
        named = view.t("app.template.unnamed")
    fields = texts.Joined([texts.Message(FIELD_KEYS[kind]) for kind in info.fields], ", ")
    understood = [view.t("app.template.fields", fields=fields) if info.fields else view.t("app.template.no_fields")]
    understood.append(view.t("app.template.toc" if info.tables_of_contents else "app.template.no_toc"))
    if info.start and info.dropped:
        where = "index" if info.start == "index" else "marker"
        understood.append(view.t(DROPPED_KEYS[where, info.dropped == 1], count=info.dropped))
    elif not info.start and info.after_break:
        understood.append(f'<strong class="warning">{view.t("app.template.after_break_one" if info.after_break == 1 else "app.template.after_break", count=info.after_break)}</strong>')
    elif not info.start:
        understood.append(view.t("app.template.all_cover"))
    return f"<p>{named}</p><ul class=\"understood\">" + "".join(f"<li>{item}</li>" for item in understood) + "</ul>"


def _company_block(view, company):
    logo = (f"<p>{view.t('app.company.logo_current')} <img class=\"logo-preview\" src=\"/company/logo\" alt=\"\"></p>"
            if company.logo else f"<p>{view.t('app.company.no_logo')}</p>")
    return (f"<section class=\"card\"><h2>{view.t('app.company.title')}</h2>"
            f"<p class=\"hint\">{view.t('app.company.hint')}</p>"
            "<form data-api=\"/api/company\" data-then=\"reload\"><label>"
            f"{view.t('app.company.name')} <input name=\"name\" maxlength=\"{company.NAME_LIMIT}\" "
            f"value=\"{e(company.name)}\"> <small>{view.t('app.company.name_hint')}</small></label>"
            f"<button type=\"submit\">{view.t('app.company.save_name')}</button>"
            "<p class=\"message\" role=\"status\"></p></form>"
            f"{logo}<form id=\"logo\"><label>{view.t('app.company.logo')} "
            "<input name=\"logo\" type=\"file\" accept=\".png,.jpg,.jpeg\" required></label>"
            f"<button type=\"submit\">{view.t('app.company.use_logo')}</button>"
            "<p class=\"message\" role=\"status\"></p></form>"
            + ("<form data-api=\"/api/logo/remove\" data-then=\"reload\"><button type=\"submit\" class=\"secondary\">"
               f"{view.t('app.company.remove_logo')}</button><p class=\"message\" role=\"status\"></p></form>"
               if company.logo else "")
            + "</section>")


def _language_block(view):
    options = "".join(f'<option value="{code}"{" selected" if code == view.language else ""}>'
                      f'{e(view.name(LANGUAGE_KEYS, code, code))}</option>' for code in texts.LANGUAGES)
    return (f"<section class=\"card\"><h2>{view.t('app.settings.language')}</h2>"
            f"<p class=\"hint\">{view.t('app.settings.language_hint')}</p>"
            f"<form data-api=\"/api/language\" data-then=\"reload\"><label>{view.t('app.settings.language')} "
            f"<select name=\"language\">{options}</select></label>"
            f"<button type=\"submit\">{view.t('app.settings.language_save')}</button>"
            "<p class=\"message\" role=\"status\"></p></form></section>")


# Each way of paying: its name, what it does and what it costs.
PAYMENT_KEYS = {
    "combined": ("app.payment.combined", "app.payment.combined.what", "app.payment.combined.cost"),
    "keys": ("app.payment.keys", "app.payment.keys.what", "app.payment.keys.cost"),
    "chatgpt": ("app.payment.chatgpt", "app.payment.chatgpt.what", "app.payment.chatgpt.cost"),
    "claude": ("app.payment.claude", "app.payment.claude.what", "app.payment.claude.cost")}
CHATGPT_STEPS = ("app.chatgpt.step1", "app.chatgpt.step2", "app.chatgpt.step3")


def _payment_block(view, chosen):
    """How the AI is paid (WI-3.0.0-2): one choice for each way."""
    choices = []
    for way in providers.CATALOG.ways():
        key, what, cost = PAYMENT_KEYS[way]
        mark = f" <small>· {view.t('app.payment.recommended')}</small>" if way == "combined" else ""
        choices.append(f"<label class=\"way\"><input type=\"radio\" name=\"payment\" value=\"{way}\""
                       f"{' checked' if way == chosen else ''}><b>{view.t(key)}{mark}</b>"
                       f"<span>{view.t(what)}</span><span class=\"hint\">{view.t(cost)}</span></label>")
    return (f"<section class=\"card\"><h2>{view.t('app.payment.title')}</h2>"
            f"<form data-api=\"/api/payment\" data-then=\"reload\">{''.join(choices)}"
            f"<button type=\"submit\">{view.t('app.payment.save')}</button><p class=\"message\" role=\"status\"></p>"
            "</form></section>")


def _chatgpt_block(view, payment):
    """The person's subscription: whether it can be used, what is missing,
    and whether they said OpenAI does not train on what they send."""
    status = payment["status"]
    if status.ready:
        said = (f"<p><span class=\"good\">✓ {view.t('app.chatgpt.ready')}</span> <span class=\"hint\">"
                f"{view.t('app.chatgpt.ready_detail', version=status.version)}</span></p>")
    else:
        steps = "".join(f"<li>{view.t(step)}</li>" for step in CHATGPT_STEPS)
        said = (f"<p><span class=\"bad\">✕ {view.t('app.chatgpt.not_ready')}</span></p>"
                f"<p>{e(status.message.text(view.language))}</p><ol>{steps}</ol>")
    check = ("<form data-api=\"/api/chatgpt/check\" data-then=\"reload\"><button type=\"submit\""
             f"{' class=\"secondary\"' if status.ready else ''}>{view.t('app.chatgpt.check')}</button>"
             "<p class=\"message\" role=\"status\"></p></form>")
    notice = ("<div class=\"notice\">"
              f"<b>{view.t('app.chatgpt.training_title')}</b><p>{view.t('app.chatgpt.training')}</p>"
              "<form data-api=\"/api/chatgpt/training\" data-then=\"reload\"><label><input type=\"checkbox\" "
              f"name=\"training_off\" value=\"yes\"{' checked' if payment['training_off'] else ''}> "
              f"{view.t('app.chatgpt.training_off')}</label><button type=\"submit\">{view.t('app.chatgpt.save')}</button>"
              "<p class=\"message\" role=\"status\"></p></form></div>"
              f"<p class=\"hint\">{view.t('app.chatgpt.training_why')}</p>")
    return f"<section class=\"card\"><h2>{view.t('app.chatgpt.title')}</h2>{said}{check}{notice}</section>"


def _reviews_block(view, mode, cap, most, company):
    """What is done with what a report says it could not know (WI-3.0.0-6)."""
    ways = "".join(
        f"<label class=\"way\"><input type=\"radio\" name=\"reviews\" value=\"{value}\"{' checked' if value == mode else ''}>"
        f"<b>{view.t(name)}{' <small>(' + view.t('app.payment.recommended') + ')</small>' if value == 'ask' else ''}</b>"
        f"<span class=\"hint\">{what}</span></label>"
        for value, name, what in (
            ("ask", "app.reviews.ask", view.t("app.reviews.ask_what")),
            ("auto", "app.reviews.auto", view.t("app.reviews.auto_what", cap=view.money(cap), most=most, company=company))))
    return (f"<section class=\"card\"><h2>{view.t('app.reviews.title')}</h2>"
            f"<form data-api=\"/api/reviews\" data-then=\"reload\">{ways}<button type=\"submit\">"
            f"{view.t('app.reviews.save')}</button><p class=\"message\" role=\"status\"></p></form></section>")


TASK_KEYS = {"summary": "app.model.task.summary", "reading": "app.model.task.reading",
             "register": "app.model.task.register",
             "review": "app.model.task.review"}


def _lost_block(view, lost):
    """What was chosen and is not in the list any more (company.lost)."""
    if not lost:
        return ""
    said = view.t("app.model.payment_lost") if "payment" in lost else view.t(
        "app.model.lost", model=", ".join(sorted(set(lost.values()))))
    return f"<p class=\"notice\">{said[:1].upper()}{said[1:]}.</p>"


def _models_block(view, chosen, way, lost=None):
    """The model of each task: a list to choose from, never a name to type
    (WI-3.0.0-5). Only those that can do it with that way of paying."""
    catalog, rows = providers.CATALOG, []
    for task, title in TASK_KEYS.items():
        groups = {"tested": [], "untested": []}
        for model_id in catalog.options(way, task):
            label = catalog.models[model_id].label
            if models.WAYS[way][task][0] == "chatgpt":
                label = view.say("app.model.with_quota", model=label)
            elif task == "summary":
                label = view.say("app.model.with_cost", model=label, cost=view.money(providers.shown_cost(model_id)))
            groups["tested" if catalog.tested(way, task, model_id) else "untested"].append(
                f"<option value=\"{e(model_id)}\"{' selected' if model_id == chosen[task] else ''}>{e(label)}</option>")
        options = "".join(f"<optgroup label=\"{view.t(TESTED_KEYS[name])}\">{''.join(found)}</optgroup>"
                          for name, found in groups.items() if found)
        best = catalog.models[catalog.recommended[way][task]].label
        rows.append(f"<label class=\"task\"><b>{view.t(title)}</b><select name=\"{task}\">{options}</select>"
                    f"<span class=\"hint\">{view.t('app.model.recommended', model=best)}</span></label>")
    return (f"<section class=\"card\"><h2>{view.t('app.model.title')}</h2>"
            f"<p class=\"hint\">{view.t('app.model.hint')}</p>{_lost_block(view, lost)}"
            f"<form data-api=\"/api/models\" data-then=\"reload\">{''.join(rows)}"
            f"<button type=\"submit\">{view.t('app.model.save')}</button><p class=\"message\" role=\"status\"></p></form>"
            "<form data-api=\"/api/models/recommended\" data-then=\"reload\"><button type=\"submit\" class=\"secondary\">"
            f"{view.t('app.model.back')}</button><p class=\"message\" role=\"status\"></p></form></section>")


def _found_block(view, found, way):
    """What the last search for new models found: those that can be used, with
    a button, and those nobody has looked at, which cannot."""
    catalog, said = providers.CATALOG, ""
    if found is None:
        said = f"<p>{view.t('app.model.never')}</p>"
    else:
        said = f"<p>{view.t('app.model.searched', day=view.day(found['utc']))}</p>"
    form = ("<form data-api=\"/api/models/find\" data-then=\"reload\"><button type=\"submit\">"
            f"{view.t('app.model.find')}</button><p class=\"message\" role=\"status\"></p></form>")
    rows = ""
    if found is not None:
        for task, model_id, old in found["replaced"]:
            rows += (f"<p class=\"notice\">{view.t('app.model.replaced', old=old, new=catalog.models[model_id].label)} "
                     f"({view.t(TASK_KEYS[task])})</p>")
        if found["news"]:
            rows += f"<h3>{view.t('app.model.news', count=len(found['news']))}</h3>"
        for task, model_id in found["news"]:
            best = catalog.recommended[way][task] == model_id
            state = "best" if best else "tested"
            rows += (f"<div class=\"found\"><span><b>{e(catalog.models[model_id].label)}</b> · {view.t(TASK_KEYS[task])}"
                     f"<br><span class=\"hint\">{view.t(NEWS_KEYS[state])}</span></span>"
                     f"<form data-api=\"/api/models\" data-then=\"reload\"><input type=\"hidden\" name=\"{task}\" "
                     f"value=\"{e(model_id)}\"><button type=\"submit\">{view.t('app.model.use')}</button>"
                     "<p class=\"message\" role=\"status\"></p></form></div>")
        if found["untested"]:
            names = "".join(f"<li>{e(model_id)} ({e(providers.PROVIDERS[name].label)})</li>"
                            for name, model_id in found["untested"])
            rows += (f"<h3>{view.t('app.model.unreviewed', count=len(found['untested']))}</h3><ul>{names}</ul>"
                     f"<p class=\"hint\">{view.t('app.model.unreviewed.hint')}</p>")
        if not rows:
            rows = f"<p>{view.t('app.model.nothing')}</p>"
        for name, key in (("asked", "app.model.asked"), ("failed", "app.model.failed")):
            if found[name]:
                labels = ", ".join(providers.PROVIDERS[one].label for one in found[name])
                rows += f"<p class=\"hint\">{view.t(key, names=labels)}</p>"
    return (f"<section class=\"card\"><h2>{view.t('app.model.new_title')}</h2>{said}{form}{rows}"
            f"<p class=\"hint\">{view.t('app.model.new_hint')}</p></section>")


KEY_HINTS = {"gemini": "app.key.hint.gemini", "openai": "app.key.hint.openai", "anthropic": "app.key.hint.anthropic"}


def _key_block(view, provider, length):
    """One provider's key: whether one is saved (never the key), and forms to
    save a new one and to delete it."""
    status = view.t("app.key.saved", length=length) if length else view.t("app.key.none")
    hidden = f"<input type=\"hidden\" name=\"provider\" value=\"{e(provider.name)}\">"
    hint = view.t(KEY_HINTS[provider.name])
    return (f"<div class=\"key\"><h3>{view.t('app.key.of', provider=provider.label)}</h3>"
            f"<p id=\"key-status-{e(provider.name)}\">{status}</p><p class=\"hint\">{hint}</p>"
            f"<form data-api=\"/api/key\" data-then=\"reload\">{hidden}<label>{view.t('app.key.new')} "
            "<input name=\"key\" type=\"password\" autocomplete=\"off\" required></label>"
            f"<button type=\"submit\">{view.t('app.key.save')}</button><p class=\"message\" role=\"status\"></p></form>"
            + (f"<form data-api=\"/api/key/delete\" data-then=\"reload\" "
               f"data-confirm=\"{view.t('app.key.delete_confirm_of', provider=provider.label)}\">{hidden}"
               f"<button type=\"submit\" class=\"secondary\">{view.t('app.key.delete')}</button>"
               "<p class=\"message\" role=\"status\"></p></form>" if length else "")
            + "</div>")


def settings_page(view, key_lengths, company, template_info=None, template_problem="", shown=None,
                  payment=None, caps=None, month=None, caps_problem=None, reviews=("ask", 3, ""), person=""):
    """`key_lengths` is each provider's saved key length (0 for none), by
    provider name; a number alone is Gemini's (as before amendment 1).
    `person` is the block of the person's name (memory_pages)."""
    if not isinstance(key_lengths, dict):
        key_lengths = {"gemini": key_lengths}
    template = _template_block(view, template_info, template_problem)
    kept = template_info is not None or bool(template_problem)
    payment = payment or {"chosen": "keys"}
    way = payment["chosen"]
    blocks = {name: _key_block(view, providers.PROVIDERS[name], key_lengths.get(name, 0))
              for name in ("gemini", "openai", "anthropic")}
    chosen = (shown or {}).get("chosen") or providers.CATALOG.recommended[way]
    needed = [name for name in blocks if any(
        models.WAYS[way][task][0] == "key" and providers.CATALOG.models[model_id].provider == name
        for task, model_id in chosen.items())]
    subscription = any(route == "chatgpt" for route, _ in models.WAYS[way].values())
    intro = (view.t("app.key.intro", names=", ".join(providers.PROVIDERS[name].label for name in needed)) if needed
             else view.t("app.key.intro.chatgpt"))
    spare = "".join(block for name, block in blocks.items() if name not in needed)
    keys = "".join(blocks[name] for name in needed) + (
        f"<details><summary>{view.t('app.key.spare')}</summary><p class=\"hint\">"
        f"{view.t('app.key.spare_hint' if subscription else 'app.key.spare_hint_keys')}</p>"
        f"{spare}</details>" if spare else "")
    body = (f"<h1>{view.t('app.settings.title')}</h1>"
            + f"<p class=\"hint\">{view.t('app.version', version=__version__)}</p>"
            + _language_block(view) + person + _company_block(view, company)
            + _payment_block(view, way) + (_chatgpt_block(view, payment) if subscription else "")
            + _models_block(view, chosen, way, (shown or {}).get("lost")) + _found_block(view, (shown or {}).get("found"), way)
            + _reviews_block(view, reviews[0], (caps or spending.CAPS)["reviews"], *reviews[1:])
            + _caps_block(view, caps or spending.CAPS, caps_problem)
            + _month_block(view, caps or spending.CAPS, month or {"month": spending.this_month(), "projects": []})
            + f"<section class=\"card\"><h2>{view.t('app.key.title')}</h2>"
            f"<p class=\"hint\">{intro}</p>{keys}"
            + f"</section><section class=\"card\"><h2>{view.t('app.template.title')}</h2>"
            f"{template}<p class=\"hint\">{view.t('app.template.hint')} "
            f"<a href=\"/{e(EXAMPLE_NAME)}\" download>{view.t('app.template.example')}</a>"
            f"{view.t('app.template.example_after')}</p>"
            f"<form id=\"template\"><label>{view.t('app.template.file')} <input name=\"template\" type=\"file\" "
            f"accept=\".docx,.dotx\" required></label><button type=\"submit\">{view.t('app.template.use')}</button>"
            "<p class=\"message\" role=\"status\"></p></form>"
            + ("<form data-api=\"/api/template/remove\" data-then=\"reload\"><button type=\"submit\" "
               f"class=\"secondary\">{view.t('app.template.remove')}</button><p class=\"message\" role=\"status\"></p>"
               "</form>" if kept else "")
            + "</section>")
    return layout_page(view, view.say("app.settings.title"), body, "settings")


def message_page(view, title, text, details=()):
    body = (f"<h1>{e(title)}</h1><p>{e(text)}</p>"
            + "".join(f"<p class=\"hint detail\">{view.t('app.detail', detail=detail)}</p>" for detail in details))
    return layout_page(view, title, body)


def meeting_types():
    return list(writer.MEETING_TYPES)


def languages():
    return list(writer.SECTIONS)
