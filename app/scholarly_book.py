"""Scholarly Monograph / Book Generator (Multi-Chapter Long-Form Pipeline)."""

from __future__ import annotations

import html as _html
import json
import re
from datetime import datetime, timezone
from typing import Any

from .pattern_report import _load_fields
from .apa7 import replace_numeric_citation_links
from .pattern_store import _connect as _store_connect, ensure_pattern_store, get_pattern
from .publication_layout import COVER_FIT_SCRIPT, PRINT_PAGINATION_CSS, build_front_matter_lists, wepener_logo_data_uri
from .publication_media import render_media_block, select_publication_media
from .rd_paper import (
    _format_apa_ref_html,
    _format_prose_with_inline_citations,
    _gather_comprehensive_sources,
    _llm_json,
    _rd_source_limit,
)
from .scholarly_article import _format_journal_prose
from .zenodo_export import _clean_reference, _is_malformed_reference, _is_sentinel_corpus_reference, get_book_doi
try:
    from .victus_publication_gate import evaluate_and_stamp_publication
except ImportError:  # pragma: no cover
    from victus_publication_gate import evaluate_and_stamp_publication  # type: ignore[no-redef]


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
    book_sections = [
        (int(ch.get("chapter_num") or idx), str(ch.get("chapter_title") or f"Chapter {idx}"))
        for idx, ch in enumerate(book_manuscript.get("chapters") or [], start=1)
    ]
    media = select_publication_media(
        source_records=source_records,
        bibliography=bibliography,
        title=str(book_manuscript["outline"].get("book_title") or pattern.get("title") or ""),
        sections=book_sections,
        mode="book",
    )
    book_data = {
        "pattern_id": int(pattern_id),
        "fields": field_pretty,
        "manuscript": book_manuscript,
        "bibliography": bibliography,
        "media": media,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }

    _body = render_scholarly_book_html(book_data, include_stamp=False)
    _stamp = evaluate_and_stamp_publication(
        artifact_id=str(pattern_id),
        artifact_type="MONOGRAPH_BOOK",
        title=str(book_manuscript["outline"].get("book_title") or pattern.get("title") or ""),
        body_text=_body,
        citation_count=len(bibliography),
        domain="GLOBAL",
    )
    book_data["victus_stamp"] = _stamp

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


def _prune_and_renumber_book(
    html_body: str,
    bibliography: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Keep only cited sources, drop Sentinel/malformed entries, and sort A-Z (APA 7th)."""
    cited_order: list[int] = []
    for m in re.finditer(r"\[(\d+)\]", html_body):
        num = int(m.group(1))
        if 1 <= num <= len(bibliography) and num not in cited_order:
            cited_order.append(num)

    first_by_title: dict[str, int] = {}
    dup_map: dict[int, int] = {}
    candidates: list[tuple[int, dict[str, Any]]] = []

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
        if norm_title and norm_title in first_by_title:
            dup_map[old_num] = first_by_title[norm_title]
            continue
        if norm_title:
            first_by_title[norm_title] = old_num

        ref_str = _clean_reference(raw_ref)
        src_url = str(entry.get("source_url") or "")
        if src_url.startswith("/api/"):
            src_url = ""
        entry["full_reference"] = ref_str
        entry["source_url"] = src_url
        candidates.append((old_num, entry))

    # Alphabetical order by reference text (APA 7th edition).
    candidates.sort(
        key=lambda item: re.sub(
            r"^[^A-Za-z0-9]+", "", str(item[1].get("full_reference") or item[1].get("title") or "")
        ).casefold()
    )

    old_to_new: dict[int, int] = {}
    clean_bib: list[dict[str, Any]] = []
    for new_num, (old_num, entry) in enumerate(candidates, start=1):
        old_to_new[old_num] = new_num
        entry["_citation_num"] = new_num
        clean_bib.append(entry)
    for dup_old, rep_old in dup_map.items():
        if rep_old in old_to_new:
            old_to_new[dup_old] = old_to_new[rep_old]

    def _replace_cite(m: re.Match[str]) -> str:
        old_n = int(m.group(1) or m.group(2))
        if old_n in old_to_new:
            new_n = old_to_new[old_n]
            return f"<a href='#bib-item-{new_n}' class='inline-cite'>[{new_n}]</a>"
        return ""

    updated_body = re.sub(
        r"<a[^>]*>\[(\d+)\]</a>|\[(\d+)\]",
        lambda m: _replace_cite(m) if (m.group(1) or m.group(2)) else "",
        html_body,
    )
    return updated_body, clean_bib


def render_scholarly_book_html(book: dict[str, Any], include_stamp: bool = True) -> str:
    """Render full Monograph with Title Page, Preface, Index, Chapters, and Bibliography."""
    e = _html.escape
    stamp_footer = ""
    if include_stamp:
        stamp = (book.get("victus_stamp") or {})
        if isinstance(stamp, dict) and stamp.get("stamp_banner"):
            stamp_footer = f"<footer class='victus-stamp' style='margin-top:24px;padding:12px;border-top:1px solid #e2e8f0;font-size:12px;color:#0f172a;'>{stamp['stamp_banner']}</footer>"
    pid = int(book["pattern_id"])
    outline = book["manuscript"]["outline"]
    chapters = book["manuscript"]["chapters"]
    bib = book.get("bibliography") or []
    max_cite = len(bib)
    media_items = book.get("media") or []
    media_by_chapter: dict[int, list[dict[str, Any]]] = {}
    for item in media_items:
        try:
            media_by_chapter.setdefault(int(item.get("section") or 0), []).append(item)
        except Exception:
            continue

    sections_toc: list[dict[str, Any]] = [
        {"id": "preface", "number": "0", "title": "Preface", "subsections": []},
    ]
    figures_list: list[dict[str, str]] = []
    tables_list: list[dict[str, str]] = []
    fig_count = 0
    tbl_count = 0
    chapters_html: list[str] = []
    chapter_numbers: set[int] = set()

    for ch in chapters:
        c_num = str(ch["chapter_num"])
        c_num_int = int(ch.get("chapter_num") or 0)
        chapter_numbers.add(c_num_int)
        c_id = f"chapter-{c_num}"
        subs_toc: list[dict[str, str]] = []
        subs_html: list[str] = []
        for sub in ch.get("subchapters") or []:
            s_id = f"sec-{sub['number'].replace('.', '-')}"
            subs_toc.append({"id": s_id, "number": sub["number"], "title": sub["title"]})
            prose_fmt = _format_journal_prose(sub.get("prose", ""), max_cite)
            subs_html.append(
                f"<h3 id='{s_id}' style='margin-top:26px;'>{e(sub['number'])} {e(sub['title'])}</h3>"
                f"<div style='white-space:pre-wrap;text-align:justify;'>{prose_fmt}</div>"
            )
        media_parts: list[str] = []
        for item in media_by_chapter.get(c_num_int, []):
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
            "id": c_id,
            "number": c_num,
            "title": ch["chapter_title"],
            "subsections": subs_toc,
        })
        ch_abs_html = _format_journal_prose(ch.get("chapter_abstract", ""), max_cite)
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
            f"{media_html}"
            f"</div>"
        )

    leftover_media = [
        item
        for ch_key, items in media_by_chapter.items()
        if ch_key not in chapter_numbers
        for item in items
    ]
    extra_media_html = ""
    extra_section_exists = False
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
            extra_section_exists = True
            extra_number = len(chapters) + 1
            sections_toc.append(
                {
                    "id": "book-media",
                    "number": str(extra_number),
                    "title": "Figures and Tables from Cited Sources",
                    "subsections": [],
                }
            )
            extra_media_html = (
                "<div class='chapter-start' id='book-media'>"
                "<h2 style='border-bottom:2px solid #0f172a;padding-bottom:8px;'>"
                "Figures &amp; Tables from Cited Sources</h2>"
                f"{''.join(extra_parts)}"
                "</div>"
            )

    bib_title = "Bibliography (APA 7th Edition)"
    bib_number = len(chapters) + (2 if extra_section_exists else 1)
    sections_toc.append({
        "id": "book-bibliography",
        "number": str(bib_number),
        "title": bib_title,
        "subsections": [],
    })
    front_matter_html = build_front_matter_lists(sections_toc, figures_list, tables_list)
    preface_html = _format_journal_prose(str(outline.get("preface") or ""), max_cite)

    body_html = f"""
    <!-- PREFACE -->
    <div class="front-matter-page" id="preface">
      <h2 style="border-bottom:2px solid #0f172a;padding-bottom:8px;">Preface</h2>
      <div style="white-space:pre-wrap;text-align:justify;">{preface_html}</div>
    </div>

    <!-- TABLE OF CONTENTS -->
    {front_matter_html}

    <!-- CHAPTERS -->
    {''.join(chapters_html)}
    {extra_media_html}
    """
    body_html, pruned_bib = _prune_and_renumber_book(body_html, bib)

    bib_html = "".join(
        f"<div id='bib-item-{idx}' style='margin-bottom:10px;padding-left:28px;text-indent:-28px;font-size:10.5pt;'>"
        f"{_format_apa_ref_html(str(b.get('full_reference') or ''), str(b.get('source_url') or ''))}"
        f"</div>"
        for idx, b in enumerate(pruned_bib, start=1)
    )

    logo_uri = wepener_logo_data_uri()
    logo_html = (
        f"<img class='cover-logo' src='{logo_uri}' alt='Rodenbecker — P. Wepener (PhD)' style='width:100mm;'>"
        if logo_uri else ""
    )
    doi = get_book_doi(pid)
    doi_html = f"<br><b>DOI:</b> {e(doi)}" if doi else ""

    html = f"""<!doctype html>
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
    <a class="tool-btn" href="/api/patterns/{pid}/scholarly-book/zenodo-export.txt?download=true" style="background:#0e7490;border-color:#0e7490;">&#128196; Zenoda Export</a>
    <button class="tool-btn" type="button" onclick="window.print()">&#128424; Print PDF</button>
    <a class="tool-btn" href="/api/patterns/{pid}/scholarly-book?force=true" style="background:#7c2d12;border-color:#9a3412;">&#8635; Regenerate</a>
    <a class="tool-btn" href="/ui/patterns">&larr; Workspace</a>
    <span style="display:inline-flex;align-items:center;gap:6px;margin-left:auto;">
      <input
        id="doiInput"
        type="text"
        value="{e(doi)}"
        placeholder="DOI (10.5281/zenodo...)"
        aria-label="Book DOI"
        style="background:#1e293b;color:#f8fafc;border:1px solid #334155;border-radius:6px;padding:6px 10px;font-family:'Segoe UI',sans-serif;font-size:12px;min-width:210px;">
      <button
        class="tool-btn"
        type="button"
        onclick="saveBookDoi({pid})"
        style="background:#0369a1;border-color:#0369a1;">Save DOI</button>
      <span id="doiMsg" style="font-family:'Segoe UI',sans-serif;font-size:11px;color:#93c5fd;"></span>
    </span>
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
        <div style="font-size:9.5pt;color:#64748b;margin-top:8px;">Manuscript ID: SN-{pid}-BOOK &middot; Domains: {e(book.get('fields', ''))} &middot; {e(str(book.get('generated_at') or ''))}{doi_html}</div>
      </div>
    </div>

    {body_html}

    <!-- BIBLIOGRAPHY -->
    <div class="chapter-start" id="book-bibliography">
      <h2 style="border-bottom:2px solid #0f172a;padding-bottom:8px;">{e(bib_title)}</h2>
      {bib_html}
    </div>
  </div>

  <script>
  function saveBookDoi(pid) {{
    var inp = document.getElementById('doiInput');
    var msg = document.getElementById('doiMsg');
    if (!inp || !msg) return;
    msg.textContent = 'Saving...';
    fetch('/api/patterns/' + pid + '/scholarly-book/doi', {{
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
