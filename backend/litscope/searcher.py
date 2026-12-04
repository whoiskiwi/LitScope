"""
searcher.py — Semantic search over the paper corpus.

Papers are ranked by pure cosine similarity between the query and each paper's
(title + abstract) embedding, both encoded with SEARCH_MODEL. Filters (year range,
journals, behavioral only) narrow the candidate set before ranking, so filtered
results are exact rather than post-filtered from a fixed top-k.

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
from litscope.config import CLASSIFIED_CSV, EMBEDDINGS_FILE, SEARCH_MODEL, SEARCH_QUERY_PREFIX

MAX_RESULTS = 100   # deepest rank reachable through offset + top_k

_model      = None
_embeddings = None   # shape: (N, dim) float32, rows unit-normalised at load
_df         = None   # aligned row-by-row with _embeddings
_lock       = threading.Lock()


def _load():
    global _model, _embeddings, _df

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

            _df         = df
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


def search(
    query:           str,
    top_k:           int        = 10,
    offset:          int        = 0,
    only_behavioral: bool       = False,
    year_min:        int | None = None,
    year_max:        int | None = None,
    journals:        list[str] | None = None,
) -> dict:
    """
    Return papers ranked by similarity to the query, after applying filters.

    Args:
        query:           Natural language query from user.
        top_k:           Number of results to return.
        offset:          Rank to start from, for paging. offset + top_k is capped
                         at MAX_RESULTS.
        only_behavioral: Restrict to papers classified as behavioral.
        year_min/max:    Inclusive publication-year bounds.
        journals:        Journal short names (e.g. ["MISQ", "EJIS"]); None = all.

    Returns:
        {"total": papers matching the filters, "results": [paper dicts]}.
    """
    _load()

    mask = np.ones(len(_df), dtype=bool)
    if only_behavioral:
        mask &= (_df["is_behavioral"] == True).values
    if year_min is not None:
        mask &= (_df["year"] >= year_min).values
    if year_max is not None:
        mask &= (_df["year"] <= year_max).values
    if journals:
        mask &= _df["journal"].isin(journals).values

    candidates = np.flatnonzero(mask)
    end = min(offset + top_k, MAX_RESULTS, len(candidates))
    if offset >= end:
        return {"total": len(candidates), "results": []}

    query_vec = _model.encode(SEARCH_QUERY_PREFIX + query, convert_to_numpy=True,
                              normalize_embeddings=True).astype("float32")
    sims = (_embeddings @ query_vec)[candidates]

    top = np.argpartition(-sims, end - 1)[:end]       # unordered best `end`
    top = top[np.argsort(-sims[top])][offset:end]     # ordered, then paged

    results = []
    for i in top:
        row = _df.iloc[candidates[i]]
        results.append({
            "title":         _native(row.get("title")),
            "abstract":      _native(row.get("abstract")),
            "year":          _native(row.get("year")),
            "venue":         _native(row.get("venue")),
            "journal":       _native(row.get("journal")),
            "authors":       _native(row.get("authors")),
            "doi":           _native(row.get("doi")),
            "url":           _native(row.get("url")),
            "platform":      _native(row.get("platform")),
            "is_behavioral": _native(row.get("is_behavioral")),
            "theories_used": _native(row.get("theories_used")),
            "confidence":    _native(row.get("confidence")),
            "reason":        _native(row.get("reason")),
            "similarity":    round(float(sims[i]), 4),
            "ai_labels":     labels.for_row(candidates[i]),    # None unless the paper has AI labels
        })

    return {"total": len(candidates), "results": results}
