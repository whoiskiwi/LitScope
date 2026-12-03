"""
scripts/report_label_runs.py — Summarise one labelling run from data/labels/runs.jsonl.

  1. one line per model: valid JSON, labels proposed / accepted, made-up ids, evidence
     failures, tokens (cached input, thinking), cost, latency
  2. per paper: for every facet, which models gave which label

Usage (from backend/): python scripts/report_label_runs.py --tag smoke [--rejected] [--facts]
"""

import argparse
import json
import os
import sys
from collections import defaultdict

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import DATA_DIR

RUNS  = os.path.join(DATA_DIR, "labels", "runs.jsonl")
CLEAN = os.path.join(DATA_DIR, "papers_clean.csv")
SHORT = {"deepseek": "DS", "kimi": "KM", "glm": "GL", "glm_flash": "GF", "minimax": "MM", "ling": "LI", "qwen": "QW"}
FACET_ORDER = ["is_topic", "research_tradition", "research_focus", "method.design", "method.data_source",
               "method.analysis", "level_of_analysis", "evidence_type", "application_domain",
               "subject", "manipulated_observed.manipulation", "manipulated_observed.changed",
               "manipulated_observed.measured", "manipulated_observed.observed",
               "setting.setting", "setting.region", "setting.period", "theory"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--rejected", action="store_true", help="also list every rejected label")
    ap.add_argument("--facts", action="store_true", help="also show each model's research_question / approach")
    args = ap.parse_args()

    latest, spent_all = {}, 0.0
    with open(RUNS, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["tag"] == args.tag:
                latest[(r["row"], r["model"])] = r
                spent_all += r["cost_yuan"]
    runs = list(latest.values())
    if not runs:
        sys.exit(f"no runs tagged {args.tag!r}")
    models = sorted({r["model"] for r in runs}, key=list(SHORT).index)

    # ── 1. per model ──
    print(f"run '{args.tag}': {len({r['row'] for r in runs})} papers × {len(models)} models\n")
    print(f"{'model':<10} {'ok':>5} {'given':>6} {'kept':>5} {'review':>6} {'bad id':>6} {'bad ev':>6} {'ev ok':>6} "
          f"{'in tok':>7} {'cached':>7} {'out tok':>7} {'think':>6} {'¥ total':>8} {'¥/paper':>8} {'sec':>5}")
    total = 0.0
    for m in models:
        rs = [r for r in runs if r["model"] == m]
        ok = [r for r in rs if r["status"] == "ok"]
        c  = defaultdict(int)
        for r in ok:
            for k, v in r["validation"]["counts"].items():
                c[k] += v
        u = defaultdict(int)
        for r in rs:
            us = r["usage"] or {}
            u["in"]     += us.get("prompt_tokens", 0)
            u["cached"] += (us.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0
            u["out"]    += us.get("completion_tokens", 0)
            u["think"]  += (us.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) or 0
        cost = sum(r["cost_yuan"] for r in rs)
        total += cost
        checked = c["given"] - c["unknown_id"]
        ev_ok = f"{(checked - c['evidence_failed']) / checked:.0%}" if checked else "-"
        lat = [r["latency_s"] for r in rs if r["latency_s"]]
        print(f"{m:<10} {len(ok):>2}/{len(rs):<2} {c['given']:>6} {c['accepted']:>5} {c['review']:>6} {c['unknown_id']:>6} "
              f"{c['evidence_failed']:>6} {ev_ok:>6} {u['in']:>7} {u['cached']:>7} {u['out']:>7} {u['think']:>6} "
              f"{cost:>8.4f} {cost / len(rs):>8.4f} {sum(lat) / max(len(lat), 1):>5.0f}")
        for r in rs:
            if r["status"] != "ok":
                print(f"    row {r['row']}: {r['status']} {r['error'] or ''} {r['raw'][:120]!r}")
    print(f"\ntotal ¥{total:.4f} for the calls above; ¥{spent_all:.4f} including superseded retries")

    # ── 2. per paper ──
    clean = pd.read_csv(CLEAN).set_index("row")
    for row in sorted({r["row"] for r in runs}):
        print("\n" + "=" * 100)
        print(f"row {row} — {clean.at[row, 'journal']} {clean.at[row, 'year']}: {clean.at[row, 'title']}")
        votes = defaultdict(lambda: defaultdict(list))        # facet -> value -> [model]
        pending = defaultdict(list)
        for m in models:
            r = latest.get((row, m))
            if not r or r["status"] != "ok":
                continue
            for l in r["validation"]["labels"]:
                tag = SHORT[m] + ("*" if l["role"] == "primary" else "")
                votes[l["facet"]][l["value"]].append(tag)
            for l in r["validation"].get("review", []):
                votes[l["facet"]][l["value"]].append(SHORT[m] + "?")
            for p in r["validation"]["pending"]:
                pending[p].append(SHORT[m])
        n = sum(1 for m in models if latest.get((row, m), {}).get("status") == "ok")
        for facet in FACET_ORDER:
            if facet not in votes:
                continue
            items = sorted(votes[facet].items(), key=lambda kv: -len(kv[1]))
            text = "; ".join(f"{v} {len(ms)}/{n} [{','.join(ms)}]" for v, ms in items)
            print(f"  {facet:<30} {text}")
        if pending:
            print(f"  {'pending':<30} " + "; ".join(f"{p} [{','.join(ms)}]" for p, ms in pending.items()))
        if args.facts:
            for m in models:
                r = latest.get((row, m))
                facts = (r or {}).get("validation", {}).get("facts") if r and r["status"] == "ok" else None
                if facts:
                    print(f"    {SHORT[m]} question: {facts.get('research_question')}\n       approach: {facts.get('approach')}")
        if args.rejected:
            for m in models:
                r = latest.get((row, m))
                for x in (r or {}).get("validation", {}).get("rejected", []) if r and r["status"] == "ok" else []:
                    cited = x.get("evidence") or x.get("cited") or ""
                    print(f"    ✗ {SHORT[m]} {x['facet']}:{x['value']} {x['reason']}  {str(cited)[:90]!r}")
    print("\n(* = chosen as primary IS topic; ? = set aside for review, not shown)")


if __name__ == "__main__":
    main()
