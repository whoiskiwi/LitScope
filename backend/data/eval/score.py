"""
score.py — Evaluate a semantic-search embedding against the manual gold standard.

Pipeline:
  1. Encode all papers (title + abstract) with the chosen embedding model (cached).
  2. Encode the 30 eval queries.
  3. Rank papers by cosine similarity; take top-k.
  4. Compare against gold.csv (query_id -> set of relevant DOIs).
  5. Report Recall@10 and MRR@10 (per-query + macro average).

Usage:
    python score.py [model_name]
    # default model: sentence-transformers/allenai-specter (the base the project fine-tuned from)

Metrics:
    Recall@10 = (# relevant papers found in top-10) / (# relevant papers in gold)
    MRR@10    = 1 / rank of the first relevant paper (0 if none in top-10)
"""

import json
import os
import sys
import numpy as np
import pandas as pd

HERE        = os.path.dirname(os.path.abspath(__file__))
CLASSIFIED  = os.path.join(HERE, "..", "papers_classified.csv")
QUERIES     = os.path.join(HERE, "queries.json")
GOLD        = os.path.join(HERE, "gold.csv")
TOP_K       = 10

MODEL_NAME  = sys.argv[1] if len(sys.argv) > 1 else "sentence-transformers/allenai-specter"
CACHE       = os.path.join(HERE, f"emb_{MODEL_NAME.replace('/', '_')}.npy")

# Different retrieval models want different instruction prefixes.
#   bge : prefix on QUERY only
#   e5  : "query: " on queries, "passage: " on documents
#   gte / others : no prefix
_n = MODEL_NAME.lower()
if "bge" in _n:
    QUERY_PREFIX, DOC_PREFIX = "Represent this sentence for searching relevant passages: ", ""
elif "e5" in _n:
    QUERY_PREFIX, DOC_PREFIX = "query: ", "passage: "
else:
    QUERY_PREFIX, DOC_PREFIX = "", ""


def load_or_encode_papers(df):
    if os.path.exists(CACHE):
        print(f"[cache] loading paper embeddings from {os.path.basename(CACHE)}")
        return np.load(CACHE)
    from sentence_transformers import SentenceTransformer
    print(f"[encode] loading model {MODEL_NAME} ...")
    model = SentenceTransformer(MODEL_NAME)
    texts = (DOC_PREFIX + df["title"].fillna("") + ". " + df["abstract"].fillna("")).tolist()
    print(f"[encode] encoding {len(texts)} papers (this can take a few minutes on CPU) ...")
    emb = model.encode(texts, batch_size=32, show_progress_bar=True, convert_to_numpy=True)
    emb = emb.astype("float32")
    np.save(CACHE, emb)
    print(f"[cache] saved → {os.path.basename(CACHE)}")
    return emb


def cosine_topk(query_vecs, paper_emb, k):
    p = paper_emb / (np.linalg.norm(paper_emb, axis=1, keepdims=True) + 1e-9)
    q = query_vecs / (np.linalg.norm(query_vecs, axis=1, keepdims=True) + 1e-9)
    sims = q @ p.T                       # (n_queries, n_papers)
    return np.argsort(-sims, axis=1)[:, :k]


def main():
    df       = pd.read_csv(CLASSIFIED).reset_index(drop=True)
    queries  = json.load(open(QUERIES, encoding="utf-8"))
    gold_df  = pd.read_csv(GOLD)
    gold     = {qid: set(g["doi"]) for qid, g in gold_df.groupby("query_id")}

    paper_emb = load_or_encode_papers(df)

    from sentence_transformers import SentenceTransformer
    model     = SentenceTransformer(MODEL_NAME)
    q_texts   = [QUERY_PREFIX + q["query"] for q in queries]
    q_vecs    = model.encode(q_texts, convert_to_numpy=True).astype("float32")

    topk_idx  = cosine_topk(q_vecs, paper_emb, TOP_K)
    doi_col   = df["doi"].tolist()

    print(f"\n=== Results  (model: {MODEL_NAME})  Top-{TOP_K} ===")
    print(f"{'query':<8}{'recall@10':>11}{'mrr@10':>9}   gold")
    recalls, mrrs = [], []
    for i, q in enumerate(queries):
        qid       = q["id"]
        rel       = gold.get(qid, set())
        if not rel:
            continue
        retrieved = [doi_col[idx] for idx in topk_idx[i]]
        hits      = [d in rel for d in retrieved]
        recall    = sum(hits) / len(rel)
        mrr       = 0.0
        for rank, h in enumerate(hits, 1):
            if h:
                mrr = 1.0 / rank
                break
        recalls.append(recall)
        mrrs.append(mrr)
        print(f"{qid:<8}{recall:>11.2f}{mrr:>9.2f}   ({len(rel)})")

    print("-" * 40)
    print(f"{'MACRO':<8}{np.mean(recalls):>11.3f}{np.mean(mrrs):>9.3f}   ({len(recalls)} queries)")


if __name__ == "__main__":
    main()
