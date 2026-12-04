"""
scripts/build_display_labels.py — Keep only the labels enough models agree on, for showing on the site.

For each paper in a run, a label is shown when at least --need of the --models gave it
after validation (kept, not set aside for review). By default every model must agree:
on the 49 test papers that rule showed 37 labels with none wrong, against 4 wrong for
"2 of 3" (scripts/score_blind.py). Controlled labels must match exactly; research-focus
parents implied by a sub-focus count too. A theory is shown when every model names it
(names compared on their words, ignoring "theory", "perspective" and the like).
Free-text facts (subject, setting, measured variables) are not shown.

Writes data/labels/display_<tag>.json and prints how many labels each facet keeps.

Usage (from backend/):
  python scripts/build_display_labels.py --tag pilot [--models minimax,deepseek,qwen] [--need 3]
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import DATA_DIR
from litscope.labeling import codebook

RUNS  = [os.path.join(DATA_DIR, "labels", "runs.jsonl")]
CLEAN = os.path.join(DATA_DIR, "papers_clean.csv")
_THEORY_STOP = {"theory", "theories", "the", "of", "and", "a", "s", "perspective", "framework",
                "lens", "view", "paradigm", "approach"}


def theory_key(name: str) -> frozenset:
    words = re.findall(r"[a-z0-9]+", name.lower().replace("organisation", "organization"))
    return frozenset(w for w in words if w not in _THEORY_STOP)


def same_theory(a: frozenset, b: frozenset) -> bool:
    return bool(a) and bool(b) and (a <= b or b <= a)


def load_runs(tag, version):
    """{(row, model): latest ok record} for one tag and codebook version."""
    out = {}
    for path in RUNS:
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r["tag"] == tag and r["codebook_version"] == version and r["status"] == "ok":
                    out[(r["row"], r["model"])] = r
    return out


def agree(runs, models, need, cb):
    """Labels at least `need` of `models` gave, per paper.
    Returns ({row: {"labels": [...], "theories": [...]}}, given, shown, rows without enough answers);
    given / shown count papers per (facet, value)."""
    given, shown = defaultdict(int), defaultdict(int)
    papers, incomplete = {}, []
    for row in sorted({row for row, _ in runs}):
        answers = {m: runs.get((row, m)) for m in models}
        if sum(a is not None for a in answers.values()) < need:
            incomplete.append(row)
            continue
        votes, theories = defaultdict(set), []
        for m, a in answers.items():
            for l in (a["validation"]["labels"] if a else []):
                if l["facet"] in cb.controlled:
                    votes[(l["facet"], l["value"])].add(m)
                elif l["facet"] == "manipulated_observed.manipulation" and l["value"] == "yes":
                    votes[("manipulation", "yes")].add(m)
                elif l["facet"] == "theory":
                    theories.append((m, l["value"]))
        labels = []
        for key, ms in sorted(votes.items()):
            given[key] += 1
            if len(ms) >= need:
                shown[key] += 1
                labels.append({"facet": key[0], "value": key[1], "votes": len(ms)})
        shown_theories, seen = [], []
        for m, name in theories:                     # one group per theory, however each model wrote it
            k = theory_key(name)
            if any(same_theory(k, s) for s in seen):
                continue
            seen.append(k)
            group = [(m2, n2) for m2, n2 in theories if same_theory(k, theory_key(n2))]
            given[("theory", "*")] += 1
            if len({m2 for m2, _ in group}) >= need:
                shown[("theory", "*")] += 1
                shown_theories.append(min((n2 for _, n2 in group), key=len))
        papers[str(row)] = {"labels": labels, "theories": shown_theories}
    return papers, given, shown, incomplete


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--models", default="minimax,deepseek,qwen")
    ap.add_argument("--need", type=int, help="models that must agree (default: all of them)")
    args = ap.parse_args()

    cb     = codebook.load()
    models = args.models.split(",")
    need   = args.need or len(models)
    runs   = load_runs(args.tag, cb.version)
    clean  = pd.read_csv(CLEAN).set_index("row")
    names  = {(f, v["id"]): v.get("zh", v["name"]) for f, fc in cb.controlled.items() for v in fc.values}
    for v in cb.controlled["research_focus"].values:
        for c in v.get("children", []):
            names[("research_focus", c["id"])] = c.get("zh", c["name"])

    papers, given, shown, incomplete = agree(runs, models, need, cb)
    for row, p in papers.items():
        p.update(doi=clean.at[int(row), "doi"], title=clean.at[int(row), "title"])

    out = os.path.join(DATA_DIR, "labels", f"display_{args.tag}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"tag": args.tag, "codebook_version": cb.version, "models": models, "need": need,
                   "papers": papers}, f, ensure_ascii=False, indent=1)

    print(f"run '{args.tag}', codebook {cb.version}: {len(papers)} papers, shown when {need} of "
          f"{len(models)} ({', '.join(models)}) agree; {len(incomplete)} papers without enough answers"
          f"{': ' + str(incomplete[:10]) if incomplete else ''}\n")
    print(f"{'facet':<20} {'value':<34} {'given':>6} {'shown':>6}")
    for facet in list(cb.controlled) + ["manipulation", "theory"]:
        keys = sorted((k for k in given if k[0] == facet), key=lambda k: -shown[k])
        for k in keys:
            print(f"{facet:<20} {k[1][:22] + ' ' + names.get(k, '')[:10]:<34} {given[k]:>6} {shown[k]:>6}")
    total_given, total_shown = sum(given.values()), sum(shown.values())
    print(f"\n{'all':<55} {total_given:>6} {total_shown:>6}  → {out}")


if __name__ == "__main__":
    main()
