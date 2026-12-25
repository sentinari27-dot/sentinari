"""Background queue, status tracker, and non-blocking HTML views for Scholarly Article & Book jobs.

The HTML and PDF routes never block the HTTP thread:
- cached manuscript -> render immediately,
- missing manuscript -> queue a background task and return a small auto-polling status page.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse

from .pattern_store import _connect as _store_connect, ensure_pattern_store
from .scholarly_article import get_or_generate_scholarly_article, render_scholarly_article_html
from .scholarly_book import get_or_generate_scholarly_book, render_scholarly_book_html
try:
    from .victus_publication_gate import assert_publication_cleared
except ImportError:  # pragma: no cover
    from victus_publication_gate import assert_publication_cleared  # type: ignore[no-redef]

log = logging.getLogger("sentinari.publication_jobs")

router = APIRouter(prefix="/api/patterns", tags=["Scholarly Publications"])

# Serialize GPU/LLM generation so only one multi-pass publication runs at a time
_GPU_GEN_LOCK = threading.Lock()


def _job_kind(pub_type: str) -> str:
    return f"job_{pub_type}"


def _cache_kind(pub_type: str) -> str:
    return pub_type  # 'scholarly_article' or 'scholarly_book'


def get_publication_status(pattern_id: int, pub_type: str) -> dict[str, Any]:
    """Check whether the publication is cached, running, queued, or failed."""
    ensure_pattern_store()
    pid = int(pattern_id)
    c_kind = _cache_kind(pub_type)
    j_kind = _job_kind(pub_type)

    with _store_connect() as conn:
        cached = conn.execute(
            "SELECT id, updated_at FROM future_requests WHERE kind = ? AND pattern_id = ? ORDER BY id DESC LIMIT 1",
            (c_kind, pid),
        ).fetchone()
        job_row = conn.execute(
            "SELECT status, note, updated_at FROM future_requests WHERE kind = ? AND pattern_id = ? ORDER BY id DESC LIMIT 1",
            (j_kind, pid),
        ).fetchone()

    job_meta: dict[str, Any] = {}
    if job_row and job_row["note"]:
        try:
            job_meta = json.loads(str(job_row["note"]))
        except Exception:
            job_meta = {"message": str(job_row["note"])}

    state = str(job_row["status"]) if job_row else "idle"
    if state in {"queued", "running"}:
        # A job is active (first build or forced regeneration): the new build is not ready yet.
        ready = False
    elif cached:
        ready = True
        if state in {"idle", "generated", "completed"}:
            state = "completed"
    else:
        ready = False

    return {
        "pattern_id": pid,
        "pub_type": pub_type,
        "status": state,
        "ready": ready,
        "message": job_meta.get("message", ""),
        "updated_at": str((job_row["updated_at"] if job_row else (cached["updated_at"] if cached else ""))),
    }


def _set_job_state(pattern_id: int, pub_type: str, status: str, message: str = "") -> None:
    ensure_pattern_store()
    pid = int(pattern_id)
    j_kind = _job_kind(pub_type)
    payload = json.dumps({"message": message, "ts": time.time()}, ensure_ascii=False)
    with _store_connect() as conn:
        existing = conn.execute(
            "SELECT id FROM future_requests WHERE kind = ? AND pattern_id = ? ORDER BY id DESC LIMIT 1",
            (j_kind, pid),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE future_requests SET status = ?, note = ?, updated_at = datetime('now') WHERE id = ?",
                (status, payload, int(existing["id"])),
            )
        else:
            conn.execute(
                """
                INSERT INTO future_requests (kind, pattern_id, topic, fields, note, status, updated_at)
                VALUES (?, ?, ?, '[]', ?, ?, datetime('now'))
                """,
                (j_kind, pid, f"{pub_type}_{pid}", payload, status),
            )
        conn.commit()


def run_publication_worker(pattern_id: int, pub_type: str, force: bool = False) -> None:
    """Background worker executed via FastAPI BackgroundTasks."""
    pid = int(pattern_id)
    _set_job_state(pid, pub_type, "queued", "Waiting for local LLM slot...")
    with _GPU_GEN_LOCK:
        _set_job_state(pid, pub_type, "running", "Synthesizing chapters & citations with Gemma 4:12B...")
        try:
            if pub_type == "scholarly_article":
                get_or_generate_scholarly_article(pid, force=force)
            elif pub_type == "scholarly_book":
                get_or_generate_scholarly_book(pid, force=force)
            else:
                raise ValueError(f"Unsupported publication type: {pub_type}")
            _set_job_state(pid, pub_type, "completed", "Publication ready.")
        except Exception as exc:
            log.exception("Publication job failed (%s, pattern %s)", pub_type, pid)
            _set_job_state(pid, pub_type, "failed", str(exc)[:300])


def _render_generating_page(pattern_id: int, pub_type: str, label: str) -> str:
    """Lightweight auto-polling page shown while Gemma synthesizes in the background."""
    slug = pub_type.replace("_", "-")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Generating {label}...</title>
<style>
  body {{ font-family: "Segoe UI", sans-serif; background: #f8fafc; color: #0f172a; display: grid; place-items: center; height: 100vh; margin: 0; }}
  .box {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 12px; padding: 32px 36px; max-width: 480px; text-align: center; box-shadow: 0 4px 16px rgba(15,23,42,0.06); }}
  .spinner {{ width: 36px; height: 36px; border: 4px solid #e2e8f0; border-top-color: #4f46e5; border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 16px; }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
</style></head><body>
  <div class="box">
    <div class="spinner"></div>
    <h2 style="margin:0 0 8px;">Synthesizing {label}</h2>
    <p id="statusMsg" style="color:#475569;font-size:14px;line-height:1.5;">Queued for local Gemma 4:12B...</p>
    <p style="color:#94a3b8;font-size:12px;margin-top:16px;">You can safely navigate away; generation continues in the background.</p>
    <a href="/ui/patterns" style="display:inline-block;margin-top:12px;color:#4f46e5;font-size:13px;font-weight:600;">&larr; Return to Workspace</a>
  </div>
<script>
  function poll() {{
    fetch('/api/patterns/{pattern_id}/{slug}/status')
      .then(r => r.json())
      .then(d => {{
        document.getElementById('statusMsg').textContent = d.message || ('Status: ' + d.status);
        if (d.status === 'failed') {{
          document.querySelector('.spinner').style.display = 'none';
          var retry = document.createElement('a');
          retry.href = '/api/patterns/{pattern_id}/{slug}?force=true';
          retry.textContent = 'Retry generation';
          retry.style.cssText = 'display:block;margin-top:12px;color:#b45309;font-size:13px;font-weight:600;';
          document.getElementById('statusMsg').after(retry);
        }} else if (d.status === 'completed' || d.ready) {{
          window.location.href = '/api/patterns/{pattern_id}/{slug}';
        }} else {{
          setTimeout(poll, 3000);
        }}
      }})
      .catch(() => setTimeout(poll, 4000));
  }}
  setTimeout(poll, 1500);
</script>
</body></html>"""


@router.get("/{pattern_id}/{pub_slug}/status")
def publication_job_status(pattern_id: int, pub_slug: str):
    pub_type = pub_slug.replace("-", "_")
    if pub_type not in {"scholarly_article", "scholarly_book"}:
        raise HTTPException(status_code=404, detail="Unknown publication type")
    return get_publication_status(pattern_id, pub_type)


@router.get("/{pattern_id}/scholarly-article", response_class=HTMLResponse)
def view_scholarly_article(pattern_id: int, background_tasks: BackgroundTasks, force: bool = False):
    st = get_publication_status(pattern_id, "scholarly_article")
    if st["ready"] and not force:
        try:
            article = get_or_generate_scholarly_article(pattern_id, force=False)
        except ValueError as ex:
            raise HTTPException(status_code=404, detail=str(ex))
        assert_publication_cleared(str(pattern_id), render_scholarly_article_html(article, include_stamp=False))
        return HTMLResponse(render_scholarly_article_html(article))
    if st["status"] not in {"queued", "running"}:
        background_tasks.add_task(run_publication_worker, pattern_id, "scholarly_article", force)
    return HTMLResponse(_render_generating_page(pattern_id, "scholarly_article", "Scholarly Journal Article (~30p)"))


@router.get("/{pattern_id}/scholarly-book", response_class=HTMLResponse)
def view_scholarly_book(pattern_id: int, background_tasks: BackgroundTasks, force: bool = False):
    st = get_publication_status(pattern_id, "scholarly_book")
    if st["ready"] and not force:
        try:
            book = get_or_generate_scholarly_book(pattern_id, force=False)
        except ValueError as ex:
            raise HTTPException(status_code=404, detail=str(ex))
        assert_publication_cleared(str(pattern_id), render_scholarly_book_html(book, include_stamp=False))
        return HTMLResponse(render_scholarly_book_html(book))
    if st["status"] not in {"queued", "running"}:
        background_tasks.add_task(run_publication_worker, pattern_id, "scholarly_book", force)
    return HTMLResponse(_render_generating_page(pattern_id, "scholarly_book", "Scholarly Monograph / Book"))
