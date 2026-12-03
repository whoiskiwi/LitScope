"""
routers/search.py — Semantic search endpoint
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional

from litscope.searcher import search, MAX_RESULTS
from litscope.config import JOURNAL_SHORTS

router = APIRouter(prefix="/api/search", tags=["search"])


class SearchRequest(BaseModel):
    query:           str
    top_k:           int  = 10
    offset:          int  = 0
    only_behavioral: bool = False
    year_min:        Optional[int] = None
    year_max:        Optional[int] = None
    journals:        Optional[list[str]] = None


def _run(query, top_k, offset, only_behavioral, year_min, year_max, journals):
    query = query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    if not 1 <= top_k <= 50:
        raise HTTPException(status_code=400, detail="top_k must be between 1 and 50")
    if not 0 <= offset < MAX_RESULTS:
        raise HTTPException(status_code=400, detail=f"offset must be between 0 and {MAX_RESULTS - 1}")
    unknown = sorted(set(journals or []) - set(JOURNAL_SHORTS))
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown journal(s): {', '.join(unknown)}. Valid: {', '.join(JOURNAL_SHORTS)}",
        )

    found = search(
        query=query, top_k=top_k, offset=offset, only_behavioral=only_behavioral,
        year_min=year_min, year_max=year_max, journals=journals or None,
    )
    return {"query": query, "offset": offset, **found}


@router.post("")
def semantic_search(req: SearchRequest):
    return _run(req.query, req.top_k, req.offset, req.only_behavioral,
                req.year_min, req.year_max, req.journals)


@router.get("")
def semantic_search_get(
    q:               str           = Query(..., description="Natural language query"),
    top_k:           int           = Query(10, ge=1, le=50),
    offset:          int           = Query(0, ge=0),
    only_behavioral: bool          = Query(False),
    year_min:        Optional[int] = Query(None),
    year_max:        Optional[int] = Query(None),
    journals:        Optional[str] = Query(None, description="Comma-separated short names, e.g. MISQ,EJIS"),
):
    journal_list = [j.strip() for j in journals.split(",") if j.strip()] if journals else None
    return _run(q, top_k, offset, only_behavioral, year_min, year_max, journal_list)
