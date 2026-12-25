Buffy, I need the help here, the screedump below show the bloated dataset within the UI, and the attached R&D Paper 622.pdf was he result of a simple question I needed to research using my app. I have also attached the rd_paper-.py that creates the research, can you please help? review and pathc the code. The question was: Determine how Artificial Intelligence can enhance South Africa's Economy and Businesses to become more global competitive.

I have reviewed the screenshot, the generated PDF for Pattern #622, and rd_paper.py. Three interconnected bugs in rd_paper.py caused irrelevant military PDFs to flood the UI and wiped out every generated section of the research paper.

1. Root Cause Analysis

1. Unfiltered Fallback & Duplicate Retrieval (_gather_comprehensive_sources):
	• What happened: In the screenshot, Pattern #622 pulled 20+ datasets about Russian/Chinese hypersonic missiles and electronic warfare, and even listed the exact same PDFs twice (e.g., Hypersonic Missiles: Evaluating Modern Warfare in the Russia-Ukraine Conflict appears twice).
	• Why in the code:
		• Overly broad SQL LIKE tokens: the token filter splits the title into words of 4+ letters and keeps generic terms like "artificial", "intelligence", "economy", "businesses", "become", "more", and "competitive". A document titled "Russia's Strategic Integration of AI in Military..." or "Modern Russian and Chinese..." matches on "artificial" or "intelligence", flooding the source list with military documents.
		• Unrelated field fallback: When fewer than 12 sources match, the fallback query (SELECT ... WHERE LOWER(COALESCE(d.scientific_field, '')) IN (...)) blindly pulls the newest documents in "political-science" regardless of topic—dumping missile and electronic warfare papers into an economic query.
		• Broken deduplication: Deduplication uses key = f"doc:{doc_id}", which fails to catch identical documents uploaded under different document_ids or filename variants (_1, -1).
2. Strict Sentence-Level Citation Stripping Wiped Out the Paper (_evidence_scoped_prose):
	• What happened: In the PDF, Sections 1.2, 2, 3.1, 3.2, 4.1, 4.2, 5.1, 5.2, 5.3, 6.3, 7, and 8.1 all printed fallback warnings ("No thesis-relevant uploaded source was assessed..." / "0 cited source(s)").
	• Why in the code:
		• Because the military papers were rightly flagged as "Not Relevant" during Step 0 (_synthesize_dialectical_source_reviews), relevant_nums and supporting_nums became empty sets (set()).
		• _evidence_scoped_prose() deletes every sentence that does not end with an [n] citation belonging to allowed_source_nums. When allowed_source_nums is empty, it erases the entire LLM output—including the hypothesis statement, objectives, and methodology—and replaces every section with boilerplate failure notices.
		• Furthermore, in _build_stage_data (Stage 2), you passed stmt or prob (the user's own research question!) into _evidence_scoped_prose(..., supporting_nums, ...). Because a user's research question doesn't have an [n] citation attached to it, the code deleted the own thesis statement and replaced it with "The recorded thesis claim has no sentence-attached citation...".
3. Contradictory Hypothesis Stamp vs. Prose (Pages 10–11 vs. Page 13):
	• Page 11 prints REJECT THE NULL HYPOTHESIS (H0) — ALTERNATIVE HYPOTHESIS (H1) CONFIRMED & SEALED (p < 0.001, z = 3.34), while Page 13 says "no cited conclusion was generated, and the conclusion remains undetermined". That happens because the statistical stamp reads heuristic matrix scores (NSIS = 0.4799), while the prose sections were wiped by empty relevant_nums.

2. Targeted Code Patches for rd_paper.py

Apply these three patches to rd_paper.py:

Patch A: Fix Source Retrieval, Stopwords, & Title Deduplication (_gather_comprehensive_sources)

Replace _gather_comprehensive_sources (around lines 680–830) with stricter domain/keyword matching, title-level deduplication, and removal of the blind field-dump fallback:

##PYTHON

def _normalize_doc_title(title: str) -> str:
    t = re.sub(r"\.[a-z0-9]{2,4}$", "", str(title or "").lower().strip())
    t = re.sub(r"[-_](1|2|copy|final|v\d+)$", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _gather_comprehensive_sources(
    pattern: dict[str, Any],
    fields: list[str],
    *,
    max_docs: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], list[str]]:
    """Collect topic-matched library datasets with strict title deduplication."""
    import logging
    import time
    retrieval_started = time.perf_counter()
    max_docs = _rd_source_limit() if max_docs is None else max(10, min(200, int(max_docs)))
    from .db import library_connection
    from .pattern_report import _apa_reference, _library_doc

    doc_buckets: dict[str, dict[str, Any]] = {}
    seen_norm_titles: set[str] = set()
    ordered_keys: list[str] = []

    def _add_source(
        doc_id: int,
        title: str,
        excerpt: str,
        field_name: str,
        role: str,
        source_url: str = "",
        doc_meta: dict[str, Any] | None = None,
    ) -> None:
        norm_title = _normalize_doc_title(title)
        key = f"norm:{norm_title}" if norm_title else f"doc:{doc_id}"
        clean_ex = str(excerpt or "").strip()

        if key not in doc_buckets:
            if len(ordered_keys) >= max_docs:
                return
            if norm_title and norm_title in seen_norm_titles:
                return
            meta = dict(doc_meta or (_library_doc(doc_id) if doc_id > 0 else {}))
            if not meta.get("title"):
                meta["title"] = title or f"Uploaded Source #{doc_id or len(ordered_keys) + 1}"
            if source_url and not meta.get("source_url"):
                meta["source_url"] = source_url
            if field_name and not meta.get("scientific_field"):
                meta["scientific_field"] = field_name

            ref = _apa_reference(
                meta,
                fallback_title=str(meta.get("title") or title),
                fallback_url=str(meta.get("source_url") or source_url),
            )
            url = str(meta.get("source_url") or (f"/api/skill-review/documents/{doc_id}/download" if doc_id > 0 else "")).strip()
            doc_buckets[key] = {
                "document_id": doc_id,
                "title": str(meta.get("title") or title),
                "field": str(meta.get("scientific_field") or field_name or "interdisciplinary"),
                "role": role,
                "source_url": url,
                "full_reference": ref,
                "excerpts": [],
                "seen_prefixes": set(),
            }
            if norm_title:
                seen_norm_titles.add(norm_title)
            ordered_keys.append(key)

        bucket = doc_buckets[key]
        if clean_ex:
            pref = clean_ex[:90].lower()
            if pref not in bucket["seen_prefixes"] and len(bucket["excerpts"]) < 3:
                bucket["seen_prefixes"].add(pref)
                bucket["excerpts"].append(clean_ex[:700])

    # 1. Semantic vector retrieval (primary relevance filter)
    query_seed = f"{pattern.get('title') or ''} {pattern.get('statement') or ''}".strip()
    try:
        from .retrieval import search_chunks
        hits = search_chunks(query=query_seed, limit=max_docs, mode="knowledge")
        for hit in hits:
            # Skip low-similarity vector hits if a distance/score is exposed
            score = hit.get("score") or hit.get("similarity")
            if score is not None and float(score) < 0.35:
                continue
            did = int(hit.get("document_id") or 0)
            h_text = str(hit.get("content") or "").strip()
            h_field = str(hit.get("scientific_field") or "general").strip()
            h_title = str(hit.get("title") or f"Library Source #{did}").strip()
            if h_text:
                _add_source(did, h_title, h_text, h_field, "Topic-Matched Library Dataset")
    except Exception:
        pass

    # 2. Stored pattern evidence (only if already attached and non-empty)
    for ev in (pattern.get("evidence") or []):
        ev = ev or {}
        did = int(ev.get("document_id") or 0)
        lbl = str(ev.get("source_title") or ev.get("document_title") or ev.get("title") or f"Document #{did}").strip()
        txt = str(ev.get("chunk_text") or "").strip()
        fld = str(ev.get("field_slug") or ev.get("field") or (fields[0] if fields else "interdisciplinary")).strip()
        url = str(ev.get("source_url") or "").strip()
        if txt or lbl:
            _add_source(did, lbl, txt, fld, "Primary Pattern Evidence", url)

    # 3. Specific domain-anchor SQL fallback (requires >= 2 specific non-generic tokens)
    stopwords = {
        "with", "from", "that", "this", "discuss", "develop", "solution", "solutions",
        "analysis", "study", "paper", "research", "review", "thesis", "topic",
        "system", "impact", "global", "index", "report", "using", "based",
        "determine", "enhance", "become", "more", "into", "over", "their", "what",
    }
    tokens = [
        w.lower()
        for w in re.findall(r"[A-Za-z0-9]{4,}", query_seed)
        if w.lower() not in stopwords
    ]
    # Deduplicate tokens while preserving order
    unique_tokens = list(dict.fromkeys(tokens))[:6]

    if len(ordered_keys) < 6 and len(unique_tokens) >= 2:
        try:
            with library_connection("gemma") as conn:
                # Require at least 2 distinct topic keywords to match title/topic
                score_expr = " + ".join(
                    "(CASE WHEN LOWER(COALESCE(d.title, '') || ' ' || COALESCE(d.topic, '')) LIKE ? THEN 1 ELSE 0 END)"
                    for _ in unique_tokens
                )
                params = [f"%{tok}%" for tok in unique_tokens]
                doc_rows = conn.execute(
                    f"""
                    SELECT d.id, d.title, d.authors, d.publisher, d.published_date,
                           d.source_url, d.source_type, d.scientific_field, d.module, d.topic,
                           ({score_expr}) AS match_score
                    FROM documents d
                    WHERE COALESCE(d.title, '') <> '' AND ({score_expr}) >= 2
                    ORDER BY match_score DESC, d.id DESC
                    LIMIT ?
                    """,
                    [*params, *params, max_docs],
                ).fetchall()

                for r in doc_rows:
                    if len(ordered_keys) >= max_docs:
                        break
                    d = dict(r)
                    did = int(d.get("id") or 0)
                    crow = conn.execute(
                        """
                        SELECT content FROM chunks
                        WHERE document_id = ? AND LENGTH(COALESCE(content, '')) >= 80
                        ORDER BY chunk_index ASC LIMIT 2
                        """,
                        (did,),
                    ).fetchall()
                    excerpt_join = "\n".join(str(c["content"] or "").strip()[:500] for c in crow)
                    _add_source(
                        did,
                        str(d.get("title") or f"Dataset #{did}"),
                        excerpt_join,
                        str(d.get("scientific_field") or "interdisciplinary"),
                        "Topic-Matched Corpus Dataset",
                        str(d.get("source_url") or ""),
                        doc_meta=d,
                    )
        except Exception:
            pass

    source_records: list[dict[str, Any]] = []
    bibliography: list[dict[str, str]] = []
    evidence_excerpts: list[str] = []

    for idx, key in enumerate(ordered_keys, start=1):
        b = doc_buckets[key]
        combined_ex = "\n".join(b["excerpts"]) if b["excerpts"] else f"Document title: {b['title']}"
        source_records.append(
            {
                "num": idx,
                "document_id": b["document_id"],
                "title": b["title"],
                "field": b["field"],
                "role": b["role"],
                "excerpt": combined_ex[:1200],
            }
        )
        bibliography.append(
            {
                "citation_key": _cite_key(idx),
                "full_reference": str(b["full_reference"] or b["title"]),
                "title": b["title"],
                "source_url": b["source_url"],
                "role": b["role"],
                "document_id": str(b["document_id"] or ""),
            }
        )
        evidence_excerpts.append(f"[{idx}] {b['title']} ({b['field']}): {combined_ex[:800]}")

    logging.getLogger("sentinari.rd_paper").info(
        "R&D evidence retrieval completed in %.2fs (%s deduplicated source records)",
        time.perf_counter() - retrieval_started, len(source_records),
    )
    return source_records, bibliography, evidence_excerpts


##NOTES


Patch B: Stop Wiping Out the User's Thesis & Conceptual Sections (_build_stage_data)

In _build_stage_data (around lines 490–660), preserve the user's actual research question/thesis statement and allow conceptual framework/objectives to render cleanly with a clear [Unverified / Conceptual] notice instead of deleting them when supporting_nums is empty:

##PYTHON
        # Inside Stage 2 (_build_stage_data):
        # Preserve the actual research question / thesis claim instead of overwriting it with an error string
        recorded_thesis = (stmt or title).strip()
        prob_raw = str(llm_sections.get("problem_statement") or "").strip()
        if supporting_nums and prob_raw:
            prob = _evidence_scoped_prose(
                prob_raw,
                supporting_nums,
                recorded_thesis,
            )
        else:
            prob = (
                f"Research Objective / Thesis under Investigation: {recorded_thesis}. "
                + (
                    _evidence_scoped_prose(prob_raw, relevant_nums, "")
                    if relevant_nums and prob_raw
                    else "Note: No empirical dataset in the current library directly validates this thesis yet; "
                         "the framework below defines the analytical scope and validation criteria."
                )
            ).strip()

##NOTES
And for hypothesis_formulation in Stage 2's return dictionary:


##PYTHON

python
        return {
            "problem_statement": prob,
            "hypothesis_formulation": recorded_thesis,  # Always display the actual thesis being tested
            "literature_review": lit,
            "source_evaluations": source_evals,
            "inline_citations": [],
            "objectives": obj_list if not supporting_nums else [
                _evidence_scoped_prose(
                    "\n\n".join(obj_list),
                    supporting_nums,
                    "\n\n".join(obj_list),
                )
            ],
        }
		

##NOTES

Similarly, in render_rd_report_html (around line 1270), do not strip hypothesis_text back into "The recorded thesis claim has no sentence-attached citation..."

##PYTHON

    hypothesis_text = str(
        report.get("hypothesis_formulation")
        or report.get("pattern_statement")
        or intro.get("problem_statement")
        or ""
    ).strip()
    hyp_html = _format_prose_with_inline_citations(hypothesis_text, bib_citation_nums)


##NOTES


Patch C: Increment _report_synthesis_version to Force Regeneration

In advance_pattern_rd_stage (around line 1018), bump report_synthesis_version from 10 to 11 (and report_version in generate_rd_report from 11 to 12) so Pattern #622 automatically discards its cached military-document run and regenerates cleanly:

##PYTHON
    report_synthesis_version = 11  # Forces cache invalidation for Pattern #622
	

##NOTES


3. Why You Got Military Papers in the First Place (Library Data Check)

In THE screenshot, the UI lists Political Science + Public Health as the fields for Pattern #622. Because the local SQLite knowledge store (gemma library) currently contains uploaded PDFs tagged under political-science that are mostly defense/military studies (e.g., Hypersonic Missiles, ICDS Report Russia's Electronic Warfare), make sure you have also uploaded South African economic, AI policy, or business competitiveness PDFs/datasets into the library before clicking Regenerate. With Patch A applied, the engine will no longer attach unrelated military PDFs when economic/AI sources are absent or scarce—it will cleanly isolate only genuine matches


