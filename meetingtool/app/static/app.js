// MeetingTool's page. Every change goes to the server as JSON (or a raw
// upload) with the X-MeetingTool header; what comes back is placed with
// textContent, never as HTML. Every text it shows is an entry of the list of
// messages, in the application's language: the page brings them in the
// data-texts attribute of its body (meetingtool/app/pages.py).
"use strict";

const HEADERS = { "X-MeetingTool": "1" };
let TEXTS = {};

function text(key, values) {
  let said = Object.prototype.hasOwnProperty.call(TEXTS, key) ? TEXTS[key] : key;
  for (const [name, value] of Object.entries(values || {})) said = said.split("{" + name + "}").join(String(value));
  return said;
}

function money(value) {
  if (value > 0 && value < 0.005) return "<" + money(0.01);
  return dollars(value, 2);
}

function dollars(value, decimals) {
  const fixed = Number(value || 0).toFixed(decimals);
  return "US$" + (document.documentElement.lang === "es" ? fixed.replace(".", ",") : fixed);
}

function say(form, message, bad) {
  const place = form.querySelector(".message");
  if (place) {
    place.textContent = message;
    place.classList.toggle("bad", Boolean(bad));
  }
}

// What failed, with what came from outside the program as its detail.
function failure(answer, fallback) {
  const details = Array.isArray(answer.detail) ? answer.detail : [];
  return [answer.error || text(fallback)].concat(details.map((detail) => text("js.detail", { detail: detail })))
    .join(" — ");
}

async function send(path, data) {
  const response = await fetch(path, {
    method: "POST",
    headers: Object.assign({ "Content-Type": "application/json" }, HEADERS),
    body: JSON.stringify(data || {}),
    credentials: "same-origin",
  });
  const answer = await response.json().catch(() => ({ error: text("js.unreadable") }));
  if (!response.ok) throw new Error(failure(answer, "js.failed"));
  return answer;
}

function upload(path, file) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("PUT", path);
    request.setRequestHeader("X-MeetingTool", "1");
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.onload = () => {
      let answer = {};
      try { answer = JSON.parse(request.responseText); } catch (error) { answer = { error: text("js.unreadable") }; }
      if (request.status >= 200 && request.status < 300) resolve(answer);
      else reject(new Error(failure(answer, "js.upload_failed")));
    };
    request.onerror = () => reject(new Error(text("js.connection_lost")));
    request.send(file);
  });
}

function fields(form) {
  const data = {};
  for (const element of form.elements) {
    if (!element.name || element.type === "file") continue;
    if ((element.type === "radio" || element.type === "checkbox") && !element.checked) continue;
    if (element.dataset.list) (data[element.name] = data[element.name] || []).push(element.value);
    else data[element.name] = element.value;
  }
  return data;
}

function apiForms() {
  for (const form of document.querySelectorAll("form[data-api]")) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) return;
      say(form, text("js.wait"));
      try {
        const data = fields(form);
        // A form with several buttons says which one was pressed.
        if (event.submitter && event.submitter.name) data[event.submitter.name] = event.submitter.value;
        const answer = await send(form.dataset.api, data);
        if (form.dataset.then === "project") window.location.href = "/p/" + encodeURIComponent(answer.id);
        else if (form.dataset.then === "job") window.location.href = "/job/" + encodeURIComponent(answer.job);
        else if (form.dataset.go) window.location.href = form.dataset.go;
        else window.location.reload();
      } catch (error) {
        say(form, error.message, true);
      }
    });
  }
}

function openButtons() {
  for (const button of document.querySelectorAll("button[data-open]")) {
    button.addEventListener("click", async () => {
      const holder = button.parentElement;
      try {
        await send("/api/open", { target: button.dataset.open });
        say(holder, text("js.opening"));
      } catch (error) {
        say(holder, error.message, true);
      }
    });
  }
}

// A file of the settings (the Word template, the logo), sent to its own address.
function settingForm(id, field, address, choose, checking) {
  const form = document.getElementById(id);
  if (!form) return;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = form.elements[field].files[0];
    if (!file) return say(form, text(choose), true);
    say(form, text(checking));
    try {
      await upload(address + "?name=" + encodeURIComponent(file.name), file);
      window.location.reload();
    } catch (error) {
      say(form, error.message, true);
    }
  });
}

// Blocks that show or hide with a button (what asks before the images are deleted).
function shownBlocks() {
  for (const button of document.querySelectorAll("button[data-show], button[data-hide]")) {
    button.addEventListener("click", () => {
      const block = document.getElementById(button.dataset.show || button.dataset.hide);
      const opener = document.querySelector("button[data-show]");
      block.hidden = !button.dataset.show;
      opener.hidden = !block.hidden;
    });
  }
}

// The images of several meetings: the button says how many and how much, and asks before.
function imagesForm() {
  const form = document.getElementById("images");
  if (!form) return;
  const button = form.querySelector("button[type=submit]");
  const draw = () => {
    const chosen = Array.from(form.querySelectorAll("input[data-mb]")).filter((box) => box.checked);
    const mb = chosen.reduce((sum, box) => sum + Number(box.dataset.mb), 0);
    const values = { count: chosen.length, mb: mb };
    button.disabled = !chosen.length;
    button.textContent = !chosen.length ? text("js.images.choose") :
      chosen.length === 1 ? text("js.images.delete_one", values) : text("js.images.delete", values);
    form.dataset.confirm = chosen.length === 1 ? text("js.images.confirm_one", values) : text("js.images.confirm", values);
  };
  form.addEventListener("change", draw);
  draw();
}

// What is used of the meeting, and the video, picked in the system's own dialog (the page never learns a path by itself).
function meetingChoices(form) {
  const draw = () => {
    for (const element of form.querySelectorAll("[data-use]")) {
      element.hidden = element.dataset.use !== form.elements.use.value;
    }
  };
  form.addEventListener("change", draw);
  draw();
  // The class follows the type of meeting until the person chooses it.
  let chosen = false;
  form.addEventListener("change", (event) => {
    if (event.target.name === "meeting_class") chosen = true;
    if (event.target.name !== "meeting_type" || chosen) return;
    form.elements.meeting_class.value = event.target.selectedOptions[0].dataset.class || "consulting";
  });
  const place = document.getElementById("video-path");
  const clear = document.getElementById("clear-video");
  const choose = (video, path) => {
    form.elements.recording.value = video;
    place.textContent = path || place.dataset.none;
    clear.hidden = !video;
  };
  clear.addEventListener("click", () => choose("", ""));
  const button = document.getElementById("choose-video");
  button.addEventListener("click", async () => {
    button.disabled = true;
    say(form, "");
    try {
      const answer = await send("/api/video/choose");
      if (answer.video) choose(answer.video, answer.path);
    } catch (error) {
      say(form, error.message, true);
    }
    button.disabled = false;
  });
}

// What could go over a spending cap, one table a cap (WI-3.0.0-4).
const CAP_SPENT = { meeting: "js.cap.spent.meeting", project: "js.cap.spent.project", month: "js.cap.spent.month" };
const CAP_LIMIT = { meeting: "js.cap.limit.meeting", project: "js.cap.limit.project", month: "js.cap.limit.month" };

function element(name, content, mark) {
  const made = document.createElement(name);
  if (content) made.textContent = content;
  if (mark) made.className = mark;
  return made;
}

function capTables(over, worst) {
  return over.map((cap) => {
    // Cents, unless the total and the cap would look the same.
    const figure = Math.abs(cap.total - cap.limit) < 0.01 ? (value) => dollars(value, 4) : money;
    const table = element("table", "", "list caps");
    for (const [label, value] of [[text(CAP_SPENT[cap.cap]), cap.spent], [worst, cap.worst],
      [text("js.cap.total"), cap.total], [text(CAP_LIMIT[cap.cap]), cap.limit]]) {
      const row = element("tr");
      cell(row, label);
      cell(row, figure(value));
      table.appendChild(row);
    }
    return table;
  });
}

function actionButton(label, mark, act) {
  const button = element("button", label, mark);
  button.type = "button";
  button.addEventListener("click", act);
  return button;
}

// The meeting could go over the month's caps: nothing was sent, and it is only if the person allows it.
function askBefore(form, over) {
  const block = element("div", "", "card");
  const notice = element("div", "", "notice");
  notice.appendChild(element("b", text("js.cap.before")));
  const back = () => {
    block.remove();
    form.hidden = false;
    say(form, "");
    form.querySelector("button[type=submit]").disabled = false;
  };
  const actions = element("p", "", "actions");
  const allow = actionButton(text("js.cap.allow_run"), "", () => {
    back();
    form.dataset.allowed = JSON.stringify(Object.fromEntries(over.map((cap) => [cap.cap, cap.total])));
    form.requestSubmit();
  });
  actions.append(allow, actionButton(text("js.cap.lower"), "secondary", () => {
    back();
    form.elements.max_cost.select();
  }), actionButton(text("js.cap.cancel"), "secondary", () => {
    window.location.href = "/p/" + encodeURIComponent(form.dataset.project);
  }));
  block.append(notice, ...capTables(over, text("js.cap.worst_run")), element("p", text("js.cap.nothing")), actions,
    element("p", text("js.cap.once"), "hint"));
  form.hidden = true;
  form.after(block);
  allow.focus();
}

function processForm() {
  const form = document.getElementById("process");
  if (!form) return;
  meetingChoices(form);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button[type=submit]");
    const data = fields(form);
    data.project = form.dataset.project;
    data.max_cost = Number(data.max_cost);
    if (form.dataset.allowed) data.over_the_month = JSON.parse(form.dataset.allowed);
    delete form.dataset.allowed;
    const transcript = form.elements.transcript.files[0];
    if (!transcript) return say(form, text("js.missing_transcript"), true);
    if (data.use === "screen" && !data.recording) return say(form, text("js.screen_needs_video"), true);
    button.disabled = true;
    try {
      say(form, text("js.uploading_transcript"));
      data.transcript = (await upload("/api/upload?kind=transcript&name=" + encodeURIComponent(transcript.name),
        transcript)).upload;
      const notes = form.elements.notes ? form.elements.notes.files[0] : null;
      if (notes) {
        say(form, text("js.uploading_notes"));
        data.notes = (await upload("/api/upload?kind=notes&name=" + encodeURIComponent(notes.name), notes)).upload;
      }
      say(form, text("js.starting"));
      const answer = await send("/api/process", data);
      if (answer.over) return askBefore(form, answer.over);
      window.location.href = "/job/" + encodeURIComponent(answer.job);
    } catch (error) {
      say(form, error.message, true);
      button.disabled = false;
    }
  });
}

function cell(row, value) {
  const td = document.createElement("td");
  td.textContent = value;
  row.appendChild(td);
}

const STATES = { pending: "js.state.pending", running: "js.state.running", paused: "js.state.paused", done: "js.state.done",
  skipped: "js.state.skipped", failed: "js.state.failed" };

function duration(seconds) {
  const whole = Math.round(seconds);
  return whole >= 60 ? Math.floor(whole / 60) + " min " + (whole % 60) + " s" : whole + " s";
}

// A cost that is not known is said, never shown as nothing.
function stageCost(stage) {
  if (!stage.unknown_usd) return money(stage.cost_usd);
  const known = stage.cost_usd - stage.unknown_usd;
  return known >= 0.005 ? text("js.cost.and_unknown", { known: money(known) }) : text("js.cost.unknown");
}

function drawJob(place, job) {
  place.replaceChildren();
  const title = document.createElement("h2");
  title.textContent = job.title;
  place.appendChild(title);
  const table = document.createElement("table");
  table.className = "list";
  const head = document.createElement("tr");
  for (const key of ["js.col.stage", "js.col.state", "js.col.time", "js.col.cost"]) {
    const th = document.createElement("th");
    th.textContent = text(key);
    head.appendChild(th);
  }
  table.appendChild(head);
  for (const stage of job.stages) {
    const row = document.createElement("tr");
    row.className = "stage " + stage.state;
    cell(row, stage.label);
    cell(row, Object.prototype.hasOwnProperty.call(STATES, stage.state) ? text(STATES[stage.state]) : stage.state);
    cell(row, stage.state === "pending" || stage.state === "skipped" ? "" : duration(stage.seconds));
    cell(row, stage.state === "pending" || stage.state === "skipped" ? "" :
      stage.subscription ? text("js.with_chatgpt") : stageCost(stage));
    table.appendChild(row);
  }
  place.appendChild(table);
  const spent = document.createElement("p");
  spent.textContent = text("js.spent", { spent: money(job.spent_usd), ceiling: money(job.max_cost_usd),
    seconds: Math.round(job.seconds) }) +
    (job.before_usd ? " " + text("js.spent_before", { before: money(job.before_usd) }) : "");
  place.appendChild(spent);
  if (job.note) place.appendChild(element("p", job.note, "notice"));
  if (job.kind !== "meeting" && job.state !== "running" && job.state !== "paused") {
    reviewEnd(place, job);
  } else if (job.state === "done") {
    const done = document.createElement("p");
    const link = document.createElement("a");
    link.className = "button";
    link.href = "/p/" + encodeURIComponent(job.project) + "/m/" + encodeURIComponent(job.meeting);
    link.textContent = text("js.see_meeting");
    done.appendChild(link);
    place.appendChild(done);
  } else if (job.state === "paused") {
    if (job.pause.kind === "cap") capNotice(place, job);
    else pausedNotice(place, job);
  } else if (job.state === "failed") {
    const failed = document.createElement("p");
    failed.className = "bad";
    failed.textContent = text("js.failed_at", { stage: job.failed_stage, error: job.error });
    place.appendChild(failed);
    for (const detail of job.detail || []) {
      const said = document.createElement("p");
      said.className = "hint detail";
      said.textContent = text("js.detail", { detail: detail });
      place.appendChild(said);
    }
    if (job.kept) keptNotice(place, job);
    const back = document.createElement("a");
    back.href = "/p/" + encodeURIComponent(job.project) + "/new";
    back.textContent = text("js.retry");
    place.appendChild(back);
  }
}

// What was asked of a saved meeting (a stretch, its findings): what was found has its own page; a failure leaves the
// report as it was.
function reviewEnd(place, job) {
  const meeting = "/p/" + encodeURIComponent(job.project) + "/m/" + encodeURIComponent(job.meeting);
  if (job.state === "done") {
    window.location.replace(meeting + (job.kind === "findings" ? "/findings" : "/review/" + encodeURIComponent(job.review)));
    return;
  }
  place.appendChild(element("p", text("js.review.failed_at", { stage: job.failed_stage, error: job.error }), "bad"));
  for (const detail of job.detail || []) {
    place.appendChild(element("p", text("js.detail", { detail: detail }), "hint detail"));
  }
  const back = element("a", text("js.see_meeting"), "button");
  back.href = meeting;
  place.appendChild(back);
}

// The buttons of a run that waits: each sends what the person chose.
function decisions(job, choices) {
  const actions = element("p", "", "actions");
  const message = element("span", "", "message");
  message.setAttribute("role", "status");
  choices.forEach(([choice, label], at) => actions.appendChild(actionButton(label, at ? "secondary" : "", async () => {
    const buttons = actions.querySelectorAll("button");
    buttons.forEach((button) => { button.disabled = true; });
    try {
      await send("/api/job/decide", { job: job.id, choice: choice, question: job.pause.id });
    } catch (error) {
      buttons.forEach((button) => { button.disabled = false; });
      message.textContent = error.message;
      message.classList.add("bad");
    }
  })));
  actions.appendChild(message);
  return actions;
}

// A request that could go over a spending cap: it is not sent unless the person allows it.
function capNotice(place, job) {
  const pause = job.pause;
  const notice = element("div", "", "notice");
  const refused = pause.error || (pause.detail || []).length;
  notice.appendChild(element("b", refused ? text("js.cap.refused") : text("js.cap.next")));
  if (pause.error) notice.appendChild(element("p", text("js.cap.why", { error: pause.error })));
  for (const detail of pause.detail || []) {
    notice.appendChild(element("p", text("js.detail", { detail: detail }), "hint detail"));
  }
  place.append(notice, ...capTables(pause.over, text("js.cap.worst")),
    decisions(job, [["allow", text("js.cap.allow", { cost: money(pause.worst_usd) })], ["stop", text("js.pause.stop")]]),
    element("p", text("js.cap.waits"), "hint"));
}

// The plan's quota ran out: the run waits for the person, and a paid key is used only if they press its button.
function pausedNotice(place, job) {
  const notice = document.createElement("div");
  notice.className = "notice";
  const title = document.createElement("b");
  title.textContent = job.pause.quota ? text("js.pause.title") : text("js.pause.failed", { error: job.pause.error });
  const said = document.createElement("p");
  said.textContent = (job.pause.until ? text("js.pause.until", { until: job.pause.until }) + " " : "") +
    text("js.pause.kept");
  notice.append(title, said);
  for (const detail of job.pause.detail || []) {
    const more = document.createElement("p");
    more.className = "hint detail";
    more.textContent = text("js.detail", { detail: detail });
    notice.appendChild(more);
  }
  const choices = [["again", text("js.pause.again")]];
  if (job.pause.key) choices.push(["key", text("js.pause.key", { cost: money(job.pause.cost_usd) })]);
  choices.push(["stop", text("js.pause.stop")]);
  const never = document.createElement("p");
  never.className = "hint";
  never.textContent = text("js.pause.never");
  place.append(notice, decisions(job, choices), never);
}

// A failed run that kept what was paid (WI20): what was kept, and a button to discard it.
function keptNotice(place, job) {
  const notice = document.createElement("p");
  notice.className = "hint kept";
  notice.textContent = text("js.kept", {
    paid: stageCost({ cost_usd: job.kept.paid_usd, unknown_usd: job.kept.unknown_usd }) });
  place.appendChild(notice);
  const form = document.createElement("p");
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text("js.discard");
  const message = document.createElement("span");
  message.className = "message";
  message.setAttribute("role", "status");
  button.addEventListener("click", async () => {
    if (!window.confirm(text("js.discard_confirm"))) return;
    try {
      await send("/api/kept/discard", { project: job.project, run: job.kept.run });
      notice.remove();
      button.remove();
      message.textContent = text("js.discarded");
    } catch (error) {
      message.textContent = error.message;
      message.classList.add("bad");
    }
  });
  form.appendChild(button);
  form.appendChild(message);
  place.appendChild(form);
}

function jobPage() {
  const place = document.getElementById("job");
  if (!place) return;
  let question = "";  // the one on the page: it is drawn once, so that its buttons stay as they are
  const poll = async () => {
    try {
      const response = await fetch("/api/jobs/" + encodeURIComponent(place.dataset.job), { credentials: "same-origin" });
      const job = await response.json();
      const asked = job.pause ? job.pause.id : "";
      if (!asked || asked !== question) drawJob(place, job);
      question = asked;
      if (job.state === "running" || job.state === "paused") setTimeout(poll, 1000);
    } catch (error) {
      place.textContent = text("js.connection_job");
    }
  };
  poll();
}

async function runningBanner() {
  const banner = document.getElementById("running");
  if (!banner || document.getElementById("job")) return;
  try {
    const response = await fetch("/api/running", { credentials: "same-origin" });
    const answer = await response.json();
    if (!answer.job) return;
    const link = document.createElement("a");
    link.href = "/job/" + encodeURIComponent(answer.job.id);
    link.textContent = text("js.running", { title: answer.job.title });
    banner.replaceChildren(link);
    banner.hidden = false;
  } catch (error) {
    // no banner
  }
}

document.addEventListener("DOMContentLoaded", () => {
  try { TEXTS = JSON.parse(document.body.dataset.texts || "{}"); } catch (error) { TEXTS = {}; }
  shownBlocks();
  imagesForm();
  apiForms();
  openButtons();
  settingForm("template", "template", "/api/template", "js.choose_template", "js.checking_template");
  settingForm("logo", "logo", "/api/logo", "js.choose_logo", "js.checking_logo");
  processForm();
  jobPage();
  runningBanner();
});
