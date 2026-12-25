def _clean_llm_prose(value: Any) -> str:
    """Format dict/list abstracts into labeled paragraphs and strip literal \\n or trailing \\."""
    if isinstance(value, dict):
        parts = []
        for k, v in value.items():
            clean_v = _clean_llm_prose(v)
            if clean_v:
                parts.append(f"**{str(k).strip()}:** {clean_v}")
        return "\n\n".join(parts)
    if isinstance(value, list):
        return "\n\n".join(_clean_llm_prose(item) for item in value if _clean_llm_prose(item))

    text = str(value or "").strip()
    text = text.replace("\\r\\n", "\n").replace("\\n", "\n")
    text = re.sub(r"\\\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def _format_journal_prose(value: Any, max_cite: int) -> str:
    """Clean prose, link [n] citations, and convert **bold** / *italic* to HTML tags."""
    cleaned = _clean_llm_prose(value)
    linked = _format_prose_with_inline_citations(cleaned, max_cite)
    linked = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", linked)
    linked = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", linked)
    return linked


def _humanize_slug_title(ref: str, raw_title: str) -> str:
    """Clean underscore/hyphen filename slugs in APA references for external publication."""
    title = str(raw_title or "").strip()
    if title and " " not in title and ("_" in title or "-" in title):
        readable = re.sub(r"[_-]+", " ", title).strip()
        readable = re.sub(r"\b(pm\d+|v\d+|\d{3,})\b", "", readable, flags=re.IGNORECASE).strip()
        if readable:
            ref = ref.replace(title, readable.title())
    return ref


def _prune_and_renumber_article(
    html_body: str,
    bibliography: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Keep only cited sources, deduplicate titles, strip local /api paths, and renumber [1..N]."""
    cited_order: list[int] = []
    for m in re.finditer(r"\[(\d+)\]", html_body):
        num = int(m.group(1))
        if 1 <= num <= len(bibliography) and num not in cited_order:
            cited_order.append(num)

    seen_titles: dict[str, int] = {}
    old_to_new: dict[int, int] = {}
    clean_bib: list[dict[str, Any]] = []

    for old_num in cited_order:
        entry = dict(bibliography[old_num - 1])
        norm_title = re.sub(r"[^a-z0-9]+", "", str(entry.get("title") or "").lower())
        if norm_title and norm_title in seen_titles:
            old_to_new[old_num] = seen_titles[norm_title]
            continue

        new_num = len(clean_bib) + 1
        if norm_title:
            seen_titles[norm_title] = new_num
        old_to_new[old_num] = new_num

        ref_str = _humanize_slug_title(str(entry.get("full_reference") or ""), str(entry.get("title") or ""))
        ref_str = re.sub(r"\s*/api/skill-review/documents/\d+/download\b", "", ref_str).strip()
        src_url = str(entry.get("source_url") or "")
        if src_url.startswith("/api/"):
            src_url = ""

        entry["full_reference"] = ref_str
        entry["source_url"] = src_url
        entry["_citation_num"] = new_num
        clean_bib.append(entry)

    def _replace_cite(m: re.Match[str]) -> str:
        old_n = int(m.group(1) or m.group(2))
        if old_n in old_to_new:
            new_n = old_to_new[old_n]
            return f'<a href="#bib-item-{new_n}" class="inline-cite">[{new_n}]</a>'
        return ""

    updated_body = re.sub(r'<a[^>]*>\[(\d+)\]</a>|\[(\d+)\]', _replace_cite, html_body)
    return updated_body, clean_bib
def render_scholarly_article_html(article: dict[str, Any]) -> str:
    """Render full ~30-page journal article with Cover Page, Index, List of Figures/Tables, and Bibliography."""
    e = _html.escape
    pid = int(article["pattern_id"])
    plan = article["manuscript"]["plan"]
    themes = article["manuscript"]["themes"]
    closing = article["manuscript"]["closing"]
    bib = article.get("bibliography") or []
    max_cite = len(bib)
    ev = article.get("matrix_evaluation") or {}

    sections_toc: list[dict[str, Any]] = [
        {"id": "sec-1", "number": "1", "title": "Introduction & Research Context", "subsections": []},
        {"id": "sec-2", "number": "2", "title": "Cross-Domain Corpus Methodology", "subsections": []},
    ]
    figures_list: list[dict[str, str]] = [
        {"id": "fig-1", "caption": "Cross-Domain Knowledge Synthesis & Domain Distribution Profile"},
    ]
    tables_list: list[dict[str, str]] = []

    body_blocks: list[str] = []
    sec_num = 3
    for theme in themes:
        sec_id = f"sec-{sec_num}"
        subs_toc = []
        sub_html_parts = []
        for s_idx, sub in enumerate(theme.get("subsections") or [], start=1):
            sub_id = f"sec-{sec_num}-{s_idx}"
            sub_num = f"{sec_num}.{s_idx}"
            subs_toc.append({"id": sub_id, "number": sub_num, "title": sub.get("subtitle", "")})
            sub_body = _format_journal_prose(sub.get("body", ""), max_cite)
            sub_html_parts.append(
                f"<h3 id='{sub_id}'>{e(sub_num)} {e(sub.get('subtitle', ''))}</h3>"
                f"<div style='white-space:pre-wrap;text-align:justify;'>{sub_body}</div>"
            )

        tbl_html = ""
        comp_rows = theme.get("comparative_table") or []
        if comp_rows:
            tbl_id = f"tbl-{len(tables_list) + 1}"
            tbl_caption = f"Comparative Synthesis Matrix — {theme.get('title', '')}"
            tables_list.append({"id": tbl_id, "caption": tbl_caption})
            rows_str = "".join(
                f"<tr>"
                f"<td><b>{e(str(r.get('dimension', '')))}</b></td>"
                f"<td>{e(str(r.get('mechanism', '')))}</td>"
                f"<td>{_format_journal_prose(r.get('evidence_summary', ''), max_cite)}</td>"
                f"<td>{_format_journal_prose(r.get('citation', ''), max_cite)}</td>"
                f"</tr>"
                for r in comp_rows
            )
            tbl_html = (
                f"<div class='pub-table-wrap' id='{tbl_id}'>"
                f"<table class='data-table'>"
                f"<thead><tr>"
                f"<th style='width:20%;'>Analytical Dimension</th>"
                f"<th style='width:25%;'>Mechanism / Process</th>"
                f"<th style='width:42%;'>Cross-Domain Evidence</th>"
                f"<th style='width:13%;'>Source</th>"
                f"</tr></thead>"
                f"<tbody>{rows_str}</tbody>"
                f"</table>"
                f"<div class='pub-caption'>Table {len(tables_list)}: {e(tbl_caption)}</div>"
                f"</div>"
            )

        sections_toc.append({
            "id": sec_id,
            "number": str(sec_num),
            "title": theme.get("title", ""),
            "subsections": subs_toc,
        })
        overview_html = _format_journal_prose(theme.get("overview", ""), max_cite)
        body_blocks.append(
            f"<section class='chapter-start' id='{sec_id}'>"
            f"<h2>{sec_num}. {e(theme.get('title', ''))}</h2>"
            f"<div style='white-space:pre-wrap;text-align:justify;'>{overview_html}</div>"
            f"{''.join(sub_html_parts)}"
            f"{tbl_html}"
            f"</section>"
        )
        sec_num += 1

    closing_titles = [
        ("Cross-Domain Synthesis & Theoretical Implications", f"sec-{sec_num}"),
        ("Limitations & Future Research Agenda", f"sec-{sec_num + 1}"),
        ("Conclusion", f"sec-{sec_num + 2}"),
        ("References (APA 7th Edition)", "sec-references"),
    ]
    svg_height = 25 + len(DIMENSIONS) * 32
    fig1_svg = (
        f"<svg width='100%' viewBox='0 0 640 {svg_height}' "
        f"xmlns='http://w3.org'>{''.join(bars_svg)}</svg>"
    )

    logo_uri = wepener_logo_data_uri()
    logo_html = f"<img class='cover-logo' src='{logo_uri}' alt='Rodenbecker — P. Wepener (PhD)'>" if logo_uri else ""
    doi = get_article_doi(pid)
    doi_html = f"<br><b>DOI:</b> {e(doi)}" if doi else ""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{e(str(plan.get('article_title') or 'Scholarly Article'))}</title>
  <style>{PRINT_PAGINATION_CSS}</style>
</head>
<body>
  <div class="top-toolbar">
    <a class="tool-btn" href="/api/patterns/rd-paper/{pid}/report">R&amp;D Validation Paper</a>
    <a class="tool-btn active" href="/api/patterns/{pid}/scholarly-article">Scholarly Journal Article (~30p)</a>
    <a class="tool-btn" href="/api/patterns/{pid}/scholarly-book">Scholarly Monograph / Book</a>
    <a class="tool-btn" href="/api/patterns/{pid}/scholarly-article.pdf?download=true" style="background:#059669;border-color:#059669;">&#11015; Export Article PDF</a>
    <a class="tool-btn" href="/api/patterns/{pid}/zenodo-export.txt?download=true" style="background:#0e7490;border-color:#0e7490;">&#128196; Zenoda Export</a>
    <button class="tool-btn" type="button" onclick="window.print()">&#128424; Print PDF</button>
    <a class="tool-btn" href="/api/patterns/{pid}/scholarly-article?force=true" style="background:#7c2d12;border-color:#9a3412;">&#8635; Regenerate</a>
    <a class="tool-btn" href="/ui/patterns">&larr; Workspace</a>
    <span style="display:inline-flex;align-items:center;gap:6px;margin-left:auto;">
      <input id="doiInput" type="text" value="{e(doi)}" placeholder="DOI (10.5281/zenodo...)" aria-label="Article DOI" style="background:#1e293b;color:#f8fafc;border:1px solid #334155;border-radius:6px;padding:6px 10px;font-family:'Segoe UI',sans-serif;font-size:12px;min-width:210px;">
      <button class="tool-btn" type="button" onclick="saveArticleDoi({pid})" style="background:#0369a1;border-color:#0369a1;">Save DOI</button>
    <span style="display:inline-flex;align-items:center;gap:6px;margin-left:auto;">
      <input
        id="doiInput"
        type="text"
        value="{e(doi)}"
        placeholder="DOI (10.5281/zenodo...)"
        aria-label="Article DOI"
        style="background:#1e293b;color:#f8fafc;border:1px solid #334155;border-radius:6px;padding:6px 10px;font-family:'Segoe UI',sans-serif;font-size:12px;min-width:210px;">
      <button
        class="tool-btn"
        type="button"
        onclick="saveArticleDoi({pid})"
        style="background:#0369a1;border-color:#0369a1;">Save DOI</button>
      <span id="doiMsg" style="font-family:'Segoe UI',sans-serif;font-size:11px;color:#93c5fd;"></span>
    </span>
  </div>

  <div class="pub-wrap">
    <!-- COVER PAGE -->
    <div class="cover-page">
      <div>
        {logo_html}
        <h1 class="pub-title" style="font-size:24pt;margin:0 0 8pt 0;">
          {e(str(plan.get('article_title') or ''))}
        </h1>
        <div class="cover-subtitle" style="font-size:14pt;color:#475569;margin-bottom:12px;">
          {e(str(plan.get('subtitle') or ''))}
        </div>
        <div style="font-family:'Segoe UI',sans-serif;font-size:10pt;font-weight:700;color:#4f46e5;text-transform:uppercase;letter-spacing:1.2px;">
          Original Scholarly Research Article &middot; Cross-Domain Synthesis
        </div>
        <div style="font-family:'Segoe UI',sans-serif;font-size:10.5pt;color:#64748b;margin-top:6px;">
          Inspirari Research Initiative &middot; Domains: {e(article.get('fields', ''))}
        </div>
      </div>

      <div style="border-top:1px solid #cbd5e1;padding-top:20px;font-family:'Segoe UI',sans-serif;font-size:9.5pt;color:#64748b;">
        Manuscript ID: SN-{pid}-ART &middot; Compiled: {e(str(article.get('generated_at') or ''))} &middot; Formatted for Academic Journal &amp; Preprint Repositories{doi_html}
      </div>
    </div>

    {main_sections_html}

    <section class="chapter-start" id="sec-references">
      <h2>{sec_num - 1}. References</h2>
      {bib_html}
    </section>
  </div>

  <script>
  function saveArticleDoi(pid) {{
    var inp = document.getElementById('doiInput');
    var msg = document.getElementById('doiMsg');
    if (!inp || !msg) return;
    msg.textContent = 'Saving...';
    fetch('/api/patterns/' + pid + '/scholarly-article/doi', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{doi: inp.value.trim()}})
    }}).then(function (r) {{
      return r.json().then(function (d) {{ return {{ok: r.ok, data: d}}; }});
    }}).then(function (res) {{
      if (res.ok) {{
        inp.value = res.data.doi || '';
        msg.textContent = res.data.doi ? 'Saved' : 'Cleared';
      }} else {{
        msg.textContent = (res.data && res.data.detail) ? res.data.detail : 'Save failed';
      }}
    }}).catch(function () {{ msg.textContent = 'Save failed'; }});
  }}
  </script>
  {COVER_FIT_SCRIPT}
</body>
</html>"""
