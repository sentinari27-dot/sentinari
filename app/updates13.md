I see every single one of those issues clearly across your screenshot (#631), the generated PDF (Pattern ID: 631), and the APA 7th Edition Reference Guide. Here is what is happening and how we fix all five items cleanly:

1. Why the UI Still Shows Bloated Sources (#631)

• Look at the screenshot for Pattern #631: Source dataset(s): Russia's Strategic Integration... Wilson-Durham_MissileThreat... is saved directly in the SQLite pattern_evidence table when the pattern is created (before rd_paper.py ever runs).
• Then, in rd_paper.py, Step 2 (for ev in (pattern.get("evidence") or []): _add_source(...)) unconditionally ingested all of pattern.get("evidence") without checking relevance!
• Fix in rd_paper.py: Add a domain/topic relevance filter on pattern.get("evidence") so military/missile PDFs attached during pattern discovery are filtered out before any LLM call or bibliography entry is built.

2. Why Page 5 Table Columns Are Squashed (Dimensi-on, Mediu-m, ACTI-VE)

• In our condensed _PAPER_CSS, word-break: break-word; overflow-wrap: anywhere; inside .card forced narrow table headers (Dimension, Medium, ACTIVE) to wrap mid-word, and table-layout wasn't fixed with explicit column percentages.
• Fix: Set table-layout: fixed; width: 100%; on .rubric-table and table.calc, give .rubric-table th/td word-break: normal; overflow-wrap: break-word;, and assign explicit column widths (18%, 18%, 18%, 26%, 20%).

3. Page Breaks & Page Numbers (Page X of Y)

• Chromium headless --print-to-pdf supports CSS @page rules natively:
	• @page { size: A4; margin: 16mm 14mm 18mm 14mm; @bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 9pt; color: #64748b; } @bottom-left { content: "Pattern ID: ... • Sentinari Unified R&D Paper"; font-size: 9pt; color: #64748b; } }
	• Adding page-break-before: always; break-before: page; to major sections (#section-5-matrix, #pestel-section, #graphs-section, #bib-section) prevents cards and tables from splitting awkwardly across pages.

4. True APA 7th Edition References (Alphabetical Order, No "Sentinel Engineering Corpus" or /api/... URLs)

• Look at Page 15 of your PDF: 1. Sentinel Engineering Corpus. (2025). Challenging_Mathematical_Problems_Design. SMi Sentinel Domains. /api/skill-review/documents/2973/download — that came from _apa_reference() in pattern_report.py falling back to "Sentinel Engineering Corpus" and local /api/... paths.
• Fix: Build a dedicated _format_apa7_citation(meta, title, source_url) helper right inside rd_paper.py following your attached APA 7th Edition Reference Guide:
	• Author(s): Inverted Surname, I. I., & Surname, B. B. (never "Sentinel Engineering Corpus" or "Sentinel War Corpus"—if author is missing, start with the clean Title in italics per APA 7th Edition Section 9.12).
	• (Year). Extracted from published_date or (n.d.). when missing.
	• Title of work in sentence case and italics (underscores replaced with spaces, .pdf stripped).
	• Publisher / Periodical: Included only if genuine (stripping "SMi Sentinel Domains").
	• DOI or External URL: Included only if it starts with https://doi.org or external http(s):// (never local /api/skill-review/... paths, and no period after the URL per the APA 7th guide).
	• Alphabetical Sorting & Re-indexing: Sort the final cited bibliography alphabetically by the first letter of the APA 7th reference (A -> Z), and re-map [1], [2], [3] in the prose to match that alphabetical order!

Drop-In Patch for rd_paper.py (Block 1 of 3 — CSS, Page Numbers, & APA 7th Formatter)

Replace lines 35–135 (from _PAPER_CSS = """ through def _normalize_doc_title) in rd_paper.py with this block:


##PYTHON

_PAPER_CSS = """
  @page {
    size: A4;
    margin: 16mm 14mm 18mm 14mm;
    @bottom-left { content: "Sentinari Unified R&D Validation Paper"; font-family: "Segoe UI", sans-serif; font-size: 8.5pt; color: #64748b; }
    @bottom-right { content: "Page " counter(page) " of " counter(pages); font-family: "Segoe UI", sans-serif; font-size: 8.5pt; font-weight: 600; color: #334155; }
  }
  .eng-tag { position: relative; display: inline-block; border-bottom: 1.5px dotted #6366f1; cursor: help; font-weight: 600; color: #1e293b; padding: 0 2px; border-radius: 3px; }
  .eng-badge-tag { cursor: help; }
  .param-guide-card { background: #fff; border: 1px solid #cbd5e1; border-radius: 12px; padding: 14px 16px; margin: 14px 0; break-inside: avoid; }
  .param-guide-header { display: flex; align-items: flex-start; gap: 10px; margin-bottom: 10px; padding-bottom: 8px; border-bottom: 1px solid #f1f5f9; }
  .guide-icon { font-size: 20px; } .guide-title { font-weight: 700; font-size: 13.5px; color: #0f172a; } .guide-subtitle { font-size: 11.5px; color: #64748b; }
  .param-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-bottom: 10px; }
  .param-card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px 10px; }
  .param-badge { display: inline-block; font-size: 10.5px; font-weight: 700; padding: 2px 7px; border-radius: 5px; margin-bottom: 4px; font-family: Consolas, monospace; }
  .badge-blue { background: #eff6ff; color: #1d4ed8; } .badge-indigo { background: #eef2ff; color: #4338ca; } .badge-purple { background: #faf5ff; color: #7e22ce; }
  .badge-emerald { background: #ecfdf5; color: #047857; } .badge-amber { background: #fffbeb; color: #b45309; } .badge-cyan { background: #ecfeff; color: #0e7490; }
  .badge-teal { background: #f0fdfa; color: #0f766e; } .badge-rose { background: #fff1f2; color: #be123c; }
  .param-desc { font-size: 11px; line-height: 1.45; color: #475569; margin: 0; }
  .band-legend-strip { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding-top: 8px; border-top: 1px solid #f1f5f9; font-size: 11px; }
  .band-chip { padding: 2px 9px; border-radius: 999px; font-size: 10.5px; font-weight: 600; }
  .chip-level-1 { background: #f1f5f9; color: #475569; } .chip-level-2 { background: #fffbeb; color: #b45309; } .chip-level-3 { background: #ecfdf5; color: #047857; }

  /* Auto-aligned Rubric & Metric Tables (prevents column squashing) */
  .rubric-table { width: 100%; table-layout: fixed; border-collapse: collapse; margin: 12px 0; font-size: 11.5px; line-height: 1.5; word-break: normal; overflow-wrap: break-word; }
  .rubric-table th { padding: 9px 8px; font-weight: 700; text-align: left; border-top: 1px solid #cbd5e1; border-bottom: 1.5px solid #0f172a; background: #f8fafc; white-space: nowrap; }
  .rubric-table td { padding: 10px 8px; vertical-align: top; border-bottom: 1px solid #e2e8f0; word-break: normal; overflow-wrap: break-word; }
  .rubric-table tr { break-inside: avoid; page-break-inside: avoid; }
  .rubric-dim-head { font-weight: 700; font-size: 12.5px; color: #0f172a; margin-bottom: 3px; }
  .rubric-dim-scores { font-size: 10.5px; color: #64748b; line-height: 1.4; }
  .rubric-active-high { color: #065f46; font-weight: 600; background: rgba(16,185,129,0.06) !important; }
  .rubric-active-med { color: #92400e; font-weight: 600; background: rgba(245,158,11,0.06) !important; }
  .active-badge-tag { display: inline-block; font-size: 9.5px; font-weight: 800; text-transform: uppercase; padding: 2px 6px; border-radius: 4px; margin-bottom: 4px; white-space: nowrap; }
  .active-tag-high { background: #10b981; color: #fff; } .active-tag-med { background: #f59e0b; color: #fff; } .active-tag-low { background: #64748b; color: #fff; }
  .overall-impact-badge { font-weight: 700; font-size: 12px; padding: 4px 12px; border-radius: 999px; display: inline-block; }
  .overall-high { background: #ecfdf5; color: #047857; } .overall-med { background: #fffbeb; color: #b45309; } .overall-low { background: #f1f5f9; color: #475569; }
  .measured-card { background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px 14px; margin: 12px 0; break-inside: avoid; }
  .measured-card-title { font-weight: 700; font-size: 12px; color: #0f172a; margin-bottom: 8px; text-transform: uppercase; }
  .measured-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
  .measured-item { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px 10px; font-size: 11px; }
  .measured-item-head { display: flex; justify-content: space-between; font-weight: 700; color: #1e293b; margin-bottom: 3px; }
  .benefits-grid { display: flex; flex-direction: column; gap: 10px; margin-top: 12px; }
  .benefit-card { display: flex; gap: 12px; background: #fff; border: 1px solid #e2e8f0; border-left: 4px solid #10b981; border-radius: 8px; padding: 12px 16px; break-inside: avoid; }
  .benefit-num { font-weight: 800; font-size: 15px; color: #000; min-width: 22px; }
  .benefit-body { flex: 1; font-size: 13px; line-height: 1.6; color: #1e293b; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: "Segoe UI", system-ui, sans-serif; background: #f1f5f9; color: #1e293b; }
  .wrap { max-width: 980px; margin: 0 auto; padding: 20px 18px 50px; }
  .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 14px; padding: 22px 24px; margin-top: 16px; word-break: normal; overflow-wrap: break-word; }
  .page-break { page-break-before: always; break-before: page; }
  .head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; border-bottom: 1px solid #f1f5f9; padding-bottom: 16px; margin-bottom: 16px; }
  .badge { display: inline-block; font-size: 10.5px; font-weight: 800; letter-spacing: 1.2px; text-transform: uppercase; background: #eef2ff; color: #4338ca; padding: 4px 10px; border-radius: 6px; }
  h1 { font-size: 23px; margin: 10px 0 0; line-height: 1.3; }
  .pid { font-family: Consolas, monospace; font-size: 11.5px; background: #f8fafc; border: 1px solid #e2e8f0; padding: 4px 10px; border-radius: 6px; white-space: nowrap; }
  .abstract { font-style: italic; font-family: Georgia, serif; font-size: 13.5px; line-height: 1.7; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 18px; text-align: justify; }
  .hyp-box { background: #eef2ff; border-left: 4px solid #4f46e5; border-radius: 8px; padding: 12px 16px; margin: 10px 0 12px; font-size: 13px; line-height: 1.65; color: #1e1b4b; break-inside: avoid; }
  h3.sec { font-size: 17px; border-left: 4px solid #4f46e5; padding-left: 12px; margin: 0 0 14px; color: #0f172a; break-after: avoid; }
  h4.pestel-dimension { font-size: 13.5px; text-transform: none; color: #0f766e; margin: 14px 0 6px; break-after: avoid; }
  h5.pestel-field { font-size: 12px; font-weight: 700; color: #475569; margin: 8px 0 4px; break-after: avoid; }
  h4.subsec { font-size: 13px; font-weight: 700; text-transform: uppercase; color: #334155; margin: 16px 0 8px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; break-after: avoid; }
  h4.subsec .ind-tag { font-size: 10px; background: #dcfce7; color: #166534; padding: 1px 7px; border-radius: 999px; font-family: Consolas, monospace; }
  p.body { font-size: 13px; line-height: 1.65; white-space: pre-wrap; margin: 0 0 10px; color: #334155; }
  .kw-list { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
  .kw-pill { font-size: 11.5px; font-weight: 600; background: #eef2ff; color: #3730a3; padding: 4px 11px; border-radius: 999px; }
  .stage-strip { display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; margin-top: 12px; }
  .stage-box { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px 10px; font-size: 11px; }
  .stage-box.done { background: #f0fdf4; border-color: #86efac; color: #14532d; }
  .stage-box b { display: block; font-size: 11.5px; margin-bottom: 2px; }
  .arch-flow { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; background: #0f172a; color: #f8fafc; padding: 14px 16px; border-radius: 10px; margin: 10px 0 12px; font-family: Consolas, monospace; font-size: 11.5px; break-inside: avoid; }
  .arch-node { background: #1e293b; border: 1px solid #38bdf8; color: #e0f2fe; padding: 6px 10px; border-radius: 6px; font-weight: 600; }
  .arch-arrow { color: #38bdf8; font-weight: 800; }
  .katexbox { background: #f8fafc; border: 1.5px solid #cbd5e1; border-radius: 10px; padding: 10px 14px; text-align: center; overflow-x: auto; margin: 10px 0; break-inside: avoid; }
  table.calc { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 11.5px; font-family: Consolas, monospace; word-break: normal; }
  table.calc th, table.calc td { border-bottom: 1px solid #e2e8f0; padding: 7px 8px; text-align: right; }
  table.calc th { border-top: 1px solid #cbd5e1; border-bottom: 1.5px solid #0f172a; font-weight: 700; background: #f8fafc; white-space: nowrap; }
  table.calc td:first-child, table.calc th:first-child { text-align: left; }
  table.calc tr { break-inside: avoid; }
  .band-1 { color: #64748b; } .band-2 { color: #b45309; font-weight: 700; } .band-3 { color: #15803d; font-weight: 700; }
  a.inline-cite { font-family: Consolas, monospace; font-size: 11.5px; font-weight: 700; color: #4338ca; background: #eef2ff; padding: 1px 5px; border-radius: 4px; text-decoration: none; }
  ul.benefits, ul.appendix-list { list-style: none; padding: 0; margin: 0; }
  ul.benefits li, ul.appendix-list li { display: block; position: relative; padding-left: 18px; font-size: 13px; line-height: 1.65; margin: 8px 0; color: #334155; }
  ul.benefits li::before, ul.appendix-list li::before { content: "\\2022"; position: absolute; left: 0; color: #4f46e5; font-size: 18px; }
  /* APA 7th Edition Hanging Indent Bibliography */
  .bib-item { padding: 8px 12px 8px 36px; text-indent: -24px; font-size: 12.5px; border-top: 1px solid #f1f5f9; break-inside: avoid; }
  .bib-ref { font-family: Georgia, serif; line-height: 1.65; margin: 0; color: #0f172a; }
  .bib-ref a { color: #1d4ed8; text-decoration: none; word-break: break-all; }
  .graphs-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; margin-top: 12px; }
  .graph-panel { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 12px; padding: 14px 16px; break-inside: avoid; }
  .sdrow { margin: 9px 0; } .sdhead { display: flex; justify-content: space-between; font-size: 11px; font-weight: 700; text-transform: uppercase; margin-bottom: 4px; }
  .track { height: 8px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }
  .fill { height: 100%; background: linear-gradient(90deg, #6366f1, #4f46e5); }
  .top-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }
  .top-btn { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; padding: 6px 12px; border-radius: 8px; border: 1px solid #cbd5e1; background: #fff; color: #1e293b; text-decoration: none; cursor: pointer; }
  .top-btn.primary { background: #4f46e5; color: #fff; border-color: #4f46e5; }
  @media print {
    .top-actions { display: none !important; }
    body { background: #fff !important; }
    .wrap { max-width: 100% !important; padding: 0 !important; }
    .card { box-shadow: none !important; border: 1px solid #cbd5e1 !important; margin-top: 10px !important; }
  }
"""

RECOMMENDED_SOLUTIONS_FALLBACK = (
    "No thesis-relevant uploaded source was assessed as supporting the thesis, so an evidence-backed recommendation cannot be made from the current library; no cited recommendation was generated. Proposed recommendation methodology (not a research finding): verify source relevance, gather primary evidence for the thesis, and define a reproducible test before recommending an intervention."
)

def _cite_key(index: int) -> str:
    return f"[{index}]"

def _normalize_doc_title(title: str) -> str:
    t = re.sub(r"\.[a-z0-9]{2,4}$", "", str(title or "").lower().strip())
    t = re.sub(r"[-_](1|2|copy|final|v\d+)$", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()

def _clean_apa_title(raw_title: str) -> str:
    t = re.sub(r"\.[a-z0-9]{2,4}$", "", str(raw_title or "").strip())
    t = re.sub(r"[_]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return "Untitled work"
    return t[0].upper() + t[1:]

def _format_apa7_authors(raw_authors: str) -> str:
    s = str(raw_authors or "").strip()
    bad_markers = ("sentinel engineering corpus", "sentinel war corpus", "smi sentinel", "unknown", "n/a")
    if not s or any(b in s.lower() for b in bad_markers):
        return ""
    parts = [p.strip() for p in re.split(r"\s*;\s*|\s+and\s+|\s*&\s*", s) if p.strip()]
    formatted: list[str] = []
    for p in parts[:20]:
        if "," in p:
            formatted.append(p)
        else:
            words = p.split()
            if len(words) >= 2 and not words[-1].endswith(")"):
                surname = words[-1]
                initials = " ".join(f"{w[0].upper()}." for w in words[:-1] if w)
                formatted.append(f"{surname}, {initials}")
            else:
                formatted.append(p)
    if not formatted:
        return ""
    if len(formatted) == 1:
        return formatted[0]
    if len(formatted) == 2:
        return f"{formatted[0]}, & {formatted[1]}"
    return ", ".join(formatted[:-1]) + f", & {formatted[-1]}"

def _build_apa7_reference(meta: dict[str, Any], fallback_title: str = "", fallback_url: str = "") -> str:
    """Format strictly per APA 7th Edition (Author, A. A. (Year). Title. Publisher. https://doi.org...)."""
    authors = _format_apa7_authors(str(meta.get("authors") or ""))
    raw_date = str(meta.get("published_date") or "").strip()
    ym = re.search(r"(19|20)\d{2}", raw_date)
    year = ym.group(0) if ym else "n.d."
    title = _clean_apa_title(str(meta.get("title") or fallback_title))
    pub = str(meta.get("publisher") or "").strip()
    if any(b in pub.lower() for b in ("smi sentinel", "sentinel engineering", "sentinel war")):
        pub = ""
    raw_url = str(meta.get("source_url") or fallback_url or "").strip()
    ext_url = raw_url if re.match(r"^https?://", raw_url, re.IGNORECASE) else ""

    if authors:
        head = f"{_html.escape(authors)} ({year}). <i>{_html.escape(title)}</i>."
    else:
        head = f"<i>{_html.escape(title)}</i>. ({year})."
    tail_parts = []
    if pub and pub.lower() not in authors.lower():
        tail_parts.append(f"{_html.escape(pub)}.")
    if ext_url:
        u_esc = _html.escape(ext_url)
        tail_parts.append(f"<a href='{u_esc}' target='_blank' rel='noopener'>{u_esc}</a>")
    return f"{head} {' '.join(tail_parts)}".strip()

def _is_topic_compatible(query_tokens: list[str], title: str, text: str) -> bool:
    """Reject pre-attached evidence that has zero overlap with non-generic thesis keywords."""
    if not query_tokens:
        return True
    hay = f"{title} {text}".lower()
    # Block obvious military/weapons noise unless the query itself asks about military/warfare
    military_terms = ("missile", "directed energy", "unmanned aircraft", "drone swarm", "battlespace", "cyber weapon", "electronic warfare", "warfare")
    if any(m in hay for m in military_terms) and not any(m in " ".join(query_tokens) for m in military_terms):
        return False
    hits = sum(1 for tok in query_tokens if tok in hay)
    return hits >= min(2, len(query_tokens))

def _gather_comprehensive_sources(
    pattern: dict[str, Any],
    fields: list[str],
    *,
    max_docs: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], list[str]]:
    retrieval_started = time.perf_counter()
    max_docs = _rd_source_limit() if max_docs is None else max(10, min(200, int(max_docs)))
    from .db import library_connection
    from .pattern_report import _library_doc

    query_seed = f"{pattern.get('title') or ''} {pattern.get('statement') or ''}".strip()
    stopwords = {
        "with", "from", "that", "this", "discuss", "develop", "solution", "solutions", "analysis", "study", "paper",
        "research", "review", "thesis", "topic", "system", "impact", "global", "index", "report", "using", "based",
        "determine", "enhance", "become", "more", "into", "over", "their", "what", "version", "artificial", "intelligence",
    }
    unique_tokens = list(dict.fromkeys(w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", query_seed) if w.lower() not in stopwords))[:6]

    doc_buckets: dict[str, dict[str, Any]] = {}
    seen_norm_titles: set[str] = set()
    ordered_keys: list[str] = []

    def _add_source(doc_id: int, title: str, excerpt: str, field_name: str, role: str, source_url: str = "", doc_meta: dict[str, Any] | None = None) -> None:
        if not _is_topic_compatible(unique_tokens, title, excerpt):
            return
        norm_title = _normalize_doc_title(title)
        key = f"norm:{norm_title}" if norm_title else f"doc:{doc_id}"
        clean_ex = str(excerpt or "").strip()
        if key not in doc_buckets:
            if len(ordered_keys) >= max_docs or (norm_title and norm_title in seen_norm_titles):
                return
            meta = dict(doc_meta or (_library_doc(doc_id) if doc_id > 0 else {}))
            if not meta.get("title"):
                meta["title"] = title or f"Uploaded Source #{doc_id or len(ordered_keys) + 1}"
            if source_url and not meta.get("source_url"):
                meta["source_url"] = source_url
            if field_name and not meta.get("scientific_field"):
                meta["scientific_field"] = field_name
            apa_html = _build_apa7_reference(meta, fallback_title=str(meta.get("title") or title), fallback_url=str(meta.get("source_url") or source_url))
            apa_plain = re.sub(r"<[^>]+>", "", apa_html)
            doc_buckets[key] = {
                "document_id": doc_id, "title": str(meta.get("title") or title),
                "field": str(meta.get("scientific_field") or field_name or "interdisciplinary"),
                "role": role, "source_url": str(meta.get("source_url") or ""),
                "full_reference": apa_plain, "apa_html": apa_html, "excerpts": [], "seen_prefixes": set(),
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

    try:
        from .retrieval import search_chunks
        for hit in search_chunks(query=query_seed, limit=max_docs, mode="knowledge"):
            score = hit.get("score") or hit.get("similarity")
            if score is not None and float(score) < 0.35:
                continue
            did = int(hit.get("document_id") or 0)
            h_text = str(hit.get("content") or "").strip()
            if h_text:
                _add_source(did, str(hit.get("title") or f"Library Source #{did}").strip(), h_text, str(hit.get("scientific_field") or "general").strip(), "Topic-Matched Library Dataset")
    except Exception:
        pass

    for ev in (pattern.get("evidence") or []):
        ev = ev or {}
        did = int(ev.get("document_id") or 0)
        lbl = str(ev.get("source_title") or ev.get("document_title") or ev.get("title") or f"Document #{did}").strip()
        txt = str(ev.get("chunk_text") or "").strip()
        if txt or lbl:
            _add_source(did, lbl, txt, str(ev.get("field_slug") or ev.get("field") or (fields[0] if fields else "interdisciplinary")).strip(), "Primary Pattern Evidence", str(ev.get("source_url") or "").strip())

    if len(ordered_keys) < 6 and len(unique_tokens) >= 2:
        try:
            with library_connection("gemma") as conn:
                score_expr = " + ".join("(CASE WHEN LOWER(COALESCE(d.title, '') || ' ' || COALESCE(d.topic, '')) LIKE ? THEN 1 ELSE 0 END)" for _ in unique_tokens)
                params = [f"%{tok}%" for tok in unique_tokens]
                doc_rows = conn.execute(
                    f"SELECT d.id, d.title, d.authors, d.publisher, d.published_date, d.source_url, d.source_type, d.scientific_field, d.module, d.topic, ({score_expr}) AS match_score FROM documents d WHERE COALESCE(d.title, '') <> '' AND ({score_expr}) >= 2 ORDER BY match_score DESC, d.id DESC LIMIT ?",
                    [*params, *params, max_docs],
                ).fetchall()
                for r in doc_rows:
                    if len(ordered_keys) >= max_docs:
                        break
                    d = dict(r)
                    did = int(d.get("id") or 0)
                    crow = conn.execute("SELECT content FROM chunks WHERE document_id = ? AND LENGTH(COALESCE(content, '')) >= 80 ORDER BY chunk_index ASC LIMIT 2", (did,)).fetchall()
                    _add_source(did, str(d.get("title") or f"Dataset #{did}"), "\n".join(str(c["content"] or "").strip()[:500] for c in crow), str(d.get("scientific_field") or "interdisciplinary"), "Topic-Matched Corpus Dataset", str(d.get("source_url") or ""), doc_meta=d)
        except Exception:
            pass

    source_records, bibliography, evidence_excerpts = [], [], []
    for idx, key in enumerate(ordered_keys, start=1):
        b = doc_buckets[key]
        combined_ex = "\n".join(b["excerpts"]) if b["excerpts"] else f"Document title: {b['title']}"
        source_records.append({"num": idx, "document_id": b["document_id"], "title": b["title"], "field": b["field"], "role": b["role"], "excerpt": combined_ex[:1200]})
        bibliography.append({"citation_key": _cite_key(idx), "full_reference": b["full_reference"], "apa_html": b["apa_html"], "title": b["title"], "source_url": b["source_url"], "role": b["role"], "document_id": str(b["document_id"] or "")})
        evidence_excerpts.append(f"[{idx}] {b['title']} ({b['field']}): {combined_ex[:800]}")

    logging.getLogger("sentinari.rd_paper").info("R&D evidence retrieval completed in %.2fs (%s clean records)", time.perf_counter() - retrieval_started, len(source_records))
    return source_records, bibliography, evidence_excerpts

def _renumber_report_citations(report: dict[str, Any]) -> dict[str, Any]:
    """Sort the cited bibliography alphabetically per APA 7th Edition and re-index [n] citations."""
    import copy
    out = copy.deepcopy(report)
    bib = list(out.get("bibliography") or [])
    if not bib:
        return out
    old_nums = [int(b.get("_citation_num") or i) for i, b in enumerate(bib, start=1)]
    # Sort alphabetically by APA 7th reference string (ignoring leading punctuation/whitespace)
    paired = sorted(
        zip(bib, old_nums),
        key=lambda pair: re.sub(r"^[^a-z0-9]+", "", str(pair[0].get("full_reference") or pair[0].get("title") or "").lower()),
    )
    mapping = {old: new for new, (_, old) in enumerate(paired, start=1)}

    def _walk(val: Any) -> Any:
        if isinstance(val, str):
            return re.sub(r"\[(\d+)\]", lambda m: f"[{mapping[int(m.group(1))]}]" if int(m.group(1)) in mapping else "", val)
        if isinstance(val, list):
            return [_walk(v) for v in val]
        if isinstance(val, dict):
            return {k: _walk(v) for k, v in val.items()}
        return val

    skip = {"bibliography", "_meta", "matrix_evaluation", "matrix_scores", "economic_analytics", "indicators"}
    out = {k: (v if k in skip else _walk(v)) for k, v in out.items()}
    new_bib = [{**it, "_citation_num": mapping[old], "citation_key": f"[{mapping[old]}]"} for it, old in paired]
    out["bibliography"] = new_bib
    if isinstance(out.get("back_matter"), dict):
        out["back_matter"]["references"] = new_bib
    intro = out.get("introduction_framework")
    if isinstance(intro, dict) and isinstance(intro.get("source_evaluations"), list):
        intro["source_evaluations"] = [{**ev, "source_num": mapping[int(ev["source_num"])]} for ev in intro["source_evaluations"] if isinstance(ev, dict) and str(ev.get("source_num") or "").isdigit() and int(ev["source_num"]) in mapping]
    out.setdefault("_meta", {})["citations_renumbered"] = True
    return out

    bib_rows = "".join(
        f"<div class='bib-item' id='bib-item-{int(b.get('_citation_num') or idx)}'>"
        f"<p class='bib-ref'><b>[{int(b.get('_citation_num') or idx)}]</b> {b.get('apa_html') or _format_apa_ref_html(str(b.get('full_reference') or ''), str(b.get('source_url') or ''))}</p>"
        f"</div>"
        for idx, b in enumerate(bib, start=1)
    ) or "<div class='bib-item'><p class='bib-ref'>No thesis-relevant sources were cited in this report.</p></div>"

  <section class="card page-break" id="section-5-matrix">
    <h3 class="sec">5. Research Status &amp; Assessment Matrix</h3>
    ...
    <table class="rubric-table">
      <colgroup>
        <col style="width:18%;">
        <col style="width:17%;">
        <col style="width:17%;">
        <col style="width:26%;">
        <col style="width:22%;">
      </colgroup>
      <thead>
        <tr>
          <th>Dimension</th>
          <th>Low (1&ndash;15%)</th>
          <th>Medium (16&ndash;50%)</th>
          <th>High (51&ndash;100%)</th>
          <th>Indicators</th>
        </tr>
      </thead>
      <tbody>{''.join(rubric_rows)}</tbody>
    </table>
