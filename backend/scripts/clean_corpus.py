"""
scripts/clean_corpus.py — Write a cleaned copy of the corpus for labelling.

Reads data/papers_classified.csv and writes data/papers_clean.csv with the SAME rows in
the SAME order (the `row` column is the position in papers_classified.csv, so the search
embeddings stay aligned). The original file is not touched.

Per row:
  title, abstract        cleaned (litscope/cleaning.py)
  abstract_status        ok | truncated | not_abstract | non_english | missing |
                         shared (the same abstract sits on a different paper — one is wrong)
  abstract_removed       which parts were cut ("label;keywords;author_bio" …)
  abstract_source        original, or where a complete abstract was fetched from
                         (data/abstract_fills.csv, written by scripts/fill_abstracts.py)
  work_type              article | editorial | front_matter
  duplicate_of           row of the copy kept when the same paper appears twice, else empty
  label_ready            1 if the labelling pipeline should label this row

Duplicates: same journal + publication years at most 1 apart + either the same normalised
title or (articles with a usable abstract of 200+ characters) the same first 300 characters
of cleaned abstract. Editorials and front matter never merge (generic titles repeat).
The copy kept is the one with a usable abstract, then a real DOI (not 10.5555), then an
existing label, then the longer abstract.

Usage (from backend/): python scripts/clean_corpus.py
"""

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.cleaning import clean_abstract, clean_title, normalize_title, work_type
from litscope.config import CLASSIFIED_CSV, DATA_DIR

OUT   = os.path.join(DATA_DIR, "papers_clean.csv")
FILLS = os.path.join(DATA_DIR, "abstract_fills.csv")


def _same_title_words(a, b) -> bool:
    """Most words of the shorter title appear in the other ("Trust and TAM in online shopping")."""
    wa, wb = set(normalize_title(a).split()), set(normalize_title(b).split())
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.6


def main():
    df = pd.read_csv(CLASSIFIED_CSV)
    journal = df["platform"].astype(str).str.split(" / ").str[-1]

    # Complete abstracts fetched for truncated / missing ones replace the original text.
    source = pd.Series("original", index=df.index)
    text   = df["abstract"].copy()
    if os.path.exists(FILLS):
        fills = pd.read_csv(FILLS).drop_duplicates("row", keep="last").set_index("row")
        text.loc[fills.index]   = fills["abstract"]
        source.loc[fills.index] = fills["source"]

    cleaned  = [clean_abstract(a) for a in text]
    out = pd.DataFrame({
        "row":              range(len(df)),
        "journal":          journal,
        "year":             df["year"],
        "doi":              df["doi"],
        "title":            df["title"].map(clean_title),
        "abstract":         [c["text"] for c in cleaned],
        "abstract_status":  [c["status"] for c in cleaned],
        "abstract_removed": [";".join(c["removed"]) for c in cleaned],
        "abstract_source":  source,
        "work_type":        df["title"].map(work_type),
        "duplicate_of":     pd.array([pd.NA] * len(df), dtype="Int64"),
    })

    # ── duplicates ──
    usable   = out["abstract_status"].isin(["ok", "truncated"])
    real_doi = ~out["doi"].astype(str).str.startswith("10.5555") & out["doi"].notna()
    labelled = df["is_behavioral"].notna()
    out["_key"]  = journal + "|" + df["title"].map(normalize_title)
    out["_rank"] = list(zip(~usable, ~real_doi, ~labelled, -out["abstract"].fillna("").str.len(), out["row"]))
    for _, g in out[out["work_type"] == "article"].groupby("_key"):
        if len(g) < 2:
            continue
        g = g.sort_values("_rank")
        keep = g.iloc[0]
        for i, r in g.iloc[1:].iterrows():
            if abs(r["year"] - keep["year"]) <= 1:
                out.at[i, "duplicate_of"] = keep["row"]
    # MISQ papers listed by both JSTOR (10.2307) and the ACM library (10.5555) often differ
    # in title ("Information privacy research" vs "…: an Interdisciplinary Review") but
    # share the abstract, so copies are also matched on the start of the cleaned abstract.
    out["_abs"] = journal + "|" + out["abstract"].fillna("").str.lower() \
        .str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip().str[:300]
    wrong_abstract = []                  # same abstract, different papers: one record has the wrong one
    left = out[(out["work_type"] == "article") & out["duplicate_of"].isna() & usable
               & (out["abstract"].fillna("").str.len() >= 200)]
    for _, g in left.groupby("_abs"):
        if len(g) < 2:
            continue
        g = g.sort_values("_rank")
        keep = g.iloc[0]
        for i, r in g.iloc[1:].iterrows():
            if abs(r["year"] - keep["year"]) <= 1 and _same_title_words(r["title"], keep["title"]):
                out.at[i, "duplicate_of"] = keep["row"]
            elif abs(r["year"] - keep["year"]) <= 1:
                wrong_abstract.append((int(keep["row"]), int(r["row"])))
    out = out.drop(columns=["_key", "_rank", "_abs"])
    for pair in wrong_abstract:
        out.loc[out["row"].isin(pair), "abstract_status"] = "shared"

    out["label_ready"] = (
        (out["work_type"] != "front_matter")
        & out["duplicate_of"].isna()
        & out["abstract_status"].isin(["ok", "truncated"])
    ).astype(int)

    out.to_csv(OUT, index=False)
    assert len(out) == len(df) and (out["row"] == range(len(df))).all()

    # ── report ──
    n = len(out)
    print(f"{n} rows -> {os.path.relpath(OUT, os.path.join(DATA_DIR, '..'))} (row order unchanged)\n")
    print("titles with a footnote marker removed:", (out["title"] != df["title"].astype(str).str.strip()).sum())
    print("\nabstract status:")
    for k, v in out["abstract_status"].value_counts().items():
        print(f"  {k:<13} {v:>6}")
    parts = out["abstract_removed"].str.split(";").explode()
    print("\nparts cut from abstracts:")
    for k, v in parts[parts != ""].value_counts().items():
        print(f"  {k:<16} {v:>6}")
    print("\nabstracts completed from:", source[source != "original"].value_counts().to_dict())
    print("\nwork type:", out["work_type"].value_counts().to_dict())
    dups = out["duplicate_of"].notna()
    print(f"duplicate copies: {dups.sum()}  (by journal: {out.loc[dups, 'journal'].value_counts().to_dict()})")
    print(f"different papers sharing one abstract (held back): {wrong_abstract}")
    print(f"\nready for labelling: {out['label_ready'].sum()} of {n}")
    held = out[out["label_ready"] == 0]
    why = (held["work_type"].eq("front_matter").map({True: "front matter", False: None})
           .fillna(held["duplicate_of"].notna().map({True: "duplicate copy", False: None}))
           .fillna("abstract " + held["abstract_status"]))
    for k, v in why.value_counts().items():
        print(f"  held back — {k:<24} {v:>5}")


if __name__ == "__main__":
    main()
