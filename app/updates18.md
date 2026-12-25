## NOTES

1. Filter PDF-Creator & RSS Noise in _format_apa7_authors (around line 213)

Update bad_markers in _format_apa7_authors so software/RSS strings fall back cleanly to the APA 7th title-first format:

## PYTHON

    bad_markers = (
        "sentinel engineering corpus", "sentinel war corpus", "smi sentinel",
        "unknown", "n/a", "windows", "online2pdf", "manager", "editorial",
        "contributors", "emachine", "admin", "user", "microsoft", "adobe",
    )


## NOTES

Generate Cited Benefits in Pass 1 (_synthesize_llm_all_stages, around line 656)
Add "benefits" (list of 3 cited sentences) to the p1 system prompt in _synthesize_llm_all_stages:

##PYTHON

    try:
        p1 = _llm_json([
            {"role": "system", "content": "Academic R&D synthesizer. Formulate a rigorous Thesis Statement in problem_statement and synthesize thesis-relevant sources in literature_review. Write a 180-240 word abstract in which EVERY sentence ends with at least one [n] citation from the available sources. Cite [n] at the end of EVERY sentence of problem_statement, literature_review, and benefits. Return ONLY valid JSON with keys: \"title\", \"abstract\" (180-240 words), \"keywords\" (list of 5-6 terms), \"problem_statement\", \"literature_review\", \"objectives\" (list of 4-5 measurable objectives), \"benefits\" (list of 3 concise benefit statements, each ending with [n])."},
            {"role": "user", "content": base_context},
        ], max_tokens=4096)
        if isinstance(p1, dict):
            combined.update(p1)
    except Exception as ex:
        log.error("R&D Pass 1 failed: %s", ex)


##NOTES

Use LLM-Cited Benefits When pattern["benefits"] Has No Citations (generate_rd_report, around line 800)
Replace documented = [...] in generate_rd_report with:

##PYTHON
   
   raw_benefits = (rd_data.get("_llm_synthesis") or {}).get("benefits") or re.split(r"\n+|\d+\.\s", str(pattern.get("benefits") or ""))
    if isinstance(raw_benefits, str):
        raw_benefits = [raw_benefits]
    documented = [
        cb for line in raw_benefits
        if len(str(line).strip().lstrip("-\u2022 ")) > 20
        and (cb := _evidence_scoped_prose(str(line).strip().lstrip("-\u2022 ")[:400], relevant_nums, ""))
    ]

##NOTES
(Also update supporting_nums to relevant_nums in render_rd_report_html where benefit_cards is built around line 871 so qualifying sources can also support Section 2 benefits.)

Keep the Final Attribution Card Attached to Section 10 (render_rd_report_html, around line 964)
Place the attribution footer inside <section class="card page-break" id="bib-section"> right after {bib_rows} instead of a separate <section class="card"> so it never overflows onto an orphan final page:

##PYTHON

  <section class="card page-break" id="bib-section">
    <h3 class="sec">10. References ({len(bib)} cited source(s))</h3>
    {bib_rows}
    <div style="text-align:center;padding:16px 8px 4px;margin-top:16px;border-top:1px solid #e2e8f0;break-inside:avoid;">
      <div><b>Conceived, Researched &amp; Engineered by Dr. Pierre C. Wepener</b></div>
      <div style="font-size:12px;color:#64748b;">Inspirari Research Initiative &middot; AI-generated research draft &middot; Treat as informational until verified.</div>
    </div>
  </section>

##NOTES

(Remember to bump report_synthesis_version = 18 and "report_version": 19 in rd_paper.py before restarting your server and clicking Regenerate.)



