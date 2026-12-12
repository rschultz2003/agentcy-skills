"""End-to-end tests for reel-editor: a real clip goes in, a checked video comes out.

Every clip is generated here, in a temporary folder: a drawn speaker and shaped noise
that behaves like speech. Nothing recorded is used and nothing is written to the repo.

Needs ffmpeg, numpy, Pillow and onnxruntime. The spoken test also needs faster-whisper
with its `small` model on this machine and a text-to-speech command (`espeak-ng`, the
macOS `say`, or `piper` with REEL_TEST_PIPER_VOICE set to a voice file); it is skipped,
with the reason printed, when either is missing.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests import reel_fixtures as fx  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
READY = HAVE_FFMPEG and not fx.MISSING
WHY_NOT = "needs ffmpeg and ffprobe on PATH" if not HAVE_FFMPEG else fx.INSTALL_HINT

if READY:
    import reel  # noqa: E402
    from reel_lib import check, faces, media, speech  # noqa: E402

PARTS = [
    ("quiet", 0.9), ("talk", 2.2), ("quiet", 1.6), ("talk", 1.8), ("quiet", 0.3),
    ("talk", 1.4), ("quiet", 2.4), ("talk", 2.0), ("quiet", 0.8),
]  # fmt: skip
TALK_SECONDS = sum(seconds for kind, seconds in PARTS if kind == "talk")


def _write_wav(path: Path, samples) -> None:
    import numpy as np

    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(fx.RATE)
        handle.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())


def _make_clip(
    folder: Path,
    name: str,
    *,
    audio_wav: Path | None,
    seconds: float,
    size: tuple[int, int] = (1280, 720),
    speaker_at: float | None = 0.72,
    scale: float = 0.7,
    rate: str = "30",
    whole_audio: bool = False,
) -> Path:
    """A still of the drawn speaker (or a plain card) held for `seconds`, with the audio."""
    from PIL import Image

    still = folder / f"{name}.png"
    if speaker_at is None:
        Image.new("RGB", size, (70, 90, 110)).save(still)
    else:
        fx.cartoon_speaker(size[0], size[1], cx=speaker_at, scale=scale).save(still)
    clip = folder / f"{name}.mp4"
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-loop",
        "1",
        "-framerate",
        rate,
        "-t",
        f"{seconds:.3f}",
        "-i",
        str(still),
    ]
    if audio_wav is not None:
        cmd += ["-i", str(audio_wav), "-c:a", "aac", "-b:a", "128k"]
        cmd += [] if whole_audio else ["-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(clip)]
    subprocess.run(cmd, check=True)
    return clip


def _line(report: dict, name: str) -> dict:
    return next(item for item in report["items"] if item["name"] == name)


@unittest.skipUnless(READY, WHY_NOT)
class TestSyntheticPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.clips = {}
        total = sum(seconds for _, seconds in PARTS)
        for label, noise in (("quiet", None), ("noisy", -40.0)):
            wav = cls.root / f"{label}.wav"
            _write_wav(wav, fx.speech_like(PARTS, noise_db=noise))
            cls.clips[label] = _make_clip(cls.root, label, audio_wav=wav, seconds=total)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def _render(self, label: str, out_name: str, edit: dict) -> tuple[dict, dict, Path]:
        work = self.root / "work" / label
        if not (work / "analysis.json").is_file():
            reel.prepare(
                self.clips[label],
                work,
                model="small",
                language=None,
                vocab=None,
                transcript=False,
                quiet=True,
            )
        out = self.root / out_name
        report = reel.render_one(work, edit, out, pop=True)
        manifest = media.read_json(work / "renders" / out.stem / "manifest.json")
        return report, manifest["plan"], out

    def test_wide_clip_with_an_off_centre_speaker_becomes_a_checked_vertical_video(self) -> None:
        report, plan, out = self._render(
            "noisy", "vertical.mp4", {"title": "Stop billing by the hour", "style": "punch"}
        )
        info = media.probe(out)
        self.assertEqual((info["width"], info["height"]), (1080, 1920))
        self.assertTrue(info["has_audio"])
        self.assertEqual(plan["framing"]["mode"], "crop")
        self.assertAlmostEqual(plan["framing"]["face"]["cx"], 0.5, delta=0.03)
        for name in ("Format", "Speaker", "Title", "Pauses", "Loudness"):
            self.assertEqual(_line(report, name)["level"], check.PASS, _line(report, name))
        self.assertNotEqual(report["verdict"], "fail")
        loud = media.measure_loudness(out)
        self.assertAlmostEqual(loud["lufs"], -14.0, delta=1.6)
        self.assertLessEqual(loud["true_peak"], -0.4)

    def test_long_pauses_are_cut_and_short_ones_kept(self) -> None:
        _report, plan, out = self._render("quiet", "tight.mp4", {})
        # Three long silences come down to 0.25s; the 0.3s one stays; the lead-in and the
        # tail are trimmed to a short breath.
        expected = TALK_SECONDS + 2 * 0.25 + 0.3 + 0.08 + 0.35
        self.assertAlmostEqual(plan["duration"], expected, delta=0.3)
        self.assertAlmostEqual(media.probe(out)["duration"], plan["duration"], delta=0.12)
        self.assertEqual(plan["stats"]["cuts"], 2)

    def test_a_noisy_room_is_cut_as_tightly_as_a_quiet_one(self) -> None:
        _r1, quiet, _ = self._render("quiet", "tight.mp4", {})
        _r2, noisy, _ = self._render("noisy", "tight-noisy.mp4", {})
        removed_quiet = quiet["stats"]["removed_seconds"]
        self.assertGreater(removed_quiet, 4.0)
        self.assertGreaterEqual(noisy["stats"]["removed_seconds"], 0.9 * removed_quiet)

    def test_an_overlay_covers_the_frame_only_while_it_is_scheduled(self) -> None:
        from PIL import Image

        picture = self.root / "green.png"
        Image.new("RGB", (1080, 1920), (20, 200, 60)).save(picture)
        _report, plan, out = self._render(
            "quiet",
            "overlay.mp4",
            {"overlays": [{"file": str(picture), "at": "1.5s", "seconds": 1.2}]},
        )
        shown = plan["overlays"][0]
        during = media.grab_frame(out, (shown["start"] + shown["end"]) / 2).getpixel((540, 400))
        after = media.grab_frame(out, shown["end"] + 0.6).getpixel((540, 400))
        self.assertGreater(during[1], during[0] + 100, during)
        self.assertLess(abs(after[1] - after[0]), 80, after)

    def test_a_clip_used_as_an_overlay_is_not_shown_for_longer_than_it_runs(self) -> None:
        short = self.root / "one-second.mp4"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
             "color=c=0x14c83c:s=640x360:r=30:d=1", "-pix_fmt", "yuv420p", str(short)],
            check=True,
        )  # fmt: skip
        _report, plan, out = self._render(
            "quiet",
            "overlay-clip.mp4",
            {"overlays": [{"file": str(short), "at": "1.5s", "seconds": 4}]},
        )
        shown = plan["overlays"][0]
        self.assertEqual(shown["kind"], "video")
        self.assertLessEqual(shown["end"] - shown["start"], 1.05)
        after = media.grab_frame(out, shown["end"] + 0.5).getpixel((540, 400))
        self.assertLess(abs(after[1] - after[0]), 80, after)

    def test_a_recording_with_pixels_that_are_not_square_keeps_its_shape(self) -> None:
        # 960x720 stored, shown at 1280x720. Stretched or not, the speaker's head is the
        # tell: it is drawn round, so it must still be round in the finished frame.
        squeezed = self.root / "squeezed.mp4"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(self.clips["quiet"]),
             "-t", "5", "-vf", "scale=960:720,setsar=4/3", "-c:v", "libx264", "-preset",
             "ultrafast", "-c:a", "copy", str(squeezed)],
            check=True,
        )  # fmt: skip
        self.assertEqual(media.probe(squeezed)["width"], 1280)
        self.assertEqual(media.grab_frame(squeezed, 1.0).size, (1280, 720))
        work = self.root / "work" / "squeezed"
        reel.prepare(
            squeezed, work, model="small", language=None, vocab=None, transcript=False, quiet=True
        )
        out = self.root / "squeezed-out.mp4"
        report = reel.render_one(work, {}, out, pop=True)
        self.assertEqual(_line(report, "Format")["level"], check.PASS, _line(report, "Format"))
        self.assertEqual(_line(report, "Speaker")["level"], check.PASS, _line(report, "Speaker"))

        def head_shape(image) -> float:
            found = faces.detect(image)
            self.assertTrue(found, "no face found")
            return (found[0]["x2"] - found[0]["x1"]) / (found[0]["y2"] - found[0]["y1"])

        as_drawn = head_shape(media.grab_frame(self.clips["quiet"], 1.0))
        finished = head_shape(media.grab_frame(out, 1.0).resize((540, 960)))
        self.assertAlmostEqual(finished / as_drawn, 1.0, delta=0.12)

    def _prepared(self, name: str, **clip) -> Path:
        clip.setdefault("audio_wav", self.root / "quiet.wav")
        clip.setdefault("seconds", 5.0)
        source = _make_clip(self.root, name, **clip)
        work = self.root / "work" / name
        reel.prepare(
            source, work, model="small", language=None, vocab=None, transcript=False, quiet=True
        )
        return work

    def test_a_title_reported_as_clear_really_is_clear_of_the_face(self) -> None:
        # Measured on the finished frame, not read back from the plan: find the face in
        # the output and the title's own pixels, and see whether they overlap.
        for name, scale in (("normal", 0.7), ("close", 1.25)):
            for style in ("clean", "punch"):
                work = self._prepared(name, scale=scale)
                out = self.root / f"{name}-{style}.mp4"
                report = reel.render_one(
                    work, {"title": "The pricing mistake freelancers make", "style": style}, out,
                    pop=True,
                )  # fmt: skip
                manifest = media.read_json(work / "renders" / out.stem / "manifest.json")
                level = _line(report, "Title")["level"]
                if level != check.PASS:
                    self.assertEqual(level, check.LOOK)
                    self.assertFalse(manifest["plan"]["title"]["clear"], f"{name} {style}")
                    continue
                found = faces.detect(media.grab_frame(out, 0.5).resize((540, 960)))
                self.assertTrue(found, f"{name} {style}: no face in the finished frame")
                face_top, face_bottom = found[0]["y1"] * 2, found[0]["y2"] * 2
                _left, top, _right, bottom = manifest["title"]["bbox"]
                self.assertFalse(
                    top < face_bottom and bottom > face_top,
                    f"{name} {style}: title at {top}-{bottom} is on the face",
                )
        normal = media.read_json(
            self.root / "work" / "normal" / "renders" / "normal-clean" / "check.json"
        )
        self.assertEqual(
            _line(normal, "Title")["level"], check.PASS, "an ordinary framing has room"
        )

    def test_a_folder_name_with_a_hash_or_question_mark_still_renders(self) -> None:
        wav = self.root / "quiet.wav"
        home = self.root / "take #2 what? 100%"
        home.mkdir()
        made = _make_clip(self.root, "plainname", audio_wav=wav, seconds=4.0)
        clip = home / "clip [final] #3.mp4"
        shutil.move(made, clip)
        out = home / "out #1.mp4"
        code = reel.main(
            [
                "render",
                str(clip),
                "--work",
                str(home / "work"),
                "--out",
                str(out),
                "--title",
                "A title",
            ]
        )
        self.assertEqual(code, 0)
        self.assertEqual(media.probe(out)["width"], 1080)

    def test_other_frame_rates_keep_their_rate_and_their_length(self) -> None:
        for rate, expected in (("25", 25.0), ("30000/1001", 29.97), ("60", 60.0)):
            name = "fps" + rate.replace("/", "-")
            work = self._prepared(name, rate=rate, seconds=6.0)
            out = self.root / f"{name}-out.mp4"
            report = reel.render_one(work, {"title": "Frame rates"}, out, pop=True)
            info = media.probe(out)
            plan = media.read_json(work / "renders" / out.stem / "manifest.json")["plan"]
            self.assertAlmostEqual(info["fps"], expected, delta=0.01)
            self.assertAlmostEqual(info["duration"], plan["duration"], delta=0.1)
            self.assertEqual(_line(report, "Format")["level"], check.PASS, _line(report, "Format"))

    def test_sound_longer_or_shorter_than_the_picture_ends_with_the_picture(self) -> None:
        wav = self.root / "quiet.wav"  # 13.4 seconds
        longer = self._prepared("longsound", audio_wav=wav, seconds=8.0, whole_audio=True)
        notes = media.read_json(longer / "analysis.json")["warnings"]
        self.assertTrue(any("longer than the picture" in n for n in notes), notes)
        short_wav = self.root / "short.wav"
        _write_wav(short_wav, fx.speech_like(PARTS[:4]))  # 6.5 seconds of sound
        shorter = self._prepared("shortsound", audio_wav=short_wav, seconds=10.0, whole_audio=True)
        notes = media.read_json(shorter / "analysis.json")["warnings"]
        self.assertTrue(any("before the picture" in n for n in notes), notes)
        for work in (longer, shorter):
            out = self.root / f"{work.name}-out.mp4"
            report = reel.render_one(work, {}, out, pop=True)
            info = media.probe(out)
            self.assertEqual(_line(report, "Format")["level"], check.PASS, _line(report, "Format"))
            self.assertAlmostEqual(info["audio_duration"], info["duration"], delta=0.25)
        self.assertLess(media.probe(self.root / "shortsound-out.mp4")["duration"], 7.5)

    def test_volume_is_left_alone_when_asked(self) -> None:
        soft = self.root / "soft.wav"
        _write_wav(soft, fx.speech_like(PARTS[:4]) * 0.3)  # about ten decibels under the target
        work = self._prepared("soft", audio_wav=soft, seconds=6.5)
        source = media.read_json(work / "analysis.json")["loudness"]["lufs"]
        self.assertLess(source, -20.0)
        levelled, untouched = self.root / "soft-levelled.mp4", self.root / "soft-asis.mp4"
        reel.render_one(work, {}, levelled, pop=True)
        report = reel.render_one(work, {"loudness": False}, untouched, pop=True)
        self.assertAlmostEqual(media.measure_loudness(levelled)["lufs"], -14.0, delta=1.6)
        kept = media.measure_loudness(untouched)
        self.assertAlmostEqual(kept["lufs"], source, delta=1.0)
        self.assertEqual(_line(report, "Loudness")["level"], check.INFO)

    def test_check_does_not_say_ok_for_what_it_could_not_see(self) -> None:
        work = self._prepared("blind")
        out = self.root / "blind-out.mp4"
        report = reel.render_one(work, {"title": "Now you see it"}, out, pop=True)
        self.assertEqual(_line(report, "Title")["level"], check.PASS)
        shutil.rmtree(work / "renders" / "blind-out" / "layers")
        manifest = media.read_json(work / "renders" / "blind-out" / "manifest.json")
        again = check.run(out, manifest, work / "renders" / "blind-out" / "layers")
        self.assertEqual(_line(again, "Title")["level"], check.LOOK)
        self.assertEqual(again["verdict"], "look")

    def test_check_fails_when_the_title_is_not_in_the_video(self) -> None:
        work = self._prepared("swap")
        titled, plain = self.root / "swap-titled.mp4", self.root / "swap-plain.mp4"
        reel.render_one(work, {"title": "Now you see it"}, titled, pop=True)
        reel.render_one(work, {}, plain, pop=True)
        folder = work / "renders" / "swap-titled"
        manifest = media.read_json(folder / "manifest.json")
        swapped = check.run(plain, manifest, folder / "layers")  # the manifest promises a title
        self.assertEqual(_line(swapped, "Title")["level"], check.FAIL)
        self.assertEqual(swapped["verdict"], "fail")

    def test_sheet_saves_a_picture_of_the_edit(self) -> None:
        from PIL import Image

        _report, _plan, out = self._render("quiet", "tight.mp4", {})
        sheet = self.root / "sheet.png"
        code = reel.main(
            ["sheet", str(out), "--out", str(sheet), "--work", str(self.root / "work" / "quiet")]
        )
        self.assertEqual(code, 0)
        with Image.open(sheet) as picture:
            self.assertGreater(picture.width, 6 * 300)
            self.assertGreater(picture.height, 600)

    def test_a_clip_without_a_face_keeps_the_whole_picture(self) -> None:
        wav = self.root / "quiet.wav"
        clip = _make_clip(self.root, "card", audio_wav=wav, seconds=6.0, speaker_at=None)
        work = self.root / "work" / "card"
        reel.prepare(
            clip, work, model="small", language=None, vocab=None, transcript=False, quiet=True
        )
        report = reel.render_one(
            work, {"title": "Screen recording"}, self.root / "card-out.mp4", pop=True
        )
        self.assertEqual(_line(report, "Speaker")["level"], check.INFO)
        self.assertIn("whole picture", _line(report, "Speaker")["detail"])
        self.assertEqual(_line(report, "Title")["level"], check.PASS)

    def test_a_silent_clip_and_a_vertical_clip_render(self) -> None:
        clip = _make_clip(
            self.root, "mute", audio_wav=None, seconds=3.0, size=(720, 1280), speaker_at=0.5
        )
        code = reel.main(
            [
                "render",
                str(clip),
                "--out",
                str(self.root / "mute-out.mp4"),
                "--work",
                str(self.root / "work" / "mute"),
                "--title",
                "No sound",
            ]
        )
        self.assertEqual(code, 0)
        info = media.probe(self.root / "mute-out.mp4")
        self.assertEqual((info["width"], info["height"], info["has_audio"]), (1080, 1920, False))

    def test_a_choices_file_and_variants_render_one_video_each(self) -> None:
        import contextlib
        import io
        import json

        work = self._prepared("choices")
        choices = self.root / "choices.json"
        choices.write_text(
            json.dumps(
                {
                    "title": "First title",
                    "style": "boxed",
                    "zooms": [],
                    "loudness": False,
                    "variants": [{"title": "Second title"}],
                }
            ),
            encoding="utf-8",
        )
        out = self.root / "choices-out.mp4"
        code = reel.main(
            [
                "render",
                str(work),
                "--edit",
                str(choices),
                "--out",
                str(out),
                "--variant",
                ":: Third title",
            ]
        )
        self.assertEqual(code, 0)
        titles = []
        for name in ("choices-out", "choices-out-v2", "choices-out-v3"):
            self.assertTrue((self.root / f"{name}.mp4").is_file(), name)
            plan = media.read_json(work / "renders" / name / "manifest.json")["plan"]
            titles.append(plan["title"]["text"])
            self.assertEqual(plan["style"], "boxed")
        self.assertEqual(titles, ["First title", "Second title", "Third title"])
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = reel.main(["check", str(out), "--work", str(work), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(printed.getvalue())["output"], str(out))
        with contextlib.redirect_stdout(io.StringIO()) as text:
            self.assertEqual(reel.main(["transcript", str(work)]), 0)
        self.assertIn("Clip      choices.mp4", text.getvalue())

    def test_check_finds_the_render_again_and_refuses_a_stranger(self) -> None:
        _report, _plan, out = self._render("quiet", "tight.mp4", {})
        work = self.root / "work" / "quiet"
        self.assertEqual(reel.main(["check", str(out), "--work", str(work)]), 0)
        stranger = self.root / "stranger.mp4"
        shutil.copy(out, stranger)
        self.assertEqual(reel.main(["check", str(stranger), "--work", str(work)]), 1)


def _speak(text: str, wav: Path) -> bool:
    """Say `text` into a 16 kHz mono WAV with whatever speech command this machine has."""
    raw = wav.with_suffix(".raw.wav")
    voice = os.environ.get("REEL_TEST_PIPER_VOICE", "")
    if shutil.which("espeak-ng"):
        subprocess.run(
            ["espeak-ng", "-s", "150", "-w", str(raw), text], check=True, capture_output=True
        )
    elif shutil.which("say"):
        raw = wav.with_suffix(".aiff")
        subprocess.run(["say", "-r", "165", "-o", str(raw), text], check=True)
    elif shutil.which("piper") and Path(voice).is_file():
        subprocess.run(
            ["piper", "-m", voice, "-f", str(raw)],
            input=text.encode(),
            check=True,
            capture_output=True,
        )
    else:
        return False
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(raw),
            "-ac",
            "1",
            "-ar",
            str(fx.RATE),
            "-c:a",
            "pcm_s16le",
            str(wav),
        ],
        check=True,
    )
    return True


def _speech_ready() -> str:
    """Empty when the spoken test can run, otherwise the reason it cannot."""
    if not READY:
        return WHY_NOT
    if not speech.backend_installed():
        return "needs faster-whisper (python3 -m pip install faster-whisper)"
    try:
        speech.load_model("small")
    except speech.SpeechError as exc:
        return f"needs the speech model: {exc}"
    return ""


@unittest.skipUnless(READY, WHY_NOT)
class TestDoctor(unittest.TestCase):
    def test_doctor_says_ready_on_a_machine_that_is(self) -> None:
        reason = _speech_ready()
        if reason:
            self.skipTest(reason)
        import contextlib
        import io

        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertTrue(reel.doctor(False, None))
        self.assertIn("Ready.", printed.getvalue())
        self.assertNotIn("[FAIL]", printed.getvalue())


SENTENCES = [
    "Hello everyone and welcome back to the channel.",
    "Most people set their prices by the hour.",
    "That is the biggest mistake you can make.",
    "Here are three simple packages you can offer instead.",
]


@unittest.skipUnless(READY, WHY_NOT)
class TestSpokenPipeline(unittest.TestCase):
    def test_spoken_clip_is_cut_captioned_and_stays_in_sync(self) -> None:
        reason = _speech_ready()
        if reason:
            self.skipTest(reason)
        import numpy as np

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pieces = [np.zeros(int(0.7 * fx.RATE), dtype="float32")]
            for n, sentence in enumerate(SENTENCES):
                wav = root / f"s{n}.wav"
                if not _speak(sentence, wav):
                    self.skipTest("needs a speech command: espeak-ng, say, or piper with a voice")
                samples, _rate = media.read_wav(wav)
                pieces += [samples, np.zeros(int(1.4 * fx.RATE), dtype="float32")]
            audio = np.concatenate(pieces)
            _write_wav(root / "talk.wav", audio)
            clip = _make_clip(
                root, "talk", audio_wav=root / "talk.wav", seconds=len(audio) / fx.RATE
            )
            out = root / "talk-reel.mp4"
            code = reel.main(
                [
                    "render",
                    str(clip),
                    "--work",
                    str(root / "work"),
                    "--out",
                    str(out),
                    "--language",
                    "en",
                    "--vocab",
                    "packages, prices",
                    "--title",
                    "Stop billing by the hour",
                    "--hook",
                    "That is the biggest mistake you can make",
                    "--drop",
                    "Hello everyone and welcome back to the channel",
                    "--listen",
                ]
            )
            self.assertEqual(code, 0)
            report = media.read_json(root / "work" / "renders" / "talk-reel" / "check.json")
            plan = media.read_json(root / "work" / "renders" / "talk-reel" / "manifest.json")[
                "plan"
            ]
            spoken = " ".join(cue["text"] for cue in plan["cues"]).lower()
            self.assertTrue(plan["hook_moved"], plan["warnings"])
            self.assertLess(spoken.find("mistake"), spoken.find("prices"), spoken)
            self.assertNotIn("welcome", spoken)
            self.assertEqual(_line(report, "Sync")["level"], check.PASS, _line(report, "Sync"))
            self.assertEqual(_line(report, "Captions")["level"], check.PASS)
            self.assertLess(plan["duration"], len(audio) / fx.RATE - 4.0)
            # A vocabulary hint must not cost the transcript its sentence breaks.
            transcript = media.read_json(root / "work" / "transcript.json")
            ends = sum(
                1 for w in transcript["words"] if w["text"].rstrip().endswith((".", "?", "!"))
            )
            self.assertGreaterEqual(ends, 3, [w["text"] for w in transcript["words"]])
            for cue in plan["cues"]:
                inner = [w["text"] for w in cue["words"][:-1]]
                self.assertFalse(
                    any(t.rstrip().endswith((".", "?", "!")) for t in inner), cue["text"]
                )


if __name__ == "__main__":
    unittest.main()
