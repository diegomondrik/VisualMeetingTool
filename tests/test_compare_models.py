"""WI-3.0.0-5: the comparison a model passes before it enters the list."""

import contextlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from meetingtool.reading import gemini
from meetingtool.summary import providers
from tests import test_summary
from tests.test_app import write_teams_docx
from tests.test_reading import answer_for

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("compare_models", ROOT / "tools" / "compare_models.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class FakeChannel:
    """A paid model that answers what `reply` makes of the text it is sent."""
    free, prices = False, ((gemini.datetime.date(2000, 1, 1), 1.0, 1.0),)

    def __init__(self, model, reply):
        self.model = self.label = model
        self.url, self.reply, self.sent = f"fake/{model}", reply, []

    def post(self, payload):
        self.sent.append(payload)
        return 200, {"candidates": [{"content": {"parts": [{"text": self.reply(payload)}]}, "finishReason": "STOP"}],
                     "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 1000}}, ""


def reads(word):
    def reply(payload):
        count = sum("inline_data" in part for part in payload["contents"][0]["parts"])
        return answer_for(1, count)["candidates"][0]["content"]["parts"][0]["text"].replace("Excel", word)
    return reply


def prefers(word, invented=()):
    """A judge that prefers the text holding `word`, wherever it is, and sees `invented` in the other one."""
    def reply(payload):
        given = {match.group(1): part["text"] for part in payload["contents"][0]["parts"]
                 if (match := re.match(r"##### ([AB])\n", part.get("text", "")))}
        best = next(letter for letter, text in given.items() if word in text)
        other = "AB".replace(best, "")
        return json.dumps({best: {"invented": [], "missing": []}, other: {"invented": list(invented), "missing": ["x"]},
                           "better": best})
    return reply


def made(model, reply):
    return tool.Side("key", model, FakeChannel(model, reply))


class CompareTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.meeting = self.tmp / "meeting"
        self.meeting.mkdir()
        write_teams_docx(self.meeting / "transcript.docx", test_summary.SPANISH)
        for number in range(30):
            (self.meeting / f"frame_{number + 1:03d}_t00-00-{number:02d}.jpg").write_bytes(b"%d" % number)

    def run_it(self, judge, **kwargs):
        options = {"max_cost": 5.0, "out": self.tmp / "out"} | kwargs
        self.sides = made("gemini-flash-latest", reads("Google")), made("claude-sonnet-5-6", reads("Claude"))
        self.judges = [made("gpt-6.1-sol", judge), made("claude-opus-5-6", judge)]
        return tool.compare("reading", *self.sides, self.judges, [self.meeting], options["out"], options["max_cost"])

    def test_the_candidate_that_wins_and_invents_no_more_is_recommended(self):
        result = self.run_it(prefers("Claude", ["<b>9</b>"]))
        self.assertEqual((result["decision"], result["candidate"]["wins"], result["current"]["invented"]), ("change", 2, 2))
        page = (self.tmp / "out" / "page.html").read_text(encoding="utf-8")
        self.assertIn("Conviene cambiar a Claude Sonnet 5.6", page)
        self.assertIn("&lt;b&gt;9&lt;/b&gt;", page)
        self.assertAlmostEqual(result["spent"], 4 * 2000 / 1e6, places=4)

    def test_the_one_of_today_stays_if_it_wins(self):
        self.assertEqual(self.run_it(prefers("Google"))["decision"], "stay")

    def test_each_judge_sees_twelve_images_and_never_a_model_s_name(self):
        self.run_it(prefers("Claude"))
        parts = self.judges[0].channel.sent[0]["contents"][0]["parts"]
        self.assertEqual(sum("inline_data" in part for part in parts), tool.FRAMES)
        said = json.dumps([part.get("text", "") for part in parts])
        self.assertNotIn("gemini-flash", said)
        self.assertNotIn("sonnet", said)

    def test_the_order_does_not_change_who_is_who(self):
        judge = made("gpt-6.1-sol", prefers("Claude", ["y"]))
        for flip in (True, False):
            said = tool.verdict("reading", judge, tool.meeting_of(self.meeting), ["Google", "Claude"], 5.0, flip)
            self.assertEqual((said["better"], said["current"]["invented"]), ("candidate", ["y"]))

    def test_it_stops_at_its_most_before_sending(self):
        with self.assertRaises(gemini.ReadingError):
            self.run_it(prefers("Claude"), max_cost=0.0001)
        self.assertEqual(self.sides[0].channel.sent, [])

    def test_a_candidate_preferred_but_that_invents_more_is_not_recommended(self):
        one = {"current": {"invented": [], "missing": []}, "candidate": {"invented": ["x"], "missing": []}}
        self.assertEqual(tool.decide([one | {"better": "candidate"}] * 4), "stay")
        self.assertEqual(tool.decide([one | {"better": "tie"}] * 4), "same")

    def test_nothing_is_written_inside_a_repository(self):
        (self.tmp / "repo" / ".git").mkdir(parents=True)
        inside = self.tmp / "repo" / "a" / "out"
        with self.assertRaises(gemini.ReadingError) as caught:
            self.run_it(prefers("Claude"), out=inside)
        self.assertEqual(caught.exception.message.key, "gemini.inside_repository")
        self.assertFalse(inside.parent.exists())

    def test_an_openai_key_is_refused_before_paying_for_what_it_cannot_do(self):
        for task in (None, "reading", "register"):
            with self.assertRaises(tool.CompareError):
                tool.side("key:gpt-6.1-sol", read_key=lambda *_: "k", task=task)
        self.assertEqual(tool.side("key:gpt-6.1-sol", read_key=lambda *_: "k", task="summary").company, "openai")

    def test_a_register_with_images_is_judged_with_what_the_screens_showed(self):
        asked = []

        def register(out, *_, **options):
            asked.append(options["conversation_only"])
            (out / "register.md").write_text("texto", encoding="utf-8")
            return mock.Mock(output=out / "register.md")

        tie = json.dumps({letter: {"invented": [], "missing": []} for letter in "AB"} | {"better": "tie"})
        sides = [made(model, None) for model in ("gemini-flash-latest", "claude-sonnet-5-6")]
        judges = [made(model, lambda _: tie) for model in ("gpt-6.1-sol", "claude-opus-5-6")]
        with mock.patch.object(tool.qa, "write_register", register):
            with self.assertRaises(tool.CompareError):  # images nobody read: a judge could not check them
                tool.compare("register", *sides, judges, [self.meeting], self.tmp / "out", 5.0)
            (self.meeting / tool.qa.READING_NAME).write_text("[FRAME 1]\n- PANTALLA\n", encoding="utf-8")
            tool.compare("register", *sides, judges, [self.meeting], self.tmp / "out", 5.0)
        self.assertEqual(asked, [False, False])
        self.assertIn("PANTALLA", json.dumps(judges[0].channel.sent))

    def test_a_most_that_is_no_number_and_a_subscription_nobody_checked_are_refused(self):
        for most in (float("nan"), float("inf"), 0, -1):
            with self.subTest(most=most), self.assertRaises(tool.CompareError):
                self.run_it(prefers("Claude"), max_cost=most)
        with mock.patch.object(tool, "side") as side, contextlib.redirect_stderr(io.StringIO()) as said:
            code = tool.main(["--task", "summary", "--current", "chatgpt:gpt-6.1-sol", "--candidate", "chatgpt:gpt-6.2-sol",
                              "--judge", "key:claude-opus-5-6", "--meeting", "x", "--max-cost", "1", "--out", "y"])
        self.assertEqual(code, 1)
        self.assertIn("--training-off", said.getvalue())
        side.assert_not_called()

    def test_two_judges_of_one_company_and_an_answer_that_is_no_verdict_are_refused(self):
        judge = made("gpt-6.1-sol", prefers("Claude"))
        with self.assertRaises(tool.CompareError):
            tool.compare("reading", judge, judge, [judge, judge], [self.meeting], self.tmp / "o", 5.0)
        with self.assertRaises(gemini.ReadingError):
            self.run_it(lambda payload: '{"better": "C"}')
        self.assertEqual({judge.company for judge in self.judges}, {"openai", "anthropic"})

    def test_a_model_outside_the_list_cannot_be_paid(self):
        for wrong in ("key:gpt-9", "gpt-6.1-sol", "chatgpt:", "key:"):
            with self.subTest(wrong=wrong), self.assertRaises(tool.CompareError):
                tool.side(wrong, read_key=lambda *_: "k")
        self.assertEqual(tool.side("key:claude-opus-5-6", read_key=lambda *_: "k").company, "anthropic")
        self.assertIs(tool.side("key:gemini-flash-latest", read_key=lambda *_: "k").channel.provider, providers.GEMINI)

    def test_a_summary_is_compared_too(self):
        (self.meeting / gemini.OUTPUT_NAME).write_text("[FRAME 1]\n- x\n", encoding="utf-8")
        sides = [tool.Side("chatgpt", model, FakeChannel(word, lambda _, word=word: test_summary.summary_text(
            "es", None).replace("resumen", word))) for word, model in (("uno", "gpt-6.1-sol"), ("dos", "gpt-6.2-sol"))]
        for one in sides:
            one.channel.free = True
        judge = json.dumps({letter: {"invented": [], "missing": []} for letter in "AB"} | {"better": "tie"})
        result = tool.compare("summary", *sides, [made("gpt-6.1-sol", lambda _: judge),
                                                  made("claude-opus-5-6", lambda _: judge)], [self.meeting],
                              self.tmp / "out", 5.0)
        self.assertEqual(result["decision"], "same")
        self.assertTrue((self.tmp / "out" / "1-candidate.md").is_file())


if __name__ == "__main__":
    unittest.main()
