"""Permission-gated lightweight file workspace for Gemma-assisted editing.

Guardrails enforced here (not only in the UI):
- Only files inside the approved Sentinari root can be touched.
- Protected folders are never listed or read.
- Secret files (.env, keys, certificates, databases) are never read or written.
- Shell/script files are read-only.
- Writes require the exact SHA256 of the reviewed file (no silent overwrite).
- Python/JSON files are syntax-checked before they are written.
- Every write is backed up first so it can be reverted.
- Every write is appended to an audit log.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(os.environ.get("SENTINARI_IDE_ROOT", str(Path(__file__).resolve().parents[1]))).resolve()

# Folders that are never shown and never accessible from the IDE.
IGNORED = {
    ".git", ".venv", ".freebuff", ".pytest_cache", ".cloud-attachments",
    "__pycache__", "node_modules", "dist", "build",
    "gemma", "llama", "llama_server", "logs", "data",
    "disaster-recovery", "peer-review", "assessments", "world_bank",
    "gci", "ml", "sentinel", "engine", "blender", "cadquery",
    "showcase_portal", "freebuff-sites-build",
}

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".md", ".json",
    ".yaml", ".yml", ".toml", ".txt", ".bat", ".ps1", ".sh", ".cmd",
    ".sql", ".java", ".cpp", ".h", ".ino",
    ".kicad_pro", ".kicad_sch", ".kicad_pcb",
}

# Files that can be read for context but never written by the IDE.
READ_ONLY_EXTENSIONS = {".bat", ".ps1", ".sh", ".cmd", ".txt"}

# Files that must never be read or written, even if their extension is allowed.
SECRET_NAME_PATTERNS = (
    r"^\.env(\..*)?$",
    r".*\.(pem|key|pfx|p12|crt|cer|keystore|jks)$",
    r"^id_(rsa|ed25519|ecdsa).*$",
    r"^\.(netrc|npmrc|pypirc|htpasswd)$",
    r".*(secret|credential|password|token|private[_-]?key).*",
    r".*\.(sqlite|sqlite3|db|log|bak)$",
)

MAX_READ_CHARS = 250_000
MAX_WRITE_BYTES = 2_000_000
BACKUP_DIR = ROOT / "data" / "ide_backups"
AUDIT_LOG = ROOT / "data" / "ide_audit.jsonl"


def workspace_root() -> str:
    """Return the approved workspace root as a display path."""
    return ROOT.as_posix()


def _norm(relative: str) -> str:
    raw = str(relative or "").strip().replace("\\", "/")
    if not raw:
        raise ValueError("A file path is required.")
    if "\x00" in raw:
        raise ValueError("Invalid path.")
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        raise ValueError("Use a path relative to the approved Sentinari workspace.")
    if any(part == ".." for part in raw.split("/")):
        raise ValueError("Path is outside the approved Sentinari workspace.")
    return raw


def _safe_path(relative: str) -> Path:
    raw = _norm(relative)
    candidate = (ROOT / raw.replace("/", os.sep)).resolve()
    if ROOT != candidate and ROOT not in candidate.parents:
        raise ValueError("Path is outside the approved Sentinari workspace.")
    rel_parts = [p.lower() for p in candidate.relative_to(ROOT).parts]
    if any(part in IGNORED for part in rel_parts):
        raise ValueError("This workspace area is protected from IDE access.")
    if _is_secret(candidate.name):
        raise ValueError("Secret or credential files are protected from IDE access.")
    return candidate


def _is_secret(name: str) -> bool:
    low = name.lower()
    return any(re.match(pattern, low) for pattern in SECRET_NAME_PATTERNS)


def _is_read_only(relative: str, path: Path | None = None) -> bool:
    p = path or _safe_path(relative)
    return p.suffix.lower() in READ_ONLY_EXTENSIONS


def is_writable(relative: str) -> bool:
    """Return True only when the IDE is allowed to write this path."""
    try:
        path = _safe_path(relative)
    except ValueError:
        return False
    if not path.is_file() or path.suffix.lower() not in TEXT_EXTENSIONS:
        return False
    return not _is_read_only(relative, path)


def list_tree(max_items: int = 2000) -> list[dict[str, Any]]:
    """List approved folders and text files. Protected folders are pruned, not walked."""
    rows: list[dict[str, Any]] = []
    for current, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d.lower() not in IGNORED and not d.startswith("."))
        cur_path = Path(current)
        rel_dir = cur_path.relative_to(ROOT)
        if rel_dir.parts:
            rows.append({"path": rel_dir.as_posix(), "kind": "directory"})
        for name in sorted(filenames):
            if len(rows) >= max_items:
                return rows
            if name.startswith(".") or _is_secret(name):
                continue
            path = cur_path / name
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if path.suffix.lower() in TEXT_EXTENSIONS and size <= MAX_WRITE_BYTES:
                rows.append({
                    "path": path.relative_to(ROOT).as_posix(),
                    "kind": "file",
                    "bytes": size,
                    "read_only": path.suffix.lower() in READ_ONLY_EXTENSIONS,
                })
    return rows[:max_items]


def read_file(relative: str, max_chars: int = MAX_READ_CHARS) -> dict[str, Any]:
    path = _safe_path(relative)
    if not path.is_file() or path.suffix.lower() not in TEXT_EXTENSIONS:
        raise ValueError("Only approved text/code files can be read.")
    content = path.read_text(encoding="utf-8", errors="replace")
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "content": content[:max_chars],
        "truncated": len(content) > max_chars,
        "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "lines": content.count("\n") + (0 if content.endswith("\n") or not content else 1),
        "bytes": path.stat().st_size,
        "read_only": _is_read_only(relative, path),
    }


def _syntax_check(relative: str, content: str) -> None:
    suffix = Path(relative).suffix.lower()
    if suffix == ".py":
        try:
            compile(content, relative, "exec")
        except SyntaxError as ex:
            raise ValueError(f"Python syntax check failed at line {ex.lineno}: {ex.msg}")
    elif suffix == ".json":
        try:
            json.loads(content)
        except json.JSONDecodeError as ex:
            raise ValueError(f"JSON check failed at line {ex.lineno}: {ex.msg}")
    elif suffix in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except Exception:
            return
        try:
            yaml.safe_load(content)
        except Exception as ex:
            raise ValueError(f"YAML check failed: {ex}")


def _backup(path: Path, relative: str) -> str:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    backup_id = f"{stamp}_{hashlib.sha256(relative.encode('utf-8')).hexdigest()[:10]}.json"
    payload = {
        "backup_id": backup_id,
        "path": relative,
        "created_at": stamp,
        "content": path.read_text(encoding="utf-8", errors="replace"),
    }
    (BACKUP_DIR / backup_id).write_text(json.dumps(payload), encoding="utf-8")
    return backup_id


def _audit(action: str, relative: str, sha_before: str = "", sha_after: str = "", backup_id: str = "") -> None:
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "time": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "path": relative,
            "sha_before": sha_before,
            "sha_after": sha_after,
            "backup_id": backup_id,
        }
        with AUDIT_LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    except Exception:
        pass


def diff_summary(old: str, new: str, relative: str = "") -> dict[str, Any]:
    added = removed = 0
    for line in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0):
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return {"added_lines": added, "removed_lines": removed, "changed": old != new}


def apply_file(relative: str, expected_sha256: str, content: str) -> dict[str, Any]:
    path = _safe_path(relative)
    if not is_writable(relative):
        raise ValueError("This file is read-only for the Gemma IDE.")
    if not isinstance(content, str):
        raise ValueError("Proposed content must be text.")
    if "\x00" in content:
        raise ValueError("Proposed file contains binary data and was rejected.")
    if len(content.encode("utf-8")) > MAX_WRITE_BYTES:
        raise ValueError("Proposed file exceeds the 2 MB safety limit.")
    current = read_file(relative)
    if current["sha256"] != expected_sha256:
        raise ValueError("File changed since the proposal was created; review it again before applying.")
    _syntax_check(relative, content)
    backup_id = _backup(path, current["path"])
    path.write_text(content, encoding="utf-8", newline="")
    updated = read_file(relative)
    _audit("apply", current["path"], current["sha256"], updated["sha256"], backup_id)
    return {**updated, "backup_id": backup_id, "diff": diff_summary(current["content"], updated["content"], relative)}


def list_backups(relative: str = "", limit: int = 20) -> list[dict[str, Any]]:
    target = _norm(relative) if relative else ""
    if target:
        _safe_path(target)
    if not BACKUP_DIR.is_dir():
        return []
    rows: list[dict[str, Any]] = []
    for path in sorted(BACKUP_DIR.glob("*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if target and data.get("path") != target:
            continue
        rows.append({
            "backup_id": data.get("backup_id", path.name),
            "path": data.get("path", ""),
            "created_at": data.get("created_at", ""),
            "bytes": len(str(data.get("content", "")).encode("utf-8")),
        })
        if len(rows) >= limit:
            break
    return rows


def revert_file(backup_id: str, expected_sha256: str) -> dict[str, Any]:
    if not re.match(r"^[0-9T]+_[0-9a-f]{10}\.json$", str(backup_id or "")):
        raise ValueError("Invalid backup reference.")
    backup_path = BACKUP_DIR / backup_id
    if not backup_path.is_file():
        raise ValueError("Backup not found.")
    data = json.loads(backup_path.read_text(encoding="utf-8"))
    relative = data.get("path", "")
    content = data.get("content", "")
    current = read_file(relative)
    if current["sha256"] != expected_sha256:
        raise ValueError("File changed since the review; reload it before reverting.")
    if not is_writable(relative):
        raise ValueError("This file is read-only for the Gemma IDE.")
    path = _safe_path(relative)
    _syntax_check(relative, content)
    new_backup = _backup(path, current["path"])
    path.write_text(content, encoding="utf-8", newline="")
    updated = read_file(relative)
    _audit("revert", current["path"], current["sha256"], updated["sha256"], new_backup)
    return {**updated, "restored_from": backup_id, "backup_id": new_backup}
