"""Tests for WI-3.0.0-4: the spending caps, the record of what a month spent, and the question before a cap is passed.
The meetings, the projects and the model's answers are invented here; no network, no key."""

import datetime
import json
import threading
import unittest
from unittest import mock

from meetingtool import disk, spending
from meetingtool.app import company, jobs, library
from meetingtool.projects import store
from meetingtool.reading import gemini
from tests import test_summary
from tests.test_app import Processing, Running, no_usage
from tests.test_chatgpt import Paying
from tests.test_reading import KEY, FakeGemini, answer_for

MONTH = spending.this_month()


class Refused(Exception):
    """The person did not allow the request."""


class Recording(Running):
    """A data folder and the meters of made-up runs."""

    def setUp(self):
        super().setUp()
        self.project = self.new_project()
        self.asked = []

    def meter(self, limit=1.0, allow=False, caps=None, project=None, **more):
        def ask(over, worst, what, why):
            self.asked.append([cap.cap for cap in over])
            if not allow:
                raise Refused

        return spending.Meter(self.data, project or self.project, "run", limit,
                              lambda: spending.CAPS | (caps or {}), ask, **more)

    def spent(self, project=None):
        return spending.month(self.data).get(project or self.project, {"spent": 0.0, "unknown": 0.0})


# ── AC01: the caps are kept, and only as amounts ─────────────────────────────

class CapsTest(Running):
    def test_they_start_with_the_owners_and_are_changed_in_settings(self):
        self.assertEqual(company.caps(self.data), {"meeting": 1.5, "reviews": 0.5, "project": 25.0, "month": 100.0})
        self.api("/api/caps", {"meeting": "2", "reviews": "0", "project": "12,5", "month": 40})
        self.assertEqual(company.caps(self.data), {"meeting": 2.0, "reviews": 0.0, "project": 12.5, "month": 40.0})
        page = self.page("/settings")
        for value in ("2.00", "0.00", "12.50", "40.00"):
            self.assertIn(f'value="{value}"', page)
        self.assertIn('value="2.00"', self.page(f"/p/{self.new_project()}/new"))

    def test_what_is_not_an_amount_is_refused_and_nothing_changes(self):
        good = {"meeting": "1", "reviews": "1", "project": "1", "month": "1"}
        for name, wrong in (("meeting", "0"), ("meeting", "5.01"), ("month", "-1"), ("project", "nan"), ("month", "inf"),
                            ("reviews", ""), ("month", None), ("project", True), ("month", [3]), ("project", "10001")):
            with self.subTest(name=name, wrong=wrong):
                self.api("/api/caps", good | {name: wrong}, expect=400)
        self.assertEqual(company.caps(self.data), spending.CAPS)

    def test_kept_caps_edited_by_hand_into_something_else_are_the_owners(self):
        for kept in ("many", {"meeting": 1}, {"meeting": 1, "reviews": 1, "project": "x", "month": 1}):
            (self.data / company.SETTINGS_NAME).write_text(json.dumps({"caps": kept}), encoding="utf-8")
            self.assertEqual(company.caps(self.data), spending.CAPS)


# ── AC02 and AC04: the record of the month ───────────────────────────────────

class RecordTest(Recording):
    def test_a_request_counts_the_most_it_can_cost_until_its_cost_is_known(self):
        meter = self.meter()
        paid = meter.reserve(0.0, 0.40, "x")
        self.assertEqual((self.spent()["spent"], self.spent()["unknown"]), (0.40, 0.40))
        meter.settle(paid, 0.10)
        self.assertEqual((self.spent()["spent"], self.spent()["unknown"]), (0.10, 0.0))
        meter.reserve(0.10, 0.20, "x")  # its process died: it stays at the most it could cost
        self.assertAlmostEqual(self.spent()["spent"], 0.30)
        free = meter.reserve(0.10, 0.20, "x")
        meter.settle(free, 0.0)  # an error of the service: nothing was billed
        self.assertAlmostEqual(self.spent()["spent"], 0.30)
        self.assertEqual(self.asked, [])

    def test_a_cost_that_cannot_be_written_does_not_lose_the_answer(self):
        meter = self.meter()
        paid = meter.reserve(0.0, 0.40, "x")
        with mock.patch.object(disk, "write_text", side_effect=OSError("the disk is full")):
            meter.settle(paid, 0.10)
        self.assertEqual(self.spent()["spent"], 0.40)

    def test_each_cap_asks_and_a_sum_that_reaches_it_does_not(self):
        other = self.new_project("Otro proyecto")
        self.meter(project=other).reserve(0.0, 0.5, "x")
        for caps, limit, worst, asked in (({}, 1.0, 1.0, None), ({}, 1.0, 1.01, ["meeting"]),
                                          ({"project": 0.3}, 1.0, 0.3, None), ({"project": 0.3}, 1.0, 0.31, ["project"]),
                                          ({"month": 0.8}, 1.0, 0.3, None), ({"month": 0.8}, 1.0, 0.31, ["month"]),
                                          ({"month": 0.8, "project": 0.1}, 0.2, 0.9, ["meeting", "project", "month"])):
            with self.subTest(caps=caps, worst=worst):
                self.asked.clear()
                meter = self.meter(limit, caps=caps)
                if asked is None:
                    meter.settle(meter.reserve(0.0, worst, "x"), 0.0)
                else:
                    self.assertRaises(Refused, meter.reserve, 0.0, worst, "x")
                self.assertEqual(self.asked, [asked] if asked else [])
                self.assertEqual(self.spent()["spent"], 0.0)

    def test_what_is_allowed_is_that_request_and_not_the_next(self):
        meter = self.meter(0.5, allow=True, caps={"project": 0.4})
        meter.settle(meter.reserve(0.0, 0.6, "x"), 0.6)
        self.assertEqual(self.asked, [["meeting", "project"]])
        meter.reserve(0.6, 0.1, "x")
        self.assertEqual(self.asked, [["meeting", "project"]] * 2)
        self.assertEqual((meter.cap, meter.limit), (0.5, 0.7))  # the question goes on naming the person's cap

    def test_two_at_once_do_not_pass_a_cap_together(self):
        meters = [self.meter(caps={"project": 0.5}) for _ in range(6)]
        results = []

        def reserve(meter):
            try:
                results.append(meter.reserve(0.0, 0.2, "x"))
            except Refused:
                results.append(None)

        threads = [threading.Thread(target=reserve, args=(meter,)) for meter in meters]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]
        self.assertEqual(len([one for one in results if one]), 2)
        self.assertAlmostEqual(self.spent()["spent"], 0.4)

    def test_a_record_that_cannot_be_read_stops_what_pays_and_is_said(self):
        path = self.data / f"spending-{MONTH}.json"
        for damaged in ("{", "[]", '{"entries": 3, "subscription": {}}',
                        '{"entries": [{"id": "a", "project": "p", "run": "r", "worst": -1, "cost": null}], "subscription": {}}',
                        '{"entries": [{"id": "a", "project": "p", "run": "r", "worst": 1, "cost": NaN}], "subscription": {}}'):
            with self.subTest(damaged=damaged):
                path.write_text(damaged, encoding="utf-8")
                with self.assertRaises(spending.SpendingError):
                    self.meter().reserve(0.0, 0.1, "x")
                self.assertEqual(path.read_text(encoding="utf-8"), damaged)
                for page in ("/settings", f"/p/{self.project}/new"):
                    self.assertIn("no se puede leer el registro de lo gastado", self.page(page))

    def test_a_run_that_passes_the_end_of_a_month_counts_where_it_began(self):
        with mock.patch.object(gemini, "today", return_value=datetime.date(2026, 11, 30)):
            meter = self.meter()
        with mock.patch.object(gemini, "today", return_value=datetime.date(2026, 12, 1)):
            meter.reserve(0.0, 0.2, "x")
        self.assertEqual(spending.month(self.data, "2026-11")[self.project]["spent"], 0.2)
        self.assertEqual(spending.month(self.data, "2026-12"), {})

    def test_the_first_record_starts_with_what_the_month_had_already_spent(self):
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for place, name, run in ((library.RESULTS_DIR, library.RUN_NAME, {"cost_usd": 0.3, "paid_before_usd": 0.1,
                                                                           "finished_utc": now}),
                                 (library.RESULTS_DIR, library.RUN_NAME, {"cost_usd": 5, "finished_utc": "2020-01-15T10:00:00Z"}),
                                 (library.RESULTS_DIR, library.RUN_NAME, {"cost_usd": "x", "finished_utc": 7}),
                                 (library.PROCESSING_DIR, jobs.KEPT_RECORD, {"paid_usd": 0.2, "failed_utc": now})):
            folder = self.data / self.project / place / f"run-{len(str(run))}"
            folder.mkdir(parents=True)
            (folder / name).write_text(json.dumps(run), encoding="utf-8")
        self.assertAlmostEqual(self.spent()["spent"], 0.6)
        self.meter().reserve(0.0, 0.1, "x")
        self.assertAlmostEqual(self.spent()["spent"], 0.7)
        self.assertEqual(self.spent()["paid"], 3)
        self.assertEqual(spending.month(self.data, "2020-01"), {})


# ── AC02: before a meeting starts ────────────────────────────────────────────

class BeforeTest(Processing):
    def script(self):
        return [lambda first, count: answer_for(first, count),
                test_summary.returning(test_summary.summary_text("es", "requirements"))]

    def ask(self, **fields):
        return self.api("/api/process", {
            "project": self.project, "title": "Reunión", "date": "2026-09-25", "format": "summary", "max_cost": 0.5,
            "transcript": self.upload("transcript", self.transcript),
            "recording": self.upload("recording", self.video)} | fields)

    def test_a_meeting_that_could_pass_a_months_cap_is_asked_and_nothing_is_sent(self):
        company.set_caps(self.data, spending.CAPS | {"project": 0.2, "month": 0.4})
        said = self.ask()
        self.assertEqual([(cap["cap"], cap["total"], cap["limit"]) for cap in said["over"]],
                         [("project", 0.5, 0.2), ("month", 0.5, 0.4)])
        self.assertEqual((self.fake.requests, self.app.runner.jobs), ([], {}))
        self.assertEqual(list((self.data / ".meetingtool-uploads").iterdir()), [])
        self.assertIn("over", self.ask(over_the_month={"project": 0.5}))  # the other cap was not shown
        self.assertIn("over", self.ask(over_the_month={"project": 0.5, "month": 0.45}))  # it was shown less
        self.assertIn("over", self.ask(over_the_month=True))
        job = self.wait(self.ask(over_the_month={"project": 0.5, "month": 0.5})["job"])
        self.assertEqual(job["state"], "done", job["error"])  # and does not ask again within what was allowed
        self.assertAlmostEqual(spending.month(self.data)[self.project]["spent"], job["spent_usd"], places=4)

    def test_within_the_caps_it_starts_and_the_month_says_what_it_cost(self):
        job = self.wait(self.ask()["job"])
        self.assertEqual(job["state"], "done", job["error"])
        line = spending.month(self.data)[self.project]
        self.assertAlmostEqual(line["spent"], job["spent_usd"], places=4)
        self.assertEqual((line["paid"], line["subscription"], line["unknown"]), (1, 0, 0.0))
        shown = f"US${job['spent_usd']:.2f}".replace(".", ",")
        self.assertIn(f"este proyecto gastó <strong>{shown}</strong> de US$25,00", self.page(f"/p/{self.project}/new"))
        self.assertIn(f"<strong>{shown}</strong> de US$100,00", self.page("/settings"))


# ── AC03: during a run ───────────────────────────────────────────────────────

class DuringTest(Processing):
    def script(self):
        return [lambda first, count: answer_for(first, count),
                test_summary.returning("## Nada\n\nSin sus secciones."),
                test_summary.returning(test_summary.summary_text("es", "requirements"))]

    def cap_of_one_summary(self):
        """A cap in which the reading and one attempt at the summary fit, and a second does not."""
        real, worsts = spending.Meter.reserve, []

        def reserve(meter, spent, worst, what, why=""):
            worsts.append(spent + worst)
            return real(meter, spent, worst, what, why)

        with mock.patch.object(spending.Meter, "reserve", reserve):
            job = self.process(max_cost=2.0)
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(len(worsts), 3)
        self.assertLess(worsts[1], worsts[2])
        self.fake.requests.clear()
        self.fake.script[:] = self.script()
        return (worsts[1] + worsts[2]) / 2

    def test_a_second_attempt_that_does_not_fit_asks_saying_why_and_goes_on_only_if_allowed(self):
        job = self.process(max_cost=self.cap_of_one_summary())
        self.assertEqual((job["state"], job["pause"]["kind"]), ("paused", "cap"), job["error"])
        self.assertEqual(self.states(job)[2], ("summary", "paused"))
        self.assertTrue(job["pause"]["error"])
        over = job["pause"]["over"][0]
        self.assertEqual(over["cap"], "meeting")
        self.assertGreater(over["total"], over["limit"])
        self.assertEqual(len(self.summary_requests()), 1)
        for wrong in ("again", "key", "", None):
            self.api("/api/job/decide", {"job": job["id"], "choice": wrong}, expect=400)
        self.api("/api/job/decide", {"job": job["id"], "choice": "allow"})
        job = self.wait(job["id"])
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(len(self.summary_requests()), 2)
        summary = job["stages"][2]
        self.assertEqual((summary["attempts"], summary["refused"], summary["images"]), (2, 1, 0))
        page = self.page(f"/p/{self.project}/m/{job['meeting']}")
        self.assertIn("2 (rechazados: 1)", page)
        self.assertIn("Autorizaste gastar hasta", page)

    def test_left_for_later_it_keeps_the_reading_and_the_cap_counts_what_was_paid(self):
        cap = self.cap_of_one_summary()
        job = self.process(max_cost=cap)
        self.api("/api/job/decide", {"job": job["id"], "choice": "stop"})
        job = self.wait(job["id"])
        self.assertIn("podía pasar un tope de gasto", job["error"])
        self.assertTrue(job["kept"])
        self.fake.requests.clear()
        self.fake.script[:] = [test_summary.returning(test_summary.summary_text("es", "requirements"))]
        again = self.process(max_cost=cap)  # the meeting's cap is not new because it is asked for again
        self.assertEqual((again["state"], again["pause"]["kind"]), ("paused", "cap"), again["error"])
        self.assertAlmostEqual(again["pause"]["over"][0]["spent"], job["spent_usd"], places=3)
        self.assertEqual(self.fake.requests, [])
        self.api("/api/job/decide", {"job": again["id"], "choice": "allow"})
        again = self.wait(again["id"])
        self.assertEqual(again["state"], "done", again["error"])
        self.assertIn("intentos anteriores de esta reunión costaron", self.page(f"/p/{self.project}/m/{again['meeting']}"))

    def test_closing_the_window_ends_the_wait(self):
        job = self.process(max_cost=0.01)
        self.assertEqual(job["state"], "paused")
        self.app.runner.close()
        self.assertIn("MeetingTool se cerró", self.wait(job["id"])["error"])
        self.assertEqual(self.fake.requests, [])

    def test_a_cap_lowered_while_it_runs_holds(self):
        first = self.fake.script[0]

        def lower(start, count):
            company.set_caps(self.data, spending.CAPS | {"month": 0})
            return first(start, count)

        self.fake.script[0] = lower
        job = self.process()
        self.assertEqual([cap["cap"] for cap in job["pause"]["over"]], ["month"])
        self.assertEqual(self.summary_requests(), [])

    def test_a_record_damaged_while_it_runs_stops_it_with_its_reading_kept(self):
        first = self.fake.script[0]

        def damage(start, count):
            (self.data / f"spending-{MONTH}.json").write_text("{", encoding="utf-8")
            return first(start, count)

        self.fake.script[0] = damage
        job = self.process()
        self.assertEqual(job["state"], "failed")
        self.assertIn("no se puede leer el registro de lo gastado", job["error"])
        self.assertEqual(self.summary_requests(), [])
        self.assertTrue(job["kept"])


class OptionalTest(unittest.TestCase):
    def test_reading_a_frame_again_is_given_up_and_never_asked_for(self):
        class Full:
            def room(self, spent):
                return spent

            def reserve(self, *args):
                raise AssertionError("it was asked for")

        counters = gemini.new_counters()
        counters["meter"] = Full()
        frame = mock.Mock()
        frame.name, frame.read_bytes = "frame_001_t00-00-01.jpg", lambda: b"x"
        readings = {frame.name: "[FRAME 1]\n- Same as frame 2"}
        with FakeGemini([]) as fake:
            found = gemini.reread_pointing(readings, gemini.model_url(fake.endpoint, gemini.MODEL), KEY, [frame], (),
                                           lambda s: None, counters, 5.0)
        self.assertEqual((found, fake.requests), (readings, []))


# ── AC04: what is not known is said ──────────────────────────────────────────

class UnknownTest(Processing):
    def script(self):
        return [no_usage, test_summary.returning(test_summary.summary_text("es", "requirements"))]

    def test_a_request_whose_cost_is_not_known_is_never_shown_as_nothing(self):
        job = self.process()
        self.assertEqual(job["state"], "done", job["error"])
        reading = job["stages"][1]
        self.assertEqual((reading["unanswered"], reading["images"]), (1, 3))
        self.assertGreater(reading["unknown_usd"], 0)
        self.assertEqual(reading["unknown_usd"], reading["cost_usd"])
        page = self.page(f"/p/{self.project}/m/{job['meeting']}")
        self.assertIn(">desconocido</td>", page)
        self.assertIn("1 (sin respuesta: 1)", page)
        self.assertIn("no se sabe si se cobraron", page)
        self.assertAlmostEqual(spending.month(self.data)[self.project]["unknown"], reading["unknown_usd"], places=3)
        self.assertIn("no se sabe si se cobraron", self.page("/settings"))


class SubscriptionTest(Paying):
    payment = "chatgpt"

    def test_a_meeting_done_with_chatgpt_is_counted_with_no_cost_and_no_cap_stops_it(self):
        company.set_caps(self.data, spending.CAPS | {"project": 0, "month": 0, "meeting": 0.01})
        self.codex.change(script=[{}])
        job = self.process(max_cost=0.01)
        self.assertEqual(job["state"], "done", job["error"])
        line = spending.month(self.data)[self.project]
        self.assertEqual((line["paid"], line["subscription"], line["spent"]), (0, 1, 0.0))
        self.assertEqual([stage["unanswered"] for stage in job["stages"]], [0, 0, 0, 0])

    def test_a_damaged_record_does_not_stop_what_is_not_paid(self):
        (self.data / f"spending-{MONTH}.json").write_text("{", encoding="utf-8")
        self.codex.change(script=[{}])
        self.assertEqual(self.process(max_cost=1.5)["state"], "done")


if __name__ == "__main__":
    unittest.main()
