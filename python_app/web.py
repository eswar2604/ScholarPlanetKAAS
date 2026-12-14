"""Scholar Planet web app: serves the interface in web/ and the private API behind it.

Run with:  uvicorn web:app --port 8501
The public API for other organisations is separate, in api.py.
"""
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Any, Deque, Dict, List, Literal, Optional
from urllib.parse import quote, urlparse

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
import llm_client
import studio
from pdf_parser import MAX_BYTES, SourceError, extract_text_from_upload

WEB = Path(__file__).parent / "web"
SAMPLES = Path(__file__).parent / "samples"
COOKIE = "sp_session"
MAX_SOURCES = 60
DEMO_LOGIN = os.getenv("KAAS_DEMO_LOGIN", "1") == "1"

Kind = Literal["notes", "keynotes", "mcqs", "video", "podcast"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    db.fail_interrupted_jobs()
    yield


app = FastAPI(title="Scholar Planet", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


# ---------------------------------------------------------------- request handling

@app.middleware("http")
async def guard(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD"} and origin and urlparse(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "This request came from another site."}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif not request.url.path.startswith(("/fonts/", "/img/")):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, exc: RequestValidationError):
    first = exc.errors()[0]
    field = str(first["loc"][-1]).replace("_", " ")
    return JSONResponse({"detail": f"Check “{field}”: {first['msg'].removeprefix('Value error, ').lower()}."}, 422)


class Limiter:
    """At most `count` calls per `seconds` for each key."""

    def __init__(self, count: int, seconds: float):
        self.count, self.seconds = count, seconds
        self.calls: Dict[str, Deque[float]] = defaultdict(deque)
        self.lock = Lock()

    def check(self, key: str, message: str) -> None:
        now = time.monotonic()
        with self.lock:
            calls = self.calls[key]
            while calls and now - calls[0] > self.seconds:
                calls.popleft()
            if len(calls) >= self.count:
                raise HTTPException(429, message)
            calls.append(now)


sign_ins = Limiter(10, 300)
questions = Limiter(15, 60)
answering = BoundedSemaphore(2)


def person(request: Request) -> Dict[str, Any]:
    user = db.session_user(request.cookies.get(COOKIE, ""))
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    return user


def learner(user: Dict[str, Any] = Depends(person)) -> Dict[str, Any]:
    if user["role"] != "user":
        raise HTTPException(403, "Admins review credits and settings. Sign in as a user to make study material.")
    return user


def admin(user: Dict[str, Any] = Depends(person)) -> Dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(403, "This page is for admins.")
    return user


def full_admin(user: Dict[str, Any] = Depends(admin)) -> Dict[str, Any]:
    if user["is_demo"]:
        raise HTTPException(403, "The demo admin can look at these settings but not change them.")
    return user


def found(thing: Any, message: str) -> Any:
    if not thing:
        raise HTTPException(404, message)
    return thing


# ---------------------------------------------------------------- session

class SignIn(BaseModel):
    identifier: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class DemoSignIn(BaseModel):
    role: Literal["user", "admin"]


def _session_view(user: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    balance = db.get_balance(user["user_id"]) if user and user["role"] == "user" else None
    return {"user": user, "balance": balance, "demo_login": DEMO_LOGIN}


def _open_session(request: Request, response: Response, user: Dict[str, Any]) -> Dict[str, Any]:
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, db.create_session(user["user_id"], user["is_demo"]), max_age=db.SESSION_HOURS * 3600,
                        httponly=True, samesite="lax", secure=secure, path="/")
    return _session_view(user)


@app.get("/api/session")
def read_session(request: Request):
    return _session_view(db.session_user(request.cookies.get(COOKIE, "")))


@app.post("/api/session")
def sign_in(body: SignIn, request: Request, response: Response):
    sign_ins.check(body.identifier.strip().lower(), "Too many attempts. Wait five minutes and try again.")
    user = db.authenticate_user(body.identifier, body.password)
    if not user:
        raise HTTPException(401, "That ID and password don't match an account.")
    return _open_session(request, response, user)


@app.post("/api/session/demo")
def demo_sign_in(body: DemoSignIn, request: Request, response: Response):
    if not DEMO_LOGIN:
        raise HTTPException(404, "Demo accounts are turned off here.")
    return _open_session(request, response, found(db.demo_user(body.role), "The demo account is turned off."))


@app.delete("/api/session")
def sign_out(request: Request, response: Response):
    db.end_session(request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


# ---------------------------------------------------------------- studio

def _source_card(source: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in source.items() if k not in {"content", "owner"}}


def _item_card(item: Dict[str, Any]) -> Dict[str, Any]:
    data, kind = item["data"], item["kind"]
    card = {k: item[k] for k in ("id", "kind", "title", "source_titles", "cost", "created_at")}
    if kind == "notes":
        card["size"] = f"{len(data['keyTakeaways'])} key points"
    elif kind == "mcqs":
        card["size"] = f"{len(data['questions'])} questions"
    elif kind == "keynotes":
        card["size"] = f"{len(data['slides'])} slides"
    else:
        seconds = int((data.get("scenes") or data.get("turns"))[-1].get("end", 0))
        card["size"] = f"{seconds // 60}:{seconds % 60:02d}"
    return card


@app.get("/api/studio")
def read_studio(user=Depends(learner)):
    owner = user["user_id"]
    return {
        "balance": db.get_balance(owner),
        "sources": [_source_card(s) for s in db.list_sources(owner)],
        "items": [_item_card(a) for a in db.list_artifacts(owner)],
        "jobs": db.active_jobs(owner),
        "services": list(db.SERVICE_CONFIGS.values()),
        "max_upload_mb": MAX_BYTES // 1024 // 1024,
    }


class TextSource(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=400_000)


def _room_for_source(owner: str) -> None:
    if len(db.list_sources(owner)) >= MAX_SOURCES:
        raise HTTPException(409, f"You have {MAX_SOURCES} sources, which is the limit. Delete one to add another.")


def _checked_text(content: str):
    try:
        return extract_text_from_upload("pasted.txt", content.encode())
    except SourceError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/sources", status_code=201)
async def upload_source(file: UploadFile = File(...), user=Depends(learner)):
    _room_for_source(user["user_id"])
    raw = await file.read(MAX_BYTES + 1)
    name = Path((file.filename or "Untitled").replace("\\", "/")).name[:200]
    ai = db.get_ai_settings()
    try:
        result = await run_in_threadpool(extract_text_from_upload, name, raw, ai)
    except SourceError as exc:
        raise HTTPException(422, str(exc)) from exc
    kind = "pdf" if name.lower().endswith(".pdf") else "text"
    return _source_card(db.add_source(user["user_id"], name, kind, result.text, result.pages, result.note))


@app.post("/api/sources/text", status_code=201)
def paste_source(body: TextSource, user=Depends(learner)):
    _room_for_source(user["user_id"])
    result = _checked_text(body.content)
    return _source_card(db.add_source(user["user_id"], body.title, "text", result.text, 1, result.note))


@app.post("/api/sources/sample", status_code=201)
def add_sample(user=Depends(learner)):
    _room_for_source(user["user_id"])
    sample = SAMPLES / "The Water Cycle.txt"
    text = sample.read_text(encoding="utf-8")
    return _source_card(db.add_source(user["user_id"], sample.stem, "text", text, text.count("[Page ")))


@app.get("/api/sources/{source_id}")
def read_source(source_id: str, user=Depends(learner)):
    source = found(db.get_source(user["user_id"], source_id), "This source was deleted.")
    return {**_source_card(source), "content": source["content"]}


@app.put("/api/sources/{source_id}")
def edit_source(source_id: str, body: TextSource, user=Depends(learner)):
    result = _checked_text(body.content)
    found(db.update_source(user["user_id"], source_id, body.title, result.text), "This source was deleted.")
    return read_source(source_id, user)


@app.delete("/api/sources/{source_id}")
def remove_source(source_id: str, user=Depends(learner)):
    found(db.delete_source(user["user_id"], source_id), "This source was already deleted.")
    return {"ok": True}


class JobRequest(BaseModel):
    kind: Kind
    source_ids: List[str] = Field(min_length=1, max_length=10)


@app.post("/api/jobs", status_code=202)
def start_job(body: JobRequest, user=Depends(learner)):
    owner = user["user_id"]
    ids = [i for i in dict.fromkeys(body.source_ids) if db.get_source(owner, i)]
    found(ids, "Those sources were deleted. Choose another.")
    try:
        return studio.submit(owner, body.kind, ids)
    except db.InsufficientCredits as exc:
        raise HTTPException(402, f"{exc} Request more on the Credits page.") from exc
    except studio.Busy as exc:
        raise HTTPException(429, str(exc)) from exc


@app.get("/api/jobs/{job_id}")
def read_job(job_id: str, user=Depends(learner)):
    return found(db.get_job(user["user_id"], job_id), "That job no longer exists.")


# ---------------------------------------------------------------- finished items

@app.get("/api/items/{item_id}")
def read_item(item_id: str, user=Depends(learner)):
    item = found(db.get_artifact(user["user_id"], item_id), "This was deleted.")
    item.pop("owner")
    return {**item, "size": _item_card(item)["size"]}


@app.delete("/api/items/{item_id}")
def remove_item(item_id: str, user=Depends(learner)):
    found(db.delete_artifact(user["user_id"], item_id), "This was already deleted.")
    return {"ok": True}


def _file_name(item: Dict[str, Any], extension: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n]+', " ", item["title"]).strip()[:80] + "." + extension


@app.get("/api/items/{item_id}/file")
def read_file(item_id: str, download: bool = False, user=Depends(learner)):
    item = found(db.get_artifact(user["user_id"], item_id), "This was deleted.")
    if item["kind"] == "notes":
        disposition = f"attachment; filename*=UTF-8''{quote(_file_name(item, 'md'))}"
        return PlainTextResponse(_notes_markdown(item), media_type="text/markdown", headers={"Content-Disposition": disposition})
    path = db.MEDIA_DIR / (item["file_name"] or "missing")
    if not item["file_name"] or not path.is_file():
        raise HTTPException(404, "There is no file for this.")
    extension = path.suffix[1:]
    return FileResponse(path, media_type=studio.MIME[extension], filename=_file_name(item, extension),
                        content_disposition_type="attachment" if download else "inline")


def _notes_markdown(item: Dict[str, Any]) -> str:
    data = item["data"]

    def page(ref: Optional[Dict[str, Any]]) -> str:
        return f" ({ref['source_title']}, page {ref['page']})" if ref else ""

    lines = [f"# {item['title']}", "", data["summary"], "", "## Key points", ""]
    lines += [f"- {point['text']}{page(point['ref'])}" for point in data["keyTakeaways"]]
    if data["glossary"]:
        lines += ["", "## Glossary", ""] + [f"**{g['term']}:** {g['definition']}  " for g in data["glossary"]]
    return "\n".join(lines) + "\n"


@app.get("/api/items/{item_id}/captions.vtt")
def read_captions(item_id: str, user=Depends(learner)):
    item = found(db.get_artifact(user["user_id"], item_id), "This was deleted.")
    if item["kind"] != "video":
        raise HTTPException(404, "Only videos have captions.")

    def clock(seconds: float) -> str:
        return f"{int(seconds // 3600):02d}:{int(seconds // 60 % 60):02d}:{seconds % 60:06.3f}"

    cues = ["WEBVTT", ""]
    for scene in item["data"]["scenes"]:
        words = scene["narration"].split()
        chunks = [" ".join(words[i : i + 11]) for i in range(0, len(words), 11)]
        begin, length = scene["start"] + 0.35, scene["end"] - scene["start"] - 0.85
        total, spoken = max(1, sum(map(len, chunks))), 0
        for chunk in chunks:
            start, spoken = begin + length * spoken / total, spoken + len(chunk)
            cues += [f"{clock(start)} --> {clock(begin + length * spoken / total)}", chunk.replace("-->", "to"), ""]
    return PlainTextResponse("\n".join(cues), media_type="text/vtt")


# ---------------------------------------------------------------- ask

class Exchange(BaseModel):
    question: str = Field(max_length=600)
    answer: str = Field(max_length=3000)


class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=600)
    source_ids: List[str] = Field(min_length=1, max_length=10)
    history: List[Exchange] = Field(default_factory=list, max_length=10)


@app.post("/api/ask")
def ask(body: Ask, user=Depends(learner)):
    questions.check(user["user_id"], "That's a lot of questions at once. Wait a minute and ask again.")
    sources = [s for s in (db.get_source(user["user_id"], i) for i in body.source_ids) if s]
    found(sources, "Those sources were deleted. Choose another.")
    if not answering.acquire(timeout=30):
        raise HTTPException(429, "Scholar Planet is busy right now. Ask again in a minute.")
    try:
        return llm_client.answer_question(body.question, [h.model_dump() for h in body.history], sources, db.get_ai_settings())
    except llm_client.EngineError as exc:
        raise HTTPException(502, str(exc)) from exc
    finally:
        answering.release()


# ---------------------------------------------------------------- credits

class Workload(BaseModel):
    notes: int = Field(0, ge=0, le=500)
    keynotes: int = Field(0, ge=0, le=500)
    mcqs: int = Field(0, ge=0, le=500)
    video: int = Field(0, ge=0, le=500)
    podcast: int = Field(0, ge=0, le=500)


class CreditRequest(BaseModel):
    organization: str = Field(min_length=1, max_length=200)
    department: str = Field(default="", max_length=200)
    tier: Literal["Individual", "Academic", "Startup", "Enterprise"]
    workload: Workload
    justification: str = Field(min_length=10, max_length=2000)
    validity_days: Literal[30, 60, 90] = 60


@app.get("/api/credits")
def read_credits(user=Depends(learner)):
    owner = user["user_id"]
    return {
        "balance": db.get_balance(owner), "tiers": db.TIER_CAPS, "services": list(db.SERVICE_CONFIGS.values()),
        "requests": db.list_applications(owner), "ledger": db.list_transactions(owner),
    }


@app.post("/api/credits/requests", status_code=201)
def request_credits(body: CreditRequest, user=Depends(learner)):
    workload = body.workload.model_dump()
    if not db.workload_cost(workload):
        raise HTTPException(422, "Add at least one item you plan to make.")
    if sum(1 for a in db.list_applications(user["user_id"]) if a["status"] == "pending") >= 5:
        raise HTTPException(409, "You have five requests waiting. An admin needs to review those first.")
    app_id = db.submit_application(user["user_id"], user["full_name"], body.organization, body.department, user["email"],
                                   body.tier, workload, body.justification, body.validity_days)
    return {"id": app_id}


# ---------------------------------------------------------------- admin

class Decision(BaseModel):
    decision: Literal["approved", "partial", "rejected"]
    credits: int = Field(default=0, ge=0, le=1_000_000)
    remarks: str = Field(default="", max_length=1000)
    validity_days: Literal[30, 60, 90] = 60


class Engine(BaseModel):
    provider: Literal["google-ai", "ollama", "openai-compatible"]
    endpoint: str = Field(default="", max_length=300)
    model: str = Field(min_length=1, max_length=120)
    api_key: Optional[str] = Field(default=None, max_length=400)


class Prompt(BaseModel):
    system_prompt: str = Field(min_length=1, max_length=6000)
    user_template: str = Field(min_length=1, max_length=6000)
    temperature: float = Field(ge=0, le=1)


@app.get("/api/admin/requests")
def admin_requests(_=Depends(admin)):
    rows = db.list_applications()
    return {"requests": [{**r, "policy": db.evaluate_policy_risk(r["tier"], r["requested_credits"])} for r in rows],
            "services": list(db.SERVICE_CONFIGS.values())}


@app.post("/api/admin/requests/{app_id}/decision")
def decide(app_id: str, body: Decision, _=Depends(admin)):
    try:
        db.sanction_application(app_id, body.decision, body.credits, body.remarks.strip(), body.validity_days)
    except db.ReviewError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True}


def _engine_view(ai: Dict[str, Any]) -> Dict[str, Any]:
    """The saved key never goes back to a browser; only whether there is one."""
    return {"provider": ai["provider"], "endpoint": ai["endpoint"], "model": ai["model"], "has_key": bool(ai["api_key"]),
            "updated_at": ai["updated_at"], "providers": llm_client.PROVIDERS, "default_endpoint": db.default_ollama_endpoint()}


def _merged_engine(body: Engine) -> Dict[str, Any]:
    saved = db.get_ai_settings()
    endpoint = llm_client.GOOGLE if body.provider == "google-ai" else body.endpoint.strip()
    if body.provider != "google-ai" and urlparse(endpoint).scheme not in {"http", "https"}:
        raise HTTPException(422, "Enter the server address, starting with http:// or https://.")
    key = (body.api_key or "").strip()
    # A saved key is reused only for the server it was saved for.
    if not key and saved["provider"] == body.provider and saved["endpoint"] == endpoint:
        key = saved["api_key"]
    return {"provider": body.provider, "endpoint": endpoint, "model": body.model.strip(), "api_key": key}


@app.get("/api/admin/engine")
def read_engine(user=Depends(admin)):
    return {**_engine_view(db.get_ai_settings()), "can_edit": not user["is_demo"]}


@app.post("/api/admin/engine/test")
def test_engine(body: Engine, _=Depends(full_admin)):
    ok, models, message = llm_client.test_connection(_merged_engine(body))
    return {"ok": ok, "models": sorted(models)[:80], "message": message}


@app.put("/api/admin/engine")
def save_engine(body: Engine, user=Depends(full_admin)):
    ai = _merged_engine(body)
    db.save_ai_settings(ai["provider"], ai["endpoint"], ai["model"], ai["api_key"])
    return read_engine(user)


@app.get("/api/admin/prompts")
def read_prompts(user=Depends(admin)):
    return {"prompts": [{**p, "is_default": all(p[k] == v for k, v in db.DEFAULT_PROMPTS[p["service_type"]].items())}
                        for p in db.list_prompt_templates()],
            "services": db.SERVICE_CONFIGS, "can_edit": not user["is_demo"]}


@app.put("/api/admin/prompts/{kind}")
def save_prompt(kind: Kind, body: Prompt, user=Depends(full_admin)):
    if "{sources}" not in body.user_template:
        raise HTTPException(422, "Keep {sources} in the instructions. It marks where the study material goes.")
    db.save_prompt_template(kind, body.system_prompt, body.user_template, body.temperature)
    return read_prompts(user)


@app.delete("/api/admin/prompts/{kind}")
def reset_prompt(kind: Kind, user=Depends(full_admin)):
    db.reset_prompt_template(kind)
    return read_prompts(user)


@app.get("/api/admin/ledger")
def admin_ledger(_=Depends(admin)):
    return {"ledger": db.list_transactions()}


# ---------------------------------------------------------------- interface

@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
def unknown_api(path: str):
    raise HTTPException(404, "Nothing here.")


for folder in ("js", "img", "fonts"):
    app.mount(f"/{folder}", StaticFiles(directory=WEB / folder), name=folder)


@app.get("/app.css")
def styles():
    return FileResponse(WEB / "app.css", media_type="text/css")


@app.get("/favicon.ico")
def favicon():
    return FileResponse(WEB / "img" / "mark.png", media_type="image/png")


@app.get("/{path:path}")
def page(path: str):
    """Every other address is a page of the single-page app."""
    return FileResponse(WEB / "index.html", media_type="text/html")
