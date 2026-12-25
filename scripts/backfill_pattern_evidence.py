"""Backfill pattern_evidence with strong, real matches from sentinari.db.

Conservative: only cites a library document when the matched chunk and the
document title cover at least half of the distinctive title tokens of the
pattern (minimum 3 tokens). No invented citations.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERNS_DB = ROOT / "data" / "patterns.db"
LIBRARY_DB = ROOT / "data" / "sentinari.db"
OUT_REPORT = ROOT / "data" / "pattern_backfill_report.json"

STOPWORDS = {
    "with", "from", "that", "this", "using", "into", "level", "based",
    "through", "across", "their", "under", "over", "between", "among",
    "toward", "towards", "from", "have", "been", "were", "will", "more",
    "than", "also", "such", "when", "where", "which", "while", "about",
}
CLINICAL_KW = (
    "oncol", "tumor", "tumour", "cancer", "carcinoma", "metasta",
    "chemo", "clinical", "med",
)
URL_RE = re.compile(r"https?://[^\s)\]]+")


def _tokens(title: str) -> list[str]:
    words = re.findall(r"[A-Za-z]{4,}", title.lower())
    seen: list[str] = []
    for w in words:
        if w not in STOPWORDS and w not in seen:
            seen.append(w)
    return seen


def _phrases(title: str) -> list[str]:
    words = re.findall(r"[a-z]{3,}", title.lower())
    return [f"{a} {b}" for a, b in zip(words, words[1:]) if a not in STOPWORDS and b not in STOPWORDS]


def _score(tokens: list[str], haystack: str, phrases: list[str]) -> tuple[float, int, bool]:
    text = haystack.lower()
    hits = sum(1 for t in tokens if t in text)
    phrase_hit = any(ph in text for ph in phrases)
    return (hits / len(tokens) if tokens else 0.0), hits, phrase_hit


def _find_strict_matches(title: str, limit: int = 3, max_scan: int = 60):
    tokens = _tokens(title)
    phrases = _phrases(title)
    if len(tokens) < 2:
        return [], tokens
    query = " OR ".join(tokens[:8])
    conn = sqlite3.connect(LIBRARY_DB)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT d.id AS doc_id, d.title AS doc_title,
                   COALESCE(d.source_url, '') AS source_url,
                   d.document_metadata_json AS meta_json,
                   c.id AS chunk_id, c.content AS chunk_text,
                   bm25(chunk_fts) AS score
            FROM chunk_fts f
            JOIN chunks c ON f.rowid = c.id
            JOIN documents d ON c.document_id = d.id
            WHERE chunk_fts MATCH ?
            ORDER BY score
            LIMIT ?
            """,
            (query, max_scan),
        ).fetchall()
    finally:
        conn.close()

    best: dict[int, dict] = {}
    for r in rows:
        blob = f"{r['doc_title']} {r['chunk_text']}"
        frac, hits, phrase_hit = _score(tokens, blob, phrases)
        if not phrase_hit or hits < 3 or frac < 0.5:
            continue
        prev = best.get(r["doc_id"])
        if prev is None or frac > prev["frac"]:
            url = r["source_url"]
            if not url:
                m = URL_RE.search(r["chunk_text"] or "")
                url = m.group(0) if m else ""
            try:
                meta = json.loads(r["meta_json"] or "{}")
            except (TypeError, ValueError):
                meta = {}
            best[r["doc_id"]] = {
                "document_id": r["doc_id"],
                "chunk_id": r["chunk_id"],
                "document_title": (r["doc_title"] or "")[:300],
                "chunk_text": (r["chunk_text"] or "")[:2000],
                "source_url": (url or "")[:500],
                "field_slug": str(meta.get("sentinel_field") or "")[:120],
                "frac": round(frac, 3),
                "hits": hits,
            }
    ranked = sorted(best.values(), key=lambda x: (-x["frac"], -x["hits"]))
    return ranked[:limit], tokens


def backfill(dry_run: bool = False) -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    pconn = sqlite3.connect(PATTERNS_DB)
    pconn.row_factory = sqlite3.Row
    patterns = pconn.execute(
        """
        SELECT p.id, p.title, p.statement, p.fields_involved, p.confidence,
               COUNT(e.id) AS ev_cnt
        FROM patterns p
        LEFT JOIN pattern_evidence e ON p.id = e.pattern_id
        GROUP BY p.id
        ORDER BY p.id
        """
    ).fetchall()

    candidates = []
    for p in patterns:
        title = p["title"] or ""
        blob = f"{title} {p['statement'] or ''} {p['fields_involved'] or ''}".lower()
        is_clinical = any(k in blob for k in CLINICAL_KW)
        ev_cnt = int(p["ev_cnt"] or 0)
        target = 3 if is_clinical else 1
        if ev_cnt < target:
            candidates.append((p, ev_cnt, target, is_clinical))

    filled, unmatched = [], []
    for p, ev_cnt, target, is_clinical in candidates:
        existing_docs = {
            r[0]
            for r in pconn.execute(
                "SELECT document_id FROM pattern_evidence WHERE pattern_id = ?",
                (p["id"],),
            ).fetchall()
        }
        matches, tokens = _find_strict_matches(p["title"] or "", limit=target + len(existing_docs))
        picked = [m for m in matches if m["document_id"] not in existing_docs][: target - ev_cnt]
        if not picked:
            unmatched.append(
                {
                    "pattern_id": p["id"],
                    "title": p["title"],
                    "evidence_count": ev_cnt,
                    "is_clinical": is_clinical,
                    "tokens": tokens,
                }
            )
            continue
        fields = []
        try:
            fields = json.loads(p["fields_involved"] or "[]")
        except (TypeError, ValueError):
            fields = []
        default_field = str(fields[0]) if fields else ""
        for m in picked:
            if dry_run:
                continue
            pconn.execute(
                "INSERT INTO pattern_evidence "
                "(pattern_id, document_id, chunk_id, document_title, field_slug, "
                "chunk_text, source_url, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    p["id"],
                    m["document_id"],
                    m["chunk_id"],
                    m["document_title"],
                    m["field_slug"] or default_field,
                    m["chunk_text"],
                    m["source_url"],
                    now,
                ),
            )
        filled.append(
            {
                "pattern_id": p["id"],
                "title": p["title"],
                "is_clinical": is_clinical,
                "evidence_before": ev_cnt,
                "added": [
                    {
                        "document_id": m["document_id"],
                        "title": m["document_title"],
                        "match_fraction": m["frac"],
                    }
                    for m in picked
                ],
            }
        )

    if not dry_run:
        pconn.commit()
    pconn.close()

    report = {
        "dry_run": dry_run,
        "patterns_needing_evidence": len(candidates),
        "patterns_filled": len(filled),
        "patterns_unmatched": len(unmatched),
        "filled": filled,
        "unmatched": unmatched,
    }
    OUT_REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    import sys

    dry = "--dry-run" in sys.argv
    rep = backfill(dry_run=dry)
    print(
        f"Needing evidence: {rep['patterns_needing_evidence']} | "
        f"filled: {rep['patterns_filled']} | unmatched: {rep['patterns_unmatched']} "
        f"(dry_run={dry})"
    )
    for item in rep["filled"][:10]:
        print(f"  + pattern #{item['pattern_id']} {item['title'][:60]}")
        for a in item["added"]:
            print(f"      doc #{a['document_id']} {a['title'][:70]} ({a['match_fraction']})")
