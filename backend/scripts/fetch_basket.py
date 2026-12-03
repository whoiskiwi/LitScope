"""
scripts/fetch_basket.py — Phase A of the basket-of-8 expansion.

Fetches the 4 clean new journals (EJIS, ISJ, JIT, JSIS) via OpenAlex, dedups against
the EXISTING corpus, and writes them to a SEPARATE file for review. It deliberately
does NOT touch papers_raw.csv or papers_classified.csv — merge happens later, after
you've eyeballed the output.

Usage: PYTHONPATH=. python scripts/fetch_basket.py
Output: data/basket_new_raw.csv
"""

import os
import pandas as pd

from litscope.config  import JOURNALS, RAW_CSV, CLASSIFIED_CSV, DATA_DIR
from litscope.fetcher import fetch_openalex

NEW_SHORTS = ["EJIS", "ISJ", "JIT", "JSIS"]
OUT_CSV    = os.path.join(DATA_DIR, "basket_new_raw.csv")


def existing_dois():
    dois = set()
    for path in (RAW_CSV, CLASSIFIED_CSV):
        if os.path.exists(path):
            df = pd.read_csv(path)
            if "doi" in df.columns:
                dois |= set(df["doi"].dropna().astype(str).str.lower())
    return dois


def main():
    exclude = existing_dois()
    print(f"Known DOIs to exclude: {len(exclude)}\n")

    journals = [j for j in JOURNALS if j["short"] in NEW_SHORTS]
    all_new, per_journal = [], {}
    for journal in journals:
        papers = fetch_openalex(journal, exclude_dois=exclude)
        per_journal[journal["short"]] = len(papers)
        all_new.extend(papers)

    df = pd.DataFrame(all_new)
    df.to_csv(OUT_CSV, index=False)

    print("\n===== Phase A summary =====")
    for s in NEW_SHORTS:
        print(f"  {s:5s}: {per_journal.get(s, 0)}")
    print(f"  TOTAL: {len(df)}  →  {OUT_CSV}")


if __name__ == "__main__":
    main()
