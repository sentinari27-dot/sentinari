"""§79 — 5-Stage (15-Indicator) R&D Progression Engine & 10-Section Research Paper."""
from __future__ import annotations

import ast
import html as _html
import json
import logging
import os
import re
import sqlite3
import textwrap
import time
from datetime import datetime, timezone
from typing import Any

from . import assessment_math as am
from .assessment_math import DIMENSIONS, LEVEL_BANDS, WEIGHTS, evaluate_pattern_matrix
from .llm_gateway import LLMGatewayError, get_gateway
from .pattern_report import _citation_items_for_pattern, _citations_for_pattern, _load_fields
from .apa7 import replace_numeric_citation_links, replace_numeric_citations
from .pattern_store import _connect as _store_connect, ensure_pattern_store, get_pattern, get_pattern_graph
from .victus_publication_gate import evaluate_and_stamp_publication
try:
    from .victus_publication_gate import evaluate_and_stamp_publication
except ImportError:  # pragma: no cover
    from victus_publication_gate import evaluate_and_stamp_publication  # type: ignore[no-redef]

RD_STAGES: list[dict[str, Any]] = [
    {"stage": 1, "key": "front_matter", "name": "1. Front Matter", "short_name": "Front Matter",
     "indicators": [{"key": "title", "label": "Title (R&D Objective)"}, {"key": "abstract", "label": "Abstract (150–250 words)"}, {"key": "keywords", "label": "Keywords (4–6 terms)"}]},
    {"stage": 2, "key": "introduction_framework", "name": "2. Introduction & Framework", "short_name": "Intro & Framework",
     "indicators": [{"key": "problem_statement", "label": "Problem Statement & Hypothesis"}, {"key": "literature_review", "label": "Background / Literature Review"}, {"key": "objectives", "label": "Measurable Objectives & Benefits"}]},
    {"stage": 3, "key": "methodology_design", "name": "3. Methodology & System Design", "short_name": "Methodology & Design",
     "indicators": [{"key": "system_architecture", "label": "System Architecture / Conceptual Design"}, {"key": "technical_specifications", "label": "Technical Specifications"}, {"key": "implementation_process", "label": "Development / Implementation Process"}]},
    {"stage": 4, "key": "testing_evaluation", "name": "4. Theoretical Testing, Results & Evaluation", "short_name": "Testing & Results",
     "indicators": [{"key": "experimental_setup", "label": "Experimental Setup / Testbed"}, {"key": "data_analysis_results", "label": "Data Analysis & Matrix Results"}, {"key": "discussion", "label": "Discussion & Benchmark Comparison"}]},
    {"stage": 5, "key": "back_matter", "name": "5. Back Matter", "short_name": "Back Matter",
     "indicators": [{"key": "conclusion", "label": "Conclusion & Viability"}, {"key": "future_scope", "label": "Future Scope & Scaling"}, {"key": "references_appendices", "label": "References & Appendices"}]},
]

TOTAL_INDICATORS = 15
REPORT_SECTION_ORDER = {
    "front_matter": 1, "benefits": 2, "introduction": 3, "methodology": 4, "assessment": 5,
    "pestel": 6, "recommendations": 7, "conclusions": 8, "analytics": 9, "references": 10,
}

_PAPER_CSS = """
  @page {
    size: A4;
    margin: 16mm 14mm 18mm 14mm;
    @bottom-left { content: "Sentinari Unified R&D Validation Paper"; font-family: "Segoe UI", sans-serif; font-size: 8.5pt; color: #64748b; }
    @bottom-right { content: "Page " counter(page) " of " counter(pages); font-family: "Segoe UI", sans-serif; font-size: 8.5pt; font-weight: 600; color: #334155; }
  }
  .eng-tag { position: relative; display: inline-block; border-bottom: 1.5px dotted #6366f1; cursor: help; font-weight: 600; color: #1e293b; padding: 0 2px; border-radius: 3px; }
  .eng-badge-tag { cursor: help; }
  #engTooltipModal { position: absolute; display: none; max-width: 320px; background: #0f172a; color: #f8fafc; border: 1px solid #334155; border-radius: 8px; padding: 10px 14px; z-index: 999999; font-size: 12px; line-height: 1.5; pointer-events: none; }
  #engTooltipModal .tt-header { font-weight: 700; font-size: 13px; color: #38bdf8; margin-bottom: 4px; border-bottom: 1px solid #1e293b; padding-bottom: 4px; }
  .eng-step-card { background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 18px; margin-bottom: 12px; }
  .eng-step-head { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; border-bottom: 1px solid #f1f5f9; padding-bottom: 8px; }
  .eng-step-num { font-weight: 800; font-size: 11px; background: #fef3c7; color: #92400e; padding: 2px 8px; border-radius: 999px; }
  .eng-step-title { font-weight: 700; font-size: 13.5px; color: #0f172a; }
  .eng-step-body { font-size: 13px; line-height: 1.65; color: #334155; white-space: pre-wrap; }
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
  table.calc { width: 100%; table-layout: fixed; border-collapse: collapse; margin: 12px 0; font-size: 11.5px; font-family: Consolas, monospace; word-break: normal; overflow-wrap: break-word; }
  table.calc th, table.calc td { border-bottom: 1px solid #e2e8f0; padding: 7px 8px; text-align: right; word-break: normal; overflow-wrap: break-word; }
  table.calc th { border-top: 1px solid #cbd5e1; border-bottom: 1.5px solid #0f172a; font-weight: 700; background: #f8fafc; }
  table.calc td:first-child, table.calc th:first-child { text-align: left; }
  table.calc tr { break-inside: avoid; }
  .band-1 { color: #64748b; } .band-2 { color: #b45309; font-weight: 700; } .band-3 { color: #15803d; font-weight: 700; }
  a.inline-cite { font-family: Consolas, monospace; font-size: 11.5px; font-weight: 700; color: #4338ca; background: #eef2ff; padding: 1px 5px; border-radius: 4px; text-decoration: none; }
  ul.benefits, ul.appendix-list { list-style: none; padding: 0; margin: 0; }
  ul.benefits li, ul.appendix-list li { display: block; position: relative; padding-left: 18px; font-size: 13px; line-height: 1.65; margin: 8px 0; color: #334155; }
  ul.benefits li::before, ul.appendix-list li::before { content: "\\2022"; position: absolute; left: 0; color: #4f46e5; font-size: 18px; }
  /* APA 7th Edition Hanging Indent Bibliography */
  .bib-item { padding: 8px 12px 8px 36px; text-indent: -24px; font-size: 12.5px; border-top: 1px solid #f1f5f9; break-inside: avoid; }
  .bib-ref { font-family: Georgia, serif; line-height: 1.65; margin: 0; color: #0f172a; text-indent: 0; padding-left: 24px; }
  .bib-ref a { color: #1d4ed8; text-decoration: none; word-break: break-all; }
  .bib-role { font-size: 10px; font-weight: 700; text-transform: uppercase; background: #f0fdf4; color: #166534; padding: 2px 7px; border-radius: 999px; }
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
    t = re.sub(r"[-_](?:pm|arxiv|oai)\d+$", "", t, flags=re.IGNORECASE)
    had_slug = "_" in t or (t.count("-") >= 2 and " " not in t)
    if had_slug:
        t = re.sub(r"[-_]+", " ", t)
    if " " not in t and len(t) > 14:
        t = re.sub(r"([a-z])([A-Z])", r"\1 \2", t)
        t = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", t)
        t = re.sub(r"([A-Za-z])(\d{4})(?=\b)", r"\1 \2", t)
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return "Untitled work"
    letters = [c for c in t if c.isalpha()]
    upper_ratio = sum(1 for c in letters if c.isupper()) / max(1, len(letters))
    if had_slug or upper_ratio > 0.6:
        proper = {
            "south", "africa", "african", "russia", "russian", "china", "chinese",
            "europe", "european", "india", "indian", "america", "american", "united",
            "states", "ukraine", "ukrainian", "britain", "british", "germany", "german",
            "france", "french", "japan", "japanese", "korea", "korean", "saudi", "israel",
            "iran", "sentinari", "lancet", "unesco", "zenodo",
        }
        out: list[str] = []
        cap_next = True
        for i, w in enumerate(t.split()):
            core = re.sub(r"[^A-Za-z0-9&]", "", w)
            if core.isupper() and 2 <= len(core) <= 5 and core.lower() not in {"the", "and", "for", "with", "from"}:
                nw = w
            elif i == 0 or cap_next:
                nw = w[:1].upper() + w[1:].lower() if w else w
            elif core.lower() in proper:
                nw = w[:1].upper() + w[1:].lower() if w else w
            else:
                nw = w.lower()
            out.append(nw)
            cap_next = w.endswith(":") or w.endswith("?") or w.endswith("!") or w.endswith(".")
        t = " ".join(out)
    else:
        t = t[0].upper() + t[1:]
    return t


def _format_apa7_authors(raw_authors: str) -> str:
    s = str(raw_authors or "").strip()
    bad_markers = (
        "sentinel engineering corpus", "sentinel war corpus", "smi sentinel",
        "unknown", "n/a", "windows", "online2pdf", "manager", "editorial",
        "contributors", "emachine", "admin", "user", "microsoft", "adobe",
    )
    if not s or any(b in s.lower() for b in bad_markers):
        return ""
    parts = [p.strip() for p in re.split(r"\s*;\s*|\s+and\s+|\s*&\s*", s) if p.strip()]
    formatted: list[str] = []
    for p in parts[:20]:
        p = re.sub(r"\([^)]*\)", "", p).strip()
        if not p:
            continue
        if "," in p:
            last, rest = p.split(",", 1)
            tokens = [w for w in rest.replace(".", " ").split() if w]
            initials = " ".join(f"{w[0].upper()}." for w in tokens)
            formatted.append(f"{last.strip()}, {initials}" if initials else last.strip())
        else:
            words = p.split()
            if len(words) >= 2:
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
    """Format strictly per APA 7th Edition (Author, A. A. (Year). Title. Publisher. DOI or URL)."""
    authors = _format_apa7_authors(str(meta.get("authors") or ""))
    raw_date = str(meta.get("published_date") or "").strip()
    ym = re.search(r"(19|20)\d{2}", raw_date)
    year = ym.group(0) if ym else "n.d."
    title = _clean_apa_title(str(meta.get("title") or fallback_title))
    pub = str(meta.get("publisher") or "").strip()
    if any(b in pub.lower() for b in ("smi sentinel", "sentinel engineering", "sentinel war", "sentinel domains")):
        pub = ""
    raw_url = str(meta.get("source_url") or fallback_url or "").strip()
    doi = str(meta.get("doi") or "").strip()
    if not doi:
        dm = re.search(r"10\.\d{4,9}/[^\s\"<>]+", raw_url)
        if dm and "doi.org" in raw_url.lower():
            doi = dm.group(0).rstrip(".")
    url_part = ""
    if doi:
        url_part = f"https://doi.org/{doi}"
    elif re.match(r"^https?://", raw_url, re.IGNORECASE) and "/api/skill-review/" not in raw_url:
        url_part = raw_url.rstrip(".")

    if authors:
        head = f"{_html.escape(authors)} ({year}). <i>{_html.escape(title)}</i>."
    else:
        head = f"<i>{_html.escape(title)}</i>. ({year})."
    tail_parts = []
    if pub and pub.lower() not in authors.lower():
        tail_parts.append(f"{_html.escape(pub)}.")
    if url_part:
        u_esc = _html.escape(url_part)
        tail_parts.append(f"<a href='{u_esc}' target='_blank' rel='noopener'>{u_esc}</a>")
    return f"{head} {' '.join(tail_parts)}".strip()


def _is_topic_compatible(query_tokens: list[str], title: str, text: str) -> bool:
    """Require a subject match and reject unrelated news or generic grant material."""
    if not query_tokens:
        return True
    hay = f"{title} {text}".lower()
    noise_terms = (
        "missile", "directed energy", "unmanned aircraft", "drone swarm", "battlespace",
        "cyber weapon", "electronic warfare", "fundsforngos", "who funds the night shift",
        "who will fund toilets", "community crèche", "shelters for survivors",
    )
    query_text = " ".join(query_tokens)
    if any(m in hay for m in noise_terms) and not any(m in query_text for m in noise_terms):
        return False
    geo_tokens = {"south", "africa", "african", "global", "national", "international"}
    subject_tokens = [tok for tok in query_tokens if tok not in geo_tokens]
    return bool(subject_tokens) and any(tok in hay for tok in subject_tokens)


def _llm_json(messages: list[dict[str, str]], max_tokens: int) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        response_text = get_gateway().chat(messages, temperature=0.2, max_tokens=max_tokens)
    finally:
        logging.getLogger("sentinari.rd_paper").info("R&D LLM request completed in %.2fs", time.perf_counter() - started)
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(response_text or "").strip(), flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("Model did not return a JSON object.")
    candidate = text[start : end + 1]
    try:
        return json.loads(candidate, strict=False)
    except Exception:
        return json.loads(re.sub(r'\\(?![/\"\\bfnrt]|u[0-9a-fA-F]{4})', r'\\\\', candidate), strict=False)


def _canonical_latex() -> str:
    return (
        r"\begin{aligned}"
        r"\text{SD}_{i}(\%) &= \left(\frac{W_{i}\cdot S_{i}(x)}{\sum_{j=1}^{n}W_{j}\cdot S_{j}(x)}\right)\times 100\% \\[3pt]"
        r"G_{i}(x) &= A_{i}\cdot\exp\!\left(-\frac{(x-\mu_{i})^{2}}{2\sigma_{i}^{2}}\right) \qquad \text{NSIS} = \sum_{j=1}^{n} W_{j}\cdot S_{j}(x)"
        r"\end{aligned}"
    )


def _computed_formalism_latex(evaluation: dict[str, Any]) -> str:
    x, s, sd = evaluation.get("x_levels") or {}, evaluation.get("s_scores") or {}, evaluation.get("sd_percent") or {}
    nsis = float(evaluation.get("nsis") or 0.0)
    dims = evaluation.get("dimensions") or DIMENSIONS
    x_vals = r",\; ".join(f"{float(x.get(d, 0)):.2f}" for d in dims)
    s_vals = r",\; ".join(f"{float(s.get(d, 0)):.3f}" for d in dims)
    sd_vals = r",\; ".join(fr"{float(sd.get(d, 0)):.1f}\%" for d in dims)
    return (
        r"\begin{aligned}\text{NSIS} &= \sum_{j=1}^{7} W_{j}\cdot S_{j}(x) = " + f"{nsis:.4f}" + r" \\[3pt]"
        + r"\mathbf{x} &= \left[" + x_vals + r"\right] \\[3pt]\mathbf{S}(x) &= \left[" + s_vals
        + r"\right] \\[3pt]\mathbf{SD}(\%) &= \left[" + sd_vals + r"\right]\end{aligned}"
    )


def _parse_rd_json(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def _is_indicator_done(stage_key: str, ind_key: str, rd_data: dict[str, Any]) -> bool:
    sec = rd_data.get(stage_key)
    if not isinstance(sec, dict):
        return False
    val = sec.get(ind_key)
    if isinstance(val, (list, dict)):
        return bool(val)
    return len(str(val or "").strip()) >= 15


def evaluate_rd_indicators(pattern: dict[str, Any] | None = None, rd_data: dict[str, Any] | None = None) -> dict[str, Any]:
    if rd_data is None:
        rd_data = _parse_rd_json((pattern or {}).get("rd_indicators_json"))
    stages_out: list[dict[str, Any]] = []
    completed_total = 0
    first_incomplete_stage = 5
    found_incomplete = False
    for st in RD_STAGES:
        st_num, st_key = int(st["stage"]), str(st["key"])
        ind_list, st_done_count = [], 0
        for ind in st["indicators"]:
            ikey = str(ind["key"])
            done = _is_indicator_done(st_key, ikey, rd_data)
            if done:
                st_done_count += 1
                completed_total += 1
            ind_list.append({"key": ikey, "label": str(ind["label"]), "done": done})
        st_total = len(st["indicators"])
        st_done = st_done_count == st_total
        if not st_done and not found_incomplete:
            first_incomplete_stage, found_incomplete = st_num, True
        stages_out.append({
            "stage": st_num, "key": st_key, "name": str(st["name"]), "short_name": str(st["short_name"]),
            "completed": st_done_count, "total": st_total,
            "percent": round(100.0 * st_done_count / max(1, st_total), 1), "done": st_done, "indicators": ind_list,
        })
    progress_pct = round(100.0 * completed_total / TOTAL_INDICATORS, 1)
    stage_label = (
        "All 5 R&D Stages Complete (15/15 indicators)"
        if completed_total >= TOTAL_INDICATORS
        else f"Developing {RD_STAGES[first_incomplete_stage - 1]['name']} ({completed_total}/{TOTAL_INDICATORS} indicators)"
    )
    return {
        "completed_indicators": completed_total, "total_indicators": TOTAL_INDICATORS,
        "progress_pct": progress_pct, "current_stage": first_incomplete_stage,
        "stage_label": stage_label, "stages": stages_out,
    }
def _is_thesis_relevant_source(item: dict[str, Any]) -> bool:
    return str(item.get("relevance") or item.get("relevance_status") or "").strip().lower() in {"directly relevant", "partially relevant"}


def _is_supporting_source(item: dict[str, Any]) -> bool:
    return _is_thesis_relevant_source(item) and str(item.get("stance") or "").strip().lower() in {"supports thesis", "supports", "supporting"}


_ASSESSED_STANCES = {"supports thesis", "supports", "supporting", "partially supports / qualifies", "does not support / contradicts thesis"}


def _has_assessed_stance(item: dict[str, Any]) -> bool:
    return str(item.get("stance") or "").strip().lower() in _ASSESSED_STANCES


def _discussion_stance_tally(items: list[dict[str, Any]], cited_nums: set[int]) -> dict[str, int]:
    tally = {"strengthen": 0, "qualify": 0, "challenge": 0}
    for item in items:
        if not (str(item.get("source_num") or "").isdigit() and int(item["source_num"]) in cited_nums):
            continue
        stance = str(item.get("stance") or "").strip().lower()
        if stance in {"supports thesis", "supports", "supporting"}:
            tally["strengthen"] += 1
        elif stance == "partially supports / qualifies":
            tally["qualify"] += 1
        elif stance == "does not support / contradicts thesis":
            tally["challenge"] += 1
    return tally


def _is_constructive_source(item: dict[str, Any]) -> bool:
    return _is_thesis_relevant_source(item) and str(item.get("stance") or "").strip().lower() in {
        "supports thesis", "supports", "supporting", "partially supports / qualifies",
    }


def _constructive_source_nums(items: list[dict[str, Any]]) -> set[int]:
    return {int(i["source_num"]) for i in items if _is_constructive_source(i) and str(i.get("source_num") or "").isdigit()}


def _supporting_source_nums(items: list[dict[str, Any]]) -> set[int]:
    return {int(i["source_num"]) for i in items if _is_supporting_source(i) and str(i.get("source_num") or "").isdigit()}


def _relevant_source_nums(items: list[dict[str, Any]]) -> set[int]:
    return {int(i["source_num"]) for i in items if _is_thesis_relevant_source(i) and str(i.get("source_num") or "").isdigit()}


def _limit_source_nums(source_nums: set[int], bibliography_size: int) -> set[int]:
    return {num for num in source_nums if 1 <= num <= bibliography_size}


_PESTEL_DIMENSIONS = [
    ("political", "Political Situation"), ("economic", "Economic Situation"), ("social", "Social Situation"),
    ("technological", "Technological Situation"), ("environmental", "Environmental Situation"), ("legal", "Legal Situation"),
]
_PESTEL_FIELD_LABELS = {
    "global_implications": "Global implications", "implications_for_proposed_solution": "Implications for the proposed solution",
    "opportunities": "Opportunities", "risks_constraints": "Risks and constraints", "interactions": "Interactions with other PESTEL dimensions",
}


def _pestel_key(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text or "").strip().lower()).strip("_")


def _pestel_dimension_key(key: Any) -> str:
    parts = _pestel_key(key).split("_")
    return next((dim for dim, _ in _PESTEL_DIMENSIONS if dim in parts), "")


def _pestel_field_key(key: Any) -> str:
    k = _pestel_key(key)
    if "global" in k and ("implication" in k or "plication" in k):
        return "global_implications"
    if ("implication" in k or "plication" in k) and ("solution" in k or "proposed" in k or "proposal" in k):
        return "implications_for_proposed_solution"
    if "opportunit" in k:
        return "opportunities"
    if "risk" in k or "constraint" in k:
        return "risks_constraints"
    if "interaction" in k:
        return "interactions"
    return k


def _pestel_text(value: Any) -> str:
    return "\n\n".join(_pestel_text(v) for v in value if _pestel_text(v)) if isinstance(value, (list, tuple)) else str(value or "").strip()


def _parse_pestel_structure(raw: Any) -> dict[str, dict[str, str]]:
    value: Any = raw
    if not isinstance(value, dict):
        text = str(raw or "")
        s, e = text.find("{"), text.rfind("}")
        if s == -1 or e <= s:
            return {}
        value = None
        for loader in (json.loads, ast.literal_eval):
            try:
                value = loader(text[s : e + 1])
                break
            except Exception:
                continue
        if not isinstance(value, dict):
            return {}
    parsed: dict[str, dict[str, str]] = {}
    for raw_key, item in value.items():
        dim = _pestel_dimension_key(raw_key)
        if not dim:
            continue
        fields: dict[str, str] = {}
        if isinstance(item, dict):
            for name, fv in item.items():
                key, txt = _pestel_field_key(name), _pestel_text(fv)
                if key and txt:
                    fields[key] = f"{fields[key]}\n\n{txt}" if key in fields else txt
        elif _pestel_text(item):
            fields["global_implications"] = _pestel_text(item)
        if fields:
            parsed[dim] = fields
    return {k: parsed[k] for k, _ in _PESTEL_DIMENSIONS if k in parsed}


def _cited_source_nums(text: str) -> set[int]:
    return {int(m.group(1)) for m in re.finditer(r"\[(\d+)\]", text)}


def _bibliography_citation_nums(bibliography: list[dict[str, Any]]) -> set[int]:
    return {int(item.get("_citation_num") or idx) for idx, item in enumerate(bibliography, start=1)}


def _relevant_bibliography(bibliography: list[dict[str, Any]], source_evaluations: list[dict[str, Any]], discussion: str | None = None) -> list[dict[str, Any]]:
    avail = _bibliography_citation_nums(bibliography)
    rel = _relevant_source_nums(source_evaluations) & avail
    return [{**it, "_citation_num": int(it.get("_citation_num") or n)} for n, it in enumerate(bibliography, start=1) if int(it.get("_citation_num") or n) in rel]


def _source_evaluations(intro: dict[str, Any]) -> list[dict[str, Any]]:
    raw = intro.get("source_evaluations") or []
    return [item for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


def _sentence_paragraphs(text: str) -> list[list[str]]:
    sentence_re = re.compile(r".*?[.!?]+(?:\s*\[\d+\])*(?=\s|$)|.+$", re.DOTALL)
    paragraphs: list[list[str]] = []
    for paragraph in re.split(r"\n\s*\n", str(text or "").strip()):
        sentences = [m.group(0).strip() for line in paragraph.splitlines() for m in sentence_re.finditer(line.strip()) if m.group(0).strip()]
        if sentences:
            paragraphs.append(sentences)
    return paragraphs


def _evidence_scoped_prose(text: str, allowed_source_nums: set[int], fallback: str) -> str:
    retained: list[str] = []
    for paragraph in _sentence_paragraphs(text):
        para_text = " ".join(paragraph)
        para_cites = {int(c.group(1)) for c in re.finditer(r"\[(\d+)\]", para_text) if int(c.group(1)) in allowed_source_nums}
        if not para_cites:
            continue
        cleaned = re.sub(r"\[(\d+)\]", lambda c: c.group(0) if int(c.group(1)) in allowed_source_nums else "", para_text)
        retained.append(cleaned)
    return "\n\n".join(retained) if retained else fallback


def _source_audit_cited_text(text: str, source_num: int) -> str:
    sentences = [re.sub(r"\[\d+\]", "", s).strip() for p in _sentence_paragraphs(text) for s in p]
    return " ".join(f"{s} [{source_num}]" for s in sentences if s.strip())


def _narrative_gap_fallback(section: str, relevant_nums: set[int]) -> str:
    refs = " ".join(f"[{num}]" for num in sorted(relevant_nums))
    mapping = {
        "objectives": "Proposed research objective (work plan, not a finding): define a test for the thesis, verify primary evidence, and document a reproducible evaluation.",
        "implementation": "Proposed validation methodology (not an implemented system or research finding): define the question, verify primary evidence, specify reproducible methods, record results, and seek independent review.",
        "future scope": "Proposed validation methodology (not a research finding): verify primary evidence, document a reproducible test, and seek independent review.",
        "setup": "No source-cited experiment or proof-verification setup is documented in this report.",
        "results": "No source-cited empirical result or verified proof is available; heuristic scores are not empirical findings.",
        "benefits": "No source-cited benefits can be presented; recorded potential benefits remain unverified.",
        "abstract": "No evidence-grounded abstract can be generated because no thesis-relevant source has a sentence-attached citation.",
    }
    if section in mapping:
        return mapping[section]
    if section == "thesis":
        return f"Relevant source(s) {refs} were assessed, but no sentence-attached citation was generated for the recorded thesis claim; it remains unverified." if relevant_nums else "The recorded thesis claim has no sentence-attached citation to an audited supporting source; it remains unverified."
    if relevant_nums:
        return f"Relevant source(s) {refs} were assessed, but no sentence-attached, auditable citation was generated for the {section} prose; no claim is reported here."
    return f"No thesis-relevant uploaded source was assessed for the {section} claims; no claim is reported here."


def _pestel_html(raw: Any, citation_nums: set[int]) -> str:
    structured = _parse_pestel_structure(raw)
    if not structured:
        safe = _evidence_scoped_prose(raw, citation_nums, "No relevant cited evidence is available for a defensible global PESTEL assessment.")
        return "".join(f"<p class='body'>{_format_prose_with_inline_citations(p, citation_nums)}</p>" for p in safe.split("\n\n") if p.strip())
    chunks = []
    for idx, (key, label) in enumerate(_PESTEL_DIMENSIONS, start=1):
        item = structured.get(key)
        if not item:
            continue
        chunks.append(f"<h4 class='subsec pestel-dimension'>6.3.{idx} {_html.escape(label)}</h4>")
        for fk in [k for k in _PESTEL_FIELD_LABELS if k in item] + [k for k in item if k not in _PESTEL_FIELD_LABELS]:
            safe = _evidence_scoped_prose(item.get(fk, ""), citation_nums, "No source-cited assessment is available for this subdimension.")
            lbl = _PESTEL_FIELD_LABELS.get(fk, fk.replace("_", " ").capitalize())
            chunks.append(f"<h5 class='pestel-field'>{_html.escape(lbl)}</h5>")
            chunks.extend(f"<p class='body'>{_format_prose_with_inline_citations(p, citation_nums)}</p>" for p in safe.split("\n\n") if p.strip())
    return "".join(chunks)


def _pestel_pdf_lines(raw: Any, citation_nums: set[int]) -> list[str]:
    structured = _parse_pestel_structure(raw)
    if not structured:
        return _w(_evidence_scoped_prose(raw, citation_nums, "No relevant cited evidence is available for a defensible global PESTEL assessment."))
    lines: list[str] = ["6.3 PESTEL DIMENSIONS"]
    for idx, (key, label) in enumerate(_PESTEL_DIMENSIONS, start=1):
        item = structured.get(key)
        if not item:
            continue
        lines.extend([f"6.3.{idx} {label.upper()}", ""])
        for fk in [k for k in _PESTEL_FIELD_LABELS if k in item] + [k for k in item if k not in _PESTEL_FIELD_LABELS]:
            safe = _evidence_scoped_prose(item.get(fk, ""), citation_nums, "No source-cited assessment is available for this subdimension.")
            lbl = _PESTEL_FIELD_LABELS.get(fk, fk.replace("_", " ").capitalize())
            lines.extend([f"{lbl}:", *_w(safe), ""])
    return lines


def _discussion_gap_fallback(relevant_nums: set[int]) -> str:
    if not relevant_nums:
        return "No source-cited discussion is available. The thesis remains unresolved pending discussion of relevant supporting and challenging evidence."
    return "Thesis-relevant sources were assessed, but no source-cited discussion was generated. The thesis remains unresolved until supporting and challenging evidence is discussed."


def _evidence_gap_fallback(section: str, supporting_nums: set[int]) -> str:
    if not supporting_nums:
        if section == "recommendation":
            return RECOMMENDED_SOLUTIONS_FALLBACK
        if section == "conclusion":
            return "No thesis-relevant uploaded source was assessed as supporting the thesis; no cited conclusion was generated, and the conclusion remains undetermined pending relevant evidence and independent validation."
        return "No thesis-relevant uploaded source was assessed as supporting the thesis; the available evidence does not establish a discussion argument."
    refs = " ".join(f"[{num}]" for num in sorted(supporting_nums))
    if section == "recommendation":
        return f"Relevant source(s) {refs} were assessed, but the available excerpts do not establish a defensible intervention. Compare supporting and contradictory evidence before recommending an intervention."
    if section == "conclusion":
        return f"Relevant supporting source(s) {refs} are recorded, but no cited conclusion was generated. The thesis remains undetermined pending independent validation."
    return f"Relevant supporting source(s) {refs} are recorded, but no cited discussion was generated."


def _build_stage_data(
    stage_num: int,
    pattern: dict[str, Any],
    existing_rd: dict[str, Any],
    *,
    fields: list[str],
    field_pretty: str,
    evidence_excerpts: list[str],
    evaluation: dict[str, Any],
    bibliography: list[dict[str, str]],
    llm_sections: dict[str, Any],
) -> dict[str, Any]:
    title = str(pattern.get("title") or "Untitled Pattern").strip()
    stmt = str(pattern.get("statement") or "").strip()
    recorded_thesis = (stmt or title).strip()
    ptype = str(pattern.get("pattern_type") or "cross_domain_bridge").replace("_", " ")
    nsis = float(evaluation.get("nsis") or 0.0)
    sd = evaluation.get("sd_percent") or {}
    x_levels = evaluation.get("x_levels") or {}
    source_evals = [item for item in (llm_sections.get("source_evaluations") or []) if isinstance(item, dict)]
    relevant_nums = _limit_source_nums(_relevant_source_nums(source_evals), len(bibliography))
    supporting_nums = _limit_source_nums(_supporting_source_nums(source_evals), len(bibliography))

    if stage_num == 1:
        raw_title = str(llm_sections.get("title") or "").strip()
        final_title = raw_title if len(raw_title) >= 18 else f"Preliminary Review of {title}"
        raw_abs = str(llm_sections.get("abstract") or "").strip()
        fallback_abs = re.sub(r"\[(\d+)\]", lambda m: m.group(0) if int(m.group(1)) in relevant_nums else "", raw_abs)
        final_abs = _evidence_scoped_prose(raw_abs, relevant_nums, fallback_abs or _narrative_gap_fallback("abstract", relevant_nums))
        raw_kw = llm_sections.get("keywords")
        kw_list = [str(k).strip() for k in raw_kw if str(k).strip()] if isinstance(raw_kw, list) else (
            [k.strip() for k in re.split(r"[,;]+", raw_kw) if k.strip()] if isinstance(raw_kw, str) else []
        )
        for dk in [*[f.replace("-", " ").title() for f in fields[:2]], ptype.title(), "Preliminary research", "Evidence review", "Validation required"]:
            if len(kw_list) >= 6:
                break
            if dk.lower() not in {k.lower() for k in kw_list}:
                kw_list.append(dk)
        return {"title": final_title, "abstract": final_abs, "abstract_word_count": len(final_abs.split()), "keywords": kw_list[:6]}

    if stage_num == 2:
        if not source_evals:
            for src in (existing_rd.get("_comprehensive_sources") or {}).get("source_records") or []:
                if isinstance(src, dict):
                    source_evals.append({
                        "source_num": int(src.get("num") or 0), "source_title": str(src.get("title") or "Uploaded source"),
                        "field": str(src.get("field") or ""), "stance": "Unassessed / Insufficient Evidence",
                        "relevance": "Insufficient Evidence", "relevance_reason": "Automated relevance review was not completed.",
                        "relationship_to_thesis": "Not assessed.", "key_evidence_and_arguments": "No thesis-specific evidence claim has been assessed.",
                    })
        prob_raw = str(llm_sections.get("problem_statement") or "").strip()
        if supporting_nums and prob_raw:
            prob = _evidence_scoped_prose(prob_raw, supporting_nums, recorded_thesis)
        else:
            scoped_rel = _evidence_scoped_prose(prob_raw, relevant_nums, "") if (relevant_nums and prob_raw) else ""
            prob = f"Research Objective / Thesis under Investigation: {recorded_thesis}. " + (
                scoped_rel or "Note: No empirical dataset in the current library directly validates this thesis yet; the framework below defines the analytical scope and validation criteria."
            )
        lit_raw = str(llm_sections.get("literature_review") or "").strip()
        lit = _evidence_scoped_prose(lit_raw, relevant_nums, _narrative_gap_fallback("literature review", relevant_nums))
        raw_obj = llm_sections.get("objectives")
        obj_list = [str(o).strip() for o in raw_obj if len(str(o).strip()) >= 15] if isinstance(raw_obj, list) else []
        if len(obj_list) < 3:
            obj_list = [
                "Objective 1: Define the research question, scope, assumptions, and criteria for a valid result.",
                "Objective 2: Identify and review primary sources or datasets directly relevant to the stated question.",
                "Objective 3: Design and document an appropriate reproducible validation, then report limitations and unresolved questions.",
            ]
        final_objs = (
            [_evidence_scoped_prose("\n\n".join(obj_list), supporting_nums, "\n\n".join(obj_list))]
            if supporting_nums else obj_list
        )
        for src in source_evals:
            snum = int(src.get("source_num") or 0)
            if not 1 <= snum <= len(bibliography):
                src.update({"relevance": "Insufficient Evidence", "stance": "Unassessed / Insufficient Evidence",
                            "relevance_reason": "No matching bibliography record.", "relationship_to_thesis": "No matching record.",
                            "key_evidence_and_arguments": "No matching record."})
                continue
            for k in ("relevance_reason", "relationship_to_thesis", "key_evidence_and_arguments", "domain_contribution"):
                src[k] = _source_audit_cited_text(str(src.get(k) or ""), snum)
        return {
            "problem_statement": prob, "hypothesis_formulation": recorded_thesis,
            "literature_review": lit, "source_evaluations": source_evals, "inline_citations": [], "objectives": final_objs,
        }

    if stage_num == 3:
        arch = _evidence_scoped_prose(str(llm_sections.get("system_architecture") or ""), supporting_nums, _narrative_gap_fallback("system architecture", relevant_nums))
        raw_nodes = llm_sections.get("architecture_nodes")
        nodes = [n for n in (_evidence_scoped_prose(str(x), supporting_nums, "").strip() for x in (raw_nodes or [])) if n and "Uncited or unverified" not in n] if isinstance(raw_nodes, list) else []
        if len(nodes) < 3:
            nodes = ["Proposed: define the question", "Review cited evidence", "Design reproducible validation", "Seek independent review"]
        specs = _evidence_scoped_prose(str(llm_sections.get("technical_specifications") or ""), supporting_nums, _narrative_gap_fallback("technical specifications", relevant_nums))

        proc = _evidence_scoped_prose(str(llm_sections.get("implementation_process") or ""), supporting_nums, _narrative_gap_fallback("implementation", relevant_nums))
        return {"system_architecture": arch, "architecture_nodes": nodes[:5], "technical_specifications": specs, "implementation_process": proc}

    if stage_num == 4:
        setup = _evidence_scoped_prose(str(llm_sections.get("experimental_setup") or ""), supporting_nums, _narrative_gap_fallback("setup", relevant_nums))
        res_sum = _evidence_scoped_prose(str(llm_sections.get("data_analysis_results") or ""), supporting_nums, _narrative_gap_fallback("results", relevant_nums))
        disc = _evidence_scoped_prose(str(llm_sections.get("discussion") or ""), relevant_nums, _discussion_gap_fallback(relevant_nums))
        return {
            "experimental_setup": setup, "data_analysis_results": res_sum, "discussion": disc, "nsis": nsis,
            "sd_percent": {d: round(float(sd.get(d, 0.0)), 1) for d in DIMENSIONS},
            "x_levels": {d: round(float(x_levels.get(d, 0.0)), 2) for d in DIMENSIONS},
        }

    # Stage 5: Back Matter
    conc = _evidence_scoped_prose(str(llm_sections.get("conclusion") or ""), relevant_nums, _evidence_gap_fallback("conclusion", supporting_nums or relevant_nums))
    future = _evidence_scoped_prose(str(llm_sections.get("future_scope") or ""), supporting_nums, _narrative_gap_fallback("future scope", relevant_nums))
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
    rec_raw = str(llm_sections.get("recommended_solutions") or "").strip()
    rec_solutions = _evidence_scoped_prose(rec_raw, relevant_nums, _evidence_gap_fallback("recommendation", supporting_nums or relevant_nums)) if rec_raw else RECOMMENDED_SOLUTIONS_FALLBACK
    test_saved = existing_rd.get("testing_evaluation") if isinstance(existing_rd.get("testing_evaluation"), dict) else {}
    disc_nums = relevant_nums & _cited_source_nums(str(llm_sections.get("discussion") or test_saved.get("discussion") or ""))
    appendices_list = []
    for idx, ex in enumerate(evidence_excerpts, start=1):
        m = re.match(r"\[(\d+)\]\s*(.*)", ex, re.DOTALL)
        if m and int(m.group(1)) in disc_nums:
            appendices_list.append(f"Appendix C.{idx} — Primary Evidence Excerpt: {_source_audit_cited_text(m.group(2)[:480], int(m.group(1)))}")
    if not appendices_list:
        appendices_list.append("No primary evidence excerpts are recorded for this pattern.")
    return {
        "conclusion": conc, "future_scope": future, "pestel_analysis": pestel, "recommended_solutions": rec_solutions,
        "references": bibliography, "appendices": appendices_list,
        "references_appendices": f"{len(disc_nums)} thesis-relevant source(s) cited in the discussion and {len(appendices_list)} related appendix item(s) compiled.",
    }


def _rd_source_limit(default: int = 80) -> int:
    try:
        return max(10, min(200, int(os.getenv("SENTINARI_RD_MAX_SOURCES", str(default)))))
    except (TypeError, ValueError):
        return default


def _gather_comprehensive_sources(
    pattern: dict[str, Any],
    fields: list[str],
    *,
    max_docs: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], list[str]]:
    """Collect topic-matched library datasets with strict title deduplication (no unrelated field dump)."""
    retrieval_started = time.perf_counter()
    max_docs = _rd_source_limit() if max_docs is None else max(10, min(200, int(max_docs)))
    from .db import library_connection
    from .pattern_report import _library_doc

    query_seed = f"{pattern.get('title') or ''} {pattern.get('statement') or ''}".strip()
    stopwords = {
        "with", "from", "that", "this", "discuss", "develop", "solution", "solutions", "analysis", "study", "paper",
        "research", "review", "thesis", "topic", "system", "impact", "global", "index", "report", "using", "based",
        "determine", "version",
    }
    unique_tokens = list(dict.fromkeys(w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", query_seed) if w.lower() not in stopwords))[:8]

    doc_buckets: dict[str, dict[str, Any]] = {}
    seen_norm_titles: set[str] = set()
    ordered_keys: list[str] = []

    def _add_source(doc_id: int, title: str, excerpt: str, field_name: str, role: str, source_url: str = "", doc_meta: dict[str, Any] | None = None) -> None:
        if str(title or "").strip().lower().startswith("preliminary review of"):
            return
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
            raw_url = str(meta.get("source_url") or "")
            ext_url = raw_url if re.match(r"^https?://", raw_url, re.IGNORECASE) else ""
            doc_buckets[key] = {
                "document_id": doc_id, "title": str(meta.get("title") or title),
                "field": str(meta.get("scientific_field") or field_name or "interdisciplinary"),
                "authors": str(meta.get("authors") or ""), "published_date": str(meta.get("published_date") or ""),
                "role": role, "source_url": ext_url,
                "full_reference": apa_plain, "apa_html": apa_html, "excerpts": [], "seen_prefixes": set(),
            }
            if norm_title:
                seen_norm_titles.add(norm_title)
            ordered_keys.append(key)
        bucket = doc_buckets[key]
        if clean_ex:
            pref = clean_ex[:90].lower()
            if pref not in bucket["seen_prefixes"] and len(bucket["excerpts"]) < 4:
                bucket["seen_prefixes"].add(pref)
                bucket["excerpts"].append(clean_ex[:900])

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

    if len(ordered_keys) < max_docs and len(unique_tokens) >= 2:
        try:
            with library_connection("gemma") as conn:
                score_expr = " + ".join("(CASE WHEN LOWER(COALESCE(d.title, '') || ' ' || COALESCE(d.topic, '')) LIKE ? THEN 1 ELSE 0 END)" for _ in unique_tokens)
                params = [f"%{tok}%" for tok in unique_tokens]
                doc_rows = conn.execute(
                    f"SELECT d.id, d.title, d.authors, d.publisher, d.published_date, d.source_url, d.source_type, d.scientific_field, d.module, d.topic, ({score_expr}) AS match_score FROM documents d WHERE COALESCE(d.title, '') <> '' AND ({score_expr}) >= 1 ORDER BY match_score DESC, d.id DESC LIMIT ?",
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

    source_records, bibliography, evidence_excerpts = [], [], []
    for idx, key in enumerate(ordered_keys, start=1):
        b = doc_buckets[key]
        combined_ex = "\n".join(b["excerpts"]) if b["excerpts"] else f"Document title: {b['title']}"
        source_records.append({"num": idx, "document_id": b["document_id"], "title": b["title"], "field": b["field"], "role": b["role"], "excerpt": combined_ex[:1800]})
        bibliography.append({"citation_key": _cite_key(idx), "full_reference": b["full_reference"], "apa_html": b["apa_html"], "title": b["title"], "source_url": b["source_url"], "role": b["role"], "document_id": str(b["document_id"] or ""), "authors": b.get("authors", ""), "published_date": b.get("published_date", "")})
        evidence_excerpts.append(f"[{idx}] {b['title']} ({b['field']}): {combined_ex[:1200]}")

    logging.getLogger("sentinari.rd_paper").info("R&D evidence retrieval completed in %.2fs (%s clean records)", time.perf_counter() - retrieval_started, len(source_records))
    return source_records, bibliography, evidence_excerpts

def _synthesize_dialectical_source_reviews(pattern: dict[str, Any], field_pretty: str, source_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    log = logging.getLogger("sentinari.rd_paper")
    evaluations: list[dict[str, Any]] = []
    if not source_records:
        return evaluations
    thesis_title = str(pattern.get("title") or "").strip()
    thesis_stmt = str(pattern.get("statement") or "").strip()
    for start in range(0, len(source_records), 8):
        batch = source_records[start : start + 8]
        batch_text = "\n\n".join(f"[{sr['num']}] Title: {sr['title']} (Field: {sr['field']} | Role: {sr['role']})\nExcerpt: {sr['excerpt'][:1100]}" for sr in batch)
        try:
            resp = _llm_json(
                [
                    {"role": "system", "content": (
                        "You are a rigorous academic peer reviewer conducting a dialectical thesis audit. For EVERY numbered source in the batch, evaluate: "
                        "1. Whether its excerpt is Directly Relevant, Partially Relevant, Not Relevant, or Insufficient Evidence to the exact thesis. "
                        "2. Its relationship to the Thesis and why it is or is not relevant. "
                        "3. Whether it Supports Thesis, Partially Supports / Qualifies, or Does Not Support / Contradicts Thesis. "
                        "4. Specific arguments or findings from the excerpt only. "
                        "Return ONLY valid JSON: {\"evaluations\": [{\"source_num\": <int>, \"stance\": \"Supports Thesis\" | \"Partially Supports / Qualifies\" | \"Does Not Support / Contradicts Thesis\", "
                        "\"relevance\": \"Directly Relevant\" | \"Partially Relevant\" | \"Not Relevant\" | \"Insufficient Evidence\", \"relevance_reason\": \"...\", "
                        "\"relationship_to_thesis\": \"...\", \"key_evidence_and_arguments\": \"...\", \"domain_contribution\": \"...\"}]}"
                    )},
                    {"role": "user", "content": f"Thesis / Topic: {thesis_title}\nFields: {field_pretty}\nThesis Statement: {thesis_stmt}\n\nUPLOADED SOURCES BATCH:\n{batch_text}"},
                ],
                max_tokens=3500,
            )
            by_num = {int(it["source_num"]): it for it in (resp.get("evaluations") or []) if isinstance(it, dict) and it.get("source_num") is not None}
            for sr in batch:
                num = int(sr["num"])
                found = by_num.get(num) or {}
                stance = str(found.get("stance") or "Unassessed / Insufficient Evidence").strip()
                if stance.lower() not in _ASSESSED_STANCES:
                    stance = "Unassessed / Insufficient Evidence"
                relevance = str(found.get("relevance") or "").strip()
                if relevance.lower() not in {"directly relevant", "partially relevant", "not relevant", "insufficient evidence"}:
                    relevance = "Insufficient Evidence"
                evaluations.append({
                    "source_num": num, "source_title": sr["title"], "field": sr["field"], "stance": stance, "relevance": relevance,
                    "relevance_reason": str(found.get("relevance_reason") or "Source support is unverified.").strip(),
                    "relationship_to_thesis": str(found.get("relationship_to_thesis") or "No source-specific relationship established.").strip(),
                    "domain_contribution": str(found.get("domain_contribution") or "").strip(),
                    "key_evidence_and_arguments": str(found.get("key_evidence_and_arguments") or "No source-specific argument established.").strip(),
                })
        except Exception as ex:
            log.warning("Dialectical batch %s-%s failed: %s", start + 1, start + len(batch), ex)
            for sr in batch:
                evaluations.append({
                    "source_num": int(sr["num"]), "source_title": sr["title"], "field": sr["field"],
                    "stance": "Unassessed / Insufficient Evidence", "relevance": "Insufficient Evidence",
                    "relevance_reason": "Source relevance review failed.", "relationship_to_thesis": "Not assessed.", "key_evidence_and_arguments": "Not assessed.",
                })
    return evaluations


def _synthesize_llm_all_stages(
    pattern: dict[str, Any], field_pretty: str, evidence_text: str, evaluation: dict[str, Any], source_records: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    log = logging.getLogger("sentinari.rd_paper")
    combined: dict[str, Any] = {}
    source_evals = _synthesize_dialectical_source_reviews(pattern, field_pretty, source_records) if source_records else []
    if source_evals:
        combined["source_evaluations"] = source_evals

    relevant_evals = [ev for ev in source_evals if _is_thesis_relevant_source(ev)]
    relevant_nums = {int(ev["source_num"]) for ev in relevant_evals}
    usable_nums = {int(ev["source_num"]) for ev in source_evals if str(ev.get("relevance") or "").strip().lower() != "not relevant"}
    if not usable_nums:
        usable_nums = {int(sr["num"]) for sr in (source_records or [])}
    relevant_text = "\n\n".join(f"[{sr['num']}] {sr['title']} (Field: {sr['field']})\nExcerpt: {sr['excerpt']}" for sr in (source_records or []) if int(sr["num"]) in usable_nums) or "(no thesis-relevant source excerpts established)"
    discussion_evals = [ev for ev in source_evals if _has_assessed_stance(ev) and str(ev.get("relevance") or "").strip().lower() != "not relevant"]
    discussion_nums = {int(ev["source_num"]) for ev in discussion_evals}
    discussion_text = "\n\n".join(f"[{sr['num']}] {sr['title']} (Field: {sr['field']})\nExcerpt: {sr['excerpt']}" for sr in (source_records or []) if int(sr["num"]) in discussion_nums) or "(no assessed-stance excerpts)"
    _stance_order = {"supports thesis": 0, "partially supports / qualifies": 1, "does not support / contradicts thesis": 2}
    dialectical_digest = "\n".join(
        f"[{ev['source_num']}] DOMAIN: {str(ev.get('field') or 'interdisciplinary').title()} — {ev['source_title']} — STANCE: {ev['stance']}\n    Evidence: {ev['key_evidence_and_arguments']}"
        for ev in sorted(discussion_evals, key=lambda e_: (str(e_.get("field") or "").lower(), _stance_order.get(str(e_.get("stance") or "").strip().lower(), 9)))
    )
    base_context = f"Research Topic: {pattern.get('title')}\nFields: {field_pretty}\nCore Thesis: {pattern.get('statement')}\n\nAVAILABLE SOURCES ({len(usable_nums)}):\n{relevant_text[:40000]}\n"
    if dialectical_digest:
        base_context += f"\nEVIDENCE BY DOMAIN & STANCE:\n{dialectical_digest[:24000]}\n"

    try:
        p1 = _llm_json([
            {"role": "system", "content": "Academic R&D synthesizer. Formulate a rigorous Thesis Statement in problem_statement and synthesize thesis-relevant sources in literature_review. Write a 180-240 word abstract in which EVERY sentence ends with at least one [n] citation from the available sources; never write an uncited sentence. Cite [n] at the end of EVERY sentence of problem_statement, literature_review, and benefits. Use as many of the provided sources as the evidence supports; do not leave a relevant source uncited. Return ONLY valid JSON with keys: \"title\", \"abstract\" (180-240 words), \"keywords\" (list of 5-6 terms), \"problem_statement\", \"literature_review\", \"objectives\" (list of 4-5 measurable objectives), \"benefits\" (list of 3 concise benefit statements, each ending with [n])."},
            {"role": "user", "content": base_context},
        ], max_tokens=4096)
        if isinstance(p1, dict):
            combined.update(p1)
    except Exception as ex:
        log.error("R&D Pass 1 failed: %s", ex)

    try:
        p2 = _llm_json([
            {"role": "system", "content": "Academic R&D synthesizer. Detail conceptual architecture, technical specs, implementation process, setup, and analytical results from the provided sources. Cite [n] at the end of EVERY sentence and use as many provided sources as the evidence supports. Return ONLY valid JSON with keys: \"system_architecture\", \"architecture_nodes\" (list of 4-5 names), \"technical_specifications\", \"implementation_process\", \"experimental_setup\", \"data_analysis_results\"."},
            {"role": "user", "content": base_context + f"\nHeuristic NSIS: {evaluation['nsis']:.4f}"},
        ], max_tokens=4096)
        if isinstance(p2, dict):
            combined.update(p2)
    except Exception as ex:
        log.error("R&D Pass 2 failed: %s", ex)

    try:
        pd = _llm_json([
            {"role": "system", "content": "Write the cross-domain Discussion of a thesis-testing paper organised by scientific domain and argument, weighing supporting, qualifying, and contradicting evidence, ending with a verdict. Cite [n] at the end of EVERY sentence and use as many provided sources as the evidence supports. Return ONLY valid JSON: {\"discussion\": \"...\"}."},
            {"role": "user", "content": f"Thesis: {pattern.get('title')}\nCore claim: {pattern.get('statement')}\n\n{dialectical_digest[:24000]}\n\n{discussion_text[:24000]}"},
        ], max_tokens=8192)
        if isinstance(pd, dict) and pd.get("discussion"):
            combined["discussion"] = pd["discussion"]
    except Exception as ex:
        log.error("R&D Pass 2b failed: %s", ex)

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
    return combined


_CITATION_GROUP = re.compile(r"\[\s*(\d{1,3}(?:\s*[,;\u2013-]\s*\d{1,3})+)\s*\]")


def split_citation_groups(value: Any) -> Any:
    """Turn [8, 9, 10] and [8-10] into [8][9][10] so filtering and renumbering see every number."""
    if isinstance(value, str):
        def expand(match: re.Match) -> str:
            numbers: list[int] = []
            for part in re.split(r"[,;]", match.group(1)):
                ends = [int(x) for x in re.findall(r"\d+", part)]
                numbers.extend(range(min(ends), max(ends) + 1))
            return "".join(f"[{n}]" for n in numbers)
        return _CITATION_GROUP.sub(expand, value)
    if isinstance(value, list):
        return [split_citation_groups(item) for item in value]
    if isinstance(value, dict):
        return {key: split_citation_groups(item) for key, item in value.items()}
    return value


def advance_pattern_rd_stage(pattern_id: int, *, target_stage: int | None = None, force: bool = False, use_llm: bool = True) -> dict[str, Any]:
    ensure_pattern_store()
    pattern = get_pattern(int(pattern_id))
    if pattern is None:
        raise ValueError(f"Pattern {pattern_id} not found.")
    existing_rd = {} if force else _parse_rd_json(pattern.get("rd_indicators_json"))
    report_synthesis_version = 20

    if int(existing_rd.get("_report_synthesis_version") or 0) < report_synthesis_version:
        existing_rd = {}
    status_before = evaluate_rd_indicators(pattern, existing_rd)
    if status_before["completed_indicators"] >= TOTAL_INDICATORS and not force:
        return {
            "ok": True, "pattern_id": int(pattern_id), "advanced": False, "completed_count": status_before["completed_indicators"],
            "total_count": status_before["total_indicators"], "progress_pct": status_before["progress_pct"],
            "current_stage": status_before["current_stage"], "indicators": status_before, "rd_data": existing_rd,
        }
    max_stage = max(1, min(5, int(target_stage) if target_stage is not None else status_before["current_stage"]))
    fields = _load_fields(str(pattern.get("fields_involved") or "[]"))
    field_pretty = ", ".join(f.replace("-", " ").title() for f in fields) or "Interdisciplinary"
    source_records, bibliography, evidence_excerpts = _gather_comprehensive_sources(pattern, fields, max_docs=_rd_source_limit())
    evidence_text = "\n\n".join(f"[{sr['num']}] {sr['title']}: {sr['excerpt']}" for sr in source_records) or "(no evidence)"
    graph = get_pattern_graph(int(pattern_id))
    n_rel = len(graph.get("relations") or [])
    n_ent = len({(r.get("source_name"), r.get("source_type")) for r in graph.get("relations") or []} | {(r.get("target_name"), r.get("target_type")) for r in graph.get("relations") or []})
    evaluation = evaluate_pattern_matrix(pattern, graph={"entities": n_ent, "relations": n_rel})
    llm_cache = existing_rd.get("_llm_synthesis") if isinstance(existing_rd.get("_llm_synthesis"), dict) else {}
    if use_llm and not llm_cache:
        llm_cache = _synthesize_llm_all_stages(pattern, field_pretty, evidence_text, evaluation, source_records=source_records)
        if llm_cache:
            existing_rd["_llm_synthesis"] = llm_cache
    if llm_cache:
        llm_cache = existing_rd["_llm_synthesis"] = split_citation_groups(llm_cache)
    if source_records:
        existing_rd["_comprehensive_sources"] = {"bibliography": bibliography, "evidence_excerpts": evidence_excerpts, "source_records": source_records}
    for st_num in range(1, max_stage + 1):
        st_key = RD_STAGES[st_num - 1]["key"]
        if all(_is_indicator_done(st_key, str(ind["key"]), existing_rd) for ind in RD_STAGES[st_num - 1]["indicators"]) and not force:
            continue
        existing_rd[st_key] = _build_stage_data(
            st_num, pattern, existing_rd, fields=fields, field_pretty=field_pretty,
            evidence_excerpts=evidence_excerpts, evaluation=evaluation, bibliography=bibliography, llm_sections=llm_cache,
        )
    existing_rd["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if llm_cache or not use_llm:
        existing_rd["_report_synthesis_version"] = report_synthesis_version
    status_after = evaluate_rd_indicators(pattern, existing_rd)
    with _store_connect() as conn:
        conn.execute("UPDATE patterns SET rd_indicators_json = ?, rd_progress_pct = ? WHERE id = ?", (json.dumps(existing_rd, ensure_ascii=False), float(status_after["progress_pct"]), int(pattern_id)))
        if source_records:
            conn.execute("DELETE FROM pattern_evidence WHERE pattern_id = ?", (int(pattern_id),))
            for sr in source_records:
                conn.execute(
                    "INSERT INTO pattern_evidence (pattern_id, document_id, document_title, field_slug, chunk_text, source_url) VALUES (?, ?, ?, ?, ?, ?)",
                    (int(pattern_id), int(sr.get("document_id") or 0) or None, str(sr.get("title") or "")[:300], str(sr.get("field") or "")[:120], str(sr.get("excerpt") or "")[:1500], ""),
                )
        conn.commit()
    return {
        "ok": True, "pattern_id": int(pattern_id), "advanced": True, "completed_count": status_after["completed_indicators"],
        "total_count": status_after["total_indicators"], "progress_pct": status_after["progress_pct"],
        "current_stage": status_after["current_stage"], "indicators": status_after, "rd_data": existing_rd,
    }


def _derive_economic_analytics(pattern: dict[str, Any], fields: list[str], evaluation: dict[str, Any]) -> dict[str, Any]:
    nsis = float(evaluation.get("nsis") or 0.5)
    sd, x_levels = evaluation.get("sd_percent") or {}, evaluation.get("x_levels") or {}
    knowledge_x, sci_x = float(x_levels.get("Knowledge", 5.0)), float(x_levels.get("Scientific", 5.0))
    risk_sd, agency_sd, societal_sd = float(sd.get("Risk", 12.0)), float(sd.get("Human Agency", 12.0)), float(sd.get("Societal", 12.0))

    supp_yield_pct = round(min(96.0, max(24.0, (knowledge_x * 4.2 + sci_x * 3.8 + (100.0 - risk_sd) * 0.35))), 1)
    res_eff_base = round(44.0 + max(0.0, (10.0 - sci_x) * 1.6), 1)
    res_eff_target = round(min(96.5, res_eff_base + supp_yield_pct * 0.44), 1)
    bcr_mult = round(min(7.8, max(2.2, 1.25 + nsis * 4.6)), 2)
    risk_base_val, risk_target_val = max(32.0, round(risk_sd * 2.2, 1)), max(6.5, round(risk_sd * 0.65, 1))
    gini_target_num = max(0.20, round(0.48 - (agency_sd + societal_sd) * 0.005, 2))
    gini_delta_pct = round((0.48 - gini_target_num) / 0.48 * 100.0, 1)

    metrics = [
        {"metric": "Projected Supplementary Research Value Yield", "baseline": "Base Model (1.0x)", "target": f"Coupled Study (+{supp_yield_pct}%)", "delta": f"+{supp_yield_pct}% Value Lift", "significance": "Not tested", "impact": "Potential acceleration of discovery translation; requires validation with measured data."},
        {"metric": "Systemic Capital & Resource Efficiency", "baseline": f"{res_eff_base}% utilization", "target": f"{res_eff_target}% utilization", "delta": f"+{round(res_eff_target - res_eff_base, 1)}% efficiency", "significance": "Not tested", "impact": "Potential reduction in duplicated work; requires operational measurement."},
        {"metric": "Cost-to-Benefit Ratio (BCR)", "baseline": "1.15 : 1", "target": f"{bcr_mult:.2f} : 1", "delta": f"{bcr_mult:.1f}x Multiplier", "significance": "Not tested", "impact": "Illustrative cost-to-benefit scenario; requires actual cost and outcome data."},
        {"metric": "Systemic Downside Risk & Volatility Exposure", "baseline": f"{risk_base_val:.1f}% variance", "target": f"{risk_target_val:.1f}% variance", "delta": f"-{round(risk_base_val - risk_target_val, 1)}% Risk Reduction", "significance": "Not tested", "impact": "Potential risk-reduction scenario; requires a defined risk model and observed outcomes."},
        {"metric": "Societal Equitable Access & Adoption Index", "baseline": "0.48 (Fragmented)", "target": f"{gini_target_num:.2f} (Equitable)", "delta": f"+{gini_delta_pct}% scenario difference", "significance": "Not tested", "impact": "Illustrative access scenario; requires representative distributional data."},
    ]
    growth_rate = 1.0 + (supp_yield_pct / 100.0) * 0.42
    return {
        "metrics": metrics, "supp_yield_pct": supp_yield_pct,
        "trajectory": {
            "labels": ["Year 0 (Baseline)", "Year 1 (Pilot)", "Year 2 (Field Adoption)", "Year 3 (Scaled R&D)", "Year 5 (Maturity)"],
            "status_quo": [100.0, 103.5, 106.8, 110.2, 115.0],
            "sentinari_rd": [100.0, round(100.0 * (1.0 + 0.18 * growth_rate), 1), round(100.0 * (1.0 + 0.44 * growth_rate), 1), round(100.0 * (1.0 + 0.88 * growth_rate), 1), round(100.0 * (1.0 + 1.62 * growth_rate), 1)],
            "status": "illustrative formula scenario; not observed data or a forecast",
        },
    }


def _renumber_report_citations(report: dict[str, Any]) -> dict[str, Any]:
    """Sort the cited bibliography alphabetically per APA 7th Edition and re-index [n] citations."""
    import copy
    out = copy.deepcopy(report)
    bib = list(out.get("bibliography") or [])
    if not bib:
        return out
    old_nums = [int(b.get("_citation_num") or i) for i, b in enumerate(bib, start=1)]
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


def _sync_pattern_evidence(pattern_id: int, bibliography: list[dict[str, Any]], fields: list[str]) -> None:
    """Store the report's cited sources in pattern_evidence so the New Patterns UI shows them."""
    try:
        seen: set[str] = set()
        rows: list[tuple[Any, ...]] = []
        field_slug = str(fields[0] if fields else "").strip()[:120]
        for b in bibliography or []:
            if not isinstance(b, dict):
                continue
            title = str(b.get("title") or "").strip()
            if not title:
                continue
            key = _normalize_doc_title(title)
            if key in seen:
                continue
            seen.add(key)
            did = int(str(b.get("document_id") or 0) or 0) or None
            rows.append((
                int(pattern_id), did, title[:300], field_slug,
                str(b.get("role") or "R&D paper citation")[:200],
                str(b.get("source_url") or "")[:500],
            ))
        if not rows:
            return
        with _store_connect() as conn:
            conn.execute("DELETE FROM pattern_evidence WHERE pattern_id = ?", (int(pattern_id),))
            conn.executemany(
                "INSERT INTO pattern_evidence (pattern_id, document_id, document_title, field_slug, chunk_text, source_url) VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
            conn.commit()
    except Exception:
        pass


def generate_rd_report(pattern_id: int, *, force: bool = False, use_llm: bool = True) -> dict[str, Any]:
    adv = advance_pattern_rd_stage(int(pattern_id), target_stage=5, force=force, use_llm=use_llm)
    rd_data, indicators_eval = adv["rd_data"], adv["indicators"]
    pattern = get_pattern(int(pattern_id))
    if pattern is None:
        raise ValueError(f"Pattern {pattern_id} not found.")
    fields = _load_fields(str(pattern.get("fields_involved") or "[]"))
    graph = get_pattern_graph(int(pattern_id))
    n_rel = len(graph.get("relations") or [])
    n_ent = len({(r.get("source_name"), r.get("source_type")) for r in graph.get("relations") or []} | {(r.get("target_name"), r.get("target_type")) for r in graph.get("relations") or []})
    evaluation = evaluate_pattern_matrix(pattern, graph={"entities": n_ent, "relations": n_rel})

    fm, intro, meth = rd_data.get("front_matter") or {}, rd_data.get("introduction_framework") or {}, rd_data.get("methodology_design") or {}
    test_ev, back = rd_data.get("testing_evaluation") or {}, dict(rd_data.get("back_matter") or {})
    comp_saved = rd_data.get("_comprehensive_sources") if isinstance(rd_data.get("_comprehensive_sources"), dict) else {}
    bibliography = list(comp_saved.get("bibliography") or back.get("references") or [])
    if not bibliography or any(not isinstance(it, dict) or not it.get("apa_html") for it in bibliography):
        _, bibliography, _ = _gather_comprehensive_sources(pattern, fields, max_docs=_rd_source_limit())

    relevant_nums = _limit_source_nums(_relevant_source_nums(_source_evaluations(intro)), len(bibliography))
    supporting_nums = _limit_source_nums(_supporting_source_nums(_source_evaluations(intro)), len(bibliography))
    src_by_doc = {str(it.get("document_id") or ""): idx for idx, it in enumerate(bibliography, start=1) if str(it.get("document_id") or "")}
    evidence_excerpts = []
    for item in (pattern.get("evidence") or []):
        if not str((item or {}).get("chunk_text") or "").strip():
            continue
        doc_id = str(item.get("document_id") or "")
        snum = src_by_doc.get(doc_id)
        if snum is not None:
            evidence_excerpts.append({
                "document_id": doc_id,
                "source_title": str(item.get("source_title") or item.get("title") or ""),
                "field": str(item.get("field_slug") or ""),
                "chunk_text": _source_audit_cited_text(str(item.get("chunk_text") or ""), snum),
            })

    bibliography = _relevant_bibliography(bibliography, _source_evaluations(intro), str(test_ev.get("discussion") or ""))
    relevant_nums &= _bibliography_citation_nums(bibliography)
    supporting_nums &= _bibliography_citation_nums(bibliography)
    rel_doc_ids = {str(it.get("document_id") or "") for it in bibliography if str(it.get("document_id") or "")}
    evidence_excerpts = [it for it in evidence_excerpts if str(it.get("document_id") or "") in rel_doc_ids]
    back["references"] = bibliography
    rec_val = str(back.get("recommended_solutions") or "").strip()
    back["recommended_solutions"] = _evidence_scoped_prose(rec_val, relevant_nums, _evidence_gap_fallback("recommendation", relevant_nums)) if rec_val else _evidence_gap_fallback("recommendation", relevant_nums)

    raw_benefits = (rd_data.get("_llm_synthesis") or {}).get("benefits") or re.split(r"\n+|\d+\.\s", str(pattern.get("benefits") or ""))
    if isinstance(raw_benefits, str):
        raw_benefits = [raw_benefits]
    documented = [
        cb for line in raw_benefits
        if len(str(line).strip().lstrip("-\u2022 ")) > 20
        and (cb := _evidence_scoped_prose(str(line).strip().lstrip("-\u2022 ")[:400], relevant_nums, ""))
    ]
    recorded_thesis = str(intro.get("hypothesis_formulation") or pattern.get("statement") or pattern.get("title") or "").strip()
    report_out = {
        "paper_title": str(fm.get("title") or f"Preliminary Review of {pattern.get('title')}"),
        "pattern_id": int(pattern_id), "pattern_title": str(pattern.get("title") or ""), "pattern_statement": recorded_thesis,
        "abstract": _evidence_scoped_prose(str(fm.get("abstract") or ""), relevant_nums, _narrative_gap_fallback("abstract", relevant_nums)),
        "keywords": list(fm.get("keywords") or []), "front_matter": fm, "introduction_framework": intro,
        "methodology_design": meth, "testing_evaluation": test_ev, "back_matter": back,
        "recommended_solutions": str(back.get("recommended_solutions") or RECOMMENDED_SOLUTIONS_FALLBACK),
        "economic_analytics": _derive_economic_analytics(pattern, fields, evaluation), "indicators": indicators_eval,
        "hypothesis_formulation": recorded_thesis,
        "mathematical_proof_or_formalism": "No problem-specific proof or formalism is generated or verified by the assessment matrix.",
        "computed_formalism": "The following calculations are rubric outputs only; they are not a formalization or proof of the research claim.",
        "literature_review": {"historical_context": str(intro.get("literature_review") or ""), "inline_citations": []},
        "documented_benefits": documented[:6], "bibliography": bibliography, "evidence_excerpts": evidence_excerpts,
        "matrix_scores": {d: round(evaluation["sd_percent"][d], 1) for d in DIMENSIONS}, "matrix_evaluation": evaluation,
        "_meta": {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "report_version": 21,
            "pattern_status": str(pattern.get("status") or "candidate"), "fields": fields,
            "llm_assisted": bool(rd_data.get("_llm_synthesis")),
            "engine": "app/assessment_math.py — generated report sections and heuristic assessment matrix; not an independent validation engine",
        },
    }
    final_report = _renumber_report_citations(report_out)
    try:
        bibliography = final_report.get("bibliography") or []
        body_text = render_rd_report_html(final_report, is_admin=False, include_stamp=False)
        stamp = evaluate_and_stamp_publication(
            artifact_id=str(pattern_id),
            artifact_type="RD_PAPER",
            title=str(final_report.get("paper_title") or ""),
            body_text=body_text,
            citation_count=len(bibliography),
            domain="GLOBAL",
        )
        final_report.setdefault("_meta", {})["victus_stamp"] = stamp
    except Exception:
        raise
    return final_report


def get_or_generate_rd_report(pattern_id: int, force: bool = False, use_llm: bool = True) -> dict[str, Any]:
    ensure_pattern_store()
    if not force:
        with _store_connect() as conn:
            rows = conn.execute("SELECT note FROM future_requests WHERE kind = 'rd_paper' AND pattern_id = ? AND LENGTH(COALESCE(note, '')) > 100 ORDER BY id DESC LIMIT 3", (int(pattern_id),)).fetchall()
        for row in rows:
            try:
                cached = json.loads(str(row["note"] or ""))
                if isinstance(cached, dict) and int((cached.get("_meta") or {}).get("report_version") or 0) >= 21 and cached.get("front_matter") and cached.get("back_matter"):
                    return cached
            except Exception:
                pass
    report = generate_rd_report(int(pattern_id), force=force, use_llm=use_llm)
    with _store_connect() as conn:
        conn.execute(
            "INSERT INTO future_requests (kind, pattern_id, topic, fields, note, status, updated_at) VALUES ('rd_paper', ?, ?, ?, ?, 'generated', datetime('now'))",
            (int(pattern_id), str(report.get("paper_title") or "")[:300], json.dumps(report.get("_meta", {}).get("fields") or []), json.dumps(report, ensure_ascii=False)),
        )
        conn.commit()
    return report


def _format_prose_with_inline_citations(text: str, max_cite: int | set[int]) -> str:
    raw = str(text or "")
    math_blocks: list[str] = []
    def _save_math(m: re.Match[str]) -> str:
        idx = len(math_blocks)
        math_blocks.append(m.group(0))
        return f"__MATH_BLOCK_{idx}__"
    raw = re.sub(r"(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$(?:\\\$|[^\$\n])+\$)", _save_math, raw)
    escaped = _html.escape(raw)
    allowed = set(range(1, max_cite + 1)) if isinstance(max_cite, int) else max_cite
    if allowed:
        escaped = re.sub(r"\[(\d+)\]", lambda m: f'<a href="#bib-item-{int(m.group(1))}" class="inline-cite">[{int(m.group(1))}]</a>' if int(m.group(1)) in allowed else m.group(0), escaped)
    for idx, mb in enumerate(math_blocks):
        escaped = escaped.replace(f"__MATH_BLOCK_{idx}__", mb)
    return escaped


def _format_recommended_solutions_html(text: str, max_cite: int | set[int]) -> str:
    raw = str(text or "").strip() or RECOMMENDED_SOLUTIONS_FALLBACK
    items = [line.strip() for line in raw.split("\n") if line.strip()] if "\n" in raw else (
        [p.strip() for p in re.split(r"\d+\.\s", raw) if p.strip()] if re.search(r"\d+\.\s", raw) else [raw]
    )
    parts = []
    for idx, item in enumerate(items, start=1):
        clean = re.sub(r"^\d+[\.\)]\s*", "", item).strip()
        parts.append(f"<div class='rec-item' style='display:flex;gap:10px;margin-bottom:10px;font-size:13px;line-height:1.65;'><span style='font-weight:700;min-width:20px;'>{idx}.</span><div style='flex:1;'>{_format_prose_with_inline_citations(clean, max_cite)}</div></div>")
    return "".join(parts)


def _format_apa_ref_html(ref: str, source_url: str = "") -> str:
    escaped = _html.escape(str(ref or ""))
    escaped = re.sub(r"\s*/api/skill-review/documents/\d+/download", "", escaped)
    escaped = re.sub(r"Sentinel (?:Engineering|War|Scientific) Corpus\.?\s*", "", escaped)
    ext_url_re = re.compile(r"https?://[^\s<]+")
    if ext_url_re.search(escaped):
        return ext_url_re.sub(lambda m: f"<a href='{m.group(0)}' target='_blank' rel='noopener'>{m.group(0)}</a>", escaped)
    if source_url and re.match(r"^https?://", source_url, re.IGNORECASE):
        s_esc = _html.escape(source_url)
        return f"{escaped} <a href='{s_esc}' target='_blank' rel='noopener'>{s_esc}</a>"
    return escaped


def generate_appendices_zip_bytes(report: dict[str, Any]) -> bytes:
    import io, zipfile
    pid = report.get("pattern_id") or "unassigned"
    title = str(report.get("paper_title") or "Technical Appendices")
    ev, econ = report.get("matrix_evaluation") or {}, report.get("economic_analytics") or {}
    intro, test_ev = report.get("introduction_framework") or {}, report.get("testing_evaluation") or {}
    bib = _relevant_bibliography(report.get("bibliography") or [], _source_evaluations(intro), str(test_ev.get("discussion") or ""))
    cited_nums = _bibliography_citation_nums(bib)
    excerpts = [it for it in (report.get("evidence_excerpts") or []) if _cited_source_nums(str(it.get("chunk_text") or "")) & cited_nums]

    app_a = f"% Generic Assessment Rubric Equations\n% Pattern ID: {pid} - {title}\n\\section*{{Appendix A: Rubric Equations}}\n$G_i(x) = A_i \\exp(-(x-\\mu_i)^2 / (2\\sigma_i^2))$, $\\text{{NSIS}} = \\sum W_j S_j(x_j)$.\n"
    app_b = json.dumps({"pattern_id": pid, "pattern_title": title, "nsis": ev.get("nsis"), "x_levels": ev.get("x_levels"), "s_scores": ev.get("s_scores"), "sd_percent": ev.get("sd_percent")}, indent=2)
    app_c = "\n\n".join([f"RECORDED SOURCE EXCERPTS - Pattern ID: {pid}", *[f"[CHUNK #{i}] {ex.get('chunk_text', '')}" for i, ex in enumerate(excerpts, start=1)]])
    app_d = json.dumps(econ, indent=2)
    bib_txt = "\n".join(str(b.get("full_reference", "")) for b in bib)
    files = {
        "APPENDIX_A_ASSESSMENT_RUBRIC_EQUATIONS.tex": app_a.encode("utf-8"),
        "APPENDIX_B_INSTANTIATED_PARAMETERS.json": app_b.encode("utf-8"),
        "APPENDIX_C_RECORDED_EVIDENCE_EXCERPTS.txt": app_c.encode("utf-8"),
        "APPENDIX_D_ILLUSTRATIVE_SCENARIOS.json": app_d.encode("utf-8"),
        "BIBLIOGRAPHY_APA7_WORKS_CITED.txt": bib_txt.encode("utf-8"),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for fname, data in files.items():
            z.writestr(fname, data)
    return buf.getvalue()

def render_rd_report_html(report: dict[str, Any], is_admin: bool = False, include_stamp: bool = True) -> str:
    """Render the unified 10-Section (15-Indicator) R&D Validation Paper."""
    e = _html.escape
    fm, intro, meth = report.get("front_matter") or {}, report.get("introduction_framework") or {}, report.get("methodology_design") or {}
    test_ev, back, ind_info = report.get("testing_evaluation") or {}, report.get("back_matter") or {}, report.get("indicators") or {}
    lit = report.get("literature_review") or {}
    source_evals = _source_evaluations(intro)
    bib = _relevant_bibliography(report.get("bibliography") or back.get("references") or [], source_evals, str(test_ev.get("discussion") or ""))
    bib_cites = _bibliography_citation_nums(bib)
    relevant_nums = _relevant_source_nums(source_evals) & bib_cites
    supporting_nums = _supporting_source_nums(source_evals) & bib_cites
    meta, ev = report.get("_meta") or {}, report.get("matrix_evaluation") or {}
    sd: dict[str, float] = report.get("matrix_scores") or {}
    stamp_footer = ""
    if include_stamp:
        stamp = (report.get("_meta") or {}).get("victus_stamp")
        if isinstance(stamp, dict) and stamp.get("stamp_banner"):
            stamp_footer = f"<footer class='victus-stamp' style='margin-top:24px;padding:12px;border-top:1px solid #e2e8f0;font-size:12px;color:#0f172a;'>{stamp['stamp_banner']}</footer>"
    pid = int(report.get("pattern_id") or 0)
    keywords = report.get("keywords") or fm.get("keywords") or []
    kw_pills = "".join(f"<span class='kw-pill'>{e(str(k))}</span>" for k in keywords)

    stage_boxes = "".join(
        f"<div class='stage-box{' done' if s.get('done') else ''}'><b>{e(str(s.get('name') or ''))}</b>"
        f"<span>{int(s.get('completed') or 0)}/{int(s.get('total') or 3)} indicators ({float(s.get('percent') or 0):.0f}%)</span></div>"
        for s in (ind_info.get("stages") or [])
    )

    s_scores_dict = ev.get("s_scores") or {}
    bands = {d: am._level_band(float(s_scores_dict.get(d, 0.0)) * 100.0) for d in DIMENSIONS}
    nsis = float(ev.get("nsis") or 0.0)
    overall_band = am._level_band(nsis * 100.0)
    overall_band_class = "overall-high" if "Level 3" in overall_band else ("overall-med" if "Level 2" in overall_band else "overall-low")
    band_class = lambda lbl: "band-3" if "Level 3" in lbl else ("band-2" if "Level 2" in lbl else "band-1")

    documented_benefits = report.get("documented_benefits") or []
    benefit_cards = []
    for idx, b_text in enumerate(documented_benefits, start=1):
        val_t = _evidence_scoped_prose(re.sub(r"^\d+[\.\)]\s*", "", str(b_text)).strip(), relevant_nums, _narrative_gap_fallback("benefits", relevant_nums))
        benefit_cards.append(f"<div class='benefit-card'><span class='benefit-num'>{idx}.</span><div class='benefit-body'>{_format_prose_with_inline_citations(val_t, bib_cites)}</div></div>")
    benefits_cards_html = "".join(benefit_cards) or "<div class='benefit-card'><span class='benefit-num'>1.</span><div class='benefit-body'>No source-cited benefits can be presented; recorded potential benefits remain unverified.</div></div>"

    param_guide_html = """<div class="param-guide-card"><div class="param-guide-header"><span class="guide-icon">&#128218;</span><div><div class="guide-title">Academic Mathematical Parameter Guide &amp; Variable Definitions</div><div class="guide-subtitle">Plain-language reference explaining each abbreviation in the Sentinari Assessment Matrix.</div></div></div><div class="param-grid"><div class="param-card"><span class="param-badge badge-blue">x<sub>i</sub> &bull; Operational Evidence Level</span><p class="param-desc">Measures empirical evidence depth, knowledge graph mass, and source breadth on a 0 to 10 scale.</p></div><div class="param-card"><span class="param-badge badge-indigo">&mu;<sub>i</sub> &bull; Equilibrium Sweet Spot</span><p class="param-desc">Target mean center where dimension sustainability reaches optimal equilibrium.</p></div><div class="param-card"><span class="param-badge badge-purple">&sigma;<sub>i</sub> &bull; Sensitivity Bandwidth</span><p class="param-desc">Tolerance bandwidth governing drop-off around the equilibrium sweet spot.</p></div><div class="param-card"><span class="param-badge badge-emerald">A<sub>i</sub> &bull; Peak Capacity Ceiling</span><p class="param-desc">Theoretical maximum capacity amplitude achievable for this dimension.</p></div><div class="param-card"><span class="param-badge badge-amber">S<sub>i</sub>(x) &bull; Sustainability Capacity</span><p class="param-desc">Standardized 0% to 100% score G<sub>i</sub>(x)/A<sub>i</sub> at the measured operational level.</p></div><div class="param-card"><span class="param-badge badge-cyan">W<sub>i</sub> &bull; Dimensional Policy Weight</span><p class="param-desc">Governance weight assigned to each dimension (all 7 sum strictly to 1.0).</p></div><div class="param-card"><span class="param-badge badge-teal">SD<sub>i</sub>(%) &bull; Normalized Share</span><p class="param-desc">Proportional share of total Net Sustainable Impact across all 7 dimensions.</p></div><div class="param-card"><span class="param-badge badge-rose">NSIS &bull; Net Sustainable Impact</span><p class="param-desc">Unified composite index (&sum; W<sub>j</sub> &middot; S<sub>j</sub>(x)) ranging 0.0 to 1.0.</p></div></div><div class="band-legend-strip"><span class="band-chip chip-level-1"><b>Level 1 (Low):</b> 1&ndash;15%</span><span class="band-chip chip-level-2"><b>Level 2 (Medium):</b> 16&ndash;50%</span><span class="band-chip chip-level-3"><b>Level 3 (High):</b> 51&ndash;100%</span></div></div>"""

    rubric_rows = []
    for d in DIMENSIONS:
        r_info = am.ASSESSMENT_MATRIX_RUBRIC.get(d, {})
        x_val, s_val, w_val, sd_val = float((ev.get("x_levels") or {}).get(d, 0.0)), float(s_scores_dict.get(d, 0.0)), float(am.WEIGHTS.get(d, 0.0)), float(sd.get(d, 0.0))
        ab = bands.get(d, "Low Impact (Level 1)")
        l_cls, m_cls, h_cls = ("rubric-active-low" if ab == "Low Impact (Level 1)" else ""), ("rubric-active-med" if ab == "Medium Impact (Level 2)" else ""), ("rubric-active-high" if ab == "High Impact (Level 3)" else "")
        l_tag = "<div class='active-badge-tag active-tag-low'>&#9679; Active Level 1</div>" if l_cls else ""
        m_tag = "<div class='active-badge-tag active-tag-med'>&#10003; Active Level 2</div>" if m_cls else ""
        h_tag = "<div class='active-badge-tag active-tag-high'>&#10003; Active Level 3</div>" if h_cls else ""
        rubric_rows.append(f"<tr><td><div class='rubric-dim-head'>{e(r_info.get('title', d))}</div><div class='rubric-dim-scores'><b>x<sub>i</sub>:</b> {x_val:.2f}<br><b>S<sub>i</sub>(x):</b> {s_val*100:.1f}%<br><b>W<sub>i</sub>:</b> {w_val:.2f} &middot; <b>SD<sub>i</sub>:</b> {sd_val:.1f}%</div><span class='band {band_class(ab)}'>{e(ab)}</span></td><td class='{l_cls}'>{l_tag}{e(r_info.get('low', ''))}</td><td class='{m_cls}'>{m_tag}{e(r_info.get('med', ''))}</td><td class='{h_cls}'>{h_tag}{e(r_info.get('high', ''))}</td><td style='font-size:11px;color:#475569;'>{e(r_info.get('indicators', ''))}</td></tr>")

    measured_items = [
        f"<div class='measured-item'><div class='measured-item-head'><span>{e(d)}</span><span style='color:#0284c7;font-family:Consolas,monospace;'>x<sub>i</sub> = {float((ev.get('x_levels') or {}).get(d, 0.0)):.2f}</span></div>"
        f"<div style='font-size:11px;color:#64748b;'>{' &middot; '.join(f'{e(k.replace("_", " ").title())}: <b>{v:.2f}</b>' for k, v in ((ev.get('measured') or {}).get(d, {}) or {}).get('contributions', {}).items())}</div></div>"
        for d in DIMENSIONS
    ]
    measured_html = f"<div class='measured-card'><div class='measured-card-title'>Empirical Operational Level Contributions</div><div class='measured-grid'>{''.join(measured_items)}</div></div>"

    # Preserve recorded thesis cleanly without stripping it when supporting_nums is empty
    recorded_thesis = str(report.get("hypothesis_formulation") or report.get("pattern_statement") or intro.get("hypothesis_formulation") or "").strip()
    hyp_html = _format_prose_with_inline_citations(recorded_thesis, bib_cites)
    problem_html = _format_prose_with_inline_citations(str(intro.get("problem_statement") or recorded_thesis), bib_cites)
    lit_html = _format_prose_with_inline_citations(_evidence_scoped_prose(str(intro.get("literature_review") or lit.get("historical_context") or ""), relevant_nums, _narrative_gap_fallback("literature review", relevant_nums)), bib_cites)
    objectives = intro.get("objectives") or []
    objectives_html = "".join(f"<li>{_format_prose_with_inline_citations(str(o), bib_cites)}</li>" for o in objectives) or "<li>None recorded.</li>"

    arch_html = _format_prose_with_inline_citations(_evidence_scoped_prose(str(meth.get("system_architecture") or ""), supporting_nums, _narrative_gap_fallback("system architecture", relevant_nums)), bib_cites)
    specs_html = _format_prose_with_inline_citations(_evidence_scoped_prose(str(meth.get("technical_specifications") or ""), supporting_nums, _narrative_gap_fallback("technical specifications", relevant_nums)), bib_cites)
    impl_raw = meth.get("implementation_process")
    impl_str = "\n\n".join(str(x) for x in impl_raw) if isinstance(impl_raw, list) else str(impl_raw or "")
    impl_html = f"<p class='body'>{_format_prose_with_inline_citations(_evidence_scoped_prose(impl_str, supporting_nums, _narrative_gap_fallback('implementation', relevant_nums)), bib_cites)}</p>"

    setup_html = _format_prose_with_inline_citations(_evidence_scoped_prose(str(test_ev.get("experimental_setup") or ""), supporting_nums, _narrative_gap_fallback("setup", relevant_nums)), bib_cites)
    results_html = _format_prose_with_inline_citations(_evidence_scoped_prose(str(test_ev.get("data_analysis_results") or ""), supporting_nums, _narrative_gap_fallback("results", relevant_nums)), bib_cites)
    disc_val = _evidence_scoped_prose(str(test_ev.get("discussion") or ""), relevant_nums, _discussion_gap_fallback(relevant_nums))
    disc_html = _format_prose_with_inline_citations(disc_val, bib_cites)
    tally = _discussion_stance_tally(source_evals, _cited_source_nums(disc_val) & bib_cites)
    if sum(tally.values()):

        disc_html += f"</p><p class='body' style='font-size:12px;color:#475569;border-top:1px solid #e2e8f0;padding-top:8px;'><b>Evidence weighed:</b> {tally['strengthen']} strengthen, {tally['qualify']} qualify, and {tally['challenge']} challenge the thesis."

    conc_raw = str(back.get("conclusion") or "").strip()
    viab_val = _evidence_scoped_prose(conc_raw, relevant_nums, _evidence_gap_fallback("conclusion", supporting_nums or relevant_nums))
    viab_html = "".join(f"<p class='body'>{_format_prose_with_inline_citations(p, bib_cites)}</p>" for p in viab_val.split("\n\n") if p.strip())
    future_html = _format_prose_with_inline_citations(_evidence_scoped_prose(str(back.get("future_scope") or ""), supporting_nums, _narrative_gap_fallback("future scope", relevant_nums)), bib_cites)

    rec_sol_raw = str(report.get("recommended_solutions") or back.get("recommended_solutions") or "").strip() or RECOMMENDED_SOLUTIONS_FALLBACK
    rec_sol_raw = _evidence_scoped_prose(rec_sol_raw, relevant_nums, _evidence_gap_fallback("recommendation", supporting_nums or relevant_nums))
    rec_sol_html = _format_recommended_solutions_html(rec_sol_raw, bib_cites)

    pestel_raw = str(back.get("pestel_analysis") or report.get("pestel_analysis") or "").strip()
    pestel_html = _pestel_html(pestel_raw, bib_cites)

    arch_nodes = [n for n in (_evidence_scoped_prose(str(x), supporting_nums, "").strip() for x in (meth.get("architecture_nodes") or [])) if n and "Uncited or unverified" not in n] or ["Proposed: define the question", "Review cited evidence", "Design reproducible validation", "Seek independent review"]
    arch_flow_html = "<span class='arch-arrow'>&rarr;</span>".join(f"<span class='arch-node'>{e(str(n))}</span>" for n in arch_nodes)

    bib_rows = "".join(
        f"<div class='bib-item' id='bib-item-{int(b.get('_citation_num') or idx)}'>"
        f"<p class='bib-ref'>{b.get('apa_html') or _format_apa_ref_html(str(b.get('full_reference') or ''), str(b.get('source_url') or ''))}</p>"
        f"</div>"
        for idx, b in enumerate(bib, start=1)
    ) or "<div class='bib-item'><p class='bib-ref'>No thesis-relevant sources were cited in this report.</p></div>"

    appendices_html = "".join(f"<li>{_format_prose_with_inline_citations(str(a), bib_cites)}</li>" for a in (back.get("appendices") or []))
    sd_rows = "".join(f"<div class='sdrow'><div class='sdhead'><span>{e(d)} <span class='band {band_class(bands.get(d, ''))}'>{e(bands.get(d, ''))}</span></span><span>x = {float((ev.get('x_levels') or {}).get(d, 0)):.2f} &middot; SD = {float(sd.get(d, 0)):.1f}%</span></div><div class='track'><div class='fill' style='width:{max(0.0, min(100.0, float(sd.get(d, 0)))):.0f}%'></div></div></div>" for d in DIMENSIONS)
    calc_rows = "".join(f"<tr><td><b>{e(d)}</b></td><td>{float((ev.get('x_levels') or {}).get(d, 0)):.2f}</td><td>{float((ev.get('dynamic_params') or {}).get(d, {}).get('mu', 0)):.2f}</td><td>{float((ev.get('dynamic_params') or {}).get(d, {}).get('sigma', 0)):.2f}</td><td>{float((ev.get('dynamic_params') or {}).get(d, {}).get('A', 0)):.2f}</td><td>{float((ev.get('s_scores') or {}).get(d, 0)):.3f}</td><td>{WEIGHTS.get(d, 0):.2f}</td><td>{float(sd.get(d, 0)):.1f}%</td><td class='{band_class(bands.get(d, ''))}'>{e(bands.get(d, ''))}</td></tr>" for d in DIMENSIONS)

    abstract_text = _evidence_scoped_prose(str(report.get("abstract") or fm.get("abstract") or ""), relevant_nums, _narrative_gap_fallback("abstract", relevant_nums))
    econ = report.get("economic_analytics") or _derive_economic_analytics({"title": report.get("pattern_title")}, list(meta.get("fields") or []), ev)
    econ_rows = "".join(f"<tr><td><b>{e(m.get('metric', ''))}</b></td><td>{e(m.get('baseline', ''))}</td><td>{e(m.get('target', ''))}</td><td style='color:#15803d;font-weight:700;'>{e(m.get('delta', ''))}</td><td><span class='ind-tag'>{e(m.get('significance', ''))}</span></td><td style='text-align:left;'>{e(m.get('impact', ''))}</td></tr>" for m in (econ.get("metrics") or []))
    curve_payload = json.dumps({"labels": ev.get("curve_x") or [], "curves": ev.get("curves") or {}, "envelope": ev.get("envelope") or [], "dimensions": list(DIMENSIONS), "x_levels": [float((ev.get("x_levels") or {}).get(d, 0)) for d in DIMENSIONS], "mu_levels": [float((ev.get("dynamic_params") or {}).get(d, {}).get("mu", 0)) for d in DIMENSIONS]}, ensure_ascii=False)

    hypothesis_stamp_html, automated_invariant_html = "", ""
    try:
        from .hypothesis_decision import render_automated_hypothesis_invariant_html, render_hypothesis_decision_stamp_html
        hypothesis_stamp_html = render_hypothesis_decision_stamp_html(report)
        automated_invariant_html = render_automated_hypothesis_invariant_html(report)
    except Exception:
        pass

    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(str(report.get('paper_title') or ''))}</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>
<style>{_PAPER_CSS}</style></head><body><div class="wrap">
  <section class="card"><div class="head"><div>
    <span class="badge">1. Front Matter &middot; Unified R&amp;D Validation Paper ({int(ind_info.get('completed_indicators') or 15)}/15 Indicators &middot; {float(ind_info.get('progress_pct') or 100):.0f}%)</span>
    <h1>{e(str(report.get('paper_title') or ''))}</h1>
    <div class="top-actions">
      <a class="top-btn primary" href="/api/patterns/{pid}/rd-paper.pdf" target="_blank">&#11015; Download PDF</a>
      <button class="top-btn" type="button" onclick="window.print()">&#128424; Print PDF</button>
      <a class="top-btn" href="/api/patterns/{pid}/appendices.zip">&#128230; Appendices (.zip)</a>
      <a class="top-btn" href="#hypothesisDecisionStamp">Hypothesis Status</a>
      <a class="top-btn" href="#bib-section">References ({len(bib)})</a>
      <a class="top-btn" href="/ui/patterns">&larr; Back to Discovery</a>
    </div></div><span class="pid">Pattern ID: {pid}</span></div>
    <div class="stage-strip">{stage_boxes}</div>
    <h4 class="subsec">1.1 Title &amp; Objective <span class="ind-tag">Indicator 1/15 &#10003;</span></h4><p class="body">{e(str(report.get('paper_title') or ''))}</p>
    <h4 class="subsec">1.2 Abstract ({len(abstract_text.split())} words) <span class="ind-tag">Indicator 2/15 &#10003;</span></h4><p class="abstract">{_format_prose_with_inline_citations(abstract_text, bib_cites)}</p>
    <h4 class="subsec">1.3 Keywords ({len(keywords)}) <span class="ind-tag">Indicator 3/15 &#10003;</span></h4><div class="kw-list">{kw_pills}</div>
  </section>
  <section class="card" id="section-2-benefits"><h3 class="sec">2. Benefits of Challenging In-Depth Analysis</h3><div class="benefits-grid">{benefits_cards_html}</div></section>
  <section class="card"><h3 class="sec">3. Introduction &amp; Theoretical Framework</h3>
    <h4 class="subsec">3.1 Recorded Claim &amp; Research Question <span class="ind-tag">Indicator 4/15 &#10003;</span></h4>
    <div class="hyp-box"><b>Recorded Thesis / Research Objective:</b> {hyp_html}</div><p class="body">{problem_html}</p>
    <h4 class="subsec">3.2 Background / Literature Review <span class="ind-tag">Indicator 5/15 &#10003;</span></h4><p class="body">{lit_html}</p>
    <h4 class="subsec">3.3 Proposed Measurable Objectives</h4><ul class="benefits">{objectives_html}</ul>
  </section>
  <section class="card"><h3 class="sec">4. Methodology &amp; System Design</h3>
    <h4 class="subsec">4.1 System Architecture <span class="ind-tag">Indicator 7/15 &#10003;</span></h4><div class="arch-flow">{arch_flow_html}</div><p class="body">{arch_html}</p>
    <h4 class="subsec">4.2 Technical Specifications <span class="ind-tag">Indicator 8/15 &#10003;</span></h4><p class="body">{specs_html}</p>
    <h4 class="subsec">4.3 Implementation / Validation Methodology <span class="ind-tag">Indicator 9/15 &#10003;</span></h4>{impl_html}
    <div class="katexbox" data-latex="{e(_canonical_latex())}"></div><div class="katexbox" data-latex="{e(_computed_formalism_latex(ev))}"></div>
  </section>
  <section class="card page-break" id="section-5-matrix"><h3 class="sec">5. Research Status &amp; Assessment Matrix</h3>
    <h4 class="subsec">5.1 Experimental Setup <span class="ind-tag">Indicator 10/15 &#10003;</span></h4><p class="body">{setup_html}</p>
    <h4 class="subsec">5.2 Data Analysis &amp; Matrix Results <span class="ind-tag">Indicator 11/15 &#10003;</span></h4><p class="body">{results_html}</p>
    {param_guide_html}
    <div style="margin:12px 0;"><span class="overall-impact-badge {overall_band_class}">Overall Study Impact: {e(overall_band)} (NSIS: {nsis:.4f})</span></div>
    <table class="rubric-table"><colgroup><col style="width:18%;"><col style="width:17%;"><col style="width:17%;"><col style="width:26%;"><col style="width:22%;"></colgroup><thead><tr><th>Dimension</th><th>Low (1&ndash;15%)</th><th>Medium (16&ndash;50%)</th><th>High (51&ndash;100%)</th><th>Indicators</th></tr></thead><tbody>{''.join(rubric_rows)}</tbody></table>
    <table class="calc"><thead><tr><th>Dimension</th><th>x_i</th><th>&mu;_i</th><th>&sigma;_i</th><th>A_i</th><th>S_i(x)</th><th>W_i</th><th>SD_i(%)</th><th>Band</th></tr></thead><tbody>{calc_rows}</tbody></table>
    {measured_html}
    <h4 class="subsec">5.2b Illustrative Rubric-Based Scenarios <span class="ind-tag">Not empirical results</span></h4>
    <table class="calc"><thead><tr><th>Illustrative Metric</th><th>Baseline</th><th>Target</th><th>Difference</th><th>Status</th><th>Interpretation</th></tr></thead><tbody>{econ_rows}</tbody></table>
    {automated_invariant_html}
    {hypothesis_stamp_html}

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

  <section class="card page-break" id="bib-section">
    <h3 class="sec">10. References ({len(bib)} cited source(s))</h3>
    {bib_rows}
    <div style="text-align:center;padding:16px 8px 4px;margin-top:16px;border-top:1px solid #e2e8f0;break-inside:avoid;">
      <div><b>Conceived, Researched &amp; Engineered by Dr. Pierre C. Wepener</b></div>
      <div style="font-size:12px;color:#64748b;">Inspirari Research Initiative &middot; AI-generated research draft &middot; Treat as informational until verified.</div>
    </div>
  </section>
</div>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js"></script>
<script>
window.addEventListener('DOMContentLoaded', () => {{
  const d = {curve_payload};
  const c = document.getElementById('bellCurveChart');
  if (c && window.Chart) {{
    const cols = ['#6366f1','#8b5cf6','#ec4899','#10b981','#f59e0b','#06b6d4','#ef4444'];
    const ds = d.dimensions.map((m, i) => ({{ label: m, data: d.curves[m] || [], borderColor: cols[i % cols.length], borderWidth: 1.5, pointRadius: 0 }}));
    ds.push({{ label: 'Net Envelope', data: d.envelope || [], borderColor: '#0f172a', borderWidth: 2.5, borderDash: [4, 4], pointRadius: 0 }});
    new Chart(c, {{ type: 'line', data: {{ labels: d.labels || [], datasets: ds }}, options: {{ responsive: true, plugins: {{ legend: {{ position: 'bottom' }} }} }} }});
  }}
  document.querySelectorAll('.katexbox[data-latex]').forEach(el => {{
    try {{ katex.render(el.getAttribute('data-latex'), el, {{ displayMode: true, throwOnError: false }}); }} catch (_) {{}}
  }});
}});
</script>
{stamp_footer}
</body></html>"""
    return replace_numeric_citation_links(html, bib)


def generate_visual_pdf_from_html(report: dict[str, Any]) -> bytes | None:
    import subprocess
    import tempfile
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(p):
            try:
                with tempfile.TemporaryDirectory() as tmpdir:
                    hf = os.path.join(tmpdir, "report.html")
                    pf = os.path.join(tmpdir, "output.pdf")
                    with open(hf, "w", encoding="utf-8") as f:
                        f.write(render_rd_report_html(report, is_admin=True))
                    res = subprocess.run([p, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pf}", f"file:///{hf.replace(os.sep, '/')}"], capture_output=True, timeout=40)
                    if res.returncode == 0 and os.path.exists(pf) and os.path.getsize(pf) > 1000:
                        with open(pf, "rb") as out_f:
                            return out_f.read()
            except Exception:
                pass
    return None

def _w(text: str, width: int = 92) -> list[str]:
    out: list[str] = []
    for raw in str(text or "").split("\n"):
        out.extend(textwrap.wrap(raw, width=width) or [""])
    return out


def rd_report_pdf_bytes(report: dict[str, Any]) -> bytes:
    visual_bytes = generate_visual_pdf_from_html(report)
    if visual_bytes:
        return visual_bytes
    lines = [str(report.get("paper_title") or "R&D Paper"), "=" * 72, *_w(str(report.get("abstract") or ""))]
    return build_pdf_bytes("\n".join(lines), title=str(report.get("paper_title") or "R&D Paper")[:110])
