#NOTES
This patch was based on pattern 632 but I believe it will have merrit accross the entire rd_paper.py

1. Fix "Global plications" Typo (_pestel_field_key in rd_paper.py, around line 274)

When the model occasionally outputs "global_plications" instead of "global_implications", _pestel_field_key left it unmapped. Update _pestel_field_key to catch both:

##PYTHON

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

##NOTES

Clean Up Hyphenated & Concatenated Filenames in References (_clean_apa_title in rd_paper.py, around line 183)

Replace _clean_apa_title so hyphenated slugs (Durability-of-hiv-viral-suppression...) and concatenated CamelCase filenames (Southafricasaitrajectory...) convert cleanly into readable sentence-case titles:


##PYTHON

def _clean_apa_title(raw_title: str) -> str:
    t = re.sub(r"\.[a-z0-9]{2,4}$", "", str(raw_title or "").strip())
    # Strip PubMed / arXiv / Zenodo trailing IDs like -pm42526466
    t = re.sub(r"[-_](?:pm|arxiv|oai)\d+$", "", t, flags=re.IGNORECASE)
    had_slug = "_" in t or (t.count("-") >= 2 and " " not in t)
    if had_slug:
        t = re.sub(r"[-_]+", " ", t)
    # Split CamelCase if concatenated without spaces (e.g. SouthAfricasAITrajectory)
    if " " not in t and len(t) > 14:
        t = re.sub(r"([a-z])([A-Z])", r"\1 \2", t)
        t = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", t)
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return "Untitled work"
    letters = [c for c in t if c.isalpha()]
    upper_ratio = sum(1 for c in letters if c.isupper()) / max(1, len(letters))
    if had_slug or upper_ratio > 0.6:
        proper = {
            "south", "africa", "african", "russia", "russian", "china", "chinese",
            "europe", "european", "india", "indian", "america", "american", "united",
            "states", "ukraine", "ukrainian", "sentinari", "lancet", "unesco", "zeno",
        }
        out: list[str] = []
        cap_next = True
        for i, w in enumerate(t.split()):
            core = re.sub(r"[^A-Za-z0-9&]", "", w)
            if core.isupper() and 2 <= len(core) <= 5 and core.lower() not in {"the", "and", "for", "with", "from"}:
                nw = w
            elif i == 0 or cap_next or core.lower() in proper:
                nw = w[:1].upper() + w[1:].lower() if w else w
            else:
                nw = w.lower()
            out.append(nw)
            cap_next = w.endswith((":", "?", "!", "."))
        return " ".join(out)
    return t[0].upper() + t[1:]


##NOTES

Keep Out General NGO Grant News (_is_topic_compatible & _gather_comprehensive_sources in rd_paper.py, around lines 256 and 485)

Treat "south africa" as one geographic phrase rather than two separate keywords ("south" + "africa"), and require at least one core subject keyword (like artificial, intelligence, education, qualifications, economy, business) in addition to any geographic match:

##PYTHON

def _is_topic_compatible(query_tokens: list[str], title: str, text: str) -> bool:
    """Require at least one non-geographic subject keyword match and block unrelated news/warfare noise."""
    if not query_tokens:
        return True
    hay = f"{title} {text}".lower()
    noise_terms = (
        "missile", "directed energy", "unmanned aircraft", "drone swarm", "battlespace",
        "cyber weapon", "electronic warfare", "fundsforngos", "who funds the night shift",
        "who will fund toilets", "community crèche", "shelters for survivors",
    )
    if any(m in hay for m in noise_terms) and not any(m in " ".join(query_tokens) for m in noise_terms):
        return False
    geo_tokens = {"south", "africa", "african", "global", "national", "international"}
    subject_tokens = [t for t in query_tokens if t not in geo_tokens]
    if subject_tokens:
        return any(tok in hay for tok in subject_tokens)
    return any(tok in hay for tok in query_tokens)

##NOTES
(Also bump report_synthesis_version = 19 and "report_version": 20 in rd_paper.py before restarting your server.)