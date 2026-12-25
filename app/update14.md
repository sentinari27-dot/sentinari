I found the exact root cause of why Pattern #631 still had 20+ military/missile PDFs attached in the UI (patterns.py was uploaded twice as  and ).

Why the UI Was Bloated in patterns.py

In _execute_priority_queue_item (patterns.py, lines 660–710), Pass 2 ("Broad dialectical pass") runs whenever fewer than 60 documents match the high-precision query:
1. It searches WHERE LOWER(COALESCE(d.scientific_field, '')) IN ('political-science', 'public-health', ...) and pulls up to 60 documents from those fields even if they don't mention South Africa or business competitiveness.
2. In _batch_triage_documents (pattern_lexicon.py), documents containing words like "missile", "warfare", "weapons", and "battlespace" score +10 points per crisis term, ranking military PDFs ahead of economic/business papers.
3. It then saves up to 180 chunks from those 60 documents straight into pattern_evidence, which displays every single one in the UI card (Source dataset(s): ...).

Patch 1: Fix _execute_priority_queue_item & pattern_workspace in patterns.py

Apply these two edits to patterns.py (both kept under 120 lines):

1A. Filter Military Noise & Enforce Title Deduplication in _execute_priority_queue_item

Replace the matched_docs SQL block inside _execute_priority_queue_item (around lines 635–730 of patterns.py) with:

#PYTHON

        _military_noise = (
            "missile", "directed energy", "unmanned aircraft", "drone swarm",
            "battlespace", "cyber weapon", "electronic warfare", "warfare", "astrodynamics",
        )
        allow_military = any(m in topic.lower() for m in _military_noise)

        def _doc_is_clean(title_str: str) -> bool:
            tl = title_str.lower()
            if not allow_military and any(m in tl for m in _military_noise):
                return False
            return True

        matched_docs: list[dict[str, Any]] = []
        matched_chunks: list[dict[str, Any]] = []
        seen_norm_titles: set[str] = set()
        seen_doc_ids: set[int] = set()

        def _norm_title(t: str) -> str:
            t = _re.sub(r"\.[a-z0-9]{2,4}$", "", t.lower().strip())
            t = _re.sub(r"[-_](1|2|copy|final|v\d+)$", "", t)
            return _re.sub(r"[^a-z0-9]+", " ", t).strip()

        with _library_connection("gemma") as conn:
            # Require at least 2 distinct topic keywords in title or chunks (no blind field dump)
            or_clauses = []
            or_params: list[Any] = []
            for kw in keywords[:6]:
                or_clauses.append(
                    "(CASE WHEN LOWER(COALESCE(d.title, '')) LIKE ? OR LOWER(COALESCE(d.topic, '')) LIKE ? "
                    "OR EXISTS (SELECT 1 FROM chunks cx WHERE cx.document_id = d.id AND LOWER(cx.content) LIKE ?) THEN 1 ELSE 0 END)"
                )
                or_params.extend([f"%{kw}%", f"%{kw}%", f"%{kw}%"])

            score_sql = " + ".join(or_clauses) if or_clauses else "0"
            min_hits = min(2, len(keywords))
            doc_rows = conn.execute(
                f"""
                SELECT d.id, d.title, COALESCE(d.scientific_field, '') AS scientific_field,
                       COALESCE(d.source_url, '') AS source_url, ({score_sql}) AS topic_hits
                FROM documents d
                WHERE COALESCE(d.title, '') <> '' AND ({score_sql}) >= ?
                ORDER BY topic_hits DESC,
                         (CASE WHEN LOWER(COALESCE(d.title, '')) LIKE ? THEN 0 ELSE 1 END),
                         d.id DESC
                LIMIT 40
                """,
                [*or_params, *or_params, min_hits, f"%{keywords[0]}%"],
            ).fetchall()

            for r in doc_rows:
                rd = dict(r)
                did = int(rd["id"])
                nt = _norm_title(str(rd.get("title") or ""))
                if did in seen_doc_ids or not nt or nt in seen_norm_titles:
                    continue
                if not _doc_is_clean(str(rd.get("title") or "")):
                    continue
                seen_doc_ids.add(did)
                seen_norm_titles.add(nt)
                matched_docs.append(rd)
                if len(matched_docs) >= 15:
                    break

            if matched_docs:
                top_doc_ids = [int(d["id"]) for d in matched_docs]
                d_marks = ",".join("?" for _ in top_doc_ids)
                c_rows = conn.execute(
                    f"""
                    SELECT id, document_id, chunk_index, content
                    FROM chunks
                    WHERE document_id IN ({d_marks}) AND chunk_index < 10
                    ORDER BY document_id, (CASE WHEN LOWER(content) LIKE ? THEN 0 ELSE 1 END), chunk_index
                    LIMIT 60
                    """,
                    [*top_doc_ids, f"%{keywords[0]}%"],
                ).fetchall()
                per_doc_count: dict[int, int] = {}
                for r in c_rows:
                    did = int(r["document_id"])
                    if per_doc_count.get(did, 0) < 2:
                        matched_chunks.append(dict(r))
                        per_doc_count[did] = per_doc_count.get(did, 0) + 1

##NOTES
(Add import re at the top of patterns.py if not already imported.)

Patch 2: Clean Up Existing Pattern #631 in SQLite (One-Time Cleanup)

Because Pattern #631 is already stored in data/patterns.db, run this one-liner from the project root (E:\Sentinari) so Pattern #631's bloated pattern_evidence rows are purged immediately:

##BASH

python -c "import sqlite3; c=sqlite3.connect('data/patterns.db'); c.execute(\"DELETE FROM pattern_evidence WHERE pattern_id=631 AND (LOWER(document_title) LIKE '%missile%' OR LOWER(document_title) LIKE '%warfare%' OR LOWER(document_title) LIKE '%drone%' OR LOWER(document_title) LIKE '%directed%' OR LOWER(document_title) LIKE '%battlespace%' OR LOWER(document_title) LIKE '%weapon%')\"); c.commit(); print('Cleaned:', c.total_changes)"


##NOTES

Summary of All Fixes Across the Files

1. patterns.py: Stops attaching unrelated military/crisis documents (_military_noise filter + topic_hits >= 2 requirement) and deduplicates UI source chips by normalized title.
2. rd_paper.py:
	• Auto-aligns the 7-Dimension Assessment Matrix table using table-layout: fixed and explicit <colgroup> widths (18%, 17%, 17%, 26%, 22%) so Dimension, Medium, and ACTIVE never wrap mid-word.
	• Adds @page page numbering (Page X of Y) and page-break-before: always on Sections 5, 6, 9, and 10 so sections start cleanly on their own pages.
	• Formats Section 10 References strictly per APA 7th Edition (hanging indent, italics on titles, alphabetical order A -> Z, no "Sentinel Engineering Corpus" or /api/... paths).
3. hypothesis_decision.py: Retains H₀ (HY = 0) cleanly whenever NSIS < 0.6524 or Section 5.2b metrics are untested.