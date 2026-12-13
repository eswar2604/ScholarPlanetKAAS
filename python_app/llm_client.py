import json
import re
from typing import Any, Dict, List, Tuple
import requests


def test_oss_llm(provider: str, endpoint: str, api_key: str = "") -> Tuple[bool, List[str], str]:
    if provider == "heuristic":
        return True, [], "Built-in Python heuristic engine active (offline)."

    if provider == "google-ai":
        if not api_key.strip():
            return False, [], "Please enter your Google AI Studio API Key (AIza...)."
        try:
            r = requests.get(
                f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key.strip()}",
                timeout=8,
            )
            r.raise_for_status()
            models = [
                m["name"].replace("models/", "")
                for m in r.json().get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])
                and ("gemini-2.5" in m["name"] or "gemini-2.0" in m["name"] or "gemma-3" in m["name"])
            ][:15]
            return True, models, f"Connected to Google AI! Found {len(models)} fast Gemini/Gemma model(s)."
        except Exception as exc:
            return False, [], f"Google AI connection failed: {exc}"

    base = endpoint.rstrip("/")
    try:
        if provider == "google-ai":
            if not api_key.strip():
                raise ValueError("Google AI API key is missing")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key.strip()}"
            gen_cfg: Dict[str, Any] = {"temperature": 0.2}
            if "gemini" in model.lower():
                gen_cfg["responseMimeType"] = "application/json"
            r = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": gen_cfg,
                },
                timeout=60,
            )
            r.raise_for_status()
            candidates = r.json().get("candidates", [])
            raw = candidates[0]["content"]["parts"][0]["text"]
            return _extract_json(raw), f"Google AI ({model})", ""

        if provider == "ollama":
            r = requests.get(f"{base}/api/tags", timeout=4)
            r.raise_for_status()
            models = [m["name"] for m in r.json().get("models", [])]
            msg = (
                f"Connected to Ollama! Found {len(models)} model(s)."
                if models
                else "Connected to Ollama, but no models pulled yet (run: ollama pull llama3.2)."
            )
            return True, models, msg

        headers = {"Authorization": f"Bearer {api_key}"} if api_key.strip() else {}
        r = requests.get(f"{base}/models", headers=headers, timeout=5)
        r.raise_for_status()
        models = [m["id"] for m in r.json().get("data", [])][:20]
        return True, models, f"Connected to OpenAI-compatible OSS endpoint ({len(models)} models)."
    except Exception as exc:
        return False, [], f"Could not reach {base}: {exc}"


def _build_prompt(service_type: str, sources: List[Dict[str, Any]]) -> str:
    joined = "\n\n".join(
        f"--- SOURCE {i + 1}: {s['title']} ---\n{s['content'][:2800]}"
        for i, s in enumerate(sources)
    )[:6000]
    schemas = {
        "notes": (
            'Return ONLY valid JSON: {"summary": "...", '
            '"keyTakeaways": ["...", "...", "...", "..."], '
            '"glossary": [{"term": "...", "definition": "..."}]}'
        ),
        "keynotes": (
            'Return ONLY valid JSON: {"slides": [{"slideNumber": 1, "title": "...", '
            '"subtitle": "...", "bullets": ["...", "...", "..."], "speakerNotes": "..."}]} '
            "(5 slides)."
        ),
        "mcqs": (
            'Return ONLY valid JSON: {"questions": [{"id": "q1", "difficulty": "Easy", '
            '"question": "...", "options": ["A", "B", "C", "D"], "correctIndex": 0, '
            '"explanation": "..."}]} (4 questions).'
        ),
        "video": (
            'Return ONLY valid JSON for a narrated PPT-to-Video deck: {"scenes": [{"slideNumber": 1, '
            '"title": "...", "bullets": ["...", "..."], "narration": "2-sentence voiceover script", '
            '"durationSec": 6}]} (5 scenes).'
        ),
        "podcast": (
            'Return ONLY valid JSON for a two-host podcast (Alex = Host, Maya = AI Analyst): '
            '{"turns": [{"speaker": "Alex", "role": "Host", "text": "..."}, '
            '{"speaker": "Maya", "role": "AI Analyst", "text": "..."}]} (6 alternating turns).'
        ),
    }

    return (
        "You are Scholar Planet, an expert Knowledge-as-a-Service AI like Google NotebookLM.\n"
        "CRITICAL RULE: Every summary, slide, MCQ question, video narration, and podcast line MUST be "
        "strictly grounded in the specific facts inside SOURCES below. NEVER invent generic trivia "
        "(such as capitals, planets, or unrelated facts).\n"
        "Output strictly valid JSON.\n\n"
        f"{schemas[service_type]}\n\nSOURCES:\n{joined}"
    )


def _extract_json(raw: str) -> Dict[str, Any]:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"```$", "", cleaned).strip()
    return json.loads(cleaned)


def _heuristic_fallback(service_type: str, sources: List[Dict[str, Any]]) -> Dict[str, Any]:
    text = "\n".join(s["content"] for s in sources)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) > 25]
    if not sentences:
        sentences = ["Source content uploaded to SPKAAS knowledge base."]

    def pick(i: int) -> str:
        return sentences[i % len(sentences)]

    title = sources[0]["title"].rsplit(".", 1)[0]

    if service_type == "notes":
        return {
            "summary": f"{pick(0)} {pick(1)}".strip(),
            "keyTakeaways": [pick(i) for i in range(min(4, len(sentences)))],
            "glossary": [
                {"term": "Grounded Synthesis", "definition": pick(0)},
                {"term": "Credit Governance", "definition": pick(min(2, len(sentences) - 1))},
            ],
        }
    if service_type == "keynotes":
        return {
            "slides": [
                {
                    "slideNumber": 1,
                    "title": title,
                    "subtitle": f"Executive Keynote • {len(sources)} Source(s)",
                    "bullets": [pick(0), pick(1)],
                    "speakerNotes": f"Welcome to this keynote on {title}.",
                },
                {
                    "slideNumber": 2,
                    "title": "Core Concepts & Architecture",
                    "subtitle": "Grounded directly in uploaded sources",
                    "bullets": [pick(2), pick(3)],
                    "speakerNotes": pick(2),
                },
                {
                    "slideNumber": 3,
                    "title": "Key Takeaways",
                    "subtitle": "Actionable Summary",
                    "bullets": [pick(4), "Auditable via SPKAAS Credit Ledger."],
                    "speakerNotes": "Thank you—all points are anchored in the selected source files.",
                },
            ]
        }
    if service_type == "mcqs":
        return {
            "questions": [
                {
                    "id": "q1",
                    "difficulty": "Easy",
                    "question": f'Based on "{title}", how are outputs grounded?',
                    "options": [
                        "Anchored to indexed source passages with citations",
                        "Guessed without reading documents",
                        "Generated from random numbers",
                        "Only from image metadata",
                    ],
                    "correctIndex": 0,
                    "explanation": pick(0),
                },
                {
                    "id": "q2",
                    "difficulty": "Medium",
                    "question": "Why does SPKAAS use a Credits Sanctioner workflow?",
                    "options": [
                        "To block all PDF uploads",
                        "To meter heterogeneous AI workloads like video & podcasts fairly",
                        "To delete user notes",
                        "To disable local LLMs",
                    ],
                    "correctIndex": 1,
                    "explanation": pick(min(2, len(sentences) - 1)),
                },
            ]
        }
    if service_type == "video":
        return {
            "scenes": [
                {
                    "slideNumber": 1,
                    "title": title,
                    "bullets": [pick(0), pick(1)],
                    "narration": f"Welcome to {title}. {pick(0)}",
                    "durationSec": 6,
                },
                {
                    "slideNumber": 2,
                    "title": "Key Insights",
                    "bullets": [pick(2), pick(3)],
                    "narration": pick(2),
                    "durationSec": 6,
                },
            ]
        }
    return {
        "turns": [
            {"speaker": "Alex", "role": "Host", "text": f"Welcome to SPKAAS Deep Dive on {title}!"},
            {"speaker": "Maya", "role": "AI Analyst", "text": pick(0)},
            {"speaker": "Alex", "role": "Host", "text": "And how does that connect to the rest of the source?"},
            {"speaker": "Maya", "role": "AI Analyst", "text": pick(1)},
        ]
    }


def generate_with_oss_llm(
    service_type: str,
    sources: List[Dict[str, Any]],
    provider: str,
    endpoint: str,
    model: str,
    api_key: str = "",
) -> Tuple[Dict[str, Any], str, str]:
    """
    Returns (data_dict, engine_label, warning_message).
    """
    if provider == "heuristic":
        return _heuristic_fallback(service_type, sources), "Built-in Python Heuristic", ""

    prompt = _build_prompt(service_type, sources)
    base = endpoint.rstrip("/")

    try:
        if provider == "google-ai":
            if not api_key.strip():
                raise ValueError("Google AI API key is missing")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key.strip()}"
            gen_cfg: Dict[str, Any] = {"temperature": 0.2}
            if "gemini" in model.lower():
                gen_cfg["responseMimeType"] = "application/json"
            r = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": gen_cfg,
                },
                timeout=60,
            )
            r.raise_for_status()
            candidates = r.json().get("candidates", [])
            raw = candidates[0]["content"]["parts"][0]["text"]
            return _extract_json(raw), f"Google AI ({model})", ""

        if provider == "ollama":
            r = requests.post(
                f"{base}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "options": {
                        "num_ctx": 4096,
                        "num_predict": 900,
                        "temperature": 0.2,
                    },
                    "messages": [
                        {"role": "system", "content": "Output strictly valid JSON."},
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=240,
            )
            r.raise_for_status()
            raw = r.json()["message"]["content"]
            return _extract_json(raw), f"Ollama ({model})", ""

        headers = {"Content-Type": "application/json"}
        if api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"
        r = requests.post(
            f"{base}/chat/completions",
            headers=headers,
            json={
                "model": model,
                "temperature": 0.2,
                "max_tokens": 900,
                "messages": [
                    {"role": "system", "content": "Output strictly valid JSON."},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=240,
        )
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]
        return _extract_json(raw), f"OSS LLM ({model})", ""
    except Exception as exc:
        warning = f"OSS LLM ({model}) unreachable or failed ({exc}); used built-in Python fallback."
        return _heuristic_fallback(service_type, sources), "Python Fallback", warning
