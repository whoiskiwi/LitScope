"""
litscope/labeling/validate.py — Check one model answer against the codebook and the text.

Models cite evidence by sentence number ([T] title, [S1] … abstract sentences). A label
survives only if its id belongs to that facet and it cites at least one sentence that
exists; the program then attaches the original sentence text itself. Every label ends in
one of three lists, each entry with its reason: kept (`labels`), set aside for review
(`review` — not shown, not discarded) or removed (`rejected`).
"""

import json
import re

from litscope.labeling.codebook import EXTRACTED_CHOICES, EXTRACTED_PARTS, Codebook


# The model's own "why" says the label does not apply ("ML is only an estimation tool, not the topic").
_WHY_DENIES = re.compile(r"\bnot (?:the |a |an )?(?:topic|focus|subject|studied|what is studied)\b|"
                         r"\bonly (?:used )?(?:as )?(?:an? |the )?(?:estimation |analysis |analytic(?:al)? |empirical )?"
                         r"(?:tool|method|technique)\b", re.I)
# Words a research question about AI / analytics would use.
_AI_TERMS = re.compile(r"\b(?:AI|artificial intelligence|machine learning|ML|deep learning|neural|algorithm\w*|"
                       r"analytics|data[- ]driven|big data|predict\w*|forecast\w*|decision (?:support|aid)\w*|"
                       r"recommend\w*|automat\w*|chatbots?|bots?|LLMs?|language models?|generative|"
                       r"expert systems?|knowledge-based|intelligent)\b", re.I)
# Words that mark a named theory in the text; a "theory" cited without any of them is
# usually a construct, a technique or the phenomenon studied ("fractional calculus").
_THEORY_TERMS = re.compile(r"theor|perspective|\blens\b|framework|economics|\bview\b|paradigm", re.I)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).lower()).strip()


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


def _sentence_ids(cited, sentences: dict) -> tuple[list, list]:
    """(valid ids, invalid ids). Accepts "S3", "[S3]", "s3", 3 and "T"."""
    if isinstance(cited, (str, int)):
        cited = [cited]
    if not isinstance(cited, list):
        return [], []
    valid, invalid = [], []
    for c in cited:
        key = f"S{c}" if isinstance(c, int) else str(c).strip().strip("[]").upper()
        key = f"S{key}" if key.isdigit() else key
        (valid if key in sentences else invalid).append(key)
    return list(dict.fromkeys(valid)), invalid


def _items(value):
    """A facet value as a list of dicts (models sometimes return one dict instead of a list)."""
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, dict)]
    return []


def validate(answer: dict, cb: Codebook, sentences: dict) -> dict:
    """
    Returns {"facts", "labels", "review", "rejected", "pending", "problems", "counts"}.
    Each label: {facet, value, role, sentences, why}; review and rejected entries add "reason".
    """
    labels, review, rejected, problems = [], [], [], []
    all_ids = {key: cf.ids for key, cf in cb.controlled.items()}

    def check(facet, item, role=None, controlled=True):
        key   = "id" if controlled else "text"
        value = item.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{facet}: item without {key}")
            return
        value = value.strip() if controlled else normalize(value)
        record = {"facet": facet, "value": value, "role": role, "why": item.get("why")}
        if controlled:
            if "." in value:                                  # "parent.child" written out
                parent, _, child = value.partition(".")
                if cb.controlled[facet].parent.get(child) == parent:
                    record["value"] = value = child
            if value not in cb.controlled[facet].ids:
                other = next((k for k, ids in all_ids.items() if value in ids), None)
                rejected.append({**record, "reason": f"id_from_{other}" if other else "unknown_id"})
                return
        valid, invalid = _sentence_ids(item.get("sentences"), sentences)
        record["sentences"] = valid
        if not valid:
            rejected.append({**record, "reason": "no_valid_sentence", "cited": invalid})
            return
        if invalid:
            problems.append(f"{facet}:{value} cites missing sentences {invalid}")
        labels.append(record)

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

    for key in cb.controlled:
        if key == "is_topic":
            continue
        top, _, sub = key.partition(".")
        node = answer.get(top)
        node = node.get(sub) if sub and isinstance(node, dict) else (None if sub else node)
        for item in _items(node):
            check(key, item)

    for facet in cb.extracted:
        node = answer.get(facet)
        if facet in EXTRACTED_PARTS:
            node = node if isinstance(node, dict) else {}
            for part in EXTRACTED_PARTS[facet]:
                for item in _items(node.get(part)):
                    check(f"{facet}.{part}", item, controlled=False)
            for field, allowed in EXTRACTED_CHOICES.get(facet, {}).items():
                choice = node.get(field)
                if isinstance(choice, str) and choice.strip().lower() in allowed:
                    labels.append({"facet": f"{facet}.{field}", "value": choice.strip().lower(),
                                   "role": None, "why": None, "sentences": []})
                elif choice is not None:
                    problems.append(f"{facet}.{field}: {choice!r} is not one of {allowed}")
        else:
            for item in _items(node):
                check(facet, item, controlled=False)

    # a level-2 research focus implies its level-1 parent
    parents = cb.controlled["research_focus"].parent
    have    = {l["value"] for l in labels if l["facet"] == "research_focus"}
    for l in list(labels):
        if l["facet"] == "research_focus" and l["value"] in parents and parents[l["value"]] not in have:
            labels.append({**l, "value": parents[l["value"]], "role": "implied"})
            have.add(parents[l["value"]])

    # Topic labels that contradict the model's own reasoning. AI / analytics must be named
    # in the model's research question or in the paper's own title.
    question = str(answer.get("research_question") or "")
    title    = sentences.get("T", "")
    for l in list(labels):
        if l["facet"] != "is_topic":
            continue
        reason = None
        if l.get("why") and _WHY_DENIES.search(str(l["why"])):
            reason = "why_contradicts"
        elif l["value"] == "ai_analytics_decision_support" and not _AI_TERMS.search(question + " " + title):
            reason = "not_in_research_question_or_title"
        if reason:
            labels.remove(l)
            rejected.append({**l, "reason": reason})

    # A theory whose cited sentences and title never speak of a theory goes to review.
    for l in list(labels):
        if l["facet"] == "theory":
            cited = " ".join(sentences.get(k, "") for k in l["sentences"])
            if not _THEORY_TERMS.search(cited + " " + title):
                labels.remove(l)
                review.append({**l, "reason": "no_theory_word_in_text"})

    proposed = [l for l in labels if l["role"] != "implied" and l["sentences"]]
    return {
        "facts":    {k: answer.get(k) for k in ("research_question", "approach")},
        "labels":   labels,
        "review":   review,
        "rejected": rejected,
        "pending":  [p for p in (answer.get("pending") or []) if isinstance(p, str)],
        "problems": problems,
        "counts": {
            "given":           len(proposed) + len(review) + len(rejected),
            "accepted":        len(proposed),
            "unknown_id":      sum(r["reason"] == "unknown_id" or r["reason"].startswith("id_from_") for r in rejected),
            "evidence_failed": sum(r["reason"] == "no_valid_sentence" for r in rejected),
            "inconsistent":    sum(r["reason"] in ("why_contradicts", "not_in_research_question_or_title")
                                   for r in rejected),
            "review":          len(review),
        },
    }
