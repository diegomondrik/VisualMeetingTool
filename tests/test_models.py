"""WI-3.0.0-5: the list of models, bringing a newer one, choosing one for
each task, and a run paid with one Anthropic key alone."""

import base64
import copy
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from meetingtool import models
from meetingtool.app import company, jobs
from meetingtool.reading import gemini
from meetingtool.summary import providers
from tests import test_qa, test_summary
from tests.test_app import Processing, Running
from tests.test_proveedores import FakeProvider, anthropic_answer
from tests.test_reading import answer_for

OWN = json.loads(models.BUILT_IN.read_text(encoding="utf-8"))
SONNET = "claude-sonnet-5-6"
NEXT = OWN["revision"] + 1


def with_claude(revision=NEXT):
    """The list with what lets one Anthropic key do everything."""
    data = copy.deepcopy(OWN) | {"revision": revision}
    sonnet = next(item for item in data["models"] if item["id"] == SONNET)
    sonnet["tasks"] = {task: {"key": "tested"} for task in models.TASKS}
    data["recommended"]["claude"] = dict.fromkeys(models.TASKS, SONNET)
    return data


def with_new_summary(revision=NEXT):
    """The list with a new recommended model for the summary."""
    data = copy.deepcopy(OWN) | {"revision": revision}
    data["models"].append({"id": "gpt-7-sol", "label": "GPT-7 Sol", "provider": "openai",
                           "prices": [["2000-01-01", 1.0, 5.0]],
                           "tasks": {"summary": {"key": "tested", "chatgpt": "tested"}}})
    for way in ("keys", "combined", "chatgpt"):
        data["recommended"][way]["summary"] = "gpt-7-sol"
    return data


def without(model_id, revision=NEXT, successors=None):
    """The list with one model taken out of the summary, and whole if it did nothing else."""
    data = copy.deepcopy(OWN) | {"revision": revision, "successors": successors or {}}
    next(item for item in data["models"] if item["id"] == model_id)["tasks"].pop("summary")
    next(item for item in data["models"] if item["id"] == model_id)["tasks"].pop("review", None)
    data["models"] = [item for item in data["models"] if item["tasks"]]
    return data


def published(data, **listings):
    """A fetcher that answers the published list and the providers' ones."""
    asked = []

    def fetcher(url, headers, limit):
        asked.append((url, headers))
        if url == models.SOURCE:
            return json.dumps(data).encode("utf-8")
        name = next(name for name, (address, _) in models.LISTINGS.items() if address == url)
        if listings.get(name) is None:
            raise models.CatalogError("models.not_fetched")
        rows = listings[name]
        return json.dumps({"models": [{"name": f"models/{row}"} for row in rows]} if name == "gemini"
                          else {"data": [{"id": row} for row in rows]}).encode("utf-8")

    fetcher.asked = asked
    return fetcher


class CheckTest(unittest.TestCase):
    def test_the_list_of_this_version_is_right_and_every_task_has_a_model(self):
        catalog = models.built_in()
        self.assertEqual(set(catalog.ways()) - {"claude"}, {"combined", "keys", "chatgpt"})
        for way in catalog.ways():
            for task in models.TASKS:
                self.assertIn(catalog.recommended[way][task], catalog.options(way, task))
                self.assertTrue(catalog.tested(way, task, catalog.recommended[way][task]), (way, task))

    def test_the_prices_of_google_are_the_ones_the_reading_is_counted_at(self):
        self.assertEqual(models.built_in().models[gemini.MODEL].prices, gemini.PRICES)

    def test_what_is_wrong_is_refused(self):
        def change(path, value):
            data = copy.deepcopy(OWN)
            at = data
            for step in path[:-1]:
                at = at[step]
            at[path[-1]] = value
            return data

        wrong = [
            [], None, change(["schema"], 2), change(["revision"], True), change(["revision"], 0),
            change(["models"], []), change(["models", 0, "id"], "../x"), change(["models", 0, "id"], "a\nb"),
            change(["models", 0, "id"], OWN["models"][1]["id"]), change(["models", 0, "label"], "a\u202eb"),
            change(["models", 0, "label"], "x" * 61), change(["models", 0, "provider"], "other"),
            change(["models", 0, "prices"], []), change(["models", 0, "prices"], [["2000-01-01", 0, 10]]),
            change(["models", 0, "prices"], [["2000-01-01", True, 10]]),
            change(["models", 0, "prices"], [["2000-01-01", -2, 10]]),
            change(["models", 0, "prices"], [["2000-01-01", float("nan"), 10]]),
            change(["models", 0, "prices"], [["2000-01-01", 2, float("inf")]]),
            change(["models", 0, "prices"], [["yesterday", 2, 10]]),
            change(["models", 0, "prices"], [["2027-01-01", 2, 10], ["2000-01-01", 2, 10]]),
            change(["models", 0, "tasks"], {"summary": {"key": "maybe"}}),
            change(["models", 0, "tasks"], {"reading": {"key": "tested"}}),  # OpenAI's key only writes the summary
            change(["models", 2, "tasks"], {"summary": {"chatgpt": "tested"}}),
            change(["recommended", "keys", "summary"], "gpt-9"),
            change(["recommended", "combined", "summary"], SONNET),
            change(["recommended", "claude"], dict.fromkeys(models.TASKS, SONNET)),
            change(["models", 0, "provider"], "gemini"),
            change(["successors"], {"claude-old": "gpt-9"}), change(["successors"], {"claude-old": []}),
            change(["successors"], {"claude-old": "gpt-6.1-sol"}), change(["reviewed"], {"openai": [6, 3]}),
        ]
        for data in wrong:
            with self.subTest(data=str(data)[:80]), self.assertRaises(models.CatalogError):
                models.check(data)
        for raw in (b"\xff", b"{", b"[" * 100000, b" " * (models.LIMIT + 1)):
            with self.subTest(raw=raw[:5]), self.assertRaises(models.CatalogError):
                models.parse(raw)

    def test_a_price_that_starts_later_than_today_still_costs(self):
        """No day falls outside the prices: before the first one, it holds too."""
        data = copy.deepcopy(OWN)
        data["models"][0]["prices"] = [["2090-01-01", 2, 10]]
        prices = models.check(data).models["gpt-6.1-sol"].prices
        self.assertEqual(gemini.price_on(prices), (2.0, 10.0))

    def test_a_kept_list_is_used_only_if_it_is_right_and_newer(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / models.FETCHED_NAME
            self.assertEqual(models.load(folder).revision, OWN["revision"])
            for text in ("{", json.dumps(with_new_summary(revision=OWN["revision"]) | {"updated": "2099-01-01"})):
                path.write_text(text, encoding="utf-8")
                self.assertEqual(models.load(folder), models.built_in())
            path.write_text(json.dumps(with_new_summary(OWN["revision"] + 1)), encoding="utf-8")
            self.assertIn("gpt-7-sol", models.load(folder).models)


class UnreviewedTest(unittest.TestCase):
    def test_only_general_models_later_than_the_reviewed_ones(self):
        catalog = models.built_in()
        offered = {"openai": ["gpt-6.2-astra", "gpt-6.3-astra", "gpt-6.4-sol", "gpt-7-luna", "gpt-7-luna-healthcare",
                              "text-embedding-9", "gpt-6.4-sol", "GPT-8"],
                   "anthropic": ["claude-opus-5-6", "claude-opus-5-7", "claude-sonnet-6", "claude-opus-4-20250514"],
                   "gemini": ["gemini-3.8-flash", "gemini-3.9-flash", "gemini-4-pro", "gemini-3.9-flash-tts",
                              "gemini-flash-latest"]}
        found = {name: models.unreviewed(catalog, name, "k", published(OWN, **offered)) for name in offered}
        self.assertEqual(found, {"openai": ["gpt-6.4-sol", "gpt-7-luna"],
                                 "anthropic": ["claude-opus-5-7", "claude-sonnet-6"],
                                 "gemini": ["gemini-3.9-flash", "gemini-4-pro"]})

    def test_an_answer_that_is_not_a_list_is_a_provider_that_did_not_answer(self):
        for raw in (b"{", b"[]", b'{"data": 3}', b'{"data": [1]}', b"null"):
            with self.subTest(raw=raw), self.assertRaises(models.CatalogError):
                models.unreviewed(models.built_in(), "openai", "k", lambda *_: raw)

    def test_no_redirect_is_followed(self):
        """The key would go along to wherever it sends."""
        self.assertIsNone(models._NoRedirect().redirect_request(None, None, 302, "", {}, "https://elsewhere"))
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=urllib.error.HTTPError("u", 302, "", {}, None)):
            with self.assertRaises(models.CatalogError):
                models.get("https://example.com", {}, 10)


class FindTest(Running):
    model = None

    def setUp(self):
        super().setUp()
        self.addCleanup(lambda: providers.use(models.built_in()))

    def find(self, data, **listings):
        self.app.fetch_models = published(data, **listings)
        return self.api("/api/models/find", {})

    def settings_text(self):
        return self.page("/settings")

    def test_a_newer_list_is_brought_and_no_model_changes_until_one_is_chosen(self):
        self.find(with_new_summary(), gemini=[])
        self.assertEqual(company.summary_model(self.data), "gpt-6.1-sol")
        text = self.settings_text()
        self.assertIn("Ya se pueden usar (1)", text)
        self.assertIn('value="gpt-6.1-sol" selected', text)
        self.assertIn("Recomendado: GPT-7 Sol", text)
        self.api("/api/models", {"summary": "gpt-7-sol"})
        self.assertEqual(company.summary_model(self.data), "gpt-7-sol")
        self.assertNotIn("Ya se pueden usar", self.settings_text())
        self.assertIn("gpt-7-sol", models.load(self.data).models)  # and it is there the next time it opens

    def test_what_was_brought_is_still_shown_when_the_search_is_repeated(self):
        self.find(with_new_summary(), gemini=[])
        self.find(with_new_summary(), gemini=[])
        self.assertIn("Ya se pueden usar (1)", self.settings_text())

    def test_what_an_earlier_list_brought_is_still_shown_after_another(self):
        self.find(with_new_summary(), gemini=[])
        self.find(with_new_summary(3), gemini=[])
        self.assertIn("Ya se pueden usar (1)", self.settings_text())

    def test_what_is_chosen_while_it_searches_stays(self):
        for data in (OWN, with_new_summary()):
            company.set_models(self.data, {"summary": "gpt-6.1-sol"})
            fetcher = published(data, gemini=[])

            def slow(url, *rest):
                company.set_models(self.data, {"summary": "claude-opus-5-6"})
                return fetcher(url, *rest)

            company.find_models(self.data, self.app.read_key, slow)
            self.assertEqual(company.summary_model(self.data), "claude-opus-5-6")

    def test_a_model_taken_out_of_the_list_is_said_with_the_one_in_its_place(self):
        for number, (old, label, successors, new) in enumerate((
                ("gpt-6.2-sol", "GPT-6.2 Sol", {}, "gpt-6.1-sol"),
                ("claude-opus-5-6", "Claude Opus 5.6", {"claude-opus-5-6": SONNET}, SONNET))):
            with self.subTest(old=old):
                providers.use(models.built_in())
                company.set_models(self.data, {"summary": old})
                self.find(without(old, NEXT + number, successors), gemini=[])
                self.assertEqual(company.summary_model(self.data), new)
                said = f"{label} se retiró de la lista. Ahora se usa {providers.MODELS[new].label}."
                self.assertIn(said, self.settings_text())
                self.find(without(old, NEXT + number, successors), gemini=[])
                self.assertIn(said, self.settings_text())  # until another one is chosen
        self.api("/api/models", {"summary": "gpt-6.1-sol"})
        self.assertNotIn("se retiró", self.settings_text())

    def test_a_meeting_does_not_go_to_another_company_without_asking(self):
        company.set_models(self.data, {"summary": "claude-opus-5-6"})
        self.find(without("claude-opus-5-6"), gemini=[])
        with self.assertRaises(company.SettingsError):
            company.check_choices(self.data)
        self.assertIn("El modelo que elegiste (claude-opus-5-6) ya no está en la lista", self.settings_text())
        self.api("/api/models", {"summary": "gpt-6.1-sol"})
        company.check_choices(self.data)
        self.assertNotIn("ya no está en la lista", self.settings_text())

    def test_a_later_list_does_not_choose_for_the_person(self):
        company.set_models(self.data, {"summary": "claude-opus-5-6"})
        self.find(without("claude-opus-5-6"), gemini=[])
        third = with_new_summary(3)
        third["successors"] = {}
        third["models"] = [item for item in third["models"] if item["id"] != "claude-opus-5-6"]
        self.find(third, gemini=[])
        with self.assertRaises(company.SettingsError):
            company.check_choices(self.data)

    def test_the_choice_of_an_earlier_version_is_asked_again_too(self):
        (self.data / company.SETTINGS_NAME).write_text('{"summary_model": "claude-opus-5-6"}', encoding="utf-8")
        company.check_choices(self.data)
        providers.use(models.check(without("claude-opus-5-6")))  # as a new version's list would be
        with self.assertRaises(company.SettingsError):
            company.check_choices(self.data)

    def test_if_the_list_cannot_be_kept_nothing_changes(self):
        company.set_models(self.data, {"summary": "gpt-6.2-sol"})
        before = (self.data / company.SETTINGS_NAME).read_bytes()
        with mock.patch.object(models, "keep", side_effect=OSError("full")), self.assertRaises(OSError):
            company.find_models(self.data, self.app.read_key, published(without("gpt-6.2-sol"), gemini=[]))
        self.assertEqual((self.data / company.SETTINGS_NAME).read_bytes(), before)
        self.assertEqual(providers.CATALOG.revision, OWN["revision"])

    def test_if_the_settings_cannot_be_kept_the_list_goes_back(self):
        path = self.data / models.FETCHED_NAME
        for revision in (NEXT, NEXT + 1):  # without a list from before, and with one
            before = path.read_bytes() if path.exists() else None
            data = with_new_summary(revision)
            with mock.patch.object(company, "_write", side_effect=OSError("full")), self.assertRaises(OSError):
                company.find_models(self.data, self.app.read_key, published(data, gemini=[]))
            self.assertEqual(path.read_bytes() if path.exists() else None, before)
            self.find(data, gemini=[])

    def test_a_record_of_searches_edited_by_hand_does_not_stop_the_next_one(self):
        (self.data / company.SETTINGS_NAME).write_text(json.dumps(
            {"models_found": {"news": [{"way": []}, 3], "replaced": [{"way": [], "task": {}}]}}), encoding="utf-8")
        self.find(OWN, gemini=[])
        self.settings_text()

    def test_a_damaged_list_does_not_change_the_way_of_paying_in_silence(self):
        self.find(with_claude(), gemini=[])
        self.api("/api/payment", {"payment": "claude"})
        (self.data / models.FETCHED_NAME).write_text("{", encoding="utf-8")
        providers.use(models.load(self.data))
        if "claude" in providers.CATALOG.ways():
            self.skipTest("this version's list already offers it")
        with self.assertRaises(company.SettingsError):
            company.check_choices(self.data)
        self.assertIn("ya no está disponible", self.settings_text())
        self.api("/api/payment", {"payment": "keys"})
        company.check_choices(self.data)

    def test_a_price_that_would_turn_the_caps_off_is_refused(self):
        for price in (1e-9, 0.02):
            data = copy.deepcopy(OWN) | {"revision": NEXT}
            next(item for item in data["models"] if item["id"] == "gpt-6.1-sol")["prices"] = [["2000-01-01", price, price]]
            with self.subTest(price=price), self.assertRaises(models.CatalogError):
                models.fetch(models.built_in(), published(data))

    def test_a_price_of_today_is_not_taken_for_the_one_of_later(self):
        data = copy.deepcopy(OWN) | {"revision": NEXT}
        flash = next(item for item in data["models"] if item["id"] == gemini.MODEL)
        flash["prices"] = [["2000-01-01", *(price / 4 for price in flash["prices"][0][1:])]]
        self.assertGreater(len(next(item for item in OWN["models"] if item["id"] == gemini.MODEL)["prices"]), 1)
        with self.assertRaises(models.CatalogError):
            models.fetch(models.built_in(), published(data))

    def test_a_run_whose_model_left_the_list_does_not_start(self):
        request = {"payment": "keys", "format": "summary", "use": "conversation", "models": {"summary": "gpt-9"}}
        with self.assertRaises(jobs.JobError):
            self.app.runner.start(request)
        self.assertEqual(self.app.runner.jobs, {})

    def test_a_list_without_the_way_of_paying_in_use_is_refused(self):
        self.find(with_claude(), gemini=[])
        self.api("/api/payment", {"payment": "claude"})
        without = with_claude(NEXT + 1)
        del without["recommended"]["claude"]
        self.app.fetch_models = published(without, gemini=[])
        self.api("/api/models/find", {}, expect=400)
        self.assertEqual((company.payment(self.data), models.load(self.data).revision), ("claude", NEXT))

    def test_the_way_of_paying_with_claude_appears_when_the_list_allows_it(self):
        if "claude" in models.built_in().ways():
            self.skipTest("this version's list already offers it")
        self.assertNotIn("Solo Claude", self.settings_text())
        self.api("/api/payment", {"payment": "claude"}, expect=400)
        self.find(with_claude(), gemini=[])
        self.assertIn("Solo Claude", self.settings_text())
        self.api("/api/payment", {"payment": "claude"})
        self.assertEqual({task: company.task_model(self.data, task) for task in models.TASKS},
                         dict.fromkeys(models.TASKS, SONNET))

    def test_a_model_nobody_reviewed_is_named_and_cannot_be_chosen(self):
        self.find(OWN, gemini=["gemini-9-flash"])
        text = self.settings_text()
        self.assertIn("gemini-9-flash (Google)", text)
        self.assertNotIn('value="gemini-9-flash"', text)
        self.api("/api/models", {"summary": "gemini-9-flash"}, expect=400)

    def test_only_the_providers_with_a_key_are_asked_and_the_list_gets_none(self):
        self.find(OWN, gemini=[])
        asked = self.app.fetch_models.asked
        self.assertEqual([url for url, _ in asked], [models.SOURCE, models.LISTINGS["gemini"][0]])
        self.assertEqual(asked[0][1], {})
        self.assertIn("a: Google.", self.settings_text())

    def test_a_provider_that_does_not_answer_is_said(self):
        self.find(OWN)
        self.assertIn("No contestaron: Google", self.settings_text())

    def test_without_the_list_nothing_changes(self):
        def down(*_):
            raise models.CatalogError("models.not_fetched")

        self.app.fetch_models = down
        self.api("/api/models/find", {}, expect=400)
        self.assertIsNone(company.models_found(self.data))
        self.assertFalse((self.data / models.FETCHED_NAME).exists())

    def test_the_list_does_not_change_while_a_meeting_is_processed(self):
        self.app.runner.jobs["x"] = mock.Mock(state="running")
        self.app.fetch_models = published(with_new_summary(), gemini=[])
        with self.assertRaises(jobs.JobError):
            company.find_models(self.data, self.app.read_key, self.app.fetch_models, self.app.runner.idle)
        self.api("/api/models/find", {}, expect=400)
        self.assertNotIn("gpt-7-sol", providers.MODELS)
        self.assertFalse((self.data / models.FETCHED_NAME).exists())
        self.app.runner.jobs.clear()

    def test_settings_that_cannot_be_read_are_not_written_over(self):
        (self.data / company.SETTINGS_NAME).write_text("{", encoding="utf-8")
        self.app.fetch_models = published(with_new_summary(), gemini=[])
        self.api("/api/models/find", {}, expect=400)
        self.assertFalse((self.data / models.FETCHED_NAME).exists())
        self.assertEqual((self.data / company.SETTINGS_NAME).read_text(encoding="utf-8"), "{")


class ChooseTest(Running):
    model = None

    def test_each_way_of_paying_keeps_its_own_choice(self):
        self.api("/api/models", {"summary": "claude-opus-5-6", "reading": gemini.MODEL, "register": gemini.MODEL})
        self.api("/api/payment", {"payment": "chatgpt"})
        self.assertEqual(company.summary_model(self.data), "gpt-6.1-sol")
        self.api("/api/models", {"summary": "gpt-6.2-sol"})
        self.api("/api/payment", {"payment": "keys"})
        self.assertEqual(company.summary_model(self.data), "claude-opus-5-6")
        self.api("/api/models/recommended", {})
        self.assertEqual(company.summary_model(self.data), "gpt-6.1-sol")
        self.api("/api/payment", {"payment": "chatgpt"})
        self.assertEqual(company.summary_model(self.data), "gpt-6.2-sol")

    def test_the_choice_of_an_earlier_version_is_not_lost_from_another_way(self):
        (self.data / company.SETTINGS_NAME).write_text(json.dumps(
            {"summary_model": "claude-opus-5-6", "payment": "chatgpt"}), encoding="utf-8")
        self.api("/api/models/recommended", {})
        self.assertEqual(company.summary_model(self.data), "gpt-6.1-sol")
        self.api("/api/payment", {"payment": "combined"})
        company.check_choices(self.data)  # it never was that way's
        self.api("/api/payment", {"payment": "keys"})
        self.assertEqual(company.summary_model(self.data), "claude-opus-5-6")

    def test_a_model_that_cannot_do_the_task_is_refused_and_nothing_changes(self):
        for wrong in ({"reading": "gpt-6.1-sol"}, {"summary": "gpt-9"}, {"summary": 3}, {}, {"other": gemini.MODEL}):
            with self.subTest(wrong=wrong):
                self.api("/api/models", wrong, expect=400)
        self.assertFalse((self.data / company.SETTINGS_NAME).exists())

    def test_a_record_edited_by_hand_gives_the_recommended_ones(self):
        for kept in ([], {"keys": 3}, {"keys": {"summary": ["x"]}}, {"keys": {"summary": "gpt-9"}}):
            with self.subTest(kept=kept):
                (self.data / company.SETTINGS_NAME).write_text(json.dumps({"models": kept, "models_found": kept}),
                                                               encoding="utf-8")
                self.assertEqual(company.summary_model(self.data), "gpt-6.1-sol")
                self.assertIsNone(company.models_found(self.data)) if not isinstance(kept, dict) else self.page("/settings")


class OnlyClaude(Processing):
    """A meeting processed with one Anthropic key and no other."""
    model = key = None
    payment = "claude"
    chosen = {}

    def setUp(self):
        self.claude = FakeProvider("/v1/messages", self.answer).__enter__()
        self.addCleanup(self.claude.__exit__, None, None, None)
        super().setUp()
        self.addCleanup(lambda: providers.use(models.built_in()))
        providers.use(models.check(with_claude()))
        self.keys.save("anthropic-key", "VisualMeetingTool/anthropic")
        self.api("/api/payment", {"payment": self.payment})
        if self.chosen:
            self.api("/api/models", self.chosen)

    def summary_endpoints(self):
        return {"anthropic": self.claude.endpoint}

    def written(self):
        return test_summary.summary_text("es", "requirements")

    def answer(self, body):
        content = body["messages"][0]["content"]
        if isinstance(content, str):
            return anthropic_answer(self.written(), usage=(20000, 5000))
        images = sum(part["type"] == "image" for part in content)
        if images:
            text = answer_for(1, images)["candidates"][0]["content"]["parts"][0]["text"]
            return anthropic_answer(text, usage=(1200 * images, 300 * images))
        return anthropic_answer(self.written(), usage=(20000, 5000))


class ClaudeSummaryTest(OnlyClaude):
    def test_one_key_reads_the_frames_and_writes_the_summary_and_everything_is_counted(self):
        job = self.process(max_cost=1.5)
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(self.fake.requests, [])  # Google is never asked
        sent = self.claude.requests
        self.assertEqual({request["headers"]["x-api-key"] for request in sent}, {"anthropic-key"})
        self.assertEqual([request["body"]["model"] for request in sent], [SONNET] * 2)
        images = sum(part["type"] == "image" for part in sent[0]["body"]["messages"][0]["content"])
        reading = (1200 * images * 2 + 300 * images * 10) / 1e6
        self.assertAlmostEqual(job["spent_usd"], reading + (20000 * 2 + 5000 * 10) / 1e6, places=4)
        stage = {stage["name"]: stage for stage in job["stages"]}
        self.assertEqual((stage["reading"]["images"], stage["reading"]["subscription"]), (images, False))
        self.assertAlmostEqual(stage["reading"]["cost_usd"], reading, places=4)

    def test_the_reading_stops_at_the_cap_before_it_is_sent(self):
        job = self.process(max_cost=0.05)
        self.assertEqual((job["state"], job["pause"]["kind"], job["pause"]["stage"]),
                         ("paused", "cap", "Lectura de las imágenes"))
        self.assertEqual(self.claude.requests, [])
        self.api("/api/job/decide", {"job": job["id"], "choice": "stop", "question": job["pause"]["id"]})
        self.wait(job["id"])

    def test_an_error_of_anthropic_ends_the_run_and_does_not_go_to_another(self):
        self.claude.script = [400]
        job = self.process(max_cost=1.5)
        self.assertEqual((job["state"], self.fake.requests), ("failed", []))

    def test_without_its_key_nothing_is_sent(self):
        self.keys.delete("VisualMeetingTool/anthropic")
        answer = self.process(expect=400, max_cost=1.5)
        self.assertIn("no hay una clave de Anthropic guardada", answer["error"])
        self.assertEqual(self.claude.requests, [])


class ClaudeRegisterTest(OnlyClaude):
    transcript_blocks = test_qa.SPANISH

    def written(self):
        return json.dumps(test_qa.verbal())

    def test_the_register_is_written_with_the_same_key(self):
        job = self.process(with_recording=False, format="qa", max_cost=1.5)
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual((len(self.claude.requests), self.fake.requests), (1, []))
        self.assertAlmostEqual(job["spent_usd"], 0.09, places=4)


class MixedKeysTest(OnlyClaude):
    payment, key = "keys", "google-key"
    chosen = {"summary": SONNET, "reading": gemini.MODEL}

    def script(self):
        return [lambda first, count: answer_for(first, count)]

    def test_each_task_goes_to_its_company_with_its_key(self):
        job = self.process(max_cost=1.5)
        self.assertEqual(job["state"], "done", job["error"])
        self.assertTrue(self.fake.requests and all(request["images"] for request in self.fake.requests))
        self.assertTrue(all(r["headers"]["x-goog-api-key"] == "google-key" for r in self.fake.requests))
        self.assertEqual([request["headers"]["x-api-key"] for request in self.claude.requests], ["anthropic-key"])


class TranslationTest(unittest.TestCase):
    def test_the_frames_reach_anthropic_whole_and_in_their_order(self):
        with tempfile.TemporaryDirectory() as folder:
            frames = []
            for number in (1, 2):
                path = Path(folder) / f"frame_00{number}_t00-00-0{number}.jpg"
                path.write_bytes(b"jpeg %d" % number)
                frames.append(path)
            sent = providers.ANTHROPIC.from_gemini(SONNET, gemini._payload(frames, 1, 9000))
        self.assertEqual((sent["model"], sent["max_tokens"]), (SONNET, 9000))
        content = sent["messages"][0]["content"]
        self.assertEqual([part["type"] for part in content], ["text", "text", "image", "text", "image"])
        self.assertEqual(content[0]["text"], gemini.PROMPT)
        self.assertIn("[FRAME 2]", content[3]["text"])
        self.assertEqual(base64.b64decode(content[4]["source"]["data"]), b"jpeg 2")

    def test_what_an_earlier_version_kept_from_google_is_found(self):
        payload = {"contents": [{"parts": [{"text": "x"}]}]}
        before = gemini.fingerprint(gemini.model_url(gemini.ENDPOINT, gemini.MODEL), payload)
        self.assertEqual(gemini.fingerprint(providers.key_channel(gemini.MODEL, "k").url, payload), before)
        self.assertNotEqual(gemini.fingerprint(providers.key_channel(SONNET, "k").url, payload), before)

    def test_the_key_is_not_in_what_the_channel_says_of_itself(self):
        self.assertNotIn("SECRET", repr(providers.key_channel(SONNET, "SECRET")))

    def test_the_worst_case_of_the_reading_is_counted_at_the_price_of_its_model(self):
        channel = providers.key_channel(SONNET, "k")
        at_google = gemini.worst_attempt_cost(35, day=gemini.datetime.date(2026, 12, 24))
        at_claude = gemini.worst_attempt_cost(35, day=gemini.datetime.date(2026, 12, 24),
                                              prices=gemini.prices_of(channel))
        self.assertAlmostEqual(at_claude / at_google, 2.0 / 0.75, places=6)
