import asyncio
import io
import tempfile
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Optional

import edge_tts
from gtts import gTTS
from moviepy.editor import AudioFileClip, ImageClip, concatenate_audioclips, concatenate_videoclips
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


def build_pptx_bytes(deck_title: str, slides: List[Dict[str, Any]]) -> bytes:
    """Generate a real downloadable .pptx PowerPoint deck."""
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    blank_layout = prs.slide_layouts[6]
    for sl in slides:
        slide = prs.slides.add_slide(blank_layout)

        # Deep purple background
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(19, 10, 42)

        # Title box
        title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.6), Inches(11.7), Inches(1.1))
        tf_title = title_box.text_frame
        tf_title.word_wrap = True
        p = tf_title.paragraphs[0]
        p.text = f"{sl.get('slideNumber', '')}. {sl.get('title', deck_title)}"
        p.font.size = Pt(34)
        p.font.bold = True
        p.font.color.rgb = RGBColor(245, 243, 255)

        # Subtitle
        sub_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.6), Inches(11.7), Inches(0.6))
        tf_sub = sub_box.text_frame
        p_sub = tf_sub.paragraphs[0]
        p_sub.text = sl.get("subtitle", "")
        p_sub.font.size = Pt(18)
        p_sub.font.color.rgb = RGBColor(167, 139, 250)

        # Bullets
        body_box = slide.shapes.add_textbox(Inches(0.9), Inches(2.4), Inches(11.5), Inches(4.2))
        tf_body = body_box.text_frame
        tf_body.word_wrap = True
        for i, bullet in enumerate(sl.get("bullets", [])):
            bp = tf_body.paragraphs[0] if i == 0 else tf_body.add_paragraph()
            bp.text = f"•  {bullet}"
            bp.font.size = Pt(20)
            bp.font.color.rgb = RGBColor(226, 232, 240)
            bp.space_after = Pt(14)

        # Speaker notes
        notes_slide = slide.notes_slide
        notes_slide.notes_text_frame.text = sl.get("speakerNotes", "")

    buf = io.BytesIO()
    prs.save(buf)
    buf.seek(0)
    return buf.read()


def _render_slide_image(scene: Dict[str, Any], out_path: Path, total_scenes: int) -> None:
    """Render a 1280x720 PNG slide frame using Pillow."""
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), color=(19, 10, 42))
    draw = ImageDraw.Draw(img)

    # Top purple accent bar
    draw.rectangle([0, 0, w, 12], fill=(139, 92, 246))

    try:
        font_title = ImageFont.truetype("arial.ttf", 44)
        font_body = ImageFont.truetype("arial.ttf", 28)
        font_caption = ImageFont.truetype("arial.ttf", 22)
    except OSError:
        font_title = ImageFont.load_default()
        font_body = ImageFont.load_default()
        font_caption = ImageFont.load_default()

    # Header tag
    slide_num = scene.get("slideNumber", 1)
    draw.text((64, 42), f"Scholar Planet PPT-to-Video  •  Scene {slide_num} / {total_scenes}", fill=(167, 139, 250), font=font_caption)

    # Title
    title_wrapped = textwrap.fill(str(scene.get("title", "Slide")), width=42)
    draw.text((64, 100), title_wrapped, fill=(248, 250, 252), font=font_title)

    # Bullets
    y = 230
    for bullet in scene.get("bullets", [])[:4]:
        wrapped = textwrap.fill(f"• {bullet}", width=64)
        draw.text((74, y), wrapped, fill=(226, 232, 240), font=font_body)
        y += 42 * (wrapped.count("\n") + 1) + 18

    # Caption bar at bottom
    draw.rectangle([48, h - 135, w - 48, h - 32], fill=(34, 19, 68), outline=(109, 40, 217), width=2)
    narration = textwrap.fill(str(scene.get("narration", "")), width=88)
    draw.text((70, h - 118), narration, fill=(241, 245, 249), font=font_caption)

    img.save(out_path)


def build_video_mp4(scenes: List[Dict[str, Any]]) -> Optional[bytes]:
    """Compile scenes + optional gTTS voiceover into a real .mp4 video."""
    if not scenes:
        return None

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        clips = []
        total = len(scenes)

        for idx, sc in enumerate(scenes):
            img_path = tmp / f"slide_{idx}.png"
            _render_slide_image(sc, img_path, total)

            duration = float(sc.get("durationSec", 6))
            audio_clip = None
            narration = str(sc.get("narration", "")).strip()

            if narration:
                try:
                    audio_path = tmp / f"voice_{idx}.mp3"
                    tts = gTTS(text=narration, lang="en")
                    tts.save(str(audio_path))
                    audio_clip = AudioFileClip(str(audio_path))
                    duration = max(duration, audio_clip.duration + 0.5)
                except Exception:
                    audio_clip = None

            clip = ImageClip(str(img_path)).set_duration(duration)
            if audio_clip is not None:
                clip = clip.set_audio(audio_clip)
            clips.append(clip)

        final_clip = concatenate_videoclips(clips, method="compose")
        out_mp4 = tmp / "spkaas_presentation.mp4"
        final_clip.write_videofile(
            str(out_mp4),
            fps=12,
            codec="libx264",
            audio_codec="aac" if any(c.audio is not None for c in clips) else None,
            logger=None,
        )
        for c in clips:
            c.close()
        final_clip.close()
        return out_mp4.read_bytes()


async def _synth_edge_turn(text: str, voice: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(str(out_path))


def build_podcast_mp3(turns: List[Dict[str, Any]]) -> Optional[bytes]:
    """
    Synthesize a two-host playable .mp3 podcast using distinct neural voices
    (Alex = en-US-AndrewNeural, Maya = en-US-AvaNeural) via edge-tts,
    falling back to gTTS if needed.
    """
    if not turns:
        return None

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            audio_clips = []

            async def _run_all() -> None:
                for idx, turn in enumerate(turns):
                    text = str(turn.get("text", "")).strip()
                    if not text:
                        continue
                    speaker = str(turn.get("speaker", "Alex"))
                    voice = "en-US-AvaNeural" if speaker == "Maya" else "en-US-AndrewNeural"
                    part_path = tmp / f"turn_{idx}.mp3"
                    await _synth_edge_turn(text, voice, part_path)

            asyncio.run(_run_all())

            for idx in range(len(turns)):
                part_path = tmp / f"turn_{idx}.mp3"
                if part_path.exists() and part_path.stat().st_size > 0:
                    audio_clips.append(AudioFileClip(str(part_path)))

            if audio_clips:
                combined = concatenate_audioclips(audio_clips)
                out_mp3 = tmp / "scholar_planet_podcast.mp3"
                combined.write_audiofile(str(out_mp3), logger=None)
                for c in audio_clips:
                    c.close()
                combined.close()
                return out_mp3.read_bytes()
    except Exception:
        pass

    # Fallback to gTTS
    script_text = " ".join(str(t.get("text", "")) for t in turns)
    try:
        buf = io.BytesIO()
        tts = gTTS(text=script_text, lang="en")
        tts.write_to_fp(buf)
        buf.seek(0)
        return buf.read()
    except Exception:
        return None
