"""
scripts/inventory_sources.py — Resolve candidate journals in OpenAlex and count what can be fetched.

For each journal name: find its OpenAlex source, then count articles with and without
abstracts. Writes one row per journal to data/inventory/<list>.csv — the "one row per
source" record the project plan asks for before any fetching. Costs ~2 OpenAlex
requests per journal.

Set OPEN_ALEX_API_KEY (or OPENALEX_API_KEY) in backend/.env to use your own daily budget instead of the
shared anonymous one.

Usage (from backend/): PYTHONPATH=. python scripts/inventory_sources.py
"""

import csv
import os
import time

import requests

from litscope.config import OPENALEX_API_KEY

API     = "https://api.openalex.org"
API_KEY = OPENALEX_API_KEY
OUT_DIR = "data/inventory"

# First expansion batch: UTD24 business journals + the top-5 economics journals.
# (field, journal name as OpenAlex displays it)
BUSINESS_JOURNALS = [
    ("Accounting",          "The Accounting Review"),
    ("Accounting",          "Journal of Accounting and Economics"),
    ("Accounting",          "Journal of Accounting Research"),
    ("Finance",             "The Journal of Finance"),
    ("Finance",             "Journal of Financial Economics"),
    ("Finance",             "Review of Financial Studies"),
    ("Information Systems", "Information Systems Research"),
    ("Information Systems", "INFORMS Journal on Computing"),
    ("Information Systems", "MIS Quarterly"),
    ("Marketing",           "Journal of Consumer Research"),
    ("Marketing",           "Journal of Marketing"),
    ("Marketing",           "Journal of Marketing Research"),
    ("Marketing",           "Marketing Science"),
    ("Operations",          "Management Science"),
    ("Operations",          "Operations Research"),
    ("Operations",          "Journal of Operations Management"),
    ("Operations",          "Manufacturing & Service Operations Management"),
    ("Operations",          "Production and Operations Management"),
    ("Management",          "Academy of Management Journal"),
    ("Management",          "Academy of Management Review"),
    ("Management",          "Administrative Science Quarterly"),
    ("Management",          "Organization Science"),
    ("Management",          "Journal of International Business Studies"),
    ("Management",          "Strategic Management Journal"),
    ("Economics",           "American Economic Review"),
    ("Economics",           "Econometrica"),
    ("Economics",           "Journal of Political Economy"),
    ("Economics",           "The Quarterly Journal of Economics"),
    ("Economics",           "The Review of Economic Studies"),
]


FIELDS = ["field", "query_name", "openalex_id", "display_name", "issn_l", "publisher",
          "articles_with_abstract", "articles_without_abstract"]


def get(path: str, **params) -> dict:
    if API_KEY:
        params["api_key"] = API_KEY
    for attempt in range(4):
        r = requests.get(f"{API}{path}", params=params, timeout=30)
        if r.status_code == 429:
            time.sleep(2 ** attempt)
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def _norm(name: str) -> str:
    return name.lower().replace("the ", "").replace("&", "and").strip()


def resolve(name: str) -> dict | None:
    """Best OpenAlex journal source for a display name (exact normalized match preferred)."""
    results = get("/sources", search=name, filter="type:journal", per_page=10,
                  select="id,display_name,issn_l,works_count,host_organization_name")["results"]
    exact = [s for s in results if _norm(s["display_name"]) == _norm(name)]
    pool  = exact or results
    return max(pool, key=lambda s: s["works_count"]) if pool else None


def count_articles(source_id: str) -> tuple[int, int]:
    """(articles with abstract, articles without abstract) for one source."""
    groups = get("/works", filter=f"primary_location.source.id:{source_id},type:article",
                 group_by="has_abstract")["group_by"]
    by_key = {g["key"]: g["count"] for g in groups}
    return by_key.get("true", 0), by_key.get("false", 0)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    out  = os.path.join(OUT_DIR, "business_journals.csv")
    rows = []
    for field, name in BUSINESS_JOURNALS:
        src = resolve(name)
        if not src:
            print(f"  ✗ not found: {name}")
            rows.append({"field": field, "query_name": name})
            continue
        sid = src["id"].rsplit("/", 1)[-1]
        with_abs, without_abs = count_articles(sid)
        rows.append({
            "field": field, "query_name": name, "openalex_id": sid,
            "display_name": src["display_name"], "issn_l": src.get("issn_l"),
            "publisher": src.get("host_organization_name"),
            "articles_with_abstract": with_abs, "articles_without_abstract": without_abs,
        })
        flag = "" if _norm(src["display_name"]) == _norm(name) else "   ⚠ name differs — check"
        print(f"  {field:<20} {src['display_name'][:45]:<45} {sid:<12} "
              f"{with_abs:>6} with / {without_abs:>6} without abstract{flag}")

    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    total_with = sum(r.get("articles_with_abstract", 0) for r in rows)
    total_wo   = sum(r.get("articles_without_abstract", 0) for r in rows)
    print(f"\n{len(rows)} journals → {out}\nTotal articles: {total_with:,} with abstract, {total_wo:,} without")


if __name__ == "__main__":
    main()
