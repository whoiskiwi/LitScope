"""
scripts/fill_abstracts.py — Fetch full abstracts for papers whose abstract is truncated
("…") or absent, from OpenAlex and Crossref. Free: OpenAlex draws on the daily allowance
of the free key in backend/.env ($1/day; without a key a shared $0.10/day) — requests
past it are refused, never billed — and Crossref has no charge. A DOI batch costs
$0.0001, a title search $0.001. The script stops before the allowance runs out.

Targets: rows of data/papers_clean.csv with abstract_status truncated / not_abstract /
missing (duplicate copies and front matter skipped).
  1. OpenAlex, 50 DOIs per request           (rows with a real DOI)
  2. OpenAlex title search, one per paper    (rows with a fake 10.5555 DOI or none)
  3. Semantic Scholar batch, 500 DOIs per request (free, no key)
  4. Crossref /works/{doi}, one per paper    (whatever is still missing)

A fetched abstract is accepted only if, after litscope.cleaning, it is a complete
abstract longer than what we have, and it is the same paper: a truncated original
must reappear at its start; otherwise the titles must match.

Writes data/abstract_fills.csv (row, source, matched_by, abstract); re-running skips
rows already filled. scripts/clean_corpus.py applies the fills.

Usage (from backend/): python scripts/fill_abstracts.py [--dry-run] [--no-crossref]
"""

import argparse
import difflib
import html
import os
import re
import sys
import time

import pandas as pd
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.cleaning import clean_abstract, normalize_title
from litscope.config import DATA_DIR, OPENALEX_API_KEY

CLEAN    = os.path.join(DATA_DIR, "papers_clean.csv")
FILLS    = os.path.join(DATA_DIR, "abstract_fills.csv")
OPENALEX = "https://api.openalex.org/works"
CROSSREF = "https://api.crossref.org/works/"
S2_BATCH = "https://api.semanticscholar.org/graph/v1/paper/batch"
HEADERS  = {"User-Agent": "LitScope/0.2 (abstract completion for an academic search site)"}
RESERVE_USD = 0.01          # leave this much of the OpenAlex daily allowance unused

session = requests.Session()
session.headers.update(HEADERS)
remaining_usd = None


class BudgetExhausted(Exception):
    pass


def openalex(params):
    global remaining_usd
    if remaining_usd is not None and remaining_usd < RESERVE_USD:
        raise BudgetExhausted
    for attempt in range(6):
        r = session.get(OPENALEX, params={**params, **({"api_key": OPENALEX_API_KEY} if OPENALEX_API_KEY else {})},
                        timeout=60)
        remaining_usd = float(r.headers.get("X-RateLimit-Remaining-USD", remaining_usd or 1))
        if r.status_code == 429 and remaining_usd < RESERVE_USD:
            raise BudgetExhausted                          # daily allowance used up
        if r.status_code == 429:
            time.sleep(2 ** attempt)                       # per-second rate limit: back off
            continue
        if r.ok:
            time.sleep(0.15)
            return r.json()["results"]
        time.sleep(2 ** attempt)
    r.raise_for_status()


def from_inverted_index(index):
    if not index:
        return None
    words = sorted((pos, word) for word, positions in index.items() for pos in positions)
    return " ".join(word for _, word in words)


def crossref_abstract(doi):
    try:
        r = session.get(CROSSREF + doi, timeout=30)
    except requests.RequestException:
        return None, None
    time.sleep(0.2)
    if not r.ok:
        return None, None
    msg = r.json().get("message", {})
    text = msg.get("abstract")
    if text:
        text = re.sub(r"<[^>]+>", " ", html.unescape(text))
        text = re.sub(r"\s+", " ", text).strip()
    title = (msg.get("title") or [None])[0]
    return text, title


def semantic_scholar(dois):
    """{doi: (title, abstract)} from one Semantic Scholar batch request (≤500 DOIs)."""
    for attempt in range(5):
        r = session.post(S2_BATCH, params={"fields": "externalIds,title,abstract"},
                         json={"ids": [f"DOI:{d}" for d in dois]}, timeout=120)
        if r.status_code == 429:                           # shared unauthenticated pool: wait
            time.sleep(5 * 2 ** attempt)
            continue
        r.raise_for_status()
        out = {}
        for d, paper in zip(dois, r.json()):
            if paper:
                out[d] = (paper.get("title"), paper.get("abstract"))
        return out
    return {}


def _norm(s):
    return re.sub(r"[^a-z0-9]+", "", str(s).lower())


def accept(row, candidate, candidate_title):
    """Return the cleaned candidate if it is a better abstract of the same paper, else None."""
    if not candidate:
        return None
    c = clean_abstract(candidate)
    if c["status"] != "ok" or len(c["text"]) < 200:
        return None
    have = row["abstract"] if isinstance(row["abstract"], str) else ""
    if len(c["text"]) <= len(have) + 20:
        return None
    if row["abstract_status"] == "truncated":
        if _norm(have)[:80] not in _norm(c["text"])[:600]:
            return None
    elif candidate_title is None or difflib.SequenceMatcher(
            None, normalize_title(row["title"]), normalize_title(candidate_title)).ratio() < 0.9:
        return None
    return c["text"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="list the targets and stop")
    ap.add_argument("--no-crossref", action="store_true",
                    help="skip Crossref (T&F and MISQ deposit no abstracts there; only INFORMS does)")
    args = ap.parse_args()

    clean = pd.read_csv(CLEAN)
    done  = pd.read_csv(FILLS) if os.path.exists(FILLS) else pd.DataFrame(columns=["row", "source", "matched_by", "abstract"])
    targets = clean[clean["abstract_status"].isin(["truncated", "not_abstract", "missing"])
                    & clean["duplicate_of"].isna() & clean["work_type"].ne("front_matter")
                    & ~clean["row"].isin(done["row"])]
    doi = targets["doi"].astype(str).str.lower()
    real = targets[doi.str.startswith("10.") & ~doi.str.startswith("10.5555")]
    fake = targets.drop(real.index)
    print(f"targets: {len(targets)} ({len(real)} with a real DOI, {len(fake)} by title); "
          f"OpenAlex key: {'yes' if OPENALEX_API_KEY else 'no (shared $0.10/day)'}")
    if args.dry_run:
        return

    fills, tried = [], {"openalex_doi": 0, "openalex_title": 0, "crossref": 0}
    found = set()
    try:
        # 1. OpenAlex by DOI, 50 per request
        by_doi = {d: r for d, r in zip(real["doi"].str.lower(), real.to_dict("records"))}
        dois = list(by_doi)
        for i in range(0, len(dois), 50):
            batch = dois[i:i + 50]
            tried["openalex_doi"] += 1
            for w in openalex({"filter": "doi:" + "|".join(batch), "per_page": 50,
                               "select": "doi,title,abstract_inverted_index"}):
                d = (w.get("doi") or "").lower().replace("https://doi.org/", "")
                row = by_doi.get(d)
                text = row and accept(row, from_inverted_index(w.get("abstract_inverted_index")), w.get("title"))
                if text:
                    fills.append({"row": row["row"], "source": "openalex", "matched_by": "doi", "abstract": text})
                    found.add(row["row"])
        print(f"  OpenAlex by DOI: {len(found)} filled  ({tried['openalex_doi']} requests, ${remaining_usd:.4f} left today)")

        # 2. OpenAlex title search for fake / missing DOIs
        n0 = len(found)
        for row in fake.to_dict("records"):
            tried["openalex_title"] += 1
            title = re.sub(r"[,:|]", " ", row["title"])[:200]
            year  = int(row["year"])
            for w in openalex({"filter": f"title.search:{title},publication_year:{year - 1}-{year + 1}",
                               "per_page": 5, "select": "doi,title,abstract_inverted_index"}):
                text = accept(row, from_inverted_index(w.get("abstract_inverted_index")), w.get("title"))
                if text:
                    fills.append({"row": row["row"], "source": "openalex", "matched_by": "title", "abstract": text})
                    found.add(row["row"])
                    break
        print(f"  OpenAlex by title: {len(found) - n0} filled  ({tried['openalex_title']} requests, ${remaining_usd:.4f} left today)")
    except BudgetExhausted:
        print(f"  OpenAlex daily allowance nearly used up — stopping OpenAlex here; re-run tomorrow for the rest")

    # 3. Semantic Scholar for whatever has a real DOI and is still missing
    n0 = len(found)
    todo = [r for r in real.to_dict("records") if r["row"] not in found]
    for i in range(0, len(todo), 500):
        batch = todo[i:i + 500]
        got = semantic_scholar([r["doi"] for r in batch])
        for row in batch:
            title, text = got.get(row["doi"], (None, None))
            text = accept(row, text, title)
            if text:
                fills.append({"row": row["row"], "source": "semantic_scholar", "matched_by": "doi", "abstract": text})
                found.add(row["row"])
    print(f"  Semantic Scholar: {len(found) - n0} filled  ({len(todo)} DOIs looked up)")

    # 4. Crossref for whatever has a real DOI and is still missing
    n0 = len(found)
    for row in real.to_dict("records"):
        if args.no_crossref or row["row"] in found:
            continue
        tried["crossref"] += 1
        text, title = crossref_abstract(row["doi"])
        text = accept(row, text, title)
        if text:
            fills.append({"row": row["row"], "source": "crossref", "matched_by": "doi", "abstract": text})
            found.add(row["row"])
    print(f"  Crossref: {len(found) - n0} filled  ({tried['crossref']} requests)")

    out = pd.concat([done, pd.DataFrame(fills)], ignore_index=True)
    out.to_csv(FILLS, index=False)
    print(f"\n{len(fills)} new fills, {len(out)} in total -> {os.path.relpath(FILLS, os.path.join(DATA_DIR, '..'))}")
    print("run scripts/clean_corpus.py to apply them")


if __name__ == "__main__":
    main()
