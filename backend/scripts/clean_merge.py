"""
scripts/clean_merge.py — Clean + merge the basket-of-8 expansion into the corpus.

Steps:
  1. Load existing papers_classified.csv (labelled) + the two new raw files.
  2. Clean title/abstract everywhere: unescape HTML entities, strip HTML tags,
     collapse whitespace. (The existing corpus had HTML junk; new data was clean.)
  3. Give new (unclassified) papers empty classification columns.
  4. Concatenate, dedup by DOI (keep first = existing labelled rows win).
  5. Back up originals, then write the clean merged corpus.

Usage: PYTHONPATH=. python scripts/clean_merge.py
"""

import html
import os
import re
import shutil
import time
import pandas as pd

from litscope.config import CLASSIFIED_CSV, RAW_CSV, DATA_DIR, CSV_COLUMNS

BASKET = os.path.join(DATA_DIR, "basket_new_raw.csv")
JAIS   = os.path.join(DATA_DIR, "jais", "jais_clean.csv")

_TAG = re.compile(r"<[^>]+>")
_WS  = re.compile(r"\s+")


def clean_text(s):
    if pd.isna(s):
        return s
    s = html.unescape(str(s))     # &amp; -> &, &gt; -> >
    s = _TAG.sub("", s)           # drop <i> <b> <P> ...
    s = _WS.sub(" ", s).strip()   # collapse whitespace
    return s


def main():
    existing = pd.read_csv(CLASSIFIED_CSV)
    basket   = pd.read_csv(BASKET)
    jais     = pd.read_csv(JAIS)
    print(f"existing={len(existing)}  basket={len(basket)}  jais={len(jais)}")

    # new papers are unclassified -> add empty classification columns
    for df in (basket, jais):
        for col in ("is_behavioral", "theories_used", "confidence", "reason"):
            df[col] = pd.NA

    merged = pd.concat([existing, basket, jais], ignore_index=True)
    merged = merged.reindex(columns=CSV_COLUMNS)

    # count HTML junk before cleaning (for the before/after report)
    def junk(df):
        t = df["title"].fillna("").str.contains(r"<[^>]+>|&\w+;", regex=True).sum()
        a = df["abstract"].fillna("").str.contains(r"<[^>]+>|&\w+;", regex=True).sum()
        return t, a
    before = junk(merged)

    merged["title"]    = merged["title"].map(clean_text)
    merged["abstract"] = merged["abstract"].map(clean_text)
    after = junk(merged)

    # dedup by DOI (keep first). Rows with empty DOI are kept as-is.
    has_doi  = merged["doi"].notna() & (merged["doi"].astype(str).str.strip() != "")
    deduped  = pd.concat([
        merged[has_doi].drop_duplicates(subset="doi", keep="first"),
        merged[~has_doi],
    ], ignore_index=True)

    removed = len(merged) - len(deduped)

    # backup originals then write
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for path in (CLASSIFIED_CSV, RAW_CSV):
        if os.path.exists(path):
            shutil.copy(path, f"{path}.{stamp}.bak")

    deduped.to_csv(CLASSIFIED_CSV, index=False)
    deduped[[c for c in CSV_COLUMNS if c in
             ("title","abstract","year","venue","authors","doi","url","source","platform")]
            ].to_csv(RAW_CSV, index=False)

    print("\n===== clean + merge summary =====")
    print(f"  HTML junk (title/abstract): before {before} -> after {after}")
    print(f"  merged rows before dedup : {len(merged)}")
    print(f"  duplicate DOIs removed   : {removed}")
    print(f"  FINAL corpus             : {len(deduped)}")
    print(f"  backups written with suffix .{stamp}.bak")
    print(f"  labelled(is_behavioral not null): {deduped['is_behavioral'].notna().sum()}"
          f"  | unclassified new: {deduped['is_behavioral'].isna().sum()}")


if __name__ == "__main__":
    main()
