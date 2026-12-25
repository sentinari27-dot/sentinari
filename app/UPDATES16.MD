##NOTES
Patch 1: hypothesis_decision.py (Force Verification Stamp onto Its Own Page)

In render_hypothesis_decision_stamp_html, add page-break-before:always;break-before:page;break-inside:avoid; to the outer <div class="hypothesis-stamp-certificate" id="hypothesisDecisionStamp" ...> style attribute:

##PYTHON

    return f"""<div class="hypothesis-stamp-certificate" id="hypothesisDecisionStamp" style="border:{bdr};background:{bg};border-radius:14px;padding:22px 24px;margin-top:20px;page-break-before:always;break-before:page;break-inside:avoid;">


##NOTES


Patch 2: rd_paper.py — Dedicated PESTEL Retrieval + Split Pass 3A/3B Prompts

In rd_paper.py:
1. Increase source limit (_rd_source_limit, line 472) from 40 to 80 and add the PESTEL & South Africa Corpus Sweep inside _gather_comprehensive_sources right after the unique_tokens SQL block (around line 548, before source_records, bibliography, evidence_excerpts = [], [], []):


##PYTHON
    if len(ordered_keys) < max_docs:
        try:
            with library_connection("gemma") as conn:
                pestel_rows = conn.execute(
                    """
                    SELECT d.id, d.title, d.authors, d.publisher, d.published_date,
                           d.source_url, d.source_type, d.scientific_field, d.module, d.topic
                    FROM documents d
                    WHERE LOWER(COALESCE(d.title, '') || ' ' || COALESCE(d.topic, '')) LIKE '%pestel%'
                       OR LOWER(COALESCE(d.title, '') || ' ' || COALESCE(d.topic, '')) LIKE '%pestle%'
                       OR (
                           LOWER(COALESCE(d.title, '') || ' ' || COALESCE(d.topic, '')) LIKE '%south africa%'
                           AND (
                               LOWER(COALESCE(d.title, '')) LIKE '%econom%'
                               OR LOWER(COALESCE(d.title, '')) LIKE '%polic%'
                               OR LOWER(COALESCE(d.title, '')) LIKE '%technolog%'
                               OR LOWER(COALESCE(d.title, '')) LIKE '%environment%'
                               OR LOWER(COALESCE(d.title, '')) LIKE '%legal%'
                               OR LOWER(COALESCE(d.title, '')) LIKE '%social%'
                           )
                       )
                    ORDER BY d.id DESC
                    LIMIT ?
                    """,
                    (max_docs,),
                ).fetchall()
                for r in pestel_rows:
                    if len(ordered_keys) >= max_docs:
                        break
                    d = dict(r)
                    did = int(d.get("id") or 0)
                    crow = conn.execute(
                        "SELECT content FROM chunks WHERE document_id = ? AND LENGTH(COALESCE(content, '')) >= 80 ORDER BY chunk_index ASC LIMIT 3",
                        (did,),
                    ).fetchall()
                    _add_source(
                        did,
                        str(d.get("title") or f"Dataset #{did}"),
                        "\n".join(str(c["content"] or "").strip()[:600] for c in crow),
                        str(d.get("scientific_field") or "interdisciplinary"),
                        "PESTEL & Regional Corpus Dataset",
                        str(d.get("source_url") or ""),
                        doc_meta=d,
                    )
        except Exception:
            pass


##NOTES
Split Pass 3 in _synthesize_llm_all_stages (lines 642–651) into Pass 3A (all 6 PESTEL dimensions) and Pass 3B (at least 5 multi-sentence Recommendation paragraphs + 3-paragraph Conclusion):

##PYTHON
    try:
        p3_pestel = _llm_json([
            {"role": "system", "content": (
                "You are a strategic PESTEL analyst. Using ALL supplied source excerpts (especially South African and global policy, "
                "economic, social, technological, environmental/water/energy, and legal/regulatory sources), produce a comprehensive "
                "\"pestel_analysis\" JSON object with ALL SIX keys: \"political\", \"economic\", \"social\", \"technological\", "
                "\"environmental\", and \"legal\". Each key must map to an object with keys: "
                "\"global_implications\" (3-4 detailed sentences citing [n]), "
                "\"implications_for_proposed_solution\" (2-3 detailed sentences citing [n]), "
                "\"opportunities\" (2-3 sentences citing [n]), and \"risks_constraints\" (2-3 sentences citing [n]). "
                "Every single dimension MUST be populated from the excerpts with [n] citations at the end of every sentence. Return ONLY valid JSON."
            )},
            {"role": "user", "content": f"Thesis: {pattern.get('title')}\nALL RELEVANT SOURCES ({len(usable_nums)} documents):\n{relevant_text[:42000]}"},
        ], max_tokens=8192)
        if isinstance(p3_pestel, dict) and p3_pestel.get("pestel_analysis"):
            combined["pestel_analysis"] = p3_pestel["pestel_analysis"]
    except Exception as ex:
        log.error("R&D Pass 3A (PESTEL) failed: %s", ex)

    try:
        p3_rec = _llm_json([
            {"role": "system", "content": (
                "You are a senior policy and R&D strategist. Write:\n"
                "1. \"recommended_solutions\": A comprehensive, multi-paragraph action plan containing AT LEAST 5 distinct numbered paragraphs "
                "(1. Governance & National AI Policy Reform, 2. Sectoral Economic & Financial Competitiveness, 3. Technological Infrastructure, "
                "Data Centers & BPM/Supply-Chain Automation, 4. Human Capital, Education & Equitable Labor Transition, 5. Environmental, Water "
                "& Resource Resilience). Each paragraph must be 4-6 sentences long, explain trade-offs/limitations, and cite [n] at the end of every sentence.\n"
                "2. \"conclusion\": A comprehensive 3-paragraph synthesis evaluating the thesis against supporting and qualifying evidence, citing [n].\n"
                "3. \"future_scope\": A 2-paragraph validation and research roadmap citing [n].\n"
                "Return ONLY valid JSON with keys: \"recommended_solutions\", \"conclusion\", \"future_scope\"."
            )},
            {"role": "user", "content": f"Thesis: {pattern.get('title')}\nSources:\n{relevant_text[:34000]}\n\nDiscussion:\n{str(combined.get('discussion') or '')[:18000]}"},
        ], max_tokens=8192)
        if isinstance(p3_rec, dict):
            combined.update(p3_rec)
    except Exception as ex:
        log.error("R&D Pass 3B (Recommendations & Conclusions) failed: %s", ex)


##NOTES

Patch 3: rd_paper.py — Section Page Breaks, Blank Page Fix & Version Bump

1. In render_rd_report_html (lines 906–932), replace the bottom sections so 5.3 Discussion, 6. Global PESTEL Analysis, 7. Evidence-Based Recommendations, and 8. Conclusions & Next Steps each start on their own page, and Section 9 flows cleanly without producing a blank Page 15:

##PYTHON

    <div class="page-break">
      <h4 class="subsec" style="margin-top:0;">5.3 Discussion <span class="ind-tag">Indicator 12/15 &#10003;</span></h4>
      <p class="body">{disc_html}</p>
    </div>
  </section>

  <section class="card page-break" id="pestel-section"><h3 class="sec">6. Global PESTEL Analysis</h3>{pestel_html}</section>

  <section class="card page-break" id="recommended-solutions"><h3 class="sec">7. Evidence-Based Recommendations</h3><div class="rec-list">{rec_sol_html}</div></section>

  <section class="card page-break"><h3 class="sec">8. Conclusions &amp; Next Steps</h3>
    <h4 class="subsec">8.1 Conclusion &amp; Thesis Evaluation <span class="ind-tag">Indicator 13/15 &#10003;</span></h4>{viab_html}
    <h4 class="subsec">8.2 Proposed Future Validation Methodology <span class="ind-tag">Indicator 14/15 &#10003;</span></h4><p class="body">{future_html}</p>
    <h4 class="subsec">8.3 Appendices</h4><ul class="appendix-list">{appendices_html or '<li>None attached.</li>'}</ul>
  </section>

  <section class="card" id="graphs-section" style="break-inside:avoid;"><h3 class="sec">9. Consolidated Visual Analytics &amp; Assessment Matrix Graphs</h3>
    <div class="graphs-grid">
      <div class="graph-panel"><h4 class="subsec" style="margin-top:0;">Figure 9.1 &mdash; Systemic Sustainability Matrix (SD<sub>i</sub>%)</h4>{sd_rows}</div>
      <div class="graph-panel"><h4 class="subsec" style="margin-top:0;">Figure 9.2 &mdash; Coupled Bell-Curve Simulator</h4><canvas id="bellCurveChart" width="450" height="260"></canvas></div>
    </div>
  </section>

  <section class="card page-break" id="bib-section"><h3 class="sec">10. References ({len(bib)} cited source(s))</h3>{bib_rows}</section>

##NOTES

2. Bump cache versions in rd_paper.py:
	• Line 659: report_synthesis_version = 16
	• Line 805: "report_version": 17
	• Line 819: ... >= 17
3. Also remove duplicate file patterns.py if it is sitting unused alongside the active patterns.py (which contains your CadQuery/Blender/Vision routes).
