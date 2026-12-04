"""
labels.py — The AI labels shown on the site, and faceted browsing over the papers that have them.

Reads DISPLAY_LABELS (written by scripts/build_display_labels.py): papers keyed by row of
papers_classified.csv, each with the labels all three labelling models agreed on and the
abstract sentences they cited. If the file is missing the feature is simply off:
available() is False, for_row() returns None and search is unaffected.

Facets are shown in FACETS order; values within a facet in codebook order. Within a facet,
selected values combine with OR; across facets, with AND. Counts for a facet's values are
computed under the selections of the other facets, so each count says how many papers
picking that value would leave. Search (litscope/searcher.py) applies the selection; the
"Behavioral" label also takes in the earlier behavioral classifier's positive marks.
"""

import json
import os
import threading

from litscope.config import DISPLAY_LABELS

# (facet id, display name) in display order. "theory" is shown per paper, not filtered on.
FACETS = [
    ("is_topic",           "Research topic"),
    ("research_tradition", "Research tradition"),
    ("method.design",      "Research design"),
    ("method.data_source", "Data source"),
    ("method.analysis",    "Analysis method"),
    ("evidence_type",      "Evidence type"),
    ("research_focus",     "Research focus"),
    ("application_domain", "Application domain"),
    ("manipulation",       "Assigned conditions"),
]
_FACET_NAMES = dict(FACETS)
# The manipulation facet has one value, "yes", stored without a readable name.
_VALUE_NAMES = {("manipulation", "yes"): "Researcher-assigned conditions"}

_data  = None      # {"meta", "papers": {row: paper}, "values": {facet: [value dicts]}}
_lock  = threading.Lock()


def _load():
    global _data
    if _data is not None:
        return _data
    with _lock:
        if _data is not None:
            return _data
        if not os.path.exists(DISPLAY_LABELS):
            _data = {}
            return _data
        with open(DISPLAY_LABELS, encoding="utf-8") as f:
            raw = json.load(f)

        papers = {}
        for row, p in raw["papers"].items():
            labels = [{"facet": l["facet"], "facet_name": _FACET_NAMES.get(l["facet"], l["facet"]),
                       "value": l["value"], "name": _VALUE_NAMES.get((l["facet"], l["value"]), l["name"]),
                       "evidence": l["evidence"]}
                      for l in p["labels"] if l["facet"] in _FACET_NAMES]
            labels.sort(key=lambda l: [f for f, _ in FACETS].index(l["facet"]))
            papers[int(row)] = {**{k: p[k] for k in ("doi", "title", "journal", "year", "authors", "url", "abstract")},
                                "labels": labels, "theories": p["theories"]}

        # every value that occurs, in codebook order; research-focus children name their parent
        order, parent = _codebook_order()
        seen = {}
        for p in papers.values():
            for l in p["labels"]:
                seen.setdefault((l["facet"], l["value"]), l["name"])
        values = {}
        for facet, _ in FACETS:
            vs = [{"value": v, "name": n, "parent": parent.get(v) if facet == "research_focus" else None}
                  for (f, v), n in seen.items() if f == facet]
            vs.sort(key=lambda x: order.get((facet, x["parent"] or x["value"]), 999) + (0.5 if x["parent"] else 0))
            values[facet] = vs

        by_value = {}
        for r, p in papers.items():
            for l in p["labels"]:
                by_value.setdefault((l["facet"], l["value"]), set()).add(r)

        _data = {
            "by_value": by_value,
            "meta": {"papers": len(papers),
                     "labels": sum(len(p["labels"]) + len(p["theories"]) for p in papers.values()),
                     "models": raw["models"], "need": raw["need"], "codebook_version": raw["codebook_version"]},
            "papers": papers,
            "values": values,
        }
        return _data


def _codebook_order():
    """({(facet, value): position}, {child: parent}) from the codebook; empty if unavailable."""
    try:
        from litscope.labeling import codebook
        cb = codebook.load()
    except Exception:
        return {}, {}
    order = {}
    for facet, fc in cb.controlled.items():
        for i, v in enumerate(fc.values):
            order[(facet, v["id"])] = i
    return order, dict(cb.controlled["research_focus"].parent)


def available() -> bool:
    return bool(_load())


def valid_values() -> dict:
    """{facet: {value, ...}} that can be filtered on."""
    return {f: {v["value"] for v in vs} for f, vs in _load().get("values", {}).items()}


def for_row(row: int):
    """{"labels": [...], "theories": [...]} for a paper, or None if it has no shown labels."""
    p = _load().get("papers", {}).get(int(row))
    return {"labels": p["labels"], "theories": p["theories"]} if p else None


BEHAVIORAL = ("research_tradition", "behavioral")


def rows_with(facet: str, value: str, behavioral_rows=frozenset()) -> set:
    """Rows carrying one label. "Behavioral" also includes `behavioral_rows`: papers the
    earlier behavioral classifier marked (0 wrong of 37 on the pilot's blind references)."""
    rows = set(_load().get("by_value", {}).get((facet, value), ()))
    return rows | set(behavioral_rows) if (facet, value) == BEHAVIORAL else rows


def _match(selected: dict, behavioral_rows, skip=None):
    """Rows matching every selected facet except `skip` (OR within a facet); None = no constraint."""
    out = None
    for facet, values in selected.items():
        if facet == skip or not values:
            continue
        rows = set().union(*(rows_with(facet, v, behavioral_rows) for v in values))
        out = rows if out is None else out & rows
    return out


def rows_matching(selected: dict, behavioral_rows=frozenset()):
    """Rows with the selected labels ({facet: set of values}), or None when nothing is selected."""
    return _match(selected, behavioral_rows)


def facet_counts(selected: dict, allowed_rows: set, behavioral_rows=frozenset()) -> dict:
    """Every facet value with the number of `allowed_rows` (papers passing the journal and year
    filters) that would remain if it were picked, under the other facets' selections."""
    data = _load()
    facets = []
    for facet, name in FACETS:
        pool = _match(selected, behavioral_rows, skip=facet)
        pool = allowed_rows if pool is None else pool & allowed_rows
        facets.append({"facet": facet, "name": name,
                       "values": [{**v, "count": len(pool & rows_with(facet, v["value"], behavioral_rows)),
                                   "selected": v["value"] in selected.get(facet, ())}
                                  for v in data.get("values", {}).get(facet, [])]})
    return {"meta": data.get("meta"), "facets": facets}
