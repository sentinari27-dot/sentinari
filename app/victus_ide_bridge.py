"""Read-only bridge between VICTUS escalation and the Gemma IDE workspace.

The escalation worker never edits live files. It asks this bridge for a
remediation ticket: the bridge checks the target path, rejects protected
files, and saves a backup snapshot for later human-reviewed apply.
"""
from __future__ import annotations

from pathlib import Path

try:
    from app import gemma_ide
except ImportError:  # pragma: no cover
    import gemma_ide  # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parent.parent

# Files that VICTUS escalation is never allowed to stage a proposal for.
PROTECTED_FILES = {
    "app/main.py",
    "app/auth.py",
    "app/victus.py",
    "app/victus_engine.py",
    "app/victus_auditors.py",
    "app/victus_escalation_worker.py",
    "app/victus_ide_bridge.py",
    "app/gemma_ide.py",
    "app/gemma_vision.py",
    "config/settings.yaml",
}

_MAX_CONTEXT_CHARS = 3000
_MAX_FILE_CHARS = 12000


def _norm_rel(target_rel_path: str) -> str:
    raw = str(target_rel_path or "").strip().replace("\\", "/")
    if raw.startswith("./"):
        raw = raw[2:]
    return raw


def create_gemma_ide_remediation_ticket(
    audit_id: str,
    target_rel_path: str,
    issue_context: str = "",
) -> dict:
    """Build a read-only proposal ticket for one target file.

    Returns status PROPOSAL_READY with a prompt and backup reference, or
    status REJECTED with a reason. Never writes to the target file.
    """
    rel = _norm_rel(target_rel_path)
    if not rel.startswith("app/") or not rel.endswith(".py"):
        return {"status": "REJECTED", "reason": "Only app/*.py files are eligible."}
    if rel in PROTECTED_FILES:
        return {"status": "REJECTED", "reason": f"{rel} is a protected file."}
    try:
        current = gemma_ide.read_file(rel)
    except Exception as exc:
        return {"status": "REJECTED", "reason": str(exc)}
    if current.get("read_only"):
        return {"status": "REJECTED", "reason": "Target file is read-only."}

    try:
        backup_id = gemma_ide._backup(gemma_ide._safe_path(rel), rel)
    except Exception as exc:
        return {"status": "REJECTED", "reason": f"Backup failed: {exc}"}

    context = str(issue_context or "")[:_MAX_CONTEXT_CHARS]
    file_text = current["content"]
    if len(file_text) > _MAX_FILE_CHARS:
        file_text = file_text[:_MAX_FILE_CHARS] + "\n... [file truncated for proposal prompt]"
    prompt = (
        "You are a controlled coding assistant preparing a PROPOSAL ONLY.\n"
        "Guardrails: do not edit files, do not run commands. Never propose code that\n"
        "disables authentication, deletes security checks, reads secrets/credentials,\n"
        "starts network listeners, adds external cloud calls, or changes guardrail settings.\n"
        "Return a unified diff or exact OLD/NEW replacement blocks for the supplied file only.\n\n"
        f"AUDIT ID: {audit_id}\n"
        f"FILE: {rel}\n"
        f"CURRENT SHA256: {current['sha256']}\n"
        f"ISSUE CONTEXT:\n{context}\n\n"
        f"CURRENT CONTENT:\n{file_text}"
    )
    return {
        "status": "PROPOSAL_READY",
        "target_file": rel,
        "sha256": current["sha256"],
        "backup_created": backup_id,
        "backup_path": f"data/ide_backups/{backup_id}",
        "gemma_ide_prompt": prompt,
    }
