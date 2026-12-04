"""
scripts/check_search_quality.py — Regression check for the production search path.

Runs every evaluation query through litscope.searcher.search() (the exact code the
API serves) and scores the top 10 against the manual gold set in data/eval/.
Run this after any change to the searcher, the embeddings or the search model.

Expected on the re-pooled gold (562 pairs, BAAI/bge-large-en-v1.5, pure cosine similarity),
with each paper shown once (duplicate copies merged, gold DOIs of a copy read as the copy kept):
    nDCG@10 = 0.948   recall@10 = 0.545   MRR@10 = 1.000
The gold grew from 458 to 562 when the large models' top-10 were pooled and judged
(scripts/repool_benchmark.py); on that fair gold bge-large beats the earlier gte-small
(nDCG 0.899). bge needs the instruction prefix on the query only (config.SEARCH_QUERY_PREFIX).

Usage (from backend/): PYTHONPATH=. python scripts/check_search_quality.py
"""

import json
import math
import os
import sys

import pandas as pd

from litscope.config import CLASSIFIED_CSV
from litscope.searcher import search
from litscope.storage import duplicate_copies

EVAL_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "eval")
TOP_K    = 10
EXPECTED = {"ndcg@10": 0.948, "recall@10": 0.545, "mrr@10": 1.000}
TOLERANCE = 0.002


def score_query(retrieved: list[str], relevant: set[str]) -> dict:
    hits   = [doi in relevant for doi in retrieved]
    dcg    = sum(1 / math.log2(rank + 1) for rank, h in enumerate(hits, 1) if h)
    idcg   = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(relevant), TOP_K) + 1))
    mrr    = next((1 / rank for rank, h in enumerate(hits, 1) if h), 0.0)
    return {"ndcg@10": dcg / idcg, "recall@10": sum(hits) / len(relevant), "mrr@10": mrr}


def main():
    queries = json.load(open(os.path.join(EVAL_DIR, "queries.json"), encoding="utf-8"))
    gold_df = pd.read_csv(os.path.join(EVAL_DIR, "gold.csv"))
    # Search shows each paper once, under the copy kept; judge a duplicate copy's DOI as that copy.
    dois    = pd.read_csv(CLASSIFIED_CSV, usecols=["doi"])["doi"]
    same    = {dois[r]: dois[k] for r, k in duplicate_copies().items()}
    gold_df["doi"] = gold_df["doi"].map(lambda d: same.get(d, d))
    gold    = {qid: set(g["doi"]) for qid, g in gold_df.groupby("query_id")}

    rows = []
    for q in queries:
        relevant = gold.get(q["id"])
        if not relevant:
            continue
        retrieved = [r["doi"] for r in search(q["query"], top_k=TOP_K)["results"]]
        rows.append({"query": q["id"], **score_query(retrieved, relevant)})

    df    = pd.DataFrame(rows).set_index("query")
    macro = df.mean()
    print(df.round(3).to_string())
    print("-" * 40)
    print(f"MACRO ({len(df)} queries): " + "  ".join(f"{k}={v:.3f}" for k, v in macro.items()))

    drift = {k: macro[k] - v for k, v in EXPECTED.items() if abs(macro[k] - v) > TOLERANCE}
    if drift:
        print("FAIL — differs from expected baseline: " +
              ", ".join(f"{k} {d:+.3f}" for k, d in drift.items()))
        sys.exit(1)
    print("OK — matches the evaluated baseline")


if __name__ == "__main__":
    main()
