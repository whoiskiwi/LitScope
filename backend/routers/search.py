"""
routers/search.py — Semantic search endpoint, with optional filtering by AI label
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional

from litscope import labels as ai_labels
from litscope.searcher import search, behavioral_rows, MAX_RESULTS
from litscope.config import JOURNAL_SHORTS

router = APIRouter(prefix="/api/search", tags=["search"])


class SearchRequest(BaseModel):
    query:           str  = ""
    top_k:           int  = 10
    offset:          int  = 0
    only_behavioral: bool = False
    year_min:        Optional[int] = None
    year_max:        Optional[int] = None
    journals:        Optional[list[str]] = None
    labels:          Optional[list[str]] = None     # ["method.design:survey_study", ...]


def parse_labels(pairs, only_behavioral=False) -> dict:
    """["facet:value", ...] -> {facet: {values}}; "only behavioral" is the Behavioral label."""
    valid = ai_labels.valid_values()
    valid.setdefault(ai_labels.BEHAVIORAL[0], set()).add(ai_labels.BEHAVIORAL[1])
    selected, bad = {}, []
    for part in pairs or []:
        facet, _, value = part.strip().partition(":")
        if value in valid.get(facet, ()):
            selected.setdefault(facet, set()).add(value)
        elif part.strip():
            bad.append(part.strip())
    if bad:
        raise HTTPException(status_code=400, detail=f"Unknown label(s): {', '.join(bad)}")
    if only_behavioral:
        selected.setdefault(ai_labels.BEHAVIORAL[0], set()).add(ai_labels.BEHAVIORAL[1])
    return selected


def _run(query, top_k, offset, only_behavioral, year_min, year_max, journals, labels):
    query = (query or "").strip()
    selected = parse_labels(labels, only_behavioral)
    if not query and not selected:
        raise HTTPException(status_code=400, detail="Enter a query or pick at least one label")
    if not 1 <= top_k <= 50:
        raise HTTPException(status_code=400, detail="top_k must be between 1 and 50")
    if query and not 0 <= offset < MAX_RESULTS:
        raise HTTPException(status_code=400, detail=f"offset must be between 0 and {MAX_RESULTS - 1}")
    unknown = sorted(set(journals or []) - set(JOURNAL_SHORTS))
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown journal(s): {', '.join(unknown)}. Valid: {', '.join(JOURNAL_SHORTS)}",
        )

    rows = ai_labels.rows_matching(selected, behavioral_rows()) if selected else None
    found = search(
        query=query or None, top_k=top_k, offset=offset,
        year_min=year_min, year_max=year_max, journals=journals or None, rows=rows,
    )
    return {"query": query, "labels": sorted(f"{f}:{v}" for f, vs in selected.items() for v in vs),
            "offset": offset, **found}


@router.post("")
def semantic_search(req: SearchRequest):
    return _run(req.query, req.top_k, req.offset, req.only_behavioral,
                req.year_min, req.year_max, req.journals, req.labels)


@router.get("")
def semantic_search_get(
    q:               str           = Query("", description="Natural language query (optional when labels are given)"),
    top_k:           int           = Query(10, ge=1, le=50),
    offset:          int           = Query(0, ge=0),
    only_behavioral: bool          = Query(False, description="Same as the label research_tradition:behavioral"),
    year_min:        Optional[int] = Query(None),
    year_max:        Optional[int] = Query(None),
    journals:        Optional[str] = Query(None, description="Comma-separated short names, e.g. MISQ,EJIS"),
    labels:          str           = Query("", description="facet:value pairs, comma-separated"),
):
    journal_list = [j.strip() for j in journals.split(",") if j.strip()] if journals else None
    return _run(q, top_k, offset, only_behavioral, year_min, year_max, journal_list, labels.split(","))
