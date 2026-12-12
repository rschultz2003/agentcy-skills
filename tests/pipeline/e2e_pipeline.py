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
    from reel_lib import check, media, speech  # noqa: E402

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
        "30",
        "-t",
        f"{seconds:.3f}",
        "-i",
        str(still),
    ]
    if audio_wav is not None:
        cmd += ["-i", str(audio_wav), "-c:a", "aac", "-b:a", "128k", "-shortest"]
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
            {"overlays": [{"file": str(picture), "at": 1.5, "seconds": 1.2}]},
        )
        shown = plan["overlays"][0]
        during = media.grab_frame(out, (shown["start"] + shown["end"]) / 2).getpixel((540, 400))
        after = media.grab_frame(out, shown["end"] + 0.6).getpixel((540, 400))
        self.assertGreater(during[1], during[0] + 100, during)
        self.assertLess(abs(after[1] - after[0]), 80, after)

    def test_a_title_on_a_tight_close_up_never_covers_the_face_silently(self) -> None:
        wav = self.root / "quiet.wav"
        clip = _make_clip(self.root, "close", audio_wav=wav, seconds=5.0, scale=1.25)
        work = self.root / "work" / "close"
        reel.prepare(
            clip, work, model="small", language=None, vocab=None, transcript=False, quiet=True
        )
        report = reel.render_one(
            work,
            {"title": "The pricing mistake most freelancers make", "style": "punch"},
            self.root / "close-out.mp4",
            pop=True,
        )
        plan = media.read_json(work / "renders" / "close-out" / "manifest.json")["plan"]
        title = _line(report, "Title")
        clear = plan["title"]["place"] == "under" or not plan["title"]["hits_face"]
        self.assertEqual(
            title["level"], check.PASS if clear and plan["title"]["fits"] else check.LOOK
        )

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


if __name__ == "__main__":
    unittest.main()
