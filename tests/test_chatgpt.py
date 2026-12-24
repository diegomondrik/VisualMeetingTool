"""WI-3.0.0-2: the ChatGPT subscription through Codex. Codex is a fake
program (this Python running FAKE), so there is no session, no quota spent
and no network. What is shown: what is sent and what is turned off, that no
key reaches it, that nothing goes to a paid key by itself when the quota runs
out, and the reading that no longer points to other frames."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from meetingtool.app import company, jobs
from meetingtool.channels import chatgpt
from meetingtool.reading import gemini
from meetingtool.summary import providers
from tests import test_qa, test_summary
from tests.test_app import Processing, Running
from tests.test_proveedores import FakeProvider, openai_answer
from tests.test_reading import KEY, FakeGemini, Workspace, answer_for

OPENAI_KEY = "sk-" + "t3st" * 10
FAKE = r'''
import json, os, re, sys, time
folder, args = sys.argv[1], sys.argv[2:]
setup = json.load(open(os.path.join(folder, "setup.json"), encoding="utf-8"))
if args == ["--version"]:
    print("codex-cli " + setup["version"]); sys.exit()
if args == ["features", "list"]:
    print("\n".join(f"{name}  stable  true" for name in setup["features"]))
    print("off_by_the_person  stable  false\ngone  removed  true"); sys.exit()
if args == ["login", "status"]:
    print(setup["login"], file=sys.stderr); sys.exit(0 if "Not" not in setup["login"] else 1)
text = sys.stdin.buffer.read().decode("utf-8")
calls = sorted(name for name in os.listdir(folder) if name.startswith("call-"))
work = args[args.index("-C") + 1]
images = [open(args[i + 1], "rb").read().hex() for i, a in enumerate(args) if a == "-i"]
json.dump({"args": args, "text": text, "images": images, "work": work, "inside": os.listdir(work),
           "environment": sorted(os.environ)},
          open(os.path.join(folder, f"call-{len(calls):03d}.json"), "w", encoding="utf-8"))
step = setup["script"][len(calls)] if len(calls) < len(setup["script"]) else setup["default"]
say = lambda event: print(json.dumps(event), flush=True)
say({"type": "thread.started", "thread_id": "x"})
say({"type": "item.completed", "item": {"type": "error", "message": "Code Mode is unavailable"}})
if step.get("sleep"): time.sleep(step["sleep"])
if step.get("fail"):
    say({"type": "error", "message": step["fail"]})
    say({"type": "turn.failed", "error": {"message": step["fail"]}}); sys.exit(1)
if step.get("tool"):
    say({"type": "item.completed", "item": {"type": step["tool"]}})
answer = step.get("answer")
if answer is None:
    numbers = re.findall(r"\[FRAME (\d+)\] frame_", text)
    answer = "\n\n".join(f"[FRAME {n}]\n- Key Data: total {n}00" for n in numbers)
if step.get("point"): answer = answer.replace("total 100", "Same data as Frame 2.")
seen = re.search(r"frame_\d+_t[\d-]+\.jpg", text)
if seen: answer = answer.replace("A_FRAME_SENT", seen.group())
open(args[args.index("-o") + 1], "w", encoding="utf-8").write(answer)
say({"type": "turn.completed", "usage": {"input_tokens": 1000, "output_tokens": 300, "reasoning_output_tokens": 100}})
'''
QUOTA = "You've hit your usage limit. Upgrade to Pro or try again at 10:23 PM."


class FakeCodex:
    def __init__(self, folder, **setup):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "fake.py").write_text(FAKE, encoding="utf-8")
        self.setup = {"version": "0.166.0-alpha.5.1", 
                      "features": ["shell_tool", "unified_exec", "apps", "plugins", "browser_use",
                                   "a_tool_of_tomorrow", *chatgpt.NEEDED],
                      "login": "Logged in using ChatGPT", "script": [], "default": {}}
        self.change(**setup)
        self.codex = chatgpt.Codex(lambda: [(sys.executable, str(self.folder / "fake.py"), str(self.folder))])

    def change(self, **setup):
        self.setup.update(setup)
        (self.folder / "setup.json").write_text(json.dumps(self.setup), encoding="utf-8")

    @property
    def calls(self):
        return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(self.folder.glob("call-*.json"))]


def request(text="write it", images=()):
    parts = [{"text": text}]
    for image in images:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": image}})
    return {"contents": [{"role": "user", "parts": parts}]}


class ChannelTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.fake = FakeCodex(Path(folder.name) / "codex", default={"answer": "done"})
        self.channel = self.fake.codex.channel("gpt-6.1-sol")

    def test_the_request_goes_with_every_tool_off_and_nothing_kept(self):
        status, answer, _ = self.channel.post(request("the meeting", ["aGk="]))
        self.assertEqual((status, answer["candidates"][0]["finishReason"]), (200, "STOP"))
        self.assertEqual(answer["candidates"][0]["content"]["parts"][0]["text"], "done")
        self.assertEqual(answer["usageMetadata"], {"promptTokenCount": 1000, "candidatesTokenCount": 200,
                                                   "thoughtsTokenCount": 100})
        call = self.fake.calls[0]
        args = call["args"]
        self.assertEqual({args[i + 1] for i, a in enumerate(args) if a == "--disable"},
                         {"shell_tool", "unified_exec", "apps", "plugins", "browser_use", "a_tool_of_tomorrow",
                          "off_by_the_person"})
        for flag in ("--ephemeral", "--ignore-user-config", "--ignore-rules"):
            self.assertIn(flag, args)
        self.assertEqual((args[args.index("-s") + 1], args[args.index("-m") + 1]), ("read-only", "gpt-6.1-sol"))
        self.assertIn('forced_login_method="chatgpt"', args)
        self.assertIn('web_search="disabled"', args)
        self.assertEqual((call["text"], call["images"], call["inside"]),
                         ("the meeting\n(attached image 1)", [b"hi".hex()], []))
        self.assertNotIn("the meeting", " ".join(args))
        self.assertFalse(Path(call["work"]).exists(), "the temporary folder is removed")

    def test_no_key_of_the_environment_reaches_it(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "k", "CODEX_API_KEY": "k", "OPENAI_BASE_URL": "x",
                                          "CODEX_HOME": "h"}):
            self.channel.post(request())
        seen = self.fake.calls[0]["environment"]
        self.assertEqual([name for name in seen if name.startswith(("OPENAI", "CODEX"))], ["CODEX_HOME"])

    def test_an_answer_made_with_a_tool_is_not_accepted(self):
        for tool in ("command_execution", "mcp_tool_call", "web_search", "something_new"):
            with self.subTest(tool=tool):
                self.fake.change(default={"answer": "done", "tool": tool})
                _, answer, _ = self.channel.post(request())
                self.assertEqual(answer["candidates"][0]["finishReason"], f"TOOL_USED: {tool}")

    def test_the_quota_is_its_own_failure_with_when_it_is_back(self):
        self.fake.change(default={"fail": QUOTA})
        with self.assertRaises(chatgpt.QuotaExhausted) as caught:
            self.channel.post(request())
        self.assertEqual(caught.exception.until, "10:23 PM")

    def test_a_meeting_that_talks_about_quotas_is_not_a_quota(self):
        self.fake.change(default={"answer": "They hit the usage limit; try again at 5."})
        self.assertEqual(self.channel.post(request())[0], 200)

    def test_a_model_the_plan_does_not_have_is_not_retried_and_a_cut_connection_is(self):
        self.fake.change(default={"fail": "The 'x' model is not supported when using Codex with a ChatGPT account."})
        self.assertEqual(self.channel.post(request())[0], 400)
        self.fake.change(default={"fail": "stream disconnected"})
        self.assertEqual(self.channel.post(request())[0], None)

    def test_a_codex_that_does_not_answer_is_ended(self):
        self.fake.change(default={"answer": "late", "sleep": 30})
        self.fake.codex.status()
        self.fake.codex.timeout = 2
        started = time.monotonic()
        self.assertIsNone(self.channel.post(request())[0])
        self.assertLess(time.monotonic() - started, 15)


class StopTest(unittest.TestCase):
    def test_looking_at_codex_during_a_request_does_not_hide_it_from_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = FakeCodex(folder, default={"answer": "late", "sleep": 60})
            ended = []

            def ask():
                try:
                    fake.codex.channel("gpt-6.2-sol").post({"contents": [{"role": "user", "parts": [{"text": "x"}]}]})
                except chatgpt.Interrupted as error:
                    ended.append(error)

            thread = threading.Thread(target=ask, daemon=True)
            thread.start()
            deadline = time.monotonic() + 30
            while not fake.calls and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertEqual(len(fake.calls), 1)
            fake.codex.status(fresh=True)
            fake.codex.stop()
            thread.join(10)
            self.assertFalse(thread.is_alive())


class StatusTest(unittest.TestCase):
    def test_each_thing_that_can_be_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(chatgpt.Codex(lambda: []).status().state, "missing")
            for number, (setup, state) in enumerate((
                    ({}, "ready"), ({"version": "0.160.0"}, "old"), ({"features": ["shell_tool", "apps"]}, "old"),
                    ({"login": "Not logged in"}, "signed_out"), ({"login": "Logged in using an API key - sk-***"}, "key"))):
                with self.subTest(state=state, setup=setup):
                    fake = FakeCodex(Path(folder) / str(number), **setup)
                    self.assertEqual(fake.codex.status().state, state)
                    if state != "ready":
                        with self.assertRaises(chatgpt.ChannelError):
                            fake.codex.check()
                        with self.assertRaises(chatgpt.ChannelError):
                            fake.codex.channel("gpt-6.1-sol").post(request())
                    self.assertEqual(fake.calls, [])

    def test_the_newest_of_several_is_used(self):
        with tempfile.TemporaryDirectory() as folder:
            old = FakeCodex(Path(folder) / "old", version="0.160.0")
            new = FakeCodex(Path(folder) / "new", version="0.170.1", default={"answer": "x"})
            both = chatgpt.Codex(lambda: [*new.codex.programs(), *old.codex.programs()])
            self.assertEqual(both.status().version, "0.170.1")
            both.channel("m").post(request())
            self.assertEqual((len(old.calls), len(new.calls)), (0, 1))


class PointerTest(Workspace):
    """A block that sends the reader to another frame is read again."""

    @staticmethod
    def pointing(*numbers):
        def answer(first, count):
            shaped = answer_for(first, count)
            text = shaped["candidates"][0]["content"]["parts"][0]["text"]
            for number in numbers:
                text = text.replace(f"row {number}: 1, 2, 3", "Same data as Frame 1.")
            shaped["candidates"][0]["content"]["parts"][0]["text"] = text
            return shaped
        return answer

    def blocks(self):
        return gemini.split_blocks(self.output().read_text(encoding="utf-8").split("\n\n", 3)[-1])

    def test_only_the_ones_that_point_are_read_again_and_keep_their_number(self):
        with FakeGemini([self.pointing(3, 5)]) as fake:
            self.read(fake, chunk_size=5)
        self.assertEqual([len(r["images"]) for r in fake.requests], [5, 2])
        text = self.output().read_text(encoding="utf-8")
        self.assertNotIn("Same data", text)
        self.assertEqual(sorted(gemini.split_blocks(text[text.index("\n[FRAME 1]"):])), [1, 2, 3, 4, 5])

    def test_one_that_points_again_or_does_not_fit_the_budget_stays_and_the_reading_is_whole(self):
        with FakeGemini([self.pointing(3), self.pointing(1)]) as fake:
            self.read(fake, chunk_size=5)
        self.assertIn("Same data as Frame 1.", self.output().read_text(encoding="utf-8"))

    def test_reading_again_never_uses_what_the_next_stage_needs(self):
        import shutil
        worst = gemini.worst_attempt_cost(1)
        for left, requests in ((worst * 1.5, 2), (worst * 0.5, 1)):
            with self.subTest(left=left), FakeGemini([self.pointing(3)]) as fake:
                shutil.rmtree(self.frames / gemini.KEPT_DIR, ignore_errors=True)
                asked = []

                def reserve(readings):
                    asked.append("".join(readings.values()))
                    return 0.40 - fake_spent - left

                fake_spent = gemini.token_cost(5000, 750)
                self.read(fake, chunk_size=5, max_cost_usd=0.40, reserve=reserve)
                self.assertEqual(len(fake.requests), requests)
                self.assertGreater(len(asked[0]), gemini.REPAIRED_CHARS)
                self.assertEqual("Same data" in self.output().read_text(encoding="utf-8"), requests == 1)

    def test_a_service_that_fails_while_reading_again_does_not_stop_a_whole_reading(self):
        path = Path("frame_001_t00-00-10.jpg")
        found = {path.name: "[FRAME 1]\n- Key Data: Same data as Frame 2."}
        for error, stops in ((chatgpt.Unavailable("chatgpt.unavailable", reason=""), False),
                             (chatgpt.QuotaExhausted("chatgpt.quota"), True)):
            with self.subTest(stops=stops), mock.patch.object(gemini, "read_listed", side_effect=error):
                again = (found, "", "", [path], (), None, gemini.new_counters(), 1.0)
                if stops:
                    self.assertRaises(chatgpt.QuotaExhausted, gemini.reread_pointing, *again)
                else:
                    self.assertEqual(gemini.reread_pointing(*again), found)

    def test_words_that_are_not_a_pointer(self):
        for text in ("Same supplier for both rows", "frame 3 of the window", "Total same as budget: 300"):
            self.assertIsNone(gemini._POINTER.search(text), text)
        for text in ("Same table as Frame 4.", "Same boxes and totals as frame 7.", "same as previous",
                     "See frame 4", "Unchanged from frame 12"):
            self.assertIsNotNone(gemini._POINTER.search(text), text)


class Paying(Processing):
    """A run paid some way with the subscription."""
    model = "gpt-6.1-sol"
    payment = "combined"

    def setUp(self):
        self.openai = FakeProvider("/v1/responses", lambda body: openai_answer(
            test_summary.summary_text("es", "requirements"))).__enter__()
        self.addCleanup(self.openai.__exit__, None, None, None)
        super().setUp()
        self.codex = FakeCodex(self.tmp / "codex", default={"answer": test_summary.summary_text("es", "requirements")})
        self.app.runner.codex = self.codex.codex
        self.api("/api/payment", {"payment": self.payment})
        self.api("/api/chatgpt/training", {"training_off": "yes"})

    def script(self):
        return [lambda first, count: answer_for(first, count)]

    def summary_endpoints(self):
        return {"openai": self.openai.endpoint}

    def start(self, **fields):
        return self.process(**{"max_cost": 1.5} | fields)

    def costs(self, job):
        return {stage["name"]: (stage["cost_usd"], stage["subscription"]) for stage in job["stages"]}


class CombinedTest(Paying):
    def test_google_reads_with_its_key_and_chatgpt_writes_at_no_cost(self):
        job = self.start()
        self.assertEqual(job["state"], "done", job["error"])
        self.assertTrue(all(r["images"] for r in self.fake.requests) and self.fake.requests)
        self.assertEqual((len(self.codex.calls), self.openai.requests), (1, []))
        self.assertEqual(self.codex.calls[0]["images"], [])
        self.assertNotIn(KEY, json.dumps(self.codex.calls))
        self.assertGreater(self.costs(job)["reading"][0], 0)
        self.assertEqual(self.costs(job)["summary"], (0, True))

    def test_without_the_confirmation_about_training_nothing_is_sent(self):
        self.api("/api/chatgpt/training", {})
        answer = self.process(expect=400, max_cost=1.5)
        self.assertIn("OpenAI no entrena", answer["error"])
        self.assertEqual((self.fake.requests, self.codex.calls), ([], []))

    def test_a_codex_that_fails_pauses_too_and_says_why(self):
        self.keys.save(OPENAI_KEY, "VisualMeetingTool/openai")
        self.codex.change(default={"fail": "stream disconnected"})
        job = self.start()
        self.assertEqual((job["state"], job["pause"]["quota"], job["pause"]["key"]), ("paused", False, True))
        self.assertIn("Codex no respondió", job["pause"]["error"])
        self.assertEqual(job["pause"]["detail"], ["stream disconnected"])
        self.assertEqual(self.openai.requests, [])
        self.api("/api/job/decide", {"job": job["id"], "choice": "key", "question": job["pause"]["id"]})
        self.assertEqual(self.wait(job["id"])["state"], "done")

    def test_a_key_saved_during_the_pause_is_offered_and_a_confirmation_taken_back_stops_it(self):
        job = self.paused()
        self.keys.save(OPENAI_KEY, "VisualMeetingTool/openai")
        self.assertTrue(json.loads(self.request("GET", f"/api/jobs/{job['id']}")[2])["pause"]["key"])
        self.api("/api/chatgpt/training", {})
        answer = self.api("/api/job/decide", {"job": job["id"], "choice": "again", "question": job["pause"]["id"]}, expect=400)
        self.assertIn("OpenAI no entrena", answer["error"])
        self.assertEqual(len(self.codex.calls), 1)
        self.api("/api/job/decide", {"job": job["id"], "choice": "stop", "question": job["pause"]["id"]})
        self.wait(job["id"])

    def test_closing_the_window_ends_the_request_and_says_so(self):
        self.codex.change(default={"answer": "late", "sleep": 60})
        with mock.patch.object(jobs.Job, "as_dict", autospec=True, side_effect=jobs.Job.as_dict):
            data = {"project": self.project, "title": "x", "date": "2026-09-25", "meeting_type": "requirements",
                    "language": "", "format": "summary", "max_cost": 1.5,
                    "transcript": self.upload("transcript", self.transcript),
                    "recording": self.upload("recording", self.video)}
            job = self.api("/api/process", data)["job"]
        deadline = time.monotonic() + 30
        while not self.codex.calls and time.monotonic() < deadline:
            time.sleep(0.1)
        time.sleep(0.3)
        started = time.monotonic()
        self.app.runner.close()
        ended = self.wait(job)
        self.assertLess(time.monotonic() - started, 15)
        self.assertIn("MeetingTool se cerró", ended["error"])
        self.assertEqual(len(self.codex.calls), 1)

    def test_the_saved_meeting_says_the_summary_was_chatgpts(self):
        job = self.start()
        self.assertIn(">con tu ChatGPT</td>", self.page(f"/p/{self.project}/m/{job['meeting']}"))

    def test_codex_not_ready_stops_before_google_is_paid(self):
        self.codex.change(login="Not logged in")
        answer = self.process(expect=400, max_cost=1.5)
        self.assertIn("sesión iniciada", answer["error"])
        self.assertEqual((self.fake.requests, self.codex.calls), ([], []))
        self.assertEqual(list((self.data / ".meetingtool-uploads").iterdir()), [])

    def paused(self, **keys):
        for name, key in keys.items():
            self.keys.save(key, f"VisualMeetingTool/{name}")
        self.codex.change(script=[{"fail": QUOTA}])
        job = self.start()
        self.assertEqual(job["state"], "paused", job["error"])
        return job

    def test_the_quota_out_pauses_and_never_goes_to_the_key_by_itself(self):
        job = self.paused(openai=OPENAI_KEY)
        self.assertEqual((job["pause"]["until"], job["pause"]["key"]), ("10:23 PM", True))
        self.assertEqual(self.states(job), [("frames", "done"), ("reading", "done"), ("summary", "paused"),
                                            ("report", "pending")])
        time.sleep(0.5)
        self.assertEqual(self.openai.requests, [])
        self.assertIn("ya hay una reunión", self.process(expect=400, max_cost=1.5)["error"])
        read = len(self.fake.requests)
        self.api("/api/job/decide", {"job": job["id"], "choice": "again", "question": job["pause"]["id"]})
        done = self.wait(job["id"])
        self.assertEqual(done["state"], "done", done["error"])
        self.assertEqual((self.openai.requests, len(self.fake.requests), len(self.codex.calls)), ([], read, 2))

    def test_only_the_button_of_the_key_uses_the_key(self):
        job = self.paused(openai=OPENAI_KEY)
        self.api("/api/job/decide", {"job": job["id"], "choice": "key", "question": job["pause"]["id"]})
        done = self.wait(job["id"])
        self.assertEqual(done["state"], "done", done["error"])
        self.assertEqual(self.openai.requests[0]["headers"]["authorization"], f"Bearer {OPENAI_KEY}")
        self.assertGreater(self.costs(done)["summary"][0], 0)
        self.assertFalse(self.costs(done)["summary"][1])

    def test_with_no_key_saved_the_key_is_not_offered_nor_accepted(self):
        job = self.paused()
        self.assertFalse(job["pause"]["key"])
        self.api("/api/job/decide", {"job": job["id"], "choice": "key", "question": job["pause"]["id"]}, expect=400)
        self.api("/api/job/decide", {"job": job["id"], "choice": "other", "question": job["pause"]["id"]}, expect=400)
        self.api("/api/job/decide", {"job": "nope", "choice": "again"}, expect=400)
        self.api("/api/job/decide", {"job": job["id"], "choice": "stop", "question": job["pause"]["id"]})
        failed = self.wait(job["id"])
        self.assertIn("la dejaste para después", failed["error"])
        self.assertEqual(failed["failed_stage_name"], "summary")
        self.assertNothingLeft(failed, kept=True)

    def test_a_key_that_would_pass_the_cap_asks_before_it_is_used(self):
        self.codex.change(script=[{"fail": QUOTA}])
        self.keys.save(OPENAI_KEY, "VisualMeetingTool/openai")
        job = self.start(max_cost=0.10)
        self.api("/api/job/decide", {"job": job["id"], "choice": "key", "question": job["pause"]["id"]})
        job = self.wait(job["id"])
        self.assertEqual((job["state"], job["pause"]["kind"]), ("paused", "cap"))
        self.api("/api/job/decide", {"job": job["id"], "choice": "key", "question": job["pause"]["id"]}, expect=400)  # not an answer to this question
        self.assertEqual(self.openai.requests, [])
        self.app.runner.close()  # closing the window ends the wait
        self.assertIn("MeetingTool se cerró", self.wait(job["id"])["error"])


class OnlyChatGPTTest(Paying):
    payment = "chatgpt"
    key = None

    def test_the_whole_summary_is_done_with_no_key(self):
        self.codex.change(script=[{}])
        job = self.start()
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual((self.fake.requests, self.openai.requests), ([], []))
        reading, summary = self.codex.calls
        self.assertIn(chatgpt.READER_MODEL, reading["args"])
        self.assertTrue(reading["images"])
        self.assertIn("gpt-6.1-sol", summary["args"])
        self.assertEqual(job["spent_usd"], 0)

    def test_the_register_goes_through_it_too(self):
        self.codex.change(default={"answer": "{}"})
        job = self.start(format="qa", with_recording=False)
        self.assertEqual(job["state"], "failed")  # the answer is empty on purpose: where it went is what is seen
        self.assertEqual(len(self.codex.calls), 2)
        self.assertEqual(self.fake.requests, [])


class RegisterTest(Paying):
    """The register whole through ChatGPT: its questions, the frames of an
    answer that relied on the screen, and what was seen in them."""
    payment = "chatgpt"
    key = None
    transcript_blocks = test_qa.SPANISH

    def test_every_request_of_the_register_goes_through_it(self):
        first, second = test_qa.REGISTER["questions"]  # the first one's answer spans several frames
        asked = dict(test_qa.REGISTER, questions=[dict(first, screen=True, screen_quote=first["quote"]),
                                                  dict(second, screen=False, screen_quote="")])
        seen = json.dumps(test_qa.SEEN).replace("frame_002_t00-02-20.jpg", "A_FRAME_SENT").replace("P2", "P1")
        self.codex.change(script=[{"answer": json.dumps(asked)}, {"point": True}, {}, {"answer": seen}])
        job = self.start(format="qa")
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual((len(self.codex.calls), self.fake.requests, self.openai.requests), (4, [], []))
        self.assertTrue(self.codex.calls[1]["images"])
        self.assertEqual(self.codex.calls[2]["images"], self.codex.calls[1]["images"][:1], "read again")
        self.assertNotIn("Same data", self.codex.calls[3]["text"])
        self.assertTrue(all(chatgpt.READER_MODEL in call["args"] for call in self.codex.calls))


class ReserveTest(Processing):
    """With keys, the run keeps for its summary what the summary will need."""
    model = "gpt-6.1-sol"

    def test_the_application_reserves_what_the_writer_will(self):
        reserved, asked = [], []
        real_read, real_call = gemini.read_frames, gemini.call_checked

        def read(*args, reserve=None, **more):
            result = real_read(*args, reserve=reserve, **more)
            reserved.append(reserve({"": result.output.read_text(encoding="utf-8")}))
            return result

        def call(url, key, payload, check, worst, *args, **more):
            asked.append(worst)
            return real_call(url, key, payload, check, worst, *args, **more)

        self.keys.save(OPENAI_KEY, "VisualMeetingTool/openai")
        with mock.patch.object(gemini, "read_frames", read), mock.patch.object(gemini, "call_checked", call):
            self.process(max_cost=1.5)
        self.assertAlmostEqual(reserved[0], asked[-1], delta=0.001)
        self.assertGreater(reserved[0], 0.2)

    def script(self):
        return [lambda first, count: answer_for(first, count)]

    def summary_endpoints(self):
        return {"openai": "http://127.0.0.1:9/v1/responses"}


class LeftoversTest(unittest.TestCase):
    def test_old_folders_of_a_run_cut_short_go_and_a_recent_one_stays(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tempfile, "gettempdir", lambda: folder):
            old, new, other = (Path(folder) / name for name in ("meetingtool-chatgpt-a", "meetingtool-chatgpt-b", "x"))
            for path in (old, new, other):
                path.mkdir()
                (path / "image-001.jpg").write_bytes(b"x")
            for path in (old, other):
                os.utime(path, (1, 1))
            chatgpt.clear_leftovers()
            self.assertEqual([path.exists() for path in (old, new, other)], [False, True, True])


class SettingsTest(Running):
    model = None

    def setUp(self):
        super().setUp()
        self.codex = FakeCodex(self.tmp / "codex")
        self.app.runner.codex = self.codex.codex

    def test_keys_alone_until_another_way_is_chosen_and_codex_is_not_looked_for(self):
        self.assertEqual(company.payment(self.data), "keys")
        with mock.patch.object(self.codex.codex, "_look", side_effect=AssertionError):
            text = self.page("/settings")
        self.assertIn('value="keys" checked', text)
        self.assertNotIn("Tu suscripción de ChatGPT</h2>", text)

    def test_the_three_ways_and_what_each_shows(self):
        self.api("/api/payment", {"payment": "combined"})
        text = self.page("/settings")
        self.assertIn("Lista para usar", text)
        self.assertNotIn("Claude Opus 5.6", text)
        self.assertIn("usa tu cupo", text)
        self.codex.change(login="Not logged in")
        self.api("/api/chatgpt/check")
        self.assertIn("no tiene la sesión iniciada", self.page("/settings"))
        self.api("/api/payment", {"payment": "chatgpt"})
        self.assertIn("no hace falta ninguna clave", self.page("/settings"))
        for wrong in ("free", None, ["keys"]):
            self.api("/api/payment", {"payment": wrong}, expect=400)
        self.assertEqual(company.payment(self.data), "chatgpt")

    def test_the_confirmation_is_kept_and_taken_back(self):
        self.assertFalse(company.training_off(self.data))
        self.api("/api/chatgpt/training", {"training_off": "yes"})
        self.assertTrue(company.training_off(self.data))
        self.api("/api/chatgpt/training", {})
        self.assertFalse(company.training_off(self.data))

    def test_a_model_of_another_company_is_not_used_with_the_subscription_and_comes_back_with_keys(self):
        self.api("/api/summary-model", {"model": "claude-opus-5-6"})
        self.api("/api/payment", {"payment": "combined"})
        self.assertEqual(company.summary_model(self.data), providers.DEFAULT_MODEL)
        self.api("/api/payment", {"payment": "keys"})
        self.assertEqual(company.summary_model(self.data), "claude-opus-5-6")

    def test_a_claude_chosen_in_an_earlier_version_becomes_its_next_one(self):
        (self.data / company.SETTINGS_NAME).write_text('{"summary_model": "claude-sonnet-5-5"}', encoding="utf-8")
        self.assertEqual(company.summary_model(self.data), "claude-sonnet-5-6")


if __name__ == "__main__":
    unittest.main()
