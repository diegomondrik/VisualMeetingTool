"""The screens of reviewing a stretch of a meeting and correcting its report
(WI-3.0.0-6), as meetingtool.app.pages makes the others."""

from urllib.parse import quote, urlencode

from meetingtool.app.pages import e, layout_page, markdown, project_crumbs
from meetingtool.review import stretch
from meetingtool.summary import qa, writer

VERSION_KEYS = {"original": "app.version.original", "edit": "app.version.edit", "review": "app.version.review"}
_SHOWN = 160


def address(meeting, *more, **query):
    """A meeting's address, or one under it."""
    base = "/".join(["/p", quote(meeting.project["id"]), "m", quote(meeting.record["id"]), *map(quote, more)])
    return base + ("?" + urlencode(query) if query else "")


def _hidden(**fields):
    return "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in fields.items())


def _ids(meeting):
    return _hidden(project=meeting.project["id"], meeting=meeting.record["id"])


def _post(view, action, fields, label, mark="", go=""):
    """A form of one button that asks the server for a change."""
    return (f"<form data-api=\"{action}\"{f' data-go={chr(34)}{e(go)}{chr(34)}' if go else ''}>{fields}"
            f"<button type=\"submit\"{f' class={chr(34)}{mark}{chr(34)}' if mark else ''}>{e(label)}</button>"
            "<p class=\"message\" role=\"status\"></p></form>")


def _page(view, meeting, title, body):
    crumbs = (f"<p class=\"crumbs\">{project_crumbs(view, meeting.project)} "
              f"<a href=\"{address(meeting)}\">{e(meeting.record['title'])}</a> ›</p>")
    return layout_page(view, title, f"{crumbs}<h1>{e(title)}</h1>{body}", "projects")


def _cut(text):
    text = " ".join(text.split())
    return text if len(text) <= _SHOWN else text[:_SHOWN].rsplit(" ", 1)[0] + "…"


def _range(view, start, end):
    return view.say("app.review.range", start=qa.minute(start), end=qa.minute(end))


# ── In the meeting's screen ───────────────────────────────────────────────────

def meeting_block(view, meeting, shown):
    """What the report could not say, and asking for more (sketch, screens 1 and 6)."""
    rows = ""
    for alert, review in shown["pending"]:
        looked = review is not None and review["state"] in ("proposed", "unread")
        where = address(meeting, "review", review["id"]) if looked else address(meeting, "review", alert=alert["id"])
        label = (("app.review.see" if review["state"] == "proposed" else "app.review.see_why") if looked
                 else "app.review.look")
        state = view.t("app.review.unread_state") if looked and review["state"] == "unread" else ""
        rows += (f"<li><div><b>{qa.minute(alert['second'])}</b> {e(alert['text'])}"
                 f"<br><span class=\"hint\">{view.t('app.review.in_report', section=alert['section'])}"
                 f"{' · ' + state if state else ''}</span></div>"
                 f"<a class=\"button{' secondary' if state else ''}\" href=\"{where}\">{view.t(label)}</a></li>")
    for review in shown["others"]:
        rows += (f"<li><div><b>{qa.minute(review['second'])}</b> {e(_cut(review['question']))}"
                 f"<br><span class=\"hint\">{view.t('app.review.in_report', section=review['section'])}</span></div>"
                 f"<a class=\"button\" href=\"{address(meeting, 'review', review['id'])}\">{view.t('app.review.see')}</a></li>")
    count = len(shown["pending"]) + len(shown["others"])
    said = f"<h2>{view.t('app.review.pending', count=count)}</h2><ul class=\"alerts\">{rows}</ul>" if rows else ""
    spent = ""
    if shown["count"]:
        spent = view.t("app.review.spent_chatgpt", count=shown["count"]) if shown["chatgpt"] == shown["count"] else view.t(
            "app.review.spent", count=shown["count"], cost=view.money(shown["spent"]))
        spent = f"<p class=\"hint\">{spent}</p>"
    return (f"<section class=\"card\" id=\"review\">{said}<h2>{view.t('app.review.more')}</h2>"
            f"<form method=\"get\" action=\"{address(meeting, 'review')}\"><label>{view.t('app.review.what')}"
            f"<textarea name=\"ask\" rows=\"2\" maxlength=\"1000\" required></textarea></label>"
            f"<button type=\"submit\">{view.t('app.review.find')}</button></form>"
            f"<p class=\"hint\">{view.t('app.review.find_free')}</p>{spent}</section>")


# ── Choosing the stretch ──────────────────────────────────────────────────────

def _minutes_form(view, meeting, question, start="", end=""):
    return (f"<form method=\"get\" action=\"{address(meeting, 'review')}\" class=\"minutes\">{_hidden(ask=question)}"
            f"<label class=\"inline\">{view.t('app.review.minutes')} <input name=\"from\" size=\"7\" required "
            f"placeholder=\"32:00\" value=\"{e(start)}\"></label><label class=\"inline\">{view.t('app.review.to')} "
            f"<input name=\"to\" size=\"7\" required placeholder=\"35:00\" value=\"{e(end)}\"></label>"
            f"<button type=\"submit\" class=\"secondary\">{view.t('app.review.these')}</button>"
            f"<p class=\"hint\">{view.t('app.review.minutes_hint', minutes=stretch.MOST_SECONDS // 60)}</p></form>")


def moments_page(view, meeting, question, moments):
    """Where the meeting speaks of what was asked (sketch, screen 2)."""
    rows = ""
    for moment in moments:
        start, end = stretch.around(moment.second)
        where = address(meeting, "review", **{"ask": question, "from": qa.minute(start), "to": qa.minute(end),
                                              "second": moment.second})
        who = f"{e(moment.speaker)} · " if moment.speaker else ""
        rows += (f"<li><div><b>{qa.minute(moment.second)}</b> «{e(_cut(moment.quote))}»<br><span class=\"hint\">{who}"
                 f"{e(_range(view, start, end))}</span></div><a class=\"button\" href=\"{e(where)}\">"
                 f"{view.t('app.review.this_one')}</a></li>")
    title = view.say("app.review.moments_none" if not moments else
                     "app.review.moments_one" if len(moments) == 1 else "app.review.moments", count=len(moments))
    return _page(view, meeting, title, (
        f"<p class=\"hint\">{view.t('app.review.asked', question=question)}</p>"
        + (f"<ul class=\"alerts card\">{rows}</ul>" if rows else f"<p>{view.t('app.review.none_hint')}</p>")
        + f"<section class=\"card\"><p>{view.t('app.review.if_none' if rows else 'app.review.write_minutes')}</p>"
        + _minutes_form(view, meeting, question) + "</section>"))


def confirm_page(view, meeting, asked, sections, turn, pays, cost, agreed, video_there):
    """What will be sent, to whom and how it is paid (sketch, screen 3)."""
    second, offset = asked.second, meeting.offset
    span = _range(view, asked.start, asked.end)
    quoted = ""
    if turn is not None:
        who = f"{e(turn[1])}, " if turn[1] else ""
        quoted = f"<blockquote>{who}{qa.minute(int(turn[0]))}: «{e(_cut(turn[2]))}»</blockquote>"
    if not video_there:
        find = _post(view, "/api/meeting/video", _ids(meeting), view.say("app.video.search"), "secondary")
        return _page(view, meeting, view.say("app.review.confirm", range=span), (
            f"<section class=\"card\"><p class=\"bad\">{view.t('app.review.no_video')}</p>{find}</section>"))
    moves = "".join(
        _post(view, "/api/review/offset", _ids(meeting) + _hidden(offset=offset + step), f"{'+' if step > 0 else '−'}{abs(step)} s",
              "secondary") for step in (-10, -1, 1, 10))
    image = (f"<figure><img src=\"{e(address(meeting, 'at', second=second, moved=offset))}\" "
             f"alt=\"{view.t('app.review.video_at', minute=qa.minute(second))}\">"
             f"<figcaption>{view.t('app.review.video_at', minute=qa.minute(second))}</figcaption></figure>")
    options = "".join(f"<option value=\"{one.index}\"{' selected' if one.index == asked.section.index else ''}>"
                      f"{e(one.heading)}</option>" for one in sections)
    paid = (view.t("app.review.pay_chatgpt") if pays["chatgpt"] else
            view.t("app.review.pay_key", company=pays["company"], cost=view.money(cost)))
    allow = (f"<label class=\"notice\"><input type=\"checkbox\" name=\"images\" value=\"yes\" required> "
             f"{view.t('app.review.allow_images')}</label>" if meeting.use == "conversation" else "")
    fields = _ids(meeting) + _hidden(**{"ask": asked.question, "from": qa.minute(asked.start), "to": qa.minute(asked.end),
                                        "second": second, "alert": asked.alert, "agreed": agreed})
    return _page(view, meeting, view.say("app.review.confirm", range=span), (
        f"<section class=\"card\"><p><b>{view.t('app.review.asked', question=asked.question)}</b></p>{quoted}"
        f"<div class=\"summary bare\">{image}</div><p>{view.t('app.review.matches')}</p>"
        f"<p class=\"hint\">{view.t('app.review.offset_hint')}</p><div class=\"actions moves\">{moves}</div>"
        f"<p>{view.t('app.review.offset', seconds=offset)} <span class=\"hint\">{view.t('app.review.offset_once')}</span></p>"
        f"</section><form class=\"card\" data-api=\"/api/review/start\" data-then=\"job\">{fields}"
        f"<label>{view.t('app.review.section')} <select name=\"section\">{options}</select></label>"
        f"<p><b>{view.t('app.review.sent_to', company=pays['company'])}</b> {view.t('app.review.sent')}</p>"
        f"<p><b>{view.t('app.review.paid_with')}</b> {paid} <span class=\"hint\">{e(pays['label'])}</span></p>{allow}"
        f"<p class=\"actions\"><button type=\"submit\">{view.t('app.review.start')}</button>"
        f"<a class=\"button secondary\" href=\"{address(meeting)}\">{view.t('app.review.cancel')}</a></p>"
        "<p class=\"message\" role=\"status\"></p></form>"
        f"<details><summary>{view.t('app.review.other_minutes')}</summary>"
        f"{_minutes_form(view, meeting, asked.question, qa.minute(asked.start), qa.minute(asked.end))}</details>"))


# ── What was found ────────────────────────────────────────────────────────────

def _wider(view, meeting, review):
    found = stretch.wider(review["from"], review["to"])
    if found is None:
        return None
    query = {"ask": review["question"], "from": qa.minute(found[0]), "to": qa.minute(found[1]),
             "second": review["second"], "section": review["section_index"]}
    if review["alert"]:
        query["alert"] = review["alert"]
    return found, address(meeting, "review", **query)


def _text(view, text):
    """A piece of the report, with the frames it names said by their minute."""
    return markdown(view, text, dict.fromkeys(writer.FRAME_REF.findall(text), ""))


def result_page(view, meeting, review, has_image, versions):
    """The proposal next to what the report says, or why nothing could be known (sketch, screens 4 and 5)."""
    span = _range(view, review["from"], review["to"])
    asked = f"<p class=\"hint\">{view.t('app.review.asked', question=review['question'])}</p>"
    section = f"<p class=\"hint\">{view.t('app.review.in_report', section=review['section'])}</p>"
    more = _wider(view, meeting, review)
    if review["state"] == "unread":
        wider = (f"<a class=\"button\" href=\"{e(more[1])}\">{view.t('app.review.look_range', range=_range(view, *more[0]))}</a>"
                 if more else "")
        return _page(view, meeting, view.say("app.review.unread", range=span), (
            f"{asked}{section}<section class=\"card\"><p>{e(review['why_not'])}</p>"
            f"<p><b>{view.t('app.review.stays_pending')}</b> {view.t('app.review.not_guessed')}</p>"
            f"<p class=\"actions\">{wider}<a class=\"button secondary\" href=\"{address(meeting)}\">"
            f"{view.t('app.review.leave')}</a></p></section>"))
    image = ""
    if has_image:
        minute = qa.minute(review.get("screen_second", review["second"]))
        image = (f"<figure><img src=\"{address(meeting, 'review', review['id'], 'image')}\" "
                 f"alt=\"{view.t('app.review.screen_at', minute=minute)}\">"
                 f"<figcaption>{view.t('app.review.screen_at', minute=minute)}</figcaption></figure>")
    quoted = ""
    if review.get("quote"):
        who = f"{e(review['speaker'])}, " if review.get("speaker") else ""
        quoted = f"<blockquote>{who}{qa.minute(review.get('quote_second', review['second']))}: «{e(review['quote'])}»</blockquote>"
    note = f"<p>{e(review['note'])}</p>" if review.get("note") else ""
    if review.get("screen_text"):
        note += f"<p>{view.t('app.review.read_there', text=review['screen_text'])}</p>"
    if review.get("only_screen"):
        note += ("<div class=\"notice\"><b>"
                 f"{view.t('app.review.only_screen', figures=', '.join(map(str, review['only_screen'])))}</b></div>")
    now = _text(view, review["before"]) if review["before"] else f"<p class=\"empty\">{view.t('app.review.says_nothing')}</p>"
    if review["state"] == "proposed":
        ids = _ids(meeting) + _hidden(review=review["id"])
        actions = (_post(view, "/api/review/accept", ids, view.say("app.review.accept"), go=address(meeting, "edit"))
                   + _post(view, "/api/review/discard", ids, view.say("app.review.discard"), "secondary", go=address(meeting))
                   + (f"<a class=\"button secondary\" href=\"{e(more[1])}\">{view.t('app.review.more_minutes')}</a>" if more else ""))
        after = (f"<div class=\"actions\">{actions}</div><p class=\"hint\">"
                 f"{view.t('app.review.accept_makes', next=versions + 1, now=versions)}"
                 f"{' ' + view.t('app.review.accept_image') if has_image else ''}</p>")
    else:
        after = (f"<p><b>{view.t('app.review.accepted', version=review.get('version', '?'))}</b></p>"
                 if review["state"] == "accepted" else f"<p><b>{view.t('app.review.discarded')}</b></p>")
    return _page(view, meeting, view.say("app.review.found", range=span), (
        f"{asked}{section}<div class=\"compare\"><section class=\"summary\"><h3>{view.t('app.review.now')}</h3>{now}</section>"
        f"<section class=\"summary proposal\"><h3>{view.t('app.review.proposed')}</h3>{_text(view, review['after'])}</section></div>"
        f"<section class=\"summary\"><h3>{view.t('app.review.source')}</h3>{image}{quoted}{note}</section>{after}"))


# ── Correcting the report ─────────────────────────────────────────────────────

def _versions_table(view, meeting, rows, changed):
    lines = ""
    for row in reversed(rows):
        said = view.t(VERSION_KEYS[row["kind"]], **({"range": _range(view, row.get("from", 0), row.get("to", 0))}
                                                    if row["kind"] == "review" else {}))
        target = f"{meeting.project['id']}/{meeting.record['id']}/{row['n']}"
        number = view.t("app.version.current", n=row["n"]) if row is rows[-1] else str(row["n"])
        lines += (f"<tr><td>{number}</td><td>{said}<br><span class=\"hint\">{e(view.day(row['utc'])) if row['utc'] else ''}"
                  f"</span></td><td><button type=\"button\" class=\"secondary\" data-open=\"{e(target)}\">"
                  f"{view.t('app.version.open')}</button><span class=\"message\" role=\"status\"></span></td></tr>")
    warned = (f"<div class=\"notice\"><p><b>{view.t('app.version.changed', n=rows[-1]['n'])}</b></p>"
              f"<p>{view.t('app.version.changed_hint')}</p></div>" if changed else "")
    return (f"<section class=\"card\"><h2>{view.t('app.version.title')}</h2>{warned}<table class=\"list\"><tr>"
            f"<th>{view.t('app.version.col')}</th><th>{view.t('app.version.what')}</th><th>Word</th></tr>{lines}</table></section>")


def edit_page(view, meeting, sections, rows, changed, editing=None, findings=""):
    """The report, section by section, and its versions (sketch, screen 6).
    `findings` says which of the project's findings a correction left behind."""
    parts = []
    for one in sections:
        level = min(one.level + 1, 6)
        head = f"<h{level}>{e(one.heading)}</h{level}>"
        if one.index == editing:
            fields = _ids(meeting) + _hidden(section=one.index, version=rows[-1]["n"])
            lines = min(30, max(6, one.body.count("\n") + len(one.body) // 90 + 3))
            parts.append(
                f"<section class=\"edited\" id=\"editing\">{head}<form data-api=\"/api/report/section\" "
                f"data-go=\"{address(meeting, 'edit')}\">{fields}<textarea name=\"body\" rows=\"{lines}\" "
                f"aria-label=\"{e(one.heading)}\">\n{e(one.body)}</textarea><p class=\"hint\">{view.t('app.edit.marks')}</p>"
                f"<p class=\"actions\"><button type=\"submit\">{view.t('app.edit.save')}</button>"
                f"<a class=\"button secondary\" href=\"{address(meeting, 'edit')}\">{view.t('app.edit.cancel')}</a>"
                "<span class=\"message\" role=\"status\"></span></p></form></section>")
            continue
        button = "" if editing is not None else (
            f"<a class=\"button secondary\" href=\"{address(meeting, 'edit', section=one.index)}#editing\" "
            f"aria-label=\"{view.t('app.edit.edit_what', section=one.heading)}\">{view.t('app.edit.edit')}</a>")
        parts.append(f"<section><div class=\"edit-head\">{head}{button}</div>{_text(view, one.body)}</section>")
    return _page(view, meeting, view.say("app.edit.title"), (
        f"{findings}<p class=\"hint\">{view.t('app.edit.hint')}</p>" + _versions_table(view, meeting, rows, changed)
        + f"<div class=\"summary sections\">{''.join(parts)}</div>"))
