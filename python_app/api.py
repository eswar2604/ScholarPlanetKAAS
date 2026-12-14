"""Public API for partner organisations. Each organisation sees only its own sources and credits."""
import base64
import hmac
import json
import os
from contextlib import asynccontextmanager
from threading import BoundedSemaphore
from typing import Any, Dict, List, Literal, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

import db
import studio
from db import SERVICE_CONFIGS, TIER_CAPS
from llm_client import EngineError
from pdf_parser import MAX_BYTES, SourceError, extract_text_from_upload


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title="Scholar Planet KaaS API",
    version="1.1.0",
    description=(
        "Send Scholar Planet your material and get back notes, slide decks (.pptx), quizzes, videos (.mp4) and "
        "podcasts (.mp3). Authenticate with the X-API-Key header."
    ),
    lifespan=lifespan,
)

# Anyone can read this key in the repository, so it only exists when demo access is switched on,
# and it can never review credit requests.
DEMO_KEYS = {"sp_org_demo_key_123": {"org_id": "ORG-DEMO-01", "org_name": "Partner University", "role": "org_user"}}

_generating = BoundedSemaphore(int(os.getenv("KAAS_API_WORKERS", "1")))


def _org_keys() -> Dict[str, Dict[str, str]]:
    """KAAS_ORG_KEYS is JSON: {"<secret>": {"org_id": "...", "org_name": "...", "role": "org_user" | "sanctioner"}}"""
    keys = json.loads(os.getenv("KAAS_ORG_KEYS", "{}") or "{}")
    return {**keys, **(DEMO_KEYS if os.getenv("KAAS_DEMO_LOGIN", "1") == "1" else {})}


def require_org_auth(x_api_key: str = Header("", alias="X-API-Key")) -> Dict[str, str]:
    for key, org in _org_keys().items():
        if hmac.compare_digest(key.encode(), x_api_key.encode()):
            return org
    raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


def require_sanctioner(org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, str]:
    if org.get("role") != "sanctioner":
        raise HTTPException(status_code=403, detail="Sanctioner role required for this endpoint")
    return org


class TextSourceRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=400_000)


class GenerateRequest(BaseModel):
    source_ids: List[str] = Field(..., min_length=1, max_length=10)
    include_binary_base64: bool = Field(
        default=False, description="If true, the .pptx, .mp4 or .mp3 is returned base64-encoded in the response."
    )


class WorkloadPlan(BaseModel):
    notes: int = Field(0, ge=0)
    keynotes: int = Field(0, ge=0)
    mcqs: int = Field(0, ge=0)
    video: int = Field(0, ge=0)
    podcast: int = Field(0, ge=0)


class CreditApplicationRequest(BaseModel):
    applicant_name: str = Field(min_length=1, max_length=200)
    organization: str = Field(min_length=1, max_length=200)
    department: str = Field(default="", max_length=200)
    email: str = Field(min_length=3, max_length=200)
    tier: Literal["Individual", "Academic", "Startup", "Enterprise"] = "Academic"
    workload: WorkloadPlan
    justification: str = Field(min_length=1, max_length=2000)
    validity_days: int = Field(default=60, ge=1, le=365)


class SanctionDecisionRequest(BaseModel):
    decision: Literal["approved", "partial", "rejected"]
    sanctioned_credits: int = Field(default=0, ge=0, description="Only used for a partial approval")
    remarks: str = Field(default="", max_length=1000)
    validity_days: int = Field(default=60, ge=1, le=365)


@app.get("/v1/health", tags=["System"])
def health_check() -> Dict[str, Any]:
    return {"status": "ok", "service": "Scholar Planet API", "services": list(SERVICE_CONFIGS)}


# ---------------------------------------------------------------- sources

@app.get("/v1/sources", tags=["Sources"])
def api_list_sources(org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return {"org": org["org_name"], "sources": db.list_sources(org["org_id"])}


@app.post("/v1/sources/text", tags=["Sources"])
def api_add_text_source(payload: TextSourceRequest, org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    source = db.add_source(org["org_id"], payload.title, "text", payload.content)
    return {"source_id": source["id"], "title": source["title"], "word_count": source["word_count"], "org": org["org_id"]}


@app.post("/v1/sources/upload", tags=["Sources"])
async def api_upload_source(
    file: UploadFile = File(...), org: Dict[str, str] = Depends(require_org_auth)
) -> Dict[str, Any]:
    raw = await file.read(MAX_BYTES + 1)
    name = file.filename or "document.pdf"
    try:
        result = await run_in_threadpool(extract_text_from_upload, name, raw, db.get_ai_settings())
    except SourceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    kind = "pdf" if name.lower().endswith(".pdf") else "text"
    source = db.add_source(org["org_id"], name, kind, result.text, result.pages, result.note)
    return {
        "source_id": source["id"], "filename": name, "word_count": source["word_count"],
        "pages": result.pages, "note": result.note or None, "org": org["org_id"],
    }


# ---------------------------------------------------------------- generation

def _run(service_type: str, req: GenerateRequest, org: Dict[str, str]) -> Dict[str, Any]:
    owner, service = org["org_id"], SERVICE_CONFIGS[service_type]
    balance = db.get_balance(owner)
    if balance < service["cost"]:
        raise HTTPException(
            status_code=402,
            detail=f"Insufficient credits: need {service['cost']}, available {balance}. Apply via POST /v1/credits/apply.",
        )
    sources = [s for s in (db.get_source(owner, i) for i in dict.fromkeys(req.source_ids)) if s]
    if not sources:
        raise HTTPException(status_code=404, detail="No matching source_ids found")
    if not _generating.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="Another request is being generated. Retry shortly.", headers={"Retry-After": "20"})
    try:
        made = studio.make(service_type, sources)
    except EngineError as exc:
        raise HTTPException(status_code=502, detail=f"{exc} No credits were deducted.") from exc
    except Exception as exc:
        studio.log.exception("API generation failed")
        raise HTTPException(status_code=502, detail="Rendering failed. No credits were deducted.") from exc
    finally:
        _generating.release()
    try:
        remaining = db.deduct_credits(owner, service["cost"], f"API {service['name']}: {made.title}", service_type)
    except db.InsufficientCredits as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    response: Dict[str, Any] = {
        "service": service_type, "engine": made.engine, "credits_charged": service["cost"],
        "balance_remaining": remaining, "data": made.data,
    }
    if made.file and req.include_binary_base64:
        response["artifact_mime"] = studio.MIME[made.extension]
        response["artifact_base64"] = base64.b64encode(made.file).decode("ascii")
    return response


@app.post("/v1/kaas/notes", tags=["Generation"])
def api_generate_notes(req: GenerateRequest, org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run("notes", req, org)


@app.post("/v1/kaas/keynotes", tags=["Generation"])
def api_generate_keynotes(req: GenerateRequest, org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run("keynotes", req, org)


@app.post("/v1/kaas/mcqs", tags=["Generation"])
def api_generate_mcqs(req: GenerateRequest, org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run("mcqs", req, org)


@app.post("/v1/kaas/video", tags=["Generation"])
def api_generate_video(req: GenerateRequest, org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run("video", req, org)


@app.post("/v1/kaas/podcast", tags=["Generation"])
def api_generate_podcast(req: GenerateRequest, org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run("podcast", req, org)


# ---------------------------------------------------------------- credits

def _requests_for(org: Dict[str, str]) -> Optional[str]:
    return None if org["role"] == "sanctioner" else org["org_id"]


@app.get("/v1/credits/balance", tags=["Credits"])
def api_get_balance(org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return {"org": org["org_name"], "balance": db.get_balance(org["org_id"]), "tier_caps": TIER_CAPS}


@app.post("/v1/credits/apply", tags=["Credits"])
def api_apply_credits(req: CreditApplicationRequest, org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    workload = req.workload.model_dump()
    requested = db.workload_cost(workload)
    if requested <= 0:
        raise HTTPException(status_code=400, detail="Requested workload must total > 0 credits")
    app_id = db.submit_application(
        org["org_id"], req.applicant_name, req.organization, req.department, req.email, req.tier, workload,
        req.justification, req.validity_days,
    )
    return {
        "application_id": app_id, "status": "pending", "requested_credits": requested,
        "policy_precheck": db.evaluate_policy_risk(req.tier, requested),
    }


@app.get("/v1/credits/applications", tags=["Credits"])
def api_list_applications(org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return {"applications": db.list_applications(_requests_for(org))}


@app.post("/v1/credits/sanction/{app_id}", tags=["Credits"])
def api_sanction_application(
    app_id: str, req: SanctionDecisionRequest, _: Dict[str, str] = Depends(require_sanctioner)
) -> Dict[str, Any]:
    try:
        balance = db.sanction_application(app_id, req.decision, req.sanctioned_credits, req.remarks, req.validity_days)
    except db.ReviewError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"application_id": app_id, "decision": req.decision, "new_balance": balance}


@app.get("/v1/credits/ledger", tags=["Credits"])
def api_get_ledger(org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return {"balance": db.get_balance(org["org_id"]), "transactions": db.list_transactions(_requests_for(org))}
