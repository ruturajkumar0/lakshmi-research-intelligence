"""Query intelligence: field-operator parsing, biomedical synonyms, spellcheck, and snippet highlighting."""
import difflib
import re
from typing import Any

BIOMEDICAL_SYNONYMS: dict[str, list[str]] = {
    "crispr": ["cas9", "gene editing", "genome editing"],
    "heart attack": ["myocardial infarction", "acute coronary syndrome"],
    "myocardial infarction": ["heart attack", "coronary thrombosis"],
    "cancer": ["neoplasm", "carcinoma", "malignancy", "tumor"],
    "tumor": ["neoplasm", "cancer", "oncology"],
    "mrna": ["messenger rna"],
    "lnp": ["lipid nanoparticle", "lipid nanoparticles"],
    "lipid nanoparticle": ["lnp", "liposomal delivery"],
    "diabetes": ["diabetes mellitus", "hyperglycemia", "insulin resistance"],
    "alzheimer": ["alzheimer disease", "amyloid beta", "tauopathy"],
    "stroke": ["cerebrovascular accident", "ischemic stroke"],
    "covid": ["sars-cov-2", "covid-19"],
    "immunotherapy": ["checkpoint inhibitor", "car-t", "immune checkpoint"],
    "antibiotic": ["antimicrobial", "antibacterial"],
    "machine learning": ["deep learning", "neural network", "artificial intelligence"],
    "deep learning": ["neural network", "machine learning"],
    "biomarker": ["biological marker", "prognostic marker"],
    "hypertension": ["high blood pressure"],
}

SCHOLARLY_VOCAB: list[str] = sorted({
    "crispr", "cas9", "gene", "editing", "genome", "cancer", "oncology", "carcinoma",
    "neoplasm", "tumor", "immunotherapy", "checkpoint", "inhibitor", "mrna", "vaccine",
    "lipid", "nanoparticle", "nanoparticles", "delivery", "myocardial", "infarction",
    "cardiovascular", "diabetes", "insulin", "hyperglycemia", "alzheimer", "parkinson",
    "stroke", "ischemic", "covid", "coronavirus", "biomarker", "proteomics", "genomics",
    "transcriptomics", "metagenomics", "sequencing", "clinical", "randomized", "trial",
    "meta-analysis", "systematic", "review", "machine", "learning", "deep", "neural",
    "protein", "folding", "alphafold", "antibody", "monoclonal", "therapeutics",
    "pharmacokinetics", "toxicology", "microbiome", "inflammation", "cytokine",
    "stem", "cell", "organoid", "biotechnology", "bioinformatics", "epidemiology",
})


def parse_scholarly_query(raw_query: str) -> dict[str, Any]:
    """Parse field operators (title:, author:, journal:, doi:, year:, lang:) and exact phrases."""
    text = (raw_query or "").strip()
    field_filters: dict[str, Any] = {}
    remaining = text

    # Extract doi:10.xxx/...
    doi_m = re.search(r"\bdoi:(\S+)", remaining, re.I)
    if doi_m:
        field_filters["doi"] = doi_m.group(1).strip('"\'')
        remaining = remaining[:doi_m.start()] + " " + remaining[doi_m.end():]

    # Extract year:YYYY-YYYY or year:YYYY
    yr_m = re.search(r"\byear:(\d{4})(?:-(\d{4}))?\b", remaining, re.I)
    if yr_m:
        field_filters["year_from"] = int(yr_m.group(1))
        field_filters["year_to"] = int(yr_m.group(2) or yr_m.group(1))
        remaining = remaining[:yr_m.start()] + " " + remaining[yr_m.end():]

    # Extract title:"..." or title:word
    for field in ("title", "author", "journal", "lang"):
        pat = rf'\b{field}:(?:"([^"]+)"|(\S+))'
        m = re.search(pat, remaining, re.I)
        if m:
            val = (m.group(1) or m.group(2) or "").strip()
            if val:
                field_filters[field] = val
            remaining = remaining[:m.start()] + " " + remaining[m.end():]

    # Extract exact quoted phrases
    exact_phrases = re.findall(r'"([^"]+)"', remaining)
    clean_terms = " ".join(remaining.split()).strip()
    if not clean_terms and field_filters.get("title"):
        clean_terms = field_filters["title"]

    is_nl = bool(re.match(r"^(what|how|why|when|which|are|is|do|does|can|compare|summarize|find)\b", text, re.I)) or len(text.split()) >= 7

    return {
        "raw_query": raw_query,
        "clean_terms": clean_terms,
        "field_filters": field_filters,
        "exact_phrases": exact_phrases,
        "is_natural_language": is_nl,
    }


def expand_biomedical_synonyms(query: str) -> list[str]:
    """Return biomedical synonyms matching the query without mutating original terms."""
    q_low = (query or "").lower()
    expansions: list[str] = []
    for key, syns in BIOMEDICAL_SYNONYMS.items():
        if re.search(rf"\b{re.escape(key)}\b", q_low):
            for s in syns:
                if s not in q_low and s not in expansions:
                    expansions.append(s)
    return expansions[:4]


def suggest_spelling(query: str, extra_vocab: list[str] | None = None) -> str | None:
    """Suggest a spelling correction if any token closely matches scholarly vocabulary."""
    tokens = re.findall(r"[A-Za-z][A-Za-z\-]{2,}", query or "")
    if not tokens:
        return None
    vocab = set(SCHOLARLY_VOCAB)
    if extra_vocab:
        vocab.update(w.lower() for w in extra_vocab if len(w) > 2)
    vocab_list = list(vocab)

    changed = False
    corrected_tokens: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in vocab or low in ("and", "not", "the", "for", "with", "from", "into", "about"):
            corrected_tokens.append(tok)
            continue
        matches = difflib.get_close_matches(low, vocab_list, n=1, cutoff=0.78)
        if matches and matches[0] != low:
            corrected_tokens.append(matches[0])
            changed = True
        else:
            corrected_tokens.append(tok)

    if not changed:
        return None
    return " ".join(corrected_tokens)


def extract_highlighted_snippet(abstract: str, query_terms: list[str], max_len: int = 240) -> dict[str, Any]:
    """Extract the most relevant abstract window and list matched terms for UI highlighting."""
    if not abstract:
        return {"snippet": "", "matched_terms": []}
    clean_terms = [t.strip().lower() for t in query_terms if len(t.strip()) >= 2]
    matched = [t for t in clean_terms if re.search(rf"\b{re.escape(t)}", abstract, re.I)]

    if not matched or len(abstract) <= max_len:
        snip = abstract[:max_len] + ("..." if len(abstract) > max_len else "")
        return {"snippet": snip, "matched_terms": matched}

    # Find first occurrence of the strongest matched term and center window
    first_pos = len(abstract)
    for t in matched:
        m = re.search(rf"\b{re.escape(t)}", abstract, re.I)
        if m and m.start() < first_pos:
            first_pos = m.start()

    start = max(0, first_pos - 60)
    if start > 0:
        space = abstract.find(" ", start)
        if space != -1 and space < first_pos:
            start = space + 1
    end = min(len(abstract), start + max_len)
    snip = ("..." if start > 0 else "") + abstract[start:end].strip() + ("..." if end < len(abstract) else "")
    return {"snippet": snip, "matched_terms": matched}


def generate_related_queries(query: str, works: list[dict[str, Any]]) -> list[str]:
    """Generate genuine related research queries from retrieved topics and keywords."""
    base = (query or "").strip()
    related: list[str] = []
    seen = {base.lower()}

    for w in works[:12]:
        topic = (w.get("primary_topic") or {}).get("display_name")
        if topic and topic.lower() not in seen:
            seen.add(topic.lower())
            related.append(topic)
        for kw in (w.get("keywords") or [])[:3]:
            if kw and kw.lower() not in seen and len(kw) > 3:
                seen.add(kw.lower())
                related.append(f"{base} {kw}" if base and kw.lower() not in base.lower() else kw)
        if len(related) >= 6:
            break
    return related[:6]
