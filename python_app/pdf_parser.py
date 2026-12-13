import base64
import re
from typing import Tuple
import fitz  # PyMuPDF
import requests


def _ocr_page_with_google_ai(
    png_bytes: bytes,
    page_num: int,
    api_key: str,
    model: str = "gemini-2.5-flash",
) -> str:
    """Use Google AI Gemini multimodal vision to transcribe a scanned PDF page quickly."""
    b64 = base64.b64encode(png_bytes).decode("ascii")
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key.strip()}",
            json={
                "contents": [
                    {
                        "parts": [
                            {
                                "text": (
                                    "Transcribe all readable text, headings, definitions, and key points "
                                    "visible on this document page accurately. Do not invent anything."
                                )
                            },
                            {"inline_data": {"mime_type": "image/png", "data": b64}},
                        ]
                    }
                ],
                "generationConfig": {"temperature": 0.1},
            },
            timeout=45,
        )
        r.raise_for_status()
        txt = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        return f"[Page {page_num} Google OCR] {txt}" if txt else ""
    except Exception:
        return ""


def _ocr_page_with_ollama_vision(
    png_bytes: bytes,
    page_num: int,
    endpoint: str = "http://localhost:11434",
    vision_model: str = "moondream:latest",
) -> str:
    """Use local Ollama vision model to extract text from a scanned PDF page image."""
    b64 = base64.b64encode(png_bytes).decode("ascii")
    try:
        r = requests.post(
            f"{endpoint.rstrip('/')}/api/chat",
            json={
                "model": vision_model,
                "stream": False,
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            "Transcribe all readable text, headings, definitions, and key points "
                            "visible on this document page accurately. Do not invent anything."
                        ),
                        "images": [b64],
                    }
                ],
            },
            timeout=90,
        )
        r.raise_for_status()
        txt = r.json().get("message", {}).get("content", "").strip()
        return f"[Page {page_num} OCR] {txt}" if txt else ""
    except Exception:
        return ""


def extract_text_from_upload(
    filename: str,
    raw_bytes: bytes,
    enable_vision_ocr: bool = True,
    google_api_key: str = "",
) -> Tuple[str, int, int]:
    """
    Extract clean readable text from PDF, TXT, MD, or CSV uploads.
    Falls back to Google AI Vision (if API key provided) or local Ollama Vision (moondream:latest).
    Returns (cleaned_text, word_count, page_count).
    """
    lower = filename.lower()
    if lower.endswith(".pdf"):
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
        pages = []
        for idx, page in enumerate(doc, start=1):
            txt = page.get_text("text")
            txt = re.sub(r"\s+", " ", txt).strip()
            if len(txt) >= 25:
                pages.append(f"[Page {idx}] {txt}")
            elif enable_vision_ocr:
                pix = page.get_pixmap(dpi=140)
                png_bytes = pix.tobytes("png")
                ocr_txt = ""
                if google_api_key.strip():
                    ocr_txt = _ocr_page_with_google_ai(png_bytes, idx, google_api_key)
                if not ocr_txt:
                    ocr_txt = _ocr_page_with_ollama_vision(png_bytes, idx)
                if ocr_txt:
                    pages.append(ocr_txt)

        page_count = len(doc)
        doc.close()
        full_text = "\n\n".join(pages).strip()
        if not full_text:
            full_text = (
                "No selectable text found in this PDF and Vision OCR returned no text. "
                "Please upload a text-based PDF or paste the text directly."
            )
        full_text = full_text[:32000]
        return full_text, len(full_text.split()), page_count

    text = raw_bytes.decode("utf-8", errors="replace")
    text = re.sub(r"\r\n", "\n", text).strip()[:24000]
    return text, len(text.split()), 1
