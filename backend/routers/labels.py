"""
routers/labels.py — The AI label filters, with how many papers each would leave
"""

from typing import Optional

from fastapi import APIRouter, Query

from litscope import labels
from litscope.searcher import behavioral_rows, filtered_rows
from routers.search import parse_labels

router = APIRouter(prefix="/api/labels", tags=["labels"])


@router.get("/facets")
def label_facets(
    labels_: str           = Query("", alias="labels", description="facet:value pairs, comma-separated"),
    year_min: Optional[int] = Query(None),
    year_max: Optional[int] = Query(None),
    journals: Optional[str] = Query(None, description="Comma-separated short names"),
):
    """Facets and values with counts under the current journal/year filters and label picks.
    `meta` describes the labelled pilot; it is null if no label file is installed."""
    selected = parse_labels(labels_.split(","))
    journal_list = [j.strip() for j in journals.split(",") if j.strip()] if journals else None
    allowed = filtered_rows(year_min, year_max, journal_list)
    return labels.facet_counts(selected, allowed, behavioral_rows())
