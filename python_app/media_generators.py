"""Renders checked plans into PowerPoint, MP4 and MP3 on an ordinary CPU.

Slides and video frames share one layout: an indigo opening, white teaching
slides, and a yellow recap, with the dashed orbit from the Scholar Planet logo.
"""
import asyncio
import io
import math
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from lxml.etree import SubElement
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

ASSETS = Path(__file__).parent / "assets"
PLANET = ASSETS / "img" / "planet.png"
W, H = 1280, 720
FPS = 24
RATE = 24000
CORNER = 150  # radius of the corner orbit

INDIGO = "#431B8A"
VIOLET = "#7223D2"
INK = "#2A224B"
MUTED = "#625B7C"
SUN = "#FCCD46"
TEAL = "#0A7C80"
LILAC = "#D9CCF2"
WHITE = "#FFFFFF"

THEMES = {
    "cover": {"back": INDIGO, "title": WHITE, "text": WHITE, "soft": LILAC, "dash": "#A48AD8", "mark": SUN},
    "takeaway": {"back": SUN, "title": INDIGO, "text": INK, "soft": "#5A4300", "dash": "#B98B00", "mark": INDIGO},
    "plain": {"back": WHITE, "title": INDIGO, "text": INK, "soft": MUTED, "dash": "#B9A5E0", "mark": VIOLET},
}

VOICE_MAP = {"Alex": ("am_michael", "en-US-AndrewNeural"), "Maya": ("af_heart", "en-US-AvaNeural")}
RATES = {"neutral": 1.0, "curious": 1.03, "warm": 0.97, "thoughtful": 0.93, "energetic": 1.06}

Box = Tuple[int, int, int, int]
Progress = Callable[[float, str], None]


def _quiet(_fraction: float, _step: str) -> None:
    pass


# ---------------------------------------------------------------- shared layout

def choose_layout(slide: Dict[str, Any], index: int, total: int) -> str:
    """The first slide opens and the last one recaps, whatever the model picked for them."""
    if index == 0:
        return "cover"
    if index == total - 1 and total > 2:
        return "takeaway"
    count, selected = len(slide.get("bullets", [])), slide.get("layout", "auto")
    if selected == "comparison" and count == 2:
        return "comparison"
    if selected == "process" and count >= 3:
        return "process"
    return "cards"


def checked_slides(slides: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not slides or len(slides) > 12:
        raise ValueError("Expected 1–12 slides/scenes")
    for row in slides:
        if not isinstance(row.get("title"), str) or not row["title"].strip() or len(row["title"]) > 100:
            raise ValueError("Invalid slide title")
        bullets = row.get("bullets", [])
        if not 1 <= len(bullets) <= 4 or any(not isinstance(x, str) or not x.strip() or len(x) > 110 for x in bullets):
            raise ValueError("Each slide needs 1–4 short visual points")
    return slides


def geometry(layout: str, n: int) -> List[Box]:
    """Where each point goes, in 1280x720 pixels. PowerPoint and video both use this."""
    if layout == "process":
        gap = 28
        width = (1152 - gap * (n - 1)) // n
        return [(64 + i * (width + gap), 350, width, 175) for i in range(n)]
    if layout == "comparison":
        return [(64, 250, 536, 270), (680, 250, 536, 270)]
    if layout in {"cover", "takeaway"}:
        row = min(84, 312 // n)
        return [(64, 342 + i * row, 690, row - 14) for i in range(n)]
    row = min(124, 390 // n)
    return [(104, 232 + i * row, 940, row - 22) for i in range(n)]


def corner(index: int, total: int) -> Tuple[int, int]:
    """Teaching slides carry a quarter orbit; the planet moves along it as the deck goes on."""
    angle = math.pi * (1.06 + 0.38 * index / max(1, total - 1))
    return round(W + CORNER * math.cos(angle)), round(H + CORNER * math.sin(angle))


def _theme(layout: str) -> Dict[str, str]:
    return THEMES.get(layout, THEMES["plain"])


# ---------------------------------------------------------------- PowerPoint

def _emu(px: float) -> Emu:
    return Emu(int(px * 9525))


def _rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value.lstrip("#"))


def _ppt_text(slide, box: Box, text: str, size: float, color: str, bold=False, anchor=MSO_ANCHOR.TOP,
              align=PP_ALIGN.LEFT, heading=False):
    x, y, w, h = box
    frame = slide.shapes.add_textbox(_emu(x), _emu(y), _emu(w), _emu(h)).text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = anchor
    p = frame.paragraphs[0]
    p.alignment = align
    _ppt_run(p, text, size, color, bold, heading)
    return frame


def _ppt_run(paragraph, text: str, size: float, color: str, bold=False, heading=False) -> None:
    run = paragraph.add_run()
    run.text = str(text)
    # Fonts that ship with both Windows and Mac Office, so the deck opens as designed.
    run.font.name = "Trebuchet MS" if heading else "Calibri"
    run.font.size, run.font.bold, run.font.color.rgb = Pt(size), bold, _rgb(color)


def _ppt_bullets(slide, box: Box, items: List[str], size: float, theme: Dict[str, str]) -> None:
    """One real bulleted list, so teachers can edit it like any other PowerPoint text."""
    frame = _ppt_text(slide, box, items[0], size, theme["text"])
    for item in items[1:]:
        _ppt_run(frame.add_paragraph(), item, size, theme["text"])
    for p in frame.paragraphs:
        p.space_after = Pt(size * 0.6)
        props = p._p.get_or_add_pPr()
        indent = int(size * 12700 * 1.1)
        props.set("marL", str(indent))
        props.set("indent", str(-indent))
        color = SubElement(SubElement(props, qn("a:buClr")), qn("a:srgbClr"))
        color.set("val", theme["mark"].lstrip("#"))
        SubElement(props, qn("a:buFont")).set("typeface", "Arial")
        SubElement(props, qn("a:buChar")).set("char", "•")


def _ppt_dot(slide, cx: float, cy: float, r: float, color: str):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, _emu(cx - r), _emu(cy - r), _emu(2 * r), _emu(2 * r))
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(color)
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def _ppt_dash(slide, x1: float, y1: float, x2: float, y2: float, color: str):
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, _emu(x1), _emu(y1), _emu(x2), _emu(y2))
    line.line.color.rgb, line.line.width, line.line.dash_style = _rgb(color), Pt(2.5), MSO_LINE.DASH


def _ppt_planet(slide, theme: Dict[str, str]):
    orbit = slide.shapes.add_shape(MSO_SHAPE.OVAL, _emu(790), _emu(230), _emu(470), _emu(260))
    orbit.fill.background()
    orbit.line.color.rgb, orbit.line.width, orbit.line.dash_style = _rgb(theme["dash"]), Pt(3), MSO_LINE.DASH
    orbit.rotation, orbit.shadow.inherit = -24, False
    slide.shapes.add_picture(str(PLANET), _emu(890), _emu(225), _emu(270), _emu(270))


def build_pptx_bytes(deck_title: str, slides: List[Dict[str, Any]]) -> bytes:
    checked_slides(slides)
    deck = Presentation()
    deck.slide_width, deck.slide_height = _emu(W), _emu(H)
    deck.core_properties.title, deck.core_properties.author = str(deck_title)[:200], "Scholar Planet"
    for i, row in enumerate(slides):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        layout = choose_layout(row, i, len(slides))
        theme, title, n = _theme(layout), row["title"], len(row["bullets"])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = _rgb(theme["back"])
        open_layout = layout in {"cover", "takeaway"}
        if open_layout:
            _ppt_planet(slide, theme)
            _ppt_text(slide, (64, 96, 700, 170), title, 38 if len(title) < 42 else 30, theme["title"], True,
                      MSO_ANCHOR.BOTTOM, heading=True)
            _ppt_text(slide, (64, 280, 690, 44), row.get("subtitle", ""), 18, theme["soft"])
        else:
            _ppt_text(slide, (64, 60, 1152, 84), title, 32 if len(title) < 48 else 26, theme["title"], True,
                      MSO_ANCHOR.BOTTOM, heading=True)
            _ppt_text(slide, (64, 156, 1152, 40), row.get("subtitle", ""), 17, theme["soft"])
            arc = slide.shapes.add_shape(MSO_SHAPE.ARC, _emu(W - CORNER), _emu(H - CORNER), _emu(2 * CORNER), _emu(2 * CORNER))
            arc.adjustments[0], arc.adjustments[1] = 108.0, 162.0  # 180° to 270°, in 60000ths / 100000
            arc.fill.background()
            arc.line.color.rgb, arc.line.width, arc.line.dash_style = _rgb(theme["dash"]), Pt(2.5), MSO_LINE.DASH
            arc.shadow.inherit = False
            cx, cy = corner(i, len(slides))
            slide.shapes.add_picture(str(PLANET), _emu(cx - 42), _emu(cy - 42), _emu(84), _emu(84))
        boxes = geometry(layout, n)
        if layout == "process":
            _ppt_dash(slide, boxes[0][0] + 28, 300, boxes[-1][0] + 28, 300, theme["dash"])
        if layout == "comparison":
            _ppt_dash(slide, 640, 250, 640, 520, theme["dash"])
        if layout not in {"process", "comparison"}:
            x, y, w, _ = boxes[0]
            size = 21 if open_layout else 28 if n < 4 else 24
            _ppt_bullets(slide, (x if open_layout else x - 36, y, w, 390), row["bullets"], size, theme)
            boxes = []
        for j, (item, (x, y, w, h)) in enumerate(zip(row["bullets"], boxes)):
            if layout == "process":
                dot = _ppt_dot(slide, x + 28, 300, 28, theme["mark"])
                dot.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
                _ppt_run(dot.text_frame.paragraphs[0], str(j + 1), 18, WHITE, True, heading=True)
                _ppt_text(slide, (x, y, w, h), item, 21 if w > 320 else 18, theme["text"])
            else:
                head, _, rest = item.partition(": ")
                if rest and len(head) < 40:
                    _ppt_text(slide, (x, y, w, 50), head, 24, theme["mark"], True, heading=True)
                    _ppt_text(slide, (x, y + 60, w, h - 60), rest, 21, theme["text"])
                else:
                    _ppt_text(slide, (x, y, w, h), item, 23, theme["text"])
        _ppt_text(slide, (64, 660, 170, 28), "Scholar Planet", 11, theme["soft"], True, heading=True)
        _ppt_text(slide, (204, 660, 100, 28), f"{i + 1} of {len(slides)}", 11, theme["soft"])
        refs = ", ".join(row.get("evidence_ids", []))
        slide.notes_slide.notes_text_frame.text = row.get("speakerNotes", "") + (f"\nEvidence IDs: {refs}" if refs else "")
    out = io.BytesIO()
    deck.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- video frames

@lru_cache(maxsize=128)
def font(size: int, weight: int = 400, heading: bool = False) -> ImageFont.FreeTypeFont:
    face = ImageFont.truetype(str(ASSETS / "fonts" / ("Lexend.ttf" if heading else "RedditSans.ttf")), size)
    face.set_variation_by_axes([weight])
    return face


def wrapped(text: str, face: ImageFont.FreeTypeFont, width: int) -> List[str]:
    lines, line = [], ""
    for word in str(text).split():
        while face.getlength(word) > width:  # a single unbroken run, such as a URL
            cut = next(i for i in range(len(word), 0, -1) if face.getlength(word[:i]) <= width)
            lines += [line] if line else []
            lines.append(word[:cut])
            line, word = "", word[cut:]
        candidate = f"{line} {word}".strip()
        if line and face.getlength(candidate) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    return lines + ([line] if line else [])


def draw_text(draw: ImageDraw.ImageDraw, box: Box, text: str, size: int, color: str, weight=400, heading=False,
              bottom=False, smallest=15) -> int:
    """Draw wrapped text, stepping the size down until it fits. Returns the y below it."""
    x, y, w, h = box
    if not str(text).strip():
        return y
    for points in range(size, smallest - 1, -1):
        face = font(points, weight, heading)
        lines, leading = wrapped(text, face, w), round(points * (1.2 if heading else 1.36))
        if leading * len(lines) <= h + points * 0.4:
            top = y + h - leading * len(lines) if bottom else y
            for i, line in enumerate(lines):
                draw.text((x, top + i * leading), line, font=face, fill=color)
            return top + leading * len(lines)
    raise ValueError("Visual content does not fit; shorten the text")


@lru_cache(maxsize=4)
def _planet(size: int) -> Image.Image:
    return Image.open(PLANET).convert("RGBA").resize((size, size), Image.LANCZOS)


def _orbit(draw: ImageDraw.ImageDraw, cx: int, cy: int, rx: int, ry: int, tilt: float, color: str, front: bool):
    """A dashed, tilted ellipse. Its near half is drawn over the planet and its far half behind."""
    cos, sin = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    count = 34
    for k in range(count):
        a0 = 2 * math.pi * k / count
        if (math.sin(a0 + 0.06) > 0) != front:
            continue
        points = []
        for step in range(6):
            a = a0 + 2 * math.pi / count * 0.58 * step / 5
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            points.append((cx + ex * cos - ey * sin, cy + ex * sin + ey * cos))
        draw.line(points, fill=color, width=6, joint="curve")


def scene_frame(row: Dict[str, Any], index: int, total: int, revealed: int) -> np.ndarray:
    layout = choose_layout(row, index, total)
    theme, bullets = _theme(layout), row["bullets"]
    img = Image.new("RGB", (W, H), theme["back"])
    draw = ImageDraw.Draw(img)
    open_layout = layout in {"cover", "takeaway"}
    if open_layout:
        _orbit(draw, 1025, 360, 245, 112, -24, theme["dash"], front=False)
        img.paste(_planet(280), (885, 220), _planet(280))
        _orbit(draw, 1025, 360, 245, 112, -24, theme["dash"], front=True)
        draw_text(draw, (64, 96, 700, 170), row["title"], 58, theme["title"], 700, True, bottom=True, smallest=28)
        draw_text(draw, (64, 280, 690, 48), row.get("subtitle", ""), 26, theme["soft"], smallest=13)
    else:
        draw_text(draw, (64, 56, 1152, 90), row["title"], 48, theme["title"], 700, True, bottom=True, smallest=24)
        draw_text(draw, (64, 158, 1152, 42), row.get("subtitle", ""), 25, theme["soft"], smallest=13)
        for k in range(16):
            a0 = math.pi * (1 + 0.5 * k / 16)
            arc = [a0 + math.pi * 0.5 / 16 * 0.58 * s / 4 for s in range(5)]
            draw.line([(W + CORNER * math.cos(a), H + CORNER * math.sin(a)) for a in arc], fill=theme["dash"], width=5)
        cx, cy = corner(index, total)
        img.paste(_planet(84), (cx - 42, cy - 42), _planet(84))
    boxes = geometry(layout, len(bullets))
    if layout == "process":
        for x in range(boxes[0][0] + 28, boxes[-1][0] + 28, 22):
            draw.line((x, 300, x + 12, 300), fill=theme["dash"], width=5)
    if layout == "comparison":
        for y in range(250, 520, 22):
            draw.line((640, y, 640, y + 12), fill=theme["dash"], width=5)
    flow = boxes[0][1]
    for j, (item, (x, y, w, h)) in enumerate(zip(bullets, boxes)):
        if j >= revealed:
            break
        if layout == "process":
            _dot(img, x + 28, 300, 28, theme["mark"])
            number = font(26, 700, True)
            draw.text((x + 28, 300), str(j + 1), font=number, fill=WHITE, anchor="mm")
            draw_text(draw, (x, y, w, h), item, 28, theme["text"], 500)
        elif layout == "comparison":
            head, _, rest = item.partition(": ")
            if rest and len(head) < 40:
                below = draw_text(draw, (x, y, w, 80), head, 34, theme["mark"], 700, True)
                draw_text(draw, (x, below + 12, w, y + h - below - 12), rest, 30, theme["text"], 500)
            else:
                draw_text(draw, (x, y, w, h), item, 32, theme["text"], 500)
        elif open_layout:
            _dot(img, x + 8, flow + 20, 7, theme["mark"])
            flow = draw_text(draw, (x + 32, flow, w - 32, h), item, 27, theme["text"], 500) + 14
        else:
            # Follow on from the last point, so one- and two-line points keep an even gap.
            _dot(img, x - 26, flow + (26 if len(bullets) < 4 else 23), 8, theme["mark"])
            flow = draw_text(draw, (x, flow, w, h), item, 38 if len(bullets) < 4 else 33, theme["text"], 500) + 22
    draw.text((64, 658), "Scholar Planet", font=font(18, 600, True), fill=theme["soft"])
    draw.text((224, 658), f"{index + 1} of {total}", font=font(18, 500), fill=theme["soft"])
    return np.asarray(img)


def _dot(img: Image.Image, cx: int, cy: int, r: int, color: str) -> None:
    """Pillow's circles are not anti-aliased, so draw large and scale down."""
    size = 2 * r + 2
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((4, 4, size * 4 - 5, size * 4 - 5), fill=255)
    img.paste(Image.new("RGB", (size, size), color), (cx - r - 1, cy - r - 1), mask.resize((size, size), Image.LANCZOS))


# ---------------------------------------------------------------- speech

def clean_spoken_text(text: str) -> str:
    """Strip metadata, not ordinary in-sentence names."""
    text = re.sub(r"\[(?:[^\]\n]{1,80})\]", "", str(text))
    text = re.sub(r"(?im)(^|\n)\s*(?:\*\*)?(?:Alex|Maya|Host|AI Analyst|Narrator|Speaker\s*[12])(?:\*\*)?\s*:\s*(?:\*\*)?", r"\1", text)
    text = re.sub(r"\((?:laughs?|chuckles?|sighs?|pauses?|excitedly|thoughtfully|whispers?|music|sfx)[^)]{0,40}\)", "", text, flags=re.I)
    return " ".join(re.sub(r"[*_]+", "", text).split()).strip()


@lru_cache(maxsize=1)
def kokoro_pipeline():
    from kokoro import KPipeline
    return KPipeline(lang_code="a", device="cpu")


async def edge_turn(text: str, voice: str, path: Path, speed: float) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=f"{round((speed - 1) * 100):+d}%").save(str(path))


def synthesize(text: str, speaker: str, emotion: str, directory: Path, stem: str) -> Path:
    """Speak one line to a file.

    kokoro never leaves this machine: the enterprise API relies on that for private text.
    edge falls back to gtts, then to the Windows voice.
    """
    text = clean_spoken_text(text)
    if not text or speaker not in VOICE_MAP:
        raise ValueError("Empty dialogue or unknown speaker")
    speed = RATES.get(emotion, 1.0)
    local, remote = VOICE_MAP[speaker]
    provider = os.getenv("KAAS_TTS_PROVIDER", "kokoro").lower()
    if provider not in {"kokoro", "edge", "gtts"}:
        raise ValueError("KAAS_TTS_PROVIDER must be kokoro, edge, or gtts")
    path = directory / f"{stem}.mp3"
    if provider == "kokoro":
        try:
            import soundfile
            import kokoro  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("The local voice isn't installed. Install requirements-local-voice.txt or set KAAS_TTS_PROVIDER=edge.") from exc
        chunks = [np.asarray(a, dtype=np.float32) for _, _, a in kokoro_pipeline()(text, voice=local, speed=speed) if a is not None]
        if not chunks:
            raise RuntimeError("Kokoro returned no speech")
        path = directory / f"{stem}.wav"
        soundfile.write(str(path), np.concatenate(chunks), RATE)
    if provider == "edge":
        try:
            asyncio.run(edge_turn(text, remote, path, speed))
        except Exception:  # the service refuses some networks outright
            provider = "gtts"
    if provider == "gtts":
        try:
            from gtts import gTTS
            gTTS(text=text, lang="en", tld="co.uk" if speaker == "Alex" else "com").save(str(path))
            if speaker == "Alex":  # Google has one voice; lower it so the two hosts differ
                path = _lower_voice(path)
        except Exception:
            if os.name != "nt":
                raise
            path = _windows_voice(text, directory / f"{stem}.wav")
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError("Speech synthesis returned no audio")
    return path


def _lower_voice(path: Path) -> Path:
    out = path.with_name(path.stem + "_low.mp3")
    _ffmpeg(["-i", str(path), "-af", f"aresample={RATE},asetrate={int(RATE * 0.84)},aresample={RATE},atempo=1.16", str(out)])
    return out


def _windows_voice(text: str, path: Path) -> Path:
    # The text travels in a file: quoting generated text into a command is not safe.
    script = path.with_suffix(".txt")
    script.write_text(text, encoding="utf-8")
    command = (
        "Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.SetOutputToWaveFile($env:KAAS_WAV); $s.Speak([IO.File]::ReadAllText($env:KAAS_TEXT)); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", command], check=True, timeout=60, capture_output=True,
                   env={**os.environ, "KAAS_WAV": str(path), "KAAS_TEXT": str(script)})
    return path


def _ffmpeg(args: List[str], feed: Optional[bytes] = None) -> bytes:
    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", *args], input=feed, capture_output=True)
    if done.returncode:
        raise RuntimeError("ffmpeg failed: " + done.stderr.decode(errors="replace")[-300:])
    return done.stdout


def _samples(path: Path) -> np.ndarray:
    raw = _ffmpeg(["-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"])
    return np.frombuffer(raw, dtype=np.int16)


def _speak_all(lines: List[Tuple[str, str, str]], directory: Path, progress: Progress) -> List[np.ndarray]:
    """Voice every line. Online voices run four at a time; the local one uses the whole CPU already."""
    workers = 1 if os.getenv("KAAS_TTS_PROVIDER", "kokoro").lower() == "kokoro" else 4
    done: List[np.ndarray] = []
    with ThreadPoolExecutor(workers) as pool:
        jobs = [pool.submit(synthesize, text, who, mood, directory, f"line_{i}") for i, (text, who, mood) in enumerate(lines)]
        for i, job in enumerate(jobs):
            done.append(_samples(job.result()))
            progress((i + 1) / len(jobs), f"Recording voices, {i + 1} of {len(jobs)}")
    return done


# ---------------------------------------------------------------- podcast

def render_podcast(turns: List[Dict[str, Any]], progress: Progress = _quiet) -> Tuple[bytes, List[Dict[str, float]]]:
    """Returns the MP3 and when each turn starts and ends."""
    if not 2 <= len(turns) <= 16 or {t.get("speaker") for t in turns} != {"Alex", "Maya"}:
        raise ValueError("Expected 2–16 turns with both speakers")
    with tempfile.TemporaryDirectory() as folder:
        lines = [(t.get("text", ""), t["speaker"], t.get("emotion", "neutral")) for t in turns]
        voices = _speak_all(lines, Path(folder), progress)
        parts, marks, clock = [], [], 0.0
        for turn, voice in zip(turns, voices):
            length = len(voice) / RATE
            marks.append({"start": round(clock, 2), "end": round(clock + length, 2)})
            pause = max(100, min(1200, int(turn.get("pause_after_ms", 300)))) / 1000
            parts += [voice, np.zeros(int(pause * RATE), dtype=np.int16)]
            clock += length + int(pause * RATE) / RATE
        out = Path(folder) / "podcast.mp3"
        _ffmpeg(["-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-af", "loudnorm=I=-16:TP=-1.5",
                 "-ar", "44100", "-codec:a", "libmp3lame", "-b:a", "96k", str(out)], np.concatenate(parts).tobytes())
        return out.read_bytes(), marks


def build_podcast_mp3(turns: List[Dict[str, Any]]) -> bytes:
    return render_podcast(turns)[0]


# ---------------------------------------------------------------- video

def render_video(scenes: List[Dict[str, Any]], progress: Progress = _quiet) -> Tuple[bytes, List[Dict[str, float]]]:
    """Returns the MP4 and when each scene starts and ends."""
    checked_slides(scenes)
    if len(scenes) > 8:
        raise ValueError("Maximum eight scenes per video")
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        lines = [(s.get("narration", ""), "Maya", "warm") for s in scenes]
        voices = _speak_all(lines, directory, lambda f, step: progress(f * 0.4, step))
        sound, marks, lengths, clock = [], [], [], 0.0
        lead = int(0.35 * RATE)
        for scene, voice in zip(scenes, voices):
            frames = max(3 * FPS, math.ceil((lead + len(voice)) / RATE * FPS + 0.5 * FPS))
            if frames > 90 * FPS:
                raise ValueError("Scene narration exceeds 90 seconds")
            track = np.zeros(int(frames / FPS * RATE), dtype=np.int16)
            track[lead : lead + len(voice)] = voice
            sound.append(track)
            lengths.append(frames)
            marks.append({"start": round(clock, 2), "end": round(clock + frames / FPS, 2)})
            clock += frames / FPS
        audio, output = directory / "sound.raw", directory / "explainer.mp4"
        audio.write_bytes(np.concatenate(sound).tobytes())
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", str(audio),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-threads", os.getenv("KAAS_RENDER_THREADS", "2"),
            "-c:a", "aac", "-ar", "44100", "-b:a", "128k", "-movflags", "+faststart", "-shortest", str(output),
        ]
        errors = directory / "ffmpeg.log"
        with errors.open("wb") as log:
            encoder = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=log)
            try:
                previous = None
                for i, scene in enumerate(scenes):
                    progress(0.4 + 0.6 * i / len(scenes), f"Drawing scene {i + 1} of {len(scenes)}")
                    previous = _write_scene(encoder.stdin, scene, i, len(scenes), lengths[i], previous)
                encoder.stdin.close()
            except BrokenPipeError:
                pass
            finally:
                code = encoder.wait()
        if code:
            raise RuntimeError("ffmpeg failed: " + errors.read_text(errors="replace")[-300:])
        return output.read_bytes(), marks


def _write_scene(pipe, scene: Dict[str, Any], index: int, total: int, length: int, previous: Optional[np.ndarray]) -> np.ndarray:
    """Cross-fade in from the last scene, then reveal one point at a time across the narration."""
    points = len(scene["bullets"])
    stages = [scene_frame(scene, index, total, j) for j in range(points + 1)]
    fade = 8
    # All points are up by 70% of the scene, leaving time to read the last one.
    reveal = [int(FPS * 0.5 + (length * 0.7 - FPS * 0.5) * j / max(1, points)) for j in range(points)]
    for frame in range(length):
        shown = sum(1 for at in reveal if frame >= at)
        picture = stages[shown]
        if shown and frame - reveal[shown - 1] < fade:
            picture = _blend(stages[shown - 1], picture, (frame - reveal[shown - 1] + 1) / fade)
        if previous is not None and frame < fade:
            picture = _blend(previous, picture, (frame + 1) / fade)
        pipe.write(picture.tobytes())
    return stages[-1]


def _blend(a: np.ndarray, b: np.ndarray, amount: float) -> np.ndarray:
    amount = amount * amount * (3 - 2 * amount)
    return (a * (1 - amount) + b * amount).astype(np.uint8)


def build_video_mp4(scenes: List[Dict[str, Any]]) -> bytes:
    return render_video(scenes)[0]
