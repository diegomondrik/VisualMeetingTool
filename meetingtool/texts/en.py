"""Everything the program says, in English: the terminal's language, word for
word what the commands said before WI17, and the application's when it is set
to English. See meetingtool/texts/__init__.py for how a text names its data
and what goes inside [[ ]]."""

TEXTS = {
    # ── Frames of the recording (meetingtool.frames) ────────────────────────
    "frames.inside_repository": "output folder {folder} is inside the git work tree {work_tree}; frames of a meeting "
                                "must live outside any repository",
    "frames.budget_too_small": "the frame budget must be at least 1",
    "frames.not_local": "recording {path} is not a local file",
    "frames.cannot_open": "cannot open recording {path}[[: {detail}]]",
    "frames.cannot_decode": "cannot decode recording {path}[[: {detail}]]",
    "transcript.word_unreadable": "cannot read the Word transcript {path}[[: {detail}]]",
    "transcript.word_too_big": "cannot read the Word transcript {path}: {reason}",
    "transcript.unreadable": "cannot read the transcript {path}[[: {detail}]]",
    "transcript.not_a_file": "transcript {path} is not a file",
    "transcript.no_timed_line": "transcript {path} has no timed line (Teams 'Speaker   M:SS', a time alone on its "
                                "line, or '[HH:MM:SS]')",

    # ── Projects (meetingtool.projects) ─────────────────────────────────────
    "projects.inside_repository": "data folder {folder} is inside the git work tree {work_tree}; meeting data must "
                                  "live outside any repository",
    "projects.bad_identifier": "{project!r} is not a project identifier",
    "projects.missing": "project {project} does not exist in {folder}",
    "projects.needs_name": "a project needs a name",
    "projects.exists": "project {project} already exists in {folder}",
    "projects.context_too_long": "the context holds {length} characters, more than the {limit} that are kept",
    "projects.needs_title": "a meeting needs a title",
    "projects.unreadable": "the record {file} cannot be read[[: {detail}]]; nothing was changed: fix it or "
                           "move it out of the project",
    "projects.busy": "another MeetingTool (the application or a command) has held the data folder {folder} "
                     "for more than {seconds:.0f} s; nothing was changed: try again when it ends",
    "meeting.bad_date": "meeting date {date!r} is not a valid YYYY-MM-DD date",

    # ── The Gemini key and the reading of the frames (meetingtool.reading) ──
    "credentials.not_windows": "the keys are kept in the Windows Credential Manager; this system is not Windows",
    "credentials.unreadable": "the Windows Credential Manager could not be read (error {code})",
    "credentials.empty": "the key is empty; nothing was saved",
    "credentials.refused": "the Windows Credential Manager refused to save the key (error {code})",
    "credentials.cannot_delete": "the Windows Credential Manager could not delete the key (error {code})",
    "gemini.no_text": "the AI service's answer has no text ({kind})",
    "gemini.unfinished": "the AI's answer did not finish normally (finishReason {finish})",
    "gemini.blocks": "the AI's answer does not hold one block per frame {first}-{last}: missing {missing}, repeated "
                     "{repeated}, not sent {extra}",
    "gemini.reason.not_json": "the answer is not JSON",
    "gemini.reason.no_answer": "no answer ({kind})",
    "gemini.over_budget": "stopped before sending {what}: that request could cost up to US${worst:.2f}, and with "
                          "about US${spent:.2f} already spent it could go over the budget of US${budget:.2f}; nothing "
                          "was written{refused}",
    "gemini.estimate_short": "stopped{unsent}: the answer to {after} used more tokens than its request was estimated "
                             "to use, and cost US${cost:.4f} against the US${estimated:.4f} estimated, so the "
                             "estimate cannot be trusted and nothing more is sent in this run. What was already "
                             "answered is kept{refused}",
    "gemini.estimate_short.before": " before sending {what}",
    "gemini.estimate_short.end": " at the end of the run, before writing anything",
    "gemini.before.no_answer": " (the attempt before got no answer[[: {reason}]])",
    "gemini.before.refused": " (the answer before was refused: {error})",
    "gemini.refused": "the AI service refused the request (HTTP {status})[[: {reason}]]",
    "gemini.no_answer": "the AI service did not answer {what} after {retries} retries ({label}[[: {reason}]]); nothing was "
                        "written",
    "gemini.bad_key": "the saved key has characters a key never has; save it again",
    "gemini.inside_repository": "folder {folder} is inside the git work tree {work_tree}; frames and what they show "
                                "must live outside any repository",
    "gemini.what.frames": "frames {first}-{last}",
    "gemini.no_frames": "no frame_*.jpg in {folder}",
    "gemini.chunk_too_small": "the chunk size must be at least 1",

    # ── The summary (meetingtool.summary.writer) ────────────────────────────
    "language.es": "Spanish",
    "language.en": "English",
    "summary.what": "the summary",
    "summary.subject": "the summary",
    "summary.retired.discovery": "both presales and requirements gathering",
    "summary.wrong_language": "{subject} is not in {language} ({wanted} common words of it, {other} of the other "
                              "language, quotes and code left out)",
    "summary.section_wrong_language": "the section '{heading}' is not in {language} ({wanted} common words of it, "
                                      "{other} of the other language, quotes, code and tables left out)",
    "summary.frames_missing": "the summary names frame(s) that are not in the frames folder: {names}",
    "summary.frame_range": "the summary names a range of frames instead of each frame on its own: {text}",
    "summary.frame_unbracketed": "the summary mentions a frame without its file name in square brackets: {text}",
    "summary.unfinished": "the summary did not finish normally (finishReason {finish})",
    "summary.section_count": "the summary has the section '{heading}' {count} times, not once",
    "summary.order": "the summary's sections are not in the required order",
    "summary.no_key_points": "the summary's '{heading}' section has no bullet point",
    "summary.empty_sections": "the summary has nothing under these section(s): {headings}",
    "summary.not_read": "the frames of {folder} have not been read yet: run python -m meetingtool.reading read "
                        "--frames <folder> first",
    "summary.retired_type": "meeting type {meeting_type!r} is no longer used: it covered {covered}; use {use}",
    "summary.unknown_type": "unknown meeting type {meeting_type!r}; one of {options}",
    "summary.unknown_language": "unknown language {language!r}; one of {options}",
    "summary.needs_title_and_date": "a meeting added to a project needs --title and --date",
    "summary.project": "project {project}[[: {error}]]",
    "summary.not_added": "{output} was written, but the meeting could not be added to project {project}[[: {error}]]",
    "summary.recording_line": "the summary did not start with one RECORDING line before its first heading (it "
                              "started: {found})",
    "summary.unknown_model": "there is no model {model!r} for the summary; the ones there are: {options}",
    "summary.selling": "the summary praises our own product in its own words, outside a quote: {text}",
    "summary.demo_listed": "the summary lists what demo screens showed that nobody commented on: {text}",
    "summary.notes.someone": "a participant",
    "summary.notes_unreadable": "the notes could not be read[[: {detail}]]",
    "summary.notes_empty": "the notes hold no text",
    "summary.notes_too_long": "the notes hold {length} characters, more than the {limit} that can be sent",
    "summary.notice.starts": "The recording starts with the meeting already under way: what was said before is not in "
                             "this summary.",
    "summary.notice.ends": "The recording ends before the meeting does: what was said after is not in this summary.",
    "summary.notice.both": "The recording starts with the meeting already under way and ends before it does: what was "
                           "said before and after is not in this summary.",
    "summary.notice.notes": "Except what the notes bring.",

    # ── Questions and answers (meetingtool.summary.qa) ──────────────────────
    "qa.what.register": "register",
    "qa.what.screen_reading": "reading of the screen",
    "qa.what.register_part": "the register (part {part} of {parts})",
    "qa.subject.register": "the register",
    "qa.where.question": "question {number}",
    "qa.where.knowledge": "the knowledge '{group}'",
    "qa.where.seen": "what was seen on screen",
    "qa.unfinished": "{what}: the AI's answer did not finish normally (finishReason {finish})",
    "qa.not_json": "{what}: the AI's answer is not JSON",
    "qa.not_object": "{what}: the AI's answer is not a JSON object",
    "qa.not_text": "{where}: '{key}' is not text",
    "qa.mentions_frame": "{where} mentions a frame",
    "qa.invented_date": "{where} writes a date the transcript does not say ({dates})",
    "qa.invented_year": "{where} writes a year the transcript does not say ({years})",
    "qa.question_not_object": "{where} is not a JSON object",
    "qa.no_question": "{where} has no question",
    "qa.bad_status": "{where}: status {status!r} is not one of {options}",
    "qa.bad_minutes": "{where}: its minutes are not H:MM:SS",
    "qa.ends_before": "{where}: its answer ends ({end}) before it starts ({start})",
    "qa.after_end": "{where}: minute {end} is after the meeting's last turn ({last})",
    "qa.answers_not_list": "{where}: 'answers' is not a list",
    "qa.answer_not_object": "{where}: an answer is not a JSON object",
    "qa.answer_no_text": "{where}: an answer has no text",
    "qa.answer_stranger": "{where}: the answer is given to {speaker!r}, who did not speak in the meeting",
    "qa.no_answer_status": "{where}: no answer, and yet its status is {status}",
    "qa.asker_stranger": "{where}: raised by {speaker!r}, who did not speak in the meeting",
    "qa.quote_missing": "{where}: its verbatim fragment is not in the transcript between {start} and {end} (or has "
                        "fewer than {words} words)",
    "qa.screen_not_bool": "{where}: 'screen' is not true or false",
    "qa.screen_quote_missing": "{where} is marked on screen, but the words that show it are not in the transcript "
                               "between {start} and {end}",
    "qa.no_questions_list": "the register has no list of questions",
    "qa.refused": "{count} question(s) refused: {refusals}{more}",
    "qa.no_knowledge": "the register has no 'knowledge'",
    "qa.knowledge_not_list": "the register's knowledge '{group}' is not a list of text",
    "qa.seen_no_list": "what was seen on screen has no list of answers",
    "qa.seen_not_object": "what was seen on screen: an answer is not a JSON object",
    "qa.seen_stranger": "what was seen on screen is given to {identifier!r}, which is not an answer on screen with "
                        "frames",
    "qa.seen_twice": "what was seen on screen is given to {identifier} twice",
    "qa.seen_empty": "{identifier}: nothing is said of what was seen",
    "qa.seen_names_frame": "{identifier}: what was seen names a frame in its text",
    "qa.seen_frames_not_list": "{identifier}: 'frames' is not a list of file names",
    "qa.seen_frames_outside": "{identifier}: frame(s) outside its span or not read: {names}",
    "qa.seen_missing": "what was seen on screen is missing for {identifiers}",
    "qa.stage.register": "register {part}/{parts}",
    "qa.stage.kept": "{stage} (kept from an earlier run)",
    "qa.stage.frames": "frames",
    "qa.stage.seen": "seen on screen",
    "qa.stage_cost": "{stage} US${cost:.3f}",
    "qa.stopped": "{error}{before} [stopped at {stage} after {attempts} attempt(s) of it; about US${spent:.3f} spent "
                  "in all{done}; the register was not written]",
    "qa.stopped.before": "; the answer before was refused too: {refusal:.300}",
    "qa.stopped.done": ", of which {stages}",
    "qa.no_folder": "the folder {folder} does not exist",
    "qa.needs_speakers": "the transcript {path} names no speaker, and the register of questions and answers needs "
                         "who asked and who answered: write the summary instead (format summary)",

    # ── Word packages (meetingtool.word_package) ────────────────────────────
    "package.too_many_entries": "the file holds {count} parts, and a Word file may hold at most {limit}",
    "package.part_too_big": "the part {part} is larger than {limit} MB once expanded, the most one part may be",
    "package.total_too_big": "the parts together are larger than {limit} MB once expanded, the most a Word file "
                             "may be (it went over at {part})",
    "package.unreadable_part": "the part {part} is compressed in a way Word files do not use, or is encrypted, and "
                               "the program does not read it",

    # ── The Word report (meetingtool.report) ────────────────────────────────
    "layout.marker_not_alone": "{{informe}} must be alone on its line, with nothing else on it",
    "layout.toc_unreadable": "the table of contents cannot be read: insert it again in Word (References, Table of "
                             "Contents) and save the template",
    "layout.marker_misplaced": "{{informe}} must be alone on its line in the body, not in a table, header or footer",
    "layout.unknown_fields": "the template has {unknown}, which is not a field it knows; the fields are {{cliente}} "
                             "{{proyecto}} {{reunion}} {{fecha}} {{tipo}} (or {{client}} {{project}} {{meeting}} "
                             "{{date}} {{type}})",
    "layout.toc_no_result": "the table of contents cannot be read: its field has no result part",
    "report.active.unreadable": "{part}: is not readable XML, so what it holds is not known[[ ({detail})]]",
    "report.active.external": "{part}: an external {kind} ({target})",
    "report.active.embedded": "{part}: a {kind} ({target})",
    "report.active.field": "{part}: a {field} field",
    "report.active.unnamed_field": "{part}: a field whose name is not written out in the file (another field builds it), so what it is cannot be known",
    "report.active.compat_unknown": "{part}: {name}, which is not a known part of Markup Compatibility, so what Word would read is not known",
    "report.active.compat_structure": "{part}: {name} is not formed as Markup Compatibility defines it (a list of alternatives, each with the namespaces it requires, and one fallback last), so what Word would read is not known",
    "report.active.compat_prefix": "{part}: Markup Compatibility names {name}, which is not a prefix declared in the file or is one that Word understands, so what Word would read is not known",
    "report.active.hyperlink": "{part}: a hyperlink to {target}, which is not a web page (http, https), a mail address or a place in the document",
    "report.active.macros": "a macro-enabled content type, or a macro project",
    "report.macro_extension": "the template {name} can carry macros ({suffix}); save it in Word as .docx or .dotx",
    "report.not_word": "the template {name} is not a Word document or template (.docx or .dotx)",
    "report.cannot_open": "the template {name} cannot be opened[[: {detail}]]",
    "report.macros": "the template {name} carries macros; save it in Word as .docx or .dotx",
    "report.active": "the template {name} has content that Word would load or run from outside it when a report is "
                     "opened, or a field a template may not hold, and every report would carry it to the client:\n"
                     "  {items}\nRemove it in Word and save the template again (attach the Normal template, embed "
                     "pictures instead of linking them, delete linked fields and embedded objects). The only fields "
                     "a template may hold are {allowed}.",
    "report.active_in_report": "the report was not written: it would carry content that Word would load or run from "
                               "outside it when the client opens it, or a field a template may not hold:\n  {items}\n"
                               "The template that gave it must be corrected. The only fields a template may hold are "
                               "{allowed}.",
    "report.not_a_document": "the template {name} cannot be opened as a Word document[[: {detail}]]",
    "report.template_too_big": "the template {name} cannot be used: {reason}",
    "report.too_big": "the report was not written: {reason}",
    "report.template_unusable": "the template {name} cannot be used: {error}",
    "report.problem.range": "line {line}: a range of frames; name each frame on its own: {text}",
    "report.problem.missing": "line {line}: {name} is not in {folder}",
    "report.problem.unnamed": "line {line}: a frame mention that names no frame file (expected "
                              "[frame_NNN_tHH-MM-SS.jpg]): {text}",
    "report.not_built": "the report was not built:\n  {problems}",
    "report.missing_sections": "the Word document is missing the section(s) {missing}; it was not delivered",
    "report.toc_mismatch": "the Word document's table of contents does not list exactly its sections; it was not "
                           "delivered",
    "report.fields_left": "the Word document still has {fields} unfilled; it was not delivered",
    "report.images_mismatch": "the Word document has {lacking} image(s) missing and {extra} unexpected; it was not "
                              "delivered",
    "report.inside_repository": "folder {folder} is inside the git work tree {work_tree}; the report is client data "
                                "and must live outside any repository",
    "report.no_summary": "there is no {summary} in {folder}: write the summary first with python -m "
                         "meetingtool.summary",
    "report.no_heading": "{path} has no section heading; it does not look like a summary",
    "report.unread_headings": "line(s) {lines} of {path} start with # but are not headings the report can read (a "
                              "heading starts the line with 1 to 6 # and has text); the report was not built",
    "report.frame_unembeddable": "the frame {name} cannot be embedded[[ ({detail})]]; the report was not built",
    "report.cannot_write": "the report could not be written in {folder}[[: {detail}]]",
    "report.cannot_replace": "{path} could not be replaced[[ ({detail})]]{hint}",
    "report.close_word": "; if it is open in Word, close it and try again",
    "report.no_project": "there is no project {project!r}; list them with python -m meetingtool.projects",
    "report.example_exists": "{path} already exists; name another file",

    # ── The application (meetingtool.app): its screens ──────────────────────
    "app.nav.projects": "Projects",
    "app.nav.settings": "Settings",
    "app.footer": "Your own computer serves this page: nothing you see leaves it, except what is sent, when "
                  "processing, to the AI chosen in Settings.",
    "app.detail": "Detail: {detail}",
    "app.day": "{month}/{day}/{year}",
    "app.error.cannot_show": "Cannot be shown",
    "app.col.project": "Project",
    "app.col.client": "Client",
    "app.col.folder": "Folder",
    "app.col.format": "Format",
    "app.col.cost": "Cost",
    "app.col.date": "Date",
    "app.col.meeting": "Meeting",
    "app.col.type": "Type",
    "app.col.stage": "Stage",
    "app.col.time": "Time",
    "app.col.paid": "Paid",
    "app.projects.title": "Projects",
    "app.projects.none": "There are no projects yet.",
    "app.projects.new": "New project",
    "app.projects.name": "Name",
    "app.projects.client": "Client",
    "app.projects.create": "Create the project",
    "app.loose.title": "Results without a project",
    "app.loose.hint": "Folders of your data folder with a summary made from the terminal, outside a project. They "
                      "are shown as they are; the application does not change them.",
    "app.project.client": "Client: {client}",
    "app.project.new_meeting": "New meeting",
    "app.project.meetings": "Meetings",
    "app.project.no_meetings": "There are no meetings yet.",
    "app.project.knowledge": "What the project already knows",
    "app.project.knowledge_hint": "What each meeting leaves and the next one reads.",
    "app.project.context": "Project context",
    "app.project.context_hint": "What every summary of this project reads first. Write who we are and who the client is, what we want to sell or do, and what must be known to read the meetings right (for example, that our demos use made-up data).",
    "app.project.context_save": "Save the context",
    "app.kept.title": "Kept from runs that failed",
    "app.kept.hint": "What was paid in a run that failed stays here, so that processing the same meeting "
                     "again (the same transcript, format and choice of using the screen or not) does not pay it again. Discarding it cannot be "
                     "undone.",
    "app.kept.discard": "Discard",
    "app.kept.confirm": "Discard what was kept of «{title}»? Processing it again would pay it again.",
    "app.type.presale": "Presale",
    "app.type.negotiation": "Sales or negotiation",
    "app.type.requirements": "Requirements gathering",
    "app.type.kickoff": "Project kickoff",
    "app.type.status": "Status",
    "app.type.technical": "Technical",
    "app.type.training": "Training",
    "app.type.discovery": "Discovery (former type)",
    "app.format.summary": "Summary",
    "app.format.qa": "Questions and answers",
    "app.language.es": "Spanish",
    "app.language.en": "English",
    "app.stage.frames": "Frames of the video",
    "app.stage.reading": "Reading of the frames",
    "app.stage.summary": "Summary",
    "app.stage.qa": "Questions and answers",
    "app.stage.report": "Word report",
    "app.stage.preparing": "Preparation",
    "app.stage.saving": "Saving the meeting in the project",
    "app.state.pending": "waiting",
    "app.state.running": "running",
    "app.state.done": "done",
    "app.state.skipped": "not needed",
    "app.state.failed": "failed",
    "app.cost.title": "What it cost",
    "app.cost.total_html": "<strong>{spent}</strong> of an estimated cap of {ceiling} (from list prices; a request "
                           "already sent is paid even if its answer is refused), in {seconds} s.",
    "app.frame.mention": "frame {clock}",
    "app.frame.caption": "Minute {clock}",
    "app.result.open_word": "Open the Word report",
    "app.result.download_word": "Download the Word report",
    "app.result.images": "{shown} images in the report, of {total} kept from the video.",
    "app.result.from_terminal": "This meeting was added from the terminal: its folder was not recorded in the "
                                "project, so this is what the project kept of it.",
    "app.result.no_summary": "(no summary)",
    "app.result.key_points": "Key points",
    "app.new.title": "New meeting",
    "app.new.meeting_title": "Title",
    "app.new.date": "Date",
    "app.new.transcript": "Transcript",
    "app.new.transcript_hint": "(the Teams .docx, or a .txt with [HH:MM:SS] lines)",
    "app.new.recording": "Video",
    "app.new.optional": "Optional",
    "app.new.notes": "A participant's notes",
    "app.new.notes_hint": "(a .docx or .txt: the summary uses them as a second source and shows where they disagree with the recording)",
    "app.new.notes_by": "Who took them",
    "app.new.type": "Meeting type",
    "app.new.no_type": "No type",
    "app.new.language": "Language of the result",
    "app.new.meeting_language": "The meeting's",
    "app.new.qa_hint": "(each question with its whole answer)",
    "app.new.ceiling": "This meeting's estimated cap, in dollars",
    "app.new.ceiling_hint": "(an estimate from list prices: a request already sent is paid even if its answer is "
                            "refused, and the run stops if an answer cost more than estimated)",
    "app.new.process": "Process",
    "app.job.title": "Processing",
    "app.job.loading": "Loading…",
    "app.job.hint": "You can leave this page open; if you close it, the work goes on while the MeetingTool window "
                    "stays open.",
    "app.settings.title": "Settings",
    "app.settings.language": "Language of the application",
    "app.settings.language_hint": "It changes everything the application says. The language of each summary is "
                                  "chosen apart, when the meeting is processed.",
    "app.settings.language_save": "Save the language",
    "app.company.title": "Company",
    "app.company.hint": "The name and the logo appear at the top of every screen and in the tab's name. The logo: a "
                        "PNG or JPG of up to 1 MB (an SVG is not accepted: it can carry code).",
    "app.company.name": "Company name",
    "app.company.name_hint": "(leave it empty to show none)",
    "app.company.save_name": "Save the name",
    "app.company.logo": "Logo",
    "app.company.logo_current": "The current logo:",
    "app.company.no_logo": "No logo.",
    "app.company.use_logo": "Use this logo",
    "app.company.remove_logo": "Remove the logo",
    "app.key.title": "Keys",
    "app.key.of": "{provider} key",
    "app.key.saved": "A key is saved ({length} characters). It is never shown.",
    "app.key.none": "No key is saved.",
    "app.key.hint.gemini": "It must belong to a Google Cloud project with billing enabled: on the free tier Google may "
                           "use what is sent to it, and meetings are client data.",
    "app.key.hint.openai": "An OpenAI API key (platform.openai.com), paid by use, apart from any ChatGPT subscription. "
                           "According to OpenAI, what reaches its API is not used for training.",
    "app.key.hint.anthropic": "An Anthropic API key (platform.claude.com), paid by use: a Claude subscription does not "
                              "do.",
    "app.key.new": "New key",
    "app.key.save": "Save the key",
    "app.key.delete_confirm_of": "Delete the saved {provider} key?",
    "app.key.delete": "Delete the key",
    "app.template.title": "The company's Word template",
    "app.template.unusable": "The saved template can no longer be used: {problem}",
    "app.template.unusable_hint": "Upload another one, or stop using it so that reports come out with the neutral "
                                  "design.",
    "app.template.none": "No template: reports come out with a neutral design.",
    "app.template.named_html": "The company uses the template <strong>{name}</strong>, uploaded on {day}.",
    "app.template.unnamed": "The company uses a template uploaded before its name was kept: to see it here, upload "
                            "it again.",
    "app.field.client": "the client",
    "app.field.project": "the project",
    "app.field.meeting": "the meeting's title",
    "app.field.date": "the date",
    "app.field.type": "the meeting type",
    "app.template.fields": "On the cover it will put: {fields}.",
    "app.template.no_fields": "It has no data to fill on the cover (they are written in braces, for example "
                              "{{client}}).",
    "app.template.toc": "It has a table of contents: each report puts its sections there, without page numbers (in "
                        "Word, right-click the table and «Update Field» adds them).",
    "app.template.no_toc": "It has no table of contents.",
    "app.template.dropped_index_one": "What it has after the table of contents is a model and does not go into the "
                                      "reports: 1 paragraph with text.",
    "app.template.dropped_index": "What it has after the table of contents is a model and does not go into the "
                                  "reports: {count} paragraphs with text.",
    "app.template.dropped_marker_one": "What it has after {{report}} is a model and does not go into the reports: 1 "
                                       "paragraph with text.",
    "app.template.dropped_marker": "What it has after {{report}} is a model and does not go into the reports: "
                                   "{count} paragraphs with text.",
    "app.template.all_cover": "Everything written on its page comes out as the cover of each report.",
    "app.template.after_break_one": "Watch out: after the page break it has 1 paragraph with text, and it has neither {{report}} nor a table of contents: that text will be copied into every report. Put {{report}} alone on a line where the report starts.",
    "app.template.after_break": "Watch out: after the page break it has {count} paragraphs with text, and it has neither {{report}} nor a table of contents: that text will be copied into every report. Put {{report}} alone on a line where the report starts.",
    "app.version": "VisualMeetingTool {version}",
    "app.template.hint": "A .docx or .dotx (never one with macros) with the company's logo, header, colours and "
                         "fonts. What is written on its page is the cover of each report; where it writes {{client}}, "
                         "{{project}}, {{meeting}}, {{date}} or {{type}}, in braces, that data of the meeting goes. If "
                         "it has a Word table of contents, it is filled with the sections of each report, and what "
                         "comes after it (or after {{report}}, alone on its line) is a model that does not go in.",
    "app.template.example": "Download an example template",
    "app.template.example_after": " to start with.",
    "app.template.example_file": "example-template.docx",
    "app.template.file": "Template",
    "app.template.use": "Use this template",
    "app.template.remove": "Stop using the template",

    # ── The application: what it refuses or reports ────────────────────────
    "app.not_found": "there is nothing at this address",
    "app.unexpected": "something unexpected failed[[: {detail}]]",
    "app.refused.not_local": "only requests from this same machine are served",
    "app.refused.not_this_app": "the request is not for this application",
    "app.refused.other_site": "a request from another site is not served",
    "app.refused.session": "open the application from MeetingTool (the session is not valid)",
    "app.refused.change_page": "a change is only accepted from the application's page",
    "app.refused.json_only": "a change is only accepted as JSON",
    "app.refused.method": "method not allowed",
    "app.refused.stale_link": "this address is no longer valid: open the application again from MeetingTool",
    "app.refused.no_length": "the request's length is missing",
    "app.refused.too_big": "the request is too big",
    "app.refused.not_json": "the request is not valid JSON",
    "app.refused.not_object": "the request is not a JSON object",
    "app.refused.bad_file": "that file does not do: only {kinds} are accepted",
    "app.refused.no_file_length": "the file's length is missing",
    "app.refused.empty_or_big": "the file is empty or too big",
    "app.refused.cut": "the file arrived cut short",
    "app.request.bad_date": "the date {value!r} is not a valid YYYY-MM-DD date",
    "app.request.not_text": "the field {name} is not text",
    "app.request.no_project": "there is no project {project!r}",
    "app.request.needs_title": "the meeting needs a title",
    "app.request.no_type": "there is no meeting type {value!r}",
    "app.request.no_language": "there is no language {value!r}",
    "app.request.no_format": "there is no format {value!r}",
    "app.request.no_transcript": "the transcript is missing (a Teams .docx or a .txt with [HH:MM:SS] lines)",
    "app.request.notes_gone": "the uploaded notes are no longer there: upload them again",
    "app.request.notes_only_summary": "notes go with the summary: the question register does not use them",
    "app.request.notes_by_too_long": "who took the notes is longer than {limit} characters",
    "app.request.context_not_text": "the project and the context are text",
    "app.request.qa_needs_speakers": "the register of questions and answers needs who asked and who answered, and "
                                     "this transcript names no speaker (each time stands alone on its line): "
                                     "choose the summary format",
    "app.request.bad_ceiling": "the meeting's cap must be a number of dollars greater than 0 and up to 5",
    "app.request.project_not_text": "the name and the client are text",
    "app.run.no_key": "no Gemini key is saved: save it in Settings",
    "app.run.busy": "a meeting is already being processed: wait until it ends",
    "app.run.folder_taken": "there is already a folder {folder} in the project",
    "app.run.closed": "MeetingTool was closed while the meeting was being processed: it was not added to the project",
    "app.key.paste": "paste the key before saving it",
    "app.open.windows_only": "opening the Word report from here only works on Windows: download it",
    "app.data_folder_in_use": "MeetingTool is already open on {folder}: use that window",
    "app.settings.unknown_language": "there is no language {value!r} for the application",
    "app.key.unknown_provider": "there is no provider {value!r}",
    "app.company.name_not_text": "the company's name is text",
    "app.company.name_too_long": "the company's name can have up to {limit} characters",
    "app.company.name_unprintable": "the company's name has characters that cannot be shown",
    "app.logo.svg": "an SVG logo is not accepted, because it can carry code that would run inside the application: "
                    "save it as PNG or JPG",
    "app.logo.kind": "the logo must be a PNG or a JPG",
    "app.logo.too_big": "the logo is larger than 1 MB: make it smaller or save it as JPG",
    "app.logo.too_many_pixels": "the logo is too large: up to {limit} pixels a side",
    "app.logo.not_image": "the file is not a PNG or JPG image that can be read[[: {detail}]]",
    "app.console.open": "MeetingTool is open in your browser ({url}); only this machine can get in.",
    "app.console.paste": "If it did not open, paste this address in the browser: {url}",
    "app.console.keep": "Leave this window open while you use it; to close it, close this window or press Ctrl+C.",
    "app.console.error": "error: {error}",
    "app.window.closing_title": "Close MeetingTool",
    "app.window.closing_running": "A meeting is being processed. If you close now, it is not added to the project, "
                                  "and what was already paid for stays so that it is not paid again (you can "
                                  "discard it later). If it was just being saved, it is saved whole. Close anyway?",
    "app.window.no_webview2": "The Windows component that shows the screens of MeetingTool (Microsoft Edge "
                              "WebView2) is missing. Install it from Microsoft's page and open MeetingTool again.",
    "app.window.failed": "MeetingTool could not open[[: {error}]]",
    "app.window.webview2_failed": "The Windows component that shows the screens of MeetingTool (Microsoft Edge "
                                  "WebView2) could not start. Install or repair it from Microsoft's page "
                                  "(\"Microsoft Edge WebView2 Runtime\") and open MeetingTool again. What happened "
                                  "is written in {log}",
    "app.window.not_shown": "The MeetingTool window could not show its screens. Close it and open it "
                            "again; if it stays the same, what happened is written in {log}",

    # ── The page's script (static/app.js), which fills in the {names} itself
    "js.unreadable": "the answer could not be read",
    "js.failed": "it could not be done",
    "js.upload_failed": "it could not be uploaded",
    "js.connection_lost": "the connection with MeetingTool was lost",
    "js.wait": "One moment…",
    "js.opening": "Opening the Word report…",
    "js.choose_template": "Choose the template.",
    "js.checking_template": "Checking the template…",
    "js.choose_logo": "Choose the logo.",
    "js.checking_logo": "Checking the logo…",
    "js.missing_transcript": "The transcript is missing.",
    "js.uploading_transcript": "Uploading the transcript…",
    "js.uploading_notes": "Uploading the notes…",
    "js.starting": "Starting…",
    "js.col.stage": "Stage",
    "js.col.state": "State",
    "js.col.time": "Time",
    "js.col.cost": "Cost",
    "js.state.pending": "waiting",
    "js.state.running": "running…",
    "js.state.done": "done",
    "js.state.skipped": "not needed",
    "js.state.failed": "failed",
    "js.spent": "Spent: {spent} of an estimated cap of {ceiling} · {seconds} s",
    "js.spent_before": "Earlier attempts at this meeting also used {before} of that cap.",
    "js.see_meeting": "See the meeting",
    "js.failed_at": "It failed at «{stage}»: {error}. The meeting was not added to the project and nothing was left "
                    "half done.",
    "js.detail": "Detail: {detail}",
    "js.retry": "Try again",
    "js.connection_job": "The connection with MeetingTool was lost: check that its window is still open.",
    "js.running": "«{title}» is being processed: see the progress",
    "js.kept": "What was already answered for this meeting was kept ({paid} paid so far): processing it "
               "again with the same transcript does not pay that again. Until then, it is listed in the project.",
    "js.discard": "Discard what was kept",
    "js.discard_confirm": "Discard what was kept? Processing this meeting again would pay it again.",
    "js.discarded": "Discarded.",
    # WI-3.0.0-2: how the AI is paid, and the person's ChatGPT subscription.
    "chatgpt.unavailable": "Codex did not answer or refused the request[[: {reason}]]",
    "chatgpt.quota": "your ChatGPT plan's quota ran out",
    "chatgpt.not_ready.missing": "OpenAI's Codex application was not found on this computer.",
    "chatgpt.not_ready.old": "The version of Codex installed does not work for this: update it.",
    "chatgpt.not_ready.signed_out": "Codex is installed, but not signed in.",
    "chatgpt.not_ready.key": "Codex is using a paid key, not your subscription: sign out and sign in with ChatGPT.",
    "app.payment.title": "How the AI is paid",
    "app.payment.combined": "Google + my ChatGPT",
    "app.payment.combined.what": (
        "Your Google key reads the images and writes the question register. Your ChatGPT subscription writes "
        "the summary."),
    "app.payment.combined.cost": "You pay only for Google. The summary uses your plan's quota.",
    "app.payment.chatgpt": "ChatGPT only",
    "app.payment.chatgpt.what": (
        "Your subscription does everything: it reads the images and writes the summary or the register."),
    "app.payment.chatgpt.cost": (
        "Nothing is paid apart, but it uses more quota and takes longer: a meeting with many images can take "
        "over half an hour."),
    "app.payment.save": "Save",
    "app.settings.unknown_payment": "there is no way of paying {value!r}",
    "app.chatgpt.title": "Your ChatGPT subscription",
    "app.chatgpt.ready": "Ready to use",
    "app.chatgpt.ready_detail": "Codex {version} · signed in",
    "app.chatgpt.not_ready": "Not ready yet",
    "app.chatgpt.step1": "Install OpenAI's Codex application, or update it.",
    "app.chatgpt.step2": "Open it and sign in with your ChatGPT account.",
    "app.chatgpt.step3": "Come back here and press Check.",
    "app.chatgpt.check": "Check",
    "app.chatgpt.training_title": "Before using it with clients' meetings",
    "app.chatgpt.training": (
        "On the Free, Plus and Pro plans, OpenAI may use what it is sent to train its models, unless you turn"
        " it off in ChatGPT: Settings → Data controls → “Improve the model for everyone”."),
    "app.chatgpt.training_off": "I turned it off, or my plan is a company's",
    "app.chatgpt.save": "Save",
    "app.chatgpt.training_why": (
        "The application cannot see that setting: that is why it asks. Without this confirmation it sends no "
        "meeting through the subscription."),
    "app.key.intro.chatgpt": "The way of paying chosen needs no key.",
    "app.key.spare": "Other keys, not needed with what you chose",
    "app.key.spare_hint": (
        "OpenAI's lets you finish a summary if your ChatGPT quota runs out, only if you ask for it."),
    "app.request.training": (
        "confirm in Settings that OpenAI does not train on what you send through your ChatGPT subscription"),
    "app.run.not_paused": "that question is no longer waiting: reload the page to see how the meeting goes on",
    "app.run.stopped": "you left it for later when the ChatGPT quota ran out",
    "js.state.paused": "paused",
    "js.with_chatgpt": "with your ChatGPT",
    "js.pause.title": "Your ChatGPT quota ran out.",
    "js.pause.failed": "Your ChatGPT could not go on: {error}.",
    "js.pause.until": "OpenAI says it is back: {until}.",
    "js.pause.kept": "What is already done is kept and is not paid again.",
    "js.pause.again": "Go on",
    "js.pause.key": "Finish with my OpenAI key (about {cost})",
    "js.pause.stop": "Leave it for later",
    "js.pause.never": "The application never goes to a paid key by itself: only if you press the key's button.",
    # WI-3.0.0-3: the conversation alone, where the video is, and the images to delete.
    "app.request.video_gone": "the video cannot be found: choose it again",
    "app.request.screen_needs_video": "using the screen needs the video: choose it, or choose \"Conversation only\"",
    "js.screen_needs_video": "Using the screen needs the video. Choose it, or choose \"Conversation only\".",
    "summary.notice.conversation": (
        "This summary was written from the conversation alone: the screen was not looked at."),
    "projects.no_meeting": "the project has no meeting {meeting!r}",
    "app.request.no_use": "there is no way to use {value!r} of the meeting",
    "app.use.title": "What is used of the meeting?",
    "app.use.screen": "Conversation and screen",
    "app.use.screen_what": "Images are picked from the video and the AI reads them. It needs the video.",
    "app.use.conversation": "Conversation only",
    "app.use.conversation_what": "No image is taken or sent, even with a video. It costs less.",
    "app.use.unverified": (
        "When someone says \"this value here\" without naming it, the result will say it could not be "
        "verified because the screen was not looked at."),
    "app.new.recording_optional": "(optional)",
    "app.new.recording_read": "It is read where it is, without copying it. The application remembers the place.",
    "app.new.recording_unopened": (
        "The video is not opened: only where it is gets saved, in case you want to review a part later."),
    "app.new.sent_screen_html": (
        "<strong>Sent to the AI:</strong> the transcript, the notes if you add them, what the project already "
        "knows and up to 150 images of the video."),
    "app.new.sent_conversation_html": (
        "<strong>Sent to the AI:</strong> the transcript, the notes if you add them and what the project "
        "already knows. <strong>No image.</strong>"),
    "app.video.choose": "Choose…",
    "app.video.choose_title": "Choose the meeting's video",
    "app.video.change": "Change…",
    "app.video.clear": "Remove",
    "qa.notice.conversation": "This register was written from the conversation alone: the screen was not looked at.",
    "app.video.not_chosen": "none chosen",
    "app.video.dialog_open": "a window to choose the video is already open: choose it there or close it",
    "app.video.working_folder": (
        "that video is in a working folder of the application, which empties itself: move it to another folder and choose it there"),
    "app.video.dialog_failed": "Windows' window to choose the video could not be opened (code {code})",
    "app.video.windows_only": "choosing the video only works on Windows",
    "app.media.title": "Video and images",
    "app.video.unknown": "The application does not know where this meeting's video is.",
    "app.video.there": "It is in its place",
    "app.video.missing": "It cannot be found at",
    "app.video.missing_hint": "It was moved or deleted, or its disk is not connected. The report does not change.",
    "app.video.changed": "The file changed",
    "app.video.changed_hint": "It is not the same as the one chosen for this meeting (its size or date is another).",
    "app.video.same": "It is the same, use it",
    "app.video.search": "Find the video…",
    "app.images.title": "Images",
    "app.images.count": "{count} images · {mb} MB",
    "app.images.mb": "{mb} MB",
    "app.images.none": "This meeting kept no images.",
    "app.images.deleted": "Deleted on {day}. The Word report keeps its own.",
    "app.images.delete": "Delete the images",
    "app.images.cancel": "Cancel",
    "app.images.ask": "Delete the {count} images of \"{title}\"?",
    "app.images.ask_frees": (
        "This frees {mb} MB. They cannot be recovered without processing the meeting again, which may be paid again."),
    "app.images.ask_stays": (
        "What stays: the Word report, with its images inside, the summary, the transcript and your video."),
    "app.images.ask_changes": "What changes: on this screen the summary shows no images.",
    "app.images.none_chosen": "choose at least one meeting",
    "app.images.not_all": (
        "{left} images could not be deleted, maybe because another program has them open: close it and try "
        "again"),
    "app.images.space": "Space the images take",
    "app.images.total_one": "1 meeting with images · {mb} MB in all",
    "app.images.total": "{count} meetings with images · {mb} MB in all",
    "app.images.space_hint": "It asks before deleting, and never deletes by itself. The Word report keeps its own.",
    "app.col.space": "Space",
    "js.images.choose": "Choose meetings to delete their images",
    "js.images.delete_one": "Delete the images of 1 meeting ({mb} MB)",
    "js.images.delete": "Delete the images of {count} meetings ({mb} MB)",
    "js.images.confirm_one": (
        "Delete the images of 1 meeting? This frees {mb} MB, and they cannot be recovered without processing "
        "it again. The Word report, the summary, the transcript and the video stay as they are."),
    "js.images.confirm": (
        "Delete the images of {count} meetings? This frees {mb} MB, and they cannot be recovered without "
        "processing them again. The Word reports, the summaries, the transcripts and the videos stay as they "
        "are."),
    # WI-3.0.0-4: the spending caps, what the month spent, and the question when a request could go over one.
    "spending.bad_cap": "«{cap}» must be a number of dollars between {least:.2f} and {top:.2f}",
    "spending.unreadable": (
        "the record of what was spent cannot be read ({path}): without it, what is left of the caps "
        "is not known, so nothing paid is sent[[: {detail}]]"),
    "app.caps.title": "Spending caps",
    "app.caps.hint": (
        "When something could go over a cap, the application stops and asks you. They hold for what is paid with "
        "keys; your ChatGPT subscription adds nothing."),
    "app.caps.unreadable": (
        "the saved settings cannot be read ({path}): without them your caps are not known, so nothing paid is "
        "sent until you save the caps again in Settings. When you save them, the other settings go back to their "
        "first values, how the AI is paid included: check them before processing"),
    "app.caps.meeting": "Processing a meeting",
    "app.caps.meeting_hint": "Reading the images and writing the summary.",
    "app.caps.reviews": "Automatic reviews of a meeting",
    "app.caps.reviews_hint": "Looking again at a part of the video without asking you each time.",
    "app.caps.project": "A project, per month",
    "app.caps.project_hint": "All its meetings, from the first day to the last.",
    "app.caps.month": "The whole application, per month",
    "app.caps.month_hint": "All the projects together.",
    "app.caps.save": "Save the caps",
    "app.month.1": "January",
    "app.month.2": "February",
    "app.month.3": "March",
    "app.month.4": "April",
    "app.month.5": "May",
    "app.month.6": "June",
    "app.month.7": "July",
    "app.month.8": "August",
    "app.month.9": "September",
    "app.month.10": "October",
    "app.month.11": "November",
    "app.month.12": "December",
    "app.month.title": "Spending in {month} {year}",
    "app.month.total_html": "<strong>{spent}</strong> of {limit}",
    "app.month.unknown": (
        "Of that total, up to {unknown} are requests that were sent and may or may not have been billed: they "
        "count for the most they could cost."),
    "app.month.none": "No meeting has been processed this month yet.",
    "app.month.hint": (
        "A meeting that fails or is discarded counts too: it was already paid. These are estimates from list "
        "prices; the provider's invoice is what holds."),
    "app.month.col.project": "Project",
    "app.month.col.paid": "Paid meetings",
    "app.month.col.subscription": "ChatGPT only",
    "app.month.col.left": "Left of its cap",
    "app.month.over": "over the cap",
    "app.month.all": "Total",
    "app.new.spent_html": "So far this month, this project has spent <strong>{spent}</strong> of {limit}.",
    "app.cost.col.images": "Images sent",
    "app.cost.col.requests": "Requests",
    "app.cost.free": "no cost",
    "js.cost.unknown": "unknown",
    "js.cost.and_unknown": "{known} + unknown",
    "app.cost.unknown_hint": (
        "It is not known if the requests without an answer were billed. For the caps they count the most they "
        "could cost, {unknown}, so that you do not go over without knowing."),
    "app.cost.refused_hint": "A request whose answer is refused is paid too: that is why it is listed.",
    "app.cost.before": "Earlier attempts at this meeting also cost {paid}.",
    "app.cost.unknown_before": "Of those attempts, it is not known if up to {unknown} was billed.",
    "app.cost.allowed": "You allowed up to {allowed}.",
    "app.cost.refused": "refused: {count}",
    "app.cost.unanswered": "no answer: {count}",
    "app.cost.failed": "with an error: {count}",
    "app.run.stopped_at_cap": "you left it for later when a request could go over a spending cap",
    "js.cap.refused": "The attempt before did not work, and another could go over the cap.",
    "js.cap.next": "The next request to the AI could go over the cap.",
    "js.cap.why": "What happened with the one before: {error}.",
    "js.cap.spent.meeting": "Spent on this meeting",
    "js.cap.spent.project": "Spent this month on the project",
    "js.cap.spent.month": "Spent this month by the whole application",
    "js.cap.limit.meeting": "This meeting's cap",
    "js.cap.limit.project": "The project's cap per month",
    "js.cap.limit.month": "The whole application's cap per month",
    "js.cap.worst": "This request, at most",
    "js.cap.worst_run": "The most this meeting can cost",
    "js.cap.total": "It would add up to",
    "js.cap.allow": "Allow this request (up to {cost})",
    "js.cap.waits": (
        "What the AI already answered well is kept and is not paid again. If you do not answer, it waits: it "
        "never goes on by itself."),
    "js.cap.before": "This meeting could go over one of the month's caps.",
    "js.cap.nothing": "Nothing has been sent to the AI or spent yet.",
    "js.cap.allow_run": "Allow only this meeting",
    "js.cap.lower": "Lower this meeting's cap",
    "js.cap.cancel": "Cancel",
    "js.cap.once": "Allowing it does not change the cap: the next meeting asks again.",
    "app.model.title": "AI models",
    "app.model.hint": "Those that work with the way of paying chosen. The cost is that of one summary of a meeting like "
                      "the test one, in one attempt.",
    "app.model.task.summary": "Write the summary",
    "app.model.task.reading": "Read the frames",
    "app.model.task.register": "Write the question register",
    "app.model.tested": "Tested",
    "app.model.untested": "Not tested in the application",
    "app.model.with_cost": "{model}, ~{cost}",
    "app.model.with_quota": "{model} · uses your quota",
    "app.model.recommended": "Recommended: {model}",
    "app.model.save": "Save the models",
    "app.model.back": "Go back to the recommended ones",
    "app.model.new_title": "New models",
    "app.model.never": "You have not looked for new models yet.",
    "app.model.searched": "Last search: {day}",
    "app.model.find": "Look for new models",
    "app.model.news": "Ready to use ({count})",
    "app.model.news.best": "It is the recommended one: it won in the tests.",
    "app.model.news.tested": "It is tested.",
    "app.model.use": "Use this one",
    "app.model.unreviewed": "They exist, but nobody has tested them yet ({count})",
    "app.model.unreviewed.hint": "They cannot be chosen: their quality and price are still to be checked.",
    "app.model.nothing": "There is nothing new.",
    "app.model.asked": "Asked which models they have: {names}.",
    "app.model.failed": "No answer from: {names}. Try again later.",
    "app.model.new_hint": "Looking costs nothing and sends no data of your meetings. Your models do not change until you "
                          "choose another. If one is withdrawn from the list, the one that takes its place is said "
                          "here.",
    "app.model.replaced": "{old} was withdrawn from the list. {new} is used now.",
    "app.model.lost": "the model you chose ({model}) is no longer in the list: choose another one in Settings, under AI models, before "
                      "processing a meeting",
    "app.model.payment_lost": "the way of paying you chose is not available any more: choose another one in Settings "
                              "before processing a meeting",
    "app.run.models_changed": "the list of models has just changed: start again",
    "app.model.way_gone": "the new list does not allow your way of paying: the list and the models of before stay",
    "app.model.search_again": "another search ended first: look again",
    "models.invalid": "the list of models cannot be used: {what} is wrong",
    "models.newer": "the list of models is for a newer version of MeetingTool: update the application",
    "models.not_fetched": "the list of models could not be fetched: check the internet connection",
    "app.key.intro": "Keys are kept in the Windows Credential Manager. What you chose needs: {names}.",
    "app.key.spare_hint_keys": "They are needed only if you choose a model of that company.",
    "app.run.no_key_for": "you chose a {provider} model and no {provider} key is saved: save it in Settings or choose "
                          "another model",
    "app.settings.unknown_model": "the model {value!r} does not work for that task with the way of paying chosen",
    "app.payment.recommended": "recommended",
    "app.payment.keys": "Several keys",
    "app.payment.keys.what": "Each task is paid by use, with the key of the company you choose.",
    "app.payment.keys.cost": "For those without ChatGPT, or who prefer to mix companies.",
    "app.payment.claude": "Claude only",
    "app.payment.claude.what": "One Anthropic key does everything: it reads the frames and writes the summary or the "
                               "register.",
    "app.payment.claude.cost": "Paid by use. A Claude Pro or Max plan does not work for this: the key is separate.",
}
