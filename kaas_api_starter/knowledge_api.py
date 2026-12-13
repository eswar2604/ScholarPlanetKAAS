"""API-first knowledge lifecycle. Isolated from the legacy Studio."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, Depends, HTTPException, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

app = FastAPI(title="Scholar Planet KaaS | Enterprise Knowledge API", version="0.1.0")
header = APIKeyHeader(name="X-API-Key", auto_error=False)
RECIPES = {
    "employee_onboarding": ["Orientation notes", "Role-specific reference", "Knowledge checks"],
    "compliance_enablement": ["Policy reference", "Knowledge checks", "Review checklist"],
    "product_enablement": ["Product reference", "Support knowledge checks", "Review checklist"],
    "institutional_learning": ["Learning notes", "Knowledge checks", "Review checklist"],
}

def now():
    return datetime.now(timezone.utc).isoformat()

def uid():
    return secrets.token_hex(16)

def fail(status, detail):
    raise HTTPException(status, detail)

def principal(key: str | None = Security(header)):
    try:
        keys = json.loads(os.environ.get("KAAS_API_KEYS", "{}"))
    except ValueError:
        fail(503, "Invalid API key configuration")
    if not isinstance(keys, dict):
        fail(503, "Invalid API key configuration")
    for configured, identity in keys.items():
        if key and hmac.compare_digest(configured.encode(), key.encode()):
            if isinstance(identity, dict) and isinstance(identity.get("tenant"), str) and identity["tenant"] and identity.get("role") in {"editor", "reviewer", "consumer", "admin"}:
                return identity
    fail(401, "Invalid API key")

def roles(*allowed):
    def check(p=Depends(principal)):
        if p["role"] not in allowed and p["role"] != "admin":
            fail(403, "Role not permitted")
        return p
    return check

@contextmanager
def db():
    con = sqlite3.connect(os.environ.get("KAAS_DB", "knowledge_lifecycle.sqlite3"), timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS sources(tenant TEXT NOT NULL,id TEXT NOT NULL,title TEXT NOT NULL,latest INTEGER NOT NULL,PRIMARY KEY(tenant,id));
        CREATE TABLE IF NOT EXISTS versions(tenant TEXT NOT NULL,source_id TEXT NOT NULL,version INTEGER NOT NULL,body TEXT NOT NULL,sha256 TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(tenant,source_id,version),FOREIGN KEY(tenant,source_id) REFERENCES sources(tenant,id));
        CREATE TABLE IF NOT EXISTS packages(tenant TEXT NOT NULL,id TEXT NOT NULL,recipe TEXT NOT NULL,audience TEXT NOT NULL,objective TEXT NOT NULL,status TEXT NOT NULL,content TEXT NOT NULL,created_at TEXT NOT NULL,reviewer_note TEXT,PRIMARY KEY(tenant,id));
        CREATE TABLE IF NOT EXISTS dependencies(tenant TEXT NOT NULL,package_id TEXT NOT NULL,source_id TEXT NOT NULL,version INTEGER NOT NULL,PRIMARY KEY(tenant,package_id,source_id),FOREIGN KEY(tenant,package_id) REFERENCES packages(tenant,id),FOREIGN KEY(tenant,source_id,version) REFERENCES versions(tenant,source_id,version));
        """)
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()

class SourceInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=200000)

class VersionInput(BaseModel):
    text: str = Field(min_length=1, max_length=200000)

class PackageInput(BaseModel):
    recipe: Literal["employee_onboarding", "compliance_enablement", "product_enablement", "institutional_learning"]
    audience: str = Field(min_length=1, max_length=200)
    objective: str = Field(min_length=1, max_length=1000)
    source_ids: list[str] = Field(min_length=1, max_length=10)

class Approval(BaseModel):
    note: str = Field(min_length=1, max_length=2000)

def source(con, tenant, sid):
    row = con.execute("SELECT * FROM sources WHERE tenant=? AND id=?", (tenant, sid)).fetchone()
    if not row:
        fail(404, "Source not found")
    return row

def package(con, tenant, pid):
    row = con.execute("SELECT * FROM packages WHERE tenant=? AND id=?", (tenant, pid)).fetchone()
    if not row:
        fail(404, "Package not found")
    return row

def changes(con, tenant, pid=None):
    q = """SELECT d.package_id,d.source_id,d.version AS used_version,s.latest AS current_version
    FROM dependencies d JOIN sources s ON s.tenant=d.tenant AND s.id=d.source_id
    WHERE d.tenant=? AND d.version!=s.latest"""
    args = [tenant]
    if pid is not None:
        q += " AND d.package_id=?"
        args.append(pid)
    return [dict(r) for r in con.execute(q + " ORDER BY d.package_id,d.source_id", args)]

def view(con, tenant, row):
    out = dict(row)
    out.pop("tenant")
    out["content"] = json.loads(out["content"])
    out["impact"] = changes(con, tenant, row["id"])
    out["stale"] = bool(out["impact"])
    return out

def add_version(con, tenant, sid, version, body):
    if not body.strip():
        fail(422, "Source text is blank")
    digest = hashlib.sha256(body.encode()).hexdigest()
    con.execute("INSERT INTO versions VALUES(?,?,?,?,?,?)", (tenant, sid, version, body, digest, now()))
    return digest

@app.get("/health")
def health():
    return {"status": "ok", "mode": "prototype"}

@app.get("/v1/recipes")
def recipes(p=Depends(roles("editor", "reviewer", "consumer"))):
    return RECIPES

@app.get("/v1/sources")
def list_sources(p=Depends(roles("editor", "reviewer"))):
    with db() as con:
        return [dict(r) for r in con.execute("SELECT id,title,latest FROM sources WHERE tenant=? ORDER BY title,id", (p["tenant"],))]

@app.post("/v1/sources", status_code=201)
def register(req: SourceInput, p=Depends(roles("editor"))):
    t = p["tenant"]
    sid = uid()
    with db() as con:
        con.execute("INSERT INTO sources VALUES(?,?,?,?)", (t, sid, req.title, 1))
        digest = add_version(con, t, sid, 1, req.text)
    return {"id": sid, "version": 1, "sha256": digest}

@app.post("/v1/sources/{source_id}/versions")
def update(source_id: str, req: VersionInput, p=Depends(roles("editor"))):
    t = p["tenant"]
    with db() as con:
        v = source(con, t, source_id)["latest"]
        digest = hashlib.sha256(req.text.encode()).hexdigest()
        old = con.execute("SELECT sha256 FROM versions WHERE tenant=? AND source_id=? AND version=?", (t, source_id, v)).fetchone()
        if old["sha256"] != digest:
            v += 1
            add_version(con, t, source_id, v, req.text)
            con.execute("UPDATE sources SET latest=? WHERE tenant=? AND id=?", (v, t, source_id))
        impacted = [x for x in changes(con, t) if x["source_id"] == source_id]
    return {"id": source_id, "version": v, "sha256": digest, "impacted_packages": impacted}

@app.get("/v1/impact")
def impact(p=Depends(roles("editor", "reviewer"))):
    with db() as con:
        return {"dependencies": changes(con, p["tenant"])}

def extractive_draft(req, snapshots):
    """Exact excerpts only; integration point for future validated AI generators."""
    terms = set(re.findall(r"\w+", (req.objective + " " + req.audience).lower()))
    excerpts = []
    for s in snapshots:
        candidates = []
        for m in re.finditer(r"[^\n]+", s["body"]):
            for start in range(m.start(), m.end(), 700):
                end = min(start + 700, m.end())
                text = s["body"][start:end]
                score = len(terms & set(re.findall(r"\w+", text.lower())))
                if text.strip():
                    candidates.append((score, start, end, text))
        for score, start, end, text in sorted(candidates, key=lambda x: (-x[0], x[1]))[:3]:
            excerpts.append({"id": uid(), "text": text, "source_id": s["source_id"], "version": s["version"], "start": start, "end": end, "sha256": s["sha256"], "keyword_matches": score})
    if not excerpts:
        fail(422, "No usable source evidence")
    return {
        "generation_mode": "extractive_draft",
        "recipe_sections": RECIPES[req.recipe],
        "evidence": excerpts,
        "assets": [
            {"type": "reference_notes", "items": [{"text": e["text"], "evidence_id": e["id"]} for e in excerpts]},
            {"type": "workbook", "items": [{"prompt": "Explain this source passage and its relevance to the objective.", "evidence_id": e["id"]} for e in excerpts]},
            {"type": "review_checklist", "items": ["Verify audience relevance", "Verify source accuracy", "Approve before publishing"]},
        ],
        "not_generated": ["mcq", "video", "simulation"],
        "requires_human_review": True,
    }

@app.post("/v1/packages", status_code=201)
def create(req: PackageInput, p=Depends(roles("editor"))):
    t = p["tenant"]
    pid = uid()
    with db() as con:
        snapshots = []
        for sid in dict.fromkeys(req.source_ids):
            s = source(con, t, sid)
            snapshots.append(dict(con.execute("SELECT * FROM versions WHERE tenant=? AND source_id=? AND version=?", (t, sid, s["latest"])).fetchone()))
        content = extractive_draft(req, snapshots)
        con.execute("INSERT INTO packages VALUES(?,?,?,?,?,?,?,?,?)", (t, pid, req.recipe, req.audience, req.objective, "draft", json.dumps(content), now(), None))
        con.executemany("INSERT INTO dependencies VALUES(?,?,?,?)", [(t, pid, s["source_id"], s["version"]) for s in snapshots])
        return view(con, t, package(con, t, pid))

@app.get("/v1/packages")
def list_packages(p=Depends(roles("editor", "reviewer"))):
    t = p["tenant"]
    with db() as con:
        rows = con.execute("SELECT * FROM packages WHERE tenant=? ORDER BY created_at DESC LIMIT 100", (t,)).fetchall()
        return [{"id": r["id"], "recipe": r["recipe"], "objective": r["objective"], "status": r["status"], "stale": bool(changes(con, t, r["id"]))} for r in rows]

@app.get("/v1/packages/{package_id}")
def get_package(package_id: str, p=Depends(roles("editor", "reviewer"))):
    with db() as con:
        return view(con, p["tenant"], package(con, p["tenant"], package_id))

@app.post("/v1/packages/{package_id}/approve")
def approve(package_id: str, req: Approval, p=Depends(roles("reviewer"))):
    t = p["tenant"]
    if not req.note.strip():
        fail(422, "Review note is blank")
    with db() as con:
        row = package(con, t, package_id)
        if row["status"] != "draft" or changes(con, t, package_id):
            fail(409, "Only current drafts can be approved")
        con.execute("UPDATE packages SET status=?,reviewer_note=? WHERE tenant=? AND id=?", ("approved", req.note, t, package_id))
        return view(con, t, package(con, t, package_id))

@app.post("/v1/packages/{package_id}/publish")
def publish(package_id: str, p=Depends(roles("reviewer"))):
    t = p["tenant"]
    with db() as con:
        row = package(con, t, package_id)
        if row["status"] != "approved" or changes(con, t, package_id):
            fail(409, "Only current approved packages can be published")
        con.execute("UPDATE packages SET status=? WHERE tenant=? AND id=?", ("published", t, package_id))
        return view(con, t, package(con, t, package_id))

@app.get("/v1/published/{package_id}")
def published(package_id: str, p=Depends(roles("consumer", "editor", "reviewer"))):
    t = p["tenant"]
    with db() as con:
        row = package(con, t, package_id)
        if row["status"] != "published":
            fail(404, "Published package not found")
        if changes(con, t, package_id):
            fail(409, "Source updated; publication suspended pending replacement")
        result = view(con, t, row)
        result.pop("reviewer_note", None)
        return result


# Media previews are intentionally not published assets. Only an editor/reviewer
# can generate them; no customer-controlled URLs, paths or model names.
from pathlib import Path
from threading import BoundedSemaphore
import sys
from fastapi.responses import Response

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_media_lock = BoundedSemaphore(1)

@app.post("/v1/packages/{package_id}/media-preview/{kind}")
def media_preview(package_id: str, kind: Literal["keynotes", "video", "podcast"],
                  p=Depends(roles("editor", "reviewer"))):
    t = p["tenant"]
    with db() as con:
        row = package(con, t, package_id)
        if changes(con, t, package_id):
            fail(409, "Source changed; create a replacement package")
        evidence = json.loads(row["content"])["evidence"]
        audience, objective = row["audience"], row["objective"]
    if not _media_lock.acquire(blocking=False):
        fail(429, "CPU media worker is busy; retry later")
    try:
        from python_app.media_director import plan_from_evidence
        from python_app.media_generators import build_pptx_bytes, build_video_mp4, build_podcast_mp3
        # Audio may leave the VM if an online provider is explicitly configured.
        if kind != "keynotes" and os.getenv("KAAS_TTS_PROVIDER", "kokoro") != "kokoro" and os.getenv("KAAS_ALLOW_EXTERNAL_TTS") != "1":
            fail(503, "External TTS disabled for enterprise previews")
        plan = plan_from_evidence(kind, evidence, audience, objective)
        if kind == "keynotes":
            data = build_pptx_bytes(objective, plan["slides"])
            mime, extension = "application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"
        elif kind == "video":
            data = build_video_mp4(plan["scenes"])
            mime, extension = "video/mp4", "mp4"
        else:
            data = build_podcast_mp3(plan["turns"])
            mime, extension = "audio/mpeg", "mp3"
        # A source could have been updated while the preview was rendering.
        with db() as con:
            if changes(con, t, package_id):
                fail(409, "Source changed during generation; preview discarded")
        return Response(content=data, media_type=mime, headers={
            "Content-Disposition": f'attachment; filename="review-preview.{extension}"',
            "X-KaaS-Review-Required": "true",
            "Cache-Control": "no-store",
        })
    except HTTPException:
        raise
    except Exception:
        fail(502, "Media preview generation failed; check server configuration")
    finally:
        _media_lock.release()


# Explicit, tenant-scoped enrichment; no document content is forwarded.
from enrichment import (Policy, PublicSearch, ChartData, PROVIDERS, enabled_on_server,
                        read_policy, write_policy, search, chart_png, visual_png,
                        append_visual_slide)
from fastapi import Body

_enrichment_lock = BoundedSemaphore(2)

def require_provider(con,tenant,provider):
    if provider not in read_policy(con,tenant) or provider not in enabled_on_server():
        fail(403,"Provider not enabled for this tenant and server")

@app.get("/v1/integrations")
def integrations(p=Depends(roles("editor","reviewer"))):
    with db() as con:
        configured=read_policy(con,p["tenant"])
    available=enabled_on_server()
    return {"mode":"explicit_public_queries_only","providers":[
        {"id":pid,**meta,"server_available":pid in available,"tenant_enabled":pid in configured and pid in available}
        for pid,meta in PROVIDERS.items()]}

@app.post("/v1/integrations/configure")
def configure_integrations(req: Policy,p=Depends(roles("admin"))):
    if not set(req.enabled_providers).issubset(enabled_on_server()):
        fail(422,"One or more providers disabled on server")
    with db() as con:
        write_policy(con,p["tenant"],req.enabled_providers)
    return {"enabled_providers":sorted(set(req.enabled_providers))}

@app.post("/v1/enrich/search")
def public_search(req: PublicSearch,p=Depends(roles("editor","reviewer"))):
    with db() as con:
        require_provider(con,p["tenant"],req.provider)
    if not _enrichment_lock.acquire(blocking=False):
        fail(429,"Enrichment worker busy")
    try:
        return {"mode":"external_candidates","results":search(req),"review_required":True}
    except ValueError:
        fail(422,"Invalid search or provider data")
    except Exception:
        fail(502,"External provider unavailable")
    finally:
        _enrichment_lock.release()

@app.post("/v1/enrich/chart")
def local_chart(req: ChartData,p=Depends(roles("editor","reviewer"))):
    if not _enrichment_lock.acquire(blocking=False):
        fail(429,"Chart worker busy")
    try:
        return Response(chart_png(req),media_type="image/png",headers={"Cache-Control":"no-store","X-KaaS-Review-Required":"true"})
    except ValueError:
        fail(422,"Invalid chart values")
    finally:
        _enrichment_lock.release()

@app.post("/v1/packages/{package_id}/enriched-presentation-preview")
def enriched_presentation(package_id:str,req:PublicSearch,p=Depends(roles("editor","reviewer"))):
    if req.provider not in {"iconify","pexels"}:
        fail(422,"Select a visual provider")
    t=p["tenant"]
    with db() as con:
        row=package(con,t,package_id)
        if changes(con,t,package_id):
            fail(409,"Source changed; create a replacement package")
        require_provider(con,t,req.provider)
        evidence=json.loads(row["content"])["evidence"]
        audience,objective=row["audience"],row["objective"]
    if not _media_lock.acquire(blocking=False):
        fail(429,"CPU media worker busy")
    try:
        from python_app.media_director import plan_from_evidence
        from python_app.media_generators import build_pptx_bytes
        candidates=search(req)
        if not candidates:
            fail(404,"No visual candidates")
        # Only the explicit public query goes to the external provider.
        # Local LLM sees package evidence, not unverified external claims.
        candidate=candidates[0]
        png=visual_png(candidate)
        plan=plan_from_evidence("keynotes",evidence,audience,objective)
        deck=append_visual_slide(build_pptx_bytes(objective,plan["slides"]),candidate,png)
        with db() as con:
            require_provider(con,t,req.provider)
            if changes(con,t,package_id):
                fail(409,"Source changed during generation")
        return Response(deck,media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                        headers={"Cache-Control":"no-store","X-KaaS-Review-Required":"true","Content-Disposition":'attachment; filename="enriched-review.pptx"'})
    except HTTPException:
        raise
    except Exception:
        fail(502,"Enriched presentation generation failed")
    finally:
        _media_lock.release()
