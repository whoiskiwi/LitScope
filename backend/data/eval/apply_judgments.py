"""
apply_judgments.py — Write Claude's first-pass relevance judgments into review.csv.

The RELEVANT dict below is Claude's judgment (query_id -> set of relevant ranks),
made by reading each candidate's title + abstract. This is a FIRST PASS for the
human to verify/correct, not the final word.

Outputs:
  review.csv        — full sheet, `relevant` column filled (1 = relevant, blank = not)
  gold.csv          — only the relevant (query_id, doi) pairs = the gold standard
  summary printed   — per-query positive counts (flags weak-coverage queries)
"""

import os
import pandas as pd

HERE       = os.path.dirname(os.path.abspath(__file__))
REVIEW_CSV = os.path.join(HERE, "review.csv")
GOLD_CSV   = os.path.join(HERE, "gold.csv")

# query_id -> set of ranks judged relevant (rank as shown in review.csv)
RELEVANT = {
    "q01": {6, 7, 9},
    "q02": {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12},
    "q03": {1, 2, 4, 5, 6, 7, 8, 9, 10, 11},
    "q04": {1, 2, 4, 6, 7, 8, 9, 10, 11},
    "q05": {5, 10, 11},
    "q06": {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12},
    "q07": {1, 3, 5},
    "q08": {1, 5, 7, 12},
    "q09": {1, 2, 3, 4, 5, 8, 11},
    "q10": {1, 2, 4, 5, 6, 7, 9, 10, 11, 12},
    "q11": {1, 2, 3, 4, 6, 10},
    "q12": {1, 2, 3, 5, 6, 7, 8, 11},
    "q13": {1, 6, 7, 9, 10, 11, 12},
    "q14": {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12},
    "q15": {1, 2, 3, 5, 6, 7, 8, 9, 10, 11},
    "q16": {1, 2, 3, 4, 5, 9},
    "q17": {1, 2, 4, 5, 7, 8, 9, 11},
    "q18": {7, 11},          # removed r6 (PWYW = participative, not dynamic/personalized)
    "q19": {2, 4, 7},        # removed r11 (complementary, not incumbent); added r4 (P2P pricing vs incumbents)
    "q20": {1, 3, 4, 5, 9, 11},
    "q21": {1, 2, 10},
    "q22": {10, 11},
    "q23": {1, 2, 3, 4, 5, 7, 8, 9},
    "q24": {1, 5, 8, 9, 12},
    "q25": {1, 2, 4},
    "q26": {1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12},
    "q27": {1},
    "q28": {1, 2, 3, 5, 7, 8, 12},
    "q29": {2, 3, 4, 6, 8, 9, 11, 12},
    "q30": {1, 2, 3, 4, 6, 8},
}


def main():
    df = pd.read_csv(REVIEW_CSV)
    df["relevant"] = df.apply(
        lambda r: 1 if r["rank"] in RELEVANT.get(r["query_id"], set()) else "", axis=1
    )
    df.to_csv(REVIEW_CSV, index=False)

    gold = df[df["relevant"] == 1][["query_id", "query", "doi", "year", "venue", "title"]]
    gold.to_csv(GOLD_CSV, index=False)

    print(f"Marked {len(gold)} relevant pairs across {gold['query_id'].nunique()} queries.\n")
    print("Per-query positive counts (⚠ = weak coverage, <=3):")
    counts = df[df["relevant"] == 1].groupby("query_id").size()
    for qid in sorted(RELEVANT):
        n = int(counts.get(qid, 0))
        flag = " ⚠" if n <= 3 else ""
        q = df[df.query_id == qid].iloc[0]["query"][:60]
        print(f"  {qid}: {n:2d}{flag}   {q}")


if __name__ == "__main__":
    main()
