"""
scripts/label_papers.py — Label papers with several models against the codebook.

Each (paper, model) call is appended to data/labels/runs.jsonl with the raw reply, the
validated labels, token usage and cost. Re-running skips (row, model, tag, prompt hash)
already done, so an interrupted run resumes without paying twice and results from a
changed prompt are never taken for current ones. --max-cost is a hard cap in RMB: before
each call the worst case it could cost (full max_tokens of output) is reserved, and a
call that would not fit next to the calls still running waits or is skipped.

Text comes from data/papers_clean.csv (scripts/clean_corpus.py); rows it does not mark
label_ready are skipped.

Usage (from backend/):
  python scripts/label_papers.py --rows 3317,2331,227 --models all --tag smoke --max-cost 2
  python scripts/label_papers.py --sample data/eval/pilot_sample.csv --models all --tag pilot --max-cost 60
  python scripts/label_papers.py --rows 3317 --models deepseek --dry-run      # print the prompt only
"""

import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import DATA_DIR
from litscope.labeling import codebook, llm, validate

CLEAN    = os.path.join(DATA_DIR, "papers_clean.csv")
RUNS     = os.path.join(DATA_DIR, "labels", "runs.jsonl")
PER_MODEL_CONCURRENCY = 4


def done_keys() -> set:
    if not os.path.exists(RUNS):
        return set()
    keys = set()
    with open(RUNS, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["status"] == "ok":
                keys.add((r["row"], r["model"], r["tag"], r["prompt_hash"]))
    return keys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", help="comma-separated rows of papers_clean.csv")
    ap.add_argument("--sample", help="CSV with a `row` column, e.g. data/eval/pilot_sample.csv")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--models", default="all", help="'all' or comma-separated names from models.yaml")
    ap.add_argument("--tag", required=True, help="run name, e.g. smoke / pilot / retest")
    ap.add_argument("--max-cost", type=float, required=True, help="stop starting calls above this many RMB")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    clean = pd.read_csv(CLEAN).set_index("row")
    if args.rows:
        rows = [int(r) for r in args.rows.split(",")]
    elif args.sample:
        rows = pd.read_csv(args.sample)["row"].tolist()
    else:
        ap.error("give --rows or --sample")
    rows = rows[:args.limit] if args.limit else rows
    not_ready = [r for r in rows if clean.at[r, "label_ready"] != 1]
    if not_ready:
        print(f"skipping {len(not_ready)} rows that are not label_ready: {not_ready[:10]}")
    rows = [r for r in rows if r not in not_ready]

    all_models = llm.load_models()
    names = list(all_models) if args.models == "all" else args.models.split(",")
    unknown = [n for n in names if n not in all_models]
    if unknown:
        ap.error(f"unknown models {unknown}; choose from {list(all_models)}")

    cb     = codebook.load()
    system = codebook.system_prompt(cb)
    phash  = codebook.prompt_hash(system)

    if args.dry_run:
        print(system)
        print("\n" + "=" * 80 + "\n" + codebook.user_message(clean.at[rows[0], "title"], clean.at[rows[0], "abstract"])[0])
        print(f"\nsystem prompt ≈ {len(system) // 4} tokens, hash {phash}; {len(rows)} papers × {len(names)} models")
        return

    skip = done_keys()
    jobs = [(r, n) for r in rows for n in names if (r, n, args.tag, phash) not in skip]
    print(f"codebook {cb.version}, prompt {phash}: {len(jobs)} calls to make "
          f"({len(rows) * len(names) - len(jobs)} already done), budget ¥{args.max_cost}")
    if not jobs:
        return

    os.makedirs(os.path.dirname(RUNS), exist_ok=True)
    lock       = threading.Lock()
    budget     = threading.Condition(lock)
    spent      = [0.0]
    reserved   = [0.0]
    semaphores = {n: threading.Semaphore(PER_MODEL_CONCURRENCY) for n in names}

    def worst_case(cfg, user):
        """Most this call can cost: all input uncached (≈3 chars/token) plus full max_tokens output."""
        p = cfg["price"] if "offpeak_price" not in cfg else {
            k: max(cfg["price"][k], cfg["offpeak_price"][k]) for k in cfg["price"]}
        return ((len(system) + len(user)) / 3 * p["input"] + cfg["max_tokens"] * p["output"]) / 1e6

    def run(job):
        row, name = job
        with semaphores[name]:
            cfg      = all_models[name]
            title    = clean.at[row, "title"]
            abstract = clean.at[row, "abstract"]
            user, sentences = codebook.user_message(title, abstract)
            hold = worst_case(cfg, user)
            with budget:
                while spent[0] + reserved[0] + hold > args.max_cost:
                    if reserved[0] == 0:                  # nothing running that could free room
                        return "budget"
                    budget.wait()
                reserved[0] += hold
            reply = llm.chat(cfg, system, user, max_tokens=cfg["max_tokens"])   # reports errors, never raises
            with budget:
                reserved[0] -= hold
                spent[0] += reply["cost_yuan"]
                budget.notify_all()
            parsed   = validate.parse_json(reply["content"]) if reply["ok"] else None
            checked  = validate.validate(parsed, cb, sentences) if parsed else None
            status   = "ok" if parsed else ("parse_error" if reply["ok"] else "api_error")
            record = {
                "ts":               datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "tag":              args.tag,
                "row":              int(row),
                "doi":              clean.at[row, "doi"],
                "model":            name,
                "model_id":         cfg["id"],
                "thinking":         str(cfg["thinking"]).lower(),
                "codebook_version": cb.version,
                "prompt_hash":      phash,
                "status":           status,
                "error":            reply["error"],
                "finish_reason":    reply.get("finish_reason"),
                "raw":              reply["content"],
                "reasoning_chars":  reply["reasoning_chars"],
                "answer":           parsed,
                "validation":       checked,
                "usage":            reply["usage"],
                "cost_yuan":        reply["cost_yuan"],
                "latency_s":        reply["latency_s"],
            }
            with lock:
                with open(RUNS, "a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
                c = checked["counts"] if checked else {}
                print(f"  {status:<11} row {row:<5} {name:<10} labels {c.get('accepted', '-'):>3} "
                      f"(evidence failed {c.get('evidence_failed', '-')}, unknown ids {c.get('unknown_id', '-')}) "
                      f"¥{reply['cost_yuan']:.4f}  {reply['latency_s']}s  total ¥{spent[0]:.3f}"
                      + (f"  {reply['error']}" if reply["error"] else ""))
            return status

    with ThreadPoolExecutor(max_workers=PER_MODEL_CONCURRENCY * len(names)) as pool:
        results = list(pool.map(run, jobs))

    print(f"\ndone: " + ", ".join(f"{s} {results.count(s)}" for s in sorted(set(results)))
          + f"; spent ¥{spent[0]:.3f}")
    if "budget" in results:
        print(f"stopped at the ¥{args.max_cost} budget; re-run with a higher --max-cost to finish")


if __name__ == "__main__":
    main()
