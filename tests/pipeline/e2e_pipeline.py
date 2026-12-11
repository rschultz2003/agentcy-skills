"""End-to-end synthetic pipeline test for reel-editor.

Runs in the Pipeline job and soft step of verify.steps.sh (never collected by Check).
Generates all temporary media inside tempfile.TemporaryDirectory() so zero media files
are ever written into the repository.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "reel-editor" / "scripts"
EXPECTED_FOOTER = (
    "This checks the baseline edit that viral small-account videos share. "
    "It does not predict views."
)


def _run_script(name: str, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(SCRIPTS_DIR / name), *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if check and proc.returncode != 0:
        raise AssertionError(
            f"Script {name} failed (exit {proc.returncode})\n"
            f"CMD: {' '.join(cmd)}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc


def _synthesize_sentence_wav(text: str, out_wav: Path) -> float:
    """Generate a spoken WAV using espeak-ng or macOS say, normalized to 16kHz mono PCM."""
    raw_audio = out_wav.with_suffix(".raw.aiff")
    if shutil.which("espeak-ng"):
        subprocess.run(
            ["espeak-ng", "-s", "150", "-w", str(out_wav), text],
            check=True,
            capture_output=True,
        )
    elif shutil.which("say"):
        subprocess.run(["say", "-r", "165", "-o", str(raw_audio), text], check=True)
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(raw_audio),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            check=True,
        )
        raw_audio.unlink(missing_ok=True)
    else:
        raise unittest.SkipTest("Neither espeak-ng nor macOS say is installed for speech synthesis")

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(out_wav),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(probe.stdout.strip())


def _generate_synthetic_talking_clip(tmp_dir: Path) -> tuple[Path, dict]:
    """Build a 16:9 solid-slate video with 3 spoken sentences and 2 deliberate 2.0s pauses."""
    sentences = [
        "Most short videos lose viewers in the first second.",
        "Put a clear title on screen right at the start.",
        "Keep every pause short and burn in clean captions.",
    ]

    wavs: list[Path] = []
    durations: list[float] = []
    for idx, line in enumerate(sentences):
        wav = tmp_dir / f"sent_{idx}.wav"
        dur = _synthesize_sentence_wav(line, wav)
        wavs.append(wav)
        durations.append(dur)

    lead_sil = tmp_dir / "sil_lead.wav"
    mid_sil = tmp_dir / "sil_mid.wav"
    tail_sil = tmp_dir / "sil_tail.wav"
    for sil_path, sil_dur in ((lead_sil, 1.0), (mid_sil, 2.0), (tail_sil, 1.2)):
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=16000:cl=mono",
                "-t",
                f"{sil_dur:.2f}",
                "-c:a",
                "pcm_s16le",
                str(sil_path),
            ],
            check=True,
        )

    sequence = [lead_sil, wavs[0], mid_sil, wavs[1], mid_sil, wavs[2], tail_sil]
    seq_durs = [1.0, durations[0], 2.0, durations[1], 2.0, durations[2], 1.2]
    total_dur = sum(seq_durs)

    full_wav = tmp_dir / "speech_full.wav"
    inputs: list[str] = []
    for p in sequence:
        inputs += ["-i", str(p)]
    concat_spec = "".join(f"[{i}:a]" for i in range(len(sequence))) + (
        f"concat=n={len(sequence)}:v=0:a=1[aout]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            *inputs,
            "-filter_complex",
            concat_spec,
            "-map",
            "[aout]",
            "-c:a",
            "pcm_s16le",
            str(full_wav),
        ],
        check=True,
    )

    video_path = tmp_dir / "synthetic_raw_16x9.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=#1e293b:s=1280x720:r=30:d={total_dur:.3f}",
            "-i",
            str(full_wav),
            "-shortest",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(video_path),
        ],
        check=True,
    )

    # Build a fallback word-level transcript aligned to the synthesized spoken segments.
    fallback_words: list[dict] = []
    cursor = 1.0
    for sentence, s_dur in zip(sentences, durations):
        tokens = sentence.split()
        step = s_dur / max(1, len(tokens))
        for tok_idx, tok in enumerate(tokens):
            w_s = round(cursor + tok_idx * step, 3)
            w_e = round(cursor + (tok_idx + 0.9) * step, 3)
            fallback_words.append({"text": tok, "start": w_s, "end": w_e})
        cursor += s_dur + 2.0

    fallback_transcript = {
        "language": "en",
        "duration": round(total_dur, 3),
        "words": fallback_words,
    }
    return video_path, fallback_transcript


class TestReelEditorSyntheticPipeline(unittest.TestCase):
    def setUp(self) -> None:
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg/ffprobe not available")
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed")

    def test_full_pipeline_and_negative_controls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            raw_video, fallback_transcript = _generate_synthetic_talking_clip(tmp_dir)

            # 1. setup.py check runs cleanly and reports JSON status.
            setup_proc = _run_script("setup.py", ["--check", "--json"], check=False)
            setup_data = json.loads(setup_proc.stdout)
            self.assertIn("checks", setup_data)
            whisper_cached = any(
                c["name"] == "whisper-model:small" and c["ok"] for c in setup_data["checks"]
            )

            # 2. inspect_clip.py probes 16:9 clip and exports 3 reference frames.
            work_dir = tmp_dir / "work_main"
            inspect_json = work_dir / "inspect.json"
            frames_dir = work_dir / "frames"
            _run_script(
                "inspect_clip.py",
                [str(raw_video), "--out", str(inspect_json), "--export-frames", str(frames_dir)],
            )
            inspect_data = json.loads(inspect_json.read_text(encoding="utf-8"))
            self.assertEqual(inspect_data["width"], 1280)
            self.assertEqual(inspect_data["height"], 720)
            self.assertEqual(inspect_data["orientation"], "horizontal")
            self.assertTrue(inspect_data["has_audio"])
            self.assertEqual(len(inspect_data.get("exported_frames", [])), 3)

            # 3. transcribe.py (offline local model when cached, else synthetic alignment).
            transcript_json = work_dir / "transcript.json"
            if whisper_cached:
                _run_script(
                    "transcribe.py",
                    [
                        str(raw_video),
                        "--out",
                        str(transcript_json),
                        "--model",
                        "small",
                        "--language",
                        "en",
                    ],
                )
                tr_data = json.loads(transcript_json.read_text(encoding="utf-8"))
                if len(tr_data.get("words", [])) < 6:
                    transcript_json.write_text(
                        json.dumps(fallback_transcript, indent=2),
                        encoding="utf-8",
                    )
            else:
                transcript_json.write_text(
                    json.dumps(fallback_transcript, indent=2),
                    encoding="utf-8",
                )

            # 4. Raw clip scorecard without manifest reports honest "not verified" state.
            raw_score_proc = _run_script("score.py", [str(raw_video), "--json"])
            raw_metrics = json.loads(raw_score_proc.stdout)
            self.assertIn("not verified", raw_metrics["title_status"])
            self.assertIn("not verified", raw_metrics["captions_status"])
            self.assertGreater(raw_metrics["silence_share_pct"], 20.0)

            # 5. Full baseline pipeline: plan -> cut -> reframe -> title -> captions -> render.
            edl_json = work_dir / "edl.json"
            _run_script(
                "plan_edit.py",
                [
                    "--video",
                    str(raw_video),
                    "--transcript",
                    str(transcript_json),
                    "--inspect",
                    str(inspect_json),
                    "--title",
                    "Keep viewers past second one",
                    "--out",
                    str(edl_json),
                ],
            )
            _run_script("cut.py", ["--edl", str(edl_json), "--work-dir", str(work_dir)])
            _run_script("reframe.py", ["--edl", str(edl_json), "--work-dir", str(work_dir)])
            _run_script("title.py", ["--edl", str(edl_json), "--work-dir", str(work_dir)])
            _run_script("captions.py", ["--edl", str(edl_json), "--work-dir", str(work_dir)])
            _run_script("overlays.py", ["--edl", str(edl_json), "--work-dir", str(work_dir)])

            final_video = tmp_dir / "final_vertical.mp4"
            _run_script(
                "render.py",
                ["--edl", str(edl_json), "--work-dir", str(work_dir), "--out", str(final_video)],
            )

            score_json_proc = _run_script(
                "score.py",
                [str(final_video), "--source", str(raw_video), "--json"],
            )
            metrics = json.loads(score_json_proc.stdout)
            self.assertEqual(metrics["width"], 1080)
            self.assertEqual(metrics["height"], 1920)
            self.assertTrue(metrics["is_vertical_9_16"])
            self.assertTrue(metrics["has_audio"])
            self.assertTrue(metrics["title_present"], f"Title check failed: {metrics}")
            self.assertTrue(metrics["captions_present"], f"Caption check failed: {metrics}")
            self.assertGreater(metrics["caption_verification"]["gaps_checked"], 0)
            self.assertEqual(
                metrics["caption_verification"]["gaps_clear"],
                metrics["caption_verification"]["gaps_checked"],
            )
            self.assertLess(
                metrics["silence_share_pct"],
                metrics["source_silence_share_pct"],
                f"Expected silence share to drop: {metrics}",
            )

            score_text_proc = _run_script(
                "score.py",
                [str(final_video), "--source", str(raw_video)],
            )
            self.assertEqual(score_text_proc.stdout.strip().splitlines()[-1], EXPECTED_FOOTER)

            # 6. Negative control 1: --no-title -> score.py reports title ABSENT.
            no_title_dir = tmp_dir / "work_no_title"
            no_title_edl = no_title_dir / "edl.json"
            no_title_mp4 = tmp_dir / "final_no_title.mp4"
            _run_script(
                "plan_edit.py",
                [
                    "--video",
                    str(raw_video),
                    "--transcript",
                    str(transcript_json),
                    "--inspect",
                    str(inspect_json),
                    "--no-title",
                    "--out",
                    str(no_title_edl),
                ],
            )
            _run_script(
                "render.py",
                [
                    "--edl",
                    str(no_title_edl),
                    "--work-dir",
                    str(no_title_dir),
                    "--out",
                    str(no_title_mp4),
                ],
            )
            nt_metrics = json.loads(
                _run_script("score.py", [str(no_title_mp4), "--json"]).stdout
            )
            self.assertFalse(nt_metrics["title_present"])
            self.assertIn("ABSENT", nt_metrics["title_status"])
            self.assertTrue(nt_metrics["captions_present"])

            # Cross-manifest pixel negative control: score no_title_mp4 against the positive
            # render's manifest to prove pixel detection fails when title is missing on frame 1.
            pos_manifest = Path(f"{final_video}.manifest.json")
            nt_cross = json.loads(
                _run_script(
                    "score.py",
                    [str(no_title_mp4), "--manifest", str(pos_manifest), "--json"],
                ).stdout
            )
            self.assertFalse(nt_cross["title_present"])
            self.assertIn("pixel check failed on frame 1", nt_cross["title_status"])

            # 7. Negative control 2: --no-captions -> score.py reports captions ABSENT.
            no_cap_dir = tmp_dir / "work_no_captions"
            no_cap_edl = no_cap_dir / "edl.json"
            no_cap_mp4 = tmp_dir / "final_no_captions.mp4"
            _run_script(
                "plan_edit.py",
                [
                    "--video",
                    str(raw_video),
                    "--transcript",
                    str(transcript_json),
                    "--inspect",
                    str(inspect_json),
                    "--title",
                    "Title only negative control",
                    "--no-captions",
                    "--out",
                    str(no_cap_edl),
                ],
            )
            _run_script(
                "render.py",
                [
                    "--edl",
                    str(no_cap_edl),
                    "--work-dir",
                    str(no_cap_dir),
                    "--out",
                    str(no_cap_mp4),
                ],
            )
            nc_metrics = json.loads(
                _run_script("score.py", [str(no_cap_mp4), "--json"]).stdout
            )
            self.assertTrue(nc_metrics["title_present"])
            self.assertFalse(nc_metrics["captions_present"])
            self.assertIn("ABSENT", nc_metrics["captions_status"])

            # Cross-manifest pixel negative control for captions.
            nc_cross = json.loads(
                _run_script(
                    "score.py",
                    [str(no_cap_mp4), "--manifest", str(pos_manifest), "--json"],
                ).stdout
            )
            self.assertFalse(nc_cross["captions_present"])
            self.assertIn("pixel check failed", nc_cross["captions_status"])

            # Lingering-caption negative control: point a manifest gap directly at a later active
            # cue's time window and confirm adjacent-cue checking flags the lingering caption.
            pos_manifest_data = json.loads(pos_manifest.read_text(encoding="utf-8"))
            pos_cues = pos_manifest_data["captions"]["cues"]
            self.assertGreaterEqual(len(pos_cues), 2)
            later_cue = pos_cues[-1]
            linger_manifest = tmp_dir / "linger_manifest.json"
            linger_data = json.loads(json.dumps(pos_manifest_data))
            linger_data["captions"]["gaps"] = [
                {
                    "start": round(float(later_cue["start"]), 3),
                    "end": round(float(later_cue["end"]), 3),
                }
            ]
            linger_manifest.write_text(json.dumps(linger_data, indent=2), encoding="utf-8")
            linger_metrics = json.loads(
                _run_script(
                    "score.py",
                    [str(final_video), "--manifest", str(linger_manifest), "--json"],
                ).stdout
            )
            self.assertFalse(linger_metrics["captions_present"])
            self.assertEqual(linger_metrics["caption_verification"]["gaps_clear"], 0)

            # Previous-cue lingering negative control: trim a rendered cue's manifest end earlier
            # and place a strictly non-overlapping gap immediately after that trimmed end while
            # that previous cue is still visibly rendered in final_video, proving score.py's
            # prev_cue branch catches a lingering previous caption.
            target_idx = max(
                range(len(pos_cues)),
                key=lambda i: float(pos_cues[i]["end"]) - float(pos_cues[i]["start"]),
            )
            orig_start = float(pos_cues[target_idx]["start"])
            orig_end = float(pos_cues[target_idx]["end"])
            orig_dur = orig_end - orig_start
            self.assertGreaterEqual(orig_dur, 0.35)
            trimmed_end = round(orig_start + orig_dur * 0.35, 3)
            gap_start = round(trimmed_end + 0.02, 3)
            gap_end = round(orig_end - 0.02, 3)
            self.assertGreater(gap_start, trimmed_end)
            self.assertGreaterEqual(gap_end - gap_start, 0.14)

            prev_linger_data = json.loads(json.dumps(pos_manifest_data))
            prev_linger_data["captions"]["cues"][target_idx]["end"] = trimmed_end
            for cue in prev_linger_data["captions"]["cues"]:
                self.assertFalse(
                    float(cue["start"]) < gap_end and float(cue["end"]) > gap_start,
                    f"Expected non-overlapping gap [{gap_start}, {gap_end}], overlapped {cue}",
                )
            prev_linger_data["captions"]["gaps"] = [{"start": gap_start, "end": gap_end}]
            prev_linger_manifest = tmp_dir / "prev_linger_manifest.json"
            prev_linger_manifest.write_text(
                json.dumps(prev_linger_data, indent=2),
                encoding="utf-8",
            )
            prev_linger_metrics = json.loads(
                _run_script(
                    "score.py",
                    [str(final_video), "--manifest", str(prev_linger_manifest), "--json"],
                ).stdout
            )
            self.assertFalse(prev_linger_metrics["captions_present"])
            self.assertEqual(prev_linger_metrics["caption_verification"]["gaps_checked"], 1)
            self.assertEqual(prev_linger_metrics["caption_verification"]["gaps_clear"], 0)
            self.assertEqual(
                prev_linger_metrics["caption_verification"]["cues_passed"],
                prev_linger_metrics["caption_verification"]["cues_checked"],
            )

            # Stale work_dir invalidation: change edl.json title in existing work_dir and confirm
            # render.py regenerates title_spec.json rather than reusing stale assets.
            updated_edl_data = json.loads(edl_json.read_text(encoding="utf-8"))
            updated_edl_data["title"]["text"] = "Freshly regenerated title"
            edl_json.write_text(json.dumps(updated_edl_data, indent=2), encoding="utf-8")
            rerender_mp4 = tmp_dir / "final_rerender.mp4"
            _run_script(
                "render.py",
                [
                    "--edl",
                    str(edl_json),
                    "--work-dir",
                    str(work_dir),
                    "--out",
                    str(rerender_mp4),
                ],
            )
            refreshed_title_spec = json.loads((work_dir / "title_spec.json").read_text("utf-8"))
            self.assertEqual(refreshed_title_spec["text"], "Freshly regenerated title")
            rerender_metrics = json.loads(
                _run_script("score.py", [str(rerender_mp4), "--json"]).stdout
            )
            self.assertTrue(rerender_metrics["title_present"])

            # 8. Optional features: --hook-json, highlight captions, image overlay, punch-in zoom.
            from PIL import Image

            opt_dir = tmp_dir / "work_options"
            opt_dir.mkdir(parents=True, exist_ok=True)
            overlay_png = opt_dir / "chart_card.png"
            Image.new("RGBA", (600, 400), (59, 130, 246, 255)).save(overlay_png)

            hook_handoff = opt_dir / "hook_handoff.json"
            hook_handoff.write_text(
                json.dumps(
                    {
                        "hook_line": "Put a clear title on screen right at the start.",
                        "title_text": "Start with a frame-1 title",
                        "ending_note": "Pay off with caption pacing.",
                    }
                ),
                encoding="utf-8",
            )
            opt_edl = opt_dir / "edl.json"
            opt_mp4 = tmp_dir / "final_options.mp4"
            _run_script(
                "plan_edit.py",
                [
                    "--video",
                    str(raw_video),
                    "--transcript",
                    str(transcript_json),
                    "--inspect",
                    str(inspect_json),
                    "--hook-json",
                    str(hook_handoff),
                    "--caption-style",
                    "highlight",
                    "--overlays",
                    f"{overlay_png}@0.5:2.0",
                    "--zoom-lines",
                    "1.0:2.2",
                    "--out",
                    str(opt_edl),
                ],
            )
            opt_edl_data = json.loads(opt_edl.read_text(encoding="utf-8"))
            self.assertEqual(opt_edl_data["title"]["text"], "Start with a frame-1 title")
            self.assertEqual(opt_edl_data["captions"]["style"], "highlight")
            self.assertEqual(len(opt_edl_data["overlays"]), 1)
            self.assertEqual(len(opt_edl_data["zoom_lines"]), 1)

            _run_script(
                "render.py",
                [
                    "--edl",
                    str(opt_edl),
                    "--work-dir",
                    str(opt_dir),
                    "--out",
                    str(opt_mp4),
                ],
            )
            opt_metrics = json.loads(
                _run_script("score.py", [str(opt_mp4), "--source", str(raw_video), "--json"]).stdout
            )
            self.assertTrue(opt_metrics["is_vertical_9_16"])
            self.assertTrue(opt_metrics["title_present"])
            self.assertTrue(opt_metrics["captions_present"])
            self.assertEqual(opt_metrics["caption_style"], "highlight")
            self.assertTrue(opt_metrics["overlays_present"])


if __name__ == "__main__":
    unittest.main()
