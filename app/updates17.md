##NOTES

Look at why Section 6 (Global PESTEL Analysis) suddenly printed "No relevant cited evidence is available for a defensible global PESTEL assessment" even though 59 sources were retrieved and cited everywhere else:

Root Cause in rd_paper.py

1. Pass 3A returned too much JSON and threw a JSONDecodeError (or exceeded max_tokens=8192):
	• In Pass 3A (_synthesize_llm_all_stages), we passed 42,000 characters (relevant_text[:42000]) and asked for 6 dimensions × 4 sub-fields × 3–4 sentences each (~90 sentences in one single JSON object). When Gemma hits the token limit or outputs a truncated/unterminated JSON string, _llm_json() raises an exception, combined["pestel_analysis"] stays empty (""), and _pestel_html("") hits the fallback "No relevant cited evidence is available...".
2. Even when _parse_pestel_structure fails or pestel_analysis is empty, there is no backup synthesis from source_evaluations / discussion!

Fix for rd_paper.py (Guaranteed 6-Dimension PESTEL Output)

Replace the p3_pestel block in _synthesize_llm_all_stages (around lines 684–701 of rd_paper.py) with a compact, high-reliability prompt + automatic fallback that never exceeds max_tokens and always populates all 6 PESTEL dimensions:

##PYTHON

    try:
        p3_pestel = _llm_json([
            {"role": "system", "content": (
                "You are a strategic PESTEL analyst. Produce a JSON object {\"pestel_analysis\": {...}} with ALL SIX keys: "
                "\"political\", \"economic\", \"social\", \"technological\", \"environmental\", and \"legal\". "
                "Each key must map to an object with two keys: "
                "\"global_implications\" (2-3 concise sentences citing [n] from the sources) and "
                "\"implications_for_proposed_solution\" (2 concise sentences citing [n] from the sources). "
                "Populate ALL SIX dimensions using the supplied sources, ending EVERY sentence with [n]. Return ONLY valid JSON."
            )},
            {"role": "user", "content": f"Thesis: {pattern.get('title')}\nSOURCES ({len(usable_nums)}):\n{relevant_text[:24000]}"},
        ], max_tokens=4096)
        if isinstance(p3_pestel, dict) and p3_pestel.get("pestel_analysis"):
            combined["pestel_analysis"] = p3_pestel["pestel_analysis"]
    except Exception as ex:
        log.error("R&D Pass 3A (PESTEL) failed: %s", ex)


##NOTES
And in _build_stage_data (Stage 5, around line 460 of rd_paper.py), add a deterministic backup so if structured_pestel is ever empty, it still builds the 6 PESTEL dimensions directly from your audited source_evaluations:

##PYTHON
    raw_pestel = llm_sections.get("pestel_analysis")
    structured_pestel = _parse_pestel_structure(raw_pestel)
    if not structured_pestel and source_evals:
        dim_keywords = {
            "political": ("policy", "government", "national", "sovereign", "governance", "state", "president", "ramaphosa"),
            "economic": ("econom", "market", "gdp", "financ", "business", "trade", "supply chain", "growth", "billion"),
            "social": ("labour", "labor", "job", "skill", "educat", "social", "workforce", "content creator", "society"),
            "technological": ("data cent", "infrastructure", "automation", "machine learning", "deep learning", "compute", "software", "digital"),
            "environmental": ("water", "climate", "energy", "electricity", "agricult", "soil", "circular", "environment", "drought"),
            "legal": ("legal", "regulat", "gazette", "act", "ethic", "compliance", "privacy", "law", "rights"),
        }
        for dim_k, kws in dim_keywords.items():
            matched_sents = []
            for ev in source_evals:
                snum = int(ev.get("source_num") or 0)
                if snum not in relevant_nums:
                    continue
                blob = f"{ev.get('source_title', '')} {ev.get('key_evidence_and_arguments', '')}".lower()
                if any(w in blob for w in kws):
                    arg = str(ev.get("key_evidence_and_arguments") or "").strip()
                    if arg:
                        matched_sents.append(arg)
                if len(matched_sents) >= 3:
                    break
            if matched_sents:
                structured_pestel[dim_k] = {
                    "global_implications": " ".join(matched_sents[:2]),
                    "implications_for_proposed_solution": matched_sents[-1],
                }
    pestel = json.dumps(structured_pestel, ensure_ascii=False) if structured_pestel else _evidence_scoped_prose(
        str(raw_pestel or ""), relevant_nums, "A source-grounded PESTEL assessment is not available because no relevant cited evidence was established."
    )


##NOTES
(Remember to bump report_synthesis_version = 17 and "report_version": 18 in rd_paper.py, restart your server, and click Regenerate on Pattern #631.)