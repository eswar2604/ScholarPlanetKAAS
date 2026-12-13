from typing import Any, Dict, List, Optional
import base64
import os

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from db import (
    SERVICE_CONFIGS,
    TIER_CAPS,
    add_source,
    deduct_credits,
    evaluate_policy_risk,
    get_balance,
    init_db,
    list_applications,
    list_sources,
    list_transactions,
    sanction_application,
    submit_application,
)
from llm_client import generate_with_oss_llm
from media_generators import build_podcast_mp3, build_pptx_bytes, build_video_mp4
from pdf_parser import extract_text_from_upload

init_db()

app = FastAPI(
    title="Scholar Planet — Multi-Org KaaS & Credits Sanctioner API",
    version="1.0.0",
    description=(
        "B2B Knowledge-as-a-Service API for external organizations to ingest sources, "
        "generate Notes, Keynotes (.pptx), MCQs, PPT-to-Video (.mp4), and Podcasts (.mp3), "
        "and manage credit applications & sanctions."
    ),
)

# Demo Org API Keys (replace with DB-backed key store in production)
ORG_API_KEYS: Dict[str, Dict[str, str]] = {
    "sp_org_demo_key_123": {"org_id": "ORG-DEMO-01", "org_name": "Partner University", "role": "org_user"},
    "sp_sanctioner_admin_999": {"org_id": "ORG-SP-ADMIN", "org_name": "SP KnowSphere Governance", "role": "sanctioner"},
}


def require_org_auth(x_api_key: str = Header(..., alias="X-API-Key")) -> Dict[str, str]:
    org = ORG_API_KEYS.get(x_api_key)
    if not org:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")
    return org


def require_sanctioner(org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, str]:
    if org.get("role") != "sanctioner":
        raise HTTPException(status_code=403, detail="Sanctioner role required for this endpoint")
    return org


class TextSourceRequest(BaseModel):
    title: str
    content: str


class GenerateRequest(BaseModel):
    source_ids: List[str] = Field(..., min_length=1)
    llm_provider: str = Field(default="ollama", description="google-ai | ollama | openai-compatible | heuristic")
    llm_endpoint: str = Field(default_factory=lambda: os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434"))
    llm_model: str = Field(default="qwen2.5:1.5b")
    llm_api_key: str = Field(default="", description="Required for google-ai or hosted OSS endpoints")
    include_binary_base64: bool = Field(
        default=False,
        description="If true, returns base64-encoded .pptx / .mp4 / .mp3 binary in response.",
    )


class WorkloadPlan(BaseModel):
    notes: int = 0
    keynotes: int = 0
    mcqs: int = 0
    video: int = 0
    podcast: int = 0


class CreditApplicationRequest(BaseModel):
    applicant_name: str
    organization: str
    department: str
    email: str
    tier: str = Field(default="Academic", description="Individual | Academic | Startup | Enterprise")
    workload: WorkloadPlan
    justification: str
    validity_days: int = 60


class SanctionDecisionRequest(BaseModel):
    decision: str = Field(..., description="approved | partial | rejected")
    sanctioned_credits: int = 0
    remarks: str = ""
    validity_days: int = 60


@app.get("/v1/health", tags=["System"])
def health_check() -> Dict[str, Any]:
    return {"status": "ok", "service": "Scholar Planet API", "services": list(SERVICE_CONFIGS.keys())}


# ---------------- SOURCES ----------------
@app.get("/v1/sources", tags=["Sources"])
def api_list_sources(org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return {"org": org["org_name"], "sources": list_sources()}


@app.post("/v1/sources/text", tags=["Sources"])
def api_add_text_source(
    payload: TextSourceRequest, org: Dict[str, str] = Depends(require_org_auth)
) -> Dict[str, Any]:
    src_id = f"src-api-{abs(hash(payload.title)) % 1000000}"
    wc = len(payload.content.split())
    add_source(src_id, payload.title, "text", payload.content, wc)
    return {"source_id": src_id, "title": payload.title, "word_count": wc, "org": org["org_id"]}


@app.post("/v1/sources/upload", tags=["Sources"])
async def api_upload_source(
    file: UploadFile = File(...), org: Dict[str, str] = Depends(require_org_auth)
) -> Dict[str, Any]:
    raw = await file.read()
    text, wc, pages = extract_text_from_upload(file.filename or "document.pdf", raw)
    src_id = f"src-pdf-{abs(hash(file.filename or 'doc')) % 1000000}"
    src_type = "pdf" if (file.filename or "").lower().endswith(".pdf") else "text"
    add_source(src_id, file.filename or "uploaded.pdf", src_type, text, wc)
    return {
        "source_id": src_id,
        "filename": file.filename,
        "word_count": wc,
        "pages": pages,
        "org": org["org_id"],
    }


# ---------------- KAAS GENERATION ----------------
def _run_kaas_pipeline(service_type: str, req: GenerateRequest) -> Dict[str, Any]:
    cfg = SERVICE_CONFIGS[service_type]
    bal = get_balance()
    if bal < cfg["cost"]:
        raise HTTPException(
            status_code=402,
            detail=f"Insufficient credits: need {cfg['cost']}, available {bal}. Apply via POST /v1/credits/apply.",
        )

    all_sources = {s["id"]: s for s in list_sources()}
    selected = [all_sources[sid] for sid in req.source_ids if sid in all_sources]
    if not selected:
        raise HTTPException(status_code=404, detail="No matching source_ids found")

    try:
        data, engine_label, warning = generate_with_oss_llm(
            service_type, selected, req.llm_provider, req.llm_endpoint, req.llm_model, req.llm_api_key
        )

        binary_b64: Optional[str] = None
        mime_type: Optional[str] = None
        primary_title = selected[0]["title"].rsplit(".", 1)[0]

        if req.include_binary_base64:
            if service_type == "keynotes":
                raw_bytes = build_pptx_bytes(primary_title, data.get("slides", []))
                binary_b64 = base64.b64encode(raw_bytes).decode("ascii")
                mime_type = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            elif service_type == "video":
                raw_bytes = build_video_mp4(data.get("scenes", []))
                if raw_bytes:
                    binary_b64 = base64.b64encode(raw_bytes).decode("ascii")
                    mime_type = "video/mp4"
            elif service_type == "podcast":
                raw_bytes = build_podcast_mp3(data.get("turns", []))
                if raw_bytes:
                    binary_b64 = base64.b64encode(raw_bytes).decode("ascii")
                    mime_type = "audio/mpeg"

    except Exception as exc:
        raise HTTPException(status_code=502, detail="Media planning or rendering failed; no credits deducted") from exc

    new_bal = deduct_credits(
        cfg["cost"], f"API {cfg['name']} ({selected[0]['title']})", service_type
    )

    resp: Dict[str, Any] = {
        "service": service_type,
        "engine": engine_label,
        "warning": warning or None,
        "credits_charged": cfg["cost"],
        "balance_remaining": new_bal,
        "data": data,
    }
    if binary_b64:
        resp["artifact_mime"] = mime_type
        resp["artifact_base64"] = binary_b64
    return resp


@app.post("/v1/kaas/notes", tags=["KaaS Generation"])
def api_generate_notes(req: GenerateRequest, _: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run_kaas_pipeline("notes", req)


@app.post("/v1/kaas/keynotes", tags=["KaaS Generation"])
def api_generate_keynotes(req: GenerateRequest, _: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run_kaas_pipeline("keynotes", req)


@app.post("/v1/kaas/mcqs", tags=["KaaS Generation"])
def api_generate_mcqs(req: GenerateRequest, _: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run_kaas_pipeline("mcqs", req)


@app.post("/v1/kaas/video", tags=["KaaS Generation"])
def api_generate_video(req: GenerateRequest, _: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run_kaas_pipeline("video", req)


@app.post("/v1/kaas/podcast", tags=["KaaS Generation"])
def api_generate_podcast(req: GenerateRequest, _: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return _run_kaas_pipeline("podcast", req)


# ---------------- CREDITS & SANCTIONER ----------------
@app.get("/v1/credits/balance", tags=["Credits & Sanctioner"])
def api_get_balance(org: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return {"org": org["org_name"], "balance": get_balance(), "tier_caps": TIER_CAPS}


@app.post("/v1/credits/apply", tags=["Credits & Sanctioner"])
def api_apply_credits(
    req: CreditApplicationRequest, _: Dict[str, str] = Depends(require_org_auth)
) -> Dict[str, Any]:
    if req.tier not in TIER_CAPS:
        raise HTTPException(status_code=400, detail=f"Invalid tier. Choose from {list(TIER_CAPS.keys())}")
    wl = req.workload.model_dump()
    requested = (
        wl["notes"] * 10
        + wl["keynotes"] * 25
        + wl["mcqs"] * 15
        + wl["video"] * 60
        + wl["podcast"] * 45
    )
    if requested <= 0:
        raise HTTPException(status_code=400, detail="Requested workload must total > 0 credits")

    app_id = submit_application(
        req.applicant_name,
        req.organization,
        req.department,
        req.email,
        req.tier,
        wl,
        requested,
        req.justification,
        req.validity_days,
    )
    return {
        "application_id": app_id,
        "status": "pending",
        "requested_credits": requested,
        "policy_precheck": evaluate_policy_risk(req.tier, requested),
    }


@app.get("/v1/credits/applications", tags=["Credits & Sanctioner"])
def api_list_applications(_: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return {"applications": list_applications()}


@app.post("/v1/credits/sanction/{app_id}", tags=["Credits & Sanctioner"])
def api_sanction_application(
    app_id: str,
    req: SanctionDecisionRequest,
    _: Dict[str, str] = Depends(require_sanctioner),
) -> Dict[str, Any]:
    if req.decision not in {"approved", "partial", "rejected"}:
        raise HTTPException(status_code=400, detail="decision must be approved, partial, or rejected")
    new_bal = sanction_application(
        app_id, req.decision, req.sanctioned_credits, req.remarks, req.validity_days
    )
    return {"application_id": app_id, "decision": req.decision, "new_balance": new_bal}


@app.get("/v1/credits/ledger", tags=["Credits & Sanctioner"])
def api_get_ledger(_: Dict[str, str] = Depends(require_org_auth)) -> Dict[str, Any]:
    return {"balance": get_balance(), "transactions": list_transactions()}
