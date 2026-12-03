"""
scripts/replay_validation.py — What would sentence-number evidence have changed in an old
(quote-based, codebook 0.1.1) run? No model calls.

For every label in the run, find the abstract sentences that contain its quote (each
"..."-separated piece separately). A label rejected for its quote counts as recoverable
if every piece is found; the sentences are printed so the recovered labels can be
checked by hand. Also lists the known smoke-test errors with their quotes, to show that
a verbatim-quote check could not have caught them.

Usage (from backend/): python scripts/replay_validation.py --tag smoke
"""

import argparse
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import DATA_DIR
from litscope.labeling.sentences import number

RUNS  = os.path.join(DATA_DIR, "labels", "runs.jsonl")
CLEAN = os.path.join(DATA_DIR, "papers_clean.csv")
_DASH = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "‐": "-", "‑": "-", "–": "-", "—": "-"})
KNOWN_ERRORS = [                              # (row, facet, value) found wrong in the smoke test
    (227,  "is_topic",                      "ai_analytics_decision_support"),
    (227,  "method.data_source",            "administrative_records"),
    (3317, "is_topic",                      "adoption_user_behavior"),
    (3317, "manipulated_observed.changed",  None),
    (3317, "theory",                        None),
]


def norm(t):
    t = str(t).translate(_DASH).lower()
    return re.sub(r"\s+", " ", re.sub(r"\s*-\s*", "-", t)).strip(" .,;:\"'")


def locate(quote, sentences):
    """Sentence ids containing each piece of the quote, or None if a piece is not found."""
    pieces = [p for p in re.split(r"\.\.\.|…", str(quote)) if len(norm(p).split()) >= 2]
    if not pieces:
        return None
    found = []
    for piece in pieces:
        hit = next((k for k, s in sentences.items() if norm(piece) in norm(s)), None)
        if hit is None:
            return None
        found.append(hit)
    return list(dict.fromkeys(found))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="smoke")
    args = ap.parse_args()
    clean = pd.read_csv(CLEAN).set_index("row")

    runs = {}
    with open(RUNS, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["tag"] == args.tag and r["status"] == "ok":
                runs[(r["row"], r["model"])] = r

    recovered, still_rejected, known = [], [], []
    for (row, model), r in sorted(runs.items()):
        sents = number(clean.at[row, "title"], clean.at[row, "abstract"])
        for x in r["validation"]["rejected"]:
            if not x["reason"].startswith("evidence_"):
                continue
            hit = locate(x.get("evidence"), sents)
            (recovered if hit else still_rejected).append((row, model, x, hit, sents))
        for l in r["validation"]["labels"]:
            for krow, kfacet, kvalue in KNOWN_ERRORS:
                if row == krow and l["facet"] == kfacet and (kvalue is None or l["value"] == kvalue):
                    known.append((row, model, l))

    total = len(recovered) + len(still_rejected)
    print(f"run '{args.tag}': {total} labels were rejected for their quote; "
          f"{len(recovered)} would stand with sentence-number evidence, {len(still_rejected)} would not\n")
    for row, model, x, hit, sents in recovered:
        print(f"  ↺ row {row} {model:<9} {x['facet']}:{x['value']}  ({x['reason']}) → {hit}")
        for k in hit:
            print(f"        [{k}] {sents[k][:150]}")
    if still_rejected:
        print("\n  not locatable:")
        for row, model, x, _, _ in still_rejected:
            print(f"  ✗ row {row} {model:<9} {x['facet']}:{x['value']}  quote={str(x.get('evidence'))[:90]!r}")

    print(f"\nknown errors that PASSED the quote check ({len(known)}):")
    for row, model, l in known:
        print(f"  row {row} {model:<9} {l['facet']}:{l['value']}  ← {str(l.get('evidence'))[:80]!r}")


if __name__ == "__main__":
    main()
