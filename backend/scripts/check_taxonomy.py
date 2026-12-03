"""
scripts/check_taxonomy.py — Validate the codebook in backend/taxonomy/.

Checks that every file parses, every facet in facets.yaml points at an existing file,
and label ids are snake_case and unique within their facet (children included).
Prints a per-facet summary. Exit code 1 on any problem.

Usage (from backend/): python scripts/check_taxonomy.py
"""

import os
import re
import sys

import yaml

TAXONOMY = os.path.join(os.path.dirname(__file__), "..", "taxonomy")
ID_RE    = re.compile(r"^[a-z][a-z0-9_]*$")
# An unquoted comma inside a YAML flow map ({ name: A (B, C) }) silently splits the value
# into bogus keys, so any key outside this set is reported.
KNOWN_KEYS = {"id", "name", "zh", "question", "note", "example", "examples",
              "include", "exclude", "tags", "children", "oecd", "openalex_subfields"}
problems = []


def load(name):
    with open(os.path.join(TAXONOMY, name), encoding="utf-8") as f:
        return yaml.safe_load(f)


def walk(values, path):
    """Yield (id, depth) for a list of label dicts, descending into `children`."""
    for v in values or []:
        if "id" not in v:
            problems.append(f"{path}: entry without id: {v}")
            continue
        unknown = set(v) - KNOWN_KEYS
        if unknown:
            problems.append(f"{path}.{v['id']}: unexpected keys {sorted(unknown)} (unquoted comma?)")
        for key in ("include", "exclude", "tags"):
            for item in v.get(key, []):
                if not isinstance(item, str):
                    problems.append(f"{path}.{v['id']}.{key}: item is not text {item} (unquoted colon?)")
        yield v["id"], 1
        for cid, depth in walk(v.get("children"), f"{path}.{v['id']}"):
            yield cid, depth + 1


def check_ids(ids, where):
    seen = set()
    for i in ids:
        if not ID_RE.match(str(i)):
            problems.append(f"{where}: id '{i}' is not snake_case")
        if i in seen:
            problems.append(f"{where}: duplicate id '{i}'")
        seen.add(i)


def main():
    registry = load("facets.yaml")
    print(f"codebook version {registry['version']} — {len(registry['facets'])} facets, {len(registry['rules'])} rules\n")

    for facet in registry["facets"]:
        f = facet.get("file")
        if not f:
            print(f"  {facet['id']:<22} {facet['assigned_by']:<10} (no controlled list)")
            continue
        if not os.path.exists(os.path.join(TAXONOMY, f)):
            problems.append(f"facet {facet['id']}: missing file {f}")
            continue
        data = load(f)
        for key in facet.get("lists", []):
            values = data.get(key)
            if not isinstance(values, list) or not values:
                problems.append(f"facet {facet['id']}: {f} has no list '{key}'")
                continue
            ids = [i for i, _ in walk(values, f"{f}:{key}")]
            check_ids(ids, f"{f}:{key}")
            top = len(values)
            print(f"  {facet['id']:<22} {facet['assigned_by']:<10} {f}:{key:<22} "
                  f"{top} values" + (f" (+{len(ids) - top} level-2)" if len(ids) > top else ""))

    # The judgements that models got wrong in the smoke test must keep a decision question
    # and a positive + negative example (so a rule fix cannot silently disappear).
    def entry(file, key, vid):
        stack = list(load(file)[key])
        while stack:
            v = stack.pop()
            if v["id"] == vid:
                return v
            stack.extend(v.get("children", []))
    guarded = [entry("is_topics.yaml", "values", "ai_analytics_decision_support"),
               entry("is_topics.yaml", "values", "adoption_user_behavior"),
               entry("methods.yaml", "data_source", "government_records"),
               entry("methods.yaml", "data_source", "firm_records")]
    guarded += [f for f in registry["facets"] if f["id"] in ("manipulated_observed", "theory")]
    for v in guarded:
        if v is None:
            problems.append("a guarded entry is missing (renamed?)")
            continue
        ex = v.get("examples") or {}
        if not (v.get("question") and ex.get("positive") and ex.get("negative")):
            problems.append(f"{v['id']}: needs question + examples.positive + examples.negative")
    print(f"\n  guarded judgements with question + examples: {sum(1 for v in guarded if v)}")

    # The OpenAlex → OECD mapping must only reference defined OECD fields.
    disciplines = load("disciplines.yaml")
    oecd_ids = {v["id"] for v in disciplines["oecd_fields"]}
    for row in disciplines["openalex_fields"]:
        for ref in row["oecd"]:
            if ref not in oecd_ids:
                problems.append(f"disciplines.yaml: field {row['name']} maps to unknown {ref}")
    print(f"\n  openalex → OECD mapping: {len(disciplines['openalex_fields'])} fields")

    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print("\nOK")


if __name__ == "__main__":
    main()
