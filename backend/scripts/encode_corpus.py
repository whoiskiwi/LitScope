"""
scripts/encode_corpus.py — Encode the whole corpus with the chosen search model.

Encodes every paper's (title + abstract) with SEARCH_MODEL (bge-small) and saves
the vectors to EMBEDDINGS_FILE, aligned row-by-row with papers_classified.csv so the
searcher can load them directly. Documents get NO prefix (bge convention); the query
prefix is applied at search time in searcher.py.

Usage: PYTHONPATH=. python scripts/encode_corpus.py
"""

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

from litscope.config import CLASSIFIED_CSV, EMBEDDINGS_FILE, SEARCH_MODEL

df    = pd.read_csv(CLASSIFIED_CSV)
texts = (df["title"].fillna("") + ". " + df["abstract"].fillna("")).tolist()
print(f"Encoding {len(texts)} papers with {SEARCH_MODEL} ...")

model = SentenceTransformer(SEARCH_MODEL)
emb   = model.encode(texts, batch_size=32, show_progress_bar=True, convert_to_numpy=True).astype("float32")

np.save(EMBEDDINGS_FILE, emb)
print(f"Saved {emb.shape} -> {EMBEDDINGS_FILE}")
