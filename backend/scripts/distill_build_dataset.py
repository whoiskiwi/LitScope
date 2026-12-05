#!/usr/bin/env python3
"""distill_build_dataset.py — Stage 2 of distillation: turn the 3-LLM-agreed labels into a
training matrix for the student.

Teacher signal = the labels at least `--need` of the production models agree on, over EVERY
labelling tag at the current codebook version (reuses build_display_labels.agree, the exact
consensus rule the site shows). Features = the production embeddings, row-aligned to
papers_classified.csv, so X = papers_embeddings.npy[row] with no DOI join (the labeller's
`row` IS the embedding index; see clean_corpus.py).

Targets = the 8 filterable controlled facets + the manipulation binary (labels.FACETS). Each
is multi-label; is_topic unions primary+related. theory / free-text / level_of_analysis are
left out (open-vocabulary or hidden).

Writes data/distill/dataset.npz (rows, X, one multi-hot Y per facet) and data/distill/vocab.json
(facet -> [value ids] in codebook order). Run from backend/ with PYTHONPATH=.

  python scripts/distill_build_dataset.py [--need 3] [--models deepseek,minimax,qwen]
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import CLASSIFIED_CSV, DATA_DIR, EMBEDDINGS_FILE
from litscope.labeling import codebook
from build_display_labels import agree, RUNS   # reuse the consensus rule + the runs path

OUT_DIR = os.path.join(DATA_DIR, "distill")

# The student's target facets (= labels.FACETS, minus nothing). manipulation is the binary node.
STUDENT_FACETS = ["is_topic", "research_tradition", "research_focus", "method.design",
                  "method.data_source", "method.analysis", "evidence_type", "application_domain"]


def facet_vocab(cb):
    """{facet: [value id, ...] in codebook order}. research_focus includes its level-2 children."""
    vocab = {}
    for f in STUDENT_FACETS:
        ids = [v["id"] for v in cb.controlled[f].values]
        if f == "research_focus":
            for v in cb.controlled[f].values:
                ids += [c["id"] for c in v.get("children", [])]
        vocab[f] = ids
    vocab["manipulation"] = ["yes"]          # single binary column
    return vocab


def load_all_runs(version):
    """{(row, model): latest ok record} across EVERY tag at this codebook version."""
    out = {}
    for path in RUNS:
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r.get("codebook_version") == version and r.get("status") == "ok":
                    out[(r["row"], r["model"])] = r      # later line wins (newest)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--need", type=int, default=3)
    ap.add_argument("--models", default="deepseek,minimax,qwen")
    args = ap.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)

    cb     = codebook.load()
    models = args.models.split(",")
    vocab  = facet_vocab(cb)
    col    = {f: {v: i for i, v in enumerate(ids)} for f, ids in vocab.items()}

    runs = load_all_runs(cb.version)
    papers, _, _, incomplete = agree(runs, models, args.need, cb)
    rows = sorted(int(r) for r in papers)
    print(f"[build] codebook {cb.version}; {len(rows)} papers with >={args.need}/{len(models)} agreement "
          f"({len(incomplete)} had too few answers)")

    emb = np.load(EMBEDDINGS_FILE)
    if emb.shape[0] != sum(1 for _ in open(CLASSIFIED_CSV)) - 1:
        print(f"[warn] emb rows {emb.shape[0]} != csv rows; rows are positional indices, proceeding")
    X = emb[rows].astype("float32")

    # multi-hot Y per facet
    Y = {f: np.zeros((len(rows), len(vocab[f])), dtype="int8") for f in vocab}
    for i, row in enumerate(rows):
        for l in papers[str(row)]["labels"]:
            f, v = l["facet"], l["value"]
            if f in col and v in col[f]:
                Y[f][i, col[f][v]] = 1

    npz = {"rows": np.array(rows), "X": X}
    for f in vocab:
        npz["Y__" + f] = Y[f]
    np.savez_compressed(os.path.join(OUT_DIR, "dataset.npz"), **npz)
    json.dump(vocab, open(os.path.join(OUT_DIR, "vocab.json"), "w"), ensure_ascii=False, indent=1)

    print(f"[build] X={X.shape}  facets={len(vocab)}")
    for f in vocab:
        pos = Y[f].sum(0)
        print(f"  {f:22} classes={len(vocab[f]):2}  positives/class: "
              f"min={pos.min()} median={int(np.median(pos))} max={pos.max()}  (total labels {int(pos.sum())})")
    print(f"[build] → {os.path.relpath(OUT_DIR, '.')}/dataset.npz + vocab.json")


if __name__ == "__main__":
    main()
