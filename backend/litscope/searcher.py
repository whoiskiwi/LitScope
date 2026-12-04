"""
searcher.py — Semantic search over the paper corpus.

Papers are ranked by pure cosine similarity between the query and each paper's
(title + abstract) embedding, both encoded with SEARCH_MODEL. Filters (year range,
journals, behavioral only) narrow the candidate set before ranking, so filtered
results are exact rather than post-filtered from a fixed top-k. A paper stored twice
(papers_clean.csv duplicate_of) is shown once, under the copy kept, ranked by whichever of
its two copies matches the query better (their titles and abstract formatting differ).

The additive score boosts this module used to apply (behavioral +0.12, theory
match +0.08) were removed after evaluation on the unbiased gold set
(backend/data/eval/RESULTS.md):
    pure similarity          nDCG@10 = 0.840
    + behavioral + theory    nDCG@10 = 0.336
Run scripts/check_search_quality.py after any change to the ranking.
"""

import os
import threading
import numpy as np
import pandas as pd
from litscope import labels
from litscope.cleaning import clean_title
from litscope.storage import duplicate_copies
from litscope.config import CLASSIFIED_CSV, EMBEDDINGS_FILE, SEARCH_MODEL, SEARCH_QUERY_PREFIX

MAX_RESULTS = 100   # deepest rank reachable through offset + top_k

_model      = None
_embeddings = None   # shape: (N, dim) float32, rows unit-normalised at load
_df         = None   # aligned row-by-row with _embeddings
_paper      = None   # row -> row of the copy kept, for papers stored twice
_behavioral = None   # kept rows of papers the earlier classifier marked behavioral
_lock       = threading.Lock()


def _load():
    global _model, _embeddings, _df, _paper

    if _model is not None and _embeddings is not None:
        return

    with _lock:   # concurrent first requests must not load the model twice
        if _model is None:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(SEARCH_MODEL)

        if _embeddings is None:
            if not os.path.exists(EMBEDDINGS_FILE):
                raise FileNotFoundError(
                    f"Embeddings file not found: {EMBEDDINGS_FILE}\n"
                    "Run scripts/encode_corpus.py to generate it."
                )
            emb = np.load(EMBEDDINGS_FILE).astype("float32")
            emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-9

            df = pd.read_csv(CLASSIFIED_CSV)
            if len(df) != emb.shape[0]:
                raise ValueError(
                    f"Row count mismatch: CSV has {len(df)} rows but "
                    f"embeddings has {emb.shape[0]} vectors."
                )
            df["journal"] = df["platform"].str.split(" / ").str[-1]   # "AIS / MISQ" → "MISQ"

            paper = np.arange(len(df))          # row -> row of the copy kept (itself if unique)
            for r, k in duplicate_copies().items():
                paper[r] = k

            _df         = df
            _paper      = paper
            _embeddings = emb   # assigned last: the fast path above checks it


def warm_up():
    """Load the model and corpus and run one query, so the first user search is fast."""
    _load()
    _model.encode("warm up", convert_to_numpy=True)


def status() -> dict:
    """Readiness info for the health endpoint. Never triggers a load."""
    ready = _model is not None and _embeddings is not None
    return {
        "ready":  ready,
        "model":  SEARCH_MODEL,
        "papers": int(_embeddings.shape[0]) if ready else None,
    }


def _native(val):
    """Convert numpy scalar types to native Python for JSON serialization."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    if isinstance(val, np.integer):
        return int(val)
    if isinstance(val, np.floating):
        return float(val)
    if isinstance(val, np.bool_):
        return bool(val)
    return val


def _filter_mask(only_behavioral=False, year_min=None, year_max=None, journals=None, rows=None):
    mask = np.ones(len(_df), dtype=bool)
    if only_behavioral:
        mask &= (_df["is_behavioral"] == True).values
    if year_min is not None:
        mask &= (_df["year"] >= year_min).values
    if year_max is not None:
        mask &= (_df["year"] <= year_max).values
    if journals:
        mask &= _df["journal"].isin(journals).values
    if rows is not None:                         # a paper's duplicate copy goes with it
        keep = np.zeros(len(_df), dtype=bool)
        keep[list(rows)] = True
        keep |= np.isin(_paper, list(rows))
        mask &= keep
    return mask


def _one_per_paper(order):
    """Keep the first row of each paper in `order` (rows best first), as the paper's kept row."""
    papers = _paper[order]
    _, first = np.unique(papers, return_index=True)
    return papers[np.sort(first)]


def behavioral_rows() -> set:
    """Papers (as their kept row) the earlier behavioral classifier marked behavioral in either copy."""
    global _behavioral
    _load()
    if _behavioral is None:
        _behavioral = set(np.unique(_paper[(_df["is_behavioral"] == True).values]).tolist())
    return _behavioral


def filtered_rows(year_min=None, year_max=None, journals=None) -> set:
    """Papers (as their kept row) passing the year and journal filters, for label counts."""
    _load()
    mask = _filter_mask(year_min=year_min, year_max=year_max, journals=journals)
    return set(np.unique(_paper[mask]).tolist())


def search(
    query:           str | None,
    top_k:           int        = 10,
    offset:          int        = 0,
    only_behavioral: bool       = False,
    year_min:        int | None = None,
    year_max:        int | None = None,
    journals:        list[str] | None = None,
    rows:            set[int] | None = None,
) -> dict:
    """
    Return papers ranked by similarity to the query, after applying filters. Without a
    query (browsing by label), the papers passing the filters are listed newest first.

    Args:
        query:           Natural language query from user, or None to browse.
        top_k:           Number of results to return.
        offset:          Rank to start from, for paging. With a query, offset + top_k is
                         capped at MAX_RESULTS.
        only_behavioral: Restrict to papers classified as behavioral (earlier classifier).
        year_min/max:    Inclusive publication-year bounds.
        journals:        Journal short names (e.g. ["MISQ", "EJIS"]); None = all.
        rows:            Restrict to these rows (papers with the selected labels); None = all.

    Returns:
        {"total": papers matching the filters, "results": [paper dicts]}.
    """
    _load()

    candidates = np.flatnonzero(_filter_mask(only_behavioral, year_min, year_max, journals, rows))
    total = len(np.unique(_paper[candidates]))

    if not query:
        papers = np.unique(_paper[candidates])
        order = papers[np.lexsort((_df["title"].values[papers].astype(str),
                                   -_df["year"].fillna(0).values[papers]))]
        return {"total": total, "results": [_result(r, None) for r in order[offset:offset + top_k]]}

    end = min(offset + top_k, MAX_RESULTS, total)
    if offset >= end:
        return {"total": total, "results": []}

    query_vec = _model.encode(SEARCH_QUERY_PREFIX + query, convert_to_numpy=True,
                              normalize_embeddings=True).astype("float32")
    sims = _embeddings[candidates] @ query_vec

    # A paper stored twice ranks by its better-matching copy and is shown once, as the kept copy.
    best = np.full(len(_df), -np.inf, dtype="float32")
    np.maximum.at(best, _paper[candidates], sims)
    papers = _one_per_paper(candidates[np.argsort(-sims, kind="stable")])[offset:end]
    return {"total": total, "results": [_result(r, best[r]) for r in papers]}


def _result(r, similarity) -> dict:
    row = _df.iloc[r]
    return {
        "title":         clean_title(row.get("title")),     # without MISQ's footnote marker ("…Model1")
        "abstract":      _native(row.get("abstract")),
        "year":          _native(row.get("year")),
        "venue":         _native(row.get("venue")),
        "journal":       _native(row.get("journal")),
        "authors":       _native(row.get("authors")),
        "doi":           _native(row.get("doi")),
        "url":           _native(row.get("url")),
        "platform":      _native(row.get("platform")),
        "is_behavioral": True if r in behavioral_rows() else _native(row.get("is_behavioral")),
        "theories_used": _native(row.get("theories_used")),
        "confidence":    _native(row.get("confidence")),
        "reason":        _native(row.get("reason")),
        "similarity":    None if similarity is None else round(float(similarity), 4),
        "ai_labels":     labels.for_row(r),    # None unless the paper has AI labels
    }
