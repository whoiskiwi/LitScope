#!/usr/bin/env python3
"""distill_train.py — Stage 3+4 of distillation: train the student + the honest gate.

For every (facet, class) the teacher labelled enough of, train a binary classifier on the
embeddings (StandardScaler -> LogisticRegression, class_weight='balanced'), measure it with
5-fold out-of-fold CV, pick the probability threshold that maximises F1, and GATE: a class is
"trusted" (the student will label it) only if it has >= MIN_POS positives and CV-F1 >= F1_MIN.
Everything else stays teacher-only (the student abstains).

Reads data/distill/{dataset.npz,vocab.json}; writes data/models/facet_students.pkl (the bundle
distill_predict.py loads) and data/distill/REPORT.md (per-class P/R/F1/support + what's gated in).

  python scripts/distill_train.py [--min-pos 12] [--f1-min 0.60]
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import DATA_DIR

DIST   = os.path.join(DATA_DIR, "distill")
MODELS = os.path.join(DATA_DIR, "models")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-pos", type=int, default=12, help="min positives to even consider a class")
    ap.add_argument("--f1-min", type=float, default=0.60, help="min CV macro-F1 for the student to own a class")
    args = ap.parse_args()

    import joblib
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.metrics import precision_recall_fscore_support

    d = np.load(os.path.join(DIST, "dataset.npz"))
    vocab = json.load(open(os.path.join(DIST, "vocab.json")))
    X = d["X"]
    print(f"[train] X={X.shape}; {len(vocab)} facets; min_pos={args.min_pos} f1_min={args.f1_min}")

    bundle = {"vocab": vocab, "facets": {}}      # facets[f] = {class: {pipeline, threshold, cv_f1, support, trusted}}
    report = ["# Distillation student — per-class report\n",
              f"X={X.shape[0]} teacher papers, {X.shape[1]}-dim embeddings. "
              f"Gate: support >= {args.min_pos} AND CV-F1 >= {args.f1_min}.\n",
              "| facet | class | support | precision | recall | F1 | trusted |",
              "|---|---|--:|--:|--:|--:|:--:|"]

    for f, ids in vocab.items():
        Y = d["Y__" + f]
        bundle["facets"][f] = {}
        for j, cls in enumerate(ids):
            y = Y[:, j].astype(int)
            npos = int(y.sum())
            if npos < args.min_pos or npos > len(y) - 3:          # too rare (or too common to split)
                bundle["facets"][f][cls] = {"trusted": False, "support": npos,
                                            "cv_f1": None, "pipeline": None, "threshold": 0.5}
                report.append(f"| {f} | {cls} | {npos} | — | — | — | — |")
                continue
            pipe = make_pipeline(StandardScaler(),
                                 LogisticRegression(max_iter=2000, class_weight="balanced", C=1.0))
            k = min(5, npos)
            cv = StratifiedKFold(n_splits=k, shuffle=True, random_state=7)
            proba = cross_val_predict(pipe, X, y, cv=cv, method="predict_proba")[:, 1]
            # threshold that maximises F1 on the out-of-fold scores
            ts = np.unique(np.round(proba, 3))
            best = max(((t,) + precision_recall_fscore_support(y, proba >= t, average="binary",
                                                               zero_division=0)[:3] for t in ts),
                       key=lambda z: z[3])
            thr, prec, rec, f1 = best
            trusted = f1 >= args.f1_min
            pipe.fit(X, y)                                         # final model on all data
            bundle["facets"][f][cls] = {"trusted": bool(trusted), "support": npos,
                                        "cv_f1": round(float(f1), 3), "pipeline": pipe, "threshold": float(thr)}
            report.append(f"| {f} | {cls} | {npos} | {prec:.2f} | {rec:.2f} | {f1:.2f} | "
                          f"{'yes' if trusted else 'no'} |")

    os.makedirs(MODELS, exist_ok=True)
    joblib.dump(bundle, os.path.join(MODELS, "facet_students.pkl"))

    # per-facet summary
    report.append("\n## Per-facet summary (trusted classes / total, mean CV-F1 of trusted)\n")
    report.append("| facet | trusted/total | mean F1 (trusted) |")
    report.append("|---|--:|--:|")
    for f, cls_map in bundle["facets"].items():
        trusted = [c for c in cls_map.values() if c["trusted"]]
        mf1 = np.mean([c["cv_f1"] for c in trusted]) if trusted else float("nan")
        report.append(f"| {f} | {len(trusted)}/{len(cls_map)} | {mf1:.2f} |")
    open(os.path.join(DIST, "REPORT.md"), "w").write("\n".join(report) + "\n")

    tot = sum(len(m) for m in bundle["facets"].values())
    tru = sum(c["trusted"] for m in bundle["facets"].values() for c in m.values())
    print(f"[train] trusted {tru}/{tot} (facet,class) pairs → {MODELS}/facet_students.pkl")
    print(f"[train] report → {DIST}/REPORT.md")


if __name__ == "__main__":
    main()
