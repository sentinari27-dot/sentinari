"""Scholarly Journal Article Generator (~30 pages, non-thesis, journal-ready)."""

from __future__ import annotations

import html as _html
import json
import re
from datetime import datetime, timezone
from typing import Any

from .assessment_math import DIMENSIONS, evaluate_pattern_matrix
from .pattern_report import _load_fields
from .apa7 import replace_numeric_citation_links
from .pattern_store import _connect as _store_connect, ensure_pattern_store, get_pattern, get_pattern_graph
from .publication_layout import COVER_FIT_SCRIPT, PRINT_PAGINATION_CSS, build_front_matter_lists, wepener_logo_data_uri
from .publication_media import render_media_block, select_publication_media
from .rd_paper import (
    _format_apa_ref_html,
    _format_prose_with_inline_citations,
    _gather_comprehensive_sources,
    _llm_json,
    _rd_source_limit,
)
from .zenodo_export import _clean_reference, _is_malformed_reference, _is_sentinel_corpus_reference, get_article_doi
try:
    from .victus_publication_gate import evaluate_and_stamp_publication
except ImportError:  # pragma: no cover
    from victus_publication_gate import evaluate_and_stamp_publication  # type: ignore[no-redef]


def _synthesize_article_manuscript(
    pattern: dict[str, Any],
    field_pretty: str,
    source_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """4-Pass synthesis producing a ~30-page non-thesis scholarly article."""
    corpus_digest = "\n\n".join(
        f"[{sr['num']}] {sr['title']} (Field: {sr['field']})\nExcerpt: {sr['excerpt'][:850]}"
        for sr in source_records
    )

    # Pass 1: Plan 4-5 Thematic Pillars & Front Matter
    plan = _llm_json(
        [
            {
                "role": "system",
                "content": (
                    "You are an academic journal author writing for Elsevier or Academia.edu. "
                    "Do NOT frame this as a thesis or binary hypothesis test. Instead, synthesize "
                    "cross-domain patterns into a comprehensive scholarly review and conceptual framework article. "
                    "Cite [n] at the end of every factual sentence using ONLY the provided source numbers. "
                    "Return JSON with keys: 'article_title', 'subtitle', 'structured_abstract' "
                    "(Background, Methodology, Key Findings, Implications - 250-350 words), 'keywords' (list of 6), "
                    "'introduction_gap' (4-5 detailed paragraphs establishing context and research gap), "
                    "'methodology_synthesis' (3-4 paragraphs explaining the cross-domain corpus synthesis), "
                    "'themes' (list of 4-5 objects, each with 'title', 'focus_question', and 'source_nums' list)."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Topic: {pattern.get('title')}\nFields: {field_pretty}\n"
                    f"Pattern Context: {pattern.get('statement')}\n\nCURATED SOURCES:\n{corpus_digest[:22000]}"
                ),
            },
        ],
        max_tokens=4096,
    )

    themes = plan.get("themes") or []
    expanded_themes: list[dict[str, Any]] = []

    # Pass 2: Deep Multi-Section Expansion per Theme (~2,000+ words per theme for ~30-page depth)
    for idx, theme in enumerate(themes[:5], start=1):
        t_nums = set(int(n) for n in (theme.get("source_nums") or []) if str(n).isdigit())
        relevant_subset = "\n\n".join(
            f"[{sr['num']}] {sr['title']} ({sr['field']}):\n{sr['excerpt']}"
            for sr in source_records
            if not t_nums or int(sr["num"]) in t_nums
        )[:16000]

        sec_data = _llm_json(
            [
                {
                    "role": "system",
                    "content": (
                        "Write an exhaustive, publication-grade scholarly journal section for this theme. "
                        "Provide deep comparative analysis, mechanisms, cross-disciplinary linkages, and critical synthesis. "
                        "Every factual sentence MUST end with a valid citation [n]. "
                        "Return JSON with keys: 'overview' (3 paragraphs), 'subsections' (list of 3 objects, "
                        "each with 'subtitle' and 'body' of 4-5 detailed paragraphs), and 'comparative_table' "
                        "(list of 3-4 objects with keys 'dimension', 'mechanism', 'evidence_summary', 'citation')."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Article Title: {plan.get('article_title')}\n"
                        f"Theme {idx}: {theme.get('title')}\nFocus: {theme.get('focus_question')}\n\n"
                        f"SOURCES:\n{relevant_subset}"
                    ),
                },
            ],
            max_tokens=6144,
        )
        expanded_themes.append({
            "title": str(theme.get("title") or f"Thematic Dimension {idx}"),
            "overview": str(sec_data.get("overview") or ""),
            "subsections": sec_data.get("subsections") or [],
            "comparative_table": sec_data.get("comparative_table") or [],
        })

    # Pass 3: Cross-Domain Synthesis, Policy/Practical Implications & Conclusion
    closing = _llm_json(
        [
            {
                "role": "system",
                "content": (
                    "Write the closing sections of the scholarly journal article. Do not use thesis/hypothesis verdicts. "
                    "Synthesize cross-domain implications, theoretical contributions, methodological limitations, "
                    "and a forward research agenda. Cite [n] at the end of every factual sentence. "
                    "Return JSON with keys: 'cross_domain_synthesis' (5 paragraphs), "
                    "'practical_implications' (4 paragraphs), 'limitations_and_future_agenda' (4 paragraphs), "
                    "'conclusion' (3-4 paragraphs)."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Article: {plan.get('article_title')}\n"
                    f"Themes Covered: {', '.join(t['title'] for t in expanded_themes)}\n\n"
                    f"SOURCES:\n{corpus_digest[:18000]}"
                ),
            },
        ],
        max_tokens=4096,
    )

    return {
        "plan": plan,
        "themes": expanded_themes,
        "closing": closing,
    }


def get_or_generate_scholarly_article(pattern_id: int, force: bool = False) -> dict[str, Any]:
    """Generate and cache a scholarly journal article in future_requests (kind='scholarly_article')."""
    ensure_pattern_store()
    if not force:
        with _store_connect() as conn:
            row = conn.execute(
                "SELECT note FROM future_requests WHERE kind = 'scholarly_article' AND pattern_id = ? ORDER BY id DESC LIMIT 1",
                (int(pattern_id),),
            ).fetchone()
            if row and row["note"]:
                return json.loads(str(row["note"]))

    pattern = get_pattern(int(pattern_id))
    if not pattern:
        raise ValueError(f"Pattern {pattern_id} not found.")

    fields = _load_fields(str(pattern.get("fields_involved") or "[]"))
    field_pretty = ", ".join(f.replace("-", " ").title() for f in fields) or "Interdisciplinary Studies"
    source_records, bibliography, _ = _gather_comprehensive_sources(pattern, fields, max_docs=_rd_source_limit())

    relations = (get_pattern_graph(int(pattern_id)) or {}).get("relations") or []
    entity_ids = {
        r.get(key) for r in relations for key in ("source_entity_id", "target_entity_id")
        if r.get(key) is not None
    }
    evaluation = evaluate_pattern_matrix(
        pattern,
        graph={"entities": len(entity_ids), "relations": len(relations)},
    )

    manuscript = _synthesize_article_manuscript(pattern, field_pretty, source_records)
    article_sections = [
        (idx, str(theme.get("title") or f"Theme {idx}"))
        for idx, theme in enumerate(manuscript.get("themes") or [], start=1)
    ]
    media = select_publication_media(
        source_records=source_records,
        bibliography=bibliography,
        title=str(manuscript["plan"].get("article_title") or pattern.get("title") or ""),
        sections=article_sections,
        mode="article",
    )
    article_data = {
        "pattern_id": int(pattern_id),
        "fields": field_pretty,
        "manuscript": manuscript,
        "bibliography": bibliography,
        "media": media,
        "matrix_evaluation": evaluation,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }

    _body = render_scholarly_article_html(article_data, include_stamp=False)
    _stamp = evaluate_and_stamp_publication(
        artifact_id=str(pattern_id),
        artifact_type="JOURNAL_ARTICLE",
        title=str(manuscript["plan"].get("article_title") or pattern.get("title") or ""),
        body_text=_body,
        citation_count=len(bibliography),
        domain="GLOBAL",
    )
    article_data["victus_stamp"] = _stamp

    with _store_connect() as conn:
        conn.execute(
            """
            INSERT INTO future_requests (kind, pattern_id, topic, fields, note, status, updated_at)
            VALUES ('scholarly_article', ?, ?, ?, ?, 'generated', datetime('now'))
            """,
            (
                int(pattern_id),
                str(manuscript["plan"].get("article_title") or "")[:300],
                json.dumps(fields),
                json.dumps(article_data, ensure_ascii=False),
            ),
        )
        conn.commit()
    return article_data


def _clean_llm_prose(value: Any) -> str:
    """Normalize dict/list abstracts, unescape literal \\n, and render basic Markdown emphasis."""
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
    # Remove literal escaped newlines and stray trailing backslashes
    text = text.replace("\\r\\n", "\n").replace("\\n", "\n")
    text = re.sub(r"\\\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def _format_journal_prose(value: Any, max_cite: int) -> str:
    """Clean prose, link [n] citations, and convert **bold** / *italic* to HTML tags."""
    cleaned = _clean_llm_prose(value)
    linked = _format_prose_with_inline_citations(cleaned, max_cite)
    # Convert Markdown bold and italics safely after HTML escaping
    linked = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", linked)
    linked = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", linked)
    return linked


def _prune_and_renumber_article(
    html_body: str,
    bibliography: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Keep only cited sources, deduplicate identical titles, strip local /api URLs, and renumber [1..N]."""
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
        raw_title = str(entry.get("title") or "").strip()
        # Humanize raw filename slugs used as titles
        if raw_title and " " not in raw_title and ("_" in raw_title or "-" in raw_title):
            humanized = re.sub(r"[_-]+", " ", raw_title).strip().title()
            ref_text = str(entry.get("full_reference") or "")
            if raw_title in ref_text:
                ref_text = ref_text.replace(raw_title, humanized)
            entry["title"] = humanized
            entry["full_reference"] = ref_text
        raw_ref = str(entry.get("full_reference") or raw_title or "").strip()
        # Drop Sentinel Corpus entries and broken author strings (citation is removed).
        if _is_sentinel_corpus_reference(raw_ref) or _is_malformed_reference(raw_ref):
            continue

        norm_title = re.sub(r"[^a-z0-9]+", "", str(entry.get("title") or "").lower())
        if norm_title and norm_title in seen_titles:
            old_to_new[old_num] = seen_titles[norm_title]
            continue

        new_num = len(clean_bib) + 1
        if norm_title:
            seen_titles[norm_title] = new_num
        old_to_new[old_num] = new_num

        # Strip internal local API download paths and corpus labels for external submission
        ref_str = _clean_reference(raw_ref)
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
            return f"<a href='#bib-item-{new_n}' style='color:#4338ca;text-decoration:none;font-weight:600;'>[{new_n}]</a>"
        return ""

    # Replace plain [n] or already-linked [n] citations in body
    updated_body = re.sub(
        r"<a[^>]*>\[(\d+)\]</a>|\[(\d+)\]",
        lambda m: _replace_cite(m) if (m.group(1) or m.group(2)) else "",
        html_body,
    )
    return updated_body, clean_bib


def render_scholarly_article_html(article: dict[str, Any], include_stamp: bool = True) -> str:
    """Render full ~30-page journal article with Cover Page, Index, List of Figures/Tables, and Bibliography."""
    e = _html.escape
    stamp_footer = ""
    if include_stamp:
        stamp = (article.get("victus_stamp") or {})
        if isinstance(stamp, dict) and stamp.get("stamp_banner"):
            stamp_footer = f"<footer class='victus-stamp' style='margin-top:24px;padding:12px;border-top:1px solid #e2e8f0;font-size:12px;color:#0f172a;'>{stamp['stamp_banner']}</footer>"
    pid = int(article["pattern_id"])
    plan = article["manuscript"]["plan"]
    themes = article["manuscript"]["themes"]
    closing = article["manuscript"]["closing"]
    bib = article.get("bibliography") or []
    max_cite = len(bib)
    ev = article.get("matrix_evaluation") or {}
    media_items = article.get("media") or []
    media_by_section: dict[int, list[dict[str, Any]]] = {}
    for item in media_items:
        try:
            media_by_section.setdefault(int(item.get("section") or 0), []).append(item)
        except Exception:
            continue

    sections_toc: list[dict[str, Any]] = [
        {"id": "sec-1", "number": "1", "title": "Introduction & Research Context", "subsections": []},
        {"id": "sec-2", "number": "2", "title": "Cross-Domain Corpus Methodology", "subsections": []},
    ]
    figures_list: list[dict[str, str]] = [
        {"id": "fig-1", "caption": "Cross-Domain Knowledge Synthesis & Domain Distribution Profile"},
    ]
    tables_list: list[dict[str, str]] = []

    fig_count = 1
    tbl_count = 0
    body_blocks: list[str] = []
    sec_num = 3
    for theme_idx, theme in enumerate(themes, start=1):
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
            tbl_count += 1
            tbl_id = f"tbl-{tbl_count}"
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
                f"<div class='pub-caption pub-caption-top'><b>Table {tbl_count}:</b> {e(tbl_caption)}</div>"
                f"<table class='data-table'>"
                f"<thead><tr>"
                f"<th style='width:20%;'>Analytical Dimension</th>"
                f"<th style='width:25%;'>Mechanism / Process</th>"
                f"<th style='width:42%;'>Cross-Domain Evidence</th>"
                f"<th style='width:13%;'>Source</th>"
                f"</tr></thead>"
                f"<tbody>{rows_str}</tbody>"
                f"</table>"
                f"</div>"
            )

        media_parts: list[str] = []
        for item in media_by_section.get(theme_idx, []):
            if str(item.get("kind")) == "image":
                fig_count += 1
                block = render_media_block(item, fig_count)
                if block:
                    figures_list.append({"id": f"fig-{fig_count}", "caption": str(item.get("caption") or "")})
                    media_parts.append(block)
                else:
                    fig_count -= 1
            else:
                tbl_count += 1
                block = render_media_block(item, tbl_count)
                if block:
                    tables_list.append({"id": f"tbl-{tbl_count}", "caption": str(item.get("caption") or "")})
                    media_parts.append(block)
                else:
                    tbl_count -= 1
        media_html = "".join(media_parts)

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
            f"{media_html}"
            f"</section>"
        )
        sec_num += 1

    leftover_media = [
        item
        for sec_num_key, items in media_by_section.items()
        if sec_num_key < 1 or sec_num_key > len(themes)
        for item in items
    ]
    if leftover_media:
        extra_parts: list[str] = []
        for item in leftover_media:
            if str(item.get("kind")) == "image":
                fig_count += 1
                block = render_media_block(item, fig_count)
                if block:
                    figures_list.append({"id": f"fig-{fig_count}", "caption": str(item.get("caption") or "")})
                    extra_parts.append(block)
                else:
                    fig_count -= 1
            else:
                tbl_count += 1
                block = render_media_block(item, tbl_count)
                if block:
                    tables_list.append({"id": f"tbl-{tbl_count}", "caption": str(item.get("caption") or "")})
                    extra_parts.append(block)
                else:
                    tbl_count -= 1
        if extra_parts:
            extra_id = f"sec-{sec_num}"
            sections_toc.append(
                {
                    "id": extra_id,
                    "number": str(sec_num),
                    "title": "Figures and Tables from Cited Sources",
                    "subsections": [],
                }
            )
            body_blocks.append(
                f"<section class='chapter-start' id='{extra_id}'>"
                f"<h2>{sec_num}. Figures &amp; Tables from Cited Sources</h2>"
                f"{''.join(extra_parts)}"
                f"</section>"
            )
            sec_num += 1

    closing_titles = [
        ("Cross-Domain Synthesis & Theoretical Implications", f"sec-{sec_num}"),
        ("Limitations & Future Research Agenda", f"sec-{sec_num + 1}"),
        ("Conclusion", f"sec-{sec_num + 2}"),
        ("References (APA 7th Edition)", "sec-references"),
    ]
    for c_title, c_id in closing_titles:
        sections_toc.append({"id": c_id, "number": str(sec_num), "title": c_title, "subsections": []})
        sec_num += 1

    front_matter_html = build_front_matter_lists(sections_toc, figures_list, tables_list)
    kw_str = ", ".join(str(k) for k in (plan.get("keywords") or []))

    sd = ev.get("sd_percent") or {}
    bars_svg: list[str] = []
    for i, dim in enumerate(DIMENSIONS):
        val = float(sd.get(dim, 0.0))
        y = 20 + i * 32
        w = max(4, int(val * 4.2))
        bars_svg.append(
            f"<text x='10' y='{y + 14}' font-family='Segoe UI, sans-serif' font-size='11' fill='#1e293b'>{e(dim)}</text>"
            f"<rect x='145' y='{y}' width='{w}' height='20' rx='3' fill='#4f46e5' />"
            f"<text x='{152 + w}' y='{y + 14}' font-family='Consolas, monospace' font-size='11' fill='#334155'>{val:.1f}%</text>"
        )
    svg_height = 25 + len(DIMENSIONS) * 32
    fig1_svg = (
        f"<svg width='100%' viewBox='0 0 640 {svg_height}' "
        f"xmlns='http://www.w3.org/2000/svg'>{''.join(bars_svg)}</svg>"
    )

    intro_html = _format_journal_prose(plan.get("introduction_gap"), max_cite)
    meth_html = _format_journal_prose(plan.get("methodology_synthesis"), max_cite)
    abs_html = _format_journal_prose(plan.get("structured_abstract"), max_cite)
    synth_html = _format_journal_prose(closing.get("cross_domain_synthesis"), max_cite)
    impl_html = _format_journal_prose(closing.get("practical_implications"), max_cite)
    lim_html = _format_journal_prose(closing.get("limitations_and_future_agenda"), max_cite)
    conc_html = _format_journal_prose(closing.get("conclusion"), max_cite)

    main_sections_html = f"""
    <div class="front-matter-page" id="abstract">
      <h2 style="border-bottom:2px solid #0f172a;padding-bottom:8px;">Abstract</h2>
      <div style="white-space:pre-wrap;font-size:11pt;line-height:1.7;text-align:justify;">{abs_html}</div>
      <div style="margin-top:16px;font-family:'Segoe UI',sans-serif;font-size:10.5pt;"><b>Keywords:</b> {e(kw_str)}</div>
    </div>
    {front_matter_html}
    <section id="sec-1">
      <h2>1. Introduction &amp; Research Context</h2>
      <div style="white-space:pre-wrap;text-align:justify;">{intro_html}</div>
    </section>
    <section id="sec-2" style="margin-top:28px;">
      <h2>2. Cross-Domain Corpus Methodology</h2>
      <div style="white-space:pre-wrap;text-align:justify;">{meth_html}</div>
      <div class="pub-figure" id="fig-1">
        <div class="pub-caption pub-caption-top"><b>Figure 1:</b> Cross-Domain Knowledge Synthesis &amp; Domain Distribution Profile</div>
        {fig1_svg}
        <div class="pub-source">Source: Sentinari pattern matrix evaluation (own analysis).</div>
      </div>
    </section>
    {''.join(body_blocks)}
    <section class="chapter-start" id="sec-{sec_num - 4}">
      <h2>{sec_num - 4}. Cross-Domain Synthesis &amp; Theoretical Implications</h2>
      <div style="white-space:pre-wrap;text-align:justify;">{synth_html}</div>
      <div style="white-space:pre-wrap;text-align:justify;margin-top:14px;">{impl_html}</div>
    </section>
    <section id="sec-{sec_num - 3}" style="margin-top:28px;">
      <h2>{sec_num - 3}. Limitations &amp; Future Research Agenda</h2>
      <div style="white-space:pre-wrap;text-align:justify;">{lim_html}</div>
    </section>
    <section id="sec-{sec_num - 2}" style="margin-top:28px;">
      <h2>{sec_num - 2}. Conclusion</h2>
      <div style="white-space:pre-wrap;text-align:justify;">{conc_html}</div>
    </section>
    """

    main_sections_html, pruned_bib = _prune_and_renumber_article(main_sections_html, bib)
    bib_html = "".join(
        f"<div id='bib-item-{int(b.get('_citation_num') or idx)}' style='margin-bottom:10px;padding-left:28px;text-indent:-28px;font-size:10.5pt;'>"
        f"{_format_apa_ref_html(str(b.get('full_reference') or ''), str(b.get('source_url') or ''))}</div>"
        for idx, b in enumerate(pruned_bib, start=1)
    )
    logo_uri = wepener_logo_data_uri()
    logo_html = f"<img class='cover-logo' src='{logo_uri}' alt='Rodenbecker — P. Wepener (PhD)'>" if logo_uri else ""
    doi = get_article_doi(pid)
    doi_html = f"<br><b>DOI:</b> {e(doi)}" if doi else ""

    html = f"""<!doctype html>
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
{stamp_footer}
</body>
</html>"""
    return replace_numeric_citation_links(html, pruned_bib)
