#!/usr/bin/env python3
"""build_finetune_data.py — Training data for fine-tuning the search model (bge-large).

Two stages (run from backend/, PYTHONPATH=.):

  gen   [--n 3500] [--model deepseek]
        Generate synthetic "research question -> paper" queries for a stratified sample of the
        corpus via Bailian (litscope.labeling.llm), 3 per paper. Excludes eval-gold papers and
        papers the old synthetic_queries.csv already covers. Appends to data/finetune/synth_new.csv
        (resumable: skips DOIs already written).

  build [--neg 4]
        Assemble the training set: old synthetic_queries.csv (minus gold papers) + synth_new.csv,
        mine hard negatives with the CURRENT bge-large (reusing data/eval/emb_BAAI_bge-large-en-v1.5.npy),
        and write data/finetune/{train.jsonl,val.jsonl,passages.csv}. Each line:
            {"query": str, "pos": "<doi>", "negs": ["<doi>", ...]}
        passages.csv (doi,text) carries the title+abstract text for every referenced paper, so the
        Colab notebook needs only these two files.

Leakage guard: the 562-pair eval gold is EVAL ONLY — its papers never appear as positives, and the
query prefix matches production (bge adds the instruction on the QUERY side only).
"""

import argparse
import json
import os
import random

import numpy as np
import pandas as pd

from litscope.config import CLASSIFIED_CSV
from litscope.storage import duplicate_copies

HERE   = os.path.dirname(os.path.abspath(__file__))
BACK   = os.path.join(HERE, "..")
EVAL   = os.path.join(BACK, "data", "eval")
FT_DIR = os.path.join(BACK, "data", "finetune")
OLD_SYNTH   = os.path.join(BACK, "data", "synthetic_queries.csv")
NEW_SYNTH   = os.path.join(FT_DIR, "synth_new.csv")
GOLD_CSV    = os.path.join(EVAL, "gold.csv")
BGE_EMB     = os.path.join(EVAL, "emb_BAAI_bge-large-en-v1.5.npy")
BGE_MODEL   = "BAAI/bge-large-en-v1.5"
BGE_QPREFIX = "Represent this sentence for searching relevant passages: "

QUERIES_PER_PAPER = 3

_PROMPT = """You are an expert in Information Systems (IS) research.

Given this IS paper, generate {n} realistic search queries that a researcher would type to find it.

Paper Title: {title}
Abstract (excerpt): {abstract}
Theories Used: {theories}

Requirements:
- Use IS-specific concepts and domain vocabulary (adoption, trust, privacy, continuance, platform,
  governance, affordance, etc.), and name a theory where one fits.
- Do NOT copy the title or reuse the same keyword combination — rephrase with synonyms or a different framing.
- Generate {n} queries covering different angles: (1) a broad topic question, (2) a theory- or
  mechanism-specific question, (3) an application/outcome question (who, in what context, what it implies).
- Each query 5-15 words, a natural question or phrase. Do NOT use the words "paper" or "study".

Return JSON only: {{"queries": ["q1", "q2", "q3"]}}"""


def _gold_dois():
    """Eval-gold DOIs, with duplicate copies collapsed — these papers must never be positives."""
    df   = pd.read_csv(CLASSIFIED_CSV)
    dois = df["doi"].tolist()
    same = {dois[r]: dois[k] for r, k in duplicate_copies().items() if r < len(dois) and k < len(dois)}
    gold = pd.read_csv(GOLD_CSV)["doi"].map(lambda d: same.get(d, d))
    return set(gold)


# ── gen ──────────────────────────────────────────────────────────────────────

def cmd_gen(args):
    from litscope.labeling import llm
    os.makedirs(FT_DIR, exist_ok=True)
    cfg = llm.load_models()[args.model]

    df   = pd.read_csv(CLASSIFIED_CSV)
    gold = _gold_dois()
    old  = set(pd.read_csv(OLD_SYNTH)["doi"]) if os.path.exists(OLD_SYNTH) else set()
    done = set(pd.read_csv(NEW_SYNTH)["doi"]) if os.path.exists(NEW_SYNTH) else set()

    pool = df[~df["doi"].isin(gold | old | done)].copy()
    # Stratify by venue so the queries span the whole corpus, not one journal.
    frac = min(1.0, args.n / max(1, len(pool)))
    sample = (pool.groupby("venue", group_keys=False)
                  .apply(lambda g: g.sample(max(1, round(len(g) * frac)), random_state=7))
                  .head(args.n))
    print(f"[gen] {len(sample)} papers (model={args.model}); excluded {len(gold)} gold, "
          f"{len(old)} old-synth, {len(done)} already done")

    SYS = "You write realistic IS-researcher search queries and reply with JSON only."
    header_needed = not os.path.exists(NEW_SYNTH)
    cost = 0.0
    with open(NEW_SYNTH, "a", encoding="utf-8") as f:
        if header_needed:
            f.write("query,doi\n")
        for i, (_, p) in enumerate(sample.iterrows(), 1):
            user = _PROMPT.format(n=QUERIES_PER_PAPER, title=p["title"],
                                  abstract=str(p["abstract"])[:400],
                                  theories=p["theories_used"] if pd.notna(p.get("theories_used")) else "Not specified")
            r = llm.chat(cfg, SYS, user, max_tokens=cfg.get("max_tokens", 3000))
            cost += r.get("cost_yuan", 0) or 0
            if not r.get("ok"):
                continue
            try:
                qs = json.loads(r["content"]).get("queries", [])
            except Exception:
                continue
            for q in qs:
                q = str(q).replace('"', "'").strip()
                if 3 <= len(q.split()) <= 25:
                    f.write(f'"{q}",{p["doi"]}\n')
            if i % 50 == 0:
                f.flush()
                print(f"  {i}/{len(sample)}  cost=¥{cost:.2f}")
    print(f"[gen] done. total cost ¥{cost:.2f} → {os.path.relpath(NEW_SYNTH, BACK)}")


# ── build ────────────────────────────────────────────────────────────────────

def _encode_queries(queries):
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(BGE_MODEL)
    return m.encode([BGE_QPREFIX + q for q in queries], batch_size=64,
                    show_progress_bar=True, convert_to_numpy=True, normalize_embeddings=True).astype("float32")


def cmd_build(args):
    os.makedirs(FT_DIR, exist_ok=True)
    df   = pd.read_csv(CLASSIFIED_CSV).reset_index(drop=True)
    gold = _gold_dois()
    doi_to_row = {d: i for i, d in enumerate(df["doi"])}
    theories = {d: str(t) for d, t in zip(df["doi"], df["theories_used"]) if pd.notna(t)}

    # Combine old + new synthetic pairs, drop any positive that is a gold paper.
    frames = []
    if os.path.exists(OLD_SYNTH):
        frames.append(pd.read_csv(OLD_SYNTH)[["query", "doi"]])
    if os.path.exists(NEW_SYNTH):
        frames.append(pd.read_csv(NEW_SYNTH)[["query", "doi"]])
    pairs = pd.concat(frames, ignore_index=True)
    pairs = pairs[~pairs["doi"].isin(gold) & pairs["doi"].isin(doi_to_row)].drop_duplicates()
    print(f"[build] {len(pairs)} (query,positive) pairs over {pairs['doi'].nunique()} papers "
          f"(gold papers excluded)")

    # Corpus embeddings (bge-large) for hard-negative mining — reuse the eval cache.
    emb = np.load(BGE_EMB).astype("float32")
    emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-9
    qv = _encode_queries(pairs["query"].tolist())

    rng = random.Random(7)
    rows, used = [], set()
    SIM_CEIL = 0.92                        # above this a "negative" is likely a near-duplicate / truly relevant
    for (q, pos), qvec in zip(pairs[["query", "doi"]].itertuples(index=False), qv):
        prow = doi_to_row[pos]
        sims = emb @ qvec
        order = np.argsort(-sims)[:80]
        pos_th = theories.get(pos, "")
        negs = []
        for idx in order[5:]:              # skip the top few (likely the positive / true relevants)
            d = df["doi"].iloc[idx]
            if d == pos or idx == prow:
                continue
            if sims[idx] > SIM_CEIL:
                continue
            if pos_th and theories.get(d, "") and pos_th == theories.get(d):
                continue                   # same theory → probably actually relevant
            negs.append(d)
            if len(negs) >= args.neg:
                break
        if not negs:
            continue
        rows.append({"query": q, "pos": pos, "negs": negs})
        used.update([pos, *negs])

    rng.shuffle(rows)
    n_val = max(1, int(len(rows) * 0.1))
    val, train = rows[:n_val], rows[n_val:]

    def dump(path, data):
        with open(path, "w", encoding="utf-8") as f:
            for r in data:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    dump(os.path.join(FT_DIR, "train.jsonl"), train)
    dump(os.path.join(FT_DIR, "val.jsonl"), val)
    texts = (df["title"].fillna("") + ". " + df["abstract"].fillna(""))
    pas = df[df["doi"].isin(used)][["doi"]].copy()
    pas["text"] = [texts.iloc[doi_to_row[d]] for d in pas["doi"]]
    pas.to_csv(os.path.join(FT_DIR, "passages.csv"), index=False)

    print(f"[build] train={len(train)}  val={len(val)}  passages={len(pas)} → {os.path.relpath(FT_DIR, BACK)}/")
    print("[build] next: fine-tune on Colab (colab/fine-tuning/06_finetune_bge.ipynb) with these 3 files.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen");   g.add_argument("--n", type=int, default=3500); g.add_argument("--model", default="deepseek"); g.set_defaults(fn=cmd_gen)
    b = sub.add_parser("build"); b.add_argument("--neg", type=int, default=4); b.set_defaults(fn=cmd_build)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
