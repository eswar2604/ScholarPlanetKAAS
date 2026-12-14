"""Turns an uploaded file into readable text with page marks."""
import base64
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pymupdf
import requests

pymupdf.TOOLS.mupdf_display_errors(False)

MAX_BYTES = int(os.getenv("KAAS_MAX_UPLOAD_MB", "25")) * 1024 * 1024
MAX_CHARS = 400_000
MAX_OCR_PAGES = int(os.getenv("KAAS_MAX_OCR_PAGES", "20"))
MIN_WORDS = 15
TEXT_TYPES = (".txt", ".md", ".csv")
OCR_PROMPT = "Transcribe all text on this page exactly as written, keeping headings and paragraphs. Output only the text."


class SourceError(ValueError):
    """A problem with the file that its owner can act on."""


@dataclass
class Extracted:
    text: str
    pages: int
    note: str = ""


def extract_text_from_upload(filename: str, raw: bytes, ai: Optional[Dict[str, Any]] = None) -> Extracted:
    """Read a PDF, TXT, MD or CSV. `ai` is the saved engine, used only to read scanned pages."""
    if not raw:
        raise SourceError("This file is empty. Choose another file.")
    if len(raw) > MAX_BYTES:
        raise SourceError(f"This file is larger than {MAX_BYTES // 1024 // 1024} MB. Split it or export a smaller copy.")
    name = filename.lower()
    if name.endswith(".pdf"):
        result = _read_pdf(raw, ai or {})
    elif name.endswith(TEXT_TYPES):
        result = Extracted(_decode(raw), 1)
    else:
        raise SourceError("Scholar Planet reads PDF, TXT, MD and CSV files.")
    if len(re.findall(r"[^\W\d_]{2,}", result.text)) < MIN_WORDS:
        raise SourceError("There is too little text here to study from. Add a file with at least a paragraph.")
    if len(result.text) > MAX_CHARS:
        result.text = result.text[:MAX_CHARS].rsplit(" ", 1)[0]
        result.note = "Only the first part of this very long file was kept."
    return result


def _decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
    if "\x00" in text:
        raise SourceError("This does not look like a text file. Save it as plain text or PDF and try again.")
    return re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n").replace("\r", "\n")).strip()


def _read_pdf(raw: bytes, ai: Dict[str, Any]) -> Extracted:
    try:
        doc = pymupdf.open(stream=raw, filetype="pdf")
    except Exception as exc:
        raise SourceError("This PDF is damaged and can't be opened. Export it again and re-upload.") from exc
    with doc:
        if doc.needs_pass:
            raise SourceError("This PDF is locked with a password. Upload a copy without one.")
        pages: List[str] = []
        scanned: List[int] = []
        read_scan = _scan_reader(ai)
        for number, page in enumerate(doc, start=1):
            text = _page_text(page)
            if len(text) < 25 and page.get_images():
                scanned.append(number)
                if read_scan and len(scanned) <= MAX_OCR_PAGES:
                    text = read_scan(page)
            if len(text) >= 25:
                pages.append(f"[Page {number}] {text}")
        total = len(doc)
    missed = len(scanned) - sum(1 for n in scanned if any(p.startswith(f"[Page {n}] ") for p in pages))
    if not pages:
        if scanned:
            raise SourceError(
                "This PDF is a scan, and its text couldn't be read. Upload a PDF with selectable text, or paste the text instead."
            )
        raise SourceError("No text was found in this PDF.")
    note = f"{missed} scanned page{'s' if missed != 1 else ''} could not be read." if missed else ""
    if not note and scanned:
        note = "Read from a scan. Check the text before you use it."
    return Extracted("\n\n".join(pages), total, note)


def _page_text(page: "pymupdf.Page") -> str:
    """Rebuild paragraphs: join wrapped lines, undo hyphenation, keep blocks apart."""
    paragraphs = []
    for block in page.get_text("blocks", sort=True):
        if block[6] != 0:
            continue
        for part in re.split(r"\n\s*\n", block[4]):
            text = re.sub(r"(\w)-\n(\w)", r"\1\2", part)
            text = re.sub(r"\s+", " ", text).strip()
            if not text or text.isdigit():  # bare page numbers
                continue
            if paragraphs and _continues(paragraphs[-1], text):
                paragraphs[-1] += " " + text
            else:
                paragraphs.append(text)
    return "\n".join(paragraphs)


def _continues(previous: str, text: str) -> bool:
    """Some PDFs store every line as its own block; a line that stops mid-sentence runs on."""
    if previous[-1] in ".!?:;":
        return False
    return text[0].islower() or text[0] in "(,;" or len(previous) > 60


# ---------------------------------------------------------------- scanned pages

def _scan_reader(ai: Dict[str, Any]) -> Optional[Callable[["pymupdf.Page"], str]]:
    """Tesseract when its language data is installed, otherwise a vision model if there is one."""
    tessdata = _tessdata()
    if tessdata:
        def read(page: "pymupdf.Page") -> str:
            try:
                scan = page.get_textpage_ocr(language="eng", dpi=200, full=True, tessdata=tessdata)
                return re.sub(r"[ \t]+", " ", page.get_text(textpage=scan)).strip()
            except RuntimeError:
                return ""
        return read
    if ai.get("provider") == "google-ai" and ai.get("api_key"):
        return lambda page: _ocr_google(_png(page), ai["api_key"], ai["model"])
    if ai.get("provider") == "ollama":
        model = _ollama_vision_model(ai["endpoint"])
        if model:
            return lambda page: _ocr_ollama(_png(page), ai["endpoint"], model)
    return None


def _tessdata() -> Optional[str]:
    candidates = [os.getenv("TESSDATA_PREFIX", ""), "/usr/share/tesseract-ocr/5/tessdata", "/usr/share/tessdata"]
    return next((c for c in candidates if c and (Path(c) / "eng.traineddata").is_file()), None)


def _png(page: "pymupdf.Page") -> str:
    scale = min(2.0, 1400 / max(page.rect.width, page.rect.height))
    return base64.b64encode(page.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")).decode()


def _ocr_google(image: str, api_key: str, model: str) -> str:
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": api_key},
            json={
                "contents": [{"parts": [{"text": OCR_PROMPT}, {"inline_data": {"mime_type": "image/png", "data": image}}]}],
                "generationConfig": {"temperature": 0},
            },
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (requests.RequestException, KeyError, IndexError, ValueError):
        return ""


def _ollama_vision_model(endpoint: str) -> str:
    if os.getenv("KAAS_VISION_MODEL"):
        return os.environ["KAAS_VISION_MODEL"]
    try:
        models = requests.get(f"{endpoint.rstrip('/')}/api/tags", timeout=4).json().get("models", [])
    except (requests.RequestException, ValueError):
        return ""
    return next((m["name"] for m in models if "vision" in m.get("capabilities", []) or "moondream" in m["name"]), "")


def _ocr_ollama(image: str, endpoint: str, model: str) -> str:
    try:
        r = requests.post(
            f"{endpoint.rstrip('/')}/api/chat",
            json={
                "model": model, "stream": False, "options": {"temperature": 0, "num_predict": 1500},
                **({"think": False} if model.startswith("qwen3") else {}),
                "messages": [{"role": "user", "content": OCR_PROMPT, "images": [image]}],
            },
            timeout=180,
        )
        r.raise_for_status()
        return r.json().get("message", {}).get("content", "").strip()
    except (requests.RequestException, ValueError):
        return ""
