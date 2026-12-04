"""
config.py — Global configuration, the single source of truth for all constants
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── API Keys ──────────────────────────────────────────────────────────────────
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
# Free OpenAlex key (own $1/day allowance instead of the shared no-key $0.10); either name works.
OPENALEX_API_KEY = os.getenv("OPEN_ALEX_API_KEY") or os.getenv("OPENALEX_API_KEY", "")
# Alibaba Cloud Bailian (Model Studio), Beijing region — the multi-model labelling pipeline.
ALI_API_KEY      = os.getenv("ALI_API_KEY", "")
BAILIAN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

# ── Journal configuration ─────────────────────────────────────────────────────
JOURNALS = [
    {
        "name":        "Information Systems Research",
        "short":       "ISR",
        "openalex_id": "S202812398",
        "issn":        "1047-7047",
        "platform":    "INFORMS / ISR",
        "max":         3000,
    },
    {
        "name":        "MIS Quarterly",
        "short":       "MISQ",
        "openalex_id": "S57293258",
        "issn":        "0276-7783",
        "platform":    "AIS / MISQ",
        "max":         2000,
    },
    {
        "name":        "Journal of Management Information Systems",
        "short":       "JMIS",
        "openalex_id": "S9954729",
        "issn":        "0742-1222",
        "platform":    "Taylor & Francis / JMIS",
        "max":         2000,
    },
    # ── AIS "Senior Scholars' Basket of 8" expansion (added 2026-09) ──────────────
    # JAIS is NOT here — its OpenAlex source is polluted (~29k items); it is fetched
    # separately via Crossref clean DOIs (see scripts/fetch_jais.py).
    {
        "name":        "European Journal of Information Systems",
        "short":       "EJIS",
        "openalex_id": "S116712389",
        "issn":        "0960-085X",
        "platform":    "Palgrave / EJIS",
        "max":         2000,
    },
    {
        "name":        "Information Systems Journal",
        "short":       "ISJ",
        "openalex_id": "S92260147",
        "issn":        "1350-1917",
        "platform":    "Wiley / ISJ",
        "max":         2000,
    },
    {
        "name":        "Journal of Information Technology",
        "short":       "JIT",
        "openalex_id": "S135086714",
        "issn":        "0268-3962",
        "platform":    "SAGE / JIT",
        "max":         2000,
    },
    {
        "name":        "The Journal of Strategic Information Systems",
        "short":       "JSIS",
        "openalex_id": "S6144335",
        "issn":        "0963-8687",
        "platform":    "Elsevier / JSIS",
        "max":         2000,
    },
]

# Short names of every journal in the corpus — the search API's journal filter values.
# JAIS is added by hand because it is fetched outside JOURNALS (platform "AIS / JAIS").
JOURNAL_SHORTS = [j["short"] for j in JOURNALS] + ["JAIS"]

# ── Platform mapping ─────────────────────────────────────────────────────────
VENUE_PLATFORM_MAP = {j["name"]: j["platform"] for j in JOURNALS}

PLATFORM_ORDER = [j["platform"] for j in JOURNALS]

# ── OpenAlex fetch parameters ─────────────────────────────────────────────────
OPENALEX_USER_AGENT = "LitScope/1.0 (Academic Research; mailto:researcher@email.com)"
FETCH_BATCH         = 200

# ── Data paths ────────────────────────────────────────────────────────────────
DATA_DIR        = "data"
RAW_CSV         = f"{DATA_DIR}/papers_raw.csv"
CLASSIFIED_CSV  = f"{DATA_DIR}/papers_classified.csv"
CLEAN_CSV       = f"{DATA_DIR}/papers_clean.csv"   # same rows; marks duplicate copies (scripts/clean_corpus.py)
BY_PLATFORM_CSV = f"{DATA_DIR}/papers_by_platform.csv"
BY_PLATFORM_DIR = f"{DATA_DIR}/by_platform"
EMBEDDINGS_FILE  = f"{DATA_DIR}/papers_embeddings.npy"
# Labels shown on the site: those all three labelling models agree on, checked against
# blind references (scripts/build_display_labels.py). Keyed by row of papers_classified.csv.
DISPLAY_LABELS   = f"{DATA_DIR}/labels/display_pilot.json"

# ── Search embedding model ────────────────────────────────────────────────────
# Chosen by evaluation against the manual gold set (backend/data/eval/, RESULTS.md).
# On the unbiased multi-model-pooled gold (458 pairs, 10,031 corpus), gte-small and
# bge-small are the top two and essentially tied:
#   gte-small  nDCG@10=0.840  recall@10=0.558  MRR@10=0.950
#   bge-small  nDCG@10=0.822  recall@10=0.546  MRR@10=0.919
# gte-small selected (marginally best). It needs NO query/document prefix.
# NOTE: papers_embeddings.npy MUST be encoded with the SAME model (gte-small, no
# prefix, text = title + ". " + abstract). Keep them in sync when changing model.
SEARCH_MODEL        = "thenlper/gte-small"
SEARCH_QUERY_PREFIX = ""

# ── CSV column order ──────────────────────────────────────────────────────────
CSV_COLUMNS = [
    "title", "abstract", "year", "venue", "authors",
    "doi", "url", "source", "platform",
    "is_behavioral", "theories_used", "confidence", "reason",
]
