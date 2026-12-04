"""
scripts/score_display.py — How many of the labels the site would show are right, on a check set.

The check references (data/eval/<set>_reference.json) were written blind — without seeing
any model output — for every facet: per facet "yes" (clearly applies) and "acceptable"
(defensible either way). A shown label is right if the reference says yes, debatable if
it says acceptable (or manipulation "unclear"), wrong otherwise. Theories match on their
words (build_display_labels.theory_key). A research-focus parent counts as yes when one
of its sub-focuses is yes; a sub-focus under a parent the reference names only at the top
level counts as debatable.

Compares display rules: each model alone, 2 of 3 and 3 of 3.

Usage (from backend/):
  python scripts/score_display.py --tag pilot [--set pilot_check,pilot_rest] [--wrong]
"""

import argparse
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from build_display_labels import agree, load_runs, same_theory, theory_key
from litscope.config import DATA_DIR
from litscope.labeling import codebook

EVAL = os.path.join(DATA_DIR, "eval")


def verdicts(ref, shown, parents):
    """[(facet, value, "right" | "debatable" | "wrong")] for one paper's shown labels."""
    out = []
    for l in shown["labels"]:
        f, v = l["facet"], l["value"]
        if f == "manipulation":
            out.append((f, v, {"yes": "right", "unclear": "debatable"}.get(ref["manipulation"], "wrong")))
            continue
        yes, ok = set(ref[f]["yes"]), set(ref[f]["acceptable"])
        if f == "research_focus":
            yes |= {parents[c] for c in yes if c in parents}
            ok  |= {parents[c] for c in ok if c in parents}
            if v in parents and parents[v] in yes | ok and v not in yes | ok:
                ok.add(v)
        out.append((f, v, "right" if v in yes else "debatable" if v in ok else "wrong"))
    for t in shown["theories"]:
        name = t["name"] if isinstance(t, dict) else t
        k = theory_key(name)
        hit = lambda names: any(same_theory(k, theory_key(n)) for n in names)
        out.append(("theory", name, "right" if hit(ref["theories"]["yes"])
                    else "debatable" if hit(ref["theories"]["acceptable"]) else "wrong"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--set", default="pilot_check", help="reference file(s), comma-separated")
    ap.add_argument("--models", default="minimax,deepseek,qwen")
    ap.add_argument("--wrong", action="store_true", help="list every wrong label under the strictest rule")
    args = ap.parse_args()

    cb      = codebook.load()
    parents = cb.controlled["research_focus"].parent
    refs    = {r["row"]: r for name in args.set.split(",")
               for r in json.load(open(os.path.join(EVAL, f"{name}_reference.json")))}
    runs    = {k: r for k, r in load_runs(args.tag, cb.version).items() if k[0] in refs}
    models  = args.models.split(",")
    rules   = [(m, [m], 1) for m in models] + [(f"2 of {len(models)}", models, 2), (f"{len(models)} of {len(models)}", models, len(models))]
    facets  = list(cb.controlled) + ["manipulation", "theory"]

    print(f"check set '{args.set}': {len(refs)} papers with blind references; run '{args.tag}' (codebook {cb.version})")
    print("right = reference says yes; debatable = reference says acceptable; wrong = neither; "
          "found = right labels / labels the reference says yes\n")
    print(f"{'rule':<14} {'papers':>6} {'shown':>6} {'right':>6} {'debat.':>6} {'wrong':>6} {'% wrong':>8} {'found':>9}   wrong by facet")
    worst = None
    for name, ms, need in rules:
        papers, *_ = agree(runs, ms, need, cb)
        n, per = defaultdict(int), defaultdict(lambda: defaultdict(int))
        wrong_list = []
        for row, shown in papers.items():
            for f, v, verdict in verdicts(refs[int(row)], shown, parents):
                n[verdict] += 1; per[f][verdict] += 1
                if verdict == "wrong":
                    wrong_list.append((f, v, int(row)))
        total = sum(n.values())
        ref_yes = sum(len(set(refs[int(row)][f]["yes"]) | ({parents[c] for c in refs[int(row)][f]["yes"] if c in parents}
                                                             if f == "research_focus" else set()))
                      for row in papers for f in cb.controlled) \
            + sum(refs[int(row)]["manipulation"] == "yes" for row in papers) \
            + sum(len(refs[int(row)]["theories"]["yes"]) for row in papers)
        detail = "  ".join(f"{f.replace('method.', '')} {per[f]['wrong']}/{sum(per[f].values())}" for f in facets if per[f]["wrong"])
        print(f"{name:<14} {len(papers):>6} {total:>6} {n['right']:>6} {n['debatable']:>6} {n['wrong']:>6} "
              f"{n['wrong'] / total if total else 0:>8.1%} {n['right']:>4}/{ref_yes:<4}   {detail}")
        worst = (name, papers, per, wrong_list)

    name, papers, per, wrong_list = worst
    print(f"\nRule '{name}', per facet: shown / right / debatable / wrong")
    for f in facets:
        p = per[f]
        if sum(p.values()):
            print(f"  {f:<20} {sum(p.values()):>4} {p['right']:>5} {p['debatable']:>5} {p['wrong']:>5}")
    if args.wrong:
        print(f"\nWrong labels under '{name}':")
        for f, v, row in sorted(wrong_list):
            print(f"  {f:<20} {v:<34} row {row}   ref yes={refs[row][f]['yes'] if f in refs[row] and isinstance(refs[row][f], dict) else refs[row].get(f)}"
                  f"  note: {refs[row]['note'][:140]}")


if __name__ == "__main__":
    main()
