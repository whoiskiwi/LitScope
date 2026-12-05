#!/usr/bin/env python3
"""distill_predict.py — Stage 5 of distillation: label the rest of the corpus with the student
and emit one display file the site serves unchanged.

Teacher papers (>= need models agreed) keep their agreed, evidence-backed labels (source
"teacher", authoritative). Every other label_ready, non-duplicate paper gets the student's
prediction from its embedding — only for (facet, class) pairs the gate trusted (source
"student", evidence empty). research_focus parents are implied from predicted children.

Output schema == build_display_labels' display_<tag>.json, so litscope/labels.py loads it with
no change; point config.DISPLAY_LABELS at it to go live. Run from backend/ with PYTHONPATH=.

  python scripts/distill_predict.py [--out display_distill.json]
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import CLASSIFIED_CSV, CLEAN_CSV, DATA_DIR, EMBEDDINGS_FILE
from litscope.labeling import codebook
from build_display_labels import agree
from distill_build_dataset import load_all_runs

MODELS = os.path.join(DATA_DIR, "models")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="deepseek,minimax,qwen")
    ap.add_argument("--need", type=int, default=3)
    ap.add_argument("--out", default="display_distill.json")
    args = ap.parse_args()

    import joblib
    bundle = joblib.load(os.path.join(MODELS, "facet_students.pkl"))
    vocab  = bundle["vocab"]
    cb     = codebook.load()

    # id -> display name/zh (controlled facets + research_focus children)
    names = {(f, v["id"]): v for f, fc in cb.controlled.items() for v in fc.values}
    for v in cb.controlled["research_focus"].values:
        for c in v.get("children", []):
            names[("research_focus", c["id"])] = c
    rf_parent = dict(cb.controlled["research_focus"].parent)

    clean = pd.read_csv(CLEAN_CSV).set_index("row")
    classified = pd.read_csv(CLASSIFIED_CSV, usecols=["doi", "authors", "url"])
    emb = np.load(EMBEDDINGS_FILE)

    def meta(row):
        c, raw = clean.loc[row], classified.iloc[row]
        t = lambda v: None if pd.isna(v) else str(v)
        return {"doi": c["doi"], "title": c["title"], "journal": c["journal"], "year": int(c["year"]),
                "authors": t(raw["authors"]), "url": t(raw["url"]), "abstract": t(c["abstract"])}

    out_papers = {}

    # ── teacher papers: the agreed labels, with evidence text ────────────────
    runs = load_all_runs(cb.version)
    teacher, _, _, _ = agree(runs, args.models.split(","), args.need, cb)
    teacher_rows = {int(r) for r in teacher}
    for row in sorted(teacher_rows):
        _, sentences = codebook.user_message(clean.at[row, "title"], clean.at[row, "abstract"])
        labels = []
        for l in teacher[str(row)]["labels"]:
            v = names.get((l["facet"], l["value"]), {})
            labels.append({"facet": l["facet"], "value": l["value"], "name": v.get("name", l["value"]),
                           "zh": v.get("zh", ""), "evidence": [sentences[s] for s in l["sentences"] if s in sentences]})
        theories = [{"name": t["name"], "evidence": [sentences[s] for s in t["sentences"] if s in sentences]}
                    for t in teacher[str(row)]["theories"]]
        out_papers[str(row)] = {**meta(row), "labelled_from": row, "source": "teacher",
                                "labels": labels, "theories": theories}

    # ── student papers: predict label_ready, non-duplicate rows not already labelled ──
    ready = clean.index[(clean["label_ready"] == 1) & (clean["duplicate_of"].isna())].tolist()
    todo = [r for r in ready if r not in teacher_rows]
    Xs = emb[todo].astype("float32")
    print(f"[predict] teacher papers {len(teacher_rows)}; student predicting {len(todo)}")

    # one pass per trusted (facet, class)
    pred = {r: [] for r in todo}                         # row -> [(facet, value)]
    for f, cls_map in bundle["facets"].items():
        for cls, m in cls_map.items():
            if not m["trusted"] or m["pipeline"] is None:
                continue
            p = m["pipeline"].predict_proba(Xs)[:, 1]
            hit = p >= m["threshold"]
            for i, r in enumerate(todo):
                if hit[i]:
                    pred[r].append((f, cls))

    for r in todo:
        vals = set(pred[r])
        for f, cls in list(vals):                        # research_focus: a child implies its parent
            if f == "research_focus" and cls in rf_parent:
                vals.add(("research_focus", rf_parent[cls]))
        if not vals:
            continue                                     # no trusted prediction -> leave unlabelled
        labels = []
        for f, cls in sorted(vals):
            v = names.get((f, cls), {})
            labels.append({"facet": f, "value": cls, "name": v.get("name", cls), "zh": v.get("zh", ""),
                           "evidence": []})
        out_papers[str(r)] = {**meta(r), "labelled_from": r, "source": "student",
                              "labels": labels, "theories": []}

    out = os.path.join(DATA_DIR, "labels", args.out)
    json.dump({"tag": "distill", "codebook_version": cb.version, "models": args.models.split(","),
               "need": args.need, "hidden_facets": ["level_of_analysis"], "dropped": [], "merged_duplicates": [],
               "papers": out_papers}, open(out, "w"), ensure_ascii=False, indent=1)

    n_student = sum(p["source"] == "student" for p in out_papers.values())
    print(f"[predict] {len(out_papers)} papers total: {len(teacher_rows)} teacher + {n_student} student "
          f"({len(todo) - n_student} student papers got no trusted label) → {out}")


if __name__ == "__main__":
    main()
