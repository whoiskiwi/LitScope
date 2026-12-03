# LitScope — IS Literature Explorer

A semantic search tool for Information Systems academic literature.
Users describe what they're looking for in natural language, and LitScope finds relevant papers by meaning — not just keywords.

---

## What It Does

- **Semantic search** over 10,031 papers from the AIS Senior Scholars' Basket of 8 — MISQ, ISR, JMIS, EJIS, ISJ, JAIS, JIT, JSIS
- **Filters** by journal, publication year, and behavioral-theory usage; results page up to the top 100
- **Shareable searches** — every query and filter lives in the URL (`/search?q=…&j=MISQ,EJIS&from=2015`)
- **Research-angle browsing** — one-click searches organised by the IS discipline's intellectual core (Sidorova et al., 2008)
- **Behavioral classification** — each paper labelled by whether it builds on a behavioral/psychological theory (currently MISQ, ISR and JMIS: 1,510 of 5,451, 27.7%)
- **Dashboard** with papers per journal and year, and the most-used theories

---

## Architecture

```
OpenAlex API  (+ Crossref for JAIS, whose OpenAlex source is polluted)
    ↓
papers_classified.csv  (title, abstract, year, DOI, venue, authors, + labels)
    ↓                                   ↓
gte-small embeddings (384-dim)      DeepSeek classification
papers_embeddings.npy               (is_behavioral, theories_used, confidence, reason)
    ↓
FastAPI backend (Hugging Face Space)  +  React frontend (Vercel)
```

`papers_embeddings.npy` is aligned row-by-row with `papers_classified.csv`: never reorder or
add rows without re-running `scripts/encode_corpus.py`.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Data source | OpenAlex API, Crossref (JAIS) |
| Embeddings | `thenlper/gte-small` via sentence-transformers, chosen by evaluation (below) |
| Classification | DeepSeek API (`deepseek-chat`) |
| Backend | FastAPI + Python |
| Frontend | React 18 + Vite + Recharts, Editorial template by HTML5 UP |

---

## Search Quality

Ranking is **pure cosine similarity** between the query and each paper's title + abstract.
It was chosen against a hand-judged gold set — 30 queries, 458 relevant query–paper pairs,
pooled from four retrieval systems to avoid favouring any one model (`backend/data/eval/RESULTS.md`):

| Model | nDCG@10 | recall@10 | MRR@10 |
|-------|---------|-----------|--------|
| **gte-small (used)** | **0.840** | 0.558 | 0.950 |
| bge-small | 0.822 | 0.546 | 0.919 |
| e5-small | 0.801 | 0.515 | 0.961 |

Earlier versions added a +0.12 "behavioral boost" and a +0.08 "theory match" bonus to the score.
On the gold set they cut nDCG@10 from 0.840 to 0.336, so they were removed; use the
behavioral filter instead.

After any change to the searcher, embeddings or model, run the regression check — it runs the
production search path against the gold set and fails if the scores move:

```bash
cd backend && PYTHONPATH=. python scripts/check_search_quality.py
```

---

## Project Structure

```
LitScope/
├── backend/
│   ├── main.py                    # FastAPI app: routers, CORS, health, startup warm-up
│   ├── requirements.txt
│   ├── data/
│   │   ├── papers_classified.csv  # the corpus + labels
│   │   ├── papers_embeddings.npy  # gte-small vectors, row-aligned with the CSV
│   │   └── eval/                  # gold set, judgments, model comparison (RESULTS.md)
│   ├── litscope/
│   │   ├── config.py              # paths, journals, search model
│   │   ├── searcher.py            # semantic search + filters
│   │   ├── classifier.py          # DeepSeek behavioral classification of one paper
│   │   ├── fetcher.py             # OpenAlex client
│   │   ├── organizer.py, storage.py
│   ├── routers/                   # search.py, stats.py, papers.py
│   └── scripts/                   # offline pipeline (fetch, merge, encode, classify, check)
├── frontend/
│   └── src/
│       ├── App.jsx, router.js     # layout, sidebar, URL routing
│       ├── api.js                 # all API calls
│       ├── pages/                 # DashboardPage, SearchPage
│       ├── components/            # PaperDetail, ResearchAngles, charts
│       └── data/                  # journals.js, researchAngles.js
└── colab/                         # original fetch / classify notebooks
```

---

## Getting Started

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
PYTHONPATH=. uvicorn main:app --reload
```

API at `http://localhost:8000`, interactive docs at `http://localhost:8000/docs`.
The model and embeddings load in the background at startup; `/api/health` reports `"status": "ok"` once ready.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

App at `http://localhost:5173` (it proxies `/api` to port 8000).

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/search?q=…` | Semantic search. Optional: `top_k` (1–50), `offset`, `journals=MISQ,EJIS`, `year_min`, `year_max`, `only_behavioral` |
| POST | `/api/search` | Same, with a JSON body (`query`, `journals` as a list, …) |
| GET | `/api/stats` | Totals, per-journal and per-year counts, top theories |
| GET | `/api/papers` | List papers with filters |
| GET | `/api/papers/{doi}` | One paper by DOI |
| GET | `/api/health` | Readiness: `ok`, `starting`, or `error` |

---

## Data Pipeline

The pipeline runs locally from `backend/` (`PYTHONPATH=.`); it is deliberately not exposed over HTTP.

| Step | Script |
|------|--------|
| Fetch the four OpenAlex journals | `scripts/fetch_basket.py` |
| Fetch JAIS via Crossref DOIs + OpenAlex abstracts | `scripts/fetch_jais.py` |
| Clean (HTML, DOI dedup) and merge | `scripts/clean_merge.py` |
| Encode the corpus | `scripts/encode_corpus.py` |
| Classify unlabelled papers (needs `DEEPSEEK_API_KEY` in `backend/.env`) | `scripts/classify_missing.py` |
| Check search quality | `scripts/check_search_quality.py` |

`classify_missing.py` only touches papers without a label, checkpoints as it goes, and can be
re-run to resume. Try it on a sample first with `--limit 20`.

---

## Deployment

- **Backend**: Docker on a Hugging Face Space (`Dockerfile`, Space README in `HF_README.md`).
- **Frontend**: Vercel, project root `frontend/`. `VITE_API_URL` (in `frontend/.env.production`)
  points at the backend; `vercel.json` rewrites all paths to `index.html` so `/search?…` URLs load directly.

---

## Data

All papers are sourced from [OpenAlex](https://openalex.org); JAIS DOIs come from Crossref.

| Journal | Papers | Behavioral |
|---------|--------|-----------|
| MIS Quarterly (MISQ) | 2,195 | 645 (29.4%) |
| Information Systems Research (ISR) | 1,672 | 424 (25.4%) |
| Journal of Management Information Systems (JMIS) | 1,584 | 441 (27.8%) |
| European Journal of Information Systems (EJIS) | 1,462 | not yet classified |
| Journal of Information Technology (JIT) | 1,267 | not yet classified |
| Information Systems Journal (ISJ) | 924 | not yet classified |
| Journal of the AIS (JAIS) | 842 | not yet classified |
| Journal of Strategic Information Systems (JSIS) | 85 | not yet classified |
| **Total** | **10,031** | |

JSIS is small because OpenAlex has abstracts for very few of its articles.

---

## License

MIT
