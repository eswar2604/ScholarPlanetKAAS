import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from pptx import Presentation

from media_director import validate_plan
from media_generators import (
    build_podcast_mp3, build_pptx_bytes, choose_layout, clean_spoken_text, geometry, scene_frame, synthesize,
)

SLIDES = [
    {"title": "Safety", "layout": "cover", "bullets": ["Read the manual"], "speakerNotes": "Explain."},
    {"title": "Procedure", "layout": "process", "bullets": ["Check", "Act", "Report"]},
    {"title": "Recap", "layout": "takeaway", "bullets": ["Follow the approved process"]},
]


class MediaTests(unittest.TestCase):
    def test_spoken_text_drops_names_and_stage_directions(self):
        self.assertEqual(clean_spoken_text("**Alex:** [excited] Hello Maya! (laughs)"), "Hello Maya!")
        self.assertEqual(clean_spoken_text("Maya: Let's begin.\nAlex: Right."), "Let's begin. Right.")

    def test_powerpoint_is_editable(self):
        deck = Presentation(io.BytesIO(build_pptx_bytes("Safety", SLIDES)))
        self.assertEqual(len(deck.slides), 3)
        self.assertIn("Explain.", deck.slides[0].notes_slide.notes_text_frame.text)
        self.assertTrue(any(s.has_text_frame and "Report" in s.text for s in deck.slides[1].shapes))

    def test_every_layout_stays_on_the_slide(self):
        for layout in ("cover", "cards", "process", "comparison", "takeaway"):
            for n in [2] if layout == "comparison" else range(1, 5):
                boxes = geometry(layout, n)
                self.assertEqual(len(boxes), n)
                for x, y, w, h in boxes:
                    self.assertTrue(x >= 0 and y >= 0 and x + w <= 1280 and y + h <= 720)

    def test_layouts_need_the_right_number_of_points(self):
        self.assertEqual(choose_layout({"bullets": ["a", "b"], "layout": "process"}, 1, 4), "cards")
        self.assertEqual(choose_layout({"bullets": ["a", "b", "c"], "layout": "comparison"}, 1, 4), "cards")
        self.assertEqual(choose_layout({"bullets": ["a"]}, 0, 4), "cover")
        self.assertEqual(choose_layout({"bullets": ["a"]}, 3, 4), "takeaway")

    def test_video_frame_renders_without_system_fonts(self):
        self.assertEqual(scene_frame(SLIDES[1], 1, 3, 3).shape, (720, 1280, 3))

    def test_two_speakers_required(self):
        with self.assertRaises(ValueError):
            validate_plan("podcast", {"turns": [{"speaker": "Alex", "text": "One"}, {"speaker": "Alex", "text": "Two"}]})

    def test_a_failed_voice_fails_the_podcast(self):
        turns = [{"speaker": "Alex", "text": "Hello"}, {"speaker": "Maya", "text": "Hi"}]
        with patch("media_generators.synthesize", side_effect=RuntimeError("voice failure")):
            with self.assertRaises(RuntimeError):
                build_podcast_mp3(turns)

    def test_local_voice_never_falls_back_to_an_online_one(self):
        with patch.dict(os.environ, {"KAAS_TTS_PROVIDER": "kokoro"}), patch.dict("sys.modules", {"kokoro": None}), \
                patch("media_generators.edge_turn", side_effect=AssertionError("text left the machine")):
            with self.assertRaisesRegex(RuntimeError, "local voice"):
                synthesize("Private text", "Maya", "neutral", Path("."), "x")


if __name__ == "__main__":
    unittest.main()
