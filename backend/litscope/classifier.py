"""
classifier.py — Behavioral-theory classification of one paper via the DeepSeek API

The prompt is the theory-first prompt from colab/02_classify_papers.ipynb, which
produced the labels of the original 5,451 papers. Keep it identical so new labels
are comparable with existing ones. The batch loop lives in
scripts/classify_missing.py.
"""

import json
import time
import requests
from litscope.config import DEEPSEEK_API_KEY

_API_URL = "https://api.deepseek.com/v1/chat/completions"

_PROMPT = """You are an expert reviewer of Information Systems (IS) academic papers.

Read only the TITLE and ABSTRACT. Determine whether this paper uses a behavioral or psychological theory as its PRIMARY theoretical foundation.

Title: {title}
Abstract: {abstract}

Behavioral IS papers typically show:
- Explicit theory names: TAM, TPB, UTAUT, Prospect Theory, SDT, Social Cognitive Theory, Trust Theory, Privacy Calculus, etc.
- Hypothesis language: "we hypothesize", "H1:", "proposed model", "theoretical model"
- Methods: survey, experiment, SEM, regression on human subjects

Non-behavioral IS papers typically show:
- Technical focus: algorithm, optimization, game theory, mechanism design, simulation
- No human behavioral angle: mathematical model, analytical model, pure ML/DL

Step 1 — Does the abstract name any behavioral or psychological theory?
Step 2 — Does it use hypothesis language or test a behavioral model?
Step 3 — Is the core contribution behavioral insight or technical/algorithmic?

Reply in JSON only:
{{"is_behavioral": true or false, "theories_used": ["only behavioral/psychological theories, empty if none"], "confidence": "high" or "medium" or "low", "reason": "one sentence citing evidence from the abstract"}}

Note: theories_used must only contain behavioral/psychological theories. Do NOT include game theory, information theory, or economic models."""

# Papers that are not research articles are labelled without an API call
# (same rule as the notebook).
_NON_RESEARCH_TITLE_KEYWORDS = ("Special Section", "Call for Papers", "Editor")


def is_non_research(title: str, abstract: str) -> bool:
    return len(abstract) < 50 or any(kw in title for kw in _NON_RESEARCH_TITLE_KEYWORDS)


def classify_paper(title: str, abstract: str, retries: int = 4) -> dict | None:
    """
    Classify one paper. Returns {"is_behavioral", "theories_used", "confidence",
    "reason"}, or None if every attempt failed — callers should leave the paper
    unclassified so a later run retries it, rather than store an error as a label.
    """
    if not DEEPSEEK_API_KEY:
        raise RuntimeError("DEEPSEEK_API_KEY is not set (put it in backend/.env)")

    body = {
        "model":       "deepseek-chat",
        "messages":    [{"role": "user", "content": _PROMPT.format(title=title, abstract=abstract)}],
        "temperature": 0.1,
    }
    headers = {"Authorization": f"Bearer {DEEPSEEK_API_KEY}", "Content-Type": "application/json"}

    for attempt in range(retries):
        try:
            r = requests.post(_API_URL, headers=headers, json=body, timeout=60)
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
            content = content.strip().replace("```json", "").replace("```", "").strip()
            result  = json.loads(content)
            if isinstance(result.get("is_behavioral"), bool):
                return result
        except Exception as e:
            print(f"    [retry {attempt + 1}/{retries}] {type(e).__name__}: {e}")
        time.sleep(2 ** attempt)
    return None
