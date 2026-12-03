"""
scripts/fetch_jais.py — Phase B of the basket-of-8 expansion (JAIS, cleaned).

The OpenAlex source for JAIS is polluted (~29k items incl. other AIS journals).
So we get the CLEAN list of real JAIS DOIs from Crossref (by ISSN, type
journal-article — all under the 10.17705/1jais prefix), then fetch each one's
abstract from OpenAlex (batched). Only papers that actually have an abstract are
kept. Result goes to a SEPARATE file for review before any merge.

Usage: PYTHONPATH=. python scripts/fetch_jais.py
Output: data/jais/jais_clean.csv
"""

import os
import time
import requests
import pandas as pd

from litscope.config  import OPENALEX_USER_AGENT, DATA_DIR
from litscope.fetcher import _reconstruct_abstract

ISSN     = "1536-9323"
VENUE    = "Journal of the Association for Information Systems"
PLATFORM = "AIS / JAIS"
OUT_DIR  = os.path.join(DATA_DIR, "jais")
OUT_CSV  = os.path.join(OUT_DIR, "jais_clean.csv")
HEADERS  = {"User-Agent": OPENALEX_USER_AGENT}


def crossref_dois():
    """All real JAIS journal-article DOIs from Crossref (ISSN-accurate)."""
    url = f"https://api.crossref.org/journals/{ISSN}/works"
    params = {"filter": "type:journal-article", "rows": 1000, "select": "DOI"}
    r = requests.get(url, headers=HEADERS, params=params, timeout=30)
    items = r.json()["message"]["items"]
    dois = [it["DOI"].lower() for it in items if it.get("DOI")]
    print(f"[crossref] real JAIS journal-articles: {len(dois)}")
    return dois


def openalex_abstracts(dois, batch=50):
    """Fetch abstract + metadata from OpenAlex for the given DOIs (batched OR filter)."""
    rows, url = [], "https://api.openalex.org/works"
    for i in range(0, len(dois), batch):
        chunk  = dois[i:i + batch]
        filt   = "doi:" + "|".join(chunk)
        params = {
            "filter":   filt,
            "select":   "title,abstract_inverted_index,publication_year,doi,authorships",
            "per-page": batch,
        }
        try:
            r = requests.get(url, headers=HEADERS, params=params, timeout=30)
            items = r.json().get("results", [])
        except Exception as e:
            print(f"  batch {i//batch}: error {e}")
            time.sleep(3)
            continue

        for item in items:
            abstract = _reconstruct_abstract(item.get("abstract_inverted_index") or {})
            if not abstract:
                continue
            doi = (item.get("doi") or "").replace("https://doi.org/", "").lower()
            authors = [a["author"]["display_name"] for a in item.get("authorships", []) if a.get("author")]
            rows.append({
                "title":    item.get("title"),
                "abstract": abstract,
                "year":     item.get("publication_year"),
                "venue":    VENUE,
                "authors":  ", ".join(authors),
                "doi":      doi,
                "url":      f"https://doi.org/{doi}" if doi else "",
                "source":   "OpenAlex+Crossref",
                "platform": PLATFORM,
            })
        print(f"  batch {i//batch + 1}/{(len(dois)+batch-1)//batch}: kept {len(rows)} so far")
        time.sleep(1)
    return rows


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    dois = crossref_dois()
    rows = openalex_abstracts(dois)
    df = pd.DataFrame(rows)
    df.to_csv(OUT_CSV, index=False)
    print("\n===== Phase B (JAIS) summary =====")
    print(f"  real JAIS DOIs (Crossref): {len(dois)}")
    print(f"  with abstract on OpenAlex: {len(df)}")
    print(f"  →  {OUT_CSV}")


if __name__ == "__main__":
    main()
