"""
scripts/score_blind.py — Score labelling runs on a blind set against reference answers
written before any model saw the papers, and trace every error to the step it came from.

Sets: "blind" (29 papers, data/eval/blind_reference.csv plus the dated revisions in
blind_reference_revisions.csv) and "fresh" (20 papers, data/eval/fresh_reference.csv).
Versions are told apart by the codebook version stored in each run record.

Each judgement on each paper ends as correct, wrong (label given, reference says no),
missed (reference says yes, label not given) or pending (the model answered "unclear",
or the validator set the label aside for review). References marked "unclear" are not
scored. ai_topic is the whole category "AI, Data Analytics & Decision Support".

Sections: 1. all models summed per judgement; 2. per model; 3. display rules, each paper
and judgement counted once (single models, 2 of 3, 4 of 7) — the gate uses 2 of 3;
4. where the errors came from; 5. majority wrong; cost. --cases lists every error.

Usage (from backend/):
  python scripts/score_blind.py [--set blind|fresh] [--refs v1|v2] [--revalidate] [--cases]
"""

import argparse
import json
import os
import sys
from collections import defaultdict

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import DATA_DIR
from litscope.labeling import codebook, validate as V

EVAL     = os.path.join(DATA_DIR, "eval")
RUNS     = [os.path.join(DATA_DIR, "labels", "runs_v011.jsonl"), os.path.join(DATA_DIR, "labels", "runs.jsonl")]
CLEAN    = os.path.join(DATA_DIR, "papers_clean.csv")
MODELS   = ["deepseek", "kimi", "glm", "glm_flash", "minimax", "ling", "qwen"]
CHEAP    = ["minimax", "deepseek", "qwen"]
CHECKS   = ["ai_topic", "tech_adoption", "gov_records", "firm_records", "manipulation", "theory"]
# Abstracts cleaned after some runs were made: runs before this time saw the old text.
CLEANING_FIXES = {4017: ("2026-12-03T22:45:00+00:00", "stray reference citation at the end of the abstract")}


def load_refs(name, which):
    ref = pd.read_csv(os.path.join(EVAL, f"{name}_reference.csv")).set_index("row")
    revised = {}
    path = os.path.join(EVAL, f"{name}_reference_revisions.csv")
    if which == "v2" and os.path.exists(path):
        for _, r in pd.read_csv(path).iterrows():
            assert ref.at[r["row"], r["judgement"]] == r["v1"], f"revision does not match v1: {dict(r)}"
            ref.at[r["row"], r["judgement"]] = r["v2"]
            revised[(r["row"], r["judgement"])] = r["reason"]
    return ref, revised


def load_runs(tag):
    """{version: {(row, model): latest record}}"""
    out = defaultdict(dict)
    for path in RUNS:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r["tag"] == tag:
                    out[r["codebook_version"]][(r["row"], r["model"])] = r
    return dict(sorted(out.items()))


def predict(run, theory_names):
    """{check: True / False / "pending" / None (not answerable in this version)} for one answer."""
    if run is None or run["status"] != "ok":
        return {c: None for c in CHECKS}
    v       = run["validation"]
    labels  = v["labels"]
    has     = lambda facet, value: any(l["facet"] == facet and l["value"] == value for l in labels)
    old     = run["codebook_version"].startswith("0.1")
    manip   = [l["value"] for l in labels if l["facet"] == "manipulated_observed.manipulation"]
    if manip:
        manipulation = {"yes": True, "no": False}.get(manip[0], "pending")
    else:
        manipulation = any(l["facet"] == "manipulated_observed.changed" for l in labels)
    # a theory counts as right only if it is the one the reference names
    match = lambda ts: any(any(k in t for k in theory_names) for t in ts) if theory_names else bool(ts)
    kept_th   = [l["value"] for l in labels if l["facet"] == "theory"]
    review_th = [l["value"] for l in v.get("review", []) if l["facet"] == "theory"]
    return {
        "ai_topic":      has("is_topic", "ai_analytics_decision_support"),
        "tech_adoption": has("is_topic", "adoption_user_behavior"),
        "gov_records":   has("method.data_source", "administrative_records") or has("method.data_source", "government_records"),
        "firm_records":  None if old else has("method.data_source", "firm_records"),
        "manipulation":  manipulation,
        "theory":        True if match(kept_th) else ("pending" if match(review_th) else False),
    }


def outcome(truth, p):
    if truth == "unclear" or p is None:
        return None
    if p == "pending":
        return "pending"
    if truth == "yes":
        return "correct" if p else "missed"
    return "wrong" if p else "correct"


def combine(preds, need):
    """A display rule: shown if `need` answers give the label, hidden if it cannot reach `need`."""
    out = {}
    for c in CHECKS:
        vs = [p[c] for p in preds if p[c] is not None]
        if not vs:
            out[c] = None
            continue
        yes, pend = sum(v is True for v in vs), sum(v == "pending" for v in vs)
        out[c] = True if yes >= need else (False if yes + pend < need else "pending")
    return out


def stage(run, check, result, row):
    """Which step produced this error."""
    if result == "wrong":
        return "model gave it, validator kept it"
    v = run["validation"]
    facet = {"ai_topic": ("is_topic", "ai_analytics_decision_support"),
             "tech_adoption": ("is_topic", "adoption_user_behavior"),
             "gov_records": ("method.data_source", "government_records"),
             "firm_records": ("method.data_source", "firm_records")}.get(check)
    if result == "pending":
        if check == "theory":
            return "validator set aside: " + ",".join({l["reason"] for l in v.get("review", []) if l["facet"] == "theory"})
        return "model answered unclear"
    if facet:
        removed = [x["reason"] for x in v["rejected"] if (x["facet"], x["value"]) == facet]
        if removed:
            return "validator removed: " + removed[0]
    return "model never gave it"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="blind", choices=["blind", "fresh"])
    ap.add_argument("--tag", help="run tag (default: the set name)")
    ap.add_argument("--refs", default="v2", choices=["v1", "v2"], help="v1 = references as first written")
    ap.add_argument("--revalidate", action="store_true", help="re-check stored answers with the current validator")
    ap.add_argument("--models", help="comma-separated (default: models present in every version)")
    ap.add_argument("--cases", action="store_true", help="list every wrong / missed / pending label")
    args = ap.parse_args()

    ref, revised = load_refs(args.set, args.refs)
    runs  = load_runs(args.tag or args.set)
    clean = pd.read_csv(CLEAN).set_index("row")
    if not runs:
        sys.exit(f"no runs tagged {args.tag or args.set!r}")
    versions = list(runs)
    if args.models:
        models = args.models.split(",")
    else:
        present = [{m for (_, m) in rs} for rs in runs.values()]
        models = [m for m in MODELS if all(m in p for p in present)]
    sentences = {row: codebook.user_message(clean.at[row, "title"], clean.at[row, "abstract"])[1] for row in ref.index}

    if args.revalidate:                          # quote-based 0.1 answers cannot be re-checked
        cb = codebook.load()
        for v, rs in runs.items():
            for r in rs.values():
                if not v.startswith("0.1") and r["status"] == "ok" and r["answer"]:
                    r["validation"] = V.validate(r["answer"], cb, sentences[r["row"]])

    names = {row: [k for k in str(ref.at[row, "theory_names"]).split("|") if k and k != "nan"]
                  if ref.at[row, "theory"] == "yes" else [] for row in ref.index}
    preds = {(v, row, m): predict(runs[v].get((row, m)), names[row]) for v in versions for row in ref.index for m in models}

    print(f"set '{args.set}': {len(ref)} papers, references {args.refs}"
          f"{f' ({len(revised)} revised)' if revised else ''}; models: {', '.join(models)}"
          f"{'; answers re-checked with the current validator' if args.revalidate else ''}")
    print("wrong = given but reference says no; missed = reference says yes, not given; "
          "pending = model said unclear or validator set aside\n")

    # ── 1. per judgement, all models summed ──
    tally = defaultdict(lambda: defaultdict(int))               # (version, model, check) -> outcome counts
    cases = []
    for (v, row, m), p in preds.items():
        for c in CHECKS:
            o = outcome(ref.at[row, c], p[c])
            if o:
                tally[(v, m, c)][o] += 1
                if o != "correct":
                    cases.append((v, c, row, m, o))
    head = "   ".join(f"{'codebook ' + v:^30}" for v in versions)
    print(f"{'judgement':<15} {'yes/no':>7}   {head}")
    print(f"{'':<15} {'':>7}   " + "   ".join(f"{'wrong':>6} {'missed':>6} {'pend':>5} {'correct':>10}" for _ in versions))
    for c in CHECKS:
        cells = []
        for v in versions:
            t = [tally[(v, m, c)] for m in models]
            w, mi, pe, ok = (sum(x[k] for x in t) for k in ("wrong", "missed", "pending", "correct"))
            n = w + mi + pe + ok
            cells.append(f"{w:>6} {mi:>6} {pe:>5} {ok:>5}/{n:<4}" if n else f"{'n/a (no such category)':>30}")
        print(f"{c:<15} {f'{(ref[c] == 'yes').sum()}/{(ref[c] == 'no').sum()}':>7}   " + "   ".join(cells))

    # ── 2. per model ──
    comparable = [c for c in CHECKS if all(sum(sum(tally[(v, m, c)].values()) for m in models) for v in versions)]
    print(f"\n{'model':<10} " + "   ".join(f"{v + ': wrong/missed/pend':>27}" for v in versions))
    for m in models:
        cells = []
        for v in versions:
            w, mi, pe = (sum(tally[(v, m, c)][k] for c in comparable) for k in ("wrong", "missed", "pending"))
            cells.append(f"{f'{w} / {mi} / {pe}':>27}")
        print(f"{m:<10} " + "   ".join(cells))
    if len(comparable) < len(CHECKS):
        print(f"(left out of the per-model totals: {', '.join(set(CHECKS) - set(comparable))} — not in every version)")

    # ── 3. display rules: each paper and judgement counted once ──
    rules = [(m, [m], 1) for m in models]
    if all(m in models for m in CHEAP):
        rules.append(("2 of 3 (" + "/".join(CHEAP) + ")", CHEAP, 2))
    if len(models) == 7:
        rules.append(("4 of 7", models, 4))
    print("\nDisplay rules — each paper × judgement counted once: wrong / missed / pending")
    print(f"{'rule':<34} " + "   ".join(f"{'codebook ' + v:>16}" for v in versions) + "    by judgement (last version)")
    gate = {}
    for name, ms, need in rules:
        cells, detail = [], ""
        for v in versions:
            n = defaultdict(int); per = defaultdict(lambda: defaultdict(int))
            for row in ref.index:
                p = combine([preds[(v, row, m)] for m in ms], need)
                for c in comparable:
                    o = outcome(ref.at[row, c], p[c])
                    if o:
                        n[o] += 1; per[c][o] += 1
            cells.append(f"{n['wrong']:>6} / {n['missed']:>2} / {n['pending']:>2}")
            detail = "  ".join(f"{c[:5]} {per[c]['wrong']}/{per[c]['missed']}/{per[c]['pending']}" for c in comparable)
            if need == 2:
                gate[v] = n
        print(f"{name:<34} " + "   ".join(f"{x:>16}" for x in cells) + f"    {detail}")
    if len(gate) >= 2:
        a, b = list(gate)[-2:]
        fewer_wrong = gate[b]["wrong"] < gate[a]["wrong"]
        no_more_missed = gate[b]["missed"] <= gate[a]["missed"]
        print(f"\nGATE (2 of 3, {a} → {b}): wrong {gate[a]['wrong']} → {gate[b]['wrong']} "
              f"({'fewer' if fewer_wrong else 'NOT fewer'}), missed {gate[a]['missed']} → {gate[b]['missed']} "
              f"({'not more' if no_more_missed else 'MORE'}), pending {gate[a]['pending']} → {gate[b]['pending']}  "
              f"⇒ {'PASS' if fewer_wrong and no_more_missed else 'FAIL'}")

    # ── 4. where the errors came from (versions with sentence-number evidence) ──
    print("\nWhere the errors came from (all models summed):")
    traced = []
    for v, c, row, m, o in cases:
        run = runs[v][(row, m)]
        st = stage(run, c, o, row) if not v.startswith("0.1") else ("model gave it" if o == "wrong" else "model never gave it")
        flags = []
        if (row, c) in revised:
            flags.append("reference revised")
        if row in CLEANING_FIXES and run["ts"] < CLEANING_FIXES[row][0]:
            flags.append("abstract not yet cleaned")
        traced.append((v, c, row, m, o, st, flags))
    for v in versions:
        counts = defaultdict(int)
        for tv, c, row, m, o, st, flags in traced:
            if tv == v and c in comparable:
                counts[(o, st)] += 1
        print(f"  codebook {v}:")
        for (o, st), k in sorted(counts.items(), key=lambda kv: (kv[0][0], -kv[1])):
            print(f"    {o:<8} {k:>4}  {st}")
        for flag in ("reference revised", "abstract not yet cleaned"):
            k = sum(1 for tv, c, *_, flags in traced if tv == v and c in comparable and flag in flags)
            if k:
                print(f"    of these, {k} on a {flag.replace('reference revised', 'revised reference').replace('abstract not yet cleaned', 'paper whose abstract was not yet cleaned')}")

    # ── 5. majority wrong ──
    print(f"\nMajority wrong (more than half of {len(models)} models agree, reference disagrees):")
    for v in versions:
        bad = []
        for row in ref.index:
            for c in comparable:
                ps = [preds[(v, row, m)][c] for m in models]
                ps = [p for p in ps if p is not None and p != "pending"]
                truth = ref.at[row, c]
                if truth == "unclear" or not ps:
                    continue
                yes = sum(ps)
                if (yes > len(models) / 2 and truth == "no") or (len(ps) - yes > len(models) / 2 and truth == "yes"):
                    bad.append(f"row {row} {c} (ref {truth}, {yes}/{len(ps)} said yes)")
        print(f"  {v}: {len(bad)}" + "".join(f"\n    {b}" for b in bad))

    cost = {v: sum(r["cost_yuan"] for (row, m), r in rs.items() if m in models) for v, rs in runs.items()}
    print("\ncost of these runs: " + ", ".join(f"{v} ¥{c:.2f}" for v, c in cost.items()))

    if args.cases:
        print("\nAll wrong / missed / pending labels:")
        for v, c, row, m, o, st, flags in sorted(traced):
            run = runs[v][(row, m)]
            why = ""
            if o in ("wrong", "pending") and not v.startswith("0.1"):
                hit = [l for l in run["validation"]["labels"] + run["validation"].get("review", [])
                       if {"theory": l["facet"] == "theory",
                           "manipulation": l["facet"].startswith("manipulated_observed")}.get(c, False)
                       or (c != "theory" and c != "manipulation" and l["facet"] in ("is_topic", "method.data_source")
                           and l["value"] in {"ai_topic": ["ai_analytics_decision_support"],
                                              "tech_adoption": ["adoption_user_behavior"],
                                              "gov_records": ["government_records"],
                                              "firm_records": ["firm_records"]}[c])]
                for l in hit[:2]:
                    text = " ".join(sentences[row].get(k, "") for k in l.get("sentences", []))[:110]
                    why += f"\n        {l['value']!r} why={l.get('why')!r} [{','.join(l.get('sentences', []))}] {text}"
            print(f"  {v} {c:<13} row {row:<5} {m:<9} {o:<7} {st}{' | ' + '; '.join(flags) if flags else ''}{why}")


if __name__ == "__main__":
    main()
