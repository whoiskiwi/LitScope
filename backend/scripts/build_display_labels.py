"""
scripts/build_display_labels.py — Keep only the labels enough models agree on, for showing on the site.

For each paper in a run, a label is shown when at least --need of the --models gave it
after validation (kept, not set aside for review). By default every model must agree:
on the 49 test papers that rule showed 37 labels with none wrong, against 4 wrong for
"2 of 3" (scripts/score_blind.py). Controlled labels must match exactly; research-focus
parents implied by a sub-focus count too. A theory is shown when every model names it
(names compared on their words, ignoring "theory", "perspective" and the like).
Free-text facts (subject, setting, measured variables) are not shown.

Each label carries the abstract sentences the agreeing models cited most (its evidence);
each paper carries its authors, URL and cleaned abstract, so the site needs only this file.
Optional: --hide drops whole facets; --drop-wrong removes labels a blind reference calls
wrong (only for papers that have one). Duplicate copies (papers_clean.csv duplicate_of)
are shown once, under the copy kept, with its title and DOI.

Writes data/labels/display_<tag>.json and prints how many labels each facet keeps.

Usage (from backend/):
  python scripts/build_display_labels.py --tag pilot [--models minimax,deepseek,qwen] [--need 3]
  python scripts/build_display_labels.py --tag pilot --hide level_of_analysis --drop-wrong pilot_check,pilot_rest
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import CLASSIFIED_CSV, DATA_DIR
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


def _evidence(sentence_ids, most=2):
    """The sentences the agreeing models cited most often, in text order."""
    counts = defaultdict(int)
    for sid in sentence_ids:
        counts[sid] += 1
    top = sorted(counts, key=lambda sid: -counts[sid])[:most]
    return sorted(top, key=lambda sid: (sid != "T", int(sid[1:]) if sid[1:].isdigit() else 0))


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
        votes, cites, theories = defaultdict(set), defaultdict(list), []
        for m, a in answers.items():
            for l in (a["validation"]["labels"] if a else []):
                key = ((l["facet"], l["value"]) if l["facet"] in cb.controlled else
                       ("manipulation", "yes") if l["facet"] == "manipulated_observed.manipulation" and l["value"] == "yes"
                       else None)
                if key:
                    votes[key].add(m)
                    cites[key] += l.get("sentences") or []
                elif l["facet"] == "manipulated_observed.changed":     # the yes/no itself cites nothing
                    cites[("manipulation", "yes")] += l.get("sentences") or []
                elif l["facet"] == "theory":
                    theories.append((m, l["value"], l.get("sentences") or []))
        labels = []
        for key, ms in sorted(votes.items()):
            given[key] += 1
            if len(ms) >= need:
                shown[key] += 1
                labels.append({"facet": key[0], "value": key[1], "votes": len(ms), "sentences": _evidence(cites[key])})
        shown_theories, seen = [], []
        for m, name, _ in theories:                  # one group per theory, however each model wrote it
            k = theory_key(name)
            if any(same_theory(k, s) for s in seen):
                continue
            seen.append(k)
            group = [t for t in theories if same_theory(k, theory_key(t[1]))]
            given[("theory", "*")] += 1
            if len({t[0] for t in group}) >= need:
                shown[("theory", "*")] += 1
                shown_theories.append({"name": min((t[1] for t in group), key=len),
                                       "sentences": _evidence([sid for t in group for sid in t[2]])})
        papers[str(row)] = {"labels": labels, "theories": shown_theories}
    return papers, given, shown, incomplete


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--models", default="minimax,deepseek,qwen")
    ap.add_argument("--need", type=int, help="models that must agree (default: all of them)")
    ap.add_argument("--hide", default="", help="facets not to show, comma-separated (e.g. level_of_analysis)")
    ap.add_argument("--drop-wrong", default="", metavar="SETS",
                    help="blind reference files (data/eval/<set>_reference.json): drop labels they call wrong")
    args = ap.parse_args()

    cb     = codebook.load()
    models = args.models.split(",")
    need   = args.need or len(models)
    hide   = [f for f in args.hide.split(",") if f]
    runs   = load_runs(args.tag, cb.version)
    clean  = pd.read_csv(CLEAN).set_index("row")
    classified = pd.read_csv(CLASSIFIED_CSV, usecols=["doi", "authors", "url"])   # same row order as papers_clean
    names  = {(f, v["id"]): v for f, fc in cb.controlled.items() for v in fc.values}
    for v in cb.controlled["research_focus"].values:
        for c in v.get("children", []):
            names[("research_focus", c["id"])] = c

    papers, given, shown, incomplete = agree(runs, models, need, cb)

    # labels a blind reference calls wrong
    dropped = []
    if args.drop_wrong:
        from score_display import verdicts
        refs = {r["row"]: r for s in args.drop_wrong.split(",")
                for r in json.load(open(os.path.join(DATA_DIR, "eval", f"{s}_reference.json")))}
        parents = cb.controlled["research_focus"].parent
        for row, p in papers.items():
            if int(row) not in refs:
                continue
            wrong = {(f, v) for f, v, verdict in verdicts(refs[int(row)], p, parents) if verdict == "wrong"}
            dropped += [{"row": int(row), "facet": f, "value": v} for f, v in sorted(wrong)]
            p["labels"] = [l for l in p["labels"] if (l["facet"], l["value"]) not in wrong]
            p["theories"] = [t for t in p["theories"] if ("theory", t["name"]) not in wrong]

    # one entry per paper: a duplicate copy is shown under the copy kept in papers_clean.csv
    merged, out_papers = [], {}
    for row in sorted(papers, key=lambda r: (pd.notna(clean.at[int(r), "duplicate_of"]), int(r))):
        kept = clean.at[int(row), "duplicate_of"]
        target = int(kept) if pd.notna(kept) else int(row)
        if str(target) in out_papers:
            merged.append({"row": int(row), "kept": target, "note": "kept copy has its own labels"})
            continue
        if target != int(row):
            merged.append({"row": int(row), "kept": target, "note": "labels moved to the kept copy"})
        _, sentences = codebook.user_message(clean.at[int(row), "title"], clean.at[int(row), "abstract"])
        p = papers[row]
        labels = []
        for l in p["labels"]:
            if l["facet"] in hide:
                continue
            v = names.get((l["facet"], l["value"]), {})
            labels.append({"facet": l["facet"], "value": l["value"], "name": v.get("name", l["value"]),
                           "zh": v.get("zh", ""), "evidence": [sentences[s] for s in l["sentences"] if s in sentences]})
        theories = [{"name": t["name"], "evidence": [sentences[s] for s in t["sentences"] if s in sentences]}
                    for t in p["theories"]] if "theory" not in hide else []
        c, raw = clean.loc[target], classified.iloc[target]
        text = lambda v: None if pd.isna(v) else str(v)
        out_papers[str(target)] = {"doi": c["doi"], "title": c["title"], "journal": c["journal"], "year": int(c["year"]),
                                   "authors": text(raw["authors"]), "url": text(raw["url"]),
                                   "abstract": text(c["abstract"]), "labelled_from": int(row),
                                   "labels": labels, "theories": theories}

    out = os.path.join(DATA_DIR, "labels", f"display_{args.tag}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"tag": args.tag, "codebook_version": cb.version, "models": models, "need": need,
                   "hidden_facets": hide, "dropped": dropped, "merged_duplicates": merged,
                   "papers": out_papers}, f, ensure_ascii=False, indent=1)

    print(f"run '{args.tag}', codebook {cb.version}: {len(papers)} papers, shown when {need} of "
          f"{len(models)} ({', '.join(models)}) agree; {len(incomplete)} papers without enough answers"
          f"{': ' + str(incomplete[:10]) if incomplete else ''}")
    print(f"hidden facets: {hide or 'none'}; dropped as wrong: {len(dropped)}; duplicate copies merged: {len(merged)} "
          f"→ {len(out_papers)} papers\n")
    print(f"{'facet':<20} {'value':<34} {'given':>6} {'shown':>6}")
    for facet in list(cb.controlled) + ["manipulation", "theory"]:
        keys = sorted((k for k in given if k[0] == facet), key=lambda k: -shown[k])
        for k in keys:
            print(f"{facet:<20} {k[1][:22] + ' ' + names.get(k, {}).get('zh', '')[:10]:<34} {given[k]:>6} {shown[k]:>6}")
    n_shown = sum(len(p["labels"]) + len(p["theories"]) for p in out_papers.values())
    print(f"\n{'all (before hiding / dropping / merging)':<55} {sum(given.values()):>6} {sum(shown.values()):>6}")
    print(f"{'labels in the file':<55} {'':>6} {n_shown:>6}  → {out}")


if __name__ == "__main__":
    main()
