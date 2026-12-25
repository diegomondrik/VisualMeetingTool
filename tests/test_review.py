"""Tests for reviewing a stretch of a meeting and correcting its report
(WI-3.0.0-6)."""

import contextlib
import json
import re
import tempfile
import time
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

import docx
import numpy as np

from meetingtool import spending, texts
from meetingtool.app import company, library, reviews
from meetingtool.projects import store
from meetingtool.report import document
from meetingtool.review import ReviewError, proposal, search, stretch, versions
from meetingtool.summary import providers, qa, writer
from tests import test_qa, test_summary
from tests.test_app import Processing
from tests.test_chatgpt import Paying
from tests.test_frames import SLIDES, write_video
from tests.test_reading import answer_for

REPORT = """**Aviso de arriba**

## Validación de facturas

- El importe se valida al cargar la factura.
- La carga la hace Ana.

## Límites

| Tipo | Límite |
|---|---|
| Compra | 500 |

## Próximos pasos

- Juan manda el detalle el viernes."""
TURNS = [(5, "Ana Pérez", "Les muestro cómo cargamos una factura."),
         (60, "Ana Pérez", "Este importe se valida cuando cargás la factura."),
         (100, "Luis Gómez", "¿Y la aprobación de Finanzas cuándo se pide?"),
         (400, "Luis Gómez", "La factura que no valida vuelve a compras."),
         (900, "Ana Pérez", "Pasemos a los depósitos.")]
SCREENS = (stretch.Screen(31.0, b"one"), stretch.Screen(62.5, b"two"))


def answer(**fields):
    return test_summary.answer(json.dumps({
        "found": True, "from_line": 1, "to_line": 1, "after": "- El importe (USD 8.350) se valida al cargar la factura.",
        "screen": 2, "screen_text": "Importe USD 8.350", "quote": "Este importe se valida cuando cargás",
        "note": "El importe solo se vio en pantalla.", "why_not": ""} | fields))


def asked(section=0, start=0, end=180):
    return proposal.Asked("¿Cuál es el importe?", versions.sections(REPORT)[section], start, end, 60)


class AlertLinesTest(unittest.TestCase):
    TEXT = ("RECORDING: complete\nUNSEEN: [00:32:10] | Decisiones | Dicen «este importe» y no se sabe cuál es.\n"
            "- **UNSEEN: 41:00 | Riesgos | Un aviso que nadie explica.**\n\n## Decisiones\n\nTexto.\n")

    def test_they_are_taken_out_of_the_text(self):
        alerts, text = writer.take_alert_lines(self.TEXT)
        self.assertEqual(alerts, [
            {"second": 1930, "section": "Decisiones", "text": "Dicen «este importe» y no se sabe cuál es."},
            {"second": 2460, "section": "Riesgos", "text": "Un aviso que nadie explica."}])
        self.assertEqual(text, "RECORDING: complete\n\n## Decisiones\n\nTexto.\n")

    def test_one_badly_written_goes_too_and_says_nothing(self):
        self.assertEqual(writer.take_alert_lines("UNSEEN: something\n## A\n"), ([], "## A\n"))
        self.assertEqual(writer.take_alert_lines("## A\nLo UNSEEN: queda\n")[1], "## A\nLo UNSEEN: queda\n")

    def test_the_summary_asks_for_them_with_the_screen_and_without_it(self):
        turns = [(4, "Ana", "Hola")]
        for alone in (False, True):
            self.assertIn("UNSEEN: [HH:MM:SS]", writer.build_prompt(turns, "", "es", conversation_only=alone))

    def test_a_name_of_a_frame_in_one_does_not_refuse_the_summary(self):
        text = "UNSEEN: 0:05 | Decisiones | [frame_999_t00-00-05.jpg]\n" + test_summary.summary_text("es")
        self.assertIn("UNSEEN", writer.check_summary(test_summary.answer(text), writer.required_headings("es"), "es", set()))


class EarlierTest(unittest.TestCase):
    TRANSCRIPT = qa.Transcript.read([(772, "Ana", "Hay dos depósitos que incluir, eso es seguro."),
                                     (2835, "Luis", "No, perdón, son tres depósitos.")], "")
    EARLIER = {"correction": "perdón, son tres depósitos", "speaker": "Ana", "minute": "0:12:52", "corrected": "0:47:15",
               "quote": "dos depósitos que incluir"}

    def test_what_was_said_before_is_kept_with_who_and_when(self):
        self.assertEqual(qa.check_earlier(self.EARLIER, self.TRANSCRIPT),
                         {"text": "dos depósitos que incluir", "speaker": "Ana", "minute": 772, "corrected": 2835})

    def test_what_does_not_hold_is_left_out(self):
        for wrong in (None, "x", {}, {"quote": 3}, {"speaker": "Marta"}, {"speaker": "Luis"},
                      {"quote": "97 depósitos que incluir"}, {"corrected": "0:20:00"}, {"correction": "son cinco depósitos"},
                      {"corrected": "0:12:52", "correction": "dos depósitos"}, {"corrected": "0:12:55", "correction": "dos depósitos"}, {"quote": "cinco depósitos en Rosario mismo"},
                      {"minute": "0:50:00"}, {"corrected": "x"}, {"quote": "dos"}):
            item = self.EARLIER | wrong if isinstance(wrong, dict) and wrong else wrong
            self.assertIsNone(qa.check_earlier(item, self.TRANSCRIPT), wrong)

    def test_the_register_shows_both(self):
        question = qa.Question("P1", "¿Cuántos depósitos?", "Luis", 760, 2835, [("Luis", "Son tres.")], "q", "", "", "",
                               "resolved", False, "", qa.check_earlier(self.EARLIER, self.TRANSCRIPT))
        text = qa.render([question], {}, {}, "es")
        self.assertIn("  - **Luis:** Son tres.\n- **Antes se había dicho:** «dos depósitos que incluir» (Ana, 12:52); se corrigió en 47:15.",
                      text)
        question.earlier = None
        self.assertNotIn("Antes se había dicho", qa.render([question], {}, {}, "es"))


class RegisterFieldsTest(unittest.TestCase):
    def test_a_field_that_is_not_text_is_refused_and_does_not_stop_the_run(self):
        with self.assertRaises(qa.QAError) as caught:
            qa.check_question({"question": 5}, 1, EarlierTest.TRANSCRIPT, (0, 10))
        self.assertIn("question", str(caught.exception))


class SearchTest(unittest.TestCase):
    def test_it_finds_the_moments_whatever_the_form_of_the_word(self):
        found = search.moments(TURNS, "detallá la validación de facturas")
        self.assertEqual([one.second for one in found], [60, 400])
        self.assertEqual(found[0].speaker, "Ana Pérez")

    def test_nothing_to_look_for(self):
        for question in ("", "de la que", "helicópteros"):
            self.assertEqual(search.moments(TURNS, question), [])
        self.assertEqual(search.moments([], "factura"), [])

    def test_no_more_than_a_few_and_apart(self):
        turns = [(second, "", "factura") for second in range(0, 2000, 20)]
        found = search.moments(turns, "factura")
        self.assertEqual(len(found), search.MOST)
        self.assertTrue(all(after.second - before.second >= search.APART for before, after in zip(found, found[1:])))

    def test_the_section_it_belongs_to(self):
        sections = versions.sections(REPORT)
        self.assertEqual(search.section(sections, "validar el importe"), 0)
        self.assertEqual(search.section(sections, "límite de compra"), 1)
        self.assertEqual(search.section(sections, "helicópteros"), 0)


class StretchTest(unittest.TestCase):
    def test_a_screen_that_lasts_two_seconds_is_seen_and_a_camera_is_not(self):
        base = np.full((stretch._HEIGHT, stretch._WIDTH), 200, np.int16)
        random = np.random.default_rng(1)
        seconds, greys = [], []
        for number in range(80):
            grey = base.copy()
            grey[0:30, 280:320] = random.integers(0, 255, (30, 40))
            if 40 <= number < 44:
                grey[80:100, 100:200] = 20
            seconds.append(number * stretch.STEP)
            greys.append(grey)
        self.assertEqual(stretch.changed(seconds, greys), [0, 40, 44])

    def test_a_still_stretch_shows_one_now_and_then_and_a_busy_one_no_more_than_the_most(self):
        still = [np.zeros((stretch._HEIGHT, stretch._WIDTH), np.int16)] * 240
        self.assertEqual(len(stretch.changed([number * 0.5 for number in range(240)], still)), 3)
        busy = [np.full((stretch._HEIGHT, stretch._WIDTH), number % 2 * 255, np.int16) for number in range(19)]
        moving = busy * 3
        self.assertLessEqual(len(stretch.changed([number * 0.5 for number in range(57)], moving)), stretch.MOST_SCREENS)

    def test_a_screen_half_way_through_a_change_is_not_one(self):
        shades = [0] * 10 + [60, 120, 180] + [240] * 10
        greys = [np.full((stretch._HEIGHT, stretch._WIDTH), shade, np.int16) for shade in shades]
        self.assertEqual(stretch.changed([number * 0.5 for number in range(len(greys))], greys), [0, 13])

    def test_a_recording_with_a_frame_only_when_something_changes(self):
        import av
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "v.mp4"
            tenth = Fraction(1, 10)
            with av.open(str(video), "w") as made:
                stream = made.add_stream("libx264", rate=10)
                stream.width, stream.height, stream.pix_fmt = 320, 180, "yuv420p"
                stream.codec_context.max_b_frames = 0
                for second, shade in ((0, 0), (100, 90), (400, 180), (401, 250)):
                    frame = av.VideoFrame.from_ndarray(np.full((180, 320, 3), shade, np.uint8), format="rgb24")
                    frame = frame.reformat(format="yuv420p")
                    frame.pts, frame.time_base = second * 10, tenth
                    made.mux(stream.encode(frame))
                made.mux(stream.encode())
            self.assertEqual([one.second for one in stretch.screens(video, 50, 230)][:2], [50, 95])
            self.assertEqual([one.second for one in stretch.screens(video, 150, 190)], [150])
            self.assertIsNotNone(stretch.image_at(video, 150))

    def test_the_stretch_around_a_moment_and_a_wider_one(self):
        self.assertEqual(stretch.around(1935), (1870, 2050))
        self.assertEqual(stretch.around(20), (0, 180))
        self.assertEqual(stretch.wider(1870, 2050), (1810, 2110))
        self.assertIsNone(stretch.wider(0, 300))

    def test_the_video_is_looked_at_only_there_and_with_the_difference(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "v.mp4"
            write_video(video, [(SLIDES["A"], 4, False), (SLIDES["B"], 4, False), (SLIDES["C"], 4, False)])
            found = stretch.screens(video, 1, 11)
            self.assertEqual([round(one.second) for one in found], [1, 4, 8])
            self.assertTrue(all(one.jpeg[:2] == b"\xff\xd8" for one in found))
            self.assertEqual([round(one.second) for one in stretch.screens(video, 11, 21, offset=-10)], [11, 14, 18])
            self.assertEqual(stretch.screens(video, 100, 200), [])
            self.assertIsNotNone(stretch.image_at(video, 5))
            self.assertIsNone(stretch.image_at(video, 500))


class CheckTest(unittest.TestCase):
    def check(self, section=0, turns=TURNS[:3], **fields):
        return proposal.check_answer(answer(**fields), asked(section), turns, SCREENS, "es")

    def test_a_good_one(self):
        found = self.check()
        self.assertEqual((found["state"], found["before"], found["quote_second"], found["speaker"], found["screen"]),
                         ("proposed", "- El importe se valida al cargar la factura.", 60, "Ana Pérez", 2))

    def test_what_cannot_be_known_is_an_answer(self):
        self.assertEqual(self.check(found=False, why_not="Lo tapa otra ventana."),
                         {"state": "unread", "why_not": "Lo tapa otra ventana."})

    def test_what_is_wrong_is_refused(self):
        for key, fields in {
            "review.answer.why_not": {"found": False},
            "review.answer.shape": {"found": "yes"},
            "review.answer.number": {"screen": 3},
            "review.answer.lines": {"from_line": 0, "to_line": 2},
            "review.answer.nothing": {"after": "- El importe se valida al cargar la factura."},
            "review.answer.figure": {"after": "- El importe (USD 9.999) se valida al cargar la factura."},
            "review.answer.link": {"after": "- El importe está en [el anexo](https://example.com/x)."},
            "review.answer.quote": {"quote": "el importe lo define siempre Finanzas"},
            "review.answer.no_source": {"quote": "", "screen_text": ""},
            "review.answer.format": {"after": "## Otra sección\n- Texto"},
        }.items():
            with self.subTest(key=key), self.assertRaises(qa.QAError) as caught:
                self.check(**fields)
            self.assertEqual(caught.exception.message.key, key)
        with self.assertRaises(qa.QAError):
            self.check(after="- Texto [frame_001_t00-00-01.jpg]")

    def test_a_date_or_a_year_nobody_gave_is_refused(self):
        for after in ("- El importe se valida desde el 3 de marzo.", "- El importe (USD 8.350) rige desde 2031."):
            with self.assertRaises(qa.QAError) as caught:
                self.check(after=after)
            self.assertEqual(caught.exception.message.key, "review.answer.figure")
        with self.assertRaises(qa.QAError):
            self.check(after="- Rige desde el 3 de marzo de 2019.", screen_text="Rige desde el 3 de marzo")

    def test_what_nobody_said_is_told_by_the_program(self):
        self.assertEqual(self.check(note="")["only_screen"], ["8.350"])
        self.assertEqual(self.check(after="- El importe se valida al cargarla.")["only_screen"], [])

    def test_an_address_or_a_time_nobody_gave(self):
        for wrong in ("evil.example/x", "ftp://evil.example", "\\\\evil\\share", "pagos@evil.example"):
            with self.assertRaises(qa.QAError, msg=wrong) as caught:
                self.check(after=f"- El importe se valida en {wrong}.")
            self.assertEqual(caught.exception.message.key, "review.answer.link")
        with self.assertRaises(qa.QAError):
            self.check(after="- El importe se valida hasta las 18:30.")
        found = self.check(after="- El importe se valida hasta las 18:30.", screen_text="Cierre 18:30")
        self.assertEqual(found["only_screen"], ["18:30"])
        for address in ("www.portal.example", "https://portal.example/a", "compras@portal.example"):
            for end in ("", ".", ","):
                found = self.check(after=f"- El importe se valida en {address}{end}", screen_text=f"Portal {address}")
                self.assertEqual(found["only_screen"], [address])

    def test_looking_for_addresses_takes_no_time(self):
        started = time.monotonic()
        for long in ("a" * 20000, "a." * 10000, "a@" * 10000, "a-" * 10000):
            proposal._links(long)
        self.assertLess(time.monotonic() - started, 2)

    def test_characters_nobody_sees_do_not_join_two_figures(self):
        for hidden in ("\u200b", "\u2060", "\u200e", "\u034f"):
            with self.assertRaises(qa.QAError, msg=repr(hidden)):
                self.check(after=f"- Son 8{hidden}350 dólares.", screen_text="8 personas y 350 facturas")

    def test_no_line_end_brings_a_heading_in_and_nothing_that_cannot_be_saved(self):
        for end in ("\u2028", "\u2029", "\x85", "\x0b", "\x0c", "\x1c", "\r"):
            with self.assertRaises(qa.QAError, msg=repr(end)):
                self.check(after=f"- El importe se valida.{end}## Decisiones falsas")
            with self.assertRaises(ReviewError, msg=repr(end)):
                versions.check_body(f"uno{end}# dos", None, ())
        self.assertEqual(self.check(after="- El \ud800importe \x01se valida.")["after"], "- El importe se valida.")

    def test_a_nested_line_keeps_its_place_and_a_row_its_columns(self):
        nested = versions.Section(0, 2, "P1", "- **Respuesta:**\n  - **Ana:** No se sabe.", 0, 2)
        with mock.patch.object(proposal.versions, "sections", return_value=[nested]):
            found = self.check(from_line=2, to_line=2, after="- **Ana:** USD 8.350.")
        self.assertEqual(found["after"], "  - **Ana:** USD 8.350.")
        self.assertEqual(proposal._indented(["- X:", "  - Y"], ["  - Pendiente"]), ["  - X:", "    - Y"])
        self.assertEqual(proposal._indented([" - X:"], ["- Pendiente"]), ["- X:"])
        with self.assertRaises(qa.QAError):
            self.check(1, from_line=0, to_line=0, after="| Venta | 8.350 | USD |")
        self.check(1, from_line=0, to_line=0, after="| Venta | 8.350 |")

    def test_a_figure_read_on_no_screen_does_not_count(self):
        with self.assertRaises(qa.QAError):
            self.check(screen=0)

    def test_words_said_outside_the_stretch_do_not_count(self):
        with self.assertRaises(qa.QAError):
            self.check(turns=TURNS[:1])

    def test_a_table_keeps_its_columns(self):
        found = self.check(1, from_line=3, to_line=3, after="| Compra | 8.350 |")
        self.assertEqual(found["before"], "| Compra | 500 |")
        for after in ("| Compra | 8.350 | USD |", "- Compra: 8.350"):
            with self.assertRaises(qa.QAError):
                self.check(1, from_line=3, to_line=3, after=after)

    def test_the_request_holds_the_stretch_and_nothing_else(self):
        payload = proposal.build_payload(asked(), proposal.said_in(TURNS, 50, 180), SCREENS, "es")
        text = payload["contents"][0]["parts"][0]["text"]
        self.assertIn("1: - El importe se valida", text)
        self.assertIn("Finanzas cuándo", text)
        for other in ("depósitos", "vuelve a compras", "Límites", "viernes"):
            self.assertNotIn(other, text)
        self.assertEqual(sum("inline_data" in part for part in payload["contents"][0]["parts"]), 2)

    def test_openai_takes_the_same_request_with_a_key(self):
        payload = proposal.build_payload(asked(), TURNS[:2], SCREENS, "es")
        sent = providers.OPENAI.from_gemini("gpt-6.3-astra", payload)
        kinds = [part["type"] for part in sent["input"][0]["content"]]
        self.assertEqual(kinds, ["input_text", "input_text", "input_image", "input_text", "input_image"])
        self.assertEqual((sent["store"], sent["max_output_tokens"]), (False, proposal.MAX_OUTPUT_TOKENS))
        self.assertTrue(sent["input"][0]["content"][2]["image_url"].startswith("data:image/jpeg;base64,"))


class ApplyTest(unittest.TestCase):
    RECORD = {"section": "Validación de facturas", "section_index": 0,
              "before": "- El importe se valida al cargar la factura.", "after": "- El importe es otro."}

    def test_only_that_line_changes(self):
        self.assertEqual(proposal.apply(REPORT, self.RECORD).rstrip("\n"),
                         REPORT.replace("- El importe se valida al cargar la factura.", "- El importe es otro."))

    def test_the_screen_goes_with_it(self):
        frame = "frame_008_t00-01-02.jpg"
        self.assertIn(f"- El importe es otro. [{frame}]\n", proposal.apply(REPORT, self.RECORD, frame))
        table = self.RECORD | {"section": "Límites", "before": "| Compra | 500 |", "after": "| Compra | 900 |"}
        self.assertIn(f"| Compra | 900 [{frame}] |\n", proposal.apply(REPORT, table, frame))

    def test_adding_goes_at_the_end_of_its_section(self):
        text = proposal.apply(REPORT, self.RECORD | {"before": "", "after": "- Uno más."})
        self.assertIn("- La carga la hace Ana.\n- Uno más.\n\n## Límites", text)
        text = proposal.apply(REPORT, self.RECORD | {"before": "", "after": "Un párrafo."})
        self.assertIn("- La carga la hace Ana.\n\nUn párrafo.\n\n## Límites", text)

    def test_what_changed_meanwhile_is_said(self):
        for change in ({"before": "- Otra cosa."}, {"section": "Otra"}):
            with self.assertRaises(ReviewError):
                proposal.apply(REPORT, self.RECORD | change)


class SameWordsTest(unittest.TestCase):
    TEXT = "## Pendientes\n\n- Ana:\n- Pendiente\n- Luis:\n- Pendiente\n"

    def record(self, line):
        body = versions.sections(self.TEXT)[0].body
        return {"section": "Pendientes", "section_index": 0, "before": "- Pendiente", "after": "- Hecho",
                "line": line, "section_sha": proposal._sha(body)}

    def test_the_line_looked_at_changes_and_not_another_that_says_the_same(self):
        self.assertIn("Luis:\n- Hecho", proposal.apply(self.TEXT, self.record(4)))
        self.assertIn("Ana:\n- Hecho", proposal.apply(self.TEXT, self.record(2)))

    def test_if_the_section_changed_and_there_are_two_it_does_not_choose(self):
        with self.assertRaises(ReviewError):
            proposal.apply(self.TEXT.replace("Ana", "Eva"), self.record(4))


class VersionsTest(unittest.TestCase):
    FRAME = "frame_001_t00-00-10.jpg"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "meeting"
        self.folder.mkdir()
        from PIL import Image
        Image.new("RGB", (64, 36), (20, 90, 200)).save(self.folder / self.FRAME)
        self.text = REPORT.replace("Ana.", f"Ana. [{self.FRAME}]") + "\n"
        (self.folder / writer.OUTPUT_NAME).write_text(self.text, encoding="utf-8")
        self.build(self.folder)

    @staticmethod
    def build(folder):
        return document.build_report(folder, title="Prueba", date="2026-12-25", neutral=True)

    def save(self, text, base=1, **more):
        return versions.save(self.folder, text, "edit", base=base, build=self.build, **more)

    def words(self, path=None):
        return "\n".join(one.text for one in docx.Document(str(path or self.folder / document.OUTPUT_NAME)).paragraphs)

    def test_a_section_is_replaced_and_the_rest_stays(self):
        for section in versions.sections(self.text):
            self.assertEqual(versions.with_body(self.text, section, section.body), self.text, section.heading)
            changed = versions.with_body(self.text, section, "Nuevo.")
            self.assertEqual([one.body for one in versions.sections(changed)],
                             ["Nuevo." if one.index == section.index else one.body for one in versions.sections(self.text)])

    def test_the_one_before_is_kept(self):
        before = (self.folder / document.OUTPUT_NAME).read_bytes()
        rows = self.save(self.text.replace("viernes", "lunes"))
        self.assertEqual([(row["n"], row["kind"]) for row in rows], [(1, "original"), (2, "edit")])
        self.assertIn("lunes", self.words())
        self.assertEqual(versions.word_of(self.folder, 1).read_bytes(), before)
        self.assertEqual(versions.word_of(self.folder, 2), self.folder / document.OUTPUT_NAME)
        self.assertIsNone(versions.word_of(self.folder, 3))
        self.assertEqual((self.folder / versions.DIR / "v1.md").read_text(encoding="utf-8"), self.text)
        self.assertFalse(versions.changed_outside(self.folder, rows))
        self.assertEqual(list((self.folder / versions.DIR).glob("building-*")), [])

    def test_a_change_made_in_word_is_said(self):
        rows = self.save(self.text.replace("viernes", "lunes"))
        with open(self.folder / document.OUTPUT_NAME, "ab") as handle:
            handle.write(b"x")
        self.assertTrue(versions.changed_outside(self.folder, rows))

    def test_an_old_page_does_not_write_over_a_newer_version(self):
        self.save(self.text.replace("viernes", "lunes"))
        with self.assertRaises(ReviewError):
            self.save(self.text)
        self.assertIn("lunes", versions.read(self.folder))

    def test_what_fails_leaves_everything_as_it_was(self):
        def held():
            return {path.relative_to(self.folder).as_posix(): path.read_bytes() for path in self.folder.rglob("*")
                    if path.is_file() and versions.DIR not in path.parts}

        before = held()
        image = ("frame_002_t00-00-20.jpg", (self.folder / self.FRAME).read_bytes())
        failures = [mock.patch.object(versions.os, "replace", side_effect=PermissionError("open")),
                    mock.patch.object(versions.disk, "replace", side_effect=OSError("full")),
                    mock.patch.object(document, "build_report", side_effect=document.ReportError("report.no_summary",
                                                                                               summary="", folder=""))]
        for failure in failures:
            with self.subTest(failure=failure.attribute), failure, self.assertRaises(Exception):
                self.save(self.text.replace("viernes", "lunes"), image=image)
            self.assertEqual(held(), before)
            self.assertEqual(len(versions.listed(self.folder)), 1)

    def held(self):
        return {name: (self.folder / name).read_bytes() for name in (document.OUTPUT_NAME, writer.OUTPUT_NAME)}

    def test_a_failure_at_each_step_of_the_saving_undoes_it_and_loses_no_word(self):
        real, before = versions.disk.write_bytes, self.held()
        for step in (writer.OUTPUT_NAME, versions.RECORD):
            def replace(source, target, step=step):
                if Path(target).name == step and versions._BUILDING not in str(Path(target).parent):
                    raise OSError("full")
                return versions.os.replace(source, target)

            with self.subTest(step=step), mock.patch.object(versions.disk, "replace", replace), self.assertRaises(OSError):
                self.save(self.text.replace("viernes", "lunes"))
            if step == versions.RECORD:
                self.assertEqual(self.held(), before)  # undone at once
            versions.settle(self.folder)  # what an open file did not let undo then, at the next opening
            self.assertEqual(self.held(), before)
            self.assertFalse((self.folder / versions.DIR / versions.SAVING).exists())
        self.assertIs(versions.disk.write_bytes, real)
        self.save(self.text.replace("viernes", "lunes"))
        self.assertEqual(versions.word_of(self.folder, 1).read_bytes(), before[document.OUTPUT_NAME])

    def test_a_process_that_dies_half_way_is_undone_at_the_next_opening(self):
        before = self.held()
        for step in (writer.OUTPUT_NAME, versions.RECORD):
            def replace(source, target, step=step):
                if Path(target).name == step and versions._BUILDING not in str(Path(target).parent):
                    raise KeyboardInterrupt
                return versions.os.replace(source, target)

            with mock.patch.object(versions, "settle"), mock.patch.object(versions.disk, "replace", replace), \
                    self.assertRaises(KeyboardInterrupt):
                self.save(self.text.replace("viernes", "lunes"))
            self.assertIn("lunes", self.words())
            versions.settle(self.folder)
            self.assertEqual(self.held(), before)

    def test_a_file_that_cannot_be_read_is_undone_later(self):
        def replace(source, target):
            if Path(target).name == versions.RECORD:
                raise KeyboardInterrupt
            return versions.os.replace(source, target)

        before = self.held()
        with mock.patch.object(versions, "settle"), mock.patch.object(versions.disk, "replace", replace), \
                self.assertRaises(KeyboardInterrupt):
            self.save(self.text.replace("viernes", "lunes"))
        real = Path.read_bytes
        with mock.patch.object(Path, "read_bytes", lambda path: (_ for _ in ()).throw(PermissionError("open"))
                               if path.name == document.OUTPUT_NAME else real(path)), self.assertRaises(OSError):
            versions.settle(self.folder)
        versions.settle(self.folder)
        self.assertEqual(self.held(), before)

    def test_a_line_of_the_report_that_begins_with_that_word_stays(self):
        text = "## Risks\n\n- Unseen: the approval screen was never shown.\n- Other\n"
        self.assertEqual(writer.take_alert_lines(text), ([], text))
        found, left = writer.take_alert_lines("Unseen: [0:05] | Risks | What amount.\n" + text)
        self.assertEqual((len(found), left), (1, text))

    def test_undoing_deletes_nothing_it_cannot_give_back(self):
        word, frame = self.folder / document.OUTPUT_NAME, self.folder / self.FRAME
        (self.folder / versions.DIR).mkdir()
        (self.folder / versions.DIR / versions.SAVING).write_text(json.dumps({
            "n": 1, document.OUTPUT_NAME: versions._digest(word), writer.OUTPUT_NAME: "", "there_was": True,
            "image": [self.FRAME, "otro"]}), encoding="utf-8")
        versions.settle(self.folder)
        self.assertTrue(word.is_file() and frame.is_file())

    def test_headings_and_alert_lines_take_no_time(self):
        started = time.monotonic()
        versions.sections("# a" + " " * 20000 + "x\n# b" + "# " * 5000 + "x")
        writer.take_alert_lines("Unseen: [0:01] | a | b" + " " * 20000 + "x\n" + "\n" * 20000)
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual([one.heading for one in versions.sections("# a b ##\n## C\n### # x #  ")], ["a b", "C", "# x"])

    def test_what_was_changed_after_a_cut_is_not_written_over(self):
        def replace(source, target):
            if Path(target).name == versions.RECORD:
                raise KeyboardInterrupt
            return versions.os.replace(source, target)

        before = self.held()[document.OUTPUT_NAME]
        with mock.patch.object(versions, "settle"), mock.patch.object(versions.disk, "replace", replace), \
                self.assertRaises(KeyboardInterrupt):
            self.save(self.text.replace("viernes", "lunes"))
        (self.folder / document.OUTPUT_NAME).write_bytes(b"de la persona")
        versions.settle(self.folder)
        self.assertEqual((self.folder / document.OUTPUT_NAME).read_bytes(), b"de la persona")
        self.assertIn(before, [path.read_bytes() for path in (self.folder / versions.DIR).glob("v1-*.docx")])

    def test_images_the_person_deleted_come_from_the_word(self):
        jpeg = (self.folder / self.FRAME).read_bytes()
        (self.folder / self.FRAME).unlink()
        self.save(self.text.replace("viernes", "lunes"))
        self.assertEqual(document.embedded_frames(self.folder / document.OUTPUT_NAME), {self.FRAME: jpeg})
        self.assertFalse((self.folder / self.FRAME).exists())

    def test_an_image_added_by_hand_is_not_taken_for_the_meetings(self):
        from PIL import Image
        jpeg, word = (self.folder / self.FRAME).read_bytes(), self.folder / document.OUTPUT_NAME
        Image.new("RGB", (64, 36), (250, 0, 0)).save(self.folder / "mia.jpg")
        made = docx.Document(str(word))
        made.add_picture(str(self.folder / "mia.jpg"))
        made.save(str(word))
        (self.folder / self.FRAME).unlink()
        self.save(self.text.replace("viernes", "lunes"))
        self.assertEqual(document.embedded_frames(word), {self.FRAME: jpeg})

    def test_a_record_that_cannot_be_read_stops_the_saving(self):
        self.save(self.text.replace("viernes", "lunes"))
        (self.folder / versions.DIR / versions.RECORD).write_text("{", encoding="utf-8")
        with self.assertRaises(ReviewError):
            self.save(self.text, base=2)

    def test_what_a_section_may_hold(self):
        section = versions.sections(self.text)[0]
        self.assertEqual(versions.check_body("\r\nuno\r\n", section, ()), "uno")
        for wrong in (None, "# título", "x" * (versions.BODY_LIMIT + 1), "[frame_009_t00-00-10.jpg]", "frame_001"):
            with self.assertRaises(ReviewError):
                versions.check_body(wrong, section, {self.FRAME})
        versions.check_body(f"uno [{self.FRAME}]", section, {self.FRAME})


# ── Through the application ───────────────────────────────────────────────────

ALERT = "UNSEEN: [00:00:04] | Decisiones | Dicen «este costo» y no se sabe cuál es.\n"
FOUND = {"found": True, "from_line": 1, "to_line": 1, "after": "Texto con el costo de 1.250.", "screen": 1,
         "screen_text": "Costo 1.250", "quote": "revisamos el costo de proceso", "note": "", "why_not": ""}


def reply(data):
    """What the service answers to a review, with the tokens a short one takes."""
    said = test_summary.answer(json.dumps(data)) | {"usageMetadata": {
        "promptTokenCount": 3000, "candidatesTokenCount": 200, "thoughtsTokenCount": 0}}
    return lambda first, count: said


def summary_with_alert():
    text = test_summary.summary_text("es", "requirements")
    return text.replace("\n", "\n" + ALERT, 1)


class Reviewing(Processing):
    def script(self):
        return [lambda first, count: answer_for(first, count), test_summary.returning(summary_with_alert())]

    def made(self, **fields):
        job = self.process(**fields)
        self.assertEqual(job["state"], "done", job["error"])
        self.meeting = job["meeting"]
        self.base = f"/p/{self.project}/m/{self.meeting}"
        self.folder = library.meeting_folder(self.data, self.project, self.record())
        return job

    def record(self):
        return store.read_meeting(self.data, self.project, self.meeting)

    def ids(self, **more):
        return {"project": self.project, "meeting": self.meeting} | more

    def asking(self, **fields):
        """What the page sends for a review, with what it said of who looks and what it costs."""
        data = self.ids(**fields)
        with contextlib.suppress(texts.Failure, library.NotFound):
            meeting = reviews.open_meeting(self.data, data["project"], data["meeting"])
            data["agreed"] = reviews.agreed(self.data, meeting, reviews.choose(meeting, data), meeting.turns)
        return data

    def review(self, found=None, expect=200, **fields):
        self.fake.script = [reply(FOUND if found is None else found)]
        data = self.asking(**{"ask": "¿Cuál es el costo?", "from": "0:00", "to": "0:12"} | fields)
        answered = self.api("/api/review/start", data, expect=expect)
        return self.wait(answered["job"]) if expect == 200 else answered

    def report(self):
        return (self.folder / writer.OUTPUT_NAME).read_text(encoding="utf-8")


class ReviewTest(Reviewing):
    def test_from_the_alert_to_the_report(self):
        self.made()
        page = self.page(self.base)
        self.assertIn("Para revisar (1)", page)
        self.assertIn("no se sabe cuál es", page)
        self.assertNotIn("UNSEEN", self.report())
        confirm = self.page(f"{self.base}/review?alert=a1")
        self.assertIn("Se envía a Google", confirm)
        self.assertIn("Cuesta como mucho US$", confirm)
        self.assertRegex(confirm, r'<option value="\d+" selected>Decisiones')
        before, sent = self.report(), len(self.fake.requests)
        self.fake.script = [reply(FOUND)]
        section = re.search(r'<option value="(\d+)" selected', confirm).group(1)
        job = self.wait(self.api("/api/review/start", self.asking(alert="a1", section=section))["job"])
        self.assertEqual((job["state"], job["kind"], self.states(job)),
                         ("done", "review", [("looking", "done"), ("review", "done")]), job["error"])
        self.assertEqual(len(self.fake.requests), sent + 1)
        self.assertEqual(self.report(), before)  # nothing changes until it is accepted
        page = self.page(f"{self.base}/review/{job['review']}")
        for said in ("Ahora dice", "Texto de Decisiones", "Texto con el costo de 1.250.", "revisamos el costo de proceso"):
            self.assertIn(said, page)
        self.assertEqual(self.request("GET", f"{self.base}/review/{job['review']}/image")[1]["content-type"], "image/jpeg")
        self.assertIn("Ver la propuesta", self.page(self.base))
        self.assertEqual(self.api("/api/review/accept", self.ids(review=job["review"])), {"version": 2})
        text = self.report()
        self.assertRegex(text, r"Texto con el costo de 1\.250\. \[frame_\d{3}_t00-00-00\.jpg\]")
        self.assertEqual(re.sub(r"Texto con el costo.*", "Texto de Decisiones.", text), before)
        self.assertIn("1.250", "\n".join(one.text for one in docx.Document(str(self.folder / "summary.docx")).paragraphs))
        self.assertNotIn("Para revisar", self.page(self.base))
        self.api("/api/review/accept", self.ids(review=job["review"]), expect=400)
        self.assertEqual([row["kind"] for row in versions.listed(self.folder)], ["original", "review"])

    def test_discarding_leaves_the_report_as_it_was_and_shows_no_image(self):
        self.made()
        before = (self.report(), (self.folder / "summary.docx").read_bytes())
        job = self.review()
        self.api("/api/review/discard", self.ids(review=job["review"]))
        self.assertEqual((self.report(), (self.folder / "summary.docx").read_bytes()), before)
        self.assertEqual(list((self.folder / proposal.DIR).glob("*.jpg")), [])
        self.assertIn("Descartaste", self.page(f"{self.base}/review/{job['review']}"))

    def test_what_cannot_be_read_is_not_guessed(self):
        self.made()
        job = self.review({"found": False, "from_line": 0, "to_line": 0, "after": "", "screen": 0, "screen_text": "",
                           "quote": "", "note": "", "why_not": "El aviso está tapado."}, alert="a1")
        page = self.page(f"{self.base}/review/{job['review']}")
        self.assertIn("No se pudo saber", page)
        self.assertIn("El aviso está tapado.", page)
        self.assertNotIn("Aceptar", page)
        self.assertIn("ya se miró y no se pudo saber", self.page(self.base))

    def test_an_invented_figure_twice_fails_and_changes_nothing(self):
        self.made()
        before = self.report()
        wrong = reply(FOUND | {"after": "Texto con el costo de 7.777."})
        self.fake.script = [wrong, wrong]
        job = self.wait(self.api("/api/review/start", self.asking(**{"ask": "costo", "from": "0:00", "to": "0:12"}))["job"])
        self.assertEqual(job["state"], "failed")
        self.assertIn("7.777", job["error"])
        self.assertEqual((self.report(), [one["state"] for one in proposal.listed(self.folder)]), (before, ["failed"]))
        self.assertIn("Tramos que ya se miraron: 1", self.page(self.base))  # it was paid
        self.assertIn("Para revisar (1)", self.page(self.base))
        self.assertIn("7.777", json.dumps(self.fake.requests[-1]["body"]))  # the retry says why

    def test_it_is_counted_in_the_month_and_told_in_the_meeting(self):
        self.made()
        before = spending.month(self.data)[self.project]
        self.review()
        after = spending.month(self.data)[self.project]
        self.assertGreater(after["spent"], before["spent"])
        self.assertEqual(after["paid"], before["paid"])  # the same meeting
        self.assertIn("Tramos que ya se miraron: 1", self.page(self.base))

    def test_searching_sends_nothing(self):
        self.made()
        sent = len(self.fake.requests)
        page = self.page(f"{self.base}/review?ask=el+total+de+la+columna")
        self.assertIn("Se habla de eso en un momento", page)
        self.assertIn("from=0%3A20&amp;to=3%3A20", page)
        self.assertIn("No se encontró", self.page(f"{self.base}/review?ask=helicopteros"))
        self.assertEqual(self.request("GET", f"{self.base}/review?ask=+")[0], 400)
        self.assertEqual(len(self.fake.requests), sent)

    def test_what_cannot_be_asked_is_refused_before_anything_is_sent(self):
        self.made()
        sent = len(self.fake.requests)
        for fields in ({"to": "9:00"}, {"to": "0:03"}, {"from": "x"}, {"ask": " "}, {"from": "0:12", "to": "0:00"}):
            self.review(expect=400, **fields)
        self.api("/api/review/start", self.ids(meeting="otra", ask="x"), expect=404)
        self.video.unlink()
        self.assertIn("video", self.review(expect=400)["error"])
        self.assertIn("decí dónde está", self.page(f"{self.base}/review?alert=a1"))
        self.assertEqual(len(self.fake.requests), sent)

    def test_the_difference_with_the_video_moves_what_is_shown_and_sent(self):
        self.made()
        first = self.request("GET", f"{self.base}/at?second=2")[2]
        self.api("/api/review/offset", self.ids(offset="4"))
        self.assertNotEqual(self.request("GET", f"{self.base}/at?second=2")[2], first)
        self.assertEqual(self.request("GET", f"{self.base}/at?second=500")[0], 404)
        self.assertIn("Diferencia: 4 segundos", self.page(f"{self.base}/review?alert=a1"))
        for wrong in ("x", "99999", None):
            self.api("/api/review/offset", self.ids(offset=wrong), expect=400)
        self.api("/api/review/offset", self.ids(offset=-600))
        job = self.review()
        self.assertEqual((job["state"], job["failed_stage_name"]), ("failed", "looking"))

    def test_deleting_the_images_deletes_the_reviews_too(self):
        self.made()
        self.review()
        self.api("/api/images/delete", {"project": self.project, "meetings": [self.meeting]})
        self.assertEqual(list(self.folder.rglob("reviews/*.jpg")), [])


    def test_what_changed_since_the_page_was_opened_is_shown_again_first(self):
        self.made()
        sent = len(self.fake.requests)
        data = self.asking(**{"ask": "costo", "from": "0:00", "to": "0:12"})
        self.assertIn(f'name="agreed" value="{data["agreed"]}"', self.page(f"{self.base}/review?ask=costo&from=0:00&to=0:12"))
        for agreed in ("gpt-6.3-astra True 0.00", None):
            self.assertIn("abrila de nuevo", self.api("/api/review/start", data | {"agreed": agreed}, expect=400)["error"])
        self.assertEqual(len(self.fake.requests), sent)

    def test_a_count_that_cannot_be_kept_does_not_leave_the_run_going(self):
        self.made()
        with mock.patch.object(proposal, "keep", side_effect=ValueError("x")):
            self.assertEqual(self.review()["state"], "failed")
        self.assertIsNone(self.app.runner.running())

    def test_a_record_of_a_saving_that_cannot_be_read_is_said(self):
        self.made()
        (self.folder / versions.DIR).mkdir(exist_ok=True)
        (self.folder / versions.DIR / versions.SAVING).write_text("{ cut", encoding="utf-8")
        self.assertIn("no se puede leer el registro de versiones", self.page(self.base))

    def test_the_second_try_fits_in_what_was_said_it_could_cost(self):
        self.made()
        costly = test_summary.answer(json.dumps(FOUND | {"after": "Texto con 7.777."})) | {"usageMetadata": {
            "promptTokenCount": 9000, "candidatesTokenCount": 7000, "thoughtsTokenCount": 0}}
        self.fake.script = [lambda first, count: costly, reply(FOUND)]
        job = self.wait(self.api("/api/review/start", self.asking(**{"ask": "costo", "from": "0:00", "to": "0:12"}))["job"])
        self.assertEqual(job["state"], "done", job["error"])

    def test_a_failure_after_the_version_does_not_put_it_twice(self):
        self.made()
        job = self.review(FOUND | {"from_line": 0, "to_line": 0})
        with mock.patch.object(store, "rebuild_knowledge", side_effect=OSError("full")):
            self.api("/api/review/accept", self.ids(review=job["review"]), expect=500)
        self.assertEqual(self.api("/api/review/accept", self.ids(review=job["review"])), {"version": 2})
        self.assertEqual(self.report().count("Texto con el costo de 1.250."), 1)

    def test_discarding_what_is_already_in_the_report_ends_the_accepting(self):
        self.made()
        job = self.review()
        with mock.patch.object(store, "rebuild_knowledge", side_effect=OSError("full")):
            self.api("/api/review/accept", self.ids(review=job["review"]), expect=500)
        self.api("/api/review/discard", self.ids(review=job["review"]), expect=400)
        self.assertEqual(proposal.listed(self.folder)[0]["state"], "accepted")

    def test_an_earlier_proposal_stays_when_more_minutes_find_nothing(self):
        self.made()
        first = self.review(alert="a1")
        self.review({"found": False, "from_line": 0, "to_line": 0, "after": "", "screen": 0, "screen_text": "",
                     "quote": "", "note": "", "why_not": "No se ve."}, alert="a1")
        self.assertIn(f"/review/{first['review']}", self.page(self.base))
        self.api("/api/review/accept", self.ids(review=first["review"]))
        self.assertNotIn("Para revisar", self.page(self.base))

    def test_the_page_says_what_only_the_screen_shows(self):
        self.made()
        page = self.page(f"{self.base}/review/{self.review(FOUND | {'note': ''})['review']}")
        self.assertIn("nadie lo dijo: 1.250", page)
        self.assertIn("La IA leyó en esa pantalla: «Costo 1.250»", page)


class ConversationReviewTest(Reviewing):
    def script(self):
        text = test_summary.summary_text("es", "requirements")
        for old, new in zip(writer.required_headings("es", "requirements"),
                            writer.required_headings("es", "requirements", conversation_only=True)):
            text = text.replace(f"## {old}\n", f"## {new}\n")
        return [test_summary.returning(text.replace("\n", "\n" + ALERT, 1))]

    def test_no_image_goes_until_it_is_allowed_for_that_review(self):
        company.set_reviews_mode(self.data, "auto")
        self.made(use="conversation")
        self.assertFalse(any(one["images"] for one in self.fake.requests))
        self.assertIn('name="images" value="yes" required', self.page(f"{self.base}/review?alert=a1"))
        self.assertIn("solo con la conversación", self.review(expect=400)["error"])
        self.assertFalse(any(one["images"] for one in self.fake.requests))
        self.assertEqual(self.review(images="yes")["state"], "done")
        self.assertTrue(self.fake.requests[-1]["images"])

    def test_a_record_that_cannot_be_read_does_not_give_the_permission(self):
        self.made(use="conversation")
        (self.folder / library.RUN_NAME).write_text('{"use": "conv', encoding="utf-8")
        self.assertIn("solo con la conversación", self.review(expect=400)["error"])


class AutomaticTest(Reviewing):
    def script(self):
        return [*super().script(), reply(FOUND)]

    def test_it_looks_by_itself_and_leaves_the_report_for_the_person(self):
        self.api("/api/reviews", {"reviews": "auto"})
        job = self.made()
        self.assertEqual(self.states(job)[-1], ("reviews", "done"))
        made = proposal.listed(self.folder)
        self.assertEqual([(one["by"], one["alert"], one["state"]) for one in made], [("application", "a1", "proposed")])
        self.assertNotIn("1.250", self.report())
        self.assertIn("Ver la propuesta", self.page(self.base))
        run = json.loads((self.folder / library.RUN_NAME).read_text(encoding="utf-8"))
        self.assertNotIn("reviews", [stage["name"] for stage in run["stages"]])

    def test_a_cap_that_does_not_reach_or_a_failure_leaves_the_meeting_and_the_alert(self):
        self.api("/api/reviews", {"reviews": "auto"})
        company.set_caps(self.data, spending.CAPS | {"reviews": 0.01})
        job = self.made()
        self.assertEqual((job["state"], self.states(job)[-1]), ("done", ("reviews", "skipped")))
        self.assertEqual(proposal.listed(self.folder), [])
        self.assertIn("Para revisar (1)", self.page(self.base))

    def test_an_answer_that_does_not_serve_does_not_stop_the_others_and_is_counted(self):
        self.api("/api/reviews", {"reviews": "auto"})
        wrong = reply(FOUND | {"after": "Texto con 7.777."})
        more = summary_with_alert().replace(ALERT, ALERT + ALERT.replace("04]", "09]"))
        self.fake.script = [super().script()[0], test_summary.returning(more), wrong, wrong, reply(FOUND)]
        job = self.made()
        self.assertEqual(self.states(job)[-1], ("reviews", "done"))
        self.assertEqual(sorted(one["state"] for one in proposal.listed(self.folder)), ["failed", "proposed"])
        self.assertIn("Tramos que ya se miraron: 2", self.page(self.base))

    def test_it_is_only_when_the_person_chose_so(self):
        self.assertEqual(company.reviews_mode(self.data), "ask")
        self.assertNotIn("reviews", dict(self.states(self.made())))
        self.api("/api/reviews", {"reviews": "x"}, expect=400)


class ChatGPTReviewTest(Paying, Reviewing):
    def script(self):
        return [lambda first, count: answer_for(first, count)]

    def test_the_subscription_looks_and_nothing_is_paid(self):
        self.codex.change(default={"answer": summary_with_alert()})
        self.made(max_cost=1.5)
        self.assertIn("tu suscripción de ChatGPT", self.page(f"{self.base}/review?alert=a1"))
        self.codex.change(default={"answer": json.dumps(FOUND)})
        spent = spending.month(self.data)[self.project]["spent"]
        job = self.wait(self.api("/api/review/start", self.asking(**{"ask": "costo", "from": "0:00", "to": "0:12"}))["job"])
        self.assertEqual(job["state"], "done", job["error"])
        self.assertTrue(job["stages"][1]["subscription"])
        self.assertEqual(spending.month(self.data)[self.project]["spent"], spent)
        self.assertTrue(self.codex.calls[-1]["images"])


class TrainingTest(Paying, Reviewing):
    """Google writes the register, and ChatGPT looks at its stretches."""

    def test_a_register_looked_at_by_chatgpt_needs_the_confirmation_too(self):
        self.api("/api/reviews", {"reviews": "auto"})
        self.api("/api/chatgpt/training", {})
        self.assertIn("OpenAI no entrena", self.process(expect=400, max_cost=1.5, format="qa")["error"])
        self.assertEqual((self.fake.requests, self.codex.calls), ([], []))
        self.assertIn("envía a OpenAI las pantallas", self.page("/settings"))


class RegisterEditTest(Reviewing):
    transcript_blocks = test_qa.SPANISH

    def script(self):
        return [test_qa.json_answer(test_qa.verbal())]

    def test_a_corrected_agreement_reaches_the_project(self):
        self.made(with_recording=False, format="qa")
        before, text = self.record(), self.report()
        language = reviews.language_of(text)
        self.assertEqual((before["summary"], before["key_points"]), qa.remembered(text, language))
        label = f"- **{qa.LABELS[language]['agreement']}:** "
        section = next(one for one in versions.sections(text) if label in one.body)
        body = re.sub(re.escape(label) + ".*", label + "Lo que se corrigió a mano.", section.body)
        self.api("/api/report/section", self.ids(section=section.index, version=1, body=body))
        self.assertIn("Lo que se corrigió a mano.", self.record()["key_points"])
        self.assertIn("Lo que se corrigió a mano.", store.knowledge_context(self.data, self.project))


class EditTest(Reviewing):
    def edit(self, section=0, version=1, body="Lo escribió una persona.", expect=200):
        return self.api("/api/report/section", self.ids(section=section, version=version, body=body), expect=expect)

    def test_what_is_written_reaches_the_word_and_the_project_with_no_ai(self):
        self.made()
        sent = len(self.fake.requests)
        self.assertEqual(self.edit(), {"version": 2})
        self.assertEqual(len(self.fake.requests), sent)
        self.assertIn("Lo escribió una persona.", "\n".join(
            one.text for one in docx.Document(str(self.folder / "summary.docx")).paragraphs))
        self.assertEqual(self.record()["summary"], "Lo escribió una persona.")
        self.assertIn("Lo escribió una persona.", self.page(f"/p/{self.project}"))
        page = self.page(f"{self.base}/edit")
        for said in ("2 (actual)", "Lo corregiste vos", "El informe original"):
            self.assertIn(said, page)
        self.edit(version=1, body="Otra.", expect=400)
        self.assertEqual(self.edit(version=2), {"version": 2})  # nothing changed: no new version

    def test_what_is_left_empty_is_forgotten_by_the_project(self):
        self.made()
        text = self.report()
        for number, heading in enumerate((writer.SECTIONS["es"][0], writer.KEY_POINTS["es"]), start=1):
            section = next(one.index for one in versions.sections(text) if one.heading == heading)
            self.edit(section=section, version=number, body="")
        self.assertEqual((self.record()["summary"], self.record()["key_points"]), ("", []))

    def test_key_points_written_without_a_dash_are_known_too(self):
        self.made()
        section = next(one.index for one in versions.sections(self.report()) if one.heading == writer.KEY_POINTS["es"])
        self.edit(section=section, body="1. Uno.\n2. Dos.")
        self.assertEqual(self.record()["key_points"], ["Uno.", "Dos."])

    def test_the_page_edits_one_section_and_shows_what_it_holds_as_text(self):
        self.made()
        self.edit(body="<script>alert(1)</script> & **negrita**")
        page = self.page(f"{self.base}/edit?section=0")
        self.assertIn("\n&lt;script&gt;alert(1)&lt;/script&gt; &amp; **negrita**</textarea>", page)
        self.assertNotIn("<script>alert", page)
        self.assertEqual(self.request("GET", f"{self.base}/edit?section=999")[0], 200)

    def test_each_version_opens_its_word(self):
        self.made()
        self.edit()
        for number, name in (("1", "v1.docx"), ("2", "summary.docx")):
            self.api("/api/open", {"target": f"{self.project}/{self.meeting}/{number}"})
            self.assertEqual(self.opened[-1].name, name)
        for wrong in ("3", "0", "x", "../1"):
            self.api("/api/open", {"target": f"{self.project}/{self.meeting}/{wrong}"}, expect=404)

    def test_addresses_that_are_not_there(self):
        self.made()
        for path in ("review/0123456789abcdef", "review/..%2f..", "review/x/image", "at", "at?second=x", "edit/1"):
            self.assertEqual(self.request("GET", f"{self.base}/{path}")[0], 404, path)
