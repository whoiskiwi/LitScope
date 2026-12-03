"""
litscope/labeling/sentences.py — Number the title and abstract sentences ([T], [S1], [S2] …)
so models cite evidence by number and the program quotes the original text itself.
"""

import re

_HOLD = "․"     # stands in for a "." that must not end a sentence

_ABBREVIATIONS = re.compile(
    r"\b(?:e\.g|i\.e|et al|cf|vs|viz|etc|approx|ca|Fig|Figs|Eq|Eqs|No|Nos|Vol|pp|Dr|Prof|Mr|Mrs|Ms|"
    r"Jr|Sr|St|Inc|Ltd|Corp|Co|Ph\.D|U\.S|U\.K|U\.N|E\.U|a\.k\.a)\.", re.I)
_INITIAL  = re.compile(r"\b([A-Z])\.(?=\s?[A-Z])")          # "Allen S. Lee", "J. R. Smith"
_DECIMAL  = re.compile(r"(\d)\.(\d)")
_BOUNDARY = re.compile(r"(?<=[.!?])[\"”’)\]]*\s+(?=[\"“(\[]?[A-Z0-9])"   # ". The", '." We'
                       r"|(?<=[a-z)]{2}[.!?])(?=[A-Z][a-z])")             # glued "effects.We"


def split_sentences(text) -> list[str]:
    if not isinstance(text, str) or not text.strip():
        return []
    held = _ABBREVIATIONS.sub(lambda m: m.group(0).replace(".", _HOLD), text)
    held = _INITIAL.sub(lambda m: m.group(1) + _HOLD, held)
    held = _DECIMAL.sub(lambda m: m.group(1) + _HOLD + m.group(2), held)
    parts = [p.strip().replace(_HOLD, ".") for p in _BOUNDARY.split(held)]
    return [p for p in parts if p]


def number(title: str, abstract) -> dict:
    """{"T": title, "S1": first sentence, …} in reading order."""
    numbered = {"T": str(title).strip()}
    for i, s in enumerate(split_sentences(abstract), 1):
        numbered[f"S{i}"] = s
    return numbered
