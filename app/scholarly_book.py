"""Scholarly Monograph / Book Generator (Multi-Chapter Long-Form Pipeline)."""

from __future__ import annotations

import html as _html
import json
from datetime import datetime, timezone
from typing import Any

from .pattern_report import _load_fields
from .pattern_store import _connect as _store_connect, ensure_pattern_store, get_pattern
from .publication_layout import COVER_FIT_SCRIPT, PRINT_PAGINATION_CSS, build_front_matter_lists, wepener_logo_data_uri
from .rd_paper import (
    _format_apa_ref_html,
    _format_prose_with_inline_citations,
    _gather_comprehensive_sources,
    _llm_json,
    _rd_source_limit,
)


def _synthesize_book_manuscript(
    pattern: dict[str, Any],
    field_pretty: str,
    source_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Hierarchical Book Outliner -> Chapter-by-Chapter Subchapter Synthesis."""
    corpus_digest = "\n\n".join(
        f"[{sr['num']}] {sr['title']} ({sr['field']}): {sr['excerpt'][:650]}"
        for sr in source_records
    )

    # Pass 1: Master Book Architecture (Preface + 6 Chapters x 3 Subchapters)
    outline = _llm_json(
        [
            {
                "role": "system",
                "content": (
                    "You are authoring an academic scholarly monograph (book) synthesizing cross-domain research. "
                    "Design a comprehensive 6-chapter book structure where each chapter explores a major pillar "
                    "of the subject without using a hypothesis-testing framework. "
                    "Return JSON with keys: 'book_title', 'book_subtitle', 'preface' (3-4 paragraphs), "
                    "'chapters' (list of 6 objects, each with 'chapter_num', 'chapter_title', 'chapter_abstract', "
                    "'source_nums' list, and 'subchapters' list of 3 objects with 'sub_title' and 'scope_notes')."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Core Subject: {pattern.get('title')}\nDisciplines: {field_pretty}\n"
                    f"Conceptual Scope: {pattern.get('statement')}\n\nSOURCE LIBRARY:\n{corpus_digest[:22000]}"
                ),
            },
        ],
        max_tokens=4096,
    )

    chapters_out: list[dict[str, Any]] = []
    for ch in (outline.get("chapters") or [])[:6]:
        ch_num = int(ch.get("chapter_num") or len(chapters_out) + 1)
        ch_title = str(ch.get("chapter_title") or f"Chapter {ch_num}")
        ch_nums = set(int(n) for n in (ch.get("source_nums") or []) if str(n).isdigit())
        ch_sources = "\n\n".join(
            f"[{sr['num']}] {sr['title']} ({sr['field']}):\n{sr['excerpt']}"
            for sr in source_records
            if not ch_nums or int(sr["num"]) in ch_nums
        )[:16000]

        subchapters_out: list[dict[str, Any]] = []
        prior_summary = ""
        for s_idx, sub in enumerate((ch.get("subchapters") or [])[:3], start=1):
            sub_title = str(sub.get("sub_title") or f"Section {ch_num}.{s_idx}")
            sub_res = _llm_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "Write an exhaustive, scholarly book subchapter (1,200-1,800 words across 6-8 detailed paragraphs). "
                            "Maintain academic monograph depth, conceptual rigor, and smooth transitions. "
                            "Every factual claim MUST end with a valid source citation [n]. "
                            "Return JSON with keys: 'prose' (multi-paragraph scholarly text) and 'summary_for_next' (2 sentences)."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Book: {outline.get('book_title')}\nChapter {ch_num}: {ch_title}\n"
                            f"Subchapter {ch_num}.{s_idx}: {sub_title}\nScope: {sub.get('scope_notes')}\n"
                            f"Preceding Context: {prior_summary}\n\nSOURCES:\n{ch_sources}"
                        ),
                    },
                ],
                max_tokens=6144,
            )
            prior_summary = str(sub_res.get("summary_for_next") or "")
            subchapters_out.append({
                "number": f"{ch_num}.{s_idx}",
                "title": sub_title,
                "prose": str(sub_res.get("prose") or ""),
            })

        chapters_out.append({
            "chapter_num": ch_num,
            "chapter_title": ch_title,
            "chapter_abstract": str(ch.get("chapter_abstract") or ""),
            "subchapters": subchapters_out,
        })

    return {
        "outline": outline,
        "chapters": chapters_out,
    }


def get_or_generate_scholarly_book(pattern_id: int, force: bool = False) -> dict[str, Any]:
    """Generate and cache a multi-chapter scholarly book in future_requests (kind='scholarly_book')."""
    ensure_pattern_store()
    if not force:
        with _store_connect() as conn:
            row = conn.execute(
                "SELECT note FROM future_requests WHERE kind = 'scholarly_book' AND pattern_id = ? ORDER BY id DESC LIMIT 1",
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

    book_manuscript = _synthesize_book_manuscript(pattern, field_pretty, source_records)
    book_data = {
        "pattern_id": int(pattern_id),
        "fields": field_pretty,
        "manuscript": book_manuscript,
        "bibliography": bibliography,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }

    with _store_connect() as conn:
        conn.execute(
            """
            INSERT INTO future_requests (kind, pattern_id, topic, fields, note, status, updated_at)
            VALUES ('scholarly_book', ?, ?, ?, ?, 'generated', datetime('now'))
            """,
            (
                int(pattern_id),
                str(book_manuscript["outline"].get("book_title") or "")[:300],
                json.dumps(fields),
                json.dumps(book_data, ensure_ascii=False),
            ),
        )
        conn.commit()
    return book_data


def render_scholarly_book_html(book: dict[str, Any]) -> str:
    """Render full Monograph with Title Page, Preface, Index, Chapters, and Bibliography."""
    e = _html.escape
    pid = int(book["pattern_id"])
    outline = book["manuscript"]["outline"]
    chapters = book["manuscript"]["chapters"]
    bib = book.get("bibliography") or []
    max_cite = len(bib)

    sections_toc: list[dict[str, Any]] = [
        {"id": "preface", "number": "0", "title": "Preface", "subsections": []},
    ]
    chapters_html: list[str] = []

    for ch in chapters:
        c_num = str(ch["chapter_num"])
        c_id = f"chapter-{c_num}"
        subs_toc: list[dict[str, str]] = []
        subs_html: list[str] = []
        for sub in ch.get("subchapters") or []:
            s_id = f"sec-{sub['number'].replace('.', '-')}"
            subs_toc.append({"id": s_id, "number": sub["number"], "title": sub["title"]})
            prose_fmt = _format_prose_with_inline_citations(sub.get("prose", ""), max_cite)
            subs_html.append(
                f"<h3 id='{s_id}' style='margin-top:26px;'>{e(sub['number'])} {e(sub['title'])}</h3>"
                f"<div style='white-space:pre-wrap;text-align:justify;'>{prose_fmt}</div>"
            )
        sections_toc.append({
            "id": c_id,
            "number": c_num,
            "title": ch["chapter_title"],
            "subsections": subs_toc,
        })
        ch_abs_html = _format_prose_with_inline_citations(ch.get("chapter_abstract", ""), max_cite)
        chapters_html.append(
            f"<div class='chapter-start' id='{c_id}'>"
            f"<div style='font-family:Segoe UI,sans-serif;font-size:11pt;font-weight:700;color:#4f46e5;text-transform:uppercase;letter-spacing:1.5px;'>"
            f"Chapter {e(c_num)}"
            f"</div>"
            f"<h1 style='font-size:22pt;margin:8px 0 16px;border-bottom:2px solid #0f172a;padding-bottom:10px;'>"
            f"{e(ch['chapter_title'])}"
            f"</h1>"
            f"<div style='background:#f8fafc;border-left:3px solid #64748b;padding:12px 16px;font-style:italic;margin-bottom:20px;'>"
            f"{ch_abs_html}"
            f"</div>"
            f"{''.join(subs_html)}"
            f"</div>"
        )

    sections_toc.append({
        "id": "book-bibliography",
        "number": str(len(chapters) + 1),
        "title": "Comprehensive Bibliography",
        "subsections": [],
    })
    front_matter_html = build_front_matter_lists(sections_toc, [], [])

    bib_html = "".join(
        f"<div id='bib-item-{idx}' style='margin-bottom:10px;padding-left:28px;text-indent:-28px;font-size:10.5pt;'>"
        f"<b>[{idx}]</b> {_format_apa_ref_html(str(b.get('full_reference') or ''), str(b.get('source_url') or ''))}"
        f"</div>"
        for idx, b in enumerate(bib, start=1)
    )

    logo_uri = wepener_logo_data_uri()
    logo_html = (
        f"<img class='cover-logo' src='{logo_uri}' alt='Rodenbecker — P. Wepener (PhD)' style='width:100mm;'>"
        if logo_uri else ""
    )
    preface_html = _format_prose_with_inline_citations(str(outline.get("preface") or ""), max_cite)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{e(str(outline.get('book_title') or 'Scholarly Monograph'))}</title>
  <style>{PRINT_PAGINATION_CSS}</style>
</head>
<body>
  <div class="top-toolbar">
    <a class="tool-btn" href="/api/patterns/rd-paper/{pid}/report">R&amp;D Validation Paper</a>
    <a class="tool-btn" href="/api/patterns/{pid}/scholarly-article">Scholarly Journal Article (~30p)</a>
    <a class="tool-btn active" href="/api/patterns/{pid}/scholarly-book">Scholarly Monograph / Book</a>
    <a class="tool-btn" href="/api/patterns/{pid}/scholarly-book.pdf?download=true" style="background:#059669;border-color:#059669;">&#11015; Export Book PDF</a>
    <button class="tool-btn" type="button" onclick="window.print()">&#128424; Print PDF</button>
    <a class="tool-btn" href="/api/patterns/{pid}/scholarly-book?force=true" style="background:#7c2d12;border-color:#9a3412;">&#8635; Regenerate</a>
    <a class="tool-btn" href="/ui/patterns">&larr; Workspace</a>
  </div>

  <div class="pub-wrap">
    <!-- BOOK TITLE PAGE -->
    <div class="cover-page">
      <div>
        {logo_html}
        <h1 class="pub-title" style="font-size:28pt;margin:0 0 10pt 0;">{e(str(outline.get('book_title') or ''))}</h1>
        <div class="cover-subtitle" style="font-size:15pt;color:#475569;margin-top:6px;">{e(str(outline.get('book_subtitle') or ''))}</div>
        <div style="font-family:'Segoe UI',sans-serif;font-size:10.5pt;font-weight:700;color:#059669;text-transform:uppercase;letter-spacing:1.4px;margin-top:14px;">
          Academic Research Monograph
        </div>
      </div>

      <div style="border-top:1px solid #cbd5e1;padding-top:20px;font-family:'Segoe UI',sans-serif;">
        <div style="font-size:10.5pt;color:#475569;">Inspirari Research Initiative &middot; Sentinari Sovereign Intelligence</div>
        <div style="font-size:9.5pt;color:#64748b;margin-top:8px;">Domains: {e(book.get('fields', ''))} &middot; {e(str(book.get('generated_at') or ''))}</div>
      </div>
    </div>

    <!-- PREFACE -->
    <div class="front-matter-page" id="preface">
      <h2 style="border-bottom:2px solid #0f172a;padding-bottom:8px;">Preface</h2>
      <div style="white-space:pre-wrap;text-align:justify;">{preface_html}</div>
    </div>

    <!-- TABLE OF CONTENTS -->
    {front_matter_html}

    <!-- CHAPTERS -->
    {''.join(chapters_html)}

    <!-- BIBLIOGRAPHY -->
    <div class="chapter-start" id="book-bibliography">
      <h2 style="border-bottom:2px solid #0f172a;padding-bottom:8px;">Comprehensive Bibliography</h2>
      {bib_html}
    </div>
  </div>
  {COVER_FIT_SCRIPT}
</body>
</html>"""
