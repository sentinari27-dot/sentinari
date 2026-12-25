"""Shared APA 7 display helpers for Pattern Discovery publications."""
from __future__ import annotations

import html
import re
from typing import Any


def _year(entry: dict[str, Any]) -> str:
    value = str(entry.get("published_date") or entry.get("year") or entry.get("full_reference") or "")
    match = re.search(r"\b(?:19|20)\d{2}\b", value)
    return match.group(0) if match else "n.d."


def _author(entry: dict[str, Any]) -> str:
    raw = str(entry.get("authors") or "").strip()
    if raw:
        names = [x.strip().strip(".,") for x in re.split(r"\s*(?:;|\band\b|&)\s*", raw, flags=re.I) if x.strip()]
        if names:
            surnames = []
            for name in names:
                # APA metadata is commonly stored either "Surname, Given" or "Given Surname".
                surnames.append(name.split(",", 1)[0].strip() if "," in name else name.split()[-1])
            if len(surnames) == 1:
                return surnames[0]
            if len(surnames) == 2:
                return f"{surnames[0]} & {surnames[1]}"
            return f"{surnames[0]} et al."
    ref = str(entry.get("full_reference") or "")
    # APA reference entries begin with an author or organization before (year).
    match = re.match(r"\s*(.+?)\s*\((?:19|20)\d{2}\)\.", re.sub(r"<[^>]+>", "", ref))
    if match:
        head = re.sub(r"\s+", " ", match.group(1)).strip(" .")
        if head and not head.startswith("http"):
            return head.split(",", 1)[0].strip()
    title = str(entry.get("title") or "")
    return f"{title[:40].rstrip()}…" if title else "Source"


def citation_text(entry: dict[str, Any]) -> str:
    return f"{_author(entry)}, {_year(entry)}"


def replace_numeric_citation_links(markup: str, bibliography: list[dict[str, Any]]) -> str:
    """Render legacy [n] citation anchors as APA author–date citations."""
    by_num = {int(item.get("_citation_num") or i): item for i, item in enumerate(bibliography, 1)}
    anchor = re.compile(r"<a\b[^>]*href=['\"]#bib-item-(\d+)['\"][^>]*>\[\d+\]</a>", re.I)
    def replace(match: re.Match[str]) -> str:
        number = int(match.group(1))
        item = by_num.get(number)
        if not item:
            return ""
        label = html.escape(citation_text(item))
        return f"<a class='inline-cite' href='#bib-item-{number}'>({label})</a>"
    return anchor.sub(replace, markup)


def replace_numeric_citations(text: str, bibliography: list[dict[str, Any]]) -> str:
    by_num = {int(item.get("_citation_num") or i): item for i, item in enumerate(bibliography, 1)}
    def replace(match: re.Match[str]) -> str:
        item = by_num.get(int(match.group(1)))
        return f"({citation_text(item)})" if item else ""
    return re.sub(r"\[(\d+)\]", replace, str(text or ""))


def sort_references(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda item: (_author(item).casefold(), _year(item), str(item.get("title") or "").casefold()))
