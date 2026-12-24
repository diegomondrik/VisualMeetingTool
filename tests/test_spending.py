"""Tests for WI-3.0.0-4: the spending caps, the record of what a month spent, and the question before a cap is passed.
The meetings, the projects and the model's answers are invented here; no network, no key."""

import datetime
import json
import threading
import time
import unittest
from unittest import mock

from meetingtool import disk, spending
from meetingtool.app import company, jobs, library, pages
from meetingtool.projects import store
from meetingtool.reading import gemini
from meetingtool.summary import providers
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

    def test_a_kept_cap_that_is_not_an_amount_is_the_owners_and_the_others_stay(self):
        for kept, others in (("many", {}), ({"meeting": 1}, {"meeting": 1.0}), ({"month": 10 ** 400}, {}),
                             ({"meeting": 1, "reviews": 0.1, "project": "x", "month": 2},
                              {"meeting": 1.0, "reviews": 0.1, "month": 2.0})):
            (self.data / company.SETTINGS_NAME).write_text(json.dumps({"caps": kept}), encoding="utf-8")
            self.assertEqual(company.caps(self.data), spending.CAPS | others)
            self.assertIsNone(company.caps_problem(self.data))

    def test_settings_that_cannot_be_read_stop_what_pays_until_the_caps_are_saved(self):
        for damaged in ("{", "[]", '{"caps": '):
            (self.data / company.SETTINGS_NAME).write_text(damaged, encoding="utf-8")
            self.assertRaises(company.SettingsError, company.caps, self.data, paying=True)
            for path, other in (("/api/language", {"language": "en"}), ("/api/payment", {"payment": "keys"}),
                                ("/api/company", {"name": "Empresa"})):
                self.assertIn("topes de nuevo", str(self.api(path, other, expect=400)))
            self.assertRaises(company.SettingsError, company.caps, self.data, paying=True)
            self.assertIn("hasta que guardes los topes de nuevo", self.page("/settings"))
            self.api("/api/caps", {"meeting": "1", "reviews": "1", "project": "1", "month": "1"})
            self.assertEqual(company.caps(self.data, paying=True)["month"], 1.0)
            self.assertNotIn("hasta que guardes los topes de nuevo", self.page("/settings"))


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

    def test_what_an_allowed_request_did_not_use_is_not_for_the_next(self):
        meter = self.meter(0.5, allow=True, caps={"project": 0.5})
        meter.settle(meter.reserve(0.0, 0.9, "x"), 0.1)
        meter.reserve(0.1, 0.45, "x")
        self.assertEqual(self.asked, [["meeting", "project"]] * 2)

    def test_what_was_allowed_before_the_run_is_for_the_cap_that_was_shown(self):
        meter = self.meter(caps={"project": 0.0, "month": 0.0}, granted={"project": 1.0})
        self.assertRaises(Refused, meter.reserve, 0.0, 0.5, "x")
        self.assertEqual((self.asked, meter.room(0.0)), ([["month"]], 0.0))
        meter = self.meter(5.0, caps={"project": 0.0}, granted={"project": 0.5})
        self.assertEqual(meter.room(0.0), 0.5)
        self.assertRaises(Refused, meter.reserve, 0.0, 0.51, "x")  # and up to what was shown
        self.assertEqual(self.meter(5.0, caps={"month": 0.3}).room(0.1), 0.4)

    def test_if_more_was_spent_while_it_waited_it_asks_again(self):
        caps, asked = {"meeting": 1, "project": 0.1, "month": 9}, []

        def ask(over, worst, what, why):
            asked.append([(cap.cap, round(cap.total, 2)) for cap in over])
            if len(asked) == 1:
                self.meter(project=self.project).reserve(0.0, 0.2, "x")
        spending.Meter(self.data, self.project, "run", 1.0, lambda: caps, ask).reserve(0.0, 0.3, "x")
        self.assertEqual(asked, [[("project", 0.3)], [("project", 0.5)]])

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
                        '{"entries": [{"id": "a", "project": "p", "run": "r", "worst": 1, "cost": NaN}], "subscription": {}}',
                        '{"entries": [{"id": "a", "project": "p", "run": "r", "worst": 1' + "0" * 400
                        + ', "cost": null}], "subscription": {}}'):
            with self.subTest(damaged=damaged):
                path.write_text(damaged, encoding="utf-8")
                with self.assertRaises(spending.SpendingError):
                    self.meter().reserve(0.0, 0.1, "x")
                self.assertEqual(path.read_text(encoding="utf-8"), damaged)
                for page in ("/settings", f"/p/{self.project}/new"):
                    self.assertIn("no se puede leer el registro de lo gastado", self.page(page))

    def test_another_months_record_that_cannot_be_read_is_said_in_settings(self):
        (self.data / "spending-2025-01.json").write_text("{", encoding="utf-8")
        self.assertIn("spending-2025-01.json", self.page("/settings"))
        self.assertRaises(spending.SpendingError, jobs.already_used, self.data, "huella")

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
        for nothing in (True, {}, {"project": float("1e999"), "month": True}):
            self.assertIn("over", self.ask(over_the_month=nothing))
        meters, real = [], spending.Meter
        with mock.patch.object(spending, "Meter", side_effect=lambda *a, **k: meters.append(real(*a, **k)) or meters[-1]):
            job = self.wait(self.ask(over_the_month={"project": 0.5, "month": 0.5})["job"])
        self.assertEqual(meters[0].granted, {"project": 0.5, "month": 0.5})  # up to what was shown, and no more
        self.assertEqual(job["state"], "done", job["error"])  # and does not ask again within what was allowed
        self.assertAlmostEqual(spending.month(self.data)[self.project]["spent"], job["spent_usd"], places=4)

    def test_allowing_what_was_not_asked_allows_nothing(self):
        first = self.fake.script[0]

        def lower(start, count):
            company.set_caps(self.data, spending.CAPS | {"month": 0})
            return first(start, count)

        self.fake.script[0] = lower
        job = self.wait(self.ask(over_the_month={"month": 5})["job"])
        self.assertEqual((job["state"], [cap["cap"] for cap in job["pause"]["over"]]), ("paused", ["month"]))

    def test_with_settings_that_cannot_be_read_it_does_not_start(self):
        said = {"project": self.project, "title": "Reunión", "date": "2026-09-25", "format": "summary", "max_cost": 0.5,
                "transcript": self.upload("transcript", self.transcript),
                "recording": self.upload("recording", self.video)}
        (self.data / company.SETTINGS_NAME).write_text("{", encoding="utf-8")
        self.assertIn("no se pueden leer los ajustes", str(self.api("/api/process", said, expect=400)))
        self.assertEqual(self.fake.requests, [])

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
            self.api("/api/job/decide", {"job": job["id"], "choice": wrong, "question": job["pause"]["id"]}, expect=400)
        self.api("/api/job/decide", {"job": job["id"], "choice": "allow", "question": job["pause"]["id"]})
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
        self.api("/api/job/decide", {"job": job["id"], "choice": "stop", "question": job["pause"]["id"]})
        job = self.wait(job["id"])
        self.assertIn("podía pasar un tope de gasto", job["error"])
        self.assertTrue(job["kept"])
        self.fake.requests.clear()
        self.fake.script[:] = [test_summary.returning(test_summary.summary_text("es", "requirements"))]
        again = self.process(max_cost=cap)  # the meeting's cap is not new because it is asked for again
        self.assertEqual((again["state"], again["pause"]["kind"]), ("paused", "cap"), again["error"])
        self.assertAlmostEqual(again["pause"]["over"][0]["spent"], job["spent_usd"], places=3)
        self.assertEqual(self.fake.requests, [])
        self.api("/api/job/decide", {"job": again["id"], "choice": "allow", "question": again["pause"]["id"]})
        again = self.wait(again["id"])
        self.assertEqual(again["state"], "done", again["error"])
        self.assertIn("intentos anteriores de esta reunión costaron", self.page(f"/p/{self.project}/m/{again['meeting']}"))

    def test_attempts_that_kept_nothing_count_for_the_meeting_until_it_is_finished(self):
        self.fake.script[:] = [lambda first, count: answer_for(first, count - 1)] * 9  # refused: a block is missing
        spent, cap = 0.0, 0.035
        for attempt in range(2):
            job = self.process(max_cost=cap)
            self.assertEqual((job["state"], job["pause"]["kind"]), ("paused", "cap"), job["error"])
            now = job["pause"]["over"][0]["spent"]
            self.assertAlmostEqual(now, spent + job["spent_usd"], places=3)
            spent = now
            self.api("/api/job/decide", {"job": job["id"], "choice": "stop", "question": job["pause"]["id"]})
            self.assertIsNone(self.wait(job["id"])["kept"])
            self.assertEqual(len(self.fake.requests), 1)  # the second time it asks before sending anything
        self.assertGreater(spent, 0)
        self.assertEqual(spending.month(self.data)[self.project]["paid"], 1)  # several attempts, one meeting
        self.fake.script[:] = self.script()[:1] + self.script()[2:]
        job = self.process(max_cost=5)
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(spending.month(self.data)[self.project]["paid"], 1)
        self.fake.script[:] = self.script()[:1] + self.script()[2:]
        job = self.process(max_cost=5)  # finished: asked for again, it is another meeting
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(job["before_usd"], 0)
        self.assertNotIn("intentos anteriores de esta reunión costaron", self.page(f"/p/{self.project}/m/{job['meeting']}"))
        self.assertEqual(spending.month(self.data)[self.project]["paid"], 2)

    def test_a_request_cut_short_counts_for_the_meeting(self):
        meter = spending.Meter(self.data, self.project, "run", 5, lambda: spending.CAPS, None, meeting="huella")
        meter.settle(meter.reserve(0.0, 0.3, "x"), 0.1)
        meter.reserve(0.1, 0.3, "x")  # the process died here
        self.assertAlmostEqual(jobs.already_used(self.data, "huella"), 0.4)
        self.assertAlmostEqual(spending.used_by(self.data, "huella", unknown=True), 0.3)
        self.assertEqual(jobs.already_used(self.data, "otra"), 0.0)
        with mock.patch.object(spending, "this_month", return_value="2020-01"):
            old = spending.Meter(self.data, self.project, "run", 5, lambda: spending.CAPS, None, meeting="huella")
        old.reserve(0.0, 0.2, "x")
        self.assertAlmostEqual(jobs.already_used(self.data, "huella"), 0.6)  # attempts of any month
        # The process died after saving the meeting: the next start settles it.
        run = self.data / self.project / library.RESULTS_DIR / "run"
        run.mkdir(parents=True)
        (run / jobs.KEPT_RECORD).write_text('{"fingerprint": "huella"}', encoding="utf-8")
        with mock.patch.object(jobs, "_named_folders", return_value={"results/run"}):
            jobs.clear_leftovers(self.data)
        self.assertEqual(jobs.already_used(self.data, "huella"), 0.0)

    def test_the_wait_shows_what_was_paid_and_does_not_count_as_time(self):
        job = self.process(max_cost=self.cap_of_one_summary())
        paused, over = job["stages"][2], job["pause"]["over"][0]
        self.assertEqual((paused["attempts"], paused["refused"]), (1, 1))
        self.assertAlmostEqual(sum(stage["cost_usd"] for stage in job["stages"]), over["spent"], places=3)
        time.sleep(3)
        self.assertLess(self.wait(job["id"])["seconds"], job["seconds"] + 1)
        self.api("/api/job/decide", {"job": job["id"], "choice": "stop", "question": job["pause"]["id"]})
        ended = self.wait(job["id"])
        self.assertLess(ended["stages"][2]["seconds"], paused["seconds"] + 1)
        self.assertLess(ended["seconds"], job["seconds"] + 1.5)

    def test_what_is_not_known_of_an_earlier_attempt_is_still_said(self):
        self.fake.script[:] = [no_usage, test_summary.returning("nada"), test_summary.returning("nada")]
        failed = self.process(max_cost=5)
        self.assertEqual(failed["state"], "failed")
        self.assertIn("+ desconocido</td>", self.page(f"/p/{self.project}"))
        self.fake.script[:] = self.script()[2:]
        job = self.process(max_cost=5)
        self.assertEqual(job["state"], "done", job["error"])
        self.assertAlmostEqual(job["before_usd"], failed["spent_usd"], places=3)
        self.assertIn("De esos intentos, no se sabe si se cobraron hasta", self.page(f"/p/{self.project}/m/{job['meeting']}"))

    def test_the_question_before_a_run_counts_what_the_meeting_already_used(self):
        self.fake.script[:] = [self.fake.script[0], test_summary.returning("nada"), test_summary.returning("nada")]
        failed = self.process(max_cost=0.5)
        company.set_caps(self.data, spending.CAPS | {"month": 0.1})
        over = self.api("/api/process", {
            "project": self.project, "title": "Otra", "date": "2026-09-25", "format": "summary", "max_cost": 0.5,
            "transcript": self.upload("transcript", self.transcript),
            "recording": self.upload("recording", self.video)})["over"][0]
        self.assertAlmostEqual(over["worst"], 0.5 - failed["spent_usd"], places=3)

    def test_an_answer_to_an_earlier_question_allows_nothing(self):
        job = self.process(max_cost=0.001)
        first = {"job": job["id"], "choice": "allow", "question": job["pause"]["id"]}
        self.api("/api/job/decide", {"job": job["id"], "choice": "allow"}, expect=400)
        self.api("/api/job/decide", first)
        job = self.wait(job["id"])
        self.assertEqual((job["state"], self.states(job)[2]), ("paused", ("summary", "paused")))
        self.api("/api/job/decide", first, expect=400)
        self.assertEqual(self.summary_requests(), [])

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

class OddAnswerTest(unittest.TestCase):
    def test_the_other_providers_say_when_their_tokens_are_not_known(self):
        for shape in (providers._from_openai, providers._from_anthropic):
            for usage in ({"input_tokens": 5}, {"input_tokens": 5, "output_tokens": None},
                          {"input_tokens": 5, "output_tokens": "7"}):
                self.assertIsNone(gemini._tokens(shape({"usage": usage})["usageMetadata"]))
            known = shape({"usage": {"input_tokens": 5, "output_tokens": 7}})["usageMetadata"]
            self.assertEqual(gemini._tokens(known), [5, 7, 0])

    def test_tokens_that_make_no_sense_and_a_gateway_that_gave_up_cost_the_most_they_could(self):
        class Meter:
            settled = []

            def reserve(self, *args):
                return "id"

            def settle(self, identifier, cost):
                self.settled.append(cost)

        odd = [(200, {"usageMetadata": {"promptTokenCount": tokens}}, "") for tokens in
               (float("nan"), float("inf"), -5, "3", True, 10 ** 400)] + [(504, None, "gave up"), (502, None, "bad")]
        for answer in odd:
            with self.subTest(answer=str(answer)[:80]):
                counters = gemini.new_counters()
                counters["meter"] = Meter()
                with mock.patch.object(gemini, "post_generate", return_value=answer):
                    try:
                        gemini.call_checked("u", KEY, {"contents": []}, lambda found: found, 0.25, "x", (), None,
                                            counters, 1.0)
                    except gemini.ReadingError:
                        pass
                self.assertEqual((counters["spent"], counters["unknown"], counters["unanswered"]), (0.25, 0.25, 1))
        self.assertEqual(Meter.settled, [])
        with mock.patch.object(gemini, "post_generate", return_value=(400, None, "bad request")):
            self.assertRaises(gemini.ReadingError, gemini.call_checked, "u", KEY, {"contents": []}, None, 0.25, "x", (),
                              None, counters, 1.0)
        self.assertEqual(Meter.settled, [0.0])  # refused by the service: nothing was billed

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


class SmallCostTest(Recording):
    def test_a_cost_under_half_a_cent_is_seen_in_the_projects_page(self):
        folder = self.data / self.project / library.PROCESSING_DIR / "una-reunion"
        (folder / gemini.KEPT_DIR).mkdir(parents=True)
        (folder / gemini.KEPT_DIR / "a.json").write_text('{"cost_usd": 0.0039}', encoding="utf-8")
        (folder / jobs.KEPT_RECORD).write_text('{"title": "x", "paid_usd": 0.0039}', encoding="utf-8")
        self.assertIn("<td>&lt;US$0,01</td>", self.page(f"/p/{self.project}"))
        run = {"cost_usd": 0.0039}
        self.assertIn("&lt;US$0,01", pages._result_cells(pages.View("es"), {"format": "summary", "run": run}))
        run |= {"unknown_usd": 0.0039}
        self.assertIn("desconocido", pages._result_cells(pages.View("es"), {"format": "summary", "run": run}))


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
