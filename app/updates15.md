I see the two exact reasons why the UI (New Patterns workspace) now shows zero sources and why Gemma seems restricted to very few sources:

1. Why the UI (New Patterns Workspace) Shows Zero Sources & Gemma Is Restricted

1. Strict unique_tokens Filtering Blocked Valid Sources:
	• Look at _gather_comprehensive_sources (lines 480–486 of your rd_paper.py):python
stopwords = { ..., "artificial", "intelligence" }
Use code with caution.
Because "artificial" and "intelligence" were added to stopwords, and _is_topic_compatible requires hits >= min(2, len(query_tokens)), any document in your library about Artificial Intelligence or South Africa alone (or Business Competitiveness alone) only matched 1 token ("south" or "africa" or "business" or "economy") and was rejected before Gemma ever saw it!
2. Why the UI Workspace Card Shows 0 Sources (patterns.py):
	• In patterns.py (pattern_workspace), the UI reads from the SQLite table pattern_evidence. When you cleaned up Pattern #631's military rows, pattern_evidence became empty (0 rows), and rd_paper.py never writes its newly discovered sources back into pattern_evidence for the UI card to display!


2. Two-Part Fix (Restores UI Source Chips + Gives Gemma Full Access to All Relevant Sources)


Fix A: Sync Discovered Sources Back to the UI (pattern_evidence) & Relax Over-Strict Filtering in rd_paper.py

In rd_paper.py, replace _is_topic_compatible and _gather_comprehensive_sources (lines 256–267 and lines 473–565) with this version, which:
• Allows single-anchor matches (hits >= 1) so Gemma receives all South African, AI, economic, business, and competitiveness documents in your library (while still blocking unrelated missile/warfare noise).
• Writes the matched sources into pattern_evidence inside advance_pattern_rd_stage so the New Patterns UI card displays every source Gemma used!

##PYTHON

def _is_topic_compatible(query_tokens: list[str], title: str, text: str) -> bool:
    """Allow any source matching at least 1 thesis keyword while blocking unrelated warfare/missile noise."""
    if not query_tokens:
        return True
    hay = f"{title} {text}".lower()
    military_terms = ("missile", "directed energy", "unmanned aircraft", "drone swarm", "battlespace", "cyber weapon", "electronic warfare")
    if any(m in hay for m in military_terms) and not any(m in " ".join(query_tokens) for m in military_terms):
        return False
    return any(tok in hay for tok in query_tokens)


##NOTES

And inside _gather_comprehensive_sources (lines 479–545 of rd_paper.py), keep "artificial" and "intelligence" in unique_tokens and lower the SQL threshold from >= 2 to >= 1 so Gemma sees the full corpus:


##PYTHON
    query_seed = f"{pattern.get('title') or ''} {pattern.get('statement') or ''}".strip()
    stopwords = {
        "with", "from", "that", "this", "discuss", "develop", "solution", "solutions", "analysis", "study", "paper",
        "research", "review", "thesis", "topic", "system", "impact", "global", "index", "report", "using", "based",
        "determine", "enhance", "become", "more", "into", "over", "their", "what", "version",
    }
    unique_tokens = list(dict.fromkeys(w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", query_seed) if w.lower() not in stopwords))[:8]


##NOTES
(Also change AND ({score_expr}) >= 2 to AND ({score_expr}) >= 1 on line 536 of rd_paper.py, and remove if len(ordered_keys) < 6 so it always pulls up to max_docs = 40 sources for Gemma!)

Fix B: Sync pattern_evidence in advance_pattern_rd_stage (rd_paper.py, around line 675)

Right before conn.commit() in advance_pattern_rd_stage, add these 10 lines so the New Patterns UI immediately lists all sources Gemma used:


##PYTHON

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


##NOTES


3. Why Gemma's Text Was Still Trimmed in Some Sections

Look at _evidence_scoped_prose (lines 345–363 of rd_paper.py):
• Even when Gemma writes a rich 5-sentence paragraph, if Gemma puts [1] at the end of sentence 3 instead of every single sentence, _evidence_scoped_prose deletes sentences 1, 2, 4, and 5 and prints "Uncited or unverified sentence(s) were omitted."
• Fix: If a paragraph already contains at least one valid [n] citation (any(c in allowed_source_nums for c in paragraph_cites)), keep the entire paragraph intact instead of deleting individual sentences inside it! Replace _evidence_scoped_prose (lines 345–363) with:

##PYTHON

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

##NOTES

Also update patterns.py (_execute_priority_queue_item) with the same >= 1 keyword match so newly seeded patterns immediately populate the UI source list on first creation?

