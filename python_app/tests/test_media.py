import io
import unittest
from unittest.mock import patch
from pptx import Presentation
from media_generators import clean_spoken_text, build_pptx_bytes, geometry, choose_layout, build_podcast_mp3
from media_director import validate_plan

class MediaTests(unittest.TestCase):
    def test_spoken_text(self):
        self.assertEqual(clean_spoken_text("**Alex:** [excited] Hello Maya! (laughs)"), "Hello Maya!")
        self.assertEqual(clean_spoken_text("Maya: Let's begin.\nAlex: Right."), "Let's begin. Right.")

    def test_ppt_editable(self):
        slides = [
            {"title":"Safety","layout":"cover","bullets":["Read the manual"],"speakerNotes":"Explain."},
            {"title":"Procedure","layout":"process","bullets":["Check", "Act", "Report"]},
            {"title":"Recap","layout":"takeaway","bullets":["Follow the approved process"]},
        ]
        result=Presentation(io.BytesIO(build_pptx_bytes("Safety",slides)))
        self.assertEqual(len(result.slides),3)
        self.assertIn("Explain.",result.slides[0].notes_slide.notes_text_frame.text)
        self.assertTrue(any(s.has_text_frame and "Report" in s.text for s in result.slides[1].shapes))

    def test_geometry(self):
        for layout in ("cover","cards","process","comparison","takeaway"):
            for n in ([2] if layout=="comparison" else range(1,5)):
                boxes=geometry(layout,n)
                self.assertEqual(len(boxes),n)
                for x,y,w,h in boxes:
                    self.assertTrue(x>=0 and y>=0 and x+w<=1280 and y+h<=720)
        self.assertEqual(choose_layout({"bullets":["a","b"]},1,4),"cards")

    def test_two_speakers_required(self):
        with self.assertRaises(ValueError):
            validate_plan("podcast",{"turns":[{"speaker":"Alex","text":"One"},{"speaker":"Alex","text":"Two"}]})

    def test_failed_voice_no_silent_fallback(self):
        turns=[{"speaker":"Alex","text":"Hello"},{"speaker":"Maya","text":"Hi"}]
        with patch("media_generators.synthesize",side_effect=RuntimeError("voice failure")):
            with self.assertRaises(RuntimeError):
                build_podcast_mp3(turns)

if __name__=="__main__":
    unittest.main()
