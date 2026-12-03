"""
litscope/labeling/codebook.py — Turn the codebook in backend/taxonomy/ into the labelling
prompt, and expose the allowed ids per facet for validation.

The system prompt is identical for every paper (Bailian caches it); only the user message
carries the paper, with its title and abstract sentences numbered ([T], [S1] …) so that
models cite evidence by number. The prompt hash is stored with every result so runs under
different prompt versions are never mixed.
"""

import hashlib
import json
import os
from dataclasses import dataclass, field

import yaml

from litscope.labeling.sentences import number

TAXONOMY = os.path.join(os.path.dirname(__file__), "..", "..", "taxonomy")
MAX_ABSTRACT_CHARS = 4000     # ISJ editorials stored as full text are cut here

# Extracted (free-text) facets that are split into named parts in the output.
EXTRACTED_PARTS = {
    "manipulated_observed": ["changed", "measured"],
    "setting":              ["setting", "region", "period"],
}
# Single-choice fields inside an extracted facet.
EXTRACTED_CHOICES = {
    "manipulated_observed": {"manipulation": ["yes", "no", "unclear"]},
}


@dataclass
class ControlledFacet:
    key: str                  # output key, e.g. "research_focus" or "method.design"
    facet: str                # facet id in facets.yaml
    name: str
    cardinality: str
    values: list              # YAML entries (with children)
    ids: set = field(default_factory=set)
    parent: dict = field(default_factory=dict)   # level-2 id -> level-1 id


@dataclass
class Codebook:
    version: str
    rules: list
    controlled: dict          # key -> ControlledFacet
    extracted: dict           # facet id -> its facets.yaml entry


def _load_yaml(name):
    with open(os.path.join(TAXONOMY, name), encoding="utf-8") as f:
        return yaml.safe_load(f)


def load() -> Codebook:
    registry = _load_yaml("facets.yaml")
    controlled, extracted = {}, {}
    for f in registry["facets"]:
        if f["assigned_by"] == "extracted":
            extracted[f["id"]] = f
        if f["assigned_by"] != "model" or not f.get("file"):
            continue
        data = _load_yaml(f["file"])
        for list_name in f["lists"]:
            key = f"{f['id']}.{list_name}" if len(f["lists"]) > 1 else f["id"]
            cf = ControlledFacet(key=key, facet=f["id"], name=f["name"],
                                 cardinality=f["cardinality"], values=data[list_name])
            for v in cf.values:
                cf.ids.add(v["id"])
                for child in v.get("children", []):
                    cf.ids.add(child["id"])
                    cf.parent[child["id"]] = v["id"]
            controlled[key] = cf
    return Codebook(version=str(registry["version"]), rules=registry["rules"],
                    controlled=controlled, extracted=extracted)


# ── Prompt rendering ────────────────────────────────────────────────────────────
def _describe(v) -> str:
    parts = [v["name"] + "."]
    if v.get("question"):
        parts.append(v["question"])
    if v.get("tags"):
        parts.append("Covers: " + "; ".join(v["tags"]) + ".")
    if v.get("include"):
        parts.append("Include: " + "; ".join(v["include"]) + ".")
    if v.get("exclude"):
        parts.append("Exclude: " + "; ".join(v["exclude"]) + ".")
    if v.get("note"):
        parts.append("Note: " + v["note"])
    if v.get("example"):
        parts.append(f"Example: {v['example']}.")
    if isinstance(v.get("examples"), dict):
        ex = v["examples"]
        if ex.get("positive"):
            parts.append(f"[Yes] {ex['positive']}.")
        if ex.get("negative"):
            parts.append(f"[No] {ex['negative']}.")
    return " ".join(parts)


def _output_template(cb: Codebook) -> dict:
    one   = {"id": "<id>", "sentences": ["S2"], "why": "<how that sentence shows it, max 10 words>"}
    label = [one]
    item  = [{"text": "<short phrase>", "sentences": ["S3"]}]
    out = {
        "research_question": "<what the authors want to find out, your words, max 25 words>",
        "approach":          "<how they answer it, your words, max 20 words>",
        "is_topic":          {"primary": one, "related": label},
    }
    for key in cb.controlled:
        if key == "is_topic":
            continue
        top, _, sub = key.partition(".")
        if sub:
            out.setdefault(top, {})[sub] = label
        else:
            out[top] = label
    for facet in cb.extracted:
        if facet in EXTRACTED_PARTS:
            node = {k: "|".join(v) for k, v in EXTRACTED_CHOICES.get(facet, {}).items()}
            node.update({p: item for p in EXTRACTED_PARTS[facet]})
            out[facet] = node
        else:
            out[facet] = item
    out["pending"] = ["<facet key you cannot decide from the text>"]
    return out


def system_prompt(cb: Codebook) -> str:
    lines = [
        f"You label information systems (IS) research papers with a fixed codebook (version {cb.version}).",
        "You receive one paper: its TITLE and ABSTRACT. Read only that text; do not use outside knowledge "
        "about the paper. Return ONE JSON object and nothing else.",
        "",
        "GLOBAL RULES",
    ]
    for r in cb.rules:
        lines.append(f"- {r['id']}: {' '.join(r['rule'].split())}")
    lines += [
        "",
        "HOW TO FILL THE JSON",
        "- The paper's title is numbered [T] and its abstract sentences [S1], [S2], ...",
        "- First write research_question (what the authors want to find out) and approach (how they answer it), "
        "in your own words. Topics and focus come from the research question; methods and data come from the "
        "approach. A technique that only appears in the approach is never a topic.",
        "- Use only the ids listed under FACETS. A paper usually has several labels per facet; give every one that "
        "applies. Where a label has a question, answer it from the text before assigning the label.",
        "- sentences: the numbers of the sentences that show the label applies — as few as possible, usually one. "
        "Do not cite sentences that only describe prior work, background or motivation. A label you cannot tie to "
        "a sentence must be left out.",
        "- why: at most 10 words on how the cited sentence supports the label.",
        "- is_topic: exactly one primary topic and at most 2 related topics. Related topics are optional: add one "
        "only if the research question itself is also about that topic, never for a method or data source.",
        "- research_focus: level-2 ids (indented) may be used and imply their level-1 parent.",
        "- An empty list means nothing in that facet applies. If the text is too thin to decide a facet, put its key "
        "(e.g. \"method.analysis\") in \"pending\" and leave the facet empty; for is_topic use \"primary\": null.",
        "- Extracted facets (subject, manipulated_observed, setting, theory): short lower-case phrases, each with "
        "its sentence numbers. manipulated_observed.manipulation is exactly one of yes / no / unclear.",
        "",
        "OUTPUT FORMAT",
        "{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}"
                           for k, v in _output_template(cb).items()) + "\n}",
        "",
        "FACETS",
    ]
    for key, cf in cb.controlled.items():
        how = {"primary_plus_related": "one primary + up to 2 related", "multi": "multi-select"}[cf.cardinality]
        lines.append(f"\n## {key} — {cf.name} ({how})")
        for v in cf.values:
            lines.append(f"- {v['id']}: {_describe(v)}")
            for child in v.get("children", []):
                lines.append(f"  - {child['id']} (level 2 under {v['id']}): {_describe(child)}")
    lines.append("\n## Extracted facets (free text)")
    for facet, f in cb.extracted.items():
        text = " ".join(str(f.get("description", f["name"])).split())
        if f.get("question"):
            text += " " + f["question"]
        ex = f.get("examples") or {}
        if ex.get("positive"):
            text += f" [Yes] {ex['positive']}."
        if ex.get("negative"):
            text += f" [No] {ex['negative']}."
        lines.append(f"- {facet}: {text}")
    lines += ["", "Return only the JSON object."]
    return "\n".join(lines)


def user_message(title: str, abstract) -> tuple[str, dict]:
    """The numbered paper text for the model, and {"T": …, "S1": …} for the validator."""
    abstract = abstract if isinstance(abstract, str) else ""
    if len(abstract) > MAX_ABSTRACT_CHARS:
        abstract = abstract[:MAX_ABSTRACT_CHARS].rsplit(" ", 1)[0]
    sentences = number(title, abstract)
    text = "\n".join(f"[{k}] {v}" for k, v in sentences.items())
    return text, sentences


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
