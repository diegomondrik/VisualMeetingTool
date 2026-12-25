"""The screens of a project's memory (WI-3.0.0-7), as meetingtool.app.pages
makes the others."""

from urllib.parse import quote, urlencode

from meetingtool.app import memory as logic
from meetingtool.app import review_pages
from meetingtool.app.pages import _known, e, layout_page
from meetingtool.app.review_pages import _hidden, _ids, _page, _post
from meetingtool.memory import records
from meetingtool.summary import qa

KIND_KEYS = {"requirement": "app.finding.requirement", "rule": "app.finding.rule", "fact": "app.finding.fact",
             "question": "app.finding.question"}
STATE_KEYS = {"pending": "app.finding.pending", "confirmed": "app.finding.confirmed", "proposed": "app.finding.proposed",
              "open": "app.finding.open", "answered": "app.finding.answered", "discarded": "app.finding.discarded",
              "replaced": "app.finding.replaced", "conflict": "app.finding.conflict"}
CHOICE_KEYS = {"confirmed": "app.finding.confirmed", "proposed": "app.finding.proposed", "discarded": "app.finding.discard",
               "open": "app.finding.keep_open", "answered": "app.finding.was_answered"}
# How many there are of each state, one and several, in the order they are said.
COUNT_KEYS = {"confirmed": ("app.findings.confirmed_one", "app.findings.confirmed"),
              "conflict": ("app.findings.conflict_one", "app.findings.conflict"),
              "proposed": ("app.findings.proposed_one", "app.findings.proposed"),
              "open": ("app.findings.open_one", "app.findings.open"),
              "pending": ("app.findings.pending_one", "app.findings.pending")}
CLASS_KEYS = {"commercial": "app.class.commercial", "consulting": "app.class.consulting"}
TOPIC_KEYS = {"commercial": "app.topic.commercial", "work": "app.topic.work"}
_MARKS = {"confirmed": " ok", "conflict": " no"}


def address(project, *more, **query):
    base = "/".join(["/p", quote(project["id"]), *map(quote, more)])
    return base + ("?" + urlencode(query) if query else "")


def _count(view, one, many, count):
    return view.t(one if count == 1 else many, count=count)


def _listed(view, parts):
    """'a, b y c', as its language joins a list."""
    return parts[0] if len(parts) < 2 else view.say("app.findings.and", first=", ".join(parts[:-1]), last=parts[-1])


def _day(view, date):
    return e(view.day(date))


# ── The project's tabs ────────────────────────────────────────────────────────

def tabs(view, project, meetings, memory, active):
    """The four parts of a project, with how many of each; without them if its memory cannot be read."""
    counts = {"meetings": meetings}
    if memory is not None:
        counts |= {"findings": len(memory.live()), "conflicts": len(memory.open_conflicts())}
    links = ""
    for name, key, more in (("meetings", "app.tab.meetings", ()), ("findings", "app.tab.findings", ("findings",)),
                            ("conflicts", "app.tab.conflicts", ("conflicts",)),
                            ("document", "app.tab.document", ("document",))):
        said = view.t(key) + (f" ({counts[name]})" if name in counts else "")
        here = " class=\"on\" aria-current=\"page\"" if name == active else ""
        links += f"<a href=\"{address(project, *more)}\"{here}>{said}</a>"
    return f"<nav class=\"tabs\" aria-label=\"{view.t('app.tab.label')}\">{links}</nav>"


def meeting_cell(view, project, record, made, memory):
    """What the project's table says of a meeting's findings."""
    if memory is None:
        return "—"
    states = memory.states()
    found = [one for one in memory.of_meeting(record["id"]) if states[one["id"]] not in records.ENDED]
    where = address(project, "m", record["id"], "findings")
    if not found and not memory.searched(record["id"]):
        return f"<a href=\"{where}\">{view.t('app.findings.search')}</a>" if made else "—"
    said = _count(view, "app.findings.count_one", "app.findings.count", len(found))
    pending = len(memory.pending(record["id"]))
    if pending:
        said += f" · <a href=\"{where}\"><b>{_count(view, 'app.findings.pending_one', 'app.findings.pending', pending)}</b></a>"
    return said


def _tab_page(view, project, meetings, memory, active, body):
    crumbs = f"<p class=\"crumbs\"><a href=\"/\">{view.t('app.nav.projects')}</a> ›</p>"
    return layout_page(view, project["name"], (
        f"{crumbs}<h1>{e(project['name'])}</h1>{tabs(view, project, len(meetings), memory, active)}{body}"), "projects")


# ── One finding ───────────────────────────────────────────────────────────────

def _origin(view, one, meeting=True):
    """'Regla · Relevamiento 1, 12:40, Ana', or who added it."""
    source = one["source"]
    if source["type"] != "meeting":
        by = view.say("app.finding.added_by", who=one["by"], day=view.day(one["utc"])) if one.get("by") else view.say(
            "app.finding.added", day=view.day(one["utc"]))
        said = " · ".join(part for part in (by, source.get("note", "")) if part)
    else:
        minute = qa.minute(one["second"])
        parts = [source["title"], minute, one["speaker"]] if meeting else [one["speaker"], minute]
        said = ", ".join(part for part in parts if part)
    return f"{view.t(KIND_KEYS[one['kind']])} · {e(said)}"


def _quote(view, one):
    """The words said, and who answered."""
    if one["source"]["type"] != "meeting":
        return ""
    reply = one["reply"]
    if reply:
        who = f"{e(reply['speaker'])}, " if reply["speaker"] else ""
        after = f"{who}{qa.minute(reply['second'])}: «{e(reply['quote'])}»"
    elif one.get("reply_unsure"):
        after = f"<span class=\"hint\">{view.t('app.finding.reply_unsure')}</span>"
    else:  # said of what somebody asked for, or asked
        after = f"<span class=\"hint\">{view.t('app.finding.no_reply')}</span>" if one["kind"] in ("requirement", "question") else ""
    apart = (f"<p class=\"hint\">{view.t('app.finding.unquoted', figures=', '.join(one['unquoted']))}</p>"
             if one.get("unquoted") else "")
    return f"<p>«{e(one['quote'])}» {after}</p>{apart}"


def _against(view, memory, one, opened):
    """What other finding says something else, for each contradiction nobody settled (`opened`)."""
    said = ""
    for conflict in opened:
        sides = {side["finding"]: side for side in conflict["sides"]}
        if one["id"] not in sides:
            continue
        side = next(side for name, side in sides.items() if name != one["id"])
        other = memory.finding(side["finding"])
        value, source = records.value_of(side, other), other["source"]
        if source["type"] == "meeting":
            who = other["speaker"] or view.say("app.finding.somebody")
            said += (f"<p><b>{view.t('app.finding.against', meeting=source['title'])}</b> "
                     f"{view.t('app.finding.against_said', who=who, value=value, minute=qa.minute(other['second']))}</p>")
        else:
            said += f"<p><b>{view.t('app.finding.against_added')}</b> {e(value)}</p>"
    return f"<div class=\"notice\">{said}</div>" if said else ""


def _head(view, one, state=""):
    badge = f"<span class=\"state{_MARKS.get(state, '')}\">{view.t(STATE_KEYS[state])}</span>" if state else ""
    return f"<div class=\"head\"><b>{e(one['text'])}</b>{badge}</div>"


def _text_box(view, one, name="text"):
    return (f"<textarea name=\"{name}\" rows=\"2\" maxlength=\"{records.TEXT_CHARS}\" "
            f"aria-label=\"{view.t('app.finding.text')}\">{e(one['text'])}</textarea>")


def _topic(view, chosen, name="topic"):
    """What a finding is about, to be chosen."""
    options = "".join(f"<option value=\"{value}\"{' selected' if value == chosen else ''}>{view.t(key)}</option>"
                      for value, key in TOPIC_KEYS.items())
    return f"<label>{view.t('app.topic.title')} <select name=\"{name}\">{options}</select></label>"


def _money(view, one):
    """A warning for one that speaks of money and is not kept as commercial,
    and why the program kept one that way."""
    if records.was_set_apart(one):
        return f"<p class=\"hint\">{view.t('app.topic.apart')}</p>"
    return (f"<p class=\"hint\">{view.t('app.topic.money')}</p>"
            if records.topic_of(one) != records.TOPICS[0] and records.speaks_of_money(one)
            and not any(row["did"] == "topic" for row in one["history"]) else "")


# ── After a meeting: what to review ───────────────────────────────────────────

def _review_form(view, meeting, memory, pending):
    rows, opened = "", memory.open_conflicts()
    for one in pending:
        name = one["id"]
        choices = "".join(
            f"<label class=\"inline\"><input type=\"radio\" name=\"{logic.CHOSEN}{name}\" value=\"{value}\"> "
            f"{view.t(CHOICE_KEYS[value])}</label>" for value in records.CHOICES[one["kind"]])
        rows += (f"<div class=\"finding\" role=\"group\" aria-label=\"{e(one['text'])}\">{_head(view, one)}"
                 f"<p class=\"hint\">{_origin(view, one, meeting=False)}</p>"
                 f"{_quote(view, one)}{_against(view, memory, one, opened)}{_hidden(**{logic.SEEN + name: records.seen(one)})}"
                 f"<div class=\"choices\">{choices}</div>{_topic(view, records.topic_of(one), logic.TOPIC + name)}{_money(view, one)}<details><summary>{view.t('app.finding.correct_text')}</summary>"
                 f"{_text_box(view, one, logic.WRITTEN + name)}</details></div>")
    return (f"<section class=\"card\" id=\"findings\"><h2>{view.t('app.findings.to_review', count=len(pending))}</h2>"
            f"<p>{view.t('app.findings.to_review_hint')}</p><p class=\"hint\">{view.t('app.topic.hint')}</p><form data-api=\"/api/findings/review\">{_ids(meeting)}{rows}"
            f"<p class=\"actions\"><button type=\"submit\">{view.t('app.findings.save')}</button>"
            "<span class=\"message\" role=\"status\"></span></p></form></section>")


def _cost(view, searches):
    """What some searches cost, also what nobody knows whether it was billed."""
    return _known(view, {name: sum(one.get(name, 0) for one in searches) for name in ("cost_usd", "unknown_usd")})


def _failed(view, memory, meeting_id):
    """What the searches that gave nothing cost."""
    lost = [one for one in memory.searches if one["meeting"] == meeting_id and not one["done"]]
    if not lost or not any(one["cost_usd"] or one.get("unknown_usd") for one in lost):
        return ""
    return f"<p class=\"hint\">{view.t('app.findings.failed_cost', cost=_cost(view, lost))}</p>"


def _searched(view, search):
    """What the last search of a meeting left."""
    paid = (view.t("app.findings.with_chatgpt") if search["subscription"] else
            view.t("app.findings.cost", cost=_cost(view, [search])))
    more = [_count(view, "app.findings.left_out_one", "app.findings.left_out", search["left_out"])] if search["left_out"] else []
    if search["uncompared"]:
        more.append(view.t("app.findings.uncompared", count=search["uncompared"]))
    return f"<p class=\"hint\">{' '.join((view.t('app.findings.searched', day=view.day(search['utc'])), paid, *more))}</p>"


def meeting_block(view, meeting, memory):
    """A meeting's findings, in its own screen."""
    project, identifier = meeting.project, meeting.record["id"]
    pending, search = memory.pending(identifier), memory.searched(identifier)
    where = address(project, "m", identifier, "findings")
    if pending:
        said = (f"<h2>{view.t('app.findings.to_review', count=len(pending))}</h2>"
                f"<p class=\"actions\"><a class=\"button\" href=\"{where}\">{view.t('app.findings.go_review')}</a></p>")
    elif search or memory.of_meeting(identifier):
        states = memory.states()
        found = sum(states[one["id"]] not in records.ENDED for one in memory.of_meeting(identifier))
        said = (f"<h2>{view.t('app.tab.findings')}</h2><p>{_count(view, 'app.findings.count_one', 'app.findings.count', found)}. "
                + (f"<a href=\"{e(address(project, 'findings', meeting=identifier))}\">{view.t('app.findings.see')}</a>" if found else "")
                + "</p>")
    else:
        said = (f"<h2>{view.t('app.tab.findings')}</h2><p class=\"actions\"><a class=\"button secondary\" href=\"{where}\">"
                f"{view.t('app.findings.search')}</a></p>")
    return (f"<section class=\"card\">{said}{_searched(view, search) if search else ''}{_failed(view, memory, identifier)}{_class_form(view, meeting)}</section>")


def class_choices(view, chosen):
    return "".join(f"<label class=\"inline\"><input type=\"radio\" name=\"meeting_class\" value=\"{name}\""
                   f"{' checked' if name == chosen else ''}> {view.t(key)}</label>" for name, key in CLASS_KEYS.items())


def _class_form(view, meeting):
    now = records.class_of(meeting.record)
    return (f"<details><summary>{view.t('app.class.title')}: {view.t(CLASS_KEYS[now])}</summary>"
            f"<form data-api=\"/api/meeting/class\">{_ids(meeting)}<div class=\"choices\">{class_choices(view, now)}</div>"
            f"<p class=\"hint\">{view.t('app.class.use')}</p><p class=\"actions\"><button type=\"submit\" class=\"secondary\">"
            f"{view.t('app.findings.save')}</button><span class=\"message\" role=\"status\"></span></p></form></details>")


def meeting_page(view, meeting, memory, pays, cost):
    """A meeting's findings to review, or the search for them (sketch, screens 2 and 3)."""
    identifier, title = meeting.record["id"], meeting.record["title"]
    pending, search = memory.pending(identifier), memory.searched(identifier)
    changed = changed_block(view, meeting.project, memory, identifier)
    if pending:
        body = _review_form(view, meeting, memory, pending) + (_searched(view, search) if search else "")
    elif search:
        states = memory.states()
        found = [one for one in memory.of_meeting(identifier) if states[one["id"]] not in records.ENDED]
        body = (f"<section class=\"card\"><h2>{view.t('app.findings.reviewed' if memory.of_meeting(identifier) else 'app.findings.none')}"
                f"</h2><p>{view.t('app.findings.nothing_pending') if memory.of_meeting(identifier) else view.t('app.findings.none_hint')}</p>"
                f"{_searched(view, search)}<p class=\"actions\">"
                + (f"<a class=\"button\" href=\"{e(address(meeting.project, 'findings', meeting=identifier))}\">"
                   f"{view.t('app.findings.see')}</a>" if found else "")
                + f"<a class=\"button secondary\" href=\"{review_pages.address(meeting)}\">{view.t('app.finding.to_meeting')}</a></p></section>")
    else:
        paid = (view.t("app.review.pay_chatgpt") if pays["chatgpt"] else
                view.t("app.review.pay_key", company=pays["company"], cost=view.money(cost)))
        body = (f"<form class=\"card\" data-api=\"/api/findings/search\" data-then=\"job\">{_ids(meeting)}"
                f"{_hidden(agreed=logic.agreed(pays, cost))}<h2>{view.t('app.findings.search_here')}</h2>"
                f"<p>{view.t('app.findings.search_hint')}</p>"
                f"<p><b>{view.t('app.review.sent_to', company=pays['company'])}</b> {view.t('app.findings.sent')}</p>"
                f"<p><b>{view.t('app.review.paid_with')}</b> {paid} <span class=\"hint\">{e(pays['label'])}</span></p>{_failed(view, memory, identifier)}"
                f"<p class=\"actions\"><button type=\"submit\">{view.t('app.findings.search')}</button>"
                f"<a class=\"button secondary\" href=\"{review_pages.address(meeting)}\">{view.t('app.review.cancel')}</a>"
                "<span class=\"message\" role=\"status\"></span></p></form>")
    return _page(view, meeting, title, changed + body)


def changed_block(view, project, memory, meeting_id=None):
    """The findings whose line of the report was corrected since (sketch, screen 8)."""
    states = memory.states()
    rows = [one for one in memory.findings if one.get("changed") and states[one["id"]] not in records.ENDED
            and meeting_id in (None, one["source"].get("meeting"))]
    if not rows:
        return ""
    said = ""
    for one in rows:
        ids, now = _hidden(project=project["id"], finding=one["id"], seen=records.seen(one)), one["changed"]["now"]
        long = len(now) > records.TEXT_CHARS
        line = view.t("app.changed.now", text=one["text"], now=now) if now else view.t("app.changed.gone", text=one["text"])
        first = "" if long else _post(view, "/api/finding/report", ids + _hidden(choice="update" if now else "discard"),
                                      view.say("app.changed.update" if now else "app.changed.discard"))
        apart = view.t(TOPIC_KEYS[records.topic_of(one)])
        said += (f"<p>{line}{' ' + view.t('app.changed.long') if long else ''}</p>"
                 f"<p class=\"hint\">{view.t('app.topic.title')}: {apart}</p>{_money(view, one | {'text': now, 'history': []})}<div class=\"actions\">{first}"
                 + _post(view, "/api/finding/report", ids + _hidden(choice="leave"), view.say("app.changed.leave"), "secondary")
                 + "</div>")
    return (f"<div class=\"notice\"><p><b>{_count(view, 'app.changed.title_one', 'app.changed.title', len(rows))}</b></p>"
            f"{said}</div>")


# ── All the findings ──────────────────────────────────────────────────────────

def _history(view, memory, one):
    """Who said the state it has, and when."""
    said, decided = "", memory.decided_by(one["id"])
    row = next((row for row in reversed(one["history"]) if row["did"] == "state"), None)
    if decided is not None:
        key = "app.finding.did_conflict" if decided["winner"] == one["id"] else "app.finding.did_replaced"
        said = view.t(key, question=decided["question"]) + (f" {e(decided['why'])}" if decided["why"] else "")
    elif row is not None and one["source"]["type"] == "meeting":
        state, day = view.say(STATE_KEYS[row["to"]]), view.day(row["utc"])
        said = (view.t("app.finding.did_by", state=state, who=row["by"], day=day) if row["by"] else
                view.t("app.finding.did", state=state, day=day)) + (f" {e(row['why'])}" if row["why"] else "")
    if one.get("first_text") and one["first_text"] != one["text"]:
        said += ("<br>" if said else "") + view.t("app.finding.first_text", text=one["first_text"])
    return f"<p class=\"hint\">{said}</p>" if said else ""


def _finding(view, project, memory, one, state, opened, frame, conflicts):
    ids = _hidden(project=project["id"], finding=one["id"], seen=records.seen(one))
    source, actions = one["source"], ""
    if source["type"] == "meeting":
        minute = qa.minute(one["second"])
        where = address(project, "m", source["meeting"], "said", second=one["second"])
        actions += f"<a class=\"button secondary\" href=\"{e(where)}\">{view.t('app.finding.open_at', minute=minute)}</a>"
        if frame:
            actions += (f"<a class=\"button secondary\" href=\"{address(project, 'm', source['meeting'], 'f', one['frame'])}\">"
                        f"{view.t('app.finding.see_screen')}</a>")
    save = (f"<p class=\"actions\"><button type=\"submit\">{view.t('app.findings.save')}</button>"
            "<span class=\"message\" role=\"status\"></span></p></form></details>")
    actions += (f"<details class=\"do\"><summary class=\"button secondary\">{view.t('app.finding.correct')}</summary>"
                f"<form data-api=\"/api/finding\">{ids}{_text_box(view, one)}{_topic(view, records.topic_of(one))}{save}")
    if memory.decided_by(one["id"]) is None:
        now = one["state"]
        options = "".join(f"<option value=\"{value}\"{' selected' if value == now else ''}>{view.t(STATE_KEYS[value])}</option>"
                          for value in ((now,) if now not in records.CHOICES[one["kind"]] else ()) + records.CHOICES[one["kind"]])
        actions += (f"<details class=\"do\"><summary class=\"button secondary\">{view.t('app.finding.change_state')}</summary>"
                    f"<form data-api=\"/api/finding\">{ids}<label>{view.t('app.finding.state')} <select name=\"state\">{options}"
                    f"</select></label><label>{view.t('app.finding.why')} <input name=\"why\" maxlength=\"{records.WHY_CHARS}\">"
                    f"</label>{save}")
    else:
        actions += f"<a class=\"button secondary\" href=\"{address(project, 'conflicts')}\">{view.t('app.finding.see_conflict')}</a>"
    topic = f" · <b>{view.t('app.topic.commercial')}</b>" if records.topic_of(one) == records.TOPICS[0] else ""
    return (f"<div class=\"finding\" id=\"f-{one['id']}\">{_head(view, one, state)}<p class=\"hint\">{_origin(view, one)}{topic}</p>{_money(view, one)}"
            f"<details{' open' if opened else ''}><summary>{view.t('app.finding.origin')}</summary>{_quote(view, one)}"
            f"{_against(view, memory, one, conflicts)}{_history(view, memory, one)}<div class=\"actions\">{actions}</div></details></div>")


def _select(view, name, label, every, options, chosen):
    rows = "".join(f"<option value=\"{e(value)}\"{' selected' if value == chosen else ''}>{e(said)}</option>"
                   for value, said in options)
    return f"<select name=\"{name}\" aria-label=\"{view.t(label)}\"><option value=\"\">{view.t(every)}</option>{rows}</select>"


def findings_page(view, project, meetings, memory, query, frames):
    """Every finding of the project (sketch, screen 4). `frames` is {finding: whether its image is still there}."""
    states, shown, live = memory.states(), logic.filtered(memory, query), memory.live()
    counted = {state: sum(states[one["id"]] == state for one in live) for state in COUNT_KEYS}
    parts = [view.say(COUNT_KEYS[state][count != 1], count=count) for state, count in counted.items() if count]
    total = _count(view, "app.findings.count_one", "app.findings.count", len(live))
    line = f"<p>{total}{': ' + e(_listed(view, parts)) if parts else ''}.</p>"
    named = {}
    for one in memory.findings:
        if one["source"]["type"] == "meeting":
            named.setdefault(one["source"]["meeting"], f"{one['source']['title']} ({view.day(one['source']['date'])})")
    chosen = {name: query.get(name, "") for name in ("find", "kind", "topic", "state", "meeting")}
    filters = (f"<form method=\"get\" class=\"filters\"><input name=\"find\" value=\"{e(chosen['find'])}\" maxlength=\"200\" "
               f"placeholder=\"{view.t('app.findings.find')}\" aria-label=\"{view.t('app.findings.find')}\">"
               + _select(view, "kind", "app.finding.kind", "app.findings.all_kinds",
                         [(name, view.say(key)) for name, key in KIND_KEYS.items()], chosen["kind"])
               + _select(view, "topic", "app.topic.title", "app.topic.all",
                         [(name, view.say(key)) for name, key in TOPIC_KEYS.items()], chosen["topic"])
               + _select(view, "state", "app.finding.state", "app.findings.all_states",
                         [(name, view.say(key)) for name, key in STATE_KEYS.items()], chosen["state"])
               + _select(view, "meeting", "app.col.meeting", "app.findings.all_meetings", list(named.items()), chosen["meeting"])
               + f"<button type=\"submit\" class=\"secondary\">{view.t('app.findings.filter')}</button></form>")
    ended = len(memory.findings) - len(live)
    asked, conflicts = any(chosen.values()), memory.open_conflicts()
    rows = "".join(_finding(view, project, memory, one, states[one["id"]], len(shown) == 1 or one["id"] == query.get("open"),
                            frames.get(one["id"]), conflicts) for one in shown)
    empty = view.t("app.findings.no_match") if asked else view.t("app.findings.empty")
    matched = (f"<p class=\"hint\">{view.t('app.findings.matched', count=len(shown))} "
               f"<a href=\"{address(project, 'findings')}\">{view.t('app.findings.see_all')}</a></p>" if asked else "")
    kinds = "".join(f"<option value=\"{name}\">{view.t(key)}</option>" for name, key in KIND_KEYS.items())
    added = "".join(f"<option value=\"{name}\">{view.t(STATE_KEYS[name])}</option>" for name in ("confirmed", "proposed"))
    add = (f"<details class=\"do\"><summary class=\"button secondary\">{view.t('app.findings.add')}</summary>"
           f"<form class=\"card\" data-api=\"/api/finding/add\">{_hidden(project=project['id'])}"
           f"<label>{view.t('app.finding.kind')} <select name=\"kind\" id=\"add-kind\">{kinds}</select></label>{_topic(view, 'work')}"
           f"<label>{view.t('app.finding.text')}<textarea name=\"text\" rows=\"2\" maxlength=\"{records.TEXT_CHARS}\" required>"
           f"</textarea></label><label class=\"add-state\">{view.t('app.finding.state')} <select name=\"state\">{added}</select></label>"
           f"<label>{view.t('app.finding.note')} <input name=\"note\" maxlength=\"{records.SOURCE_CHARS}\"></label>"
           f"<p class=\"actions\"><button type=\"submit\">{view.t('app.findings.save')}</button>"
           "<span class=\"message\" role=\"status\"></span></p></form></details>")
    hidden = f"<p class=\"hint\">{_count(view, 'app.findings.ended_one', 'app.findings.ended', ended)}</p>" if ended else ""
    return _tab_page(view, project, meetings, memory, "findings", (
        changed_block(view, project, memory) + filters + line + matched
        + f"<section class=\"card\">{rows or f'<p class={chr(34)}empty{chr(34)}>{empty}</p>'}</section>{hidden}{add}"
        f"<p class=\"hint\">{view.t('app.findings.free')}</p>"))


# ── Contradictions ────────────────────────────────────────────────────────────

def _side(view, side, one):
    source, value = one["source"], records.value_of(side, one)
    if source["type"] == "meeting":
        parts = [one["speaker"], source["title"], view.day(source["date"]), qa.minute(one["second"])]
        said = f"<p>«{e(one['quote'])}»</p>"
    else:
        parts = [view.say("app.finding.added", day=view.day(one["utc"])), one.get("by"), source.get("note")]
        said = f"<p>{e(one['text'])}</p>"
    said += (f"<p>{view.t('app.topic.title')}: <b>{view.t(TOPIC_KEYS[records.topic_of(one)])}</b></p>{_money(view, one)}")
    return (f"<div><p class=\"datum\">{e(value)}</p>{said}<p class=\"hint\">{e(' · '.join(part for part in parts if part))}</p>"
            "</div>")


def _short(text):
    return text if len(text) <= 60 else text[:60].rsplit(" ", 1)[0] + "…"


def conflicts_page(view, project, meetings, memory):
    """What says different things, for the person to say which one holds (sketch, screen 5)."""
    cards, states = "", memory.states()
    for one in memory.open_conflicts():
        sides = [(side, memory.finding(side["finding"])) for side in one["sides"]]
        buttons = "".join(
            f"<button type=\"submit\" class=\"secondary\" name=\"outcome\" value=\"{finding['id']}\">"
            f"{view.t('app.conflict.holds', value=_short(records.value_of(side, finding)))}</button>" for side, finding in sides)
        waiting = (f"<p class=\"hint\">{view.t('app.conflict.unreviewed')}</p>"
                   if any(states[finding["id"]] == "pending" for _, finding in sides) else "")
        note = f"<p class=\"hint\">{view.t('app.conflict.left', why=one['why'])}</p>" if one["why"] else ""
        cards += (f"<form class=\"card\" data-api=\"/api/conflict\">"
                  f"{_hidden(project=project['id'], conflict=one['id'], seen=memory.seen(one))}<h2>{e(one['question'])}</h2>"
                  f"<div class=\"pair\">{''.join(_side(view, *side) for side in sides)}</div>{waiting}{note}"
                  f"<p>{view.t('app.conflict.yours')}</p><label>{view.t('app.conflict.why')}"
                  f"<textarea name=\"why\" rows=\"2\" maxlength=\"{records.WHY_CHARS}\">{e(one['why'])}</textarea></label>"
                  f"<p class=\"actions\">{buttons}<button type=\"submit\" class=\"secondary\" name=\"outcome\" value=\"both\">"
                  f"{view.t('app.conflict.both')}</button><button type=\"submit\" class=\"secondary\" name=\"outcome\" value=\"open\">"
                  f"{view.t('app.conflict.leave')}</button></p><p class=\"message\" role=\"status\"></p>"
                  f"<p class=\"hint\">{view.t('app.conflict.kept')}</p><p class=\"hint\">{view.t('app.conflict.not_hint')} "
                  f"<button type=\"submit\" class=\"link\" name=\"outcome\" value=\"not\">{view.t('app.conflict.not')}</button></p></form>")
    settled = ""
    for one in reversed(memory.settled()):
        sides = {side["finding"]: records.value_of(side, memory.finding(side["finding"])) for side in one["sides"]}
        said = {"one": lambda: view.t("app.conflict.said_one", value=sides[one["winner"]]),
                "both": lambda: view.t("app.conflict.said_both", values=" / ".join(sides.values())),
                "not": lambda: view.t("app.conflict.said_not")}[one["state"]]()
        by = view.t("app.conflict.by", who=one["by"], day=view.day(one["utc"])) if one["by"] else _day(view, one["utc"])
        settled += (f"<div class=\"finding\"><b>{e(one['question'])}</b><p>{said}{' ' + e(one['why']) if one['why'] else ''}</p>"
                    f"<p class=\"hint\">{by}</p>"
                    + _post(view, "/api/conflict/reopen",
                            _hidden(project=project["id"], conflict=one["id"], seen=memory.seen(one)),
                            view.say("app.conflict.undo"), "secondary") + "</div>")
    return _tab_page(view, project, meetings, memory, "conflicts", (
        (cards or f"<p class=\"empty\">{view.t('app.conflict.none')}</p>")
        + (f"<section class=\"card\"><h2>{view.t('app.conflict.settled')}</h2>{settled}</section>" if settled else "")))


# ── The requirements document ─────────────────────────────────────────────────

def document_page(view, project, meetings, memory, found):
    """What the document would hold, and those made before (sketch, screen 6).
    `found` is requirements.contents without what is commercial."""
    sides = {one["id"] for _, both in found.conflicts for _, one in both if one is not None}
    count = len(found.conflicts)
    rows = "".join(f"<tr><td>{view.t(key)}</td><td class=\"number\">{number}</td></tr>" for key, number in (
        ("app.document.confirmed", len(found.confirmed)),
        ("app.document.conflicts", f"{count}" + (
            f" <span class=\"hint\">({_count(view, 'app.findings.count_one', 'app.findings.count', len(sides))})</span>" if count else "")),
        ("app.document.proposed", len(found.proposed)), ("app.document.questions", len(found.questions))))
    notices = ""
    if count:
        notices += (f"<p><b>{_count(view, 'app.document.unsettled_one', 'app.document.unsettled', count)}</b> "
                    f"{view.t('app.document.both_shown')} <a href=\"{address(project, 'conflicts')}\">"
                    f"{view.t('app.document.settle')}</a></p>")
    if found.pending:
        notices += (f"<p><b>{_count(view, 'app.document.pending_one', 'app.document.pending', found.pending)}</b> "
                    f"{view.t('app.document.pending_out')} <a href=\"{e(address(project, 'findings', state='pending'))}\">"
                    f"{view.t('app.document.see_pending')}</a></p>")
    if found.against:
        notices += f"<p>{_count(view, 'app.document.against_one', 'app.document.against', found.against)}</p>"
    left = (f" <span class=\"hint\">{_count(view, 'app.document.commercial_out_one', 'app.document.commercial_out', found.commercial)}"
            "</span>" if found.commercial else "")
    nothing = not found.count and not found.commercial
    made = "".join(
        f"<tr><td>{_day(view, one['utc'])}</td><td>{_count(view, 'app.findings.count_one', 'app.findings.count', one['count'])}</td>"
        f"<td><button type=\"button\" class=\"secondary\" data-open=\"{e(project['id'])}/document/{e(one['id'])}\">"
        f"{view.t('app.version.open')}</button><span class=\"message\" role=\"status\"></span></td></tr>"
        for one in reversed(memory.documents))
    earlier = (f"<section class=\"card\"><h2>{view.t('app.document.earlier')}</h2><table class=\"list\"><tr>"
               f"<th>{view.t('app.col.date')}</th><th>{view.t('app.document.had')}</th><th>Word</th></tr>{made}</table>"
               f"<p class=\"hint\">{view.t('app.document.earlier_hint')}</p></section>" if made else "")
    return _tab_page(view, project, meetings, memory, "document", (
        f"<section class=\"card\"><h2>{view.t('app.document.title')}</h2><p>{view.t('app.document.what')}</p>"
        f"<table class=\"list counts\">{rows}</table>{f'<div class={chr(34)}notice{chr(34)}>{notices}</div>' if notices else ''}"
        f"<form data-api=\"/api/requirements\">{_hidden(project=project['id'])}<label><input type=\"checkbox\" name=\"commercial\" "
        f"value=\"yes\"> {view.t('app.document.commercial')}{left}</label><p class=\"actions\"><button type=\"submit\""
        f"{' disabled' if nothing else ''}>{view.t('app.document.create')}</button><span class=\"message\" role=\"status\"></span></p>"
        f"</form><p class=\"hint\">{view.t('app.document.hint')}</p></section>{earlier}"))


# ── The meeting at a minute ───────────────────────────────────────────────────

def said_page(view, meeting, turns, at, second, video_there):
    """What was being said, and what the video shows, at a finding's minute."""
    rows = ""
    for number, (start, speaker, text) in enumerate(turns):
        who = f"{e(speaker)}: " if speaker else ""
        rows += f"<p{' class=notice' if number == at else ''}><b>{qa.minute(int(start))}</b> {who}{e(text)}</p>"
    minute, image = qa.minute(second), ""
    if video_there:
        where = review_pages.address(meeting, "at", second=second, moved=meeting.offset)
        image = (f"<div class=\"summary bare\"><figure><img src=\"{e(where)}\" alt=\"{view.t('app.review.video_at', minute=minute)}\">"
                 f"<figcaption>{view.t('app.review.video_at', minute=minute)}</figcaption></figure></div>")
    return _page(view, meeting, view.say("app.finding.at", minute=minute), (
        f"<section class=\"card\">{image}{rows}</section><p class=\"actions\"><a class=\"button secondary\" "
        f"href=\"{review_pages.address(meeting)}\">{view.t('app.finding.to_meeting')}</a></p>"))


# ── In other screens ──────────────────────────────────────────────────────────

def images_hint(view, count):
    """What deleting a meeting's images takes from its findings."""
    if not count:
        return ""
    return (f"<p><b>{_count(view, 'app.images.used_one', 'app.images.used', count)}</b> "
            f"{view.t('app.images.used_hint')}</p>")


def new_meeting_block(view, pays):
    """What the form of a new meeting says of the project's memory (sketch, screen 9)."""
    return (f"<fieldset><legend>{view.t('app.memory.title')}</legend><label><input type=\"checkbox\" name=\"findings\" "
            f"value=\"yes\" checked> {view.t('app.findings.at_end')}</label><p class=\"hint\">{view.t('app.findings.at_end_hint', company=pays["company"])}</p>"
            f"<p class=\"field\"><b>{view.t('app.class.title')}</b></p><div class=\"choices\">{class_choices(view, 'consulting')}</div>"
            f"<p class=\"hint\">{view.t('app.class.hint')}</p>{_hidden(findings_with=pays['model'])}</fieldset>")


def person_block(view, name, limit):
    return (f"<section class=\"card\"><h2>{view.t('app.person.title')}</h2><form data-api=\"/api/person\" data-then=\"reload\">"
            f"<label>{view.t('app.person.hint')} <input name=\"name\" maxlength=\"{limit}\" value=\"{e(name)}\"></label>"
            f"<button type=\"submit\">{view.t('app.findings.save')}</button><p class=\"message\" role=\"status\"></p></form></section>")
