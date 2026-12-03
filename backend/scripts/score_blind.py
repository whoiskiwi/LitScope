"""
scripts/score_blind.py — Score the old (codebook 0.1.1) and new labelling runs on the blind
set against the reference answers in data/eval/blind_reference.csv.

For each judgement, model and version: wrong labels (the model gave it, the reference says
no), missed labels (the reference says yes, the model did not give it), correct ones.
References marked "unclear" are not scored. A separate list shows the cases where most
models agreed and were wrong — majority voting cannot fix those.

Usage (from backend/): python scripts/score_blind.py [--cases]
"""

import argparse
import json
import os
import sys
from collections import defaultdict

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import DATA_DIR

REF      = os.path.join(DATA_DIR, "eval", "blind_reference.csv")
VERSIONS = {"old 0.1.1": os.path.join(DATA_DIR, "labels", "runs_v011.jsonl"),
            "new 0.2.1": os.path.join(DATA_DIR, "labels", "runs.jsonl")}
MODELS   = ["deepseek", "kimi", "glm", "glm_flash", "minimax", "ling", "qwen"]
CHECKS   = ["ai_topic", "tech_adoption", "gov_records", "firm_records", "manipulation", "theory"]


def load(path):
    latest = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["tag"] == "blind":
                latest[(r["row"], r["model"])] = r
    return latest


def predict(run, theory_names):
    """{check: True / False / None (not answerable in this version)} for one model answer."""
    if run["status"] != "ok":
        return {c: None for c in CHECKS}
    labels = run["validation"]["labels"]
    has = lambda facet, value=None: any(l["facet"] == facet and (value is None or l["value"] == value) for l in labels)
    manip = [l["value"] for l in labels if l["facet"] == "manipulated_observed.manipulation"]
    theories = [l["value"] for l in labels if l["facet"] == "theory"]
    old = run["codebook_version"].startswith("0.1")
    return {
        "ai_topic":      has("is_topic", "ai_analytics_decision_support"),
        "tech_adoption": has("is_topic", "adoption_user_behavior"),
        "gov_records":   has("method.data_source", "administrative_records") or has("method.data_source", "government_records"),
        "firm_records":  None if old else has("method.data_source", "firm_records"),
        "manipulation":  (manip[0] == "yes") if manip else has("manipulated_observed.changed"),
        # a theory counts as right only if it is the one the reference names
        "theory":        (any(any(k in t for k in theory_names) for t in theories) if theory_names else bool(theories)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", action="store_true", help="list every wrong / missed label")
    args = ap.parse_args()

    ref  = pd.read_csv(REF).set_index("row")
    runs = {v: load(p) for v, p in VERSIONS.items()}
    tally = defaultdict(lambda: defaultdict(int))     # (version, model, check) -> counts
    votes = defaultdict(list)                         # (version, row, check) -> [prediction]
    cases = []
    cost  = {v: sum(r["cost_yuan"] for r in rs.values()) for v, rs in runs.items()}

    for version, rs in runs.items():
        for row in ref.index:
            names = [k for k in str(ref.at[row, "theory_names"]).split("|") if k and k != "nan"]
            for model in MODELS:
                run = rs.get((row, model))
                pred = predict(run, names if ref.at[row, "theory"] == "yes" else []) if run else {c: None for c in CHECKS}
                for check in CHECKS:
                    truth, p = ref.at[row, check], pred[check]
                    if truth == "unclear" or p is None:
                        continue
                    votes[(version, row, check)].append(p)
                    t = tally[(version, model, check)]
                    if truth == "yes":
                        t["should"] += 1
                        t["correct" if p else "missed"] += 1
                    else:
                        t["should_not"] += 1
                        t["wrong" if p else "correct"] += 1
                    if (truth == "yes") != p:
                        cases.append((version, check, row, model, "missed" if truth == "yes" else "wrong"))

    # ── 1. per judgement, both versions, all models together ──
    print("Wrong = label given but reference says no.  Missed = reference says yes, label not given.\n")
    print(f"{'judgement':<15} {'scored yes/no':>13}   " + "   ".join(f"{v:^24}" for v in VERSIONS))
    print(f"{'':<15} {'(papers)':>13}   " + "   ".join(f"{'wrong':>7} {'missed':>7} {'correct':>8}" for _ in VERSIONS))
    for check in CHECKS:
        yes = (ref[check] == "yes").sum(); no = (ref[check] == "no").sum()
        cells = []
        for v in VERSIONS:
            w = sum(tally[(v, m, check)]["wrong"] for m in MODELS)
            mi = sum(tally[(v, m, check)]["missed"] for m in MODELS)
            ok = sum(tally[(v, m, check)]["correct"] for m in MODELS)
            n = w + mi + ok
            cells.append(f"{w:>7} {mi:>7} {ok:>4}/{n:<3}" if n else f"{'n/a (no such category)':>24}")
        print(f"{check:<15} {f'{yes}/{no}':>13}   " + "   ".join(cells))

    # ── 2. per model, all judgements together ──
    print(f"\n{'model':<10} " + "   ".join(f"{v + ': wrong / missed':>26}" for v in VERSIONS))
    for m in MODELS:
        cells = []
        for v in VERSIONS:
            w = sum(tally[(v, m, c)]["wrong"] for c in CHECKS if c != "firm_records")
            mi = sum(tally[(v, m, c)]["missed"] for c in CHECKS if c != "firm_records")
            cells.append(f"{w:>13} / {mi:<10}")
        print(f"{m:<10} " + "   ".join(cells))
    print("(firm_records left out of the per-model totals: the old codebook had no such category)")

    # ── 3. cases where most models agreed on the wrong answer ──
    print("\nMajority wrong (4+ of 7 models agree, reference disagrees):")
    for v in VERSIONS:
        bad = []
        for (version, row, check), ps in votes.items():
            if version != v or len(ps) < 4:
                continue
            yes_votes = sum(ps)
            majority = yes_votes >= 4 if yes_votes >= 4 or len(ps) - yes_votes >= 4 else None
            if majority is not None and majority != (ref.at[row, check] == "yes"):
                bad.append(f"row {row} {check} (ref {ref.at[row, check]}, {yes_votes}/{len(ps)} said yes)")
        print(f"  {v}: {len(bad)}")
        for b in sorted(bad):
            print(f"    {b}")

    print("\ncost: " + ", ".join(f"{v} ¥{c:.2f}" for v, c in cost.items()))
    if args.cases:
        print("\nAll wrong / missed labels:")
        for c in sorted(cases):
            print("  ", *c)


if __name__ == "__main__":
    main()
