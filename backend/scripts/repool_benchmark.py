#!/usr/bin/env python3
"""repool_benchmark.py — Fairly benchmark a new embedding model against the incumbent.

The eval gold (data/eval/gold.csv) was pooled only from small models (TF-IDF ∪ bge-small ∪
gte-small ∪ e5-small top-10), so a new/larger model scored on it is *underrated*: any relevant
paper it surfaces that the small models missed is not in the gold and counts as a miss. See
data/eval/RESULTS.md (the self-pooling bias it documents). This tool re-pools the right way:

  rank  <model>              encode + rank the corpus, cache data/eval/ranked_<model>.json
  pool  <model...> --tag T    collect each model's top-k NOT already in gold → the candidates
                              to judge: data/eval/pool_<T>_to_judge.csv
  judge --tag T [--manual]    LLM-consensus judge over that file → judgment_<T>_pool.tsv
  merge --tag T               append the relevant==1 rows into gold.csv (backed up first)
  score <model...>            nDCG@10 / recall@10 / MRR@10 table on the CURRENT gold

Ranking + the family instruction-prefixes mirror data/eval/score.py; the nDCG scorer and the
duplicate-copy collapse mirror scripts/check_search_quality.py, so numbers are directly
comparable to its baseline (gte-small = nDCG 0.836 / recall 0.577 / MRR 0.950 on the 458 gold).

Run from backend/:  PYTHONPATH=. python scripts/repool_benchmark.py <cmd> ...
"""

import argparse
import datetime as dt
import json
import math
import os
import shutil
import sys

import numpy as np
import pandas as pd

from litscope.config import CLASSIFIED_CSV
from litscope.storage import duplicate_copies

HERE  = os.path.dirname(os.path.abspath(__file__))
EVAL  = os.path.join(HERE, "..", "data", "eval")
QUERIES_JSON = os.path.join(EVAL, "queries.json")
GOLD_CSV     = os.path.join(EVAL, "gold.csv")
TOP_K = 10


# ── model / encoding (mirrors data/eval/score.py) ────────────────────────────

def family_prefix(model_name: str):
    """Instruction prefixes by model family: bge on the query only, e5 on both, gte/others none."""
    n = model_name.lower()
    if "bge" in n:
        return "Represent this sentence for searching relevant passages: ", ""
    if "e5" in n:
        return "query: ", "passage: "
    return "", ""


def _emb_path(model_name: str) -> str:
    return os.path.join(EVAL, f"emb_{model_name.replace('/', '_')}.npy")


def _load_model(model_name: str):
    from sentence_transformers import SentenceTransformer
    kw = {}
    # gte-v1.5 / Alibaba-NLP ship custom modelling code and need einops.
    if model_name.startswith("Alibaba-NLP/") or "v1.5" in model_name.lower():
        kw["trust_remote_code"] = True
    try:
        model = SentenceTransformer(model_name, **kw)
    except ImportError as e:
        if "einops" in str(e).lower():
            sys.exit(f"[dep] {model_name} needs einops — `pip install einops` and retry.")
        raise
    if model.max_seq_length and model.max_seq_length > 512:   # abstracts are short; keep CPU encoding sane
        model.max_seq_length = 512
    return model


def load_or_encode(model_name: str, df: pd.DataFrame) -> np.ndarray:
    path = _emb_path(model_name)
    if os.path.exists(path):
        print(f"[cache] {os.path.basename(path)}")
        return np.load(path)
    _, doc_prefix = family_prefix(model_name)
    model = _load_model(model_name)
    texts = (doc_prefix + df["title"].fillna("") + ". " + df["abstract"].fillna("")).tolist()
    print(f"[encode] {model_name}: {len(texts)} papers (CPU — a few minutes) ...")
    emb = model.encode(texts, batch_size=32, show_progress_bar=True, convert_to_numpy=True).astype("float32")
    np.save(path, emb)
    print(f"[cache] saved → {os.path.basename(path)}")
    return emb


# ── corpus, duplicates, gold ─────────────────────────────────────────────────

def load_corpus() -> pd.DataFrame:
    return pd.read_csv(CLASSIFIED_CSV).reset_index(drop=True)


def dup_doi_map(df: pd.DataFrame) -> dict:
    """Each duplicate copy's DOI → the DOI of the copy kept (so a paper counts once)."""
    dois = df["doi"].tolist()
    n = len(dois)
    return {dois[r]: dois[k] for r, k in duplicate_copies().items() if r < n and k < n}


def load_queries() -> list:
    return json.load(open(QUERIES_JSON, encoding="utf-8"))


def load_gold(df: pd.DataFrame) -> dict:
    """{query_id: set of relevant DOIs}, with duplicate copies collapsed to the kept DOI."""
    gold_df = pd.read_csv(GOLD_CSV)
    same = dup_doi_map(df)
    gold_df["doi"] = gold_df["doi"].map(lambda d: same.get(d, d))
    return {qid: set(g["doi"]) for qid, g in gold_df.groupby("query_id")}


# ── ranking ──────────────────────────────────────────────────────────────────

def ranked_dois(model_name: str, df: pd.DataFrame, queries: list, maxk: int) -> dict:
    """{query_id: [kept DOI, ...]} top-`maxk` by cosine, duplicate copies collapsed, each paper once."""
    emb = load_or_encode(model_name, df)
    q_prefix, _ = family_prefix(model_name)
    model = _load_model(model_name)
    qv = model.encode([q_prefix + q["query"] for q in queries], convert_to_numpy=True).astype("float32")

    p = emb / (np.linalg.norm(emb, axis=1, keepdims=True) + 1e-9)
    q = qv  / (np.linalg.norm(qv,  axis=1, keepdims=True) + 1e-9)
    order = np.argsort(-(q @ p.T), axis=1)           # (n_queries, n_papers)

    doi_col = df["doi"].tolist()
    same    = dup_doi_map(df)
    out = {}
    for i, qu in enumerate(queries):
        seen, picked = set(), []
        for idx in order[i]:
            d = same.get(doi_col[idx], doi_col[idx])
            if d in seen:
                continue
            seen.add(d)
            picked.append(d)
            if len(picked) >= maxk:
                break
        out[qu["id"]] = picked
    return out


# ── metrics (mirrors scripts/check_search_quality.py) ────────────────────────

def score_query(retrieved: list, relevant: set, k: int = TOP_K) -> dict:
    hits = [doi in relevant for doi in retrieved[:k]]
    dcg  = sum(1 / math.log2(rank + 1) for rank, h in enumerate(hits, 1) if h)
    idcg = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(relevant), k) + 1))
    mrr  = next((1 / rank for rank, h in enumerate(hits, 1) if h), 0.0)
    return {"ndcg@10": dcg / idcg if idcg else 0.0,
            "recall@10": sum(hits) / len(relevant),
            "mrr@10": mrr}


# ── subcommands ──────────────────────────────────────────────────────────────

def cmd_rank(args):
    df, queries = load_corpus(), load_queries()
    r = ranked_dois(args.model, df, queries, args.k)
    out = os.path.join(EVAL, f"ranked_{args.model.replace('/', '_')}.json")
    json.dump(r, open(out, "w"), indent=0)
    print(f"[ranked] {args.model}: top-{args.k} for {len(r)} queries → {os.path.basename(out)}")


def cmd_score(args):
    df, queries = load_corpus(), load_queries()
    gold = load_gold(df)
    print(f"{'model':<34}{'nDCG@10':>9}{'recall@10':>11}{'MRR@10':>9}")
    print("-" * 63)
    for name in args.models:
        r = ranked_dois(name, df, queries, TOP_K)
        rows = [score_query(r[q["id"]], gold[q["id"]]) for q in queries if gold.get(q["id"])]
        m = pd.DataFrame(rows).mean()
        print(f"{name:<34}{m['ndcg@10']:>9.3f}{m['recall@10']:>11.3f}{m['mrr@10']:>9.3f}")


def cmd_pool(args):
    df, queries = load_corpus(), load_queries()
    gold = load_gold(df)
    same = dup_doi_map(df)
    # first corpus row per kept DOI, for looking up year/venue/title/abstract
    doi_row = {}
    for i, d in enumerate(df["doi"]):
        doi_row.setdefault(same.get(d, d), i)

    qtext = {q["id"]: q["query"] for q in queries}
    found = {}   # (qid, doi) -> set of models that surfaced it
    for name in args.models:
        for qid, dois in ranked_dois(name, df, queries, TOP_K).items():
            for d in dois:
                if d in gold.get(qid, set()):
                    continue                      # already judged relevant
                found.setdefault((qid, d), set()).add(name)

    rows, per_q = [], {}
    for (qid, d), models in sorted(found.items()):
        i = doi_row.get(d)
        if i is None:
            continue
        p = df.iloc[i]
        rows.append({"query_id": qid, "query": qtext.get(qid, ""), "doi": d,
                     "year": p["year"], "venue": p["venue"], "title": p["title"],
                     "abstract": p["abstract"], "found_by": ",".join(sorted(models))})
        per_q[qid] = per_q.get(qid, 0) + 1

    out = os.path.join(EVAL, f"pool_{args.tag}_to_judge.csv")
    pd.DataFrame(rows).to_csv(out, index=False)
    print(f"[pool] {len(rows)} net-new candidates to judge across {len(per_q)} queries "
          f"({', '.join(args.models)}) → {os.path.basename(out)}")
    for q in queries:
        print(f"  {q['id']}: {per_q.get(q['id'], 0)}")


def cmd_judge(args):
    pool = os.path.join(EVAL, f"pool_{args.tag}_to_judge.csv")
    df   = pd.read_csv(pool)
    jpath = os.path.join(EVAL, f"judgment_{args.tag}_pool.tsv")

    if args.manual:
        out = df[["query_id", "doi"]].copy()
        out["relevant"] = ""
        out.to_csv(jpath, sep="\t", index=False)
        print(f"[judge] manual: fill the `relevant` column (0/1) in {os.path.basename(jpath)} "
              f"({len(out)} rows), then run `merge --tag {args.tag}`.")
        return

    from litscope.labeling import llm
    cfgs = [llm.load_models()[m] for m in args.models.split(",")]
    sys_prompt = ("You judge whether a paper is RELEVANT to a research query — relevant means a "
                  "researcher searching that query would want this paper in their results. "
                  'Reply ONLY as JSON: {"relevant": 0 or 1, "why": "<=12 words"}.')
    recs, flagged = [], []
    for _, row in df.iterrows():
        user = (f"Query: {row['query']}\n\nPaper title: {row['title']}\n"
                f"Abstract: {str(row['abstract'])[:1500]}")
        votes, whys = [], []
        for cfg in cfgs:
            r = llm.chat(cfg, sys_prompt, user, max_tokens=cfg.get("max_tokens", 3000))
            v, why = _parse_vote(r)
            votes.append(v); whys.append(f"{cfg['id']}:{why}")
        if None in votes or len(set(votes)) > 1:          # a model failed or they disagree
            flagged.append({**row[["query_id", "doi", "query", "title"]].to_dict(),
                            "votes": votes, "why": " | ".join(whys)})
            rel = ""                                       # leave for the user
        else:
            rel = votes[0]
        recs.append({"query_id": row["query_id"], "doi": row["doi"], "relevant": rel})

    pd.DataFrame(recs).to_csv(jpath, sep="\t", index=False)
    fpath = os.path.join(EVAL, f"judgment_{args.tag}_flagged.csv")
    pd.DataFrame(flagged).to_csv(fpath, index=False)
    agreed = sum(r["relevant"] != "" for r in recs)
    print(f"[judge] {args.models}: {agreed}/{len(recs)} decided by agreement, "
          f"{len(flagged)} flagged for your review → {os.path.basename(jpath)}, {os.path.basename(fpath)}")


def _parse_vote(r):
    if not r.get("ok"):
        return None, "api-error"
    try:
        obj = json.loads(r["content"])
        return int(obj["relevant"]), str(obj.get("why", ""))[:40]
    except Exception:
        return None, "parse-error"


def cmd_merge(args):
    df, queries = load_corpus(), load_queries()
    same = dup_doi_map(df)
    doi_row = {}
    for i, d in enumerate(df["doi"]):
        doi_row.setdefault(same.get(d, d), i)
    qtext = {q["id"]: q["query"] for q in queries}

    jpath = os.path.join(EVAL, f"judgment_{args.tag}_pool.tsv")
    j = pd.read_csv(jpath, sep="\t")
    j = j[pd.to_numeric(j["relevant"], errors="coerce") == 1]

    gold = pd.read_csv(GOLD_CSV)
    have = set(zip(gold["query_id"], gold["doi"]))
    add  = []
    for _, row in j.iterrows():
        key = (row["query_id"], row["doi"])
        if key in have:
            continue
        i = doi_row.get(row["doi"])
        if i is None:
            continue
        p = df.iloc[i]
        add.append({"query_id": row["query_id"], "query": qtext.get(row["query_id"], ""),
                    "doi": row["doi"], "year": p["year"], "venue": p["venue"], "title": p["title"]})

    if not add:
        print("[merge] nothing new to add.")
        return
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy(GOLD_CSV, f"{GOLD_CSV}.{stamp}.bak")
    pd.concat([gold, pd.DataFrame(add)], ignore_index=True).to_csv(GOLD_CSV, index=False)
    print(f"[merge] +{len(add)} relevant pairs → gold.csv ({len(gold)}→{len(gold)+len(add)}); "
          f"backup gold.csv.{stamp}.bak")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("rank"); p.add_argument("model"); p.add_argument("--k", type=int, default=TOP_K)
    p.set_defaults(fn=cmd_rank)
    p = sub.add_parser("pool"); p.add_argument("models", nargs="+"); p.add_argument("--tag", required=True)
    p.set_defaults(fn=cmd_pool)
    p = sub.add_parser("judge"); p.add_argument("--tag", required=True)
    p.add_argument("--models", default="deepseek,qwen"); p.add_argument("--manual", action="store_true")
    p.set_defaults(fn=cmd_judge)
    p = sub.add_parser("merge"); p.add_argument("--tag", required=True); p.set_defaults(fn=cmd_merge)
    p = sub.add_parser("score"); p.add_argument("models", nargs="+"); p.set_defaults(fn=cmd_score)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
