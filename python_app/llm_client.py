import json
import re
from typing import Any, Dict, List, Tuple
import requests

from db import get_prompt_template
from media_director import SCHEMAS, DIRECTION, local_options, validate_plan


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


def _build_prompt(service_type: str, sources: List[Dict[str, Any]]) -> Tuple[str, str, float]:
    joined = "\n\n".join(
        f"--- SOURCE {i + 1}: {s['title']} ---\n{s['content'][:(7000 if service_type in SCHEMAS else 2800)]}"
        for i, s in enumerate(sources)
    )[:(14000 if service_type in SCHEMAS else 6000)]

    tpl = get_prompt_template(service_type)
    system_prompt = tpl["system_prompt"]
    user_template = tpl["user_template"]
    temperature = float(tpl.get("temperature", 0.2))

    if "{sources}" in user_template:
        user_prompt = user_template.replace("{sources}", joined)
    else:
        user_prompt = f"{user_template}\n\nSOURCES:\n{joined}"

    if service_type in SCHEMAS:
        system_prompt += "\n" + DIRECTION[service_type]
        user_prompt += "\nUse this JSON schema: " + json.dumps(SCHEMAS[service_type].model_json_schema())
    return system_prompt, user_prompt, temperature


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
        if service_type in SCHEMAS:
            raise ValueError("Media generation requires a configured LLM; heuristic media is disabled")
        return _heuristic_fallback(service_type, sources), "Built-in Python Heuristic", ""

    system_prompt, user_prompt, temperature = _build_prompt(service_type, sources)
    base = endpoint.rstrip("/")

    try:
        if provider == "google-ai":
            if not api_key.strip():
                raise ValueError("Google AI API key is missing")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key.strip()}"
            gen_cfg: Dict[str, Any] = {"temperature": temperature}
            if "gemini" in model.lower():
                gen_cfg["responseMimeType"] = "application/json"
            r = requests.post(
                url,
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_prompt}]}],
                    "generationConfig": gen_cfg,
                },
                timeout=60,
            )
            r.raise_for_status()
            candidates = r.json().get("candidates", [])
            raw = candidates[0]["content"]["parts"][0]["text"]
            result = _extract_json(raw)
            return (validate_plan(service_type, result) if service_type in SCHEMAS else result), f"Google AI ({model})", ""

        if provider == "ollama":
            r = requests.post(
                f"{base}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "format": SCHEMAS[service_type].model_json_schema() if service_type in SCHEMAS else "json",
                    "options": local_options(service_type) if service_type in SCHEMAS else {
                        "num_ctx": 4096,
                        "num_predict": 1600,
                        "temperature": temperature,
                    },
                    **({"think": False} if model.lower().startswith("qwen3.5") else {}),
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=900 if service_type in SCHEMAS else 240,
            )
            r.raise_for_status()
            raw = r.json()["message"]["content"]
            result = _extract_json(raw)
            return (validate_plan(service_type, result) if service_type in SCHEMAS else result), f"Ollama ({model})", ""

        headers = {"Content-Type": "application/json"}
        if api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"
        r = requests.post(
            f"{base}/chat/completions",
            headers=headers,
            json={
                "model": model,
                "temperature": temperature,
                "max_tokens": 4096 if service_type in SCHEMAS else 1600,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=240,
        )
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]
        result = _extract_json(raw)
        return (validate_plan(service_type, result) if service_type in SCHEMAS else result), f"OSS LLM ({model})", ""
    except Exception as exc:
        if service_type in SCHEMAS:
            raise RuntimeError(f"Media planning failed ({exc}); verify model is installed or retry") from exc
        warning = f"OSS LLM ({model}) unreachable or failed ({exc}); used built-in Python fallback."
        return _heuristic_fallback(service_type, sources), "Python Fallback", warning
