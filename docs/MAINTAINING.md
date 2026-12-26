# Maintaining MeetingTool

For whoever keeps this program running. It is the map as the code is today;
why each thing is as it is stays in the work items under `.ingol/work-items/`
and their evidence under `docs/evidence/`. Every file, function and command
named between backticks here is checked to exist by
`docs/evidence/01M4CM3YV9HEAHSW5V5ER4V8W7/check_guide.py`; run it after
editing this file.

## 1. The flow, and where untrusted input enters

A meeting goes through four stages. Each is a function with a command of its
own, and the application runs the same functions in this order.

- Frames: `extract.extract_frames` selects frames of the recording and writes
  `frame_NNN_tHH-MM-SS.jpg` files (`python -m meetingtool.frames`).
- Reading: `gemini.read_frames` has Gemini say what each frame shows and
  writes `frames_read.md` (`python -m meetingtool.reading read`).
- Summary or register: `writer.write_summary` writes `summary.md`;
  `qa.write_register` writes `qa.json` and the register as `summary.md`
  (`python -m meetingtool.summary`, with `--format qa` for the register).
  In the application each task has its model (`company.task_model`), among
  those of the list in use for the way of paying chosen. The commands write
  the summary with `providers.DEFAULT_MODEL` unless `--model` says another,
  and use Gemini for the frames and the register.
- Report: `document.build_report` builds `summary.docx` from `summary.md` and
  its frames, with no network (`python -m meetingtool.report build`).

After it, and only when the person asks (or chose so in Settings,
`company.reviews_mode`), a stretch of the meeting can be looked at again and
the report corrected (`meetingtool/review/`, WI-3.0.0-6):

- What the report could not know comes in the summary's same answer, as
  `UNSEEN` lines (`writer.ALERT_RULE`, taken out by `writer.take_alert_lines`,
  kept by `writer.keep_alerts`); the register's are the answers that relied on
  the screen and have no image.
- `search.moments` finds when something is spoken of, with no AI.
  `stretch.screens` takes the screens that change in those minutes: they are
  what is sent, never the video, whichever the company. `proposal.ask` sends
  them and `proposal.check_answer` refuses what is not supported.
- A proposal changes nothing. `reviews.accept` puts it in the report and
  `reviews.save_section` what the person wrote, both through `versions.save`,
  which builds the new version apart and keeps the one before.
- `jobs.Runner` runs a review as it runs a meeting, one at a time
  (`_run_review`), and the automatic ones after the meeting is saved
  (`_automatic_reviews`), where a failure does not fail the meeting.

What a project remembers of its meetings is `meetingtool/memory/`
(WI-3.0.0-7), shown by `meetingtool/app/memory_pages.py`:

- `finding.ask` sends one request, text only, with the report, the transcript
  and the findings the project has, to the model that writes the summaries
  (`memory.way_to_pay` in the application). It runs at the end of a meeting
  when its form asked for it (`_automatic_findings`, within that meeting's
  cap, and a failure does not fail the meeting) or for an earlier meeting when
  the person asks (`_run_findings`). A meeting is searched once.
- `records` keeps the findings and the contradictions. A finding's state is
  what the person said of it, and `Memory.states` works out what the
  contradictions add: undoing one gives both findings back what they had.
  Nothing is deleted, and each change carries a mark of what the page showed
  (`records.seen`), so that an old page does not write over a newer one.
- What is confirmed goes into the project's knowledge
  (`store.render_knowledge`), after the meetings and out of the context, whose
  figures count as said.
- What is commercial is kept apart: `store.knowledge_for` gives the report of a
  meeting that is not commercial the knowledge without the summaries of the
  commercial ones, without the sentences of the others that speak of money
  (`records.without_money`) and without the findings of a commercial topic
  (`records.topic_of`). The model proposes the topic; in a commercial meeting,
  one with a usual word of money (`records.speaks_of_money`; it does not know
  them all) is commercial whatever the model says, until a person says its
  topic, and so is one with the price or the rates of the project in any
  meeting (`records._DEAL`): when it is found, when its report is corrected and when its meeting
  becomes commercial (`records._set_apart`). One with no topic always is.
  `requirements.contents` leaves out the same findings, and
  `requirements.origin` the titles of the commercial meetings.
- `records.report_changed` notices, when a report is corrected, the findings
  whose line changed (`records.line_of`); the person says what to do.
- `requirements.create` makes the requirements document through
  `document.build_report`, with no AI.

`python -m meetingtool.projects` keeps projects and meetings
(`store.add_meeting`). `python -m meetingtool app` starts the application
(`server.serve`): a server on 127.0.0.1 whose `jobs.Runner` runs the stages
in a thread, one run at a time, under the spending caps of Settings
(`spending.Meter`, shared through `gemini.new_counters`). Every text the program says is an entry of
`meetingtool/texts/<language>.py`.

The list of models (`meetingtool/models/catalog.json`, read by `models.check`):

- Each model has its price with the day each holds from, the tasks it may do
  and through what (a key or the ChatGPT subscription), and whether that was
  tested; `recommended` says one for each way of paying and task. A way of
  paying other than the first three is offered only if it is there: that is
  how "Claude only" is turned on or off.
- Settings brings the list published in `main` (`company.find_models`,
  `models.fetch`) and uses it if its `revision` is higher: raise `revision` and
  `updated` in every change. No model in use changes by itself, except one that
  is taken out: its place goes to the one `successors` names (of the same
  company), or to the recommended one, and Settings says it. If that one is of
  another company, the application asks the person to choose before it
  processes a meeting. A price under a quarter of the one the installed version
  carries is refused as a mistake. Do not take a way of paying out once it was
  published: whoever uses it refuses the whole list.
- A new version of the application can recommend a model of another company to
  someone who never chose one, with several keys: say it in its release notes.
- `reviewed` is the newest version somebody looked at of each provider: the
  models later than it are shown as not tested (`models.unreviewed`). When a
  new one is looked at and discarded, raise it.
- Check by hand the price of a model that is new to the list: nothing else can
  tell that it is a mistake.
- To add or recommend a model: put it in the list as untested, with its price
  and its source in the commit; compare it with `tools/compare_models.py`,
  whose first lines say how; show the owner `page.html`; and change the list
  with their approval, through a pull request.

The providers (`meetingtool/summary/providers.py`):

- `providers.use` puts a list in use in the process; `providers.MODELS` is made
  from it. A cost is counted at the price of the day it is paid
  (`gemini.price_on`, `gemini.today`).
- Each `providers.Provider` says where the request goes and with which header
  (`providers.Provider.headers`), what it holds (`providers.Provider.payload`),
  and turns the answer into Gemini's shape (`providers.Provider.normalize`), so
  `gemini.call_checked`, `writer.check_summary` and the paid answers kept work
  the same for every model. Requests go by plain HTTP (`gemini.post_generate`),
  with no library of any provider.
- Keys: one per provider in the Windows Credential Manager, named
  VisualMeetingTool/ and the provider's name (the field key_name of each provider). Gemini's is the credential functions' default;
  the others are read, saved and deleted by name (`server.App.saved_keys`,
  `server.App.key_provider`); `jobs.Runner.start` checks both keys before
  anything is spent.
- The frames and the register are written in Gemini's shape, and
  `providers.KeyChannel` puts them in the provider's
  (`providers.Provider.from_gemini`; the list may offer OpenAI's key for the
  summary and the reviews, and not for the frames nor the register). `providers.summary_ceiling` is the summary's own default on
  the command line.
- What each provider receives is in the user manual's Privacy section; keep it
  true when a provider or a model is added.

What reaches the program from outside, and what looks at it first:

- Uploads (transcript, a participant's notes, template, logo; the recording is
  not uploaded: `meetingtool/app/media.py` reads it where it is): `server.Handler._put`
  checks the kind, the suffix and the size (`server.UPLOAD_SUFFIXES`,
  `server.UPLOAD_LIMITS`) and writes it under a name the server makes
  (`jobs.Uploads.new_path`); a run takes only a name of that shape
  (`jobs.Uploads.get`). A logo goes through `company.check_logo`: an SVG is
  refused, the image is decoded and written again without its metadata.
- The request to process: `jobs.check_request` (project, date, type, language,
  format, ceiling, a transcript with speakers for the register).
- Transcripts (`.docx` or `.txt`): `transcript.read_turns` decodes them
  (`transcript.names_no_one` tells a transcript with no speaker) and refuses
  with `transcript.TranscriptError`.
- A participant's notes (`.docx` or `.txt`, optional, WI-2.0.0): uploaded as
  the kind `notes` (`jobs.NOTES_SUFFIXES`), read by `writer.read_notes` as a
  transcript is (only the words of the main part of the document, nothing it links to),
  refused when empty or longer than `writer.NOTES_LIMIT`, and sent after
  `writer.MATERIAL`; who took them is cleaned by `writer.clean_author`. A
  project's context, typed on its screen, is kept by `store.set_context`
  (at most `store.CONTEXT_LIMIT` characters) and shown escaped.
- Company templates: `document.template_bytes` refuses macros
  (`document.carries_macros`) and anything that loads or runs content from
  outside (`document.active_content`, `document.field_instructions`,
  `document.compatibility_problems`); the only fields allowed are
  `document.ALLOWED_FIELDS`. Each finished report is checked again by
  `document.check_active_content` and `document.check_report`.
- The recording: `extract.extract_frames` opens only a local file, turns what
  the decoder refuses into `extract.FramesError`, and writes only outside a git
  work tree (`extract.enclosing_git_work_tree`).
- The models' answers (Gemini's, and the summary's provider's in Gemini's
  shape after `providers.Provider.normalize`): every paid request goes through `gemini.call_checked`
  with the stage's check, which refuses a bad answer and allows one retry:
  `gemini.check_answer` (reading), `writer.check_summary` (headings, language,
  empty sections, the `RECORDING` line read by `writer.take_recording_line`,
  and `writer.check_frames` for the frames it names; after it,
  `writer.mark_unsaid_figures` marks the figures nobody said in
  `writer.CHECKED_SECTIONS`) and
  `qa.check_register` (fragments, speakers, minutes, dates and figures against
  the transcript). The transcript and the frame readings are sent as material
  after `writer.MATERIAL`, not as instructions.
- The review of a stretch: `proposal.check_answer` takes lines of the section
  by their number, so that nothing else can change, and refuses a figure or a
  date that was neither said there nor written before nor copied from the
  screen named, words that were not said, an address nobody gave, a heading, another frame's name or a
  table with other columns. `only_screen` names the figures and dates nobody
  said, which the page warns of. A number written in Spanish words is not
  checked. What the model says it read on the screen cannot be
  checked by the program: the person sees that screen before accepting. What
  the person writes goes through `versions.check_body`.
- A meeting's findings: `finding.check_answer` finds each quote in the
  transcript (`finding.Said`) and keeps the words that are there, not the
  model's copy, with who said them and when; an item whose quote nobody said,
  or that changes its figures or what it denies, or with a figure, a date, a
  time or an address that neither the transcript nor the report gives, is left
  out and counted. Numbers said in words count, in Spanish and in English, on
  both sides (`numbers.digits`). A contradiction must name a finding the
  request sent and a datum of each text; its question cannot say either.
  That the sentence means what its quote means is not checked by the program:
  the person sees both, and the figures the quote does not say.
- HTTP requests to the application: `server.refusal` runs before any route (a
  loopback peer, the server's own Host and Origin, `Sec-Fetch-Site`, the
  session cookie, the `X-MeetingTool` header, a JSON body);
  `server.Handler._read_json` bounds the body (`server.JSON_LIMIT`).
  Addresses are built from identifiers checked by `library.is_slug`, and only
  a frame or the report is served (`library.file_path`).
- The data folder itself: `store.check_data_dir` refuses one inside a git work
  tree. Client files are kept out of the repository by `.gitignore` and
  `repository_guard.py`, which `tests/test_repository_guard.py` runs.

## 2. The data folder

Where it is: `store.default_data_dir` (the environment variable
`store.DATA_DIR_ENV`, else a folder named `store.DEFAULT_DATA_DIR_NAME` in the
user's home). Under it:

- `<data>/<project>/project.json`: the project's record.
- `<data>/<project>/knowledge.md`: written again from all the meetings
  (`store.rebuild_knowledge`) and read by the next summary.
- `<data>/<project>/meetings/<id>/meeting.json`: one meeting; its id is the
  date and the title as a slug, and its folder is made exclusively under the
  lock, which reserves the id (`store.add_meeting`). A meeting of the
  application names its results folder in `folder`.
- `<data>/<project>/results/<run>/`: what a finished run keeps (frames,
  transcript, readings, `summary.md`, `summary.docx`, `run.json`; not the
  recording). The current report is always `summary.md` and `summary.docx`;
  `versions/` holds the earlier ones (`vN.md`, `vN.docx`) and `versions.json`
  what each was, with the digest of its Word to notice one changed outside.
  `saving.json` is there only while a version is being put in place: if it
  stays, that saving was cut and `versions.settle` undoes it, when the meeting
  is next opened or saved;
  `review-alerts.json` what the report could not know, and `reviews/` each
  stretch looked at, with its screen and what it cost.
- `<data>/<project>/memory/findings.json`: the findings, the contradictions,
  the searches made and the list of documents (`records.read` refuses one it
  cannot read, and it is never written over); `documents/` holds the
  requirements documents, a new file each time.
- `<data>/<project>/processing/<run>/`: a run being worked on, or one that
  failed after paying. It holds `kept.json` (`jobs.KEPT_RECORD`: what was
  asked and what was paid), `paid-answers/` (`gemini.KEPT_DIR`) and, for the
  register, `qa-parts/` (`qa.PARTS_DIR`).
- `<data>/app-settings.json`, `<data>/company-logo.png` (or `.jpg`) and
  `<data>/report-template.docx`: the application's language, the company's
  name and logo, how the AI is paid, the model of each task, the spending caps,
  what is done with what a report says is missing, the person's name and what
  they said of training in ChatGPT; and the company's Word template.
- `<data>/spending-YYYY-MM.json`: what each month spent (`meetingtool/spending/`).
  `<data>/models.json`: the last list of models brought, if any
  (`models.FETCHED_NAME`).
- `<data>/.meetingtool-uploads`, `<data>/.meetingtool-write.lock` and
  `<data>/.meetingtool-app.lock`.

Two rules for any code that stores something. A file is written whole or not
at all: `disk.write_text` and `disk.write_bytes` write a hidden `.partial`
file, flush it and put it in place with `disk.replace`. Whatever reads,
changes and writes the folder holds its lock, `disk.locked` (reached through
`store.data_lock`), which holds between the application and the commands, is
dropped by the system when a process ends, and gives up with
`disk.LockTimeout` after `disk.LOCK_WAIT_SECONDS`. Only one application runs
per data folder (`server.DataFolderLock`). A record that cannot be read is
named in an error (`store.ProjectError`), never skipped.

How a cut run is recovered. The run works in `processing/<run>` and moves it
to `results/<run>` before adding the meeting (`jobs.Runner._run`). If it fails,
`jobs.Runner._settle_failure` removes the folder when nothing was paid and
keeps it when `jobs.holds_paid` finds a paid answer; `jobs.kept_runs` lists
those runs. Processing the same meeting again (same project, format and
transcript bytes: `jobs.request_fingerprint`) continues in that folder, and
`gemini.call_checked` takes a kept answer only for the exact same request.
A kept run goes when its retry succeeds or when the person discards it
(`jobs.discard_kept`, through `jobs.Runner.discard`, never during a run). When
the application starts, `jobs.clear_leftovers` runs before the server does: it
settles a save cut half way (`jobs._settle_cut_saves`), writes each knowledge
file again, removes the working folders that paid nothing and empties the
uploads.

## 3. Tests and builds

- The suite is the standard library's `python -m unittest discover -s tests -v`
  from the repository root. It needs no Gemini key and no network (Gemini is a
  fake on localhost, `test_reading.FakeGemini`).
- The CI is `.github/workflows/tests.yml`: every pull request to `main`, on
  Windows, with Python 3.12. It installs the libraries of `pyproject.toml`
  with `-c constraints.txt`, which pins them and what they bring at exact
  versions, and prints the installed ones (`python -m pip list`).
  `tests/test_pinned_versions.py` fails when a library has no pin, a pin is a
  range or is below the minimum of `pyproject.toml`. To change a version,
  change `constraints.txt` in one work item and read the CI log of its pull
  request. The minimums themselves are not tested (`WI31-P3-1`).
- The tests named `tests/test_d1_*.py` reproduce the external review of
  2026-10-02. Three of the six files (`test_d1_barrido`,
  `test_d1_hallazgos_arquitecto` and `test_d1_wi20_fallas`) use INGOL's test
  kits, which are not in this repository: without them those skip, so the CI
  does not run them. The other three need no kits and the CI runs them. With
  the kits:
  `PYTHONPATH=<home>/.claude/ingol-kits/python python -m unittest discover -s tests -p "test_d1_*"`.
  The run of the whole suite with the kits is committed as evidence.
- The register of known limitations is `docs/limitations/REGISTER.md`; each row
  has a reproduction in `docs/limitations/reproduce.py`, run with
  `python docs/limitations/reproduce.py <ID>`. The script fails when a state in
  the register is not what the reproduction shows, so a fixed limitation changes
  its row.
- The Windows installer is made by `packaging/build.py` (README, "The installer
  for Windows"), from a clean working tree. `packaging/requirements-build.txt`
  freezes the build environment, and the build refuses other versions.
  `constraints.txt` holds the same versions for the six libraries of the
  program; `tests/test_packaging.py` fails if the two lists differ, so what the
  installer packs is what the suite runs on.

## 4. How a change is integrated

- A change is a work item. Its contract is `.ingol/work-items/<id>/contract.yaml`
  (the objective and the acceptance criteria), with a `plan.yaml` and the
  approvals under `.ingol/work-items/<id>/approvals`. The work is on a branch
  named `work-item/<id>-<short name>`.
- Its evidence is committed under `docs/evidence/<id>/`: `changed-tests.md`
  (every test that existed before and changed, and why), `mutations.py` with
  its `mutations.txt` (each mutation must make a test fail),
  `local-test-run.txt` (the whole suite in a fresh clone, with the kits) and
  `independent-review.md` (an independent review through INGOL's mailbox, with
  what was done about each finding).
- The pull request goes to `main`. Its description starts with the line
  `INGOL-Work-Item: <id>`. Two workflows judge it: the protected review
  `.github/workflows/ingol-bootstrap.yml`, which runs INGOL from a pinned
  version against the baseline and reads the candidate as data, so the change
  cannot alter its own judge, and `.github/workflows/tests.yml`. With both green
  the pull request is merged.
- A limitation found and not fixed goes to the register with a reproduction
  (section 3) in the same work item.

## 5. Adding a language

There are two languages to tell apart: the one the application speaks, and
the one a summary or a report is written in. A language may be added to either.

The application's language (every screen, notice and error):

- Write `meetingtool/texts/<language>.py` with `TEXTS`, the same keys as
  `texts/en.py` and the same `{data}` names; the parts in `[[ ]]` are where the
  application shows a detail from outside.
- Add its code to `texts.LANGUAGES`, and its name as an entry
  `app.language.<code>` in every catalogue (and in `pages.LANGUAGE_KEYS`).
- A language that writes decimals with a comma needs the number formatting
  that says `"es"` in `texts._Number`, `pages.View.money` and `app.js`.
- `tests/test_texts.py` checks the catalogues: `test_texts.CatalogTest` (every
  language has every entry, with the same data, and none keeps another
  language's common words), and `test_texts.ScreensLanguageTest` and
  `test_texts.StageLanguageTest` (every screen and stage in each language).
  `test_texts.OTHER_WORDS` has an entry for each language, so add one.

The summary's and the report's language (what Gemini writes and the Word shows):

- `writer.SECTIONS`, `writer.KEY_POINTS` and the `headings` of each type in
  `writer.MEETING_TYPES`: the section headings, in the same order as
  `writer.GUIDE`. `writer.LANGUAGE_NAMES` is the English name the requests use
  and `writer.LANGUAGE_KEYS` the catalogue entry `language.<code>` that names it
  (add that entry in every catalogue). `--language` and the processing form
  list the keys of `writer.SECTIONS` (`pages.languages`).
- The wrong-language check compares two word lists, `writer._SPANISH` and
  `writer._ENGLISH` (`writer.detect_language`, `writer._word_counts`). A third
  language needs a list of its own and those two functions made to take it.
- The register: `qa.LABELS` (its headings, labels and statuses; `qa.HEADINGS`
  follows), and the prefix of the question numbers, chosen by language in
  `qa.write_register`.
- The Word report: `document.LABELS`, `layout.MONTHS`, `layout.TYPES` and the
  way `layout.field_values` writes a date; `layout.FIELDS` holds the names a
  template may put in braces, in each language.
- The prompt tests of `tests/test_summary.py` loop over `writer.SECTIONS`, so
  they fail if a meeting type has no headings in the new language. No test
  checks that `qa.LABELS`, `document.LABELS`, `layout.MONTHS`, `layout.TYPES`
  and `layout.FIELDS` cover every language: that failure comes when the
  language is used, so run a summary, a register and a report in it.
