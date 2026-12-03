"""
litscope/labeling/validate.py — Check one model answer against the codebook and the text.

A label survives only if its id is in the facet's list and its evidence appears verbatim
in the title or abstract (after normalising case, whitespace, quotes and dashes).
Everything removed is counted, so the pilot report can compare models on it.
"""

import json
import re

from litscope.labeling.codebook import EXTRACTED_PARTS, Codebook

_QUOTES = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "`": "'",
                         "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-"})


def normalize(text: str) -> str:
    t = str(text).translate(_QUOTES).lower()
    t = re.sub(r"\s*-\s*", "-", t)
    return re.sub(r"\s+", " ", t).strip()


def parse_json(content: str):
    """The JSON object in a reply, tolerating code fences and text around it; None if absent."""
    text = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _evidence_ok(evidence, source: str) -> tuple[bool, str]:
    if not isinstance(evidence, str) or not evidence.strip():
        return False, "missing"
    if "..." in evidence or "…" in evidence:
        return False, "ellipsis"
    quote = normalize(evidence).strip(" .,;:\"'")
    if len(quote.split()) < 3:
        return False, "too_short"
    return (quote in source), ("ok" if quote in source else "not_in_text")


def _items(value):
    """A facet value as a list of dicts (models sometimes return one dict instead of a list)."""
    if value is None:
        return []
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, dict)]
    return []


def validate(answer: dict, cb: Codebook, title: str, abstract: str) -> dict:
    """
    Returns {"labels": [...accepted...], "rejected": [...], "pending": [...], "problems": [...],
             "counts": {...}}. Each label: {facet, value, role, evidence}.
    """
    source = normalize(f"{title} {abstract or ''}")
    labels, rejected, problems = [], [], []

    def check(facet, item, role=None, controlled=True):
        key   = "id" if controlled else "text"
        value = item.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{facet}: item without {key}")
            return
        value = value.strip() if controlled else normalize(value)
        if controlled and value not in cb.controlled[facet].ids:
            rejected.append({"facet": facet, "value": value, "role": role, "reason": "unknown_id",
                             "evidence": item.get("evidence")})
            return
        ok, why = _evidence_ok(item.get("evidence"), source)
        record = {"facet": facet, "value": value, "role": role, "evidence": item.get("evidence")}
        if ok:
            labels.append(record)
        else:
            rejected.append({**record, "reason": f"evidence_{why}"})

    # is_topic: one primary + up to 2 related
    topic = answer.get("is_topic")
    if isinstance(topic, dict):
        if isinstance(topic.get("primary"), dict):
            check("is_topic", topic["primary"], role="primary")
        related = _items(topic.get("related"))
        if len(related) > 2:
            problems.append(f"is_topic: {len(related)} related topics (max 2), extra ignored")
        for item in related[:2]:
            check("is_topic", item, role="related")
    elif topic is not None:
        problems.append("is_topic: not an object")

    # other controlled facets; "method.design" lives at answer["method"]["design"]
    for key in cb.controlled:
        if key == "is_topic":
            continue
        top, _, sub = key.partition(".")
        node = answer.get(top)
        node = node.get(sub) if sub and isinstance(node, dict) else (None if sub else node)
        for item in _items(node):
            check(key, item)

    # extracted facets
    for facet in cb.extracted:
        node = answer.get(facet)
        if facet in EXTRACTED_PARTS:
            for part in EXTRACTED_PARTS[facet]:
                part_items = _items(node.get(part)) if isinstance(node, dict) else []
                for item in part_items:
                    check(f"{facet}.{part}", item, controlled=False)
        else:
            for item in _items(node):
                check(facet, item, controlled=False)

    # a level-2 research focus implies its level-1 parent
    parents = cb.controlled["research_focus"].parent
    have    = {l["value"] for l in labels if l["facet"] == "research_focus"}
    for l in list(labels):
        if l["facet"] == "research_focus" and l["value"] in parents and parents[l["value"]] not in have:
            labels.append({"facet": "research_focus", "value": parents[l["value"]], "role": "implied",
                           "evidence": l["evidence"]})
            have.add(parents[l["value"]])

    pending = [p for p in (answer.get("pending") or []) if isinstance(p, str)]
    given   = sum(l["role"] != "implied" for l in labels) + len(rejected)
    return {
        "labels":   labels,
        "rejected": rejected,
        "pending":  pending,
        "problems": problems,
        "counts": {
            "given":           given,                       # labels the model proposed
            "accepted":        sum(l["role"] != "implied" for l in labels),
            "unknown_id":      sum(r["reason"] == "unknown_id" for r in rejected),
            "evidence_failed": sum(r["reason"].startswith("evidence_") for r in rejected),
        },
    }
