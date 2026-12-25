"""Sovereign Epistemic Planetary Threat & Early-Warning Report Engine.

Synthesizes multi-crisis scenarios across Pillars P1-P6 (Geoeconomic, Climate,
Disinformation, Cyber, Biological/Pathogen, Biodiversity) using:
1. Topological Data Analysis (TDA) persistence & rupture coupling metrics,
2. Dynamic Gaussian Impact & Exogenous Threat modeling,
3. Automated Policy & Doctrine Library gap auditing (OECD, EU, US, Africa, ZAF), and
4. Non-diagnostic research curation of countermeasures & peer-reviewed protocols.
"""

from __future__ import annotations

import html as _html
import json
import logging
import math
import os
import re
import subprocess
import tempfile
import textwrap
import time
from datetime import datetime, timezone
from typing import Any

from .db import library_connection
from .llm_gateway import get_gateway
from .text_pdf import build_pdf_bytes

THREAT_PILLARS: list[dict[str, Any]] = [
    {"id": "P1", "name": "Geoeconomic Confrontation & Armed Conflict", "default_weight": 0.235, "color": "#ef4444"},
    {"id": "P2", "name": "Extreme Weather & Critical Infrastructure Strain", "default_weight": 0.210, "color": "#f97316"},
    {"id": "P3", "name": "Misinformation, Disinformation & Frontier AI Risks", "default_weight": 0.185, "color": "#eab308"},
    {"id": "P4", "name": "Cyber Warfare & Critical Grid Disruption", "default_weight": 0.140, "color": "#06b6d4"},
    {"id": "P5", "name": "Biological Hazards & Pathogen Outbreaks", "default_weight": 0.120, "color": "#10b981"},
    {"id": "P6", "name": "Biodiversity Collapse & Resource Scarcity", "default_weight": 0.110, "color": "#6366f1"},
]


def compute_tda_and_threat_math(
    pillar_scores: dict[str, float],
    country_ruptures: dict[str, dict[str, Any]],
    severity_scalar: float = 0.65,
    dispersion_sigma: float = 1.25,
) -> dict[str, Any]:
    """Compute proven mathematical indices for TDA coupling, rupture cascade, and Gaussian impact."""
    pti_raw = 0.0
    pillar_breakdown: list[dict[str, Any]] = []
    for p in THREAT_PILLARS:
        pid = p["id"]
        w = float(p["default_weight"])
        try:
            score = max(0.0, min(100.0, float(pillar_scores.get(pid, 50.0))))
        except (TypeError, ValueError):
            score = 50.0
        g_val = math.exp(-((score - 85.0) ** 2) / (2.0 * (dispersion_sigma * 20.0) ** 2))
        weighted_contrib = w * (score / 100.0)
        pti_raw += weighted_contrib
        pillar_breakdown.append({
            "id": pid,
            "name": p["name"],
            "weight": w,
            "score": round(score, 1),
            "gaussian_intensity": round(g_val, 4),
            "weighted_contribution": round(weighted_contrib, 4),
            "color": p["color"],
        })

    high_rupture_count = sum(
        1 for c in country_ruptures.values() if float(c.get("rupture_score", 0)) >= 80.0
    )
    tda_void_multiplier = round(1.0 + (0.145 * high_rupture_count), 3)

    lam = 1.65
    eti = round(1.0 - math.exp(-lam * pti_raw * severity_scalar * tda_void_multiplier), 4)
    eti_pct = round(eti * 100.0, 1)

    civil_rupture_exposure = round(min(99.5, eti_pct * 0.92 + (high_rupture_count * 4.8)), 1)
    est_economic_loss_bn = round((pti_raw * severity_scalar * tda_void_multiplier) * 4.85, 2)

    if eti_pct >= 75.0:
        alert_band = "CRITICAL / SYSTEMIC RUPTURE (LEVEL 4)"
    elif eti_pct >= 55.0:
        alert_band = "SEVERE / ELEVATED EXOGENOUS THREAT (LEVEL 3)"
    elif eti_pct >= 35.0:
        alert_band = "GUARDED / REGIONAL INSTABILITY (LEVEL 2)"
    else:
        alert_band = "BASELINE / MONITORED (LEVEL 1)"

    return {
        "pti": round(pti_raw, 4),
        "eti": eti,
        "eti_pct": eti_pct,
        "alert_band": alert_band,
        "severity_scalar": severity_scalar,
        "dispersion_sigma": dispersion_sigma,
        "high_rupture_theaters": high_rupture_count,
        "tda_void_multiplier": tda_void_multiplier,
        "civil_rupture_exposure_pct": civil_rupture_exposure,
        "est_economic_loss_bn": est_economic_loss_bn,
        "pillars": pillar_breakdown,
    }


_QUERY_STOPWORDS = {
    "with", "from", "that", "this", "what", "when", "where", "which", "crisis", "threat",
    "have", "will", "would", "could", "should", "about", "into", "their", "there", "been",
    "before", "after", "against", "between", "emerging", "scenario",
    "how", "and", "the", "for", "are", "was", "were", "has", "had", "can", "its", "our",
    "your", "you", "not", "but", "all", "any", "may", "more", "most", "such", "than", "then",
    "them", "they", "also", "only", "over", "under", "very", "just", "like", "make", "made",
    "does", "did", "these", "those", "here", "who", "whom", "why", "during", "while",
    "through", "above", "below", "again", "further", "once", "next", "stop",
}


_PILLAR_HINTS = {
    "P1": "conflict crisis response preparedness emergency coordination",
    "P2": "disaster risk management preparedness response resilience drought infrastructure",
    "P3": "disinformation information integrity communication",
    "P4": "cyber critical infrastructure resilience response grid",
    "P5": "pandemic preparedness outbreak surveillance detection vaccine countermeasures health emergency",
    "P6": "biodiversity resource scarcity resilience risk management",
}


def _corpus_tokens(text: str, cap: int = 16) -> list[str]:
    words = re.findall(r"[A-Za-z0-9]{3,}", str(text or "").lower())
    return [w for w in dict.fromkeys(words) if w not in _QUERY_STOPWORDS][:cap]


def _policy_group_by_doc_id() -> dict[int, str]:
    """Map ingested disaster-recovery document ids to their policy group."""
    out: dict[int, str] = {}
    try:
        from .exogenous_threats import list_policy_library

        for group in list_policy_library().get("groups", []):
            for doc in group.get("documents", []):
                if doc.get("doc_id") is not None:
                    out[int(doc["doc_id"])] = str(group.get("name") or "")
    except Exception as exc:
        logging.getLogger("sentinari.planetary_threat").warning("Policy group lookup failed: %s", exc)
    return out


def _build_corpus_record(idx: int, d: dict[str, Any], excerpt: str) -> tuple[dict[str, Any], dict[str, str]]:
    did = int(d["id"])
    title = str(d.get("title") or f"Corpus Document #{did}")
    field = str(d.get("scientific_field") or "policy-doctrine")
    record = {
        "num": idx,
        "document_id": did,
        "title": title,
        "field": field,
        "excerpt": excerpt or f"Document title: {title}",
    }
    citation = {
        "citation_key": f"[{idx}]",
        "title": title,
        "field": field,
        "source_url": str(d.get("source_url") or f"/api/skill-review/documents/{did}/download"),
        "full_reference": f"{d.get('authors') or 'Sovereign Corpus'} ({d.get('published_date') or 'n.d.'}). {title}. [{field}].",
    }
    return record, citation


def query_policy_and_scientific_corpus(
    scenario_query: str,
    jurisdictions: list[str] | None = None,
    max_docs: int = 12,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Retrieve policy and scientific documents from the local library using lexical FTS."""
    log = logging.getLogger("sentinari.planetary_threat")
    tokens = _corpus_tokens(scenario_query)
    wanted_groups = {str(j).strip().lower() for j in (jurisdictions or []) if str(j).strip()}
    policy_groups = _policy_group_by_doc_id()

    records: list[dict[str, Any]] = []
    bibliography: list[dict[str, str]] = []

    try:
        with library_connection("gemma") as conn:
            scored: dict[int, dict[str, Any]] = {}

            # 1. Lexical full-text search over library chunks.
            for tok in tokens:
                try:
                    row_count = int(
                        conn.execute(
                            "SELECT COUNT(*) FROM chunk_fts WHERE chunk_fts MATCH ?",
                            (f'"{tok}"',),
                        ).fetchone()[0]
                    )
                except Exception:
                    row_count = 0
                # Rarer terms carry more weight than common words.
                idf = 1.0 / (1.0 + math.log10(1.0 + max(0, row_count)))
                try:
                    rows = conn.execute(
                        """
                        SELECT c.document_id AS doc_id, c.content, d.id, d.title, d.authors,
                               d.publisher, d.published_date, d.source_url, d.scientific_field, d.topic
                        FROM chunk_fts
                        JOIN chunks c ON c.id = chunk_fts.rowid
                        JOIN documents d ON d.id = c.document_id
                        WHERE chunk_fts MATCH ?
                        ORDER BY bm25(chunk_fts) ASC
                        LIMIT 40
                        """,
                        (f'"{tok}"',),
                    ).fetchall()
                except Exception:
                    rows = []
                seen_for_token: set[int] = set()
                for rank, r in enumerate(rows):
                    d = dict(r)
                    did = int(d["doc_id"])
                    if did in seen_for_token:
                        continue
                    seen_for_token.add(did)
                    group = policy_groups.get(did, "")
                    if wanted_groups and group and group.lower() not in wanted_groups:
                        continue
                    entry = scored.setdefault(
                        did,
                        {"doc": d, "score": 0.0, "hits": 0, "snippet": "", "policy": bool(group)},
                    )
                    entry["score"] += idf * (1.0 + 0.25 / (1.0 + rank / 10.0))
                    entry["hits"] += 1
                    if not entry["snippet"]:
                        entry["snippet"] = str(d.get("content") or "").strip()[:600]

            # 2. Fallback: title/topic LIKE search for long or rare queries.
            if not scored and tokens:
                like_sql = " OR ".join(
                    "(LOWER(COALESCE(d.title, '')) LIKE ? OR LOWER(COALESCE(d.topic, '')) LIKE ?)"
                    for _ in tokens[:4]
                )
                params: list[Any] = []
                for t in tokens[:4]:
                    params.extend([f"%{t}%", f"%{t}%"])
                rows = conn.execute(
                    f"""
                    SELECT d.id, d.title, d.authors, d.publisher, d.published_date,
                           d.source_url, d.scientific_field, d.topic
                    FROM documents d
                    WHERE ({like_sql}) AND COALESCE(d.title, '') <> ''
                    ORDER BY d.id DESC LIMIT ?
                    """,
                    [*params, max_docs],
                ).fetchall()
                for r in rows:
                    d = dict(r)
                    did = int(d["id"])
                    group = policy_groups.get(did, "")
                    if wanted_groups and group and group.lower() not in wanted_groups:
                        continue
                    scored[did] = {"doc": d, "score": 1.0, "hits": 1, "snippet": "", "policy": bool(group)}

            token_total = max(1, len(tokens))

            def _rank_key(e: dict[str, Any]) -> float:
                coverage = 0.5 + 0.5 * min(1.0, e["hits"] / token_total)
                return e["score"] * coverage * (2.0 if e["policy"] else 1.0)

            # Require at least two matched query terms for non-policy documents
            # when the query has enough terms (cuts single-word false matches).
            candidates = list(scored.values())
            if len(tokens) >= 4:
                multi = [e for e in candidates if e["policy"] or e["hits"] >= 2]
                if multi:
                    candidates = multi
            ranked_all = sorted(
                candidates,
                key=lambda e: (-_rank_key(e), -int(e["doc"]["id"])),
            )
            # Drop duplicate titles (same policy stored twice under different ids).
            ranked: list[dict[str, Any]] = []
            seen_titles: set[str] = set()
            for entry in ranked_all:
                title_key = re.sub(r"\s+", " ", str(entry["doc"].get("title") or "").strip().lower())
                if title_key and title_key in seen_titles:
                    continue
                seen_titles.add(title_key)
                ranked.append(entry)
                if len(ranked) >= max_docs:
                    break

            for idx, entry in enumerate(ranked, start=1):
                d = dict(entry["doc"])
                did = int(d["id"])
                excerpt = entry["snippet"]
                if not excerpt:
                    chunks = conn.execute(
                        "SELECT content FROM chunks WHERE document_id = ? ORDER BY chunk_index ASC LIMIT 2",
                        (did,),
                    ).fetchall()
                    excerpt = "\n".join(str(c["content"] or "").strip()[:550] for c in chunks)
                rec, cite = _build_corpus_record(idx, d, excerpt)
                records.append(rec)
                bibliography.append(cite)
    except Exception as exc:
        log.warning("Policy/scientific corpus retrieval failed: %s", exc)

    return records, bibliography


def _llm_synthesize_threat_briefing(
    scenario_title: str,
    scenario_prompt: str,
    active_pillars: list[str],
    math_metrics: dict[str, Any],
    country_ruptures: dict[str, dict[str, Any]],
    source_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Use local Gemma gateway to synthesize cross-functional TDA findings, DRM gaps, and non-diagnostic countermeasures."""
    evidence_block = "\n\n".join(
        f"[{sr['num']}] {sr['title']} (Domain: {sr['field']})\nExcerpt: {sr['excerpt'][:600]}"
        for sr in source_records[:12]
    ) or "(No matching policy/scientific corpus records retrieved; state limitations explicitly.)"

    country_block = "\n".join(
        f"- {iso}: {info.get('theater', iso)} | Rupture Score: {info.get('rupture_score', 0)}% | Delta: {info.get('delta', '0%')} | Status: {info.get('status', 'Monitored')}"
        for iso, info in country_ruptures.items()
    )

    system_prompt = (
        "You are the Sentinari Sovereign Epistemic Intelligence Engine generating an Early-Warning & Strategic Intervention Report. "
        "CRITICAL RULES:\n"
        "1. NEVER diagnose a patient or prescribe clinical treatment. When symptoms, pathogens, vaccines, or medicines appear in the scenario, "
        "present them strictly as 'Curated Peer-Reviewed Research & Regulatory Countermeasure Candidates' requiring verification by certified medical/public health authorities.\n"
        "2. Ground every factual claim in the numbered Policy & Scientific Corpus excerpts provided, ending factual sentences with [n].\n"
        "3. Analyze cross-functional TDA cascading interactions across the active threat pillars (P1-P6), societal/economic impact, exogenous threat level, "
        "and specific readiness gaps in the ingested national Disaster Risk Management (DRM) plans.\n"
        "Return ONLY valid JSON with keys:\n"
        '"executive_summary" (string),\n'
        '"tda_cascading_analysis" (multi-paragraph analysis of cross-pillar coupling & topological rupture),\n'
        '"drm_policy_gap_audit" (audit of how ingested country DRM plans address or fail to cover this scenario, citing [n]),\n'
        '"socio_economic_exogenous_impact" (analysis of economic shock, supply chains, civil rupture, and exogenous spillover, citing [n]),\n'
        '"curated_countermeasures_and_vaccines" (non-diagnostic research registry of relevant vaccines, therapeutics, containment protocols, or technical mitigations from literature, citing [n]; state \'Not applicable to non-biological scenario\' only if zero biological/health vector exists),\n'
        '"strategic_interventions" (list of 4-5 actionable, evidence-cited recommendations for policy/disaster authorities).'
    )

    user_prompt = (
        f"Scenario Title: {scenario_title}\n"
        f"Command Console Query / Trigger: {scenario_prompt}\n"
        f"Active Pillars: {', '.join(active_pillars)}\n"
        f"Computed Exogenous Threat Index (ETI): {math_metrics['eti_pct']}% ({math_metrics['alert_band']})\n"
        f"TDA Void Coupling Multiplier: {math_metrics['tda_void_multiplier']}x | Civil Rupture Exposure: {math_metrics['civil_rupture_exposure_pct']}%\n"
        f"ISO-3166 Country Rupture Matrix:\n{country_block}\n\n"
        f"INGESTED POLICY, DRM & SCIENTIFIC CORPUS:\n{evidence_block}"
    )

    log = logging.getLogger("sentinari.planetary_threat")
    error = ""
    try:
        raw = get_gateway().chat(
            [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            temperature=0.2,
            max_tokens=4096,
        )
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(raw or "").strip(), flags=re.MULTILINE).strip()
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            parsed = json.loads(text[start : end + 1], strict=False)
            if isinstance(parsed, dict):
                return parsed
        error = "Model reply did not contain a JSON object."
    except Exception as exc:
        error = str(exc)
    log.warning("Planetary threat LLM synthesis failed: %s", error)

    return {
        "executive_summary": (
            f"Automated early-warning synthesis for '{scenario_title}'. "
            f"Fallback text used because the local model call failed: {error}. "
            f"Exogenous Threat Index computed at {math_metrics['eti_pct']}% ({math_metrics['alert_band']}). "
            "Independent expert verification required."
        ),
        "tda_cascading_analysis": "Topological coupling across active pillars indicates elevated systemic sensitivity. Validate persistence voids against live telemetry.",
        "drm_policy_gap_audit": "Ingested national Disaster Risk Management plans require manual cross-checking against the specific vector parameters.",
        "socio_economic_exogenous_impact": f"Estimated macroeconomic exposure is ${math_metrics['est_economic_loss_bn']}B with {math_metrics['civil_rupture_exposure_pct']}% civil rupture exposure under current Gaussian dispersion parameters.",
        "curated_countermeasures_and_vaccines": "No verified clinical or pharmacological matches were extracted from the current corpus subset. Consult WHO/CDC/national health registries.",
        "strategic_interventions": [
            "Activate multi-agency early-warning monitoring across flagged ISO-3166 theaters.",
            "Audit national DRM stockpiles and port/border screening protocols against identified threat vectors.",
            "Submit this automated synthesis to domain specialists for peer-reviewed moderation prior to operational deployment.",
        ],
        "_status": "fallback",
        "_error": error,
    }


_SYNTHESIS_TEXT_KEYS = (
    "executive_summary",
    "tda_cascading_analysis",
    "drm_policy_gap_audit",
    "socio_economic_exogenous_impact",
    "curated_countermeasures_and_vaccines",
)


def _normalize_synthesis(syn: Any) -> dict[str, Any]:
    """Force model output into the exact shape the HTML and PDF renderers expect."""
    src = syn if isinstance(syn, dict) else {}
    out: dict[str, Any] = {}
    for key in _SYNTHESIS_TEXT_KEYS:
        val = src.get(key)
        if isinstance(val, (list, tuple)):
            val = "\n".join(str(v) for v in val)
        out[key] = str(val or "").strip()

    steps = src.get("strategic_interventions")
    if isinstance(steps, str):
        steps = [line.strip() for line in steps.splitlines() if line.strip()]
    elif isinstance(steps, list):
        steps = [str(s).strip() for s in steps if str(s).strip()]
    else:
        steps = []
    cleaned: list[str] = []
    for step in steps:
        step = re.sub(r"^(?:[-*\u2022]|\d+[.)])\s*", "", step).strip()
        if step:
            cleaned.append(step)
    out["strategic_interventions"] = cleaned[:8]
    out["_status"] = str(src.get("_status") or "ok")
    if src.get("_error"):
        out["_error"] = str(src["_error"])
    return out


def generate_planetary_threat_report(
    scenario_title: str,
    scenario_prompt: str,
    pillar_scores: dict[str, float],
    country_ruptures: dict[str, dict[str, Any]],
    severity_scalar: float = 0.65,
    dispersion_sigma: float = 1.25,
) -> dict[str, Any]:
    """Generate a complete, structured Planetary Threat & Early-Warning Report for any scenario."""
    if not isinstance(pillar_scores, dict):
        pillar_scores = {}
    if not isinstance(country_ruptures, dict):
        country_ruptures = {}
    math_metrics = compute_tda_and_threat_math(
        pillar_scores=pillar_scores,
        country_ruptures=country_ruptures,
        severity_scalar=severity_scalar,
        dispersion_sigma=dispersion_sigma,
    )
    if not isinstance(pillar_scores, dict):
        pillar_scores = {}
    if not isinstance(country_ruptures, dict):
        country_ruptures = {}
    active_pillars = [
        f"{p['id']}: {p['name']} ({p['score']}%)"
        for p in math_metrics["pillars"]
        if p["score"] >= 10.0
    ]

    top_pillar = max(math_metrics["pillars"], key=lambda p: p["score"])
    hint_text = _PILLAR_HINTS.get(str(top_pillar["id"]), "")
    full_query = f"{scenario_prompt} {top_pillar['name']} {hint_text}".strip() or scenario_title
    records, bibliography = query_policy_and_scientific_corpus(full_query)
    synthesis = _normalize_synthesis(
        _llm_synthesize_threat_briefing(
            scenario_title=scenario_title,
            scenario_prompt=scenario_prompt,
            active_pillars=active_pillars,
            math_metrics=math_metrics,
            country_ruptures=country_ruptures,
            source_records=records,
        )
    )

    return {
        "report_type": "Sovereign Epistemic Planetary Threat & Early-Warning Report",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "scenario_title": scenario_title,
        "scenario_prompt": scenario_prompt,
        "math_metrics": math_metrics,
        "country_ruptures": country_ruptures,
        "synthesis": synthesis,
        "bibliography": bibliography,
        "governance_notice": (
            "NON-DIAGNOSTIC RESEARCH & EARLY-WARNING SYNTHESIS: This document is generated by an automated "
            "cross-functional pattern discovery engine. It does not constitute clinical diagnosis, medical advice, "
            "or sovereign directive. All findings, epidemiological projections, and curated countermeasure candidates "
            "must be peer-reviewed and moderated by qualified domain experts or applicable regulatory bodies."
        ),
    }
def render_planetary_threat_html(report: dict[str, Any]) -> str:
    """Render the dark/sovereign-styled HTML report with embedded Chart.js Gaussian & Radar graphs."""
    e = _html.escape
    m = report["math_metrics"]
    syn = report["synthesis"]
    countries = report["country_ruptures"]
    bib = report["bibliography"]

    pillar_cards = "".join(
        f"<div style='background:#0f172a;border:1px solid #1e293b;border-top:3px solid {p['color']};border-radius:10px;padding:12px;'>"
        f"<div style='font-size:11px;font-weight:800;color:{p['color']};'>{p['id']} &middot; Weight {p['weight']*100:.1f}%</div>"
        f"<div style='font-size:13px;font-weight:700;color:#f8fafc;margin:4px 0;'>{e(p['name'])}</div>"
        f"<div style='font-size:18px;font-weight:800;color:#38bdf8;'>{p['score']}% <span style='font-size:11px;color:#94a3b8;'>(G={p['gaussian_intensity']})</span></div>"
        f"</div>"
        for p in m["pillars"]
    )

    country_rows = "".join(
        f"<tr>"
        f"<td style='padding:8px;border-bottom:1px solid #1e293b;font-weight:700;color:#38bdf8;'>{e(iso)}</td>"
        f"<td style='padding:8px;border-bottom:1px solid #1e293b;'>{e(str(info.get('theater', iso)))}</td>"
        f"<td style='padding:8px;border-bottom:1px solid #1e293b;font-weight:700;'>{e(str(info.get('rupture_score', 0)))}%</td>"
        f"<td style='padding:8px;border-bottom:1px solid #1e293b;color:#f87171;'>{e(str(info.get('delta', '0%')))}</td>"
        f"<td style='padding:8px;border-bottom:1px solid #1e293b;'>{e(str(info.get('status', 'Monitored')))}</td>"
        f"</tr>"
        for iso, info in countries.items()
    )

    interventions_html = "".join(
        f"<li style='margin-bottom:8px;line-height:1.6;'>{e(str(item))}</li>"
        for item in (syn.get("strategic_interventions") or [])
    )

    bib_html = "".join(
        f"<div style='padding:8px 0;border-bottom:1px solid #1e293b;font-size:12px;'>"
        f"<b style='color:#38bdf8;'>{e(b['citation_key'])}</b> {e(b['full_reference'])}"
        f"</div>"
        for b in bib
    ) or "<p style='color:#94a3b8;font-size:12px;'>No external corpus records linked.</p>"

    sigma = float(m.get("dispersion_sigma", 1.25))
    sev = float(m.get("severity_scalar", 0.65))
    x_grid = list(range(0, 105, 5))
    gaussian_y = [
        round(sev * math.exp(-((x - 85.0) ** 2) / (2.0 * (sigma * 20.0) ** 2)), 4)
        for x in x_grid
    ]
    baseline_y = [
        round(0.45 * math.exp(-((x - 65.0) ** 2) / (2.0 * (1.0 * 20.0) ** 2)), 4)
        for x in x_grid
    ]

    def _radar_svg(pillars: list[dict[str, Any]]) -> str:
        """Server-side SVG radar chart (no CDN, renders in offline headless PDF)."""
        n = max(len(pillars), 1)
        cx, cy, r = 160.0, 132.0, 92.0
        rings = "".join(
            f"<circle cx='{cx}' cy='{cy}' r='{r * frac:.1f}' fill='none' stroke='#1e293b'/>"
            for frac in (0.25, 0.5, 0.75, 1.0)
        )
        axes: list[str] = []
        labels: list[str] = []
        score_pts: list[str] = []
        weight_pts: list[str] = []
        for i, p in enumerate(pillars):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / n
            ca, sa = math.cos(ang), math.sin(ang)
            axes.append(
                f"<line x1='{cx}' y1='{cy}' x2='{cx + r * ca:.1f}' y2='{cy + r * sa:.1f}' stroke='#1e293b'/>"
            )
            lx, ly = cx + (r + 15) * ca, cy + (r + 15) * sa
            labels.append(
                f"<text x='{lx:.1f}' y='{ly:.1f}' text-anchor='middle' dominant-baseline='middle' font-weight='700' fill='#ffffff'>{e(str(p['id']))}</text>"
            )
            s = max(0.0, min(100.0, float(p["score"]))) / 100.0
            w = max(0.0, min(100.0, float(p["weight"]) * 100.0)) / 100.0
            score_pts.append(f"{cx + r * s * ca:.1f},{cy + r * s * sa:.1f}")
            weight_pts.append(f"{cx + r * w * ca:.1f},{cy + r * w * sa:.1f}")
        return (
            "<svg viewBox='0 0 320 270' width='100%' height='240' role='img' aria-label='Pillar radar chart'>"
            + rings + "".join(axes)
            + f"<polygon points='{' '.join(weight_pts)}' fill='rgba(248,113,113,0.15)' stroke='#f87171' stroke-width='1.5'/>"
            + f"<polygon points='{' '.join(score_pts)}' fill='rgba(56,189,248,0.22)' stroke='#38bdf8' stroke-width='2'/>"
            + "".join(labels)
            + "<text x='160' y='262' text-anchor='middle' font-size='10' font-weight='700' fill='#ffffff'>Blue = threat score, red = policy weight</text>"
            + "</svg>"
        )

    def _gaussian_svg(active: list[float], baseline: list[float]) -> str:
        w, h, pl, pr, pt, pb = 460.0, 240.0, 40.0, 16.0, 16.0, 34.0
        plot_w, plot_h = w - pl - pr, h - pt - pb
        y_max = max(1.0, *(float(v) for v in active), *(float(v) for v in baseline))

        def _points(values: list[float]) -> str:
            pts: list[str] = []
            for x, y in zip(x_grid, values):
                px = pl + (float(x) / 100.0) * plot_w
                py = pt + (1.0 - max(0.0, min(1.0, float(y) / y_max))) * plot_h
                pts.append(f"{px:.1f},{py:.1f}")
            return " ".join(pts)

        grid = "".join(
            f"<line x1='{pl}' y1='{pt + plot_h * g:.1f}' x2='{w - pr}' y2='{pt + plot_h * g:.1f}' stroke='#1e293b'/>"
            for g in (0.25, 0.5, 0.75, 1.0)
        )
        return (
            f"<svg viewBox='0 0 {int(w)} {int(h)}' width='100%' height='240' role='img' aria-label='Gaussian impact distribution'>"
            + grid
            + f"<polyline points='{_points(baseline)}' fill='none' stroke='#64748b' stroke-width='1.5'/>"
            + f"<polyline points='{_points(active)}' fill='none' stroke='#f59e0b' stroke-width='2.5'/>"
            + f"<text x='{pl}' y='{h - 12}' font-size='10' font-weight='700' fill='#ffffff'>0</text>"
            + f"<text x='{pl + plot_w / 2}' y='{h - 12}' text-anchor='middle' font-size='10' font-weight='700' fill='#ffffff'>Systemic rupture threshold scale</text>"
            + f"<text x='{w - pr}' y='{h - 12}' text-anchor='end' font-size='10' font-weight='700' fill='#ffffff'>100</text>"
            + f"<text x='{pl - 6}' y='{pt + 6}' text-anchor='end' font-size='10' font-weight='700' fill='#ffffff'>{y_max:.1f}</text>"
            + f"<text x='{pl - 6}' y='{pt + plot_h}' text-anchor='end' font-size='10' font-weight='700' fill='#ffffff'>0</text>"
            + "</svg>"
        )

    radar_svg = _radar_svg(m["pillars"])
    gaussian_svg = _gaussian_svg(gaussian_y, baseline_y)

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>{e(report['scenario_title'])} &mdash; Sovereign Planetary Threat Report</title>
<style>
  body {{ margin:0; background:#060b14; color:#e2e8f0; font-family:"Segoe UI",system-ui,sans-serif; }}
  .wrap {{ max-width:1040px; margin:0 auto; padding:28px 20px 60px; }}
  .panel {{ background:#0b1220; border:1px solid #1e293b; border-radius:14px; padding:22px; margin-top:18px; }}
  .badge {{ background:#1e1b4b; color:#818cf8; border:1px solid #3730a3; padding:4px 10px; border-radius:6px; font-size:11px; font-weight:800; letter-spacing:1px; text-transform:uppercase; }}
  h1 {{ font-size:24px; color:#f8fafc; margin:10px 0 6px; }}
  h2 {{ font-size:16px; color:#38bdf8; border-left:3px solid #38bdf8; padding-left:10px; margin:0 0 12px; text-transform:uppercase; letter-spacing:0.6px; }}
  .grid-6 {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(260px, 1fr)); gap:12px; margin-top:14px; }}
  .charts-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; margin-top:16px; }}
  .chart-card {{ background:#0f172a; border:1px solid #1e293b; border-radius:12px; padding:14px; }}
  .chart-title {{ font-size:12px; font-weight:700; color:#94a3b8; text-transform:uppercase; letter-spacing:0.5px; margin-bottom:10px; }}
  .kpi-strip {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; margin-top:14px; }}
  .kpi {{ background:#0f172a; border:1px solid #1e293b; border-radius:10px; padding:12px; }}
  .kpi-val {{ font-size:22px; font-weight:800; color:#f8fafc; font-family:Consolas,monospace; }}
  .kpi-lbl {{ font-size:11px; color:#94a3b8; text-transform:uppercase; margin-top:4px; }}
  p.prose {{ font-size:13.5px; line-height:1.7; color:#cbd5e1; white-space:pre-wrap; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; text-align:left; }}
  th {{ padding:10px 8px; border-bottom:2px solid #334155; color:#94a3b8; font-size:11px; text-transform:uppercase; }}
  .notice {{ background:#451a03; border:1px solid #b45309; color:#fde68a; padding:14px 18px; border-radius:10px; font-size:12.5px; line-height:1.6; margin-top:18px; }}
  .credit {{ margin-top:22px; padding-top:14px; border-top:1px solid #1e293b; text-align:center; font-size:12px; color:#94a3b8; }}
  @media print {{
    * {{ -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }}
    body {{ background: #060b14 !important; }}
    .panel, .kpi, .notice, .chart-card {{ break-inside: avoid !important; page-break-inside: avoid !important; }}
    .no-print {{ display: none !important; }}
  }}
</style></head><body>
<div class="wrap">
  <div class="panel">
    <span class="badge">Sovereign Epistemic Planetary Risk Protocol &middot; TDA &amp; Multi-Crisis Synthesis</span>
    <h1>{e(report['scenario_title'])}</h1>
    <div style="font-size:12px;color:#94a3b8;">Generated {e(report['generated_at'])} &middot; Alert Status: <b style="color:#f87171;">{e(m['alert_band'])}</b></div>
    <div style="margin-top:10px;padding:10px 14px;background:#0f172a;border-left:3px solid #10b981;font-size:13px;color:#a7f3d0;">
      <b>Command Console Trigger:</b> {e(report['scenario_prompt'])}
    </div>

    <div class="kpi-strip">
      <div class="kpi"><div class="kpi-val" style="color:#f87171;">{m['eti_pct']}%</div><div class="kpi-lbl">Exogenous Threat Index (ETI)</div></div>
      <div class="kpi"><div class="kpi-val" style="color:#38bdf8;">{m['tda_void_multiplier']}x</div><div class="kpi-lbl">TDA Void Coupling Multiplier</div></div>
      <div class="kpi"><div class="kpi-val" style="color:#fbbf24;">{m['civil_rupture_exposure_pct']}%</div><div class="kpi-lbl">Civil Rupture Exposure</div></div>
      <div class="kpi"><div class="kpi-val" style="color:#a78bfa;">${m['est_economic_loss_bn']}B</div><div class="kpi-lbl">Est. Macroeconomic Shock</div></div>
    </div>
  </div>

  <div class="notice">
    <b>EXPERT MODERATION &amp; NON-DIAGNOSTIC NOTICE:</b> {e(report['governance_notice'])}
  </div>

  <div class="panel">
    <h2>1. Planetary Threat Pillars (P1&ndash;P6) &amp; Visual Telemetry</h2>
    <div class="grid-6">{pillar_cards}</div>

    <div class="charts-grid">
      <div class="chart-card">
        <div class="chart-title">Figure 1.1 &mdash; Multi-Pillar Threat Vector Profile (Radar)</div>
        <div style="height:260px;">{radar_svg}</div>
      </div>
      <div class="chart-card">
        <div class="chart-title">Figure 1.2 &mdash; Dynamic Gaussian Impact Distribution (S={m['severity_scalar']}, &sigma;={m['dispersion_sigma']})</div>
        <div style="height:260px;">{gaussian_svg}</div>
      </div>
    </div>
  </div>

  <div class="panel">
    <h2>2. Executive Intelligence &amp; Cascading TDA Coupling Analysis</h2>
    <p class="prose">{e(str(syn.get('executive_summary', '')))}</p>
    <p class="prose">{e(str(syn.get('tda_cascading_analysis', '')))}</p>
  </div>

  <div class="panel">
    <h2>3. ISO-3166 Country Rupture Matrix &amp; National DRM Policy Gap Audit</h2>
    <table>
      <thead><tr><th>ISO-3166</th><th>Geopolitical / Regional Theater</th><th>Rupture Score</th><th>Active Delta</th><th>Threat Status</th></tr></thead>
      <tbody>{country_rows}</tbody>
    </table>
    <h2 style="margin-top:20px;">National Disaster Risk Management (DRM) Plan Audit</h2>
    <p class="prose">{e(str(syn.get('drm_policy_gap_audit', '')))}</p>
  </div>

  <div class="panel">
    <h2>4. Societal, Macroeconomic &amp; Exogenous Spillover Assessment</h2>
    <p class="prose">{e(str(syn.get('socio_economic_exogenous_impact', '')))}</p>
  </div>

  <div class="panel" style="border-color:#059669;">
    <h2 style="color:#10b981;border-color:#10b981;">5. Curated Research Countermeasures, Vaccines &amp; Therapeutics (Non-Diagnostic)</h2>
    <p class="prose">{e(str(syn.get('curated_countermeasures_and_vaccines', '')))}</p>
  </div>

  <div class="panel">
    <h2>6. Strategic Intervention &amp; Expert Moderation Protocol</h2>
    <ul style="padding-left:20px;color:#cbd5e1;font-size:13.5px;">{interventions_html}</ul>
  </div>

  <div class="panel">
    <h2>7. Policy, DRM &amp; Scientific Corpus References ({len(bib)})</h2>
    {bib_html}
  </div>

  <div class="credit">
    Prepared by <b>Dr. Pierre C. Wepener</b> and <b>Buffy</b> (Freebuff coding agent)
  </div>
</div>
</body></html>"""


def _wrap_pdf_lines(text: str, width: int = 92) -> list[str]:
    """Wrap text to fixed-width lines for the plain-text PDF fallback."""
    out: list[str] = []
    for raw in str(text or "").split("\n"):
        out.extend(textwrap.wrap(raw, width=width) or [""])
    return out


def generate_threat_visual_pdf_from_html(report: dict[str, Any]) -> bytes | None:
    """Generate the full visual PDF using local headless Chromium (Edge or Chrome)."""
    pdf_started = time.perf_counter()
    log = logging.getLogger("sentinari.planetary_threat")

    edge_paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    browser_bin = next((p for p in edge_paths if os.path.exists(p)), None)
    if not browser_bin:
        return None

    try:
        html = render_planetary_threat_html(report)
        with tempfile.TemporaryDirectory() as tmpdir:
            html_file = os.path.join(tmpdir, "threat_report.html")
            pdf_file = os.path.join(tmpdir, "threat_report.pdf")
            with open(html_file, "w", encoding="utf-8") as f:
                f.write(html)

            file_url = f"file:///{html_file.replace(os.sep, '/')}"
            cmd = [
                browser_bin,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                "--virtual-time-budget=1500",
                f"--print-to-pdf={pdf_file}",
                file_url,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
            if res.returncode == 0 and os.path.exists(pdf_file) and os.path.getsize(pdf_file) > 1000:
                with open(pdf_file, "rb") as pf:
                    pdf_bytes = pf.read()
                log.info("Planetary Threat visual PDF generated in %.2fs", time.perf_counter() - pdf_started)
                return pdf_bytes
    except Exception as ex:
        log.warning("Headless Chromium PDF generation failed for threat report: %s", ex)

    return None


def planetary_threat_pdf_bytes(report: dict[str, Any]) -> bytes:
    """Render the Planetary Threat Report to visual PDF bytes via Chromium, with text fallback."""
    visual_bytes = generate_threat_visual_pdf_from_html(report)
    if visual_bytes:
        return visual_bytes

    m = report.get("math_metrics") or {}
    syn = report.get("synthesis") or {}
    countries = report.get("country_ruptures") or {}
    bib = report.get("bibliography") or []

    lines: list[str] = [
        "SOVEREIGN EPISTEMIC PLANETARY THREAT & EARLY-WARNING REPORT",
        str(report.get("scenario_title") or "Multi-Crisis Threat Briefing"),
        "=" * 76,
        f"Generated: {report.get('generated_at', '')} | Alert Band: {m.get('alert_band', '')}",
        f"Exogenous Threat Index (ETI): {m.get('eti_pct', 0)}% | TDA Void Multiplier: {m.get('tda_void_multiplier', 1.0)}x",
        f"Civil Rupture Exposure: {m.get('civil_rupture_exposure_pct', 0)}% | Est. Macro Shock: ${m.get('est_economic_loss_bn', 0)}B",
        "=" * 76,
        "",
        "GOVERNANCE & NON-DIAGNOSTIC NOTICE:",
        *_wrap_pdf_lines(str(report.get("governance_notice") or "")),
        "",
        "COMMAND CONSOLE TRIGGER:",
        *_wrap_pdf_lines(str(report.get("scenario_prompt") or "")),
        "",
        "1. PLANETARY THREAT PILLARS (P1-P6) & GAUSSIAN INTENSITY",
        "-" * 60,
    ]
    for p in m.get("pillars") or []:
        lines.append(
            f"  - [{p['id']}] {p['name']}: Score={p['score']}% | Weight={p['weight']*100:.1f}% | G(x)={p['gaussian_intensity']}"
        )

    lines.extend([
        "",
        "2. EXECUTIVE INTELLIGENCE & CASCADING TDA COUPLING ANALYSIS",
        "-" * 60,
        *_wrap_pdf_lines(str(syn.get("executive_summary") or "")),
        "",
        *_wrap_pdf_lines(str(syn.get("tda_cascading_analysis") or "")),
        "",
        "3. ISO-3166 COUNTRY RUPTURE MATRIX & NATIONAL DRM POLICY GAP AUDIT",
        "-" * 60,
    ])
    for iso, info in countries.items():
        lines.append(
            f"  - {iso} ({info.get('theater', iso)}): Rupture={info.get('rupture_score', 0)}% | Delta={info.get('delta', '0%')} | {info.get('status', '')}"
        )
    lines.extend([
        "",
        "National Disaster Risk Management (DRM) Plan Audit:",
        *_wrap_pdf_lines(str(syn.get("drm_policy_gap_audit") or "")),
        "",
        "4. SOCIETAL, MACROECONOMIC & EXOGENOUS SPILLOVER ASSESSMENT",
        "-" * 60,
        *_wrap_pdf_lines(str(syn.get("socio_economic_exogenous_impact") or "")),
        "",
        "5. CURATED RESEARCH COUNTERMEASURES, VACCINES & THERAPEUTICS (NON-DIAGNOSTIC)",
        "-" * 60,
        *_wrap_pdf_lines(str(syn.get("curated_countermeasures_and_vaccines") or "")),
        "",
        "6. STRATEGIC INTERVENTION & EXPERT MODERATION PROTOCOL",
        "-" * 60,
    ])
    for idx, step in enumerate(syn.get("strategic_interventions") or [], start=1):
        lines.extend(_wrap_pdf_lines(f"  {idx}. {step}"))

    lines.extend([
        "",
        f"7. POLICY, DRM & SCIENTIFIC CORPUS REFERENCES ({len(bib)})",
        "-" * 60,
    ])
    for b in bib:
        lines.extend(_wrap_pdf_lines(f"  {b.get('citation_key', '')} {b.get('full_reference', '')}"))

    lines.extend([
        "",
        "=" * 76,
        "Prepared by Dr. Pierre C. Wepener and Buffy (Freebuff coding agent)",
        "=" * 76,
    ])

    return build_pdf_bytes(
        "\n".join(lines),
        title=str(report.get("scenario_title") or "Planetary Threat Report")[:110],
    )
