Here is a standalone Python inspection and candidate-matching script (scripts/inspect_uncited_patterns.py) that scans data/patterns.db, lists every uncited or under-corroborated pattern (flagging Oncology/Clinical claims first), and queries data/sentinari.db (chunk_fts / documents) to surface candidate peer-reviewed sources ready for APA 7 backfill.
Save it as E:\sentinari\scripts\inspect_uncited_patterns.py and run it from your Anaconda prompt:


##Python
import json
import re
import sqlite3
from pathlib import Path

PATTERNS_DB = Path("data/patterns.db")
LIBRARY_DB = Path("data/sentinari.db")
OUT_REPORT = Path("data/uncited_patterns_audit.json")


def inspect_patterns_and_suggest_sources(min_clinical_evidence: int = 3) -> dict:
    if not PATTERNS_DB.exists():
        raise FileNotFoundError(f"Missing {PATTERNS_DB}")

    with sqlite3.connect(PATTERNS_DB) as pconn:
        pconn.row_factory = sqlite3.Row
        cols = [r["name"] for r in pconn.execute("PRAGMA table_info(patterns)").fetchall()]
        domain_col = "domain" if "domain" in cols else ("field" if "field" in cols else "NULL")
        conf_col = "confidence" if "confidence" in cols else "0.0"
        summary_col = "summary" if "summary" in cols else ("description" if "description" in cols else "''")

        rows = pconn.execute(f"""
            SELECT
                p.id,
                p.title,
                {domain_col} AS domain_val,
                {conf_col} AS confidence_val,
                {summary_col} AS summary_val,
                COUNT(e.id) AS evidence_count
            FROM patterns p
            LEFT JOIN pattern_evidence e ON p.id = e.pattern_id
            GROUP BY p.id
            ORDER BY evidence_count ASC, confidence_val DESC
        """).fetchall()

    uncited_general = []
    under_cited_clinical = []

    for r in rows:
        title = r["title"] or ""
        domain = r["domain_val"] or "UNASSIGNED"
        conf = float(r["confidence_val"] or 0.0)
        ev_cnt = int(r["evidence_count"] or 0)
        text_blob = f"{title} {domain} {r['summary_val'] or ''}".lower()

        is_clinical = any(
            kw in text_blob
            for kw in ("oncol", "tumor", "tumour", "cancer", "carcinoma", "metasta", "chemo", "clinical", "med")
        )

        entry = {
            "pattern_id": r["id"],
            "title": title,
            "domain": domain,
            "confidence": round(conf, 4),
            "evidence_count": ev_cnt,
            "is_clinical": is_clinical,
            "candidate_library_sources": _find_matching_library_docs(title, limit=3),
        }

        if is_clinical and ev_cnt < min_clinical_evidence:
            under_cited_clinical.append(entry)
        elif ev_cnt == 0:
            uncited_general.append(entry)

    report = {
        "total_patterns_scanned": len(rows),
        "under_cited_clinical_count": len(under_cited_clinical),
        "uncited_general_count": len(uncited_general),
        "clinical_priority_queue": under_cited_clinical,
        "general_uncited_queue": uncited_general,
    }

    OUT_REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def _find_matching_library_docs(title: str, limit: int = 3) -> list[dict]:
    """Queries sentinari.db FTS5 or documents table for candidate APA 7 backfill sources."""
    if not LIBRARY_DB.exists() or not title.strip():
        return []

    tokens = [w for w in re.findall(r"[A-Za-z]{4,}", title) if w.lower() not in {"with", "from", "that", "this", "using", "into"}][:5]
    if not tokens:
        return []

    fts_query = " OR ".join(tokens)
    matches = []

    with sqlite3.connect(LIBRARY_DB) as lconn:
        lconn.row_factory = sqlite3.Row
        tables = {r["name"] for r in lconn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

        if "chunk_fts" in tables and "documents" in tables:
            try:
                rows = lconn.execute("""
                    SELECT DISTINCT d.id, d.title, d.source, d.metadata_json
                    FROM chunk_fts f
                    JOIN chunks c ON f.rowid = c.id
                    JOIN documents d ON c.document_id = d.id
                    WHERE chunk_fts MATCH ?
                    LIMIT ?
                """, (fts_query, limit)).fetchall()
                for row in rows:
                    matches.append({
                        "doc_id": row["id"],
                        "title": row["title"],
                        "source": row["source"],
                        "metadata": row["metadata_json"],
                    })
            except sqlite3.OperationalError:
                pass

        if not matches and "documents" in tables:
            like_term = f"%{tokens[0]}%"
            rows = lconn.execute(
                "SELECT id, title, source FROM documents WHERE title LIKE ? LIMIT ?",
                (like_term, limit),
            ).fetchall()
            matches = [{"doc_id": row["id"], "title": row["title"], "source": row["source"]} for row in rows]

    return matches


if __name__ == "__main__":
    summary = inspect_patterns_and_suggest_sources()
    print(f"Scanned {summary['total_patterns_scanned']} patterns.")
    print(f"  -> Under-cited Clinical / Oncology patterns (<3 sources): {summary['under_cited_clinical_count']}")
    print(f"  -> Completely Uncited General patterns (0 sources):      {summary['uncited_general_count']}")
    print(f"Full JSON report with candidate sentinari.db matches written to: {OUT_REPORT}")

    for item in summary["clinical_priority_queue"][:5]:
        print(f"\n[CLINICAL #{item['pattern_id']}] {item['title']} (conf={item['confidence']}, evidence={item['evidence_count']})")
        for cand in item["candidate_library_sources"]:
            print(f"   * Candidate Doc #{cand['doc_id']}: {cand['title']} ({cand['source']})")

##NOTES


What This SHOULD Immediately EFFECT

• Exact Audit List: Separates Clinical/Oncology patterns (< 3 peer-reviewed sources, which triggered Menu 2's QUARANTINED alert) from General Discovery patterns (0 sources, which triggered Menu 1's alert).
• Automated Candidate Pairing: Automatically searches your sentinari.db FTS5 index for matching peer-reviewed documents already in your corpus and exports the full map to data/uncited_patterns_audit.json.
