"""Tests for the project's memory (WI-3.0.0-7): the findings of a meeting,
what the person says of them, the contradictions and the requirements
document."""

import json
import re
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

import docx

from meetingtool import spending
from meetingtool.app import company, jobs, library, memory
from meetingtool.memory import MemoryFailure, finding, numbers, records, requirements
from meetingtool.projects import store
from meetingtool.report import document
from meetingtool.summary import qa, writer
from tests import test_summary
from tests.test_chatgpt import Paying
from tests.test_review import Reviewing, reply

TURNS = [(495, "Luis", "Arriba de quince mil lo tiene que aprobar Finanzas."),
         (1180, "Ana", "Necesitamos ver todas las semanas qué se rechazó."),
         (1192, "Luis", "Sí, eso va."),
         (1565, "Marta", "¿Y si se pudiera aprobar desde el teléfono?"),
         (1700, "Ana", "Pasemos a los depósitos, que son 3 en total.")]
REPORT = """## Reglas

- Las facturas de más de USD 15.000 necesitan aprobación de Finanzas. [frame_001_t00-08-15.jpg]
- Hay 3 depósitos en total.

## Próximos pasos

Nada."""
RULE = {"kind": "rule", "topic": "work", "text": "Las facturas de más de USD 15.000 necesitan aprobación de Finanzas.",
        "quote": "Arriba de quince mil lo tiene que aprobar Finanzas.", "minute": "0:08:15", "reply": "",
        "reply_minute": "", "frame": "frame_001_t00-08-15.jpg", "contradicts": []}
WEEKLY = {"kind": "requirement", "topic": "work", "text": "Un reporte semanal con las facturas rechazadas.",
          "quote": "Necesitamos ver todas las semanas qué se rechazó", "minute": "0:19:40", "reply": "Sí, eso va.",
          "reply_minute": "0:19:52", "frame": "", "contradicts": []}
PHONE = {"kind": "requirement", "topic": "work", "text": "Aprobar facturas desde el teléfono.",
         "quote": "¿Y si se pudiera aprobar desde el teléfono?", "minute": "0:26:05", "reply": "", "reply_minute": "",
         "frame": "", "contradicts": []}
AGAINST = {"known": "K1", "question": "¿Desde qué importe aprueba Finanzas?", "here": "USD 15.000", "there": "USD 10.000"}
KNOWN = {"id": "a" * 16, "kind": "rule", "text": "Las facturas de más de USD 10.000 necesitan aprobación de Finanzas."}
MEETING = {"id": "2026-11-24-relevamiento-3", "title": "Relevamiento 3", "date": "2026-11-24"}


def check(*items, known=(), final=True, report=REPORT, turns=TURNS):
    return finding.check_answer(test_summary.answer(json.dumps({"findings": list(items)})), turns, report, known, "es", final)


class NumbersTest(unittest.TestCase):
    def test_the_numbers_said_in_words_are_written_with_digits(self):
        for language, cases in {
            "es": {"arriba de quince mil": "arriba de 15000", "dos millones y medio": "2500000", "medio millón": "500000",
                   "ciento veinte mil quinientos": "120500", "treinta y cinco": "35", "un tema": "un tema",
                   "dos mil, tres mil": "2000, 3000", "veinte, treinta": "20, 30", "": "", "ciento uno": "101",
                   "dos coma cinco por ciento": "2.5 por ciento", "diez por ciento": "10 por ciento",
                   "enero de dos mil veintisiete": "enero de 2027", "el primero de marzo": "el 1 de marzo",
                   "a las ocho y media": "a las 8:30", "a las nueve menos cuarto": "a las 8:45", "a las 8.30": "a las 8:30",
                   "uno coma cinco millones": "1500000", "ten en cuenta": "ten en cuenta"},
            "en": {"fifteen thousand": "15000", "one hundred and twenty": "120", "two and a half million": "2500000",
                   "half a million": "500000", "March fifteenth": "March 15", "March twenty-first": "March 21",
                   "at eight thirty": "at 8:30", "twenty twenty-seven": "2027", "two point five": "2.5",
                   "once a week, no one": "once a week, no one"}}.items():
            for said, written in cases.items():
                self.assertEqual(numbers.digits(said, language), written)

    def test_any_character_is_read(self):
        import sys

        some = [chr(code) for code in range(sys.maxunicode + 1)
                if unicodedata.combining(chr(code)) or chr(code).isnumeric() or unicodedata.category(chr(code))[0] == "M"]
        self.assertGreater(len(some), 3000)
        for language in ("es", "en"):
            for shape in ("x{} {} mil", "a las {} {} million", "{}5 y medio"):
                numbers.digits(" ; ".join(shape.format(one, one) for one in some), language)

    def test_a_figure_holds_however_it_was_said(self):
        for said, written, language in (
                ("El presupuesto es de medio millón", "USD 500.000", "es"), ("un solo depósito", "Hay 1 depósito.", "es"),
                ("a las 20 horas", "A las 20:00", "es"), ("a las ocho y media", "A las 20:30", "es"),
                ("es del 2,5 %", "dos coma cinco por ciento", "es"), ("el quince de marzo", "El 15/03.", "es"),
                ("las de más de 10k", "Más de diez mil.", "es"), ("two million dollars", "USD 2,000,000", "en"),
                ("by March fifteenth", "By March 15.", "en"), ("dos años y medio", "2,5 años", "es"),
                ("una hora y media", "1,5 horas", "es"), ("a las seis de la tarde", "A las 18.", "es"),
                ("a las 18:00", "a las seis de la tarde", "es"), ("de ocho a cinco", "De 8:00 a 17:00.", "es"),
                ("from nine to five", "9:00 to 5:00", "en"), ("by twenty twenty-seven", "By 2027.", "en"),
                ("one and a half million", "USD 1.5 million", "en"), ("cero coma cinco", "0,5", "es"),
                ("son veinte\ny cinco más", "20 y 5", "es"), ("quince\nmil", "15.000", "es"), ("USD15.000", "quince mil", "es"),
                ("quince mil", "U$S15.000", "es"),
                ("costó ½ millón", "500.000", "es"), ("son 1½ millones", "1,5 millones", "es"),
                ("en 2026 ½ millón", "En 2026, 500.000.", "es")):
            self.assertEqual(numbers.Source(said).lacks(written, language), [], written)
        for language, spellings in (("es", ("quince mil", "15 mil", "15.000", "15000")), ("es", ("quince mil quinientos", "15 mil 500", "15.500")), ("es", ("dos mil", "2 mil", "2.000", "2000")),
                                    ("es", ("dos mil cincuenta", "2.050", "2050")), ("es", ("trescientos mil", "300 mil", "300.000")),
                                    ("es", ("un millón y medio", "1,5 millones", "1.500.000", "uno coma cinco millones")),
                                    ("en", ("fifteen thousand", "15 thousand", "15,000", "15k")),
                                    ("en", ("two million", "2 million", "2,000,000"))):
            for said in spellings:
                for written in spellings:
                    self.assertEqual(numbers.Source(f"son {said} total").lacks(f"son {written} total", language), [], (said, written))
        for said, written in (("medio millón", "USD 1.000.000"), ("arriba de 15 mil", "USD 1.000"), ("las 8", "las 20 facturas"),
                              ("queda en 8% y at 8%", "at 20%"), ("va a las 8 sucursales", "va a las 20 sucursales"), ("diez por ciento", "El 100 %"), ("quince mil", "noventa mil"), ("son 15.000", "USD99.000"), ("son 15.000", "U$S99.000"), ("son 15.000", "PYG99.000"),
                              ("el quince de marzo", "el dieciséis de marzo"), ("a las ocho y media", "a las nueve y media")):
            self.assertTrue(numbers.Source(said).lacks(written, "es"), written)


class CheckTest(unittest.TestCase):
    def test_who_and_when_come_from_the_transcript(self):
        found = check(RULE, WEEKLY, PHONE)
        rule, weekly, phone = found.findings
        self.assertEqual((rule["speaker"], rule["second"], rule["frame"], rule["reply"]),
                         ("Luis", 495, "frame_001_t00-08-15.jpg", None))
        self.assertEqual(weekly["reply"], {"quote": "Sí, eso va.", "second": 1192, "speaker": "Luis"})
        self.assertEqual((phone["reply"], phone["line"]), (None, ""))
        self.assertIn("15 000", rule["line"].replace("15000", "15 000"))
        self.assertEqual((rule["unquoted"], found.left_out), ([], 0))  # "quince mil" is 15.000

    def test_a_minute_that_is_wrong_is_put_right(self):
        self.assertEqual(check(RULE | {"minute": "0:59:00"}).findings[0]["second"], 495)

    def test_what_nobody_said_is_left_out_and_counted(self):
        for wrong in ({"quote": "Arriba de veinte mil lo aprueba Compras siempre"}, {"quote": "Finanzas"}, {"quote": ""},
                      {"text": "Las facturas de más de USD 99.000 necesitan aprobación."}, {"text": ""}, {"kind": "idea"},
                      {"text": "Se aprueba el 14/03/2027."}, {"text": "Ver www.otro.com/x para aprobar."}, {"text": 5},
                      {"text": "Lo muestra frame_001_t00-08-15.jpg."}, {"text": "x" * 600}, {"text": "Se corta a las 18:30."}):
            found = check(WEEKLY, RULE | wrong)
            self.assertEqual(([one["kind"] for one in found.findings], found.left_out), (["requirement"], 1), wrong)

    def test_the_words_shown_are_the_ones_said_and_not_the_copy(self):
        said = [(495, "Luis", "Eso, eh, las facturas grandes las tiene que aprobar siempre Finanzas, creo."),
                (900, "Ana", "El proyecto cuesta veinte mil en total.")]
        rule = RULE | {"text": "Las facturas grandes las aprueba Finanzas.", "frame": ""}
        for copied in ("las facturas grandes las tiene que aprobar Finanzas", "Las facturas grandes las debe que aprobar siempre Finanzas"):
            (found,) = check(rule | {"quote": copied}, turns=said).findings
            self.assertEqual(found["quote"], "las facturas grandes las tiene que aprobar siempre Finanzas")

    def test_a_copy_with_another_figure_or_the_opposite_is_not_what_was_said(self):
        said = [(495, "Luis", "Arriba de quince mil dólares lo tiene que aprobar siempre Finanzas."),
                (900, "Ana", "El proyecto cuesta veinte mil en total."),
                (950, "Luis", "Las facturas de los proveedores no necesitan aprobación de Finanzas.")]
        for wrong in ({"text": "Las de más de USD 20.000 las aprueba Finanzas.",
                       "quote": "Arriba de veinte mil dólares lo tiene que aprobar siempre Finanzas"},
                      {"text": "Las facturas de los proveedores necesitan aprobación.",
                       "quote": "Las facturas de los proveedores sí necesitan aprobación de Finanzas"}):
            with self.assertRaises(qa.QAError):
                check(RULE | wrong, turns=said)
        # a denial the copy left out is shown to the person
        (found,) = check(RULE | {"text": "Es de Finanzas.", "quote": "necesitan aprobación de Finanzas"}, turns=said).findings
        self.assertTrue(found["quote"].startswith("no necesitan"), found["quote"])
        with self.assertRaises(qa.QAError):  # unless it is in the middle of what was copied
            check(RULE | {"text": "Es de Finanzas.", "quote": "Las facturas de los proveedores necesitan aprobación de Finanzas"},
                  turns=said)
        # and a figure said, of something else, is told
        (found,) = check(RULE | {"text": "Las de más de veinte mil las aprueba Finanzas.",
                                 "quote": "Arriba de quince mil dólares lo tiene que aprobar"}, turns=said).findings
        self.assertEqual(found["unquoted"], ["20000"])

    def test_the_word_the_copy_changed_at_an_end_is_shown(self):
        said = [(5, "Ana", "¿Aprueba Compras? No. Fijate el total de la columna, que está por encima.")]
        (found,) = check(RULE | {"text": "El total está por debajo.", "frame": "",
                                 "quote": "Fijate el total de la columna, que está por debajo"}, turns=said).findings
        self.assertEqual(found["quote"], "Fijate el total de la columna, que está por encima.")

    def test_a_figure_in_words_that_nobody_said_is_left_out(self):
        with self.assertRaises(qa.QAError):
            check(RULE | {"text": "Las facturas de más de noventa mil dólares necesitan aprobación."})
        self.assertEqual(check(RULE | {"text": "Las de más de quince mil las aprueba Finanzas."}).findings[0]["unquoted"], [])

    def test_a_reply_cut_in_two_is_found_and_one_nobody_gave_is_told(self):
        said = [(1, "Ana", "Necesitamos ver todas las semanas"), (3, "Luis", "Ajá."), (4, "Ana", "qué se rechazó."),
                (5, "Luis", "Sí, eso"), (7, "Luis", "va.")]
        (found,) = check(WEEKLY, turns=said).findings
        self.assertEqual((found["quote"], found["reply"]["quote"], found["reply_unsure"]),
                         ("Necesitamos ver todas las semanas qué se rechazó.", "Sí, eso va.", False))
        (found,) = check(WEEKLY | {"reply": "De ninguna manera"}, turns=said).findings
        self.assertEqual((found["reply"], found["reply_unsure"]), (None, True))

    def test_what_is_already_there_counts_as_a_good_answer(self):
        found = check(RULE, WEEKLY | {"quote": "nadie dijo jamás esta frase"}, known=[("K1", KNOWN | {"text": RULE["text"]})])
        self.assertEqual((found.findings, found.left_out), ([], 1))

    def test_an_answer_that_is_mostly_wrong_is_asked_again_once(self):
        wrong = [RULE | {"text": f"Cuesta USD {number}."} for number in (777, 888)]
        with self.assertRaises(qa.QAError) as caught:
            check(WEEKLY, *wrong, final=False)
        self.assertIn("777", str(caught.exception))
        self.assertEqual(check(WEEKLY, *wrong).left_out, 2)
        with self.assertRaises(qa.QAError):
            check(*wrong)

    def test_nothing_to_remember_is_an_answer(self):
        self.assertEqual(check().findings, [])
        for wrong in ({"findings": "x"}, {}):
            with self.assertRaises(qa.QAError):
                finding.check_answer(test_summary.answer(json.dumps(wrong)), TURNS, REPORT, [], "es")

    def test_a_reply_nobody_gave_is_not_shown_as_one(self):
        for wrong in ("Sí, aprobado", "eso", "Necesitamos ver"):
            self.assertIsNone(check(WEEKLY | {"reply": wrong + " x"}).findings[0]["reply"])
        own = [(0, "Ana", "Quiero un reporte de rechazos."), (5, "Ana", "Sí, eso va.")]
        self.assertIsNone(check(WEEKLY | {"quote": "Quiero un reporte de rechazos"}, turns=own).findings[0]["reply"])

    def test_what_the_quote_does_not_say_is_told(self):
        self.assertEqual(check(PHONE | {"text": "Aprobar desde el teléfono en 3 depósitos."}).findings[0]["unquoted"], ["3"])

    def test_words_cut_into_two_turns_of_the_same_person(self):
        turns = [(10, "Ana", "Necesitamos ver todas las"), (14, "Ana", "semanas qué se rechazó"), (20, "Luis", "Sí")]
        self.assertEqual(check(WEEKLY, turns=turns).findings[0]["second"], 10)
        turns[1] = (14, "Luis", "semanas qué se rechazó")
        with self.assertRaises(qa.QAError):
            check(WEEKLY, turns=turns)

    def test_a_contradiction_names_both_data_as_they_are_written(self):
        found = check(RULE | {"contradicts": [AGAINST]}, known=[("K1", KNOWN)])
        ((item, other, question, here, there),) = found.conflicts
        self.assertEqual((other, here, there), (KNOWN["id"], "USD 15.000", "USD 10.000"))
        for wrong in ({"known": "K9"}, {"here": "USD 12.000"}, {"there": "USD 15.000"}, {"question": ""}, {"there": ""},
                      {"question": 3}, {"question": "x" * 300}):
            found = check(RULE | {"contradicts": [AGAINST | wrong]}, known=[("K1", KNOWN)])
            self.assertEqual((found.conflicts, found.left_out, len(found.findings)), ([], 1, 1), wrong)

    def test_what_the_project_already_says_is_not_repeated(self):
        self.assertEqual(check(RULE, known=[("K1", KNOWN | {"text": RULE["text"]})]).findings, [])
        self.assertEqual(len(check(RULE, RULE).findings), 1)

    def test_the_request_holds_text_only_and_the_material_after_the_rules(self):
        payload = finding.build_payload(MEETING, REPORT, TURNS, [("K1", KNOWN)], "es")
        (part,) = payload["contents"][0]["parts"]
        for said in ("K1 (rule): " + KNOWN["text"], "[8:15] Luis: Arriba", "in Spanish", "## Reglas"):
            self.assertIn(said, part["text"])
        self.assertGreater(finding.worst_cost("gemini-flash-latest", payload), 0)

    def test_the_oldest_ones_are_left_when_they_do_not_fit(self):
        many = records.Memory([{"id": f"{n:016x}", "kind": "fact", "text": "x" * 480, "state": "confirmed", "source": {"type": "person"}}
                               for n in range(200)], [], [], [])
        kept, out = finding.compared(many)
        self.assertEqual((len(kept) + out, kept[-1][1]["id"], kept[0][0]), (200, f"{199:016x}", "K1"))
        self.assertGreater(out, 0)

    def test_it_takes_no_time_whatever_it_is_given(self):
        import time

        begun = time.monotonic()
        turns = [(n, "Ana", "palabra " * 30) for n in range(4000)]
        with self.assertRaises(qa.QAError):
            check(*[RULE | {"quote": "palabra otra cosa que nadie dijo " * 5} for _ in range(40)], turns=turns)
        # a copy as long as an answer allows, of words that are there but never in that order
        with self.assertRaises(qa.QAError):
            check(*[RULE | {"quote": "a " * 300}, *[RULE | {"quote": "a " * 60}] * 9], turns=[(0, "Ana", "a b c " * 1500)])
        numbers.Source("1/1/20 " * 4000)
        numbers.digits("5" * 200_000, "es")
        self.assertLess(time.monotonic() - begun, 60)

    def test_the_question_of_a_contradiction_does_not_say_its_data(self):
        for question in ("¿Aprueba Finanzas desde USD 10.000 o desde USD 15.000?", "¿Desde quince mil, como dijo Luis?",
                         "¿Son USD 777.000?"):
            ((_, _, asked, _, _),) = check(RULE | {"contradicts": [AGAINST | {"question": question}]},
                                           known=[("K1", KNOWN)]).conflicts
            self.assertEqual(asked, "¿Cuál de los dos datos vale?")
        kept = "¿Cuál de las dos áreas define el límite?"
        self.assertEqual(check(RULE | {"contradicts": [AGAINST | {"question": kept}]}, known=[("K1", KNOWN)]).conflicts[0][2], kept)

    def test_a_name_that_cannot_be_written_is_cleaned(self):
        (found,) = check(RULE, turns=[(495, "Lu\x01is\u202e", TURNS[0][2])]).findings
        self.assertEqual(found["speaker"].replace(" ", ""), "Luis")


class Kept(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name) / "data"
        self.project = store.create_project(self.data, "Proyecto Demo", "Cliente")["id"]
        self.first = store.add_meeting(self.data, self.project, "Relevamiento 1", "2026-11-10", "requirements")
        self.other = store.add_meeting(self.data, self.project, "Relevamiento 3", "2026-11-24", "requirements")

    def read(self):
        return records.read(self.data, self.project)

    def path(self):
        return self.data / self.project / records.DIR / records.NAME

    def add(self, meeting, *items, conflicts=()):
        found = finding.Found([check(item).findings[0] | {} for item in items], [])
        for at, other, question, here, there in conflicts:
            found.conflicts.append((found.findings[at], other, question, here, there))
        records.add_search(self.data, self.project, meeting, found, label="IA", cost_usd=0.01, unknown_usd=0, subscription=False)
        return [one["id"] for one in self.read().findings[-len(items):]]

    def mark(self, identifier):
        """What a page would send back of a finding or a contradiction it shows now."""
        memory = self.read()
        row = memory.finding(identifier)
        return records.seen(row) if row else memory.seen(memory.conflict(identifier))

    def state(self, identifier):
        return self.read().states()[identifier]

    def say(self, identifier, state=None, text=None, by="Marta", **more):
        seen = records.seen(self.read().finding(identifier))
        records.change(self.data, self.project, identifier, seen, by, state=state, text=text, **more)

    def against(self, state="confirmed"):
        """Two rules that do not match, both said to be `state`."""
        ten = records.add(self.data, self.project, "rule", "confirmed", KNOWN["text"], "un correo", "Marta")
        (fifteen,) = self.add(self.other, RULE, conflicts=[(0, ten, AGAINST["question"], "USD 15.000", "USD 10.000")])
        if state:
            self.say(fifteen, state)
        return ten, fifteen, self.read().conflicts[0]["id"]

    def settle(self, conflict, outcome, why=""):
        records.settle(self.data, self.project, conflict, self.read().seen(self.read().conflict(conflict)), outcome, "Marta", why)


class RecordsTest(Kept):
    def test_nothing_counts_until_the_person_says_so(self):
        (rule,) = self.add(self.first, RULE)
        self.assertEqual(self.state(rule), "pending")
        self.assertNotIn("15.000", store.knowledge_context(self.data, self.project))
        self.say(rule, "confirmed")
        known = store.knowledge_context(self.data, self.project)
        self.assertIn("## Confirmed by the project\n\n- " + RULE["text"] + " (Luis, Relevamiento 1, 2026-11-10)", known)
        self.assertNotIn("15.000", writer.project_context(known))
        self.assertEqual([(row["by"], row["to"]) for row in self.read().finding(rule)["history"]], [("Marta", "confirmed")])
        self.say(rule, "discarded")
        self.assertNotIn("15.000", store.knowledge_context(self.data, self.project))

    def test_the_form_is_kept_whole_or_not_at_all(self):
        rule, weekly = self.add(self.first, RULE, WEEKLY)
        now, first = self.mark(weekly), self.mark(rule)
        for wrong in ((weekly, now, "open", None), (weekly, "0", "confirmed", None), (weekly, now, None, " "),
                      ("f" * 16, 0, "confirmed", None), (weekly, now, None, "x" * 501)):
            with self.assertRaises(MemoryFailure):
                records.review(self.data, self.project, self.first["id"], [(rule, first, "confirmed", None), wrong], "")
        self.assertEqual({self.state(rule), self.state(weekly)}, {"pending"})
        with self.assertRaises(MemoryFailure):  # of another meeting
            records.review(self.data, self.project, self.other["id"], [(rule, first, "confirmed", None)], "")
        self.assertEqual(records.review(self.data, self.project, self.first["id"], [(rule, first, "confirmed", "Otro texto.")], ""), 1)
        self.assertEqual((self.read().finding(rule)["text"], self.read().finding(rule)["first_text"]), ("Otro texto.", RULE["text"]))

    def test_an_old_page_does_not_write_over_a_newer_change(self):
        (rule,) = self.add(self.first, RULE)
        before = self.mark(rule)
        self.say(rule, "confirmed")
        with self.assertRaises(MemoryFailure):
            records.change(self.data, self.project, rule, before, "", state="discarded")
        self.assertEqual(self.state(rule), "confirmed")

    def test_a_contradiction_is_settled_and_undone(self):
        ten, fifteen, conflict = self.against()
        self.assertEqual((self.state(ten), self.state(fifteen)), ("conflict", "conflict"))
        self.assertNotIn("Confirmed by", store.knowledge_context(self.data, self.project))
        self.settle(conflict, fifteen, "Lo confirmó Luis por correo")
        self.assertEqual((self.state(ten), self.state(fifteen)), ("replaced", "confirmed"))
        known = store.knowledge_context(self.data, self.project)
        self.assertTrue("15.000" in known and "10.000" not in known)
        with self.assertRaises(MemoryFailure):
            self.say(ten, "discarded")
        with self.assertRaises(MemoryFailure):
            self.settle(conflict, ten)
        records.reopen(self.data, self.project, conflict, self.mark(conflict), "Marta")
        self.assertEqual((self.state(ten), self.state(fifteen)), ("conflict", "conflict"))
        self.settle(conflict, "both", "Una es para servicios")
        self.assertEqual((self.state(ten), self.state(fifteen)), ("confirmed", "confirmed"))
        records.reopen(self.data, self.project, conflict, self.mark(conflict), "")
        self.settle(conflict, "not")
        self.assertEqual(self.read().open_conflicts(), [])

    def test_a_contradiction_is_settled_on_what_the_page_showed(self):
        _, fifteen, conflict = self.against()
        before = self.mark(conflict)
        self.say(fifteen, text="Las facturas de más de USD 90.000 necesitan aprobación de Finanzas.")
        with self.assertRaises(MemoryFailure):
            records.settle(self.data, self.project, conflict, before, fifteen, "")

    def test_what_replaces_another_may_be_replaced(self):
        first, second, conflict = self.against()
        self.settle(conflict, second)
        (third,) = self.add(store.add_meeting(self.data, self.project, "Relevamiento 4", "2026-12-01", "requirements"),
                            RULE | {"text": "Las facturas de más de 15.000 van a Finanzas."},
                            conflicts=[(0, second, "¿Otra?", "15.000", "USD 15.000")])
        self.say(third, "confirmed")
        self.settle(self.read().conflicts[1]["id"], third)
        self.assertEqual((self.state(second), self.read().decided_by(second)["winner"]), ("replaced", third))

    def test_the_next_summary_reads_when_each_one_holds(self):
        _, _, conflict = self.against()
        self.settle(conflict, "both", "una es de servicios")
        lines = records.confirmed_lines(self.data, self.project)
        self.assertEqual([line.endswith("[una es de servicios]") for line in lines], [True, True])

    def test_a_question_added_by_hand_is_open(self):
        added = records.add(self.data, self.project, "question", "confirmed", "¿Quién paga el envío?", "", "")
        self.assertEqual(self.state(added), "open")

    def test_left_pending_it_stays_with_its_note(self):
        *_, conflict = self.against()
        self.settle(conflict, "open", "Preguntar a Finanzas")
        self.assertEqual([one["why"] for one in self.read().open_conflicts()], ["Preguntar a Finanzas"])

    def test_one_that_is_discarded_ends_the_contradiction(self):
        ten, fifteen, _ = self.against(state=None)
        self.assertEqual((self.state(ten), self.state(fifteen)), ("confirmed", "pending"))
        self.say(fifteen, "discarded")
        self.assertEqual((self.read().open_conflicts(), self.state(ten)), ([], "confirmed"))

    def test_a_datum_corrected_since_is_not_shown_as_it_was(self):
        ten, fifteen, _ = self.against()
        self.say(fifteen, text="Las facturas de más de USD 18.000 van a Finanzas.")
        side = self.read().conflicts[0]["sides"][1]
        self.assertEqual(records.value_of(side, self.read().finding(fifteen)), "Las facturas de más de USD 18.000 van a Finanzas.")

    def test_one_that_cannot_be_read_is_never_written_over(self):
        self.add(self.first, RULE)
        good = json.loads(self.path().read_text(encoding="utf-8"))
        for broken in ("{", "[]", "{}", json.dumps(good | {"schema_version": 9}),
                       json.dumps(good | {"findings": [good["findings"][0] | {"state": "x"}]}),
                       json.dumps(good | {"findings": [good["findings"][0] | {"second": "8"}]}),
                       json.dumps(good | {"findings": good["findings"] * 2}),
                       json.dumps(good | {"conflicts": [{"id": "b" * 16, "state": "open", "sides": []}]}),
                       json.dumps(good | {"searches": [good["searches"][0] | {"cost_usd": "x"}]}),
                       json.dumps(good | {"documents": [{"id": "\"><b>", "utc": "", "name": "", "count": 1}]}),
                       '{"findings": ' + "[" * 100_000):
            self.path().write_text(broken, encoding="utf-8")
            with self.assertRaises(MemoryFailure):
                records.add(self.data, self.project, "fact", "confirmed", "Hay 3 depósitos.", "", "")
            self.assertEqual(self.path().read_text(encoding="utf-8"), broken)
            store.rebuild_knowledge(self.data, self.project)  # and does not stop a meeting

    def test_a_write_that_fails_leaves_what_there_was(self):
        (rule,) = self.add(self.first, RULE)
        before = self.path().read_bytes()
        with mock.patch("meetingtool.disk.replace", side_effect=OSError("full")), self.assertRaises(OSError):
            self.say(rule, "confirmed")
        self.assertEqual(self.path().read_bytes(), before)

    def test_adding_by_hand(self):
        for kind, state, text in (("x", "confirmed", "a"), ("fact", "pending", "a"), ("fact", "confirmed", " . "),
                                  ("requirement", "open", "a"), ("fact", None, "a"), ("fact", "confirmed", None)):
            with self.assertRaises(MemoryFailure):
                records.add(self.data, self.project, kind, state, text, "", "")
        records.add(self.data, self.project, "fact", "confirmed", "Hay  3\ndepósitos.\u202e", "Un correo", "Marta")
        self.assertEqual(self.read().findings[0]["text"], "Hay 3 depósitos.")
        with self.assertRaises(MemoryFailure):
            records.add(self.data, self.project, "fact", "proposed", "hay 3 depósitos", "", "")

    def test_a_meeting_is_searched_once(self):
        self.add(self.first, RULE)
        with self.assertRaises(MemoryFailure):
            self.add(self.first, WEEKLY)

    def test_the_class_of_a_meeting(self):
        for record, wanted in (({"meeting_type": "presale"}, "commercial"), ({}, "consulting"), ({"meeting_type": "status"}, "consulting"),
                               ({"meeting_type": "presale", "meeting_class": "consulting"}, "consulting"),
                               ({"meeting_class": "x", "meeting_type": "negotiation"}, "commercial")):
            self.assertEqual(records.class_of(record), wanted)


class TopicTest(Kept):
    """What is of the deal with the client is kept apart from what is of the work."""
    PRICE = RULE | {"text": "El descuento máximo es de 15.000.", "topic": "commercial"}

    def sale(self, **more):
        return store.add_meeting(self.data, self.project, "Negociación Acme", "2026-11-03", "negotiation",
                                 summary="Quieren empezar en marzo. El margen es del 40 %.", key_points=["Pagan a 90 días."], **more)

    def reads(self, meeting_type="requirements", meeting_class=""):
        return store.knowledge_for(self.data, self.project, meeting_type, meeting_class)

    def test_a_consulting_report_reads_nothing_commercial(self):
        store.set_context(self.data, self.project, "Contexto del proyecto.")
        store.add_meeting(self.data, self.project, "Relevamiento 9", "2026-11-20", "requirements", summary="Hay 3 depósitos.")
        for identifier in self.add(self.sale(), self.PRICE, WEEKLY):
            self.say(identifier, "confirmed")
        said = self.reads()
        for kept in ("Contexto del proyecto.", "Hay 3 depósitos.", WEEKLY["text"] + " (Ana, 2026-11-03)"):
            self.assertIn(kept, said)
        for private in ("40 %", "90 días", "descuento", "Negociación", "Acme"):
            self.assertNotIn(private, said)
        self.assertEqual(writer.project_context(said), writer.project_context(self.reads("presale")))
        for everything in (self.reads("presale"), self.reads("requirements", "commercial")):
            for one in ("40 %", "90 días", "descuento", "Negociación Acme", WEEKLY["text"]):
                self.assertIn(one, everything)
        self.assertNotIn("40 %", self.reads("presale", "consulting"))
        self.assertNotIn("40 %", self.reads(None))

    def test_a_price_said_in_a_consulting_meeting_stays_in_it(self):
        store.add_meeting(
            self.data, self.project, "Relevamiento 9", "2026-11-20", "requirements",
            summary="Hay 3 depósitos. El rate se cerró en 90. Si firman antes, baja a 80. Falta el manual.\n\nSe vende en cuarenta mil.",
            key_points=["El proyecto cuesta 40.000.", "Exportar a SAP."])
        store.add_meeting(self.data, self.project, "Precio final 777", "2026-11-21", "requirements", summary="El precio es 5.")
        said = self.reads()
        for kept in ("Hay 3 depósitos. Falta el manual.", "- Exportar a SAP.", "Relevamiento 9", "(what it said is kept apart)"):
            self.assertIn(kept, said)
        for private in ("rate", "90", "80", "cuarenta", "40.000", "777", "precio"):
            self.assertNotIn(private, said)
        for one in ("El rate se cerró en 90.", "Precio final 777", "El proyecto cuesta 40.000."):
            self.assertIn(one, self.reads("presale"))
            self.assertIn(one, store.knowledge_context(self.data, self.project))
        kept = next(one for one in store.list_meetings(self.data, self.project) if one["title"] == "Relevamiento 9")
        self.assertIn("El rate se cerró en 90.", kept["summary"])  # the meeting's own is not touched

    def test_what_is_taken_out_of_a_summary(self):
        for said, left in (("Se acordó el alcance.", "Se acordó el alcance."), ("Son 40k. Sigue el lunes.", "Sigue el lunes."),
                           ("Rates acordados:\n- Senior: 90\n- Semi: 70\n- Exportar a SAP\n- 3 áreas", "- Exportar a SAP\n- 3 áreas"),
                           ("| Rol | Rate |\n|---|---|\n| Senior | 90 |\n\nSon 3 áreas.", "Son 3 áreas."),
                           ("Senior 90; semi 70; esos son los rates finales.", ""), ("Son 40.000 aprox. de costo.", ""), ("Son 90 aprox.  de costo.", ""),
                           ("Rates acordados:\n| Rol | Valor |\n|---|---|\n| Senior | 90 |", ""), ("Hablaron de rates.\n\n- Senior 90\n- Semi 70", ""),
                           ("Rates:\n- Consultores:\n  - Senior 90", "- Consultores:"), ("- El rate cambia.\n- Hay 3 áreas", "- Hay 3 áreas"),
                           ("| Área | Usuarios |\n|---|---|\n| Ventas | 12 |", "| Área | Usuarios |\n|---|---|\n| Ventas | 12 |"),
                           ("Quedó en 90 la hora", ""), ("- Hay 12 usuarios\n- Pagan a 30 días", "- Hay 12 usuarios"),
                           ("El precio es aprox. 40 al mes. Fin.", "Fin."), ("", ""), ("USD 90. Y 80. Y listo. Son 7 áreas.", "Y listo. Son 7 áreas.")):
            self.assertEqual(records.without_money(said), left)

    def test_the_usual_ways_of_saying_a_price_are_not_left_in_a_summary(self):
        for said in ("Se acordó descontar el 10 %", "Van a descontar 2.000 del total", "El adelanto es del 50 %", "Piden un adelanto de 5.000",
                     "Dos adelantos de 5.000", "El monto acordado es 40.000", "El importe total es 40.000", "La oferta fue de 40.000 más IVA",
                     "La propuesta es de 40.000", "El proyecto se cerró en 40.000", "Se factura el 50 % al inicio y el 50 % a la entrega",
                     "50 % al inicio y 50 % contra entrega", "Las facturas vencen a 30 días", "4.000 mensuales", "4.000 por mes",
                     "Senior a 90/hora", "Senior a 90/h", "90/hr", "We quoted 40,000", "The quote is 40,000", "40,000 plus VAT", "net 30",
                     "Invoices are due in 30 days", "50% upfront", "Billing monthly", "a retainer", "Se vende en 40.000"):
            self.assertEqual(records.without_money(said), "", said)
        for said in ("El alcance total son 3 módulos.", "La propuesta se presenta en 2027.", "Se acordó sumar 12 usuarios.",
                     "La entrega es el 15 de marzo.", "Se cerró el alcance.", "Hay 1.200 productos.",
                     "El sistema debe aprobar facturas de proveedores.", "The invoice screen needs a filter.", "El reporte mensual sale los lunes."):
            self.assertEqual(records.without_money(said), said)
        self.assertEqual(records.points_without_money(["Rates por perfil:", "Senior 90. Incluye viajes.", "Exportar a SAP",
                                                        "Fase 2.  Hay 3 áreas"]), ["Exportar a SAP", "Fase 2.  Hay 3 áreas"])

    def test_the_rates_of_the_project_are_commercial_in_any_meeting(self):
        for said in ("El rate senior es 90.", "Los rates del proyecto", "senior a 90/hora", "El precio del proyecto", "el precio de venta del proyecto",
                     "los honorarios", "our hourly rate", "The price of the project",
                     "El proyecto cuesta 40.000", "El precio final del proyecto es 40.000", "El precio de la propuesta", "La tarifa senior es 90",
                     "Cobramos 90 la hora", "Rates: senior 90", "The project costs 40,000", "The project price is 40,000"):
            self.assertTrue(records._of_the_deal({"text": said}), said)
        for said in (RULE["text"], "El costo de proceso sube.", "El error rate del sistema", "El margen por producto", "Hay 3 listas de precios",
                     "El exchange rate se toma del BCRA", "The interest rate is 5"):
            self.assertFalse(records._of_the_deal({"text": said}), said)
        item = check(WEEKLY).findings[0] | {"text": "El rate senior es 90."}
        records.add_search(self.data, self.project, self.first, finding.Found([item], []), label="IA", cost_usd=0, unknown_usd=0,
                           subscription=True)
        (row,) = self.read().findings
        self.assertEqual((records.topic_of(row), records.was_set_apart(row)), ("commercial", True))
        self.say(row["id"], "confirmed")
        self.assertNotIn("90", self.reads())

    def test_a_title_or_a_reason_with_a_price_is_not_read_beside_a_finding(self):
        meeting = store.add_meeting(self.data, self.project, "Precio final 777", "2026-11-21", "requirements")
        (weekly,) = self.add(meeting, WEEKLY)
        self.say(weekly, "confirmed")
        self.assertIn(WEEKLY["text"] + " (Ana, 2026-11-21)", self.reads())
        self.assertNotIn("777", self.reads())
        *_, conflict = self.against()
        self.settle(conflict, "both", "Una lleva descuento")
        self.assertNotIn("descuento", self.reads())
        self.assertIn("descuento", self.reads("presale"))

    def test_the_class_the_person_says_counts_at_once(self):
        sale = self.sale()
        store.change_meeting(self.data, self.project, sale["id"], meeting_class="consulting")
        self.assertIn("Quieren empezar en marzo.", self.reads())
        self.assertNotIn("40 %", self.reads())
        store.change_meeting(self.data, self.project, sale["id"], meeting_class="commercial")
        self.assertNotIn("marzo", self.reads())

    def test_the_reason_of_a_contradiction_with_something_commercial_is_not_read(self):
        ten, fifteen, conflict = self.against()
        self.settle(conflict, "both", "Una es para servicios")
        self.assertIn("Una es para servicios", self.reads())
        self.say(fifteen, topic="commercial")
        self.assertNotIn("Una es para servicios", self.reads())
        self.assertIn(KNOWN["text"], self.reads())

    def test_the_model_says_the_topic_and_a_doubt_is_commercial(self):
        self.assertEqual(check(RULE).findings[0]["topic"], "work")
        for unsure in ("commercial", "", "x", None, 3, ["work"]):
            self.assertEqual(check(RULE | {"topic": unsure}).findings[0]["topic"], "commercial")
        self.assertEqual(check({key: value for key, value in RULE.items() if key != "topic"}).findings[0]["topic"], "commercial")

    def test_in_a_commercial_meeting_what_speaks_of_money_is_commercial(self):
        rule, weekly = self.add(self.sale(), RULE, WEEKLY)  # the model said "work" of both
        self.assertEqual([records.topic_of(self.read().finding(one)) for one in (rule, weekly)], ["commercial", "work"])
        (rule,) = self.add(self.first, RULE)
        self.assertEqual(records.topic_of(self.read().finding(rule)), "work")

    def test_a_price_that_comes_later_is_commercial_too(self):
        sale = self.sale()
        phone, weekly = self.add(sale, PHONE, WEEKLY)
        self.say(phone, "confirmed")
        self.say(phone, topic="commercial")
        self.say(phone, topic="work")  # the person said it, of a text with no price
        with records.changing(self.data, self.project) as memory:
            for row in memory.findings:
                row["changed"] = {"now": row["text"][:-1] + ", a un costo de USD 500.", "was": "x"}
        for one in (phone, weekly):
            records.after_report(self.data, self.project, one, self.mark(one), "", "update")
            self.assertEqual(records.topic_of(self.read().finding(one)), "commercial")
        self.assertNotIn("500", self.reads())

    def test_a_meeting_that_becomes_commercial_takes_its_prices_with_it(self):
        rule, weekly = self.add(self.first, RULE, WEEKLY)
        (said,) = self.add(self.other, RULE | {"text": "Más de USD 15.000 lo aprueba Finanzas."})
        self.say(said, topic="commercial")
        self.say(said, topic="work")
        for meeting in (self.first, self.other):
            memory.set_class(self.data, {"project": self.project, "meeting": meeting["id"], "meeting_class": "commercial"})
        self.assertEqual([records.topic_of(self.read().finding(one)) for one in (rule, weekly, said)], ["commercial", "work", "work"])

    def test_a_class_changed_while_the_answer_came_counts(self):
        old = dict(self.first)
        store.change_meeting(self.data, self.project, old["id"], meeting_class="commercial")
        rule, weekly = self.add(old, RULE, WEEKLY)
        rows = [self.read().finding(one) for one in (rule, weekly)]
        self.assertEqual([(records.topic_of(row), records.was_set_apart(row)) for row in rows], [("commercial", True), ("work", False)])
        self.say(rule, topic="work")
        self.assertFalse(records.was_set_apart(self.read().finding(rule)))

    def test_what_was_paid_is_kept_if_the_record_was_damaged_meanwhile(self):
        with mock.patch.object(store, "read_meeting", side_effect=store.ProjectError("projects.no_meeting", meeting="x")):
            rule, weekly = self.add(self.first, RULE, WEEKLY)
        self.assertEqual([records.topic_of(self.read().finding(one)) for one in (rule, weekly)], ["commercial", "work"])
        self.assertEqual(len(self.read().searches), 1)

    def test_a_meeting_that_is_not_there_may_have_been_commercial(self):
        (phone,) = self.add(self.first, PHONE)
        with records.changing(self.data, self.project) as memory:
            memory.findings[0]["changed"] = {"now": "Aprobar desde el teléfono, a un costo de USD 500.", "was": "x"}
        with mock.patch.object(store, "read_meeting", return_value=None):
            records.after_report(self.data, self.project, phone, self.mark(phone), "", "update")
        self.assertEqual(records.topic_of(self.read().finding(phone)), "commercial")

    def test_a_type_written_another_way_is_the_same(self):
        for kind in ("Presale", " NEGOTIATION "):
            self.assertEqual(records.class_of({"meeting_type": kind}), "commercial")
        for kind in (None, "", "discovery"):
            self.assertEqual(records.class_of({"meeting_type": kind}), "consulting")

    def test_the_words_of_money(self):
        for said in ("El precio", "los costos", "MÁRGENES", "margen", "Se paga a 30 días", "forma de pago", "a 10 €", "$500",
                     "la cotización", "a 15% discount", "payment terms", "our fees", "tres cuotas", "US$ 5",
                     "El proyecto cuesta 40 mil", "costaría 40 mil", "costó más", "Les cobramos 90 por hora", "El valor de la hora es 90",
                     "La inversión es de 40.000", "El desarrollo sale 40.000", "El abono mensual", "USD15.000", "40usd", "La rebaja",
                     "Facturamos el 50 % al inicio", "We charge 90 per hour", "It is worth 40k", "nuestro presupuestado", "pagarían", "50 % de adelanto",
                     "les descontamos el 10 %", "pagando a 60 días", "facturado al inicio", "está costando", "sale unos 40 mil",
                     "la mensualidad", "sin cargo", "our hourly rate", "vale USD 5",
                     "our rates are 90", "the rate is 90 per hour", "sale en 40 mil", "que nos cobre 40 mil", "El rate se cerró", "los rates del proyecto", "un rate por perfil"):
            self.assertTrue(records.speaks_of_money({"text": said}), said)
        for said in ("Un reporte semanal", "la página", "el paquete", "costumbre", "Europa", "a marginal case", "pagination",
                     "Aprobar facturas desde el teléfono", "la cuestión", "vale, seguimos", "sale el lunes", "separate", "corporate",
                     "al costado", "cobre", "vale usar SAP", "sale usando el menú", "sale en 3 formatos", "error rate", "API rate limit", "the refresh rate", "conversion rates", "hourly backup",
                     "Módulo descontinuado", "descontento", "descontrol de stock", "Adelanto de la entrega"):
            self.assertFalse(records.speaks_of_money({"text": said}), said)
        self.assertTrue(records.speaks_of_money({"text": "x", "quote": "", "reply": {"quote": "eso cuesta"}}))
        for said in ("La propuesta es de 40.000", "50 % al inicio y 50 % contra entrega", "We quoted 40,000 for the project"):
            self.assertTrue(records.speaks_of_money({"text": said}), said)
        self.assertTrue(records.speaks_of_money({"text": unicodedata.normalize("NFD", "Márgenes")}))

    def test_the_person_changes_it_and_an_old_page_does_not(self):
        (rule,) = self.add(self.first, RULE)
        before = self.mark(rule)
        self.say(rule, topic="commercial")
        row = self.read().finding(rule)
        self.assertEqual((row["topic"], row["history"][-1]["did"], row["history"][-1]["by"]), ("commercial", "topic", "Marta"))
        with self.assertRaises(MemoryFailure):
            records.change(self.data, self.project, rule, before, "", state="confirmed")
        for wrong in ("x", "", 3, ["work"]):
            with self.assertRaises(MemoryFailure):
                self.say(rule, topic=wrong)

    def test_a_topic_that_is_not_one_cannot_be_read(self):
        self.add(self.first, RULE)
        good = json.loads(self.path().read_text(encoding="utf-8"))
        good["findings"][0]["topic"] = "x"
        self.path().write_text(json.dumps(good), encoding="utf-8")
        with self.assertRaises(MemoryFailure):
            self.read()


class LineTest(unittest.TestCase):
    """Which line of the report a finding comes from."""

    def line(self, text, named=""):
        return records.line_of(REPORT, text, named)

    def test_the_line_named_is_taken_though_it_says_it_with_other_words(self):
        text = "Finanzas da el visto bueno desde quince mil dólares."
        self.assertEqual(self.line(text), "")
        self.assertIn("15 000", self.line(text, "R1"))
        self.assertIn("15 000", check(RULE | {"text": "Finanzas aprueba desde quince mil dólares.", "line": "R1"})
                      .findings[0]["line"])

    def test_the_line_that_clearly_says_it_wins_over_a_wrong_number(self):
        self.assertIn("15 000", records.line_of(REPORT + "\n- El reporte de Finanzas sale los lunes.", RULE["text"], "R4"))

    def test_one_that_has_nothing_of_it_or_does_not_exist_is_not(self):
        text = "Finanzas da el visto bueno desde quince mil dólares."
        for named in ("R2", "R3", "R9", "R0", "R", "1", "R" + "9" * 5000):
            self.assertEqual(self.line(text, named), "", named[:9])

    def test_the_numbers_sent_are_the_ones_read_back(self):
        report = "## Uno\n\n- Primera cosa.\n\n---\n\n| Dato | Valor |\n|---|---|\n| Plazo | cinco |\n\nOtra cosa."
        sent = dict(re.findall(r"^\[(R\d+)\] (.+)$", records.numbered(report), re.M))
        self.assertGreater(len(sent), 2)
        for number, line in sent.items():
            self.assertEqual(records.line_of(report, line, number), records.line_of(line, line), line)


class ReportChangedTest(Kept):
    def setUp(self):
        super().setUp()
        (self.rule,) = self.add(self.first, RULE)

    def changed(self, after):
        records.report_changed(self.data, self.project, self.first["id"], REPORT, after)
        changed = self.read().finding(self.rule).get("changed")
        return changed and {"now": changed["now"]}

    def test_the_line_it_comes_from_was_corrected(self):
        self.assertEqual(self.changed(REPORT.replace("15.000", "18.000")),
                         {"now": "Las facturas de más de USD 18.000 necesitan aprobación de Finanzas."})
        with self.assertRaises(MemoryFailure):
            records.after_report(self.data, self.project, self.rule, self.mark(self.rule), "", "otra")
        records.after_report(self.data, self.project, self.rule, self.mark(self.rule), "Marta", "update")
        row = self.read().finding(self.rule)
        self.assertEqual((row["changed"], "18.000" in row["text"], row["state"]), (None, True, "pending"))
        with self.assertRaises(MemoryFailure):
            records.after_report(self.data, self.project, self.rule, self.mark(self.rule), "", "leave")

    def test_corrected_twice_the_page_of_the_first_time_is_old(self):
        self.changed(REPORT.replace("15.000", "18.000"))
        before = self.mark(self.rule)
        records.report_changed(self.data, self.project, self.first["id"], REPORT.replace("15.000", "18.000"),
                               REPORT.replace("15.000", "20.000"))
        with self.assertRaises(MemoryFailure):
            records.after_report(self.data, self.project, self.rule, before, "", "update")

    def test_put_back_or_already_said_there_is_nothing_to_decide(self):
        other = REPORT.replace("15.000", "18.000")
        self.assertIsNotNone(self.changed(other))
        records.report_changed(self.data, self.project, self.first["id"], other, REPORT)
        self.assertIsNone(self.read().finding(self.rule)["changed"])
        self.say(self.rule, text="Las facturas de más de USD 18.000 necesitan aprobación de Finanzas.")
        self.assertIsNone(self.changed(other))

    def test_it_can_be_noticed_again_after_a_failure(self):
        after = REPORT.replace("15.000", "18.000")
        records.report_changed(self.data, self.project, self.first["id"], after, after)
        self.assertIn("18.000", self.read().finding(self.rule)["changed"]["now"])

    def test_the_line_is_gone(self):
        self.assertEqual(self.changed(REPORT.replace(REPORT.splitlines()[2] + "\n", "")), {"now": ""})
        with self.assertRaises(MemoryFailure):
            records.after_report(self.data, self.project, self.rule, self.mark(self.rule), "", "update")
        records.after_report(self.data, self.project, self.rule, self.mark(self.rule), "", "discard")
        self.assertEqual(self.state(self.rule), "discarded")

    def test_any_other_change_says_nothing(self):
        for after in (REPORT, REPORT.replace("3 depósitos", "4 depósitos"), "Una línea más.\n\n" + REPORT,
                      REPORT.replace(" [frame_001_t00-08-15.jpg]", "")):
            self.assertIsNone(self.changed(after))


class DocumentTest(Kept):
    def paragraphs(self, record):
        path = requirements.word(self.data, self.project, record["id"])
        return [one.text for one in docx.Document(str(path)).paragraphs if one.text.strip()]

    def contents(self, **more):
        return requirements.contents(self.read(), **more)

    def test_it_says_what_is_confirmed_disputed_proposed_and_asked(self):
        self.against()
        weekly, phone = self.add(self.first, WEEKLY, PHONE)
        self.say(weekly, "confirmed")
        self.say(phone, "proposed")
        records.add(self.data, self.project, "question", "open", "¿Quién da de alta a los proveedores?", "", "")
        made = requirements.create(self.data, self.project)
        self.assertEqual(made["count"], 5)
        said = "\n".join(self.paragraphs(made))
        body = said[said.rindex("1. Confirmado"):]
        order = ["1. Confirmado", WEEKLY["text"], "Ana, Relevamiento 1, 19:40", "2. Sin resolver: hay datos distintos",
                 AGAINST["question"], "USD 10.000: un correo", "USD 15.000: Luis, Relevamiento 3, 8:15",
                 "3. Propuesto, todavía no confirmado", PHONE["text"], "4. Preguntas sin respuesta", "¿Quién da de alta"]
        places = [body.find(one) for one in order]
        self.assertTrue(all(place >= 0 for place in places), list(zip(order, places)))
        self.assertEqual(places, sorted(places))
        self.assertIn("Documento de requerimientos", said)
        self.assertIn("Proyecto Demo", said)
        # Where an item comes from is a small line under it, not an item of the list.
        path = requirements.word(self.data, self.project, made["id"])
        source, = [one for one in docx.Document(str(path)).paragraphs if one.text == "Ana, Relevamiento 1, 19:40"]
        self.assertLess(source.runs[0].font.size.pt, 11)
        self.assertIn("•\t" + WEEKLY["text"], said)

    def test_each_one_is_new_and_the_ones_before_are_not_touched(self):
        records.add(self.data, self.project, "fact", "confirmed", "Hay 3 depósitos.", "", "")
        first = requirements.create(self.data, self.project)
        path = requirements.word(self.data, self.project, first["id"])
        path.write_bytes(b"changed in Word")
        second = requirements.create(self.data, self.project)
        self.assertNotEqual(first["name"], second["name"])
        self.assertEqual(path.read_bytes(), b"changed in Word")
        self.assertEqual([one.name for one in path.parent.iterdir() if one.is_dir()], [])
        self.assertIsNone(requirements.word(self.data, self.project, "0" * 16))

    def test_what_is_not_reviewed_and_what_is_commercial_stay_out(self):
        sale = store.add_meeting(self.data, self.project, "Presentación", "2026-11-03", "presale")
        rule, _ = self.add(sale, RULE, WEEKLY)
        self.say(rule, "confirmed")
        found = self.contents()
        self.assertEqual((found.count, found.pending, found.commercial), (0, 1, 1))
        with self.assertRaises(MemoryFailure):
            requirements.create(self.data, self.project)
        self.assertEqual(self.contents(commercial=True).count, 1)
        self.assertIn(RULE["text"], "\n".join(self.paragraphs(requirements.create(self.data, self.project, True))))
        self.say(rule, topic="work")
        self.assertEqual((self.contents().count, self.contents().commercial), (1, 0))

    def test_a_datum_of_a_commercial_meeting_is_not_told(self):
        self.against()
        with records.changing(self.data, self.project) as memory:  # whatever the question says
            memory.conflicts[0]["question"] = "¿Son 15.000, como dijo Luis?"
        self.say(self.read().findings[1]["id"], topic="commercial")
        said = "\n".join(self.paragraphs(requirements.create(self.data, self.project)))
        self.assertIn("Hay otro dato", said)
        for private in ("15.000", "Luis", "Relevamiento 3"):
            self.assertNotIn(private, said)

    def test_the_title_of_a_commercial_meeting_is_not_in_it(self):
        sale = store.add_meeting(self.data, self.project, "Descuento 40 Acme", "2026-11-03", "negotiation")
        (weekly,) = self.add(sale, WEEKLY)
        self.say(weekly, "confirmed")
        said = "\n".join(self.paragraphs(requirements.create(self.data, self.project)))
        self.assertIn("Ana, reunión del 2026-11-03, 19:40", said)
        self.assertNotIn("Acme", said)
        self.assertIn("Descuento 40 Acme", "\n".join(self.paragraphs(requirements.create(self.data, self.project, True))))

    def test_what_does_not_say_its_topic_stays_out(self):
        (rule,) = self.add(self.first, RULE)
        self.say(rule, "confirmed")
        with records.changing(self.data, self.project) as memory:
            del memory.findings[0]["topic"]
        self.assertEqual((self.contents().count, self.contents().commercial), (0, 1))

    def test_a_contradiction_with_something_not_reviewed_is_said_in_the_page(self):
        self.against(state=None)
        found = self.contents()
        self.assertEqual((found.count, len(found.conflicts), found.against), (1, 0, 1))

    def test_what_holds_in_a_different_case_says_which(self):
        *_, conflict = self.against()
        self.settle(conflict, "both", "USD 15.000 es para servicios")
        said = "\n".join(self.paragraphs(requirements.create(self.data, self.project)))
        self.assertEqual(said.count("Vale en un caso distinto: USD 15.000 es para servicios"), 2)

    def test_what_a_person_writes_is_not_taken_for_marks(self):
        text = "Usar **eso** y [frame_001_t00-00-01.jpg] # no | tabla [VERIFICAR: x] `y` __z__"
        records.add(self.data, self.project, "fact", "confirmed", text, "## nota", "")
        said = "\n".join(self.paragraphs(requirements.create(self.data, self.project)))
        self.assertIn("no | tabla", said)

    def test_a_document_that_fails_leaves_nothing(self):
        records.add(self.data, self.project, "fact", "confirmed", "Hay 3 depósitos.", "", "")
        with mock.patch.object(document, "build_report", side_effect=OSError("disk")), self.assertRaises(OSError):
            requirements.create(self.data, self.project)
        self.assertEqual(self.read().documents, [])
        self.assertEqual(list((self.data / self.project / records.DIR / requirements.FOLDER).iterdir()), [])


# ── From the application ──────────────────────────────────────────────────────

COST = {"kind": "fact", "topic": "work", "text": "El total de la columna está por encima de lo esperado.",
        "quote": "Fijate el total de la columna, que está por encima", "minute": "0:01:22", "reply": "", "reply_minute": "",
        "frame": "", "contradicts": []}
DETAIL = {"kind": "requirement", "topic": "work", "text": "Juan manda el detalle el viernes.", "quote": "Juan manda el detalle el viernes",
          "minute": "1:02:03", "reply": "", "reply_minute": "", "frame": "", "contradicts": []}


def summary():
    """A summary of the conversation alone, which needs no video."""
    text = test_summary.summary_text("es", "requirements")
    for old, new in zip(writer.required_headings("es", "requirements"),
                        writer.required_headings("es", "requirements", conversation_only=True)):
        text = text.replace(f"## {old}\n", f"## {new}\n")
    return text


class Remembering(Reviewing):
    def script(self):
        return [test_summary.returning(summary()), reply({"findings": [COST, DETAIL]})]

    def made(self, **fields):
        return super().made(**{"with_recording": False, "use": "conversation", "findings": "yes"} | fields)

    mark = Kept.mark

    def read(self):
        return self.held()

    def held(self):
        return records.read(self.data, self.project)

    def of(self, **more):
        return {"project": self.project} | more

    def searching(self):
        page = self.page(f"{self.base}/findings")
        return self.ids(agreed=re.search(r'name="agreed" value="([^"]+)"', page).group(1))


class RememberingTest(Remembering):
    def test_from_the_meeting_to_the_document(self):
        job = self.made(meeting_class="consulting")
        self.assertEqual(self.states(job)[-1], ("findings", "done"))
        self.assertEqual(self.record()["meeting_class"], "consulting")
        run = json.loads((self.folder / library.RUN_NAME).read_text(encoding="utf-8"))
        self.assertNotIn("findings", [stage["name"] for stage in run["stages"]])
        self.assertAlmostEqual(sum(stage["cost_usd"] for stage in job["stages"]), job["spent_usd"], places=3)
        page = self.page(f"/p/{self.project}")
        for said in ("Reuniones (1)", "Hallazgos (2)", "Contradicciones (0)", "2 por revisar", "Consultoría"):
            self.assertIn(said, page)
        self.assertIn("Hallazgos por revisar (2)", self.page(self.base))
        page = self.page(f"{self.base}/findings")
        for said in ("Juan Gómez, 1:22", "No hay una respuesta en la reunión", "Corregir el texto", "Costó &lt;US$0,01"):
            self.assertIn(said, page)
        self.api("/api/person", {"name": "Marta"})
        cost, detail = (one["id"] for one in self.held().findings)
        data = self.ids(**{f"seen-{cost}": self.mark(cost), f"text-{cost}": COST["text"], f"seen-{detail}": self.mark(detail), f"text-{detail}": DETAIL["text"]})
        self.assertIn("no marcaste", self.api("/api/findings/review", data, expect=400)["error"])
        self.api("/api/findings/review", data | {f"state-{cost}": "confirmed", f"text-{detail}": "Juan manda el detalle."})
        self.assertEqual(list(self.held().states().values()), ["confirmed", "pending"])
        self.assertIn("Hallazgos por revisar (1)", self.page(f"{self.base}/findings"))
        page = self.page(f"/p/{self.project}/findings")
        self.assertIn("2 hallazgos: 1 confirmado y 1 por revisar.", page)
        self.assertIn("Lo marcó «Confirmado» Marta el", page)
        self.assertIn("El texto original era", page)
        self.assertIn("Hay 1 hallazgo por revisar", self.page(f"/p/{self.project}/document"))
        self.api("/api/requirements", self.of())
        (made,) = self.held().documents
        self.assertIn("1 hallazgo<", self.page(f"/p/{self.project}/document"))
        opened = []
        self.app.opener = opened.append
        self.api("/api/open", {"target": f"{self.project}/document/{made['id']}"})
        self.assertEqual([path.name for path in opened], [made["name"]])
        for wrong in ("0" * 16, "..", "x"):
            self.api("/api/open", {"target": f"{self.project}/document/{wrong}"}, expect=404)

    def test_an_answer_that_does_not_serve_leaves_the_meeting_and_says_so(self):
        wrong = reply({"findings": [COST | {"quote": "Nadie dijo jamás esta frase"}]})
        self.fake.script = [self.script()[0], wrong, wrong]
        job = self.made()
        self.assertEqual((job["state"], self.states(job)[-1]), ("done", ("findings", "failed")))
        self.assertIn("no se pudieron buscar los hallazgos", job["note"])
        self.assertIn("nadie dijo", job["note"])
        self.assertEqual(self.held().findings, [])
        self.assertGreater(self.held().searches[0]["cost_usd"], 0)
        self.assertIn("Buscar hallazgos", self.page(self.base))

    def test_what_does_not_fit_the_meetings_cap_is_not_asked(self):
        with mock.patch.object(finding, "MAX_OUTPUT_TOKENS", 60_000):
            job = self.made(max_cost=0.12)
        self.assertEqual((job["state"], self.states(job)[-1]), ("done", ("findings", "failed")), job)
        self.assertEqual(len(self.fake.requests), 1)

    def test_an_earlier_meeting_is_looked_at_only_when_asked(self):
        self.fake.script = self.script()[:1]
        self.assertNotIn("findings", dict(self.states(self.made(findings=""))))
        self.assertIn("Buscar hallazgos</a>", self.page(f"/p/{self.project}"))
        page = self.page(f"{self.base}/findings")
        for said in ("Se envía a Google", "No se envían imágenes ni video", "Cuesta como mucho US$"):
            self.assertIn(said, page)
        before, data = self.report(), self.searching()
        self.fake.script = [reply({"findings": [COST]})]
        self.assertIn("cambi", self.api("/api/findings/search", data | {"agreed": "x"}, expect=400)["error"])
        job = self.wait(self.api("/api/findings/search", data)["job"])
        self.assertEqual((job["state"], job["kind"], self.states(job)), ("done", "findings", [("findings", "done")]), job["error"])
        self.assertEqual((self.report(), len(self.held().findings)), (before, 1))
        self.assertGreater(spending.month(self.data)[self.project]["spent"], 0)
        self.assertIn("ya se buscaron", self.api("/api/findings/search", data, expect=400)["error"])

    def test_a_contradiction_from_its_page(self):
        known = records.add(self.data, self.project, "fact", "confirmed", "El total de la columna está bien.", "", "")
        self.fake.script = [self.script()[0], reply({"findings": [COST | {"contradicts": [{
            "known": "K1", "question": "¿Cómo está el total?", "here": "por encima de lo esperado", "there": "está bien"}]}]})]
        self.made()
        self.assertIn("No coincide con un hallazgo agregado a mano:", self.page(f"{self.base}/findings"))
        (conflict,) = self.held().conflicts
        page = self.page(f"/p/{self.project}/conflicts")
        for said in ("¿Cómo está el total?", "Vale por encima de lo esperado", "Tema: <b>Del trabajo</b>", "La aplicación no elige por vos", "por revisar"):
            self.assertIn(said, page)
        data = self.of(conflict=conflict["id"], seen=self.mark(conflict["id"]), why="Lo dijo <b>Juan</b>")
        self.api("/api/conflict", data | {"outcome": "x"}, expect=400)
        self.api("/api/conflict", data | {"outcome": known})
        page = self.page(f"/p/{self.project}/conflicts")
        self.assertIn("Lo dijo &lt;b&gt;Juan&lt;/b&gt;", page)
        self.assertIn("Vale está bien.", page)
        self.assertIn("Reemplazado", self.page(f"/p/{self.project}/findings?state=replaced"))
        self.api("/api/conflict/reopen", self.of(conflict=conflict["id"], seen=self.mark(conflict["id"])))
        self.assertIn("Contradicciones (1)", self.page(f"/p/{self.project}"))

    def test_correcting_the_report_asks_about_its_findings(self):
        self.fake.script = [test_summary.returning(summary()), reply({"findings": [DETAIL]})]
        self.made()
        from meetingtool.review import versions

        section = next(one for one in versions.sections(self.report()) if "Juan manda el detalle" in one.body)
        body = section.body.replace("el detalle el viernes", "el detalle el lunes")
        self.api("/api/report/section", self.ids(section=section.index, version=1, body=body))
        for page in (self.base, f"{self.base}/edit", f"/p/{self.project}/findings"):
            self.assertIn("Corregiste una parte del informe de la que sale 1 hallazgo", self.page(page))
        (one,) = self.held().findings
        self.api("/api/finding/report", self.of(finding=one["id"], seen=self.mark(one["id"]), choice="update"))
        self.assertEqual(self.held().findings[0]["text"], "Juan manda el detalle el lunes")
        self.assertNotIn("Corregiste", self.page(self.base))

    def test_a_report_corrected_while_its_findings_are_looked_for(self):
        self.made(findings="no")
        asked = finding.ask

        def slowly(meeting, report, *more, **others):
            found = asked(meeting, report, *more, **others)
            found.findings[0]["line"] = records._lines(report)[0][0]
            path = self.folder / writer.OUTPUT_NAME
            path.write_text(report.replace(next(one for one in report.splitlines() if records._lines(one)), "Otra cosa."),
                            encoding="utf-8")
            return found

        self.fake.script = [self.script()[1]]
        with mock.patch.object(finding, "ask", slowly):
            self.wait(self.api("/api/findings/search", self.searching())["job"])
        self.assertIsNotNone(self.held().findings[0].get("changed"))

    def test_without_the_key_that_looks_for_them_the_meeting_does_not_start(self):
        with mock.patch.object(self.app.runner, "read_key", lambda name="gemini": "" if name != "gemini" else "x"):
            request = {"format": "qa", "payment": "keys", "use": "conversation", "findings": True,
                       "models": {"register": "gemini-flash-latest", "summary": "gpt-6.1-sol"}}
            with self.assertRaises(jobs.JobError) as refused:
                self.app.runner.start(request)
        self.assertIn("buscar los hallazgos", refused.exception.message.text("es"))

    def test_the_company_the_form_named_is_the_one_asked(self):
        pays = memory.way_to_pay(self.data)
        page = self.page(f"/p/{self.project}/new")
        self.assertIn(f"va a {pays['company']}", page)
        self.assertIn(f'name="findings_with" value="{pays["model"]}"', page)
        with self.assertRaises(AssertionError) as refused:
            self.made(findings_with="another-model")
        self.assertIn("abrila de nuevo", str(refused.exception))

    def test_the_list_is_searched_and_changed_by_hand(self):
        self.made()
        base = f"/p/{self.project}/findings"
        self.assertNotIn(COST["text"], self.page(f"{base}?find=viernes"))
        self.assertIn(DETAIL["text"], self.page(f"{base}?find=VIERNES+detalle"))
        self.assertIn("Ningún hallazgo coincide", self.page(f"{base}?find=helic%C3%B3ptero&kind=rule&state=x"))
        cost = self.held().findings[0]["id"]
        before = self.mark(cost)
        self.api("/api/finding", self.of(finding=cost, seen=before, state="discarded", why="No sirve"))
        self.assertIn("Hay 1 más que ya no cuenta", self.page(base))
        self.assertIn("No sirve", self.page(f"{base}?state=discarded"))
        self.api("/api/finding", self.of(finding=cost, seen=before, state="confirmed"), expect=400)
        self.api("/api/finding/add", self.of(kind="fact", state="confirmed", text="Hay <i>3</i> depósitos.", note="correo"))
        self.assertIn("Hay &lt;i&gt;3&lt;/i&gt; depósitos.", self.page(base))
        for path in ("/api/finding", "/api/finding/add", "/api/conflict", "/api/requirements", "/api/finding/report",
                     "/api/conflict/reopen", "/api/findings/review", "/api/meeting/class"):
            self.api(path, {"project": "otro", "meeting": self.meeting}, expect=404)
            for wrong in (None, 3, "x", ["a"], {"a": 1}):
                status, _, _ = self.request("POST", path, self.ids(finding=wrong, conflict=wrong, seen=wrong, state=wrong,
                                            text=wrong, kind=wrong, outcome=wrong, meeting_class=wrong, choice=wrong),
                                            {"X-MeetingTool": "1", "Content-Type": "application/json"})
                self.assertIn(status, (200,) if path == "/api/requirements" else (400,), (path, wrong))

    def test_the_topic_from_the_pages(self):
        self.made()
        cost, detail = (one["id"] for one in self.held().findings)
        page = self.page(f"{self.base}/findings")
        self.assertIn(f'name="topic-{cost}"', page)
        self.assertNotIn("Habla de dinero", page)
        same = {f"seen-{one}": self.mark(one) for one in (cost, detail)} | {f"topic-{one}": "work" for one in (cost, detail)}
        self.assertIn("no marcaste", self.api("/api/findings/review", self.ids(**same), expect=400)["error"])
        self.api("/api/findings/review", self.ids(**same | {f"topic-{cost}": "x"}), expect=400)
        self.api("/api/findings/review", self.ids(**same | {f"topic-{cost}": "commercial"}))
        self.assertEqual([one["topic"] for one in self.held().findings], ["commercial", "work"])
        page = self.page(f"/p/{self.project}/findings?topic=commercial")
        self.assertTrue(COST["text"] in page and DETAIL["text"] not in page)
        self.api("/api/finding", self.of(finding=cost, seen=self.mark(cost), text="El precio es otro.", topic="work"))
        self.assertEqual((self.held().findings[0]["topic"], self.held().findings[0]["text"]), ("work", "El precio es otro."))
        self.assertNotIn("Habla de dinero", self.page(f"{self.base}/findings"))  # the person said its topic
        self.api("/api/finding", self.of(finding=detail, seen=self.mark(detail), text="El detalle cuesta 40 mil."))
        for page in (f"{self.base}/findings", f"/p/{self.project}/findings"):
            self.assertIn("Habla de dinero", self.page(page))
        self.api("/api/meeting/class", self.ids(meeting_class="commercial"))
        self.assertEqual([one["topic"] for one in self.held().findings], ["work", "commercial"])  # a person said the first
        self.assertIn("Quedó como Comercial", self.page(f"/p/{self.project}/findings"))
        self.api("/api/finding/add", self.of(kind="fact", state="confirmed", text="Pagan a 90 días.", topic="commercial"))
        self.assertEqual(self.held().findings[-1]["topic"], "commercial")
        self.assertIn("(1 hallazgo, que si no lo marcás queda afuera)", self.page(f"/p/{self.project}/document"))

    def test_the_request_of_a_consulting_meeting_has_nothing_commercial(self):
        store.add_meeting(self.data, self.project, "Negociación", "2026-11-03", "negotiation", summary="El margen es del 40 %.")
        self.made(meeting_class="consulting")
        self.assertNotIn("40 %", json.dumps(self.fake.requests[0], ensure_ascii=False, default=str))

    def test_the_project_shows_what_consulting_meetings_get(self):
        store.add_meeting(self.data, self.project, "Relevamiento", "2026-11-03", "requirements",
                          summary="Hay 3 depósitos. El rate es 90.")
        whole = self.page(f"/p/{self.project}")
        shared = whole[whole.index("Ver solo lo que reciben"):]
        shared, everything = shared.split("</details>", 1)
        self.assertTrue("3 depósitos" in shared and "rate es 90" not in shared and "rate es 90" in everything)

    def test_the_request_of_a_commercial_meeting_reads_it(self):
        store.add_meeting(self.data, self.project, "Negociación", "2026-11-03", "negotiation", summary="El margen es del 40 %.")
        self.made(meeting_class="commercial")
        self.assertIn("40 %", json.dumps(self.fake.requests[0], ensure_ascii=False, default=str))

    def test_the_meeting_at_the_minute(self):
        self.made()
        page = self.page(f"{self.base}/said?second=82")
        self.assertIn("La reunión en 1:22", page)
        self.assertRegex(page, r"class=notice><b>1:22</b> Juan Gómez")
        for wrong in ("x", "-1", ""):
            self.assertEqual(self.request("GET", f"{self.base}/said?second={wrong}")[0], 404)

    def test_a_memory_that_cannot_be_read_does_not_stop_the_meetings(self):
        self.made()
        (self.data / self.project / records.DIR / records.NAME).write_text("{", encoding="utf-8")
        for page in (f"/p/{self.project}", self.base):
            self.assertIn("no se puede leer la memoria", self.page(page))
        self.assertEqual(self.request("GET", f"/p/{self.project}/findings")[0], 400)
        section = self.report()
        self.api("/api/report/section", self.ids(section=0, version=1, body="Corregido a mano."))
        self.assertNotEqual(self.report(), section)

    def test_the_class_and_the_name(self):
        self.made()
        self.api("/api/meeting/class", self.ids(meeting_class="commercial"))
        self.assertIn("Comercial", self.page(f"/p/{self.project}"))
        self.api("/api/meeting/class", self.ids(meeting_class="x"), expect=400)
        self.process(with_recording=False, meeting_class="x", expect=400)
        self.api("/api/person", {"name": "  Marta   Díaz "})
        self.assertEqual(company.person(self.data), "Marta Díaz")
        self.assertIn("Marta Díaz", self.page("/settings"))
        for wrong in (None, 3, "x" * 61, "a\u202eb"):
            self.api("/api/person", {"name": wrong}, expect=400)
        page = self.page(f"/p/{self.project}/new")
        self.assertIn('value="presale" data-class="commercial"', page)
        self.assertIn("Buscar hallazgos al terminar el informe", page)


class ImagesTest(Remembering):
    def script(self):
        return Reviewing.script(self)

    def test_deleting_the_images_says_which_findings_use_them(self):
        Reviewing.made(self)
        name = library.images(self.folder)[0].name
        item = check(RULE).findings[0] | {"frame": name}
        records.add_search(self.data, self.project, self.record(), finding.Found([item], []), label="IA", cost_usd=0,
                           unknown_usd=0, subscription=True)
        for page in (self.base, f"/p/{self.project}"):
            self.assertIn("1 hallazgo usa una de estas imágenes", self.page(page))
        self.assertIn("Ver la pantalla", self.page(f"/p/{self.project}/findings"))
        self.api("/api/images/delete", {"project": self.project, "meetings": [self.meeting]})
        page = self.page(f"/p/{self.project}/findings")
        self.assertNotIn("Ver la pantalla", page)
        self.assertIn(RULE["quote"], page)


class ChatGPTFindingsTest(Paying, Remembering):
    def script(self):
        return [lambda first, count: reply({"findings": []})(first, count)]

    def test_the_subscription_looks_and_nothing_is_paid(self):
        self.codex.change(default={"answer": summary()})
        self.made(findings="", max_cost=1.5)
        self.assertIn("tu suscripción de ChatGPT", self.page(f"{self.base}/findings"))
        data = self.searching()
        self.codex.change(default={"answer": json.dumps({"findings": [COST]})})
        job = self.wait(self.api("/api/findings/search", data)["job"])
        self.assertEqual((job["state"], job["stages"][0]["subscription"], job["spent_usd"]), ("done", True, 0), job["error"])
        self.assertEqual((self.codex.calls[-1]["images"], self.fake.requests), ([], []))

    def test_without_the_confirmation_about_training_nothing_is_sent(self):
        self.api("/api/chatgpt/training", {})
        self.assertIn("OpenAI no entrena", self.process(
            expect=400, max_cost=1.5, format="qa", findings="yes", with_recording=False)["error"])
        self.assertEqual((self.fake.requests, self.codex.calls), ([], []))


if __name__ == "__main__":
    unittest.main()
