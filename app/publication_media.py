"""Extract figures and tables from cited datasets and let Gemma pick them.

The Article and Book generators cite library documents. Those documents can
hold real figures (PDF/DOCX images) and real tables (CSV/XLSX/DOCX tables).
This module:
- extracts small candidates from the cited source files,
- asks the local multimodal Gemma 4:12B (llama-server 8101) to describe images,
- asks Gemma to select relevant items and write short captions,
- returns the selected items so the renderers can print a caption above and
  an "Adapted from source ..." note below each figure or table.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import html as _html
import io
import json
import logging
import os
import re
import time
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any

import requests

from .config import get_project_root
from .db import library_connection
from .zenodo_export import _is_malformed_reference, _is_sentinel_corpus_reference

log = logging.getLogger("sentinari.publication_media")

MEDIA_DIR_NAME = "publication_media"
MAX_TABLES = 10
MAX_IMAGES = 12
MAX_IMAGE_DESCRIPTIONS = 10
MAX_VISION_SECONDS = 180
MAX_PDF_PAGES = 8
MAX_TABLE_ROWS = 9
MAX_TABLE_COLS = 8
MIN_IMAGE_W = 240
MIN_IMAGE_H = 160
MIN_IMAGE_BYTES = 12000
CHAT_URL = os.environ.get("SENTINARI_CHAT_URL", "http://127.0.0.1:8101/v1")


class _MediaContext:
    def __init__(self) -> None:
        self.tables = 0
        self.images = 0
        self.counter = 0
        self.described = 0
        self.vision_started = 0.0


def _media_dir() -> Path:
    path = get_project_root() / "data" / MEDIA_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _display_title(raw: Any) -> str:
    title = str(raw or "").strip()
    if title and " " not in title and ("_" in title or "-" in title):
        title = re.sub(r"[_-]+", " ", title).strip()
        title = " ".join(w.capitalize() if w.islower() or w.isupper() else w for w in title.split())
    return title or "Untitled source"


def _resolve_source_path(raw: Any) -> Path | None:
    """Map stored source paths (E:, D: backup, or relative) to a project file."""
    text = str(raw or "").strip()
    if not text:
        return None
    norm = text.replace("\\", "/")
    low = norm.lower()
    root = get_project_root().resolve()
    for marker in ("e:/sentinari/", "d:/sentinari/", "/sentinari/"):
        idx = low.find(marker)
        if idx >= 0:
            candidate = (root / norm[idx + len(marker):]).resolve()
            if candidate.is_file():
                return candidate
    candidate = Path(norm)
    if candidate.is_absolute() and "d:/sentinari" not in low and candidate.is_file():
        return candidate
    fallback = (root / norm.lstrip("/")).resolve()
    return fallback if fallback.is_file() else None


def _doc_meta_map(doc_ids: list[int]) -> dict[int, dict[str, Any]]:
    ids = sorted({int(i) for i in doc_ids if int(i or 0) > 0})
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    out: dict[int, dict[str, Any]] = {}
    try:
        with library_connection("gemma") as conn:
            rows = conn.execute(
                f"SELECT id, title, published_date, source_path FROM documents WHERE id IN ({marks})",
                ids,
            ).fetchall()
        for row in rows:
            out[int(row["id"])] = {
                "title": str(row["title"] or ""),
                "published_date": str(row["published_date"] or "").strip(),
                "source_path": str(row["source_path"] or ""),
            }
    except Exception as ex:
        log.warning("Media: document metadata lookup failed: %s", ex)
    return out


def _clean_date(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return "n.d."
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)
    return text[:40]


def _image_candidate(data: bytes, ctx: _MediaContext) -> tuple[Path, str] | None:
    """Validate an image, normalize it to PNG, save it, and return (path, description)."""
    if len(data) < MIN_IMAGE_BYTES:
        return None
    try:
        from PIL import Image, ImageStat

        with Image.open(io.BytesIO(data)) as im:
            width, height = im.size
            if width < MIN_IMAGE_W or height < MIN_IMAGE_H:
                return None
            ratio = width / max(1, height)
            if ratio > 6.0 or ratio < 0.15:
                return None
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGB")
            im.thumbnail((960, 1400))
            gray = im.convert("L")
            if float(ImageStat.Stat(gray).stddev[0]) < 6.0:
                return None
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="PNG", optimize=True)
            png = buf.getvalue()
    except Exception:
        return None
    digest = hashlib.sha1(png).hexdigest()[:12]
    target = _media_dir() / f"fig_{digest}.png"
    if not target.exists():
        try:
            target.write_bytes(png)
        except Exception:
            return None
    return target, ""


def _load_image_bytes(image_file: str) -> bytes | None:
    path = get_project_root() / str(image_file or "")
    try:
        return path.read_bytes() if path.is_file() else None
    except Exception:
        return None


def _vision_describe(image_file: str) -> dict[str, str]:
    """Ask Gemma 4:12B (port 8101, multimodal) to classify and describe an image."""
    raw = _load_image_bytes(image_file)
    if not raw:
        return {}
    media_type = "image/png"
    data = raw
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as im:
            im = im.convert("RGB")
            im.thumbnail((800, 800))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=85)
            data = buf.getvalue()
            media_type = "image/jpeg"
    except Exception:
        pass
    encoded = base64.b64encode(data).decode("ascii")
    prompt = (
        "Classify this image from a research source. Reply with JSON only: "
        "{\"type\": \"chart|diagram|map|table|photo|logo|banner|cover|other\", "
        "\"title\": \"visible title or empty\", "
        "\"description\": \"one short factual sentence about the content\"}."
    )
    payload = {
        "model": "gemma-4-12b",
        "temperature": 0.0,
        "max_tokens": 120,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{encoded}"}},
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    }
    try:
        response = requests.post(
            f"{CHAT_URL}/chat/completions",
            json=payload,
            timeout=150,
            proxies={"http": None, "https": None},
        )
        if response.status_code != 200:
            log.warning("Media vision HTTP %s", response.status_code)
            return {}
        data_json = response.json()
        text = ((data_json.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        text = str(text).strip()
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            return {}
        try:
            obj = json.loads(match.group(0), strict=False)
        except Exception:
            return {}
        if not isinstance(obj, dict):
            return {}
        kind = re.sub(r"[^a-z]+", "", str(obj.get("type") or "other").lower()) or "other"
        title = re.sub(r"\s+", " ", str(obj.get("title") or "")).strip()[:160]
        desc = re.sub(r"\s+", " ", str(obj.get("description") or "")).strip()[:400]
        if not desc:
            return {}
        return {"type": kind, "title": title, "description": desc}
    except Exception as ex:
        log.warning("Media vision describe failed: %s", ex)
        return {}


def _looks_numeric(value: str) -> bool:
    cleaned = re.sub(r"[,$%()+\-\s]", "", str(value or ""))
    return bool(cleaned) and cleaned.replace(".", "", 1).isdigit()


def _normalize_rows(rows: list[list[str]]) -> list[list[str]]:
    cleaned: list[list[str]] = []
    for row in rows[:MAX_TABLE_ROWS]:
        cells = [re.sub(r"\s+", " ", str(c or "")).strip()[:120] for c in row[:MAX_TABLE_COLS]]
        while cells and not cells[-1]:
            cells.pop()
        if any(cells):
            cleaned.append(cells)
    if len(cleaned) < 2:
        return []
    width = max(len(r) for r in cleaned)
    if width < 2:
        return []
    normalized = [r + [""] * (width - len(r)) for r in cleaned]
    if all(_looks_numeric(c) for c in normalized[0] if c):
        normalized.insert(0, [f"Column {i + 1}" for i in range(width)])
        normalized = normalized[:MAX_TABLE_ROWS]
    return normalized


def _rows_to_text(rows: list[list[str]], max_rows: int = 3) -> str:
    if not rows:
        return ""
    lines = [" | ".join(rows[0])]
    for row in rows[1:max_rows]:
        lines.append(" | ".join(row))
    return " / ".join(lines)[:400]


def _extract_pdf_candidates(path: Path, ctx: _MediaContext) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if ctx.images >= MAX_IMAGES:
        return out
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = list(reader.pages[:MAX_PDF_PAGES])
    except Exception:
        return out
    seen: set[str] = set()
    for page in pages:
        if ctx.images >= MAX_IMAGES:
            break
        try:
            images = list(page.images)
        except Exception:
            continue
        for img in images:
            if ctx.images >= MAX_IMAGES:
                break
            try:
                data = img.data
            except Exception:
                continue
            digest = hashlib.sha1(data).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            saved = _image_candidate(data, ctx)
            if not saved:
                continue
            target, _ = saved
            rel = f"data/{MEDIA_DIR_NAME}/{target.name}"
            ctx.counter += 1
            ctx.images += 1
            out.append({"id": f"m{ctx.counter}", "kind": "image", "image_file": rel, "rows": None})
    return out


def _extract_docx_candidates(path: Path, ctx: _MediaContext) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if ctx.tables < MAX_TABLES:
        try:
            from docx import Document

            doc = Document(str(path))
            for tbl in doc.tables:
                rows = [[cell.text for cell in row.cells] for row in tbl.rows]
                norm = _normalize_rows(rows)
                if not norm:
                    continue
                ctx.counter += 1
                ctx.tables += 1
                out.append({"id": f"m{ctx.counter}", "kind": "table", "rows": norm, "image_file": None})
                break
        except Exception:
            pass
    if ctx.images < MAX_IMAGES:
        try:
            with zipfile.ZipFile(path) as zf:
                for name in zf.namelist():
                    if ctx.images >= MAX_IMAGES:
                        break
                    if not name.startswith("word/media/"):
                        continue
                    if name.lower().rsplit(".", 1)[-1] not in {"png", "jpg", "jpeg", "bmp", "gif"}:
                        continue
                    saved = _image_candidate(zf.read(name), ctx)
                    if not saved:
                        continue
                    target, _ = saved
                    rel = f"data/{MEDIA_DIR_NAME}/{target.name}"
                    ctx.counter += 1
                    ctx.images += 1
                    out.append({"id": f"m{ctx.counter}", "kind": "image", "image_file": rel, "rows": None})
                    break
        except Exception:
            pass
    return out


def _extract_csv_candidate(path: Path, ctx: _MediaContext) -> list[dict[str, Any]]:
    if ctx.tables >= MAX_TABLES:
        return []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            sample = fh.read(65536)
        if not sample.strip():
            return []
        first_line = sample.splitlines()[0]
        delimiter = max([",", ";", "\t", "|"], key=lambda ch: first_line.count(ch))
        if first_line.count(delimiter) == 0:
            return []
        reader = csv.reader(io.StringIO(sample), delimiter=delimiter)
        rows = []
        for idx, row in enumerate(reader):
            if idx > 80:
                break
            rows.append(row)
            if len(rows) > MAX_TABLE_ROWS + 4:
                break
        norm = _normalize_rows(rows)
        if not norm:
            return []
        ctx.counter += 1
        ctx.tables += 1
        return [{"id": f"m{ctx.counter}", "kind": "table", "rows": norm, "image_file": None}]
    except Exception:
        return []


def _extract_xlsx_candidate(path: Path, ctx: _MediaContext) -> list[dict[str, Any]]:
    if ctx.tables >= MAX_TABLES:
        return []
    try:
        import openpyxl

        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        try:
            ws = wb[wb.sheetnames[0]]
            rows = []
            for idx, row in enumerate(ws.iter_rows(values_only=True)):
                if idx > MAX_TABLE_ROWS:
                    break
                rows.append(["" if v is None else str(v) for v in row])
        finally:
            wb.close()
        norm = _normalize_rows(rows)
        if not norm:
            return []
        ctx.counter += 1
        ctx.tables += 1
        return [{"id": f"m{ctx.counter}", "kind": "table", "rows": norm, "image_file": None}]
    except Exception:
        return []


def _extract_from_path(path: Path, ctx: _MediaContext) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf_candidates(path, ctx)
    if suffix == ".docx":
        return _extract_docx_candidates(path, ctx)
    if suffix in {".csv", ".tsv"}:
        return _extract_csv_candidate(path, ctx)
    if suffix == ".xlsx":
        return _extract_xlsx_candidate(path, ctx)
    return []


def collect_media_candidates(
    source_records: list[dict[str, Any]],
    bibliography: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Scan cited documents and return extractable tables and images."""
    valid_nums: set[int] = set()
    for idx, entry in enumerate(bibliography, start=1):
        ref = str((entry or {}).get("full_reference") or "")
        if not ref or _is_sentinel_corpus_reference(ref) or _is_malformed_reference(ref):
            continue
        valid_nums.add(idx)

    doc_ids = [int(sr.get("document_id") or 0) for sr in source_records if int(sr.get("document_id") or 0) > 0]
    meta = _doc_meta_map(doc_ids)
    ctx = _MediaContext()
    candidates: list[dict[str, Any]] = []
    seen_docs: set[int] = set()

    for sr in source_records:
        num = int(sr.get("num") or 0)
        if num not in valid_nums:
            continue
        did = int(sr.get("document_id") or 0)
        if did <= 0 or did in seen_docs:
            continue
        seen_docs.add(did)
        doc = meta.get(did) or {}
        path = _resolve_source_path(doc.get("source_path"))
        if not path:
            continue
        try:
            items = _extract_from_path(path, ctx)
        except Exception as ex:
            log.warning("Media extraction failed for %s: %s", path, ex)
            continue
        if not items:
            continue
        title = str(sr.get("title") or doc.get("title") or "").strip()
        date_text = _clean_date(doc.get("published_date"))
        for item in items:
            item.update(
                {
                    "document_id": did,
                    "source_num": num,
                    "source_title": _display_title(title),
                    "source_date": date_text,
                }
            )
            candidates.append(item)
    return candidates


ALLOWED_IMAGE_TYPES = {
    "chart": "chart",
    "graph": "chart",
    "plot": "chart",
    "diagram": "diagram",
    "flowchart": "diagram",
    "schematic": "diagram",
    "infographic": "diagram",
    "map": "map",
    "table": "table",
}


def _describe_image_candidates(candidates: list[dict[str, Any]]) -> None:
    started = time.monotonic()
    described = 0
    for item in candidates:
        if item.get("kind") != "image":
            continue
        if described >= MAX_IMAGE_DESCRIPTIONS:
            break
        if time.monotonic() - started > MAX_VISION_SECONDS:
            break
        info = _vision_describe(str(item.get("image_file") or ""))
        described += 1
        if not info:
            item["skip"] = True
            continue
        raw_type = str(info.get("type") or "other")
        img_type = ALLOWED_IMAGE_TYPES.get(raw_type, "")
        if not img_type:
            item["skip"] = True
            continue
        desc = str(info.get("description") or "")
        title = str(info.get("title") or "")
        if title and title.lower() not in desc.lower():
            desc = f"{title}. {desc}"
        item["image_type"] = img_type
        item["description"] = desc[:400]


def _clean_caption(text: str) -> str:
    caption = re.sub(r"\s+", " ", str(text or "")).strip()
    caption = re.sub(r"^(this (image|photo|figure|diagram|chart|table|picture|map|graph) (shows|depicts|displays|illustrates|presents))\s*", "", caption, flags=re.I)
    caption = caption.strip(" .;,")
    if caption:
        caption = caption[0].upper() + caption[1:]
    return caption[:140]


def _catalogue_text(candidates: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for item in candidates:
        if item.get("kind") == "image":
            desc = str(item.get("description") or "").strip()
            if not desc or item.get("skip"):
                continue
            detail = f"[{item.get('image_type', 'image')}] {desc}"
        else:
            detail = "Table preview: " + _rows_to_text(item.get("rows") or [])
        lines.append(
            f"{item['id']} | {item['kind']} | source [{item['source_num']}] "
            f"{item['source_title']} ({item['source_date']}) | {detail}"
        )
    return "\n".join(lines[:18])


def _fallback_selection(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    picked: list[dict[str, Any]] = []
    for item in candidates:
        if item.get("skip"):
            continue
        if item.get("kind") == "table" and item.get("rows"):
            picked.append(item)
        elif item.get("kind") == "image" and item.get("description"):
            picked.append(item)
        if len(picked) >= 3:
            break
    return picked


def _select_with_llm(
    candidates: list[dict[str, Any]],
    *,
    title: str,
    sections: list[tuple[int, str]],
    mode: str,
) -> list[tuple[dict[str, Any], str, int]]:
    """Return (candidate, caption, section_number) selections from Gemma."""
    catalogue = _catalogue_text(candidates)
    if not catalogue:
        return []
    section_text = "; ".join(f"{num}={name}" for num, name in sections) or "1=General"
    label = "scholarly journal article" if mode == "article" else "scholarly book"
    from .rd_paper import _llm_json

    messages = [
        {
            "role": "system",
            "content": (
                "You select real figures and tables from the cited research sources to include in a "
                f"{label}. Use ONLY the candidates listed. Choose 3 to 6 items that directly support the "
                "text. Prefer data charts, tables, diagrams, maps, and models that support the argument. "
                "Skip decorative photos, covers, logos, and banners. Write a short factual caption "
                "(6 to 18 words) that is a noun phrase naming the item and what it shows. Never start a "
                "caption with 'This image' or 'This table'. Do not copy the full description. "
                "Spread the chosen items across different sections where possible. "
                "Assign each item to the best section number from the section list. "
                "Return JSON: {\"selections\": [{\"id\": \"m1\", \"caption\": \"...\", \"section\": 1}]}."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Title: {title}\nSections: {section_text}\n\nCANDIDATES:\n{catalogue}"
            ),
        },
    ]
    try:
        data = _llm_json(messages, max_tokens=1024)
    except Exception as ex:
        log.warning("Media selection LLM failed: %s", ex)
        return []
    selections = data.get("selections") if isinstance(data, dict) else None
    if not isinstance(selections, list):
        return []
    by_id = {str(c["id"]): c for c in candidates}
    valid_sections = {num for num, _ in sections}
    out: list[tuple[dict[str, Any], str, int]] = []
    used: set[str] = set()
    for sel in selections:
        if not isinstance(sel, dict):
            continue
        cid = str(sel.get("id") or "").strip()
        cand = by_id.get(cid)
        if not cand or cid in used:
            continue
        caption = _clean_caption(str(sel.get("caption") or ""))
        if not caption:
            caption = _clean_caption(str(cand.get("description") or ""))
        if not caption:
            caption = _display_title(cand.get("source_title"))[:120]
        if not caption:
            continue
        try:
            section = int(sel.get("section") or 0)
        except Exception:
            section = 0
        if section not in valid_sections:
            section = sections[0][0] if sections else 0
        used.add(cid)
        out.append((cand, caption, section))
        if len(out) >= 6:
            break
    return out


def select_publication_media(
    *,
    source_records: list[dict[str, Any]],
    bibliography: list[dict[str, Any]],
    title: str,
    sections: list[tuple[int, str]],
    mode: str,
) -> list[dict[str, Any]]:
    """Extract, describe, and select dataset figures/tables for a manuscript."""
    try:
        candidates = collect_media_candidates(source_records, bibliography)
        if not candidates:
            return []
        _describe_image_candidates(candidates)
        usable = [
            c for c in candidates
            if not c.get("skip") and (
                (c.get("kind") == "table" and c.get("rows"))
                or (c.get("kind") == "image" and c.get("description"))
            )
        ]
        if not usable:
            return []
        picked = _select_with_llm(usable, title=title, sections=sections, mode=mode)
        if not picked:
            picked = [
                (c, _clean_caption(str(c.get("description") or c.get("source_title") or "")), sections[0][0] if sections else 0)
                for c in _fallback_selection(usable)
            ]
        media: list[dict[str, Any]] = []
        for cand, caption, section in picked:
            item: dict[str, Any] = {
                "kind": cand["kind"],
                "caption": caption,
                "section": int(section),
                "citation_num": int(cand["source_num"]),
                "source_title": str(cand.get("source_title") or ""),
                "source_date": str(cand.get("source_date") or "n.d."),
            }
            if cand["kind"] == "image":
                item["image_file"] = cand["image_file"]
                if cand.get("image_type") == "table":
                    item["kind"] = "table"
            else:
                item["rows"] = cand["rows"]
            media.append(item)
        log.info("Publication media: %d selected from %d candidates", len(media), len(candidates))
        return media
    except Exception as ex:
        log.warning("Publication media selection failed: %s", ex)
        return []


@lru_cache(maxsize=64)
def _image_data_uri_cached(rel_path: str) -> str:
    raw = _load_image_bytes(rel_path)
    if not raw:
        return ""
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def render_media_block(item: dict[str, Any], number: int) -> str:
    """Render one figure or table: caption on top, source note below."""
    e = _html.escape
    kind = str(item.get("kind") or "")
    label = "Figure" if kind == "image" else "Table"
    item_id = f"{'fig' if kind == 'image' else 'tbl'}-{number}"
    caption = e(str(item.get("caption") or f"{label} {number}"))
    cite_num = int(item.get("citation_num") or 0)
    cite_html = (
        f"<a href='#bib-item-{cite_num}' class='inline-cite'>[{cite_num}]</a>"
        if cite_num > 0 else "[citation unavailable]"
    )
    source_title = e(str(item.get("source_title") or "Source"))
    source_date = e(str(item.get("source_date") or "n.d."))
    note = (
        f"<div class='pub-source'>Adapted from source {cite_html}, "
        f"{source_title}, {source_date}.</div>"
    )
    header = (
        f"<div class='pub-caption pub-caption-top'>"
        f"<b>{label} {number}:</b> {caption}</div>"
    )
    if kind == "image":
        uri = _image_data_uri_cached(str(item.get("image_file") or ""))
        if not uri:
            return ""
        body = (
            f"<img src='{uri}' alt='{caption}' "
            f"style='display:block;max-width:100%;max-height:150mm;height:auto;margin:0 auto;"
            f"border:1px solid #e2e8f0;border-radius:4px;'>"
        )
        return (
            f"<figure class='pub-figure' id='{item_id}' style='margin:22px 0;'>"
            f"{header}{body}{note}</figure>"
        )
    rows = item.get("rows") or []
    if rows:
        head_cells = "".join(f"<th>{e(str(c))}</th>" for c in rows[0])
        body_rows = "".join(
            "<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in row) + "</tr>"
            for row in rows[1:]
        )
        body_html = (
            f"<table class='data-table'><thead><tr>{head_cells}</tr></thead>"
            f"<tbody>{body_rows}</tbody></table>"
        )
    else:
        uri = _image_data_uri_cached(str(item.get("image_file") or ""))
        if not uri:
            return ""
        body_html = (
            f"<img src='{uri}' alt='{caption}' "
            f"style='display:block;max-width:100%;max-height:150mm;height:auto;margin:0 auto;"
            f"border:1px solid #e2e8f0;border-radius:4px;'>"
        )
    return (
        f"<div class='pub-table-wrap' id='{item_id}'>"
        f"{header}{body_html}{note}</div>"
    )
