"""Unit tests for reel-editor: words, audio, layout, planning, drawing and command building.

These need numpy, Pillow and onnxruntime, and nothing else: no ffmpeg, no speech model.
A missing dependency fails the run on purpose. A skipped test would look like a pass.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests import reel_fixtures as fx

if not fx.MISSING:
    import reel  # noqa: E402
    from reel_lib import (  # noqa: E402
        audio,
        check,
        draw,
        faces,
        layout,
        media,
        plan,
        render,
        speech,
    )
    from reel_lib import words as wordlib  # noqa: E402


class TestDependencies(unittest.TestCase):
    def test_test_dependencies_are_installed(self) -> None:
        self.assertEqual(fx.MISSING, [], f"Install the test dependencies: {fx.INSTALL_HINT}")


def _talk(
    text: str = "Um, so, hey everyone, welcome back. Most people charge by the hour, "
    "and that is a mistake. I doubled my income the month I stopped. "
    "Here is exactly how I did it.",
):
    """A small transcript with a leading filler and pauses between the four sentences."""
    words, pauses, cursor = [], [(0.0, 0.5)], 0.5
    for sentence in text.replace(". ", ".|").split("|"):
        chunk, end = fx.timed_words(sentence, cursor)
        words += chunk
        pauses.append((round(end + 0.02, 3), round(end + 1.52, 3)))
        cursor = end + 1.54
    duration = round(cursor, 3)
    pauses[-1] = (pauses[-1][0], duration)
    return words, pauses, duration


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestWords(unittest.TestCase):
    def test_fillers_are_recognised_with_punctuation(self) -> None:
        for text in ("Um,", "uh", "Ah,", "Hmm."):
            self.assertTrue(wordlib.is_filler(text), text)
        for text in ("umbrella", "a", "her", "ahead"):
            self.assertFalse(wordlib.is_filler(text), text)

    def test_find_span_exact_and_after(self) -> None:
        words, _ = fx.timed_words("we ship it and then we ship it again", 0.0)
        self.assertEqual(wordlib.find_span(words, "we ship it"), (0, 2))
        self.assertEqual(wordlib.find_span(words, "We ship it!", after=3), (5, 7))
        self.assertIsNone(wordlib.find_span(words, "completely different words here"))

    def test_find_span_keeps_a_misheard_first_word_inside_the_match(self) -> None:
        # The speech model heard "Oday" for "Today". Dropping the line must take that word too.
        words, _ = fx.timed_words("welcome back. Oday I want to talk about pricing your work.", 0.0)
        span = wordlib.find_span(words, "Today I want to talk about pricing your work")
        self.assertEqual(span, (2, 10))

    def test_find_span_does_not_pull_in_the_previous_sentence(self) -> None:
        # The speaker's "I" was not transcribed. The match must not grab "mistake." instead.
        words, _ = fx.timed_words("that is a mistake. Doubled my income the month I stopped.", 0.0)
        span = wordlib.find_span(words, "I doubled my income the month I stopped")
        self.assertEqual(span, (4, 10))

    def test_apply_fix_keeps_the_time_span(self) -> None:
        words, _ = fx.timed_words("we use clawed code daily", 1.0)
        fixed = wordlib.apply_fix(words, "clawed code", "Claude Code")
        self.assertEqual([w["text"] for w in fixed], ["we", "use", "Claude", "Code", "daily"])
        self.assertAlmostEqual(fixed[2]["start"], words[2]["start"], places=3)
        self.assertAlmostEqual(fixed[3]["end"], words[3]["end"], places=3)
        merged = wordlib.apply_fix(words, "clawed code", "Claude")
        self.assertEqual(len(merged), 4)
        self.assertIsNone(wordlib.apply_fix(words, "not in there", "x"))

    def test_sentences_and_retake_detection(self) -> None:
        words, end = fx.timed_words(
            "So the first thing is. So the first thing you need is focus.", 0.0
        )
        sents = wordlib.sentences(words)
        self.assertEqual(len(sents), 2)
        self.assertEqual(wordlib.possible_retakes(sents), [1])
        self.assertEqual(sents[1]["last"], len(words) - 1)
        self.assertAlmostEqual(sents[1]["end"], end, places=3)

    def _cues(self, text: str, **kwargs):
        words, _ = fx.timed_words(text, 0.0)
        out = [{**w, "src": i} for i, w in enumerate(words)]
        return wordlib.build_cues(out, **kwargs)

    def test_no_caption_runs_across_a_sentence_end(self) -> None:
        cues = self._cues("This is one. And this is two! Is this three? Yes it really is.")
        for cue in cues:
            inner = [w["text"] for w in cue["words"][:-1]]
            self.assertFalse(any(wordlib.ends_sentence(t) for t in inner), cue["text"])

    def test_captions_respect_word_and_character_limits(self) -> None:
        cues = self._cues(
            "Extraordinarily complicated infrastructure decisions need careful thought every time.",
            max_words=3,
            max_chars=18,
        )
        for cue in cues:
            self.assertLessEqual(len(cue["words"]), 3)
            if len(cue["words"]) > 1:
                self.assertLessEqual(len(cue["text"]), 18, cue["text"])

    def test_captions_do_not_end_on_a_weak_word_or_strand_one(self) -> None:
        cues = self._cues("I went to the market for a loaf of bread today", max_chars=22)
        texts = [c["text"] for c in cues]
        self.assertNotEqual(texts[-1].split(), ["today"], texts)
        for text in texts[:-1]:
            self.assertNotIn(text.split()[-1].lower(), {"the", "a", "of", "to", "for"}, texts)

    def test_captions_break_at_a_pause_and_at_a_content_cut(self) -> None:
        out = [
            {"text": "one", "start": 0.0, "end": 0.3, "src": 0},
            {"text": "two", "start": 1.2, "end": 1.5, "src": 1},  # after a 0.9s pause
            {"text": "nine", "start": 1.55, "end": 1.8, "src": 8},  # words 2 to 7 were cut
        ]
        self.assertEqual([c["text"] for c in wordlib.build_cues(out)], ["one", "two", "nine"])

    def test_a_caption_that_would_flash_borrows_time_from_the_next(self) -> None:
        out = [
            {"text": "pricing.", "start": 1.0, "end": 1.1, "src": 0},
            {"text": "Most", "start": 1.1, "end": 1.5, "src": 1},
            {"text": "freelancers", "start": 1.5, "end": 2.4, "src": 2},
        ]
        cues = wordlib.build_cues(out)
        self.assertGreaterEqual(cues[0]["end"] - cues[0]["start"], 0.28)
        self.assertEqual(cues[1]["start"], cues[0]["end"])

    def test_caption_times_are_ordered_and_never_overlap(self) -> None:
        cues = self._cues(
            "A fairly ordinary sentence. Followed by another one, with a comma in it."
        )
        for prev, cur in zip(cues, cues[1:]):
            self.assertLessEqual(prev["end"], cur["start"] + 1e-6)
            self.assertLess(prev["start"], prev["end"])


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestAudio(unittest.TestCase):
    PARTS = [
        ("quiet", 0.8),
        ("talk", 2.0),
        ("quiet", 1.5),
        ("talk", 1.6),
        ("quiet", 0.3),
        ("talk", 1.2),
        ("quiet", 2.2),
        ("talk", 1.8),
        ("quiet", 0.6),
    ]
    LONG = [(2.8, 4.3), (7.4, 9.6)]  # the two long silences inside the clip

    def _pauses(self, noise_db):
        samples = fx.speech_like(self.PARTS, noise_db=noise_db)
        env = audio.envelope_db(samples, fx.RATE)
        levels = audio.measure_levels(env)
        return audio.find_pauses(env, levels), levels

    def test_the_same_pauses_are_found_in_a_quiet_room_and_a_noisy_one(self) -> None:
        for noise_db in (None, -60.0, -45.0, -35.0):
            pauses, levels = self._pauses(noise_db)
            self.assertTrue(levels.reliable, noise_db)
            for a, b in self.LONG:
                match = [p for p in pauses if abs(p[0] - a) <= 0.08 and abs(p[1] - b) <= 0.08]
                self.assertEqual(len(match), 1, f"noise {noise_db}: {pauses}")

    def test_short_gaps_between_phrases_are_seen_but_not_long(self) -> None:
        pauses, _ = self._pauses(-45.0)
        short = [p for p in pauses if abs(p[0] - 5.9) <= 0.08]
        self.assertEqual(len(short), 1)
        self.assertLess(short[0][1] - short[0][0], 0.45)

    def test_levels_are_flagged_unreliable_when_noise_is_as_loud_as_the_voice(self) -> None:
        _, levels = self._pauses(-14.0)
        self.assertFalse(levels.reliable)

    def test_a_sound_that_carries_a_word_is_never_absorbed(self) -> None:
        pauses = [(1.0, 2.0), (2.4, 3.4)]
        # The word's midpoint (1.95) sits inside the first pause, but its range reaches
        # the sound between the pauses. That sound is the word and must be kept.
        merged, absorbed = audio.merge_across_noises(pauses, [(1.7, 2.2)])
        self.assertEqual((merged, absorbed), (pauses, 0))
        merged, absorbed = audio.merge_across_noises(pauses, [(0.2, 0.9), (3.6, 4.0)])
        self.assertEqual((merged, absorbed), ([(1.0, 3.4)], 1))

    def test_words_are_pulled_out_of_the_silence_around_them(self) -> None:
        pauses = [(0.0, 1.22), (3.69, 5.82)]
        words = [
            fx.word("Um,", 0.82, 1.44),
            fx.word("so,", 1.68, 1.88),
            fx.word("back.", 3.32, 3.9),
            fx.word("Today", 5.3, 5.7),
        ]
        settled = audio.settle_words(words, pauses, 8.0)
        self.assertEqual((settled[0]["start"], settled[0]["end"]), (1.22, 1.44))
        self.assertEqual(settled[2]["end"], 3.69)
        self.assertGreaterEqual(settled[3]["start"], 5.82)  # wholly in silence: moved to the sound
        for prev, cur in zip(settled, settled[1:]):
            self.assertLessEqual(prev["end"], cur["start"])
        self.assertEqual(words[0]["start"], 0.82, "the input must not be changed")

    def test_a_word_squeezed_to_nothing_gets_its_sound_back(self) -> None:
        # The model gave "pricing" two hundredths of a second, half a second late.
        words = [
            fx.word("about", 4.0, 4.3),
            fx.word("pricing", 5.07, 5.09),
            fx.word("your", 5.1, 5.3),
        ]
        settled = audio.settle_words(words, [(0.0, 3.9), (6.0, 7.0)], 7.0)
        self.assertLess(settled[1]["start"], 4.6)
        self.assertGreaterEqual(settled[1]["start"], settled[0]["end"])
        apart = audio.settle_words(words, [(0.0, 3.9), (4.35, 5.0), (6.0, 7.0)], 7.0)
        self.assertGreaterEqual(apart[1]["start"], 5.0, "a real pause before it is left alone")

    def test_transcript_gaps_stand_in_when_audio_cannot_show_pauses(self) -> None:
        words = [fx.word("one", 0.0, 0.4), fx.word("two", 2.0, 2.4), fx.word("three", 2.5, 2.9)]
        self.assertEqual(audio.pauses_from_words(words, []), [(0.6, 1.8)])
        self.assertEqual(audio.pauses_from_words(words, [(0.5, 1.9)]), [])

    def test_quietest_point_finds_the_dip(self) -> None:
        samples = fx.speech_like([("talk", 1.0), ("quiet", 0.06), ("talk", 1.0)])
        env = audio.envelope_db(samples, fx.RATE)
        self.assertAlmostEqual(audio.quietest_point(env, 1.0, 0.15), 1.03, delta=0.04)


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestLayout(unittest.TestCase):
    def test_wide_clip_is_cropped_around_an_off_centre_speaker(self) -> None:
        framing = layout.choose_framing(1920, 1080, fx.face(cx=0.7, width=0.1))
        self.assertEqual((framing["mode"], framing["axis"]), ("crop", "x"))
        self.assertAlmostEqual(framing["face"]["cx"], 0.5, delta=0.02)
        self.assertTrue(framing["face"]["in_frame"])

    def test_speaker_at_the_edge_stays_in_frame(self) -> None:
        framing = layout.choose_framing(1920, 1080, fx.face(cx=0.95, width=0.08))
        self.assertEqual(framing["offset"], 1.0)
        self.assertTrue(framing["face"]["in_frame"])

    def test_wide_clip_without_a_face_keeps_the_whole_picture(self) -> None:
        framing = layout.choose_framing(1920, 1080, {"found": False})
        self.assertEqual(framing["mode"], "fit")
        self.assertEqual(framing["band_height"], 608)
        self.assertEqual(framing["band_top"], 656)
        self.assertIn("no face", framing["reason"])

    def test_two_people_and_a_moving_speaker_keep_the_whole_picture(self) -> None:
        two = layout.choose_framing(1920, 1080, fx.face(people=2))
        self.assertEqual(two["mode"], "fit")
        moving = layout.choose_framing(1920, 1080, fx.face(spread=0.2))
        self.assertEqual(moving["mode"], "fit")
        forced = layout.choose_framing(1920, 1080, fx.face(people=2), "crop")
        self.assertEqual(forced["mode"], "crop")

    def test_vertical_clip_is_left_alone_and_taller_is_cropped_on_height(self) -> None:
        self.assertEqual(layout.choose_framing(1080, 1920, fx.face())["mode"], "full")
        self.assertEqual(layout.choose_framing(2160, 3840, {"found": False})["mode"], "full")
        tall = layout.choose_framing(1080, 2340, fx.face(top=0.3, bottom=0.5))
        self.assertEqual((tall["mode"], tall["axis"]), ("crop", "y"))
        self.assertGreater(tall["face"]["top"], 0.05)
        self.assertLess(tall["face"]["bottom"], 0.7)

    def test_captions_sit_under_the_chin_inside_the_safe_area(self) -> None:
        for bottom in (0.2, 0.45, 0.6, 0.8):
            framing = layout.choose_framing(1080, 1920, fx.face(top=bottom - 0.2, bottom=bottom))
            centre = layout.caption_centre(framing)
            self.assertGreaterEqual(centre, layout.CAPTION_CENTER_MIN)
            self.assertLessEqual(centre + draw.STRIP_H // 2 - 60, layout.SAFE_BOTTOM)
        lowered = layout.caption_centre(layout.choose_framing(1080, 1920, fx.face()), 1400)
        self.assertEqual(lowered, layout.SAFE_BOTTOM - 100)

    def test_unknown_framing_mode_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            layout.choose_framing(1920, 1080, fx.face(), "stretch")


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestPlan(unittest.TestCase):
    def setUp(self) -> None:
        self.words, self.pauses, self.duration = _talk()
        self.analysis = fx.analysis(self.duration, self.pauses)

    def _plan(self, **edit):
        return plan.build_plan(self.analysis, self.words, edit)

    @staticmethod
    def _spoken(built) -> str:
        return " ".join(c["text"] for c in built["cues"])

    def test_long_pauses_are_shortened_and_nothing_else_is_lost(self) -> None:
        built = self._plan(keep_fillers=True)
        self.assertEqual(built["stats"]["words_out"], len(self.words))
        self.assertEqual(self._spoken(built), " ".join(w["text"] for w in self.words))
        gaps = [b["start"] - a["end"] for a, b in zip(built["segments"], built["segments"][1:])]
        self.assertEqual(len(gaps), 3)
        expected = self.duration - 0.42 - 3 * (1.5 - 0.25) - (1.52 - 0.35)
        self.assertAlmostEqual(built["duration"], expected, delta=0.12)

    def test_segments_sit_on_frame_boundaries_and_do_not_overlap(self) -> None:
        built = self._plan()
        for seg in built["segments"]:
            for key in ("start", "end"):
                self.assertAlmostEqual(seg[key] * 30, round(seg[key] * 30), places=3)
        for prev, cur in zip(built["segments"], built["segments"][1:]):
            self.assertLess(prev["end"], cur["start"])

    def test_short_pauses_are_left_alone(self) -> None:
        analysis = fx.analysis(4.0, [(1.0, 1.4)])
        words = [fx.word("one", 0.2, 1.0), fx.word("two", 1.4, 2.2), fx.word("three.", 2.3, 3.9)]
        built = plan.build_plan(analysis, words, {})
        self.assertEqual(len(built["segments"]), 1)
        self.assertAlmostEqual(built["duration"], 4.0, delta=0.05)

    def test_fillers_are_cut_from_the_audio_and_the_captions(self) -> None:
        built = self._plan()
        self.assertEqual(built["stats"]["fillers_removed"], 1)
        self.assertNotIn("Um", self._spoken(built))
        self.assertGreaterEqual(built["segments"][0]["start"], self.words[0]["end"] - 0.01)
        kept = self._plan(keep_fillers=True)
        self.assertIn("Um,", self._spoken(kept))

    def test_a_filler_stretched_into_the_opening_silence_is_still_cut(self) -> None:
        # The speech model put "Um," at 0.82 to 1.44 although sound only starts at 1.22.
        analysis = fx.analysis(6.0, [(0.0, 1.22), (3.7, 6.0)])
        words = [
            fx.word("Um,", 0.82, 1.44),
            fx.word("so,", 1.68, 1.88),
            fx.word("hey", 2.16, 2.32),
            fx.word("everyone.", 2.32, 3.7),
        ]
        built = plan.build_plan(analysis, words, {})
        self.assertGreaterEqual(built["segments"][0]["start"], 1.44)
        self.assertLessEqual(built["segments"][0]["start"], 1.68)

    def test_dropping_a_line_removes_its_audio_and_its_captions(self) -> None:
        built = self._plan(drop=["Most people charge by the hour, and that is a mistake"])
        spoken = self._spoken(built)
        self.assertNotIn("mistake", spoken)
        self.assertIn("welcome back.", spoken)
        self.assertIn("I doubled my income", spoken)
        self.assertEqual(built["stats"]["lines_dropped"], 1)
        first, last = wordlib.find_span(self.words, "Most people charge by the hour")
        for seg in built["segments"]:
            self.assertFalse(
                seg["start"] < self.words[first]["end"] and seg["end"] > self.words[first]["start"]
            )

    def test_captions_are_timed_from_the_kept_speech_after_a_drop(self) -> None:
        full = self._plan()
        cut = self._plan(drop=["Most people charge by the hour, and that is a mistake"])
        target = "I doubled my"

        def start_of(built):
            return next(c["start"] for c in built["cues"] if c["text"].startswith(target))

        removed = full["duration"] - cut["duration"]
        self.assertGreater(removed, 2.0)
        self.assertAlmostEqual(start_of(full) - start_of(cut), removed, delta=0.1)
        self.assertLessEqual(cut["cues"][-1]["end"], cut["duration"] + 1e-6)

    def test_the_hook_line_moves_to_the_front_once(self) -> None:
        built = self._plan(hook="I doubled my income the month I stopped")
        self.assertTrue(built["hook_moved"])
        self.assertTrue(built["segments"][0]["hook"])
        spoken = self._spoken(built)
        self.assertTrue(spoken.startswith("I doubled my"), spoken)
        self.assertEqual(spoken.count("doubled"), 1)
        self.assertEqual(built["stats"]["words_out"], len(self.words) - 1)
        self.assertEqual(self._plan()["duration"], built["duration"])

    def test_a_hook_that_was_never_said_is_reported_not_invented(self) -> None:
        built = self._plan(hook="Nobody tells you this about pricing")
        self.assertFalse(built["hook_moved"])
        self.assertTrue(any("not said in this recording" in w for w in built["warnings"]))

    def test_a_hook_already_at_the_start_is_left_where_it_is(self) -> None:
        built = self._plan(hook="so, hey everyone, welcome back")
        self.assertFalse(built["hook_moved"])
        self.assertFalse(built["segments"][0]["hook"])

    def test_missing_drop_and_overlay_are_reported(self) -> None:
        built = self._plan(
            drop=["this was never said at all"],
            overlays=[{"file": "/nowhere/chart.png", "at": "welcome back"}],
        )
        self.assertEqual(len(built["warnings"]), 2)
        self.assertEqual(built["overlays"], [])

    def test_overlays_and_zooms_follow_the_phrase_to_its_new_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from PIL import Image

            picture = Path(tmp) / "chart@2x.png"
            Image.new("RGB", (64, 36), (20, 200, 60)).save(picture)
            built = self._plan(
                drop=["so, hey everyone, welcome back"],
                overlays=[{"file": str(picture), "at": "I doubled my income", "seconds": 2.0}],
                zooms=["that is a mistake"],
            )
        cue = next(c for c in built["cues"] if c["text"].startswith("I doubled"))
        self.assertAlmostEqual(built["overlays"][0]["start"], cue["start"], delta=0.05)
        self.assertAlmostEqual(
            built["overlays"][0]["end"] - built["overlays"][0]["start"], 2.0, delta=0.01
        )
        self.assertEqual(built["overlays"][0]["kind"], "image")
        self.assertEqual(len(built["zooms"]), 1)
        self.assertLess(built["zooms"][0]["end"], built["overlays"][0]["start"])

    def test_loudness_gain_aims_at_the_target(self) -> None:
        self.assertEqual(self._plan()["gain_db"], 6.0)
        self.assertEqual(self._plan(loudness=-16)["gain_db"], 4.0)

    def test_loudness_can_be_left_as_recorded(self) -> None:
        untouched = self._plan(loudness=False)
        self.assertEqual(untouched["gain_db"], 0.0)
        self.assertIs(untouched["edit"]["loudness"], False)

    def test_loudness_takes_a_sensible_target_or_false_and_nothing_else(self) -> None:
        self.assertEqual(plan.merged_edit({"loudness": True})["loudness"], -14.0)
        self.assertEqual(plan.merged_edit({"loudness": "-16"})["loudness"], -16.0)
        self.assertIs(plan.merged_edit({"loudness": False})["loudness"], False)
        self.assertLessEqual(self._plan(loudness=True)["gain_db"], 6.0)
        for bad in ("loud", 5, -60, [1]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                plan.merged_edit({"loudness": bad})
        for bad in ("abc", True, [1]):
            with self.assertRaises(ValueError, msg=repr(bad)) as raised:
                plan.merged_edit({"title_seconds": bad})
            self.assertIn("title_seconds", str(raised.exception))

    def test_an_opening_line_with_no_sound_of_its_own_stays_where_it_is(self) -> None:
        # The speech model sometimes writes a stray word that runs on into a pause. Asked to
        # open on that line, the plan used to lose the word and move nothing, without a word.
        import numpy as np

        words = [
            fx.word("Second,", 0.4, 0.8),
            fx.word("three", 0.8, 1.2),
            fx.word("packages.", 1.2, 1.9),
            fx.word("And", 1.9, 2.96),
            *fx.timed_words("Third, I raised my prices.", 4.6)[0],
            *fx.timed_words("You need better pricing.", 8.0)[0],
        ]
        end = words[-1]["end"] + 0.3
        third_ends = next(w["end"] for w in words if w["text"] == "prices.")
        pauses = [(0.0, 0.38), (1.915, 4.5), (third_ends + 0.05, 7.95)]
        analysis = fx.analysis(end, pauses)
        env = np.full(int(end * 100), -20.0, dtype=np.float32)
        for a, b in pauses:
            env[int(a * 100) : int(b * 100)] = -70.0
        plain = plan.build_plan(analysis, words, {"keep_fillers": True}, env)
        built = plan.build_plan(analysis, words, {"keep_fillers": True, "hook": 2}, env)
        self.assertFalse(built["hook_moved"])
        self.assertEqual(built["stats"]["words_out"], len(words))
        self.assertEqual(self._spoken(built), self._spoken(plain))
        self.assertTrue(any("could not be lifted out" in w for w in built["warnings"]))
        # The same goes for a line that is nothing but a filler.
        umm = [fx.word("Hello", 0.4, 0.8), fx.word("there.", 0.8, 1.3), fx.word("Um.", 3.0, 3.3)]
        umm += fx.timed_words("Here is the point.", 5.0)[0]
        built = plan.build_plan(
            fx.analysis(7.5, [(0.0, 0.38), (1.32, 2.98), (3.32, 4.98)]), umm, {"hook": 2}
        )
        self.assertFalse(built["hook_moved"])
        self.assertTrue(any("could not be lifted out" in w for w in built["warnings"]))

    def test_a_title_with_nothing_the_fonts_can_draw_is_left_off(self) -> None:
        built = self._plan(title="\U0001f389 \U0001f525")
        self.assertIsNone(built["title"])
        self.assertTrue(any("no title was added" in w for w in built["warnings"]))
        self.assertIsNotNone(self._plan(title="Launch day \U0001f389")["title"])

    def test_an_overlay_number_is_a_line_and_a_time_ends_in_s(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from PIL import Image

            picture = Path(tmp) / "chart.png"
            Image.new("RGB", (64, 36), (20, 200, 60)).save(picture)

            def placed(at, **more):
                return self._plan(overlays=[{"file": str(picture), "at": at}], **more)

            by_words = placed("I doubled my income the month I stopped")["overlays"][0]
            for line in (3, "3", 3.0, "3-3"):
                self.assertEqual(placed(line)["overlays"][0]["start"], by_words["start"], line)
            plain = self._plan()
            source = self.words[1]["start"] + 0.05  # just inside the second word
            timed = placed(f"{source}s")["overlays"][0]
            first = plain["segments"][0]
            self.assertAlmostEqual(
                timed["start"], first["out_start"] + source - first["start"], delta=0.05
            )
            for bad in (2.5, "2.5"):
                with self.assertRaises(ValueError, msg=repr(bad)) as raised:
                    placed(bad)
                self.assertIn('"2.5s"', str(raised.exception))
            missing = placed(99)
            self.assertEqual(missing["overlays"], [])
            self.assertTrue(any("line 99 is not in" in w for w in missing["warnings"]))
            cut = placed(1, drop=[1])
            self.assertEqual(cut["overlays"], [])

    def test_pictures_are_recognised_by_opening_them_not_by_their_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from PIL import Image

            still = Image.new("RGB", (64, 36), (20, 200, 60))
            tiff, gif, odd = Path(tmp) / "scan.tiff", Path(tmp) / "loop.gif", Path(tmp) / "shot"
            still.save(tiff)
            still.save(odd, format="PNG")  # a picture with no extension at all
            other = Image.new("RGB", (64, 36), (200, 40, 40))
            still.save(gif, save_all=True, append_images=[other, still], duration=80, loop=0)
            built = self._plan(
                overlays=[
                    {"file": str(tiff), "at": 2},
                    {"file": str(gif), "at": 3},
                    {"file": str(odd), "at": 4},
                ]
            )
        self.assertEqual([o["kind"] for o in built["overlays"]], ["image"] * 3)
        self.assertEqual(sum("is animated" in w for w in built["warnings"]), 1)

    def test_lines_can_be_given_by_their_number_in_the_transcript(self) -> None:
        built = self._plan(hook="3", drop=[1, "4"])
        spoken = self._spoken(built)
        self.assertTrue(spoken.startswith("I doubled my"), spoken)
        self.assertNotIn("welcome", spoken)
        self.assertNotIn("exactly", spoken)
        self.assertIn("Most people charge", spoken)
        self.assertEqual(built["stats"]["lines_dropped"], 2)
        self.assertTrue(any("9" in w for w in self._plan(drop=["9"])["warnings"]))

    def test_a_short_phrase_that_is_a_whole_line_matches_that_line(self) -> None:
        words, _ = fx.timed_words("We tried it, and it failed. And. Then we tried again.", 0.0)
        built = plan.build_plan(fx.analysis(6.0, []), words, {"drop": ["And"]})
        self.assertEqual(self._spoken(built), "We tried it, and it failed. Then we tried again.")

    def test_part_of_a_sentence_as_the_hook_moves_the_whole_sentence(self) -> None:
        built = self._plan(hook="Most people charge by the hour")
        spoken = self._spoken(built)
        self.assertTrue(spoken.startswith("Most people charge by the hour, and that is a mistake."))
        self.assertEqual(spoken.count("mistake"), 1)
        self.assertTrue(any("widened to the whole sentence" in w for w in built["warnings"]))

    def test_a_moved_line_is_tightened_like_any_other(self) -> None:
        # The opening line has an um and a long pause inside it. Neither should survive.
        words = [
            fx.word("Welcome", 0.5, 0.9),
            fx.word("back.", 0.95, 1.4),
            fx.word("First,", 3.0, 3.4),
            fx.word("um,", 3.45, 3.8),
            fx.word("price", 3.85, 4.2),
            fx.word("the", 6.2, 6.4),
            fx.word("outcome.", 6.45, 7.0),
        ]
        pauses = [(0.0, 0.45), (1.45, 2.95), (4.25, 6.15), (7.05, 8.0)]
        # The two second pause splits the line in two in the printed transcript: lines 2 and 3.
        built = plan.build_plan(fx.analysis(8.0, pauses), words, {"hook": "2-3"})
        front = [seg for seg in built["segments"] if seg["hook"]]
        self.assertEqual(self._spoken(built), "First, price the outcome. Welcome back.")
        self.assertEqual(built["stats"]["fillers_removed"], 1)
        self.assertEqual(len(front), 3, "cut at the um and again at the pause")
        self.assertTrue(all(seg["hook"] for seg in built["segments"][:3]))
        pause_left = front[2]["start"] - front[1]["end"]
        self.assertAlmostEqual(pause_left, (6.15 - 4.25) - 0.25, delta=0.1)

    def test_a_zoom_never_runs_across_a_moved_line(self) -> None:
        built = self._plan(
            hook="3", zooms=["that is a mistake. I doubled my income the month I stopped"]
        )
        self.assertEqual(len(built["zooms"]), 1)
        self.assertLess(built["zooms"][0]["end"] - built["zooms"][0]["start"], 3.0)

    def test_fillers_are_only_removed_from_english(self) -> None:
        words, _ = fx.timed_words("Er sagt, er kommt um acht.", 0.2)
        german = plan.build_plan(fx.analysis(4.0, []), words, {}, None, "de")
        self.assertEqual(self._spoken(german), "Er sagt, er kommt um acht.")
        english = plan.build_plan(fx.analysis(4.0, []), words, {}, None, "en")
        self.assertNotIn("um", self._spoken(english))

    def test_choices_in_the_wrong_shape_are_explained_not_crashed_on(self) -> None:
        self.assertEqual(plan.merged_edit({"drop": "one line"})["drop"], ["one line"])
        self.assertEqual(plan.merged_edit({"max_pause": 0.2})["pause"], 0.12)
        for bad in (["a list"], {"overlays": ["chart.png@phrase"]}, {"font": "/nowhere/font.ttf"},
                    {"max_pause": "long"}, {"pause": 0.5, "max_pause": 0.3}):  # fmt: skip
            with self.assertRaises(ValueError, msg=str(bad)):
                plan.merged_edit(bad)

    def test_an_unreadable_overlay_is_left_out_with_a_note(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.png"
            broken.write_bytes(b"this is not a picture")
            built = self._plan(overlays=[{"file": str(broken), "at": "welcome back"}])
        self.assertEqual(built["overlays"], [])
        self.assertTrue(any("not a picture or video" in w for w in built["warnings"]))

    def test_an_emoji_in_the_title_is_reported_and_left_off(self) -> None:
        built = self._plan(title="Stop billing by the hour \U0001f525")
        self.assertEqual(built["title"]["text"], "Stop billing by the hour")
        self.assertTrue(built["title"]["own_font"])
        self.assertTrue(any("Emoji are not supported" in w for w in built["warnings"]))

    def test_unknown_options_and_styles_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self._plan(tittle="typo")
        with self.assertRaises(ValueError):
            self._plan(style="comic")
        with self.assertRaises(ValueError):
            self._plan(pause=0.9)

    def test_a_clip_with_no_words_still_plans(self) -> None:
        built = plan.build_plan(fx.analysis(6.0, [(2.0, 4.0)]), [], {"title": "Quiet"})
        self.assertEqual(built["cues"], [])
        self.assertEqual(len(built["segments"]), 2)
        self.assertEqual(built["title"]["lines"], ["Quiet"])

    def test_title_goes_above_the_head_or_under_the_chin(self) -> None:
        roomy = plan.build_plan(
            fx.analysis(self.duration, self.pauses, face=fx.face(top=0.42, bottom=0.62)),
            self.words,
            {"title": "Stop billing by the hour"},
        )
        self.assertEqual(roomy["title"]["place"], "top")
        self.assertTrue(roomy["title"]["clear"])
        self.assertLess(roomy["title"]["bottom"], 0.42 * 1920)
        cramped = plan.build_plan(
            fx.analysis(self.duration, self.pauses, face=fx.face(top=0.14, bottom=0.36)),
            self.words,
            {"title": "Stop billing by the hour"},
        )
        self.assertEqual(cramped["title"]["place"], "under")
        self.assertTrue(cramped["title"]["clear"])
        self.assertGreater(cramped["title"]["top"], 0.36 * 1920)
        self.assertGreaterEqual(cramped["caption_centre"], cramped["title"]["bottom"] + 150)
        self.assertEqual(cramped["title"]["end"], 4.0)


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestDraw(unittest.TestCase):
    CUE = {
        "start": 1.0,
        "end": 2.0,
        "words": [
            {"text": "three", "start": 1.0, "end": 1.3},
            {"text": "simple", "start": 1.3, "end": 1.6},
            {"text": "packages.", "start": 1.6, "end": 2.0},
        ],
    }

    def test_every_style_draws_a_caption_inside_the_side_margins(self) -> None:
        for style in draw.STYLES:
            frames, info = draw.caption_frames(self.CUE, style, highlight=False)
            self.assertEqual(len(frames), 1)
            image = frames[0][2]
            self.assertEqual(image.size, (1080, draw.STRIP_H))
            left, top, right, bottom = image.getbbox()
            self.assertGreaterEqual(left, layout.SAFE_SIDE, style)
            self.assertLessEqual(right, 1080 - layout.SAFE_SIDE, style)
            self.assertGreater(bottom - top, 40, style)
            self.assertNotIn(".", info["text"])

    def test_highlighting_draws_one_frame_per_spoken_word(self) -> None:
        frames, _ = draw.caption_frames(self.CUE, "punch", highlight=True)
        self.assertEqual([f[3] for f in frames], [0, 1, 2])
        self.assertEqual((frames[0][0], frames[-1][1]), (1.0, 2.0))
        self.assertNotEqual(frames[0][2].tobytes(), frames[1][2].tobytes())

    def test_a_very_long_word_is_shrunk_to_fit(self) -> None:
        cue = {
            "start": 0,
            "end": 1,
            "words": [
                {"text": "Pneumonoultramicroscopicsilicovolcanoconiosis", "start": 0, "end": 1}
            ],
        }
        frames, info = draw.caption_frames(cue, "punch", highlight=False)
        left, _top, right, _bottom = frames[0][2].getbbox()
        self.assertGreaterEqual(left, 20)
        self.assertLessEqual(right, 1060)
        self.assertLess(info["size"], draw.STYLES["punch"]["caption"]["size"])

    def test_title_is_drawn_where_the_layout_placed_it(self) -> None:
        framing = layout.choose_framing(1080, 1920, fx.face(top=0.42, bottom=0.62))
        for style in draw.STYLES:
            placed = draw.title_layout("The pricing mistake most freelancers make", style, framing)
            self.assertTrue(placed["fits"], style)
            self.assertLessEqual(len(placed["lines"]), 3)
            image, _bbox = draw.title_image(placed, style)
            left, top, right, bottom = image.getbbox()
            self.assertGreaterEqual(top, layout.SAFE_TOP, style)
            self.assertLessEqual(bottom, placed["bottom"] + 24, style)
            self.assertGreaterEqual(left, layout.SAFE_SIDE - 20, style)
            self.assertLessEqual(right, 1080 - layout.SAFE_SIDE + 20, style)

    def test_a_title_too_long_for_the_frame_is_refused_quickly(self) -> None:
        import time

        framing = layout.choose_framing(1080, 1920, fx.face(top=0.42, bottom=0.62))
        started = time.time()
        for style in draw.STYLES:
            with self.assertRaises(draw.TitleTooLong):
                draw.title_layout(" ".join(["extraordinarily"] * 40), style, framing)
        self.assertLess(time.time() - started, 2.0, "laying out a long title must not hang")
        with self.assertRaises(draw.TitleTooLong) as raised:
            draw.title_layout(
                "Supercalifragilisticexpialidociousnessesque pricing", "clean", framing
            )
        self.assertIn("fewer or shorter words", str(raised.exception))
        self.assertNotIn("seven", str(raised.exception))

    def test_a_long_but_possible_title_stays_inside_the_frame(self) -> None:
        framing = layout.choose_framing(1080, 1920, fx.face(top=0.42, bottom=0.62))
        text = "The one pricing mistake that nearly every new freelancer makes in year one"
        for style in draw.STYLES:
            placed = draw.title_layout(text, style, framing)
            self.assertLessEqual(len(placed["lines"]), 3, style)
            self.assertLessEqual(placed["size"], draw.STYLES[style]["title"]["size"], style)
            image, _bbox = draw.title_image(placed, style)
            left, top, right, bottom = image.getbbox()
            self.assertGreaterEqual(left, 40, style)
            self.assertLessEqual(right, 1040, style)
            self.assertGreaterEqual(top, layout.SAFE_TOP, style)
            self.assertLessEqual(bottom, layout.SAFE_BOTTOM, style)

    def test_title_lines_are_balanced_not_stranded(self) -> None:
        font = draw.pick_font(draw.STYLES["clean"]["title"], 74, "x")[0]
        words = "The pricing mistake most freelancers make".split()
        for width in (700, 832):
            lines = draw._balanced_lines(font, words, width, 3)
            self.assertEqual(" ".join(lines).split(), words)
            self.assertGreater(min(len(line.split()) for line in lines), 1, lines)
        self.assertIsNone(draw._balanced_lines(font, words, 300, 3))

    def test_an_emoji_is_left_out_and_the_style_font_is_kept(self) -> None:
        spec = draw.STYLES["punch"]["title"]
        text = "Stop billing by the hour \U0001f525"
        self.assertEqual(draw.clean_text(text, spec), "Stop billing by the hour")
        self.assertEqual(draw.left_out(text, spec), ["\U0001f525"])
        self.assertTrue(draw.uses_own_font(text, spec))
        framing = layout.choose_framing(1080, 1920, fx.face(top=0.42, bottom=0.62))
        placed = draw.title_layout(text, "punch", framing)
        self.assertEqual(placed["text"], "STOP BILLING BY THE HOUR")
        self.assertEqual(placed["font"], "Anton-Regular.ttf")

    def test_text_no_font_can_draw_is_reported_instead_of_shown_as_boxes(self) -> None:
        spec = draw.STYLES["clean"]["caption"]
        self.assertTrue(draw.can_draw("Plain words, déjà vu", spec))
        original = draw._system_font_for
        draw._system_font_for = lambda needed: None
        draw._font_choice.cache_clear()
        try:
            self.assertFalse(draw.can_draw("日本語", spec))
            words = [fx.word("日本語", 0.2, 0.8)]
            built = plan.build_plan(fx.analysis(1.0, []), words, {})
            self.assertTrue(any("--font" in w for w in built["warnings"]))
        finally:
            draw._system_font_for = original
            draw._font_choice.cache_clear()

    def test_card_keeps_its_shape_and_stays_above_the_captions(self) -> None:
        geometry = draw.card_geometry(1600, 900, centre_y=700, lowest=1100)
        self.assertAlmostEqual(geometry["w"] / geometry["h"], 16 / 9, delta=0.02)
        self.assertGreaterEqual(geometry["y"], layout.SAFE_TOP)
        self.assertLessEqual(geometry["y"] + geometry["h"], 1100)
        self.assertEqual(geometry["x"] * 2 + geometry["w"], 1080)


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestFaces(unittest.TestCase):
    def test_the_bundled_detector_finds_a_drawn_speaker_where_it_is(self) -> None:
        self.assertTrue(faces.available())
        for cx in (0.3, 0.5, 0.7):
            image = fx.cartoon_speaker(cx=cx)
            found = faces.detect(image)
            self.assertEqual(len(found), 1, cx)
            centre = (found[0]["x1"] + found[0]["x2"]) / 2 / image.size[0]
            self.assertAlmostEqual(centre, cx, delta=0.03)

    def test_an_empty_picture_has_no_face(self) -> None:
        from PIL import Image

        self.assertEqual(faces.detect(Image.new("RGB", (1280, 720), (90, 90, 90))), [])

    def test_summary_needs_a_face_in_enough_frames(self) -> None:
        box = {"x1": 0.6, "y1": 0.2, "x2": 0.8, "y2": 0.5, "score": 0.9}
        self.assertFalse(faces.summarise([[box]] + [[]] * 9)["found"])
        steady = faces.summarise([[box]] * 8 + [[]] * 2)
        self.assertTrue(steady["found"])
        self.assertAlmostEqual(steady["cx"], 0.7, places=3)
        small = {"x1": 0.1, "y1": 0.3, "x2": 0.2, "y2": 0.45, "score": 0.9}
        pair = faces.summarise([[box, small]] * 6)
        self.assertEqual(pair["people"], 2)
        self.assertAlmostEqual(pair["cx"], 0.7, places=3, msg="the larger face is the speaker")


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestRenderCommand(unittest.TestCase):
    def setUp(self) -> None:
        self.words, self.pauses, self.duration = _talk()
        self.analysis = fx.analysis(
            self.duration, self.pauses, width=1920, height=1080, face=fx.face(cx=0.7, width=0.1)
        )
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)

    def _build(self, **edit):
        built = plan.build_plan(self.analysis, self.words, edit)
        cmd, manifest = render.build(built, self.work, self.work / "out.mp4")
        return built, cmd, manifest

    @staticmethod
    def _graph(cmd) -> str:
        return cmd[cmd.index("-filter_complex") + 1]

    def test_the_source_is_read_once_however_many_cuts_there_are(self) -> None:
        built, cmd, _ = self._build(title="Stop billing by the hour")
        self.assertEqual(len(built["segments"]), 4)
        self.assertEqual(cmd.count("/tmp/source.mp4"), 1)
        graph = self._graph(cmd)
        self.assertIn("split=4", graph)
        self.assertIn("concat=n=4:v=1:a=1", graph)
        self.assertIn("crop=1080:1920", graph)
        self.assertEqual(cmd[-1], str(self.work / "out.mp4"))

    def test_a_clip_replaced_since_it_was_prepared_is_not_rendered_from_old_notes(self) -> None:
        clip = self.work / "talk.mp4"
        clip.write_bytes(b"the first recording")
        prepared = dict(self.analysis, version=reel.ANALYSIS_VERSION, stamp=reel._stamp(clip))
        prepared["probe"] = dict(prepared["probe"], path=str(clip))
        media.write_json(self.work / "analysis.json", prepared)
        media.write_json(
            self.work / "transcript.json", {"language": "en", "model": "small", "words": self.words}
        )
        clip.write_bytes(b"a different, longer recording")
        with self.assertRaises(reel.UserError) as raised:
            reel.render_one(self.work, {}, self.work / "out.mp4", pop=True)
        self.assertIn("has changed since", str(raised.exception))

    def test_a_clip_that_has_moved_is_named_instead_of_a_bare_failure(self) -> None:
        built = plan.build_plan(self.analysis, self.words, {})
        with self.assertRaises(media.MediaError) as raised:
            render.render(built, self.work, self.work / "out.mp4")
        self.assertIn("no longer at", str(raised.exception))
        self.assertIn("source.mp4", str(raised.exception))

    def test_sound_left_as_recorded_goes_through_no_filter_at_all(self) -> None:
        levelled = self._graph(self._build()[1])
        self.assertIn("alimiter", levelled)
        self.assertIn("volume=", levelled)
        untouched = self._graph(self._build(loudness=False)[1])
        for name in ("alimiter", "highpass", "volume="):
            self.assertNotIn(name, untouched)
        self.assertIn("[acat]anull[aout]", untouched)

    def test_a_moved_hook_is_read_through_its_own_seeked_input(self) -> None:
        built, cmd, _ = self._build(hook="I doubled my income the month I stopped")
        self.assertEqual(cmd.count("/tmp/source.mp4"), 2)
        hook = built["segments"][0]
        self.assertIn(f"{hook['start']:.6f}", cmd)
        self.assertIn(f"concat=n={len(built['segments'])}", self._graph(cmd))

    def test_layers_and_manifest_are_written_per_output_file(self) -> None:
        _built, _cmd, manifest = self._build(title="Stop billing by the hour", style="punch")
        folder = self.work / "renders" / "out" / "layers"
        self.assertTrue((folder / "title.png").is_file())
        self.assertTrue((folder / "captions.ffconcat").is_file())
        cues = manifest["captions"]["cues"]
        self.assertTrue(all((folder / c["png"]).is_file() for c in cues))
        playlist = (folder / "captions.ffconcat").read_text(encoding="utf-8")
        total = sum(float(x.split()[1]) for x in playlist.splitlines() if x.startswith("duration"))
        self.assertAlmostEqual(total, _built["duration"], delta=0.05)

    def test_a_very_long_edit_passes_its_filter_graph_in_a_file(self) -> None:
        words, pauses, cursor = [], [], 0.0
        for n in range(120):
            words.append(fx.word(f"word{n}.", cursor, cursor + 0.5))
            pauses.append((cursor + 0.52, cursor + 2.0))
            cursor += 2.02
        built = plan.build_plan(fx.analysis(cursor, pauses), words, {"captions": False})
        self.assertGreater(len(built["segments"]), 100)
        cmd, _ = render.build(built, self.work, self.work / "long.mp4")
        self.assertNotIn("-filter_complex", cmd)
        flag = next(c for c in cmd if c in ("-/filter_complex", "-filter_complex_script"))
        graph_file = self.work / "renders" / "long" / "layers" / cmd[cmd.index(flag) + 1]
        self.assertIn("concat=n=", graph_file.read_text(encoding="utf-8"))
        self.assertEqual(cmd.count("/tmp/source.mp4"), 1)

    def test_a_clip_without_sound_maps_no_audio(self) -> None:
        self.analysis["probe"]["has_audio"] = False
        _built, cmd, _ = self._build()
        self.assertNotIn("[aout]", cmd)
        self.assertNotIn("atrim", self._graph(cmd))

    def test_seek_time_for_a_frame_window_lands_inside_it(self) -> None:
        for window in ((5.0667, 5.1), (1.0, 2.0), (0.0, 0.0334)):
            at = render._frame_time(window, 30.0)
            frame_shown = -(-at * 30 // 1) / 30  # a seek shows the first frame at or after `at`
            self.assertGreaterEqual(frame_shown, round(window[0] * 30) / 30 - 1e-6)
            self.assertLess(frame_shown, round(window[1] * 30) / 30)


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestSmallThings(unittest.TestCase):
    def test_output_frame_rate_is_a_standard_one(self) -> None:
        self.assertEqual(media.output_fps(29.994), 30.0)
        self.assertEqual(media.fps_arg(media.output_fps(29.97)), "30000/1001")
        self.assertEqual(media.fps_arg(media.output_fps(23.976)), "24000/1001")
        self.assertEqual(media.fps_arg(media.output_fps(120.0)), "60")
        self.assertEqual(media.fps_arg(media.output_fps(15.0)), "24")
        self.assertEqual(media.fps_arg(media.output_fps(25.0)), "25")

    def test_a_vocabulary_hint_always_ends_in_a_full_stop(self) -> None:
        # Without it the speech model stops writing full stops and every sentence break is lost.
        self.assertEqual(speech._prompt("Postgres, Supabase"), "Postgres, Supabase.")
        self.assertEqual(speech._prompt("Postgres. "), "Postgres.")
        self.assertIsNone(speech._prompt(None))
        self.assertIsNone(speech._prompt("  "))

    def test_playlist_and_layers_are_named_without_their_folder(self) -> None:
        # ffmpeg reads "#" and "?" in a playlist's path as the end of the path.
        words, pauses, duration = _talk()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "take #2 what?"
            built = plan.build_plan(fx.analysis(duration, pauses), words, {"title": "A title"})
            cmd, _manifest = render.build(built, work, work / "out.mp4")
            inputs = [cmd[i + 1] for i, part in enumerate(cmd) if part == "-i"]
            self.assertIn("captions.ffconcat", inputs)
            self.assertIn("title.png", inputs)
            self.assertEqual([i for i in inputs if "#" in i], [])


@unittest.skipIf(fx.MISSING, fx.INSTALL_HINT)
class TestCheckAndCli(unittest.TestCase):
    def _report(self):
        return {
            "output": "x.mp4",
            "verdict": "ok",
            "items": [
                {"level": "ok", "name": "Format", "detail": "1080x1920"},
                {"level": "ok", "name": "Captions", "detail": "10 captions"},
                {"level": "ok", "name": "Loudness", "detail": "-14.0 LUFS"},
            ],
        }

    def test_caption_sync_result_is_folded_into_the_verdict(self) -> None:
        def sync(**changes):
            base = {"matched": 48, "words": 50, "median": 0.02, "most": 0.1, "largest": 0.2,
                    "largest_word": "pricing", "largest_at": 5.1}  # fmt: skip
            return {**base, **changes}

        good = check.add_sync(self._report(), sync())
        self.assertEqual(
            [i["name"] for i in good["items"]], ["Format", "Captions", "Sync", "Loudness"]
        )
        self.assertEqual(good["verdict"], "ok")
        self.assertIn("largest 0.20s", good["items"][2]["detail"])
        self.assertEqual(check.add_sync(self._report(), sync(median=0.6))["verdict"], "fail")
        self.assertEqual(check.add_sync(self._report(), sync(most=0.5))["verdict"], "fail")
        one_off = check.add_sync(self._report(), sync(largest=0.55))
        self.assertEqual(one_off["verdict"], "look")
        self.assertIn('"pricing" near 5.1s', one_off["items"][2]["detail"])
        self.assertEqual(check.add_sync(self._report(), sync(matched=10))["verdict"], "look")
        self.assertEqual(check.add_sync(self._report(), None)["verdict"], "ok")

    def test_layer_visibility_compares_pixels_at_the_right_place(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            layer = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
            layer.paste((255, 255, 255, 255), (40, 30, 160, 70))
            path = Path(tmp) / "layer.png"
            layer.save(path)
            frame = Image.new("RGB", (200, 400), (20, 20, 20))
            frame.paste((250, 250, 250), (40, 230, 160, 270))
            self.assertTrue(check._layer_visible(frame, path, offset_y=200))
            self.assertFalse(check._layer_visible(frame, path, offset_y=0))
            self.assertIsNone(check._layer_visible(frame, Path(tmp) / "missing.png"))

    def test_overlay_and_variant_arguments_are_parsed(self) -> None:
        self.assertEqual(
            reel._parse_overlay("chart.png@three packages@2.5@card"),
            {"file": "chart.png", "at": "three packages", "seconds": 2.5, "mode": "card"},
        )
        self.assertEqual(reel._parse_overlay("b.mp4@12.5s")["at"], "12.5s")
        self.assertEqual(reel._parse_overlay("chart.png@5@3")["at"], "5")
        self.assertEqual(
            reel._parse_overlay("chart.png@three packages@2.5s"),
            {"file": "chart.png", "at": "three packages", "seconds": 2.5},
        )
        self.assertEqual(
            reel._parse_overlay("shot@2x.png@biggest mistake@3"),
            {"file": "shot@2x.png", "at": "biggest mistake", "seconds": 3.0},
        )
        with self.assertRaises(reel.UserError):
            reel._parse_overlay("chart.png")
        args = reel._parser().parse_args(
            [
                "render",
                "clip.mp4",
                "--title",
                "T",
                "--drop",
                "a",
                "--drop",
                "b",
                "--no-captions",
                "--variant",
                "Second hook :: Second title",
                "--variant",
                "Only a hook",
            ]
        )
        edit = reel._edit_from_args(args)
        self.assertEqual(edit, {"title": "T", "drop": ["a", "b"], "captions": False})
        self.assertEqual(
            reel._variants(args, edit),
            [
                {"hook": "Second hook", "title": "Second title"},
                {"hook": "Only a hook", "title": None},
            ],
        )
        plan.merged_edit(edit)

    def _work(self, tmp: str) -> Path:
        work = Path(tmp) / "work"
        work.mkdir()
        words, pauses, duration = _talk()
        prepared = fx.analysis(duration, pauses)
        prepared["version"] = reel.ANALYSIS_VERSION
        prepared["levels"] = None
        media.write_json(work / "analysis.json", prepared)
        media.write_json(
            work / "transcript.json", {"language": "en", "model": "small", "words": words}
        )
        return work

    def test_fix_rewrites_the_transcript_and_describe_shows_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = self._work(tmp)
            self.assertEqual(
                reel.fix(work, ["welcome back=>welcome in"]), ['"welcome back" -> "welcome in"']
            )
            text = reel.describe(work)
            self.assertIn("welcome in.", text)
            self.assertIn("filler removed: Um,", text)
            self.assertIn("already vertical", text)
            with self.assertRaises(reel.UserError):
                reel.fix(work, ["never said=>x"])
            with self.assertRaises(reel.UserError):
                reel.fix(work, ["no arrow here"])

    def test_a_work_folder_from_another_version_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = self._work(tmp)
            stale = media.read_json(work / "analysis.json")
            stale["version"] = reel.ANALYSIS_VERSION - 1
            media.write_json(work / "analysis.json", stale)
            with self.assertRaises(reel.UserError):
                reel._load_work(work)
            with self.assertRaises(reel.UserError):
                reel._load_work(Path(tmp) / "nothing-here")

    def test_no_loudness_flag_reaches_the_plan_as_false(self) -> None:
        args = reel._parser().parse_args(["render", "clip.mp4", "--no-loudness"])
        edit = reel._edit_from_args(args)
        self.assertIs(edit["loudness"], False)
        self.assertIs(plan.merged_edit(edit)["loudness"], False)
        plain = reel._edit_from_args(reel._parser().parse_args(["render", "clip.mp4"]))
        self.assertNotIn("loudness", plain)

    def test_an_overlay_file_with_an_at_sign_wins_when_it_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shot = Path(tmp) / "shot@2x.png"
            # Read from the right alone, this one would be the file "shot" for 5 seconds.
            self.assertEqual(reel._parse_overlay(f"{shot}@5")["file"], str(shot.parent / "shot"))
            shot.write_bytes(b"x")
            self.assertEqual(reel._parse_overlay(f"{shot}@5"), {"file": str(shot), "at": "5"})
            self.assertEqual(
                reel._parse_overlay(f"{shot}@12.5s"), {"file": str(shot), "at": "12.5s"}
            )
            self.assertEqual(
                reel._parse_overlay(f"{shot}@5@3@card"),
                {"file": str(shot), "at": "5", "seconds": 3.0, "mode": "card"},
            )
            self.assertEqual(
                reel._parse_overlay(f"{shot}@three packages@card@2"),
                {"file": str(shot), "at": "three packages", "seconds": 2.0, "mode": "card"},
            )
            with self.assertRaises(reel.UserError):
                reel._parse_overlay(f"{shot}@")

    def test_a_bad_choices_file_gets_a_plain_message_not_a_traceback(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            work = self._work(tmp)
            choices = Path(tmp) / "choices.json"
            for body in ('["a list"]', '"just text"', "null", "{broken", '{"overlays": 3}',
                         '{"drop": {"a": 1}}', '{"pause": "long"}', '{"nonsense": 1}'):  # fmt: skip
                choices.write_text(body, encoding="utf-8")
                said = io.StringIO()
                with contextlib.redirect_stderr(said), contextlib.redirect_stdout(io.StringIO()):
                    code = reel.main(["render", str(work), "--edit", str(choices)])
                self.assertEqual(code, 1, body)
                self.assertTrue(said.getvalue().startswith("reel.py: "), said.getvalue())
                self.assertNotIn("Traceback", said.getvalue())
            choices.write_bytes(b"\xff\xfe\x00binary")
            said = io.StringIO()
            with contextlib.redirect_stderr(said):
                self.assertEqual(reel.main(["render", str(work), "--edit", str(choices)]), 1)
            self.assertIn("choices.json", said.getvalue())
            said = io.StringIO()
            with contextlib.redirect_stderr(said):
                gone = str(Path(tmp) / "gone.json")
                self.assertEqual(reel.main(["render", str(work), "--edit", gone]), 1)
            self.assertIn("gone.json", said.getvalue())

    def test_a_damaged_work_folder_names_the_file_and_debug_shows_the_error(self) -> None:
        import contextlib
        import io
        import os
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            work = self._work(tmp)
            (work / "transcript.json").write_text('{"words": [', encoding="utf-8")
            said = io.StringIO()
            with contextlib.redirect_stderr(said):
                self.assertEqual(reel.main(["transcript", str(work)]), 1)
            self.assertIn("transcript.json", said.getvalue())
            self.assertIn("prepare", said.getvalue())
            with mock.patch.dict(os.environ, {"REEL_DEBUG": "1"}):
                with self.assertRaises(reel.UserError), contextlib.redirect_stderr(io.StringIO()):
                    reel.main(["transcript", str(work)])

    def test_speech_options_with_a_work_folder_are_applied_or_declined_aloud(self) -> None:
        import contextlib
        import io
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            work = self._work(tmp)
            clip = Path(tmp) / "talk.mp4"
            clip.write_bytes(b"not really a video")
            saved = media.read_json(work / "analysis.json")
            saved["probe"]["path"] = str(clip)
            saved["stamp"] = reel._stamp(clip)
            media.write_json(work / "analysis.json", saved)
            heard = media.read_json(work / "transcript.json")
            heard["asked"] = {"language": "de", "vocab": None}
            media.write_json(work / "transcript.json", heard)

            def resolve(*extra):
                args = reel._parser().parse_args(["render", str(work), *extra])
                said = io.StringIO()
                with mock.patch.object(reel, "prepare") as prepared:
                    with contextlib.redirect_stdout(said):
                        self.assertEqual(reel._resolve_target(args), work.resolve())
                return prepared, said.getvalue()

            prepared, _ = resolve()
            prepared.assert_not_called()
            prepared, _ = resolve("--language", "de")
            prepared.assert_not_called()
            prepared, said = resolve("--vocab", "Acme")
            prepared.assert_called_once_with(
                clip.resolve(), work.resolve(), model="small", language="de", vocab="Acme"
            )
            self.assertIn("prepared again", said)
            clip.unlink()
            prepared, said = resolve("--vocab", "Acme")
            prepared.assert_not_called()
            self.assertIn("were not applied", said)

    def test_caption_timing_takes_its_largest_gap_from_longer_words(self) -> None:
        from unittest import mock

        cues = [
            {
                "words": [
                    {"text": "I", "start": 1.0},
                    {"text": "doubled", "start": 1.2},
                    {"text": "income.", "start": 2.0},
                ]
            }
        ]
        heard = [
            fx.word("I", 1.9, 1.95),
            fx.word("doubled", 1.25, 1.6),
            fx.word("income", 2.1, 2.5),
        ]
        heard.sort(key=lambda w: w["start"])
        with (
            mock.patch.object(media, "extract_wav", return_value="x.wav"),
            mock.patch.object(media, "read_wav", return_value=([0.0], 16000)),
            mock.patch.object(speech, "transcribe", return_value={"words": heard}),
        ):
            sync = check.caption_sync("out.mp4", {"cues": cues}, model_name="small")
        self.assertEqual((sync["matched"], sync["words"]), (2, 3))
        self.assertEqual((sync["largest"], sync["largest_word"]), (0.1, "income."))
        short = [fx.word("I", 1.9, 1.95)]
        with (
            mock.patch.object(media, "extract_wav", return_value="x.wav"),
            mock.patch.object(media, "read_wav", return_value=([0.0], 16000)),
            mock.patch.object(speech, "transcribe", return_value={"words": short}),
        ):
            sync = check.caption_sync("out.mp4", {"cues": cues}, model_name="small")
        self.assertEqual((sync["largest"], sync["largest_word"]), (0.9, "I"))

    def test_cli_reports_a_missing_clip_without_a_traceback(self) -> None:
        self.assertEqual(reel.main(["prepare", "/nowhere/clip.mp4"]), 1)
        self.assertEqual(reel.main(["check", "/nowhere/out.mp4"]), 1)
        self.assertEqual(reel.main(["render", "/nowhere/clip.mp4", "--title", "T"]), 1)


if __name__ == "__main__":
    unittest.main()
