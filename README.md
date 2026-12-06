# LitScope — IS Literature Explorer

A discovery tool for Information Systems academic literature. It gives you **two complementary
ways to find papers** across the AIS Senior Scholars' Basket of 8:

1. **Semantic search** — describe what you're looking for in plain language, and LitScope ranks
   papers by *meaning*, not keyword overlap, using an embedding model **fine-tuned on IS literature**.
2. **Feature filters** — every paper is auto-labelled across IS facets (topic, research tradition,
   research focus, application domain, …) by a three-LLM consensus **distilled into a fast
   classifier**, so you can carve the library down to the exact slice you need.

Live: frontend on Vercel, backend on a Hugging Face Space (`whoiskiwi/litscope`).

---

## What It Does

- **Semantic search** over 10,031 papers from MISQ, ISR, JMIS, EJIS, ISJ, JAIS, JIT, JSIS. A search
  for *“technology acceptance”* also surfaces TAM, UTAUT and perceived-ease-of-use studies that share
  none of those words.
- **Feature filters** — stack facet labels (e.g. *healthcare* + *platforms* + *behavioral*) to narrow
  the corpus, then search within it. Labels cover **8,814 papers**.
- **Filters** by journal and publication year; results page up to the top 100.
- **Shareable searches** — every query and filter lives in the URL (`/search?q=…&j=MISQ,EJIS&from=2015&lab=…`).
- **Research-angle browsing** — one-click searches organised by the IS discipline's intellectual core
  (Sidorova et al., 2008).
- **Per-label evidence** — each AI label on a human-verified paper can be expanded to the sentence(s)
  it was drawn from.

---

## Architecture

```
OpenAlex API  (+ Crossref for JAIS, whose OpenAlex source is polluted)
    ↓
papers_classified.csv  (title, abstract, year, DOI, venue, authors)
    ↓                                              ↓
A-line: SEMANTIC SEARCH                      B-line: FEATURE LABELS
    ↓                                              ↓
bge-large-en-v1.5 fine-tuned on IS           3-LLM consensus (deepseek + minimax + qwen,
query→paper pairs → 1024-dim vectors         need=3) labels a 3,237-paper teacher sample
papers_embeddings.npy                              ↓
                                             distil → logistic-regression classifier on the
                                             embeddings labels the remaining 5,577 papers
                                             display_distill.json  (teacher + student, 8,814)
    ↓                                              ↓
          FastAPI backend (Hugging Face Space)  +  React frontend (Vercel)
```

`papers_embeddings.npy` is aligned **row-by-row** with `papers_classified.csv` (and the labeller's
`row` index): never reorder or add rows without re-running `scripts/encode_corpus.py`.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Data source | OpenAlex API, Crossref (JAIS) |
| Search embeddings | `whoiskiwi/bge-large-is-finetuned` — BAAI/bge-large-en-v1.5 fine-tuned on IS query→paper pairs (1024-dim), chosen by evaluation (below) |
| Labeling (teacher) | 3-LLM consensus via Alibaba Cloud Bailian — `deepseek` + `minimax` + `qwen`, all three must agree |
| Labeling (student) | scikit-learn logistic-regression classifiers distilled from the teacher, run offline |
| Backend | FastAPI + Python |
| Frontend | React 18 + Vite, Editorial template by HTML5 UP |

---

## Search Quality

Ranking is **pure cosine similarity** between the query (with the bge query prefix) and each paper's
title + abstract. Models were compared on a hand-judged gold set, pooled from multiple retrieval
systems to avoid favouring any one model (self-pooling bias), then re-pooled and re-judged whenever a
new candidate model was added (`backend/data/eval/RESULTS.md`).

**Final fair ranking (573 query–paper pairs):**

| Model | nDCG@10 | recall@10 | MRR@10 |
|-------|---------|-----------|--------|
| **whoiskiwi/bge-large-is-finetuned (used)** | **0.957** | 0.541 | 1.000 |
| BAAI/bge-large-en-v1.5 (base) | 0.954 | 0.537 | 1.000 |
| gte-large | 0.938 | — | — |
| thenlper/gte-small (old production) | 0.899 | 0.505 | 0.967 |

The base bge-large is already near the ceiling (MRR 1.000); fine-tuning gives a small but
no-regression gain, and adds genuine IS-domain adaptation, so the fine-tuned model ships. Earlier
versions added a "behavioral boost" and "theory match" bonus to the score — on the gold set they cut
nDCG@10 from 0.84 to 0.34, so they were removed; use the feature filters instead.

After any change to the searcher, embeddings or model, run the regression check — it runs the
production search path against the gold set and fails if the scores move:

```bash
cd backend && PYTHONPATH=. python scripts/check_search_quality.py
```

---

## AI Labeling & Distillation (B-line)

Filtering by research features needs every paper labelled across the IS codebook (`codebook_version
0.2.2`): `is_topic`, `research_tradition`, `research_focus`, `application_domain`, `method.design`,
`method.data_source`, `method.analysis`, `evidence_type`, `manipulation`. Labelling all ~9,000 papers
with LLMs would cost money and hours, so LitScope distils the labeller into a reusable classifier:

1. **Teacher** — `deepseek` + `minimax` + `qwen` label a stratified ~3,000-paper sample; only labels
   all three agree on are kept (high precision, evidence-backed). With earlier runs this is **3,237
   papers** (`scripts/label_papers.py` → `scripts/build_display_labels.py`, ~¥42).
2. **Student** — for each `(facet, class)`, a `StandardScaler → LogisticRegression` is trained on the
   production embeddings, measured by 5-fold CV, and **gated**: it only earns a class if
   support ≥ 12 and CV-F1 ≥ 0.60. **31 of 98 classes pass** (`scripts/distill_train.py`,
   `data/distill/REPORT.md`).
3. **Predict** — the student labels the remaining 5,577 papers from their vectors, for trusted classes
   only; the rest stay teacher-only or blank (`scripts/distill_predict.py`).

**Honest routing** is the point. Embeddings capture *what a paper is about* but not *how it was
studied* (method details are rarely in the abstract), so:

| Facet | Coverage | Student CV-F1 |
|-------|----------|---------------|
| `is_topic`, `research_tradition`, `research_focus`, `application_domain` | full corpus (student-reliable) | ~0.71 |
| `method.design`, `method.analysis`, `evidence_type` | teacher subset only (few classes pass) | — |
| `method.data_source`, `manipulation` | teacher subset only (student abstains) | — |

The merged output `data/labels/display_distill.json` (8,814 papers, each tagged
`source: "teacher" | "student"`) uses the exact schema the backend already serves — pointing
`config.DISPLAY_LABELS` at it is the only change needed. The student bundle
(`data/models/facet_students.pkl`) is reusable on future papers.

---

## Project Structure

```
LitScope/
├── backend/
│   ├── main.py                    # FastAPI app: routers, CORS, health, startup warm-up
│   ├── requirements.txt
│   ├── data/
│   │   ├── papers_classified.csv  # the corpus
│   │   ├── papers_embeddings.npy  # fine-tuned bge-large vectors, row-aligned with the CSV
│   │   ├── labels/
│   │   │   ├── runs.jsonl          # raw per-model LLM label runs
│   │   │   ├── display_distill.json# merged teacher+student labels served to the site
│   │   │   └── display_pilot.json  # earlier 281-paper pilot (kept)
│   │   ├── models/facet_students.pkl  # distilled student classifier bundle
│   │   └── eval/                   # gold set, judgments, model comparison (RESULTS.md)
│   ├── litscope/
│   │   ├── config.py              # paths, journals, search model, DISPLAY_LABELS
│   │   ├── searcher.py            # semantic search + filters
│   │   ├── labels.py              # serves display labels + facet counts
│   │   ├── labeling/codebook.py   # the IS facet codebook + prompts
│   │   ├── fetcher.py, organizer.py, storage.py
│   ├── routers/                   # search.py, stats.py, papers.py, labels.py
│   └── scripts/                   # offline pipeline (fetch, encode, label, distill, check)
├── frontend/
│   └── src/
│       ├── App.jsx, router.js     # layout, sidebar, URL routing
│       ├── api.js                 # all API calls
│       ├── pages/                 # DashboardPage, SearchPage
│       ├── components/            # PaperDetail, ResearchAngles, LabelFilters
│       └── data/                  # journals.js, researchAngles.js
└── colab/                         # fetch / classify / fine-tuning notebooks
```

---

## Getting Started

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
PYTHONPATH=. uvicorn main:app --reload
```

API at `http://localhost:8000`, interactive docs at `/docs`. The model and embeddings load in the
background at startup; `/api/health` reports `"status": "ok"` once ready.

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
| GET | `/api/search?q=…` | Semantic search. Optional: `top_k`, `offset`, `journals=MISQ,EJIS`, `year_min`, `year_max`, `labels=is_topic:platforms_ecommerce,…` |
| GET | `/api/labels/facets` | Every facet/value with the paper count it would leave under the current filters |
| GET | `/api/stats` | Totals, per-journal and per-year counts, top theories |
| GET | `/api/papers` / `/api/papers/{doi}` | List papers with filters / one paper by DOI |
| GET | `/api/health` | Readiness: `ok`, `starting`, or `error` |

---

## Data Pipeline

The pipeline runs locally from `backend/` (`PYTHONPATH=.`); it is deliberately not exposed over HTTP.

| Step | Script |
|------|--------|
| Fetch the OpenAlex journals (+ JAIS via Crossref) | `scripts/fetch_basket.py`, `scripts/fetch_jais.py` |
| Clean (HTML, DOI dedup) and merge | `scripts/clean_merge.py`, `scripts/clean_corpus.py` |
| Encode the corpus | `scripts/encode_corpus.py` |
| Build fine-tuning pairs → train on Colab | `scripts/build_finetune_data.py`, `colab/fine-tuning/06_finetune_bge.ipynb` |
| Label a teacher sample with 3 LLMs | `scripts/label_papers.py` → `scripts/build_display_labels.py` |
| Distil the student & predict the rest | `scripts/distill_build_dataset.py` → `distill_train.py` → `distill_predict.py` |
| Check search quality | `scripts/check_search_quality.py` |

---

## Deployment

- **Backend**: Docker on a Hugging Face Space (`Dockerfile`, Space README in `HF_README.md`). The
  search model is baked into the image so cold starts need no download.
- **Frontend**: Vercel, project root `frontend/`. `VITE_API_URL` (in `frontend/.env.production`) points
  at the backend; `vercel.json` rewrites all paths to `index.html` so `/search?…` URLs load directly.

---

## Data

All papers are sourced from [OpenAlex](https://openalex.org); JAIS DOIs come from Crossref.

| Journal | Papers |
|---------|--------|
| MIS Quarterly (MISQ) | 2,195 |
| Information Systems Research (ISR) | 1,672 |
| Journal of Management Information Systems (JMIS) | 1,584 |
| European Journal of Information Systems (EJIS) | 1,462 |
| Journal of Information Technology (JIT) | 1,267 |
| Information Systems Journal (ISJ) | 924 |
| Journal of the AIS (JAIS) | 842 |
| Journal of Strategic Information Systems (JSIS) | 85 |
| **Total** | **10,031** |

JSIS is small because OpenAlex has abstracts for very few of its articles. Of the indexed papers,
**8,814 carry feature labels** (3,237 from the 3-LLM teacher, 5,577 from the distilled student).

---

## License

MIT
