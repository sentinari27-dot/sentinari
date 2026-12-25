"""Double-blind peer review workspace backed by Gemma 4:12B.

The rubric items and weights come from
``peer-review/Double_Blind_Peer_Review_Evaluated.xlsx``.  A uploaded PDF is
parsed with the same layered extractor used by the playground / dataset
upload pipeline (``app.parsing.parse_document_from_path``), its text is
sent to Gemma 4:12B together with the rubric, and the resulting scores,
evidence quotes, weighted total and editorial recommendation are stored
in the ``peer_reviews`` table.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from .config import get_settings
from .db import get_connection
from .llm_gateway import get_gateway
from .parsing import parse_document_from_path
try:
    from .victus_peer_reviewer import run_victus_blind_review
except ImportError:  # pragma: no cover
    from victus_peer_reviewer import run_victus_blind_review  # type: ignore[no-redef]


# (category, item). 36 manuscript vectors, 0-2 each, max 72 points.
RUBRIC_ITEMS: list[tuple[str, str]] = [
    ("All Manuscripts", "The content of the manuscript is communicated clearly and appropriately."),
    ("All Manuscripts", "The manuscript is in scope for the journal."),
    ("All Manuscripts", "The manuscript addresses a valid research question."),
    ("All Manuscripts", "The language is suitable for the journal."),
    ("Abstract, Title & References", "Is the aim clear in the abstract and title?"),
    ("Abstract, Title & References", "Is it clear what the study found and how they did it?"),
    ("Abstract, Title & References", "Are the references relevant to the research topic?"),
    ("Abstract, Title & References", "Are the references recent and up-to-date?"),
    ("Abstract, Title & References", "Are all sources referenced correctly according to journal style?"),
    ("Abstract, Title & References", "Are appropriate key foundational studies included?"),
    ("Introduction / Background", "Is it clear what is already known about this topic?"),
    ("Introduction / Background", "Is the research question justified given what is already known?"),
    ("Introduction / Background", "Is the research question clearly outlined?"),
    ("Methods", "Is the process of subject selection / participant recruitment clear?"),
    ("Methods", "Are the variables defined and measured appropriately?"),
    ("Methods", "Are the study methods valid and reliable?"),
    ("Methods", "Is the reporting of methods (equipment, materials, steps) sufficiently detailed to replicate the study?"),
    ("Methods", "Do all experiments have appropriate controls?"),
    ("Methods", "Are all statistical tests used appropriately and correctly reported?"),
    ("Results", "Is the data presented clearly, accurately, and in an appropriate way?"),
    ("Results", "Are tables and figures relevant and clearly presented?"),
    ("Results", "Are appropriate units, rounding, and number of decimals used?"),
    ("Results", "Does the text in the results add insight to the data rather than repeating tables?"),
    ("Results", "Are practically meaningful results clearly distinguished?"),
    ("Results", "Are categories grouped appropriately?"),
    ("Results", "Are titles, columns, and rows labelled correctly and clearly?"),
    ("Results", "Are statistically significant results clearly identified?"),
    ("Discussion & Conclusions", "Are the results discussed from multiple angles and placed into context without overinterpretation?"),
    ("Discussion & Conclusions", "Do the conclusions directly answer the aims of the study?"),
    ("Discussion & Conclusions", "Are the conclusions supported by the data and existing literature?"),
    ("Discussion & Conclusions", "Are all significant limitations clearly presented and discussed as opportunities for future research?"),
    ("Discussion & Conclusions", "Are any potential biases clearly presented and discussed?"),
    ("Overall Assessment", "Was the study design appropriate to answer the research aim?"),
    ("Overall Assessment", "Did this study add meaningful new knowledge to the field?"),
    ("Overall Assessment", "Is the article free of fatal methodological or analytical flaws?"),
    ("Overall Assessment", "Is the article internally consistent from abstract to conclusion?"),
]

# Category weights used by the weighted analysis sheet.
CATEGORY_WEIGHTS: dict[str, float] = {
    "All Manuscripts": 0.10,
    "Abstract, Title & References": 0.10,
    "Introduction / Background": 0.10,
    "Methods": 0.25,
    "Results": 0.20,
    "Discussion & Conclusions": 0.15,
    "Overall Assessment": 0.10,
}

MAX_TOTAL = 72  # 36 items * 2

_ensured = False


def _ensure_schema() -> None:
    global _ensured
    if _ensured:
        return
    with get_connection() as conn:
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS peer_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL DEFAULT '',
                source_path TEXT NOT NULL DEFAULT '',
                checksum TEXT NOT NULL DEFAULT '',
                score_total INTEGER NOT NULL DEFAULT 0,
                max_total INTEGER NOT NULL DEFAULT 72,
                percent REAL NOT NULL DEFAULT 0,
                recommendation TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL DEFAULT '',
                scores_json TEXT NOT NULL DEFAULT '[]',
                evidence_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )
        # migrate older tables
        existing = {str(r["name"]) for r in conn.execute("PRAGMA table_info(peer_reviews)").fetchall()}
        if "summary" not in existing:
            try:
                conn.execute("ALTER TABLE peer_reviews ADD COLUMN summary TEXT NOT NULL DEFAULT '';")
                conn.commit()
            except Exception:
                if hasattr(conn, "rollback"):
                    conn.rollback()
        conn.commit()
    _ensured = True


def _recommendation(percent: float) -> str:
    if percent >= 85:
        return "ACCEPT MANUSCRIPT"
    if percent >= 70:
        return "MINOR REVISIONS"
    if percent >= 50:
        return "MAJOR REVISIONS"
    return "REJECT MANUSCRIPT"


def _strip_fences(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*\n?", "", text)
        text = re.sub(r"\n?\s*```\s*$", "", text)
    return text.strip()


def _parse_review_json(raw: str) -> dict[str, Any]:
    """Robustly extract a JSON object from a model reply."""
    cleaned = _strip_fences(raw or "")
    candidates: list[str] = [cleaned]
    # find first balanced-ish object: first '{' to last '}'
    first = cleaned.find("{")
    last = cleaned.rfind("}")
    if first != -1 and last != -1 and last > first:
        candidates.append(cleaned[first : last + 1])

    for cand in candidates:
        cand = cand.strip()
        if not cand:
            continue
        try:
            obj = json.loads(cand)
        except Exception:
            # try fixing trailing commas
            try:
                fixed = re.sub(r",\s*([}\]])", r"\1", cand)
                obj = json.loads(fixed)
            except Exception:
                continue
        if isinstance(obj, dict):
            return obj
        if isinstance(obj, list):
            return {"scores": obj, "summary": ""}
    return {}


def _build_categories(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate per-item scores into weighted category scores."""
    cat_scores: dict[str, dict[str, int]] = {}
    for it in items:
        c = str(it.get("category") or "")
        bucket = cat_scores.setdefault(c, {"earned": 0, "max": 0})
        bucket["earned"] += int(it.get("score") or 0)
        bucket["max"] += int(it.get("max") or 2)
    categories = []
    for cat, w in CATEGORY_WEIGHTS.items():
        b = cat_scores.get(cat, {"earned": 0, "max": 0})
        mx = b["max"] or 1
        categories.append(
            {
                "category": cat,
                "weight": w,
                "earned": b["earned"],
                "max": b["max"],
                "percent": (b["earned"] / mx) * 100.0,
                "weighted": w * (b["earned"] / mx),
            }
        )
    return categories


def review_pdf(path: str) -> dict[str, Any]:
    """Run a double-blind peer review on a PDF file and store the result."""
    _ensure_schema()
    parsed = parse_document_from_path(path, strip_noise=True)
    text = str(parsed.get("text") or "")
    title = str(parsed.get("title") or Path(path).stem)
    if not text.strip():
        raise ValueError("No extractable text found in the uploaded PDF.")

    # Build the rubric block for the prompt.
    rubric_lines = []
    for idx, (cat, item) in enumerate(RUBRIC_ITEMS, start=1):
        rubric_lines.append(f"{idx}. [{cat}] {item}")
    rubric_block = "\n".join(rubric_lines)

    prompt = (
        "You are a double-blind peer reviewer for a scientific journal.\n"
        "Score the manuscript below against the 36 rubric items. For each item give a score of 0, 1 or 2 "
        "(0 = Not Met, 1 = Partially Met, 2 = Fully Met) and a short evidence quote with page/line when possible.\n"
        "Do NOT use markdown fences. Output a single JSON object with this exact shape:\n"
        "{\"scores\": [{\"index\": 1, \"score\": 2, \"evidence\": \"...\"}, ...], \"summary\": \"...\"}\n"
        "There must be one entry per rubric item, in order, 36 entries total.\n\n"
        "RUBRIC:\n" + rubric_block + "\n\n"
        "MANUSCRIPT TEXT (truncated):\n" + text[:18000]
    )

    gw = get_gateway()
    # Give the local Gemma model enough time for a full 36-item review.
    provider = getattr(gw, "provider", None)
    if provider is not None:
        try:
            provider.timeout = max(int(getattr(provider, "timeout", 120) or 120), 600)
        except Exception:
            pass
    for fb in getattr(gw, "_fallbacks", []) or []:
        try:
            fb.timeout = max(int(getattr(fb, "timeout", 120) or 120), 600)
        except Exception:
            pass
    raw = gw.chat([{"role": "user", "content": prompt}], temperature=0.0, max_tokens=8192)

    data = _parse_review_json(raw)

    scores_list = data.get("scores") if isinstance(data, dict) else None
    if not isinstance(scores_list, list):
        # accept a bare list of {index, score, evidence}
        if isinstance(data, list):
            scores_list = data
        else:
            scores_list = []

    # Build per-item score map.
    score_by_index: dict[int, int] = {}
    evidence_by_index: dict[int, str] = {}
    for entry in scores_list:
        if not isinstance(entry, dict):
            continue
        try:
            idx = int(entry.get("index"))
        except (TypeError, ValueError):
            continue
        try:
            sc = int(entry.get("score"))
        except (TypeError, ValueError):
            sc = 0
        sc = max(0, min(2, sc))
        score_by_index[idx] = sc
        evidence_by_index[idx] = str(entry.get("evidence") or "")

    items_out = []
    total = 0
    for idx, (cat, item) in enumerate(RUBRIC_ITEMS, start=1):
        sc = score_by_index.get(idx, 0)
        total += sc
        items_out.append(
            {
                "index": idx,
                "category": cat,
                "item": item,
                "score": sc,
                "max": 2,
                "evidence": evidence_by_index.get(idx, ""),
            }
        )

    percent = (total / MAX_TOTAL) * 100.0 if MAX_TOTAL else 0.0
    recommendation = _recommendation(percent)
    summary = str(data.get("summary") or "") if isinstance(data, dict) else ""

    categories = _build_categories(items_out)

    try:
        victus_blind = run_victus_blind_review(text)
    except Exception as exc:
        victus_blind = {"score": 0, "decision": "ERROR", "flaws": [str(exc)]}

    import hashlib

    checksum = hashlib.sha256(Path(path).read_bytes()).hexdigest()

    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO peer_reviews
                (title, source_path, checksum, score_total, max_total, percent,
                 recommendation, summary, scores_json, evidence_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                title,
                str(Path(path).resolve()),
                checksum,
                int(total),
                MAX_TOTAL,
                float(percent),
                recommendation,
                summary,
                json.dumps(items_out, ensure_ascii=True),
                json.dumps([{"index": it["index"], "evidence": it["evidence"]} for it in items_out], ensure_ascii=True),
            ),
        )
        conn.commit()
        review_id = int(cur.lastrowid)

    return {
        "ok": True,
        "review_id": review_id,
        "title": title,
        "score_total": int(total),
        "max_total": MAX_TOTAL,
        "percent": float(percent),
        "recommendation": recommendation,
        "summary": summary,
        "items": items_out,
        "categories": categories,
        "victus_blind_review": victus_blind,
    }


def get_review(review_id: int) -> dict[str, Any] | None:
    _ensure_schema()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM peer_reviews WHERE id = ?", (int(review_id),)
        ).fetchone()
    if row is None:
        return None
    item = dict(row)
    try:
        item["items"] = json.loads(str(item.get("scores_json") or "[]"))
    except Exception:
        item["items"] = []
    try:
        item["evidence"] = json.loads(str(item.get("evidence_json") or "[]"))
    except Exception:
        item["evidence"] = []
    item["categories"] = _build_categories(item.get("items") or [])
    return item


def review_to_text(review: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"DOUBLE-BLIND PEER REVIEW REPORT")
    lines.append(f"Title: {review.get('title', '')}")
    lines.append(f"Review ID: {review.get('id')}")
    lines.append(f"Score: {review.get('score_total', 0)} / {review.get('max_total', 72)}  ({float(review.get('percent') or 0):.1f}%)")
    lines.append(f"Recommendation: {review.get('recommendation', '')}")
    lines.append("")
    if review.get("summary"):
        lines.append("Summary:")
        lines.append(str(review.get("summary")))
        lines.append("")
    lines.append("Category scores:")
    for c in review.get("categories", []):
        lines.append(f"  {c['category']}: {c['earned']}/{c['max']} ({c['percent']:.1f}%) weight {c['weight']}")
    lines.append("")
    lines.append("Item scores (0-2):")
    for it in review.get("items", []):
        lines.append(f"  {it.get('index')}. [{it.get('category')}] {it.get('item')}  -> {it.get('score')}/2")
        ev = str(it.get("evidence") or "").strip()
        if ev:
            lines.append(f"      Evidence: {ev}")
    lines.append("")
    lines.append("Generated by Sentinari (Gemma 4:12B)")
    return "\n".join(lines)


def review_to_html(review: dict[str, Any]) -> str:
    esc = lambda v: str(v or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    rows = ""
    for it in review.get("items", []):
        sc = int(it.get("score") or 0)
        cls = "score-0" if sc == 0 else ("score-1" if sc == 1 else "score-2")
        rows += (
            f"<tr><td>{it.get('index')}</td><td>{esc(it.get('category'))}</td>"
            f"<td>{esc(it.get('item'))}</td><td class='{cls}'>{sc}</td>"
            f"<td>{esc(it.get('evidence') or '')}</td></tr>"
        )
    cats = ""
    for c in review.get("categories", []):
        cats += (
            f"<div style='margin:6px 0;'><b>{esc(c['category'])}</b> — "
            f"{c['earned']}/{c['max']} ({c['percent']:.1f}%) weight {c['weight']}</div>"
        )
    rec = esc(review.get("recommendation", ""))
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Peer Review Report</title>"
        "<style>body{font-family:Segoe UI,sans-serif;margin:24px;color:#1d2b3a;}"
        "table{width:100%;border-collapse:collapse;font-size:12px;}th,td{padding:6px 8px;border-bottom:1px solid #e3eaf5;vertical-align:top;}"
        "th{background:#f2f7fd;} .score-0{color:#8f3a45;font-weight:700;} .score-1{color:#8a6d1a;font-weight:700;} .score-2{color:#22743a;font-weight:700;}"
        ".rec{font-size:16px;font-weight:800;padding:8px 14px;border-radius:10px;display:inline-block;margin:8px 0;}"
        "</style></head><body>"
        f"<h1>Double-Blind Peer Review Report</h1>"
        f"<p><b>Title:</b> {esc(review.get('title',''))}</p>"
        f"<p><b>Review ID:</b> {review.get('id')} &nbsp; <b>Score:</b> {review.get('score_total',0)}/{review.get('max_total',72)} ({float(review.get('percent') or 0):.1f}%)</p>"
        f"<div class='rec'>{rec}</div>"
        + (f"<p style='white-space:pre-wrap;'>{esc(review.get('summary',''))}</p>" if review.get("summary") else "")
        + f"<h2>Category scores</h2>{cats}"
        + "<h2>Item scores (0-2)</h2><table><thead><tr><th>#</th><th>Category</th><th>Item</th><th>Score</th><th>Evidence</th></tr></thead>"
        + f"<tbody>{rows}</tbody></table>"
        + "<p style='margin-top:20px;color:#8296aa;font-size:11px;'>Generated by Sentinari (Gemma 4:12B)</p>"
        + "</body></html>"
    )
