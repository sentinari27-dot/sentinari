"""Zenodo plain-text export and DOI storage for Scholarly Articles."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from .pattern_store import _connect as _store_connect, ensure_pattern_store
from .rd_paper import _llm_json

log = logging.getLogger("sentinari.zenodo_export")

# Constants required by the Zenodo plain-text submission fields.
ZENODO_RESOURCE_TYPE = "Journal article"
ZENODO_ORCID = "0009-0003-0158-9435"
ZENODO_FAMILY_NAME = "Wepener"
ZENODO_GIVEN_NAME = "Pierre"

_DOI_KIND = "scholarly_article_doi"
_META_KIND = "scholarly_article_zenodo"
_DOI_KIND_BOOK = "scholarly_book_doi"
_META_KIND_BOOK = "scholarly_book_zenodo"


def _get_note(kind: str, pattern_id: int) -> dict[str, Any]:
    ensure_pattern_store()
    with _store_connect() as conn:
        row = conn.execute(
            "SELECT note FROM future_requests WHERE kind = ? AND pattern_id = ? ORDER BY id DESC LIMIT 1",
            (kind, int(pattern_id)),
        ).fetchone()
    if row and row["note"]:
        try:
            data = json.loads(str(row["note"]))
            if isinstance(data, dict):
                return data
        except Exception:
            return {}
    return {}


def _save_note(kind: str, pattern_id: int, payload: dict[str, Any], status: str) -> None:
    ensure_pattern_store()
    encoded = json.dumps(payload, ensure_ascii=False)
    pid = int(pattern_id)
    with _store_connect() as conn:
        existing = conn.execute(
            "SELECT id FROM future_requests WHERE kind = ? AND pattern_id = ? ORDER BY id DESC LIMIT 1",
            (kind, pid),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE future_requests SET note = ?, status = ?, updated_at = datetime('now') WHERE id = ?",
                (encoded, status, int(existing["id"])),
            )
        else:
            conn.execute(
                """
                INSERT INTO future_requests (kind, pattern_id, topic, fields, note, status, updated_at)
                VALUES (?, ?, ?, '[]', ?, ?, datetime('now'))
                """,
                (kind, pid, f"{kind}_{pid}", encoded, status),
            )
        conn.commit()


def normalize_doi(raw: str) -> str:
    """Strip URL/label prefixes from a pasted DOI."""
    value = str(raw or "").strip()
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value, flags=re.IGNORECASE)
    return value.strip()


def _get_doi(kind: str, pattern_id: int) -> str:
    data = _get_note(kind, pattern_id)
    return normalize_doi(str(data.get("doi") or ""))


def _save_doi(kind: str, pattern_id: int, raw_doi: str) -> str:
    doi = normalize_doi(raw_doi)
    if doi and not re.match(r"^10\.\d{4,9}/\S+$", doi):
        raise ValueError("DOI must look like 10.5281/zenodo.1234567.")
    _save_note(
        kind,
        pattern_id,
        {
            "doi": doi,
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        },
        status="saved",
    )
    return doi


def get_article_doi(pattern_id: int) -> str:
    return _get_doi(_DOI_KIND, pattern_id)


def save_article_doi(pattern_id: int, raw_doi: str) -> str:
    return _save_doi(_DOI_KIND, pattern_id, raw_doi)


def get_book_doi(pattern_id: int) -> str:
    return _get_doi(_DOI_KIND_BOOK, pattern_id)


def save_book_doi(pattern_id: int, raw_doi: str) -> str:
    return _save_doi(_DOI_KIND_BOOK, pattern_id, raw_doi)


def _flatten_abstract(raw: Any) -> str:
    if isinstance(raw, dict):
        return " ".join(f"{k}: {str(v).strip()}" for k, v in raw.items() if str(v).strip())
    return str(raw or "").strip()


def _article_context(article: dict[str, Any]) -> str:
    plan = article.get("manuscript", {}).get("plan", {}) or {}
    themes = article.get("manuscript", {}).get("themes", []) or []
    closing = article.get("manuscript", {}).get("closing", {}) or {}
    keywords = ", ".join(str(k) for k in (plan.get("keywords") or []))
    theme_text = "\n".join(
        f"- {t.get('title', '')}: {str(t.get('overview') or '')[:700]}" for t in themes[:5]
    )
    parts = [
        f"Title: {plan.get('article_title') or ''}",
        f"Subtitle: {plan.get('subtitle') or ''}",
        f"Fields: {article.get('fields') or ''}",
        f"Keywords: {keywords}",
        f"Abstract:\n{_flatten_abstract(plan.get('structured_abstract'))[:3500]}",
        f"Introduction:\n{str(plan.get('introduction_gap') or '')[:3500]}",
        f"Themes:\n{theme_text}",
        f"Conclusion:\n{str(closing.get('conclusion') or '')[:2500]}",
    ]
    return "\n\n".join(parts)


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        items = [str(v).strip(" -•\t") for v in value if str(v).strip()]
    else:
        text = str(value or "").strip()
        if not text:
            return []
        lines = [ln.strip(" -•\t") for ln in text.splitlines() if ln.strip()]
        if len(lines) > 1:
            items = lines
        else:
            items = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    return items


def _fallback_meta(article: dict[str, Any]) -> dict[str, Any]:
    plan = article.get("manuscript", {}).get("plan", {}) or {}
    abstract_raw = plan.get("structured_abstract")
    abstract_text = _flatten_abstract(abstract_raw)
    if isinstance(abstract_raw, dict) and abstract_raw.get("Key Findings"):
        findings = _as_list(abstract_raw.get("Key Findings"))
    else:
        findings = _as_list(abstract_text)[:5]
    summary_words = abstract_text.split()[:250]
    summary = " ".join(summary_words).strip()
    fields = [f.strip() for f in str(article.get("fields") or "").split(",") if f.strip()]
    return {
        "summary": summary,
        "key_findings": findings[:7],
        "sciences_impacted": fields[:8],
        "source": "fallback",
    }


def _sentences_from_parts(raw_parts: list[Any]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in raw_parts:
        cleaned = re.sub(r"\s*\[[0-9,\s\-]+\]", "", str(raw or ""))
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        for sentence in re.split(r"(?<=[.!?])\s+", cleaned):
            sentence = re.sub(
                r"^(Background|Methodology|Key Findings|Implications):\s*", "", sentence.strip()
            )
            if len(sentence.split()) < 6:
                continue
            key = sentence.casefold()
            if key not in seen:
                seen.add(key)
                out.append(sentence)
    return out


def _source_sentences(article: dict[str, Any]) -> list[str]:
    plan = article.get("manuscript", {}).get("plan", {}) or {}
    closing = article.get("manuscript", {}).get("closing", {}) or {}
    return _sentences_from_parts(
        [
            _flatten_abstract(plan.get("structured_abstract")),
            str(plan.get("introduction_gap") or ""),
            str(closing.get("conclusion") or ""),
        ]
    )


def _fit_summary_length(summary: str, source_parts: list[Any]) -> str:
    """Keep the generated summary near 250 words using sentences from the source text."""
    summary = " ".join(str(summary or "").split())
    words = summary.split()
    extras = [
        s for s in _sentences_from_parts(source_parts)
        if s.casefold() not in summary.casefold()
    ]
    for sentence in extras:
        if len(words) >= 245:
            break
        room = 255 - len(words)
        if room <= 0:
            break
        s_words = sentence.split()
        if len(s_words) <= room:
            summary = (summary.rstrip() + " " + sentence).strip()
            words = summary.split()
    if len(words) < 245:
        for sentence in extras:
            s_words = sentence.split()
            room = 255 - len(words)
            if 0 < room < len(s_words):
                take = min(room, max(0, 250 - len(words)))
                if take <= 0:
                    break
                summary = (summary.rstrip() + " " + " ".join(s_words[:take])).rstrip(" ,;:") + "."
                words = summary.split()
                break
    if len(words) > 255:
        sentences = re.split(r"(?<=[.!?])\s+", summary)
        while len(sentences) > 1 and len(" ".join(sentences).split()) > 255:
            sentences.pop()
        summary = " ".join(sentences).strip()
        words = summary.split()
        if len(words) > 255:
            summary = " ".join(words[:250]).rstrip(" ,;:") + "."
    return summary


def _llm_meta(context: str, noun: str, source_parts: list[Any]) -> dict[str, Any]:
    system = (
        f"You prepare Zenodo metadata for a {noun}. "
        "Return only a JSON object with keys: 'summary' (one plain-text paragraph that summarises the "
        "whole work and has exactly 250 words), 'key_findings' (a list of 5 to 7 short findings "
        "taken from the abstract or preface), and 'sciences_impacted' (a list of 4 to 8 short names of the "
        "scientific fields or disciplines that the work impacts). Do not use markdown or citations."
    )
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"{context[:15000]}\n\nWrite the summary as exactly 250 words."},
    ]
    data: dict[str, Any] = {}
    summary = ""
    for _attempt in range(2):
        data = _llm_json(messages, max_tokens=1600)
        candidate = " ".join(str(data.get("summary") or "").split())
        if candidate:
            summary = candidate
        word_count = len(summary.split())
        if 242 <= word_count <= 258:
            break
        messages = [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": (
                    f"{context[:12000]}\n\nYour previous summary had {word_count} words. "
                    "Rewrite the summary so that it has 250 words (between 245 and 255 words). "
                    "Return the same JSON shape."
                ),
            },
        ]
    findings = _as_list(data.get("key_findings"))
    sciences = _as_list(data.get("sciences_impacted"))
    if not summary or not findings or not sciences:
        raise ValueError("Model returned incomplete Zenodo metadata.")
    summary = _fit_summary_length(summary, source_parts)
    return {
        "summary": summary,
        "key_findings": findings[:7],
        "sciences_impacted": sciences[:8],
        "source": "llm",
    }


def get_or_generate_zenodo_meta(pattern_id: int, article: dict[str, Any]) -> dict[str, Any]:
    plan = article.get("manuscript", {}).get("plan", {}) or {}
    closing = article.get("manuscript", {}).get("closing", {}) or {}
    signature = {
        "generated_at": str(article.get("generated_at") or ""),
        "title": str(plan.get("article_title") or ""),
    }
    cached = _get_note(_META_KIND, pattern_id)
    if (
        cached
        and cached.get("source") == "llm"
        and cached.get("signature") == signature
        and cached.get("summary")
        and cached.get("key_findings")
        and cached.get("sciences_impacted")
    ):
        return cached
    try:
        meta = _llm_meta(
            _article_context(article),
            "scholarly journal article",
            [
                _flatten_abstract(plan.get("structured_abstract")),
                str(plan.get("introduction_gap") or ""),
                str(closing.get("conclusion") or ""),
            ],
        )
    except Exception as ex:
        log.warning("Zenodo metadata generation failed for pattern %s: %s", pattern_id, ex)
        return _fallback_meta(article)
    meta["signature"] = signature
    meta["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    _save_note(_META_KIND, pattern_id, meta, status="generated")
    return meta


def _book_context(book: dict[str, Any]) -> str:
    ms = book.get("manuscript", {}) or {}
    outline = ms.get("outline", {}) or {}
    chapters = ms.get("chapters", []) or []
    parts = [
        f"Title: {outline.get('book_title') or ''}",
        f"Subtitle: {outline.get('book_subtitle') or ''}",
        f"Fields: {book.get('fields') or ''}",
        f"Preface:\n{_manuscript_text(outline.get('preface'))[:3000]}",
    ]
    for ch in chapters[:6]:
        parts.append(
            f"Chapter {ch.get('chapter_num') or ''}: {ch.get('chapter_title') or ''}\n"
            f"{str(ch.get('chapter_abstract') or '')[:800]}"
        )
    for ch in chapters[:3]:
        for sub in (ch.get("subchapters") or [])[:1]:
            parts.append(
                f"Section {sub.get('number') or ''} {sub.get('title') or ''}:\n"
                f"{str(sub.get('prose') or '')[:1200]}"
            )
    return "\n\n".join(parts)


def _book_source_parts(book: dict[str, Any]) -> list[Any]:
    ms = book.get("manuscript", {}) or {}
    outline = ms.get("outline", {}) or {}
    chapters = ms.get("chapters", []) or []
    return [outline.get("preface")] + [ch.get("chapter_abstract") for ch in chapters]


def _book_fallback_meta(book: dict[str, Any]) -> dict[str, Any]:
    ms = book.get("manuscript", {}) or {}
    outline = ms.get("outline", {}) or {}
    chapters = ms.get("chapters", []) or []
    preface = _manuscript_text(outline.get("preface"))
    findings = _sentences_from_parts([ch.get("chapter_abstract") for ch in chapters])[:5]
    summary = " ".join(preface.split()[:250]).strip()
    fields = [f.strip() for f in str(book.get("fields") or "").split(",") if f.strip()]
    return {
        "summary": summary,
        "key_findings": findings[:7],
        "sciences_impacted": fields[:8],
        "source": "fallback",
    }


def get_or_generate_zenodo_book_meta(pattern_id: int, book: dict[str, Any]) -> dict[str, Any]:
    outline = book.get("manuscript", {}).get("outline", {}) or {}
    signature = {
        "generated_at": str(book.get("generated_at") or ""),
        "title": str(outline.get("book_title") or ""),
    }
    cached = _get_note(_META_KIND_BOOK, pattern_id)
    if (
        cached
        and cached.get("source") == "llm"
        and cached.get("signature") == signature
        and cached.get("summary")
        and cached.get("key_findings")
        and cached.get("sciences_impacted")
    ):
        return cached
    try:
        meta = _llm_meta(
            _book_context(book),
            "scholarly academic book (monograph)",
            _book_source_parts(book),
        )
    except Exception as ex:
        log.warning("Zenodo book metadata generation failed for pattern %s: %s", pattern_id, ex)
        return _book_fallback_meta(book)
    meta["signature"] = signature
    meta["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    _save_note(_META_KIND_BOOK, pattern_id, meta, status="generated")
    return meta


def _manuscript_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(_manuscript_text(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(_manuscript_text(v) for v in value)
    return ""


def _cited_numbers(article: dict[str, Any]) -> set[int]:
    text = _manuscript_text(article.get("manuscript") or {})
    cited: set[int] = set()
    for group in re.findall(r"\[([0-9,\s\-]+)\]", text):
        for part in group.split(","):
            part = part.strip()
            if part.isdigit():
                cited.add(int(part))
            elif re.match(r"^\d+\s*-\s*\d+$", part):
                start, end = [int(x) for x in part.split("-", 1)]
                if 0 < start <= end <= 500:
                    cited.update(range(start, end + 1))
    return cited


def _is_sentinel_corpus_reference(ref: str) -> bool:
    text = str(ref or "").strip()
    if re.match(r"^Sentinel\b[^.]*Corpus\.", text):
        return True
    if "Sentinel Scientific Knowledge Library" in text:
        return True
    return False


def _is_malformed_reference(ref: str) -> bool:
    """Drop references whose author field is a broken run of initials."""
    text = str(ref or "").strip()
    head = text.split("(", 1)[0]
    if len(head) > 120:
        return True
    # Four or more initials in a row, e.g. "Zhang, B. B. Q. L. N."
    # or "Driscoll, B. B. C. L. K." (broken PDF author parsing).
    if re.search(r"(?:\b[A-ZÜÖÄ]\.\s+){3,}[A-ZÜÖÄ]\.", head):
        return True
    return len(re.findall(r"\b[A-ZÜÖÄ]\.", head)) > 12


def _clean_reference(ref: str) -> str:
    text = str(ref or "").strip()
    text = re.sub(r"\s*/api/skill-review/documents/\d+/download\s*$", "", text)
    text = re.sub(r"\s*https?://(?:127\.0\.0\.1|localhost)(?::\d+)?/\S+\s*$", "", text)
    text = text.replace(" SMi Sentinel Domains.", "")
    text = re.sub(r",\s*,+", ",", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def build_reference_list(article: dict[str, Any]) -> list[str]:
    """Alphabetical references that are cited in the article and not Sentinel Corpus entries."""
    bib = article.get("bibliography") or []
    cited = _cited_numbers(article)
    selected: list[str] = []
    seen: set[str] = set()
    for idx, item in enumerate(bib, start=1):
        if isinstance(item, dict):
            raw = str(item.get("full_reference") or item.get("title") or "")
        else:
            raw = str(item or "")
        if cited and idx not in cited:
            continue
        if _is_sentinel_corpus_reference(raw) or _is_malformed_reference(raw):
            continue
        cleaned = _clean_reference(raw)
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        selected.append(cleaned)
    selected.sort(key=lambda r: re.sub(r"^[^A-Za-z0-9]+", "", r).casefold())
    return selected


def _article_title(article: dict[str, Any]) -> str:
    plan = article.get("manuscript", {}).get("plan", {}) or {}
    title = str(plan.get("article_title") or "").strip()
    subtitle = str(plan.get("subtitle") or "").strip()
    if subtitle and subtitle.casefold() not in title.casefold():
        return f"{title}: {subtitle}".strip(": ")
    return title


def _book_title(book: dict[str, Any]) -> str:
    outline = book.get("manuscript", {}).get("outline", {}) or {}
    title = str(outline.get("book_title") or "").strip()
    subtitle = str(outline.get("book_subtitle") or "").strip()
    if subtitle and subtitle.casefold() not in title.casefold():
        return f"{title}: {subtitle}".strip(": ")
    return title


def _zenodo_lines(title: str, meta: dict[str, Any], references: list[str], summary_label: str) -> str:
    lines: list[str] = [
        f"Resource type: {ZENODO_RESOURCE_TYPE}",
        f"ORCID: {ZENODO_ORCID}",
        f"Family Name: {ZENODO_FAMILY_NAME}",
        f"Name: {ZENODO_GIVEN_NAME}",
        f"Title: {title}",
        "",
        summary_label,
        str(meta.get("summary") or "").strip(),
        "",
        "Key Findings:",
    ]
    lines.extend(f"- {item}" for item in (meta.get("key_findings") or []))
    lines.extend(["", "Sciences Impacted:"])
    lines.extend(f"- {item}" for item in (meta.get("sciences_impacted") or []))
    lines.extend(["", "List of references:"])
    lines.extend(f"{idx}. {ref}" for idx, ref in enumerate(references, start=1))
    lines.append("")
    return "\n".join(lines)


def build_zenodo_text(pattern_id: int, article: dict[str, Any]) -> str:
    try:
        from .victus_publication_gate import assert_publication_cleared
        from .scholarly_article import render_scholarly_article_html
        assert_publication_cleared(str(pattern_id), render_scholarly_article_html(article, include_stamp=False))
    except ImportError:  # pragma: no cover
        pass
    meta = get_or_generate_zenodo_meta(pattern_id, article)
    references = build_reference_list(article)
    return _zenodo_lines(_article_title(article), meta, references, "250 Word Summary of the Article:")


def build_book_zenodo_text(pattern_id: int, book: dict[str, Any]) -> str:
    try:
        from .victus_publication_gate import assert_publication_cleared
        from .scholarly_book import render_scholarly_book_html
        assert_publication_cleared(str(pattern_id), render_scholarly_book_html(book, include_stamp=False))
    except ImportError:  # pragma: no cover
        pass
    meta = get_or_generate_zenodo_book_meta(pattern_id, book)
    references = build_reference_list(book)
    return _zenodo_lines(_book_title(book), meta, references, "250 Word Summary of the Book:")
