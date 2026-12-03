"""
scripts/build_blind_set.py — Pick the papers for the blind test of the labelling rules.

The papers cover the judgements models got wrong in the smoke test, with cases where the
label SHOULD apply as well as cases where it should not (so a rule that only suppresses
labels cannot look good). Papers come from the 221-paper pilot sample where possible, so
their results can be reused; rare cases are topped up from the other label-ready papers.
The three smoke-test papers are excluded. Selection uses wording only — no model output.

Reference answers are written by hand into data/eval/<round>_reference.csv before any
model sees these papers.

Rounds: "blind" (29 papers, codebook 0.1.1 vs 0.2.1) and "fresh" (20 papers picked after
codebook 0.2.2 was frozen, none of them in the blind round) for 0.2.1 vs 0.2.2.

Usage (from backend/): python scripts/build_blind_set.py [--round blind|fresh]
"""

import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import DATA_DIR

CLEAN  = os.path.join(DATA_DIR, "papers_clean.csv")
PILOT  = os.path.join(DATA_DIR, "eval", "pilot_sample.csv")
SMOKE  = {3317, 2331, 227}

AI_STUDIED = (r"(?i)(?:we (?:propose|develop|design|build)[^.]{0,80}(?:machine learning|deep learning|neural|"
              r"algorithm|artificial intelligence|\bAI\b))|(?:(?:artificial intelligence|algorithmic|\bAI\b|"
              r"recommender|chatbot)[^.]{0,40}(?:adoption|advice|recommendations?|decisions?|systems?|use))")
STRATA = [   # (name, how many, pattern on title + abstract or a special rule)
    ("ai_studied",     5, AI_STUDIED),
    ("ml_tool",        4, "trap_ai"),
    ("survey",         3, r"(?i)\bsurvey(?:ed)?\b.{0,60}\b(?:respondents|participants|managers|employees|users|data)\b|questionnaire"),
    ("experiment",     3, r"(?i)randomi[sz]ed|lab(?:oratory)? experiment|between-subjects|field experiment|online experiment"),
    ("firm_records",   3, r"(?i)(?:transaction|sales|purchase|order|clickstream|point-of-sale) (?:data|records)"),
    ("gov_records",    2, r"(?i)government (?:data|records)|\bcensus\b|administrative (?:data|records)|public records|medicare|medicaid|tax records"),
    ("theory_used",    2, r"(?i)(?:drawing (?:on|upon)|grounded in|based on|we (?:use|apply|draw on)|building on|informed by)[^.]{0,50}theory"),
    ("construct_only", 2, "construct_only"),
    ("thin",           2, "thin"),
    # Added by hand after reading the picks above: none had clearly government-kept records
    # (the "census" hit was "a census of citation data") and only two had firm records.
    ("hand_picked",    3, [737, 562, 2365]),
]
# The fresh round covers the 0.2.2 boundaries, each with cases on both sides.
FRESH_STRATA = [
    ("model_benchmark", 3, r"(?i)(?:outperform\w*|superior (?:predictive )?performance|compared (?:with|to|against))"
                           r"[^.]{0,80}(?:baselines?|benchmarks?|state-of-the-art|existing|extant|competing|alternative)"
                           r"(?: \w+){0,2} (?:models?|methods?|approaches|algorithms)"),
    ("assigned",        3, STRATA[3][2]),
    ("natural_exp",     1, r"(?i)natural experiment|quasi-experiment|exogenous (?:shock|change)"),
    ("transactions",    3, r"(?i)(?:transaction|sales|purchase|order|booking|point-of-sale) (?:data|records|logs)|"
                           r"\b\d[\d,]* (?:orders|transactions|purchases|bookings)\b"),
    ("clickstream",     2, r"(?i)clickstream|browsing (?:data|logs|histor)|click-through|search logs"),
    ("vague_platform",  1, r"(?i)data (?:from|collected from|obtained from) (?:a|an|one) (?:leading|large|major|popular)"
                           r"[^.]{0,40}(?:platform|marketplace|website|site|company|retailer)"),
    ("ai_studied",      3, AI_STUDIED),
    ("ml_tool",         2, "trap_ai"),
    ("theory_used",     1, STRATA[6][2]),
    ("construct_only",  1, "construct_only"),
]
ROUNDS = {"blind": (STRATA, 7), "fresh": (FRESH_STRATA, 11)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", default="blind", choices=list(ROUNDS))
    args = ap.parse_args()
    strata, seed = ROUNDS[args.round]
    out_path = os.path.join(DATA_DIR, "eval", f"{args.round}_set.csv")

    clean = pd.read_csv(CLEAN)
    pilot = pd.read_csv(PILOT)
    used  = set(SMOKE)
    if args.round != "blind":                          # never reuse a paper from an earlier round
        used |= set(pd.read_csv(os.path.join(DATA_DIR, "eval", "blind_set.csv"))["row"])
    ready = clean[clean["label_ready"].eq(1) & ~clean["row"].isin(used)].set_index("row")
    text  = ready["title"].fillna("") + ". " + ready["abstract"].fillna("")
    in_pilot = set(pilot["row"]) - used
    rng = np.random.default_rng(seed)

    chosen = {}                                        # row -> stratum
    for name, n, rule in strata:
        if isinstance(rule, list):
            hits = pd.Series(rule)
        elif rule == "trap_ai":
            hits = pilot.loc[pilot["group"].eq("trap_ai") & ~pilot["row"].isin(used), "row"]
        elif rule == "construct_only":                 # measured constructs, no theory named
            m = text.str.contains(r"(?i)perceived|intention|satisfaction|trust|commitment|exhaustion", regex=True) \
                & ~text.str.contains(r"(?i)theor", regex=True) \
                & text.str.contains(STRATA[2][2], regex=True)
            hits = pd.Series(ready.index[m])
        elif rule == "thin":
            hits = pd.Series(ready.index[ready["abstract"].fillna("").str.len().between(1, 599)])
        else:
            hits = pd.Series(ready.index[text.str.contains(rule, regex=True)])
        hits = [r for r in hits if r not in chosen]
        pilot_hits = rng.permutation([r for r in hits if r in in_pilot]).tolist()
        other_hits = rng.permutation([r for r in hits if r not in in_pilot]).tolist()
        for r in (pilot_hits + other_hits)[:n]:
            chosen[int(r)] = name

    out = pd.DataFrame({"row": list(chosen), "stratum": list(chosen.values())})
    out["in_pilot"] = out["row"].isin(in_pilot).astype(int)
    out = out.merge(clean[["row", "journal", "year", "title"]], on="row")
    out.to_csv(out_path, index=False)
    print(f"{len(out)} papers ({out['in_pilot'].sum()} from the pilot sample) -> {os.path.relpath(out_path, os.path.join(DATA_DIR, '..'))}")
    print(out.groupby("stratum", sort=False)["in_pilot"].agg(["count", "sum"]).rename(columns={"sum": "from_pilot"}))


if __name__ == "__main__":
    main()
