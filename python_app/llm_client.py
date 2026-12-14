"""Talks to the AI engine an admin has chosen: Google AI, Ollama, or any OpenAI-compatible server."""
import json
import os
import re
from typing import Any, Callable, Dict, List, Tuple

import requests

from db import get_prompt_template
from grounding import SourceIndex, condense, split_pages, terms
from media_director import DIRECTION, REQUESTED, TEXT_ASIDE, clean, local_options, validate_plan

PROVIDERS = {"google-ai": "Google Gemini", "ollama": "Ollama", "openai-compatible": "OpenAI-compatible server"}
GOOGLE = "https://generativelanguage.googleapis.com/v1beta"
SOURCE_BUDGET = int(os.getenv("KAAS_SOURCE_CHARS", "14000"))
# Typical output length in characters, only used to move the progress bar.
EXPECTED = {"notes": 2600, "mcqs": 3200, "keynotes": 3800, "video": 3800, "podcast": 3600}

Progress = Callable[[float], None]


class EngineError(RuntimeError):
    """The AI engine failed. The message is safe to show: it never contains keys or URLs."""


def _explain(exc: Exception, ai: Dict[str, Any]) -> str:
    name = PROVIDERS.get(ai["provider"], "The AI engine")
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        if code in (401, 403) or (code == 400 and ai["provider"] == "google-ai" and "key" in exc.response.text.lower()):
            return f"{name} rejected the API key. An admin needs to update it."
        if code == 404:
            return f"{name} doesn't have the model “{ai['model']}”. An admin needs to choose another."
        if code == 429:
            return f"{name} is over its usage limit right now. Try again in a minute."
        return f"{name} returned an error ({code}). Try again."
    if isinstance(exc, requests.Timeout):
        return f"{name} took too long to answer. Try again with a shorter source."
    if isinstance(exc, requests.RequestException):
        return f"{name} isn't responding. An admin can check it under AI engine."
    return f"{name} gave an unusable answer. Try again."


# ---------------------------------------------------------------- transport

def _call(ai: Dict[str, Any], system: str, user: str, temperature: float, schema: Dict[str, Any] | None,
          options: Dict[str, Any], progress: Progress) -> str:
    provider = ai["provider"]
    if provider == "google-ai":
        config: Dict[str, Any] = {"temperature": temperature}
        if schema and "gemini" in ai["model"].lower():
            config["responseMimeType"] = "application/json"
        body: Dict[str, Any] = {"contents": [{"parts": [{"text": user}]}], "generationConfig": config}
        if "gemini" in ai["model"].lower():
            body["systemInstruction"] = {"parts": [{"text": system}]}
        else:  # Gemma models take no system instruction
            body["contents"][0]["parts"][0]["text"] = f"{system}\n\n{user}"
        # The key goes in a header: in the URL it would show up in logs and error text.
        r = requests.post(f"{GOOGLE}/models/{ai['model']}:generateContent", headers={"x-goog-api-key": ai["api_key"]},
                          json=body, timeout=(10, 120))
        r.raise_for_status()
        return "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])

    base = ai["endpoint"].rstrip("/")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if provider == "ollama":
        payload = {"model": ai["model"], "stream": True, "messages": messages,
                   "options": {**options, "temperature": temperature}}
        if schema:
            payload["format"] = schema
        if ai["model"].lower().startswith("qwen3"):
            payload["think"] = False
        text = ""
        with requests.post(f"{base}/api/chat", json=payload, stream=True, timeout=(10, 600)) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                part = json.loads(line)
                if part.get("error"):
                    raise ValueError(part["error"])
                text += part.get("message", {}).get("content", "")
                progress(len(text))
        return text

    headers = {"Authorization": f"Bearer {ai['api_key']}"} if ai["api_key"] else {}
    r = requests.post(f"{base}/chat/completions", headers=headers, timeout=(10, 300), json={
        "model": ai["model"], "temperature": temperature, "max_tokens": options["num_predict"], "messages": messages})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _json(raw: str) -> Any:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("No JSON object in the answer")
    return json.loads(text[start : end + 1])


# ---------------------------------------------------------------- generation

def _source_block(sources: List[Dict[str, Any]]) -> str:
    share = SOURCE_BUDGET // len(sources)
    return "\n\n".join(f"--- {s['title']} ---\n{condense(s['content'], share)}" for s in sources)


def _coverage(kind: str, sources: List[Dict[str, Any]]) -> str:
    """Small models spend everything on the first page unless the parts are spelled out."""
    parts = [" ".join(p["text"].split("\n")[0].split())[:80] for s in sources for p in split_pages(s["content"])]
    if len(parts) < 2:
        return ""
    if len(parts) > 8:
        return "\n\nCover the material from beginning to end, not only the first pages."
    if kind != "notes":
        listed = "\n".join(f"{i}. {part}" for i, part in enumerate(parts, 1))
        return f"\n\nThe material has {len(parts)} parts. Give each part about equal space, including the last:\n{listed}"
    each = max(1, 8 // len(parts))
    listed = "\n".join(
        f"- {part}: keyTakeaways " + " and ".join(str(i * each + n + 1) for n in range(each)) for i, part in enumerate(parts))
    return f"\n\nWrite {each * len(parts)} keyTakeaways, shared out like this so that no part is missed:\n{listed}"


def generate(kind: str, sources: List[Dict[str, Any]], ai: Dict[str, Any], progress: Progress = lambda _: None) -> Dict[str, Any]:
    """Ask the engine for one study aid and return it checked against the sources.

    Raises EngineError rather than substituting filler: a failed job is not charged.
    """
    if ai["provider"] not in PROVIDERS:
        raise EngineError("No AI engine is set up. An admin can choose one under AI engine.")
    if ai["provider"] == "google-ai" and not ai["api_key"]:
        raise EngineError("Google Gemini needs an API key. An admin can add it under AI engine.")
    prompt = get_prompt_template(kind)
    schema = REQUESTED[kind].model_json_schema()
    block, template = _source_block(sources), prompt["user_template"]
    user = template.replace("{sources}", block) if "{sources}" in template else f"{template}\n\nSOURCES:\n{block}"
    user += _coverage(kind, sources) + "\n\nReturn one JSON object that matches this schema:\n" + json.dumps(schema)
    system = f"{prompt['system_prompt']}\n{DIRECTION[kind]}"
    index = SourceIndex(sources)

    failure = "The AI engine gave an unusable answer. Try again."
    for attempt in range(3):
        temperature = min(0.9, float(prompt["temperature"]) + attempt * 0.15)
        try:
            raw = _call(ai, system, user, temperature, schema, local_options(kind),
                        lambda n: progress(min(0.97, n / EXPECTED[kind])))
            data = attach_references(kind, validate_plan(kind, _json(raw)), index)
            if kind == "notes":
                _fill_gaps(data, sources, ai, index)
            return data
        except requests.RequestException as exc:
            raise EngineError(_explain(exc, ai)) from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            # The model answered, but badly: worth another go.
            failure = str(exc) if isinstance(exc, Ungrounded) else _explain(exc, ai)
    raise EngineError(failure)


def _fill_gaps(data: Dict[str, Any], sources: List[Dict[str, Any]], ai: Dict[str, Any], index: SourceIndex) -> None:
    """Small models tend to skip the last pages, so ask again about only the pages with no key point."""
    pages = [(s["id"], p["page"], p["text"]) for s in sources for p in split_pages(s["content"]) if len(p["text"].split()) >= 30]
    points = data["keyTakeaways"]
    covered = {(p["ref"]["source_id"], p["ref"]["page"]) for p in points if p["ref"]}
    missing = [p for p in pages if p[:2] not in covered]
    if not missing or len(pages) > 8:
        return
    schema = {"type": "object", "required": ["keyTakeaways"], "properties": {
        "keyTakeaways": {"type": "array", "minItems": 1, "maxItems": 6, "items": {"type": "string", "maxLength": 300}}}}
    user = (
        f"Write {min(6, 2 * len(missing))} key points on the material below: complete sentences, one fact each.\n\nSOURCES:\n"
        + "\n\n".join(condense(text, 6000 // len(missing)) for _, _, text in missing)
        + '\n\nReturn JSON: {"keyTakeaways": ["..."]}'
    )
    try:
        extra = _json(_call(ai, get_prompt_template("notes")["system_prompt"], user, 0.2, schema, local_options("notes"), lambda _: None))
        texts = clean("notes", extra)["keyTakeaways"]
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        return  # the notes are sound without it
    wanted = {p[:2] for p in missing}
    for text in texts:
        ref = index.find(text)
        if ref and (ref["source_id"], ref["page"]) in wanted and len(points) < 12:
            points.append({"text": text, "ref": ref})
    order = {page[:2]: i for i, page in enumerate(pages)}
    last = 0
    for point in points:  # a point without a page stays next to the one before it
        last = order.get((point["ref"]["source_id"], point["ref"]["page"]), last) if point["ref"] else last
        point["_at"] = last
    points.sort(key=lambda p: p["_at"])
    for point in points:
        del point["_at"]


def _look_alike(options: List[str], answer: str) -> bool:
    """Long options that differ only in a word like "more" or "less": too easy to key wrongly."""
    wanted = terms(answer)
    if len(wanted) < 4 or re.search(r"\d", answer):
        return False
    return any(o != answer and len(wanted & terms(o)) / len(wanted | terms(o)) >= 0.6 for o in options)


class Ungrounded(ValueError):
    pass


def attach_references(kind: str, data: Dict[str, Any], index: SourceIndex) -> Dict[str, Any]:
    """Add the supporting page to each item and drop what the sources do not support."""
    if kind == "notes":
        data["summaryRef"] = index.find(data["summary"], 0.3)
        data["keyTakeaways"] = [{"text": t, "ref": index.find(t)} for t in data["keyTakeaways"]]
        data["glossary"] = [g for g in ({**g, "ref": index.find(f"{g['term']} {g['definition']}", 0.4)} for g in data["glossary"]) if g["ref"]]
        if sum(1 for t in data["keyTakeaways"] if t["ref"]) < 3:
            raise Ungrounded("The AI engine wandered off your material. Try again, or use a stronger model.")
    elif kind == "mcqs":
        kept = []
        for q in data["questions"]:
            answer = q["options"][q["correctIndex"]]
            ref = index.find(f"{q['question']} {answer}", 0.4)
            # The passage that fits the question has to contain the answer, and an explanation
            # that argues for a different option means the model contradicted itself.
            if not ref or not index.supports(answer, ref):
                continue
            named = [o for o in q["options"] if o.lower() in q["explanation"].lower()]
            if (named and answer not in named) or _look_alike(q["options"], answer):
                continue
            kept.append({**q, "ref": ref})
        if len(kept) < 3:
            raise Ungrounded("The AI engine couldn't write enough questions from this material. Add a longer source and try again.")
        data["questions"] = kept
    elif kind == "podcast":
        for turn in data["turns"]:
            turn["ref"] = index.find(turn["text"]) if turn["speaker"] == "Maya" else None
        if sum(1 for turn in data["turns"] if turn["ref"]) < 2:
            raise Ungrounded("The AI engine wandered off your material. Try again, or use a stronger model.")
    else:
        for row in data["slides" if kind == "keynotes" else "scenes"]:
            row["ref"] = index.find(f"{row['title']}. {' '.join(row['bullets'])}", 0.3)
        if sum(1 for row in next(iter(data.values())) if row["ref"]) < 2 and len(next(iter(data.values()))) > 2:
            raise Ungrounded("The AI engine wandered off your material. Try again, or use a stronger model.")
    return data


OVERVIEW = re.compile(
    r"\b(?:summar\w+|overview|main (?:idea|point|topic)s?|key points?|what is (?:this|it) about|(?:this|the) (?:chapter|document|source|text|lesson) about)\b",
    re.IGNORECASE,
)


# "The text does not mention other sources.": a remark about the material, not an answer from it.
ABOUT_TEXT = re.compile(r"(?:^|(?<=[.!?])\s+)The (?:text|facts?|passage|material|sources?) (?:do|does)(?: not|n't)[^.!?]*[.!?]", re.IGNORECASE)


def answer_question(question: str, history: List[Dict[str, str]], sources: List[Dict[str, Any]],
                    ai: Dict[str, Any]) -> Dict[str, Any]:
    """Answer from the sources only, with the passages used."""
    index = SourceIndex(sources)
    if OVERVIEW.search(question):
        facts = _source_block(sources)[:6000]
        system = "You help a student understand their study material. Answer in 2 to 4 plain sentences using only the FACTS."
    else:
        # A follow-up such as "why?" only makes sense together with the question before it.
        follow_up = len(question.split()) <= 4 and history
        passages = index.search(f"{history[-1]['question']} {question}" if follow_up else question)
        if not passages:
            return {"answer": "", "refs": []}
        facts = "\n".join(f"- {p['window']}" for p in passages)
        system = (
            "You help a student understand their study material. Answer the question in 1 to 4 plain sentences using "
            "only the FACTS. If the FACTS say nothing about it, reply exactly: NOT IN SOURCE."
        )
    talk = "".join(f"Student: {h['question']}\nYou: {h['answer']}\n" for h in history[-2:])
    try:
        raw = _call(ai, system, f"FACTS:\n{facts}\n\n{talk}Student: {question}\nYou:", 0.1, None,
                    {**local_options("notes"), "num_predict": 350}, lambda _: None)
    except requests.RequestException as exc:
        raise EngineError(_explain(exc, ai)) from exc
    except (ValueError, KeyError, IndexError) as exc:
        raise EngineError(_explain(exc, ai)) from exc
    answer = TEXT_ASIDE.sub("", re.sub(r"\*\*|^You:\s*", "", raw)).strip()
    answer = ABOUT_TEXT.sub("", answer).strip()
    answer = re.sub(r"^[\s,;:.]+", "", answer)  # what is left of "According to the facts, ..."
    answer = answer[:1].upper() + answer[1:]
    if not answer or "NOT IN SOURCE" in answer.upper():
        return {"answer": "", "refs": []}
    refs, seen = [], set()
    for sentence in re.split(r"(?<=[.!?])\s+", answer):
        ref = index.find(sentence, 0.4)
        if ref and (ref["source_id"], ref["page"], ref["quote"]) not in seen:
            seen.add((ref["source_id"], ref["page"], ref["quote"]))
            refs.append(ref)
    if not refs:
        return {"answer": "", "refs": []}
    return {"answer": answer, "refs": refs[:3]}


# ---------------------------------------------------------------- admin check

def test_connection(ai: Dict[str, Any]) -> Tuple[bool, List[str], str]:
    """Returns (ok, available models, message)."""
    if ai["provider"] == "google-ai" and not ai["api_key"]:
        return False, [], "Enter a Google AI Studio API key first."
    try:
        if ai["provider"] == "google-ai":
            r = requests.get(f"{GOOGLE}/models", headers={"x-goog-api-key": ai["api_key"]}, params={"pageSize": 200}, timeout=10)
            r.raise_for_status()
            models = [m["name"].removeprefix("models/") for m in r.json().get("models", [])
                      if "generateContent" in m.get("supportedGenerationMethods", []) and re.search(r"gemini|gemma", m["name"])]
        elif ai["provider"] == "ollama":
            r = requests.get(f"{ai['endpoint'].rstrip('/')}/api/tags", timeout=6)
            r.raise_for_status()
            models = [m["name"] for m in r.json().get("models", [])]
        else:
            headers = {"Authorization": f"Bearer {ai['api_key']}"} if ai["api_key"] else {}
            r = requests.get(f"{ai['endpoint'].rstrip('/')}/models", headers=headers, timeout=8)
            r.raise_for_status()
            models = [m["id"] for m in r.json().get("data", [])]
    except (requests.RequestException, ValueError, KeyError) as exc:
        return False, [], _explain(exc, ai)
    if ai["model"] and models and ai["model"] not in models:
        return False, models, f"Connected, but “{ai['model']}” isn't available there. Pick one of the models listed."
    return True, models, f"Connected. {len(models)} model{'s' if len(models) != 1 else ''} available."
