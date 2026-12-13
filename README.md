# Scholar Planet — AI Knowledge Studio & Credits Sanctioner

**Scholar Planet** is a Knowledge-as-a-Service (KaaS) platform inspired by Google NotebookLM, paired with a **Credits Sanctioner** governance workflow and a **Multi-Org REST API**.

## Features
- **Source Ingestion & OCR:** Clean text extraction from `.pdf`, `.txt`, `.md`, and `.csv` via **PyMuPDF**, with automatic Vision OCR (`gemini-2.5-flash` or local Ollama `moondream:latest`) for scanned PDFs.
- **5 Metered AI Outputs:**
  - **Structured Notes (`10 cr`)** — Executive summary, cited takeaways, glossary, `.md` export.
  - **Keynote / PPT Deck (`25 cr`)** — Multi-slide presentation + downloadable `.pptx` via `python-pptx`.
  - **Interactive MCQs (`15 cr`)** — Graded quiz with difficulty tiers and explanations.
  - **PPT-to-Video (`60 cr`)** — Rendered `.mp4` slide presentation with narration via `Pillow`, `gTTS`, and `moviepy`.
  - **AI Podcast (`45 cr`)** — Two-host (*Alex* & *Maya*) script + playable `.mp3` audio overview.
- **Credits Sanctioner & Ledger:** Workload estimator, tier policy pre-checks (`Individual`, `Academic`, `Startup`, `Enterprise`), sanctioner review queue (Approve Full / Partial / Reject), and SQLite audit ledger.
- **Flexible AI Engines:** Supports **Google AI** (`gemini-2.5-flash`, `gemma-3-27b-it`), **Ollama** (`qwen2.5:1.5b`, `llama3.2`), **OpenAI-compatible OSS endpoints**, and an offline Python fallback.

## Quick Start (Pure Python)

```powershell
cd python_app
pip install -r requirements.txt

# 1. Start Streamlit Studio UI (http://localhost:8501)
streamlit run app.py --server.port 8501

# 2. Start Multi-Org FastAPI Server (http://localhost:8000/docs)
uvicorn api:app --host 0.0.0.0 --port 8000
```
