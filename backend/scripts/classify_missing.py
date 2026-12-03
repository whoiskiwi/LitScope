"""
scripts/classify_missing.py — Fill in is_behavioral for papers that have no label yet.

Only rows with an empty is_behavioral are touched, so the script can be stopped and
re-run at any time: it resumes where it left off, and papers whose API calls failed
stay empty and are retried next run.

Row count and row order are never changed — papers_embeddings.npy is aligned
row-by-row with papers_classified.csv. Every save asserts this.

Usage (from backend/):
    PYTHONPATH=. python scripts/classify_missing.py --limit 20   # pilot on a random sample
    PYTHONPATH=. python scripts/classify_missing.py              # everything still missing
"""

import argparse
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from litscope.classifier import classify_paper, is_non_research
from litscope.config import CLASSIFIED_CSV

SAVE_EVERY = 100


def save(df: pd.DataFrame, titles: pd.Series) -> None:
    assert len(df) == len(titles) and df["title"].equals(titles), "row order changed — refusing to save"
    tmp = CLASSIFIED_CSV + ".tmp"
    df.to_csv(tmp, index=False)   # same format as clean_merge.py, round-trips byte-identically
    os.replace(tmp, CLASSIFIED_CSV)


def label(title: str, abstract: str) -> dict | None:
    if is_non_research(title, abstract):
        return {"is_behavioral": False, "theories_used": [], "confidence": "high",
                "reason": "Not a research paper"}
    return classify_paper(title, abstract)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit",   type=int, help="classify only a random sample of N missing papers")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    df      = pd.read_csv(CLASSIFIED_CSV)
    titles  = df["title"].copy()
    pending = df.index[df["is_behavioral"].isna()]
    if args.limit:
        pending = df.loc[pending].sample(n=min(args.limit, len(pending)), random_state=0).index
    print(f"{len(df)} papers, {df['is_behavioral'].isna().sum()} unclassified, classifying {len(pending)}")
    if len(pending) == 0:
        return

    backup = f"{CLASSIFIED_CSV}.{time.strftime('%Y%m%d_%H%M%S')}.bak"
    shutil.copy(CLASSIFIED_CSV, backup)
    print(f"Backup → {backup}\n")

    done, failed = 0, []
    pool    = ThreadPoolExecutor(max_workers=args.workers)
    futures = {
        pool.submit(label, str(df.at[i, "title"]), str(df.at[i, "abstract"])): i
        for i in pending
    }
    try:
        for future in as_completed(futures):
            i      = futures[future]
            result = future.result()
            done  += 1
            if result is None:
                failed.append(i)
                print(f"[{done}/{len(pending)}] ⚠️  failed: {str(df.at[i, 'title'])[:70]}")
            else:
                theories = [str(t) for t in result.get("theories_used") or []]
                df.at[i, "is_behavioral"] = result["is_behavioral"]
                df.at[i, "theories_used"] = ", ".join(theories)
                df.at[i, "confidence"]    = result.get("confidence")
                df.at[i, "reason"]        = result.get("reason")
                tag = "✅" if result["is_behavioral"] else "❌"
                print(f"[{done}/{len(pending)}] {tag} [{result.get('confidence')}] {str(df.at[i, 'title'])[:70]}")
            if done % SAVE_EVERY == 0:
                save(df, titles)
                print(f"  ── saved ({done}/{len(pending)}) ──")
    except KeyboardInterrupt:
        print("\nInterrupted — saving progress; re-run to continue.")
        pool.shutdown(wait=False, cancel_futures=True)
        save(df, titles)
        return
    pool.shutdown()

    save(df, titles)
    print(f"\nDone. Classified {done - len(failed)}, failed {len(failed)} (left empty; re-run to retry).")
    print(f"Still unclassified overall: {df['is_behavioral'].isna().sum()}")

    if args.limit:
        print("\n── Pilot results ──")
        cols = ["platform", "is_behavioral", "confidence", "theories_used", "title", "reason"]
        for _, row in df.loc[pending, cols].iterrows():
            print(f"\n[{row.platform}] {row.title}\n  → {row.is_behavioral} ({row.confidence})"
                  f"  theories: {row.theories_used or '—'}\n  {row.reason}")


if __name__ == "__main__":
    main()
