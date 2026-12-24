"""Tests for WI-3.0.0-3: a meeting from its conversation alone, where its video is, and deleting its images.
The meetings, the videos and the model's answers are invented here; no network, no key."""

import json
import os
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from meetingtool.app import jobs, library, media
from meetingtool.projects import store
from meetingtool.report import document
from meetingtool.summary import qa, writer
from tests import test_qa, test_summary
from tests.test_app import Processing, ScreensTest
from tests.test_chatgpt import OPENAI_KEY, QUOTA, Paying
from tests.test_proveedores import openai_answer
from tests.test_reading import answer_for

ES = "es"


def conversation_summary(language=ES, meeting_type="requirements"):
    """A summary as the model writes it with the conversation alone."""
    text = test_summary.summary_text(language, meeting_type)
    seen = f"## {writer.SECTIONS[language][writer.SCREEN_SECTION]}"
    assert seen in text
    return text.replace(seen, f"## {writer.UNSEEN_HEADING[language]}")


# ── AC01: the conversation alone ─────────────────────────────────────────────

class ConversationPromptTest(unittest.TestCase):
    def test_the_request_holds_nothing_of_the_screen(self):
        turns = [(0, "Ana", "este valor de acá")]
        for language in writer.SECTIONS:
            for kind in (None, *writer.MEETING_TYPES):
                prompt = writer.build_prompt(turns, "[FRAME 1] SECRET", language, kind, conversation_only=True)
                self.assertNotIn("SECRET", prompt)
                self.assertNotIn(writer.FRAME_RULE, prompt)
                self.assertNotIn("WHAT WAS READ IN EACH FRAME", prompt)
                self.assertNotIn(f"## {writer.SECTIONS[language][writer.SCREEN_SECTION]}\n", prompt)
                self.assertIn(f"## {writer.UNSEEN_HEADING[language]}\n", prompt)
                self.assertIn(writer.UNSEEN_MARK[language], prompt)

    def test_with_the_screen_the_request_is_the_one_before(self):
        turns = [(0, "Ana", "hola")]
        prompt = writer.build_prompt(turns, "read", ES)
        self.assertIn(writer.FRAME_RULE, prompt)
        self.assertNotIn(writer.UNSEEN_HEADING[ES], prompt)
        self.assertNotIn("conversation alone", prompt)


class ConversationRunTest(Processing):
    def script(self):
        return [test_summary.returning(conversation_summary())]

    def test_with_a_video_none_of_it_is_opened_or_sent_and_its_place_is_kept(self):
        with mock.patch("meetingtool.frames.extract.extract_frames") as extract:
            job = self.process(use="conversation")
        self.assertEqual(job["state"], "done", job["error"])
        extract.assert_not_called()
        self.assertEqual(self.states(job), [("frames", "skipped"), ("reading", "skipped"), ("summary", "done"),
                                            ("report", "done")])
        self.assertEqual([r["images"] for r in self.fake.requests], [[]])
        record = store.list_meetings(self.data, self.project)[0]
        folder = self.data / self.project / record["folder"]
        self.assertEqual(library.images(folder), [])
        self.assertEqual(Path(record["recording"]), self.video)
        text = (folder / writer.OUTPUT_NAME).read_text(encoding="utf-8")
        self.assertTrue(text.startswith("**Este resumen se hizo solo con la conversación"), text[:200])
        self.assertTrue((folder / document.OUTPUT_NAME).is_file())
        page = self.page(f"/p/{self.project}/m/{record['id']}")
        self.assertIn("Solo conversación", page)
        self.assertIn("Esta reunión no guardó imágenes", page)

    def test_without_a_video_the_summary_is_made_too(self):
        job = self.process(with_recording=False, use="conversation")
        self.assertEqual(job["state"], "done", job["error"])
        record = store.list_meetings(self.data, self.project)[0]
        self.assertEqual(record["recording"], "")
        self.assertIn("no sabe dónde está el video", self.page(f"/p/{self.project}/m/{record['id']}"))

    def test_it_needs_no_gemini_key_unless_gemini_writes_it(self):
        self.keys.key = None
        self.process(use="conversation", expect=400)  # Gemini is this test's writer
        request = {"format": "summary", "use": "conversation", "payment": "keys", "model": "gpt-6.1-sol"}
        with self.assertRaises(jobs.JobError) as refused:
            self.app.runner.start(request)
        self.assertIn("OpenAI", refused.exception.text(ES))

    def test_the_screen_without_a_video_and_an_unknown_use_are_refused(self):
        for fields, said in (({"use": "screen"}, "hace falta el video"), ({"use": "all"}, "no se puede usar"),
                             ({"use": "screen", "format": "qa"}, "hace falta el video")):
            self.assertIn(said, self.process(with_recording=False, expect=400, **fields)["error"])
        self.assertEqual(self.fake.requests, [])


class NamedFrameTest(Processing):
    def script(self):
        named = conversation_summary().replace(f"## {writer.UNSEEN_HEADING[ES]}\n",
                                               f"## {writer.UNSEEN_HEADING[ES]}\n[frame_001_t00-00-01.jpg]\n")
        return [test_summary.returning(named), test_summary.returning(named)]

    def test_a_summary_of_the_conversation_that_names_an_image_is_refused(self):
        job = self.process(use="conversation")
        self.assertEqual((job["state"], job["failed_stage_name"]), ("failed", "summary"))
        first, second = (r["body"]["contents"][0]["parts"][0]["text"] for r in self.fake.requests)
        self.assertNotIn(writer.NO_FRAME_ADVICE, first)
        self.assertIn(writer.NO_FRAME_ADVICE, second)
        self.assertNotIn("Name only frames whose label", second)


class RegisterTest(Processing):
    transcript_blocks = test_qa.SPANISH

    def script(self):
        return [test_qa.json_answer(test_qa.verbal())]

    def test_a_register_of_the_conversation_says_so(self):
        job = self.process(use="conversation", format="qa")
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual([r["images"] for r in self.fake.requests], [[]])
        record = store.list_meetings(self.data, self.project)[0]
        text = (self.data / self.project / record["folder"] / writer.OUTPUT_NAME).read_text(encoding="utf-8")
        self.assertTrue(text.startswith("**Este registro se hizo solo con la conversación"), text[:200])

    def test_an_answer_that_relied_on_the_screen_is_marked(self):
        question = SimpleNamespace(id="P1", question="¿Cuánto?", start=0, end=9, status="resolved", asked_by="Ana",
                                   answers=[("Bruno", "este de acá")], agreement="", pending="", deadline="",
                                   screen=True, screen_quote="este de acá")
        self.assertIn("no verificado: no se miró la pantalla", qa.render([question], {}, {}, ES, True))
        self.assertIn("sin imagen disponible", qa.render([question], {}, {}, ES))


class PausedConversationTest(Paying):
    """The quota runs out in a run of the conversation alone."""

    def setUp(self):
        super().setUp()
        self.keys.save(OPENAI_KEY, "VisualMeetingTool/openai")

    def paused(self):
        self.codex.change(script=[{"fail": QUOTA}], default={"answer": conversation_summary()})
        job = self.start(use="conversation")
        self.assertEqual(job["state"], "paused", job["error"])
        self.assertLess(self.app.runner.jobs[job["id"]].pause["worst_usd"], 1.0)
        return job

    def test_it_goes_on_with_the_plan_and_google_is_never_asked(self):
        job = self.paused()
        self.api("/api/job/decide", {"job": job["id"], "choice": "again"})
        job = self.wait(job["id"])
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(self.fake.requests, [])
        self.assertTrue(all(call["images"] == [] for call in self.codex.calls))

    def test_it_can_end_with_the_persons_key(self):
        self.openai.default = lambda body: openai_answer(conversation_summary())
        job = self.paused()
        self.api("/api/job/decide", {"job": job["id"], "choice": "key"})
        job = self.wait(job["id"])
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(len(self.openai.requests), 1)
        self.assertEqual(self.fake.requests, [])


class PausedConversationChatGPTTest(PausedConversationTest):
    payment = "chatgpt"


class FingerprintTest(Processing):
    def test_what_a_run_with_the_screen_kept_is_not_taken_by_one_without(self):
        request = {"project": "p", "format": "summary", "transcript": self.transcript}
        screen, alone = (jobs.request_fingerprint(request | {"use": use}) for use in jobs.USES)
        self.assertNotEqual(screen, alone)
        self.assertEqual(jobs.request_fingerprint(request), screen)  # one kept before 3.0.0 still matches
        register = request | {"format": "qa"}
        self.assertEqual(jobs.request_fingerprint(register | {"use": "conversation"}),
                         jobs.request_fingerprint(register))


# ── AC02: the video stays where it is ────────────────────────────────────────

class VideoIsNeverTouchedTest(Processing):
    def script(self):
        return [lambda first, count: answer_for(first, count),
                test_summary.returning(test_summary.summary_text(ES, "requirements"))]

    def test_a_run_reads_the_video_where_it_is_and_remembers_it(self):
        before = (self.video.read_bytes(), self.video.stat().st_mtime_ns)
        seen = []
        real = __import__("meetingtool.frames.extract", fromlist=["extract_frames"]).extract_frames

        def extract(path, *args, **kwargs):
            seen.append(Path(path))
            return real(path, *args, **kwargs)

        with mock.patch("meetingtool.frames.extract.extract_frames", side_effect=extract):
            job = self.process()
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(seen, [self.video])
        self.assertEqual((self.video.read_bytes(), self.video.stat().st_mtime_ns), before)
        record = store.list_meetings(self.data, self.project)[0]
        self.assertEqual(record["recording_file"], media.signature(self.video))
        self.assertIn("Está en su lugar", self.page(f"/p/{self.project}/m/{record['id']}"))

    def test_a_failed_run_and_a_refused_one_leave_the_video(self):
        with mock.patch("meetingtool.frames.extract.extract_frames", side_effect=OSError("disk")):
            self.assertEqual(self.process()["state"], "failed")
        self.assertTrue(self.video.is_file())
        self.process(expect=400, title=" ")
        self.assertTrue(self.video.is_file())

    def test_a_video_gone_before_the_run_starts_is_said(self):
        chosen = self.app.videos.add(self.video)
        self.video.rename(self.tmp / "moved.mp4")
        self.assertIn("no se encuentra el video", self.process(with_recording=False, expect=400,
                                                               recording=chosen)["error"])

    def test_a_video_in_a_folder_the_application_clears_is_refused_and_stays(self):
        for folder in (self.data / media.UPLOADS_DIR, self.data / self.project / library.PROCESSING_DIR / "x",
                       self.data / self.project / library.RESULTS_DIR / "x"):
            folder.mkdir(parents=True, exist_ok=True)
            inside = folder / "Video.mp4"
            inside.write_bytes(b"x")
            self.app.videos.choose = lambda title, inside=inside: str(inside)
            self.assertIn("carpeta de trabajo", self.api("/api/video/choose", expect=400)["error"])
            self.assertIn("carpeta de trabajo", self.process(with_recording=False, expect=400,
                                                             recording=self.app.videos.add(inside))["error"])
            self.assertTrue(inside.is_file())
        with mock.patch("os.path.realpath", lambda path: str(Path("Z:/another/place") / Path(path).name)):  # a junction
            with self.assertRaises(media.MediaError):
                media.check_place(self.data, inside)
        elsewhere = self.data / "videos" / "Video.mp4"
        elsewhere.parent.mkdir()
        elsewhere.write_bytes(b"x")
        self.app.videos.choose = lambda title: str(elsewhere)
        self.assertTrue(self.api("/api/video/choose")["video"])

    def test_a_video_cannot_be_uploaded_nor_named_by_its_path(self):
        status, _, _ = self.request("PUT", "/api/upload?kind=recording&name=a.mp4", b"x",
                                    {"Content-Type": "application/octet-stream", "X-MeetingTool": "1"})
        self.assertEqual(status, 404)
        self.process(with_recording=False, expect=400, recording=str(self.video))


class MeetingVideoTest(ScreensTest):
    """The meeting's screen says where the video is, and finds it again."""

    def setUp(self):
        super().setUp()
        self.video = self.tmp / "a.mp4"
        self.video.write_bytes(b"0123456789")
        self.choices = []
        self.app.videos.choose = lambda title: self.choices.pop(0)
        self.meeting = self.processed["id"]

    def record(self):
        return store.read_meeting(self.data, self.project, self.meeting)

    def state(self):
        return media.video(self.record())["state"]

    def find(self, path, expect=200, address="/api/meeting/video"):
        self.choices[:] = [str(path) if path else None]
        return self.api(address, {"project": self.project, "meeting": self.meeting}, expect)

    def test_an_older_meeting_is_told_where_its_video_is_once(self):
        self.assertEqual(self.state(), "unknown")
        self.assertEqual(self.find(None), {"changed": False})
        self.assertEqual(self.state(), "unknown")
        self.find(self.video)
        self.assertEqual(self.state(), "there")
        self.assertIn(str(self.video), self.page(f"/p/{self.project}/m/{self.meeting}"))

    def test_a_wrong_pick_is_corrected_without_a_false_warning(self):
        wrong = self.tmp / "wrong.mp4"
        wrong.write_bytes(b"other")
        self.find(wrong)
        self.assertIn("Cambiar…", self.page(f"/p/{self.project}/m/{self.meeting}"))
        self.find(self.video)
        self.assertEqual(self.state(), "there")

    def used(self):
        """The meeting was processed with self.video."""
        store.change_meeting(self.data, self.project, self.meeting, recording=str(self.video),
                             recording_file=media.signature(self.video))

    def test_missing_moved_and_changed(self):
        self.used()
        page = f"/p/{self.project}/m/{self.meeting}"
        moved = self.tmp / "b.mp4"
        self.video.rename(moved)
        self.assertEqual(self.state(), "missing")
        self.assertIn("No se encuentra en", self.page(page))
        self.find(moved)
        self.assertEqual(self.state(), "there")
        moved.write_bytes(b"another video, of another size")
        self.assertEqual(self.state(), "changed")
        self.assertIn("El archivo cambió", self.page(page))
        self.find(moved, address="/api/meeting/video/same")
        self.assertEqual(self.state(), "there")

    def test_a_video_of_another_size_is_not_taken_for_the_same_silently(self):
        self.used()
        other = self.tmp / "other.mp4"
        other.write_bytes(b"short")
        self.find(other)
        self.assertEqual(self.state(), "changed")
        copy = self.tmp / "copy.mp4"  # the same size with another date: a copy
        copy.write_bytes(self.video.read_bytes())
        os.utime(copy, (1, 1))
        self.find(copy)
        self.assertEqual(self.state(), "there")

    def test_what_is_not_a_video_or_not_a_meeting_is_refused(self):
        text = self.tmp / "a.txt"
        text.write_text("x", encoding="utf-8")
        self.find(text, expect=400)
        self.find(self.tmp / "gone.mp4", expect=400)
        self.meeting = "no-such-meeting"
        self.find(self.video, expect=404)
        self.assertEqual(self.choices, [str(self.video)])  # no dialog was opened for it

    def test_a_new_meeting_gets_an_identifier_and_one_dialog_opens_at_a_time(self):
        self.choices[:] = [str(self.video)]
        answer = self.api("/api/video/choose")
        self.assertEqual(self.app.videos.get(answer["video"]), self.video)
        self.assertEqual(answer["path"], str(self.video))
        self.choices[:] = [None]
        self.assertEqual(self.api("/api/video/choose"), {"video": "", "path": ""})
        with self.app.videos.dialog:
            self.assertIn("ya hay una ventana", self.api("/api/video/choose", expect=400)["error"])

    def test_a_disk_that_does_not_answer_is_missing_and_does_not_hold_the_screen(self):
        self.find(self.video)
        release = threading.Event()
        self.addCleanup(release.set)
        with mock.patch.object(media, "signature", side_effect=lambda path: release.wait(30)), \
                mock.patch.object(media, "LOOK_WAIT", 0.05):
            before = threading.active_count()
            for _ in range(20):
                self.assertEqual(self.state(), "missing")
            self.assertLessEqual(threading.active_count(), before + 1)


# ── AC03: deleting images ────────────────────────────────────────────────────

class DeleteImagesTest(ScreensTest):
    def setUp(self):
        super().setUp()
        self.meeting = self.processed["id"]
        self.folder = self.data / self.project / self.processed["folder"]
        (self.folder / "transcript.docx").write_bytes(b"transcript")
        (self.folder / "frame_notes.jpg").write_bytes(b"not a frame of the program")

    def delete(self, meetings, expect=200, project=None):
        return self.api("/api/images/delete", {"project": project or self.project, "meetings": meetings}, expect)

    def test_only_the_images_go_and_the_screen_says_so(self):
        images = library.images(self.folder)
        self.assertEqual(len(images), 2)
        others = {p: p.read_bytes() for p in self.folder.iterdir() if p.is_file() and p not in images}
        address = f"/p/{self.project}/m/{self.meeting}"
        self.assertIn("¿Borrar las 2 imágenes de «Sesión de dudas»?", self.page(address))
        self.assertIn("1 reunión con imágenes", self.page(f"/p/{self.project}"))
        self.delete([self.meeting])
        self.assertEqual(library.images(self.folder), [])
        self.assertEqual({p: p.read_bytes() for p in self.folder.iterdir() if p.is_file()}, others)
        page = self.page(address)
        self.assertIn("El Word conserva las suyas", page)
        self.assertNotIn("[frame_", page)
        self.assertNotIn("<figure>", page)
        self.assertNotIn("imágenes en el informe, de 0", page)
        self.assertNotIn("reunión con imágenes", self.page(f"/p/{self.project}"))

    def test_a_meeting_that_does_not_exist_stops_it_before_anything_is_deleted(self):
        for meetings in ([self.meeting, "no-such"], [self.meeting, self.terminal["id"]], [self.meeting, "../x"]):
            self.delete(meetings, expect=404)
        for meetings in ([], None, "x", [self.meeting, 3]):
            self.delete(meetings, expect=400)
        self.delete([self.meeting], expect=404, project="../d181-relevamiento")
        self.assertEqual(len(library.images(self.folder)), 2)

    def test_an_image_that_cannot_be_deleted_is_said_and_can_be_asked_again(self):
        real = Path.unlink

        def held(path, *args, **kwargs):
            if path.name.startswith("frame_001"):
                raise PermissionError("open")
            return real(path, *args, **kwargs)

        with mock.patch.object(Path, "unlink", held):
            self.assertIn("no se pudieron borrar 1", self.delete([self.meeting], expect=400)["error"])
        self.assertIn("1 imágenes · 1 MB", self.page(f"/p/{self.project}/m/{self.meeting}"))
        self.delete([self.meeting])
        self.assertEqual(library.images(self.folder), [])

    def test_a_record_that_cannot_be_written_leaves_every_image(self):
        with mock.patch.object(store, "change_meeting", side_effect=store.ProjectError("projects.busy", folder="x",
                                                                                       seconds=1.0)):
            self.delete([self.meeting], expect=400)
        self.assertEqual(len(library.images(self.folder)), 2)

    def test_the_total_is_the_sum_of_what_is_shown(self):
        (self.folder / "frame_003_t00-00-30.jpg").write_bytes(b"0" * (3 << 20))
        page = self.page(f"/p/{self.project}")
        self.assertIn('data-mb="3"', page)
        self.assertIn("3 MB en total", page)


# The screens' own tests run once, in tests.test_app.
for inherited in [name for name in dir(ScreensTest) if name.startswith("test_")]:
    for case in (MeetingVideoTest, DeleteImagesTest):
        setattr(case, inherited, None)


if __name__ == "__main__":
    unittest.main()
