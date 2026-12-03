"""
build_review.py — Generate a candidate-review sheet for the manual gold eval set.

For each query in queries.json, retrieves top-N candidate papers from the corpus
using TF-IDF over (title + abstract). This needs NO embedding model — its only job
is to surface plausible candidates so a human can mark which are actually relevant.

Output: review.csv  (one row per candidate; you fill the `relevant` column)
    query_id, query, rank, relevant, doi, year, venue, title, abstract_snippet

How to use:
    1. python build_review.py
    2. Open review.csv, put 1 in `relevant` for papers that truly answer the query
       (leave blank / 0 for the rest).
    3. That completed file becomes the gold standard (see score.py, added later).
"""

import json
import os
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

HERE          = os.path.dirname(os.path.abspath(__file__))
CLASSIFIED    = os.path.join(HERE, "..", "papers_classified.csv")
QUERIES_JSON  = os.path.join(HERE, "queries.json")
REVIEW_CSV    = os.path.join(HERE, "review.csv")
TOP_N         = 12   # candidates surfaced per query for human review


def main():
    queries = json.load(open(QUERIES_JSON, encoding="utf-8"))
    df = pd.read_csv(CLASSIFIED)
    df["_text"] = (df["title"].fillna("") + ". " + df["abstract"].fillna(""))

    print(f"Corpus: {len(df)} papers | Queries: {len(queries)}")

    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=2)
    doc_matrix = vectorizer.fit_transform(df["_text"])

    rows = []
    for q in queries:
        q_vec  = vectorizer.transform([q["query"]])
        scores = linear_kernel(q_vec, doc_matrix).ravel()
        top    = scores.argsort()[::-1][:TOP_N]
        for rank, idx in enumerate(top, 1):
            r = df.iloc[idx]
            rows.append({
                "query_id":         q["id"],
                "query":            q["query"],
                "rank":             rank,
                "relevant":         "",   # <-- you fill this: 1 = relevant, blank/0 = not
                "doi":              r["doi"],
                "year":             r["year"],
                "venue":            r["venue"],
                "title":            r["title"],
                "abstract_snippet": str(r["abstract"])[:200].replace("\n", " "),
            })

    out = pd.DataFrame(rows)
    out.to_csv(REVIEW_CSV, index=False)
    print(f"Wrote {len(out)} candidate rows → {REVIEW_CSV}")
    print("Next: open review.csv and mark the `relevant` column (1 = relevant).")


if __name__ == "__main__":
    main()
