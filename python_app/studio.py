"""Turns sources into finished study material, and runs that work in the background."""
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import db
import llm_client
from media_generators import build_pptx_bytes, render_podcast, render_video

log = logging.getLogger("studio")

# The Studio uses an online voice unless told otherwise. Set "kokoro" to keep scripts on this server.
os.environ.setdefault("KAAS_TTS_PROVIDER", "edge")

MAX_ACTIVE_PER_OWNER = 3
MAX_QUEUE = 12
MIME = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "mp4": "video/mp4",
    "mp3": "audio/mpeg",
}
WRITING = {
    "notes": "Writing your notes", "keynotes": "Planning the slides", "mcqs": "Writing questions",
    "video": "Writing the script", "podcast": "Writing the conversation",
}

# The language model and the renderer both want the whole CPU, so one job runs at a time.
_pool = ThreadPoolExecutor(max_workers=int(os.getenv("KAAS_WORKERS", "1")), thread_name_prefix="studio")

Report = Callable[[float, str], None]


class Busy(RuntimeError):
    pass


@dataclass
class Made:
    title: str
    engine: str
    data: Dict[str, Any]
    file: Optional[bytes] = None
    extension: str = ""


def make(kind: str, sources: List[Dict[str, Any]], report: Report = lambda _f, _s: None) -> Made:
    """Write, check and render one item. `report` receives progress from 0 to 1."""
    ai = db.get_ai_settings()
    renders = kind in {"keynotes", "video", "podcast"}
    share = 0.55 if kind in {"video", "podcast"} else 0.95
    report(0.03, "Reading your sources")
    data = llm_client.generate(kind, sources, ai, lambda f: report(0.05 + f * (share - 0.05), WRITING[kind]))
    made = Made(_title(sources), f"{llm_client.PROVIDERS[ai['provider']]}, {ai['model']}", data)
    if renders:
        def rendering(fraction: float, step: str) -> None:
            report(share + fraction * (0.99 - share), step)

        if kind == "keynotes":
            rendering(0.2, "Building the PowerPoint file")
            made.file, made.extension = build_pptx_bytes(made.title, data["slides"]), "pptx"
        elif kind == "video":
            made.file, marks = render_video(data["scenes"], rendering)
            made.extension = "mp4"
            for scene, mark in zip(data["scenes"], marks):
                scene.update(mark)
        else:
            made.file, marks = render_podcast(data["turns"], rendering)
            made.extension = "mp3"
            for turn, mark in zip(data["turns"], marks):
                turn.update(mark)
    return made


def _title(sources: List[Dict[str, Any]]) -> str:
    name = sources[0]["title"]
    stem, _, extension = name.rpartition(".")
    if stem and extension.lower() in {"pdf", "txt", "md", "csv"}:
        name = stem
    return name if len(sources) == 1 else f"{name} and {len(sources) - 1} more"


def submit(owner: str, kind: str, source_ids: List[str]) -> Dict[str, Any]:
    """Queue a job. Raises Busy or InsufficientCredits if it cannot be accepted."""
    if len(db.active_jobs(owner)) >= MAX_ACTIVE_PER_OWNER:
        raise Busy("Three items are already being made. Wait for one to finish.")
    if _pool._work_queue.qsize() >= MAX_QUEUE:
        raise Busy("Scholar Planet is busy right now. Try again in a few minutes.")
    job = db.create_job(owner, kind, source_ids)
    _pool.submit(_run, job["id"], owner, kind, source_ids)
    return job


def _run(job_id: str, owner: str, kind: str, source_ids: List[str]) -> None:
    started, last = time.perf_counter(), {"pct": -1, "step": ""}

    def report(fraction: float, step: str) -> None:
        pct = max(last["pct"], min(99, int(fraction * 100)))
        if pct != last["pct"] or step != last["step"]:
            last.update(pct=pct, step=step)
            db.update_job(job_id, pct=pct, step=step)

    written = None
    try:
        db.update_job(job_id, status="running")
        sources = [s for s in (db.get_source(owner, i) for i in source_ids) if s]
        if not sources:
            raise llm_client.EngineError("The source for this was deleted.")
        made = make(kind, sources, report)
        artifact_id, name = db.new_id("item"), None
        if made.file:
            name = f"{artifact_id}.{made.extension}"
            written = db.MEDIA_DIR / name
            written.write_bytes(made.file)
        db.save_artifact(artifact_id, owner, kind, made.title, sources, made.data, name, made.engine,
                         time.perf_counter() - started)
        db.update_job(job_id, status="done", pct=100, step="Ready", artifact_id=artifact_id, finished_at=db.now_iso())
    except Exception as exc:
        if written:
            written.unlink(missing_ok=True)
        if isinstance(exc, (llm_client.EngineError, db.InsufficientCredits)):
            message = str(exc)
        else:
            log.exception("Job %s (%s) failed", job_id, kind)
            message = "Something went wrong while making this. Try again."
        db.update_job(job_id, status="failed", error=f"{message} No credits were used.", finished_at=db.now_iso())
