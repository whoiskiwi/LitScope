"""
routers/labels.py — Browse the papers that carry AI labels, filtered by label
"""

from fastapi import APIRouter, HTTPException, Query

from litscope import labels

router = APIRouter(prefix="/api/labels", tags=["labels"])


def _parse(f: str) -> dict:
    """"method.design:survey_study,is_topic:platforms_ecommerce" -> {facet: {values}}"""
    valid, selected, bad = labels.valid_values(), {}, []
    for part in filter(None, (p.strip() for p in f.split(","))):
        facet, _, value = part.partition(":")
        if value in valid.get(facet, ()):
            selected.setdefault(facet, set()).add(value)
        else:
            bad.append(part)
    if bad:
        raise HTTPException(status_code=400, detail=f"Unknown label(s): {', '.join(bad)}")
    return selected


@router.get("")
def browse_labelled(
    f:      str = Query("", description="facet:value pairs, comma-separated"),
    offset: int = Query(0, ge=0),
    limit:  int = Query(20, ge=1, le=50),
):
    if not labels.available():
        raise HTTPException(status_code=404, detail="No labels are available on this server")
    return labels.browse(_parse(f), offset=offset, limit=limit)
