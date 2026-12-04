"""
storage.py — CSV read/write, the single place handling encoding and column order
"""

from functools import lru_cache

import pandas as pd
from litscope.config import CLEAN_CSV, CSV_COLUMNS


def load_csv(path: str) -> pd.DataFrame:
    try:
        df = pd.read_csv(path)
    except FileNotFoundError:
        df = pd.DataFrame(columns=CSV_COLUMNS)
    df["year"] = pd.to_numeric(df.get("year"), errors="coerce")
    return df


def save_csv(df: pd.DataFrame, path: str) -> None:
    for col in CSV_COLUMNS:
        if col not in df.columns:
            df[col] = None
    df = df[CSV_COLUMNS]
    df.to_csv(path, index=False, encoding="utf-8-sig")


def get_existing_dois(df: pd.DataFrame) -> set:
    return set(df["doi"].dropna().str.strip().str.lower())


@lru_cache(maxsize=1)
def duplicate_copies() -> dict:
    """{row: row of the copy kept} for papers stored twice (e.g. MISQ via both JSTOR and the ACM
    library), from papers_clean.csv; rows match papers_classified.csv. Empty if the file is missing."""
    try:
        df = pd.read_csv(CLEAN_CSV, usecols=["row", "duplicate_of"])
    except FileNotFoundError:
        return {}
    df = df[df["duplicate_of"].notna()]
    return dict(zip(df["row"].astype(int), df["duplicate_of"].astype(int)))
