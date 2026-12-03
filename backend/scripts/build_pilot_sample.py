"""
scripts/build_pilot_sample.py — Pick the papers for the multi-model labelling pilot.

The pilot tests whether models recognise every category in the codebook, so the
sample is built for coverage, not drawn at random:

  random       50  ordinary papers — do models over-label?
  trap_user    15  mention users/consumers but were judged non-behavioral — rule R7a
  trap_ai      15  mention AI / machine learning in passing only — rule R7b
  non_research 10  editorials and special-issue introductions — mostly commentary labels
  category     ~   added until every model-assigned category has at least
                   TARGET likely members in the sample

Nothing is labelled here and no API is called. "Likely member" is only a candidate pool;
the models decide the actual labels:
  - categories with a wording pattern below (methods, data, level, evidence, domain and
    a few research focuses): papers whose title/abstract matches it. Embeddings are no
    good here — "a study that uses a lab experiment" retrieves papers ABOUT experiments.
  - the rest (IS topics, traditions, most focuses): the MEMBER_RANK papers closest to the
    category's description in the existing gte-small embedding space.

Writes data/eval/pilot_sample.csv and data/eval/pilot_coverage.csv.

Run scripts/clean_corpus.py first; the sample only uses rows it marks label_ready.

Usage (from backend/): HF_HUB_OFFLINE=1 python scripts/build_pilot_sample.py
"""

import os
import re
import sys

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from litscope.config import SEARCH_MODEL

BACKEND     = os.path.join(os.path.dirname(__file__), "..")
TAXONOMY    = os.path.join(BACKEND, "taxonomy")
CSV         = os.path.join(BACKEND, "data", "papers_classified.csv")
CLEAN_CSV   = os.path.join(BACKEND, "data", "papers_clean.csv")
EMBEDDINGS  = os.path.join(BACKEND, "data", "papers_embeddings.npy")
OUT_SAMPLE  = os.path.join(BACKEND, "data", "eval", "pilot_sample.csv")
OUT_COVER   = os.path.join(BACKEND, "data", "eval", "pilot_coverage.csv")

TARGET      = 5      # likely members wanted per category
MEMBER_RANK = 150    # a paper is a likely member of a category if it ranks in its top 150
SEED        = 0

# How each list's labels are phrased as a search query (the codebook names alone are
# too terse for "Healthcare" or "Survey Study" to retrieve the right papers).
QUERY_TEMPLATE = {
    "is_topics.yaml:values":                   "{text}",
    "is_topics.yaml:application_domains":      "Information systems in {text}",
    "research_traditions.yaml:values":         "{text}",
    "research_focus.yaml:values":              "{text}",
    "methods.yaml:design":                     "A study that uses a {text}",
    "methods.yaml:data_source":                "Evidence collected from {text}",
    "methods.yaml:analysis":                   "Data analyzed with {text}",
    "levels_and_evidence.yaml:level_of_analysis": "Unit of analysis: {text}",
    "levels_and_evidence.yaml:evidence_type":  "Evidence consists of {text}",
}


# Wording that signals a category in an abstract (case-insensitive). Recall over
# precision: the models make the final call, this only has to surface candidates.
_INTERVIEW  = r"\binterview(?:s|ed|ing)?\b|focus groups?"
_LAB_EXP    = (r"\b(?:laboratory|lab|online|controlled|vignette|scenario-based|randomi[sz]ed) experiments?\b"
               r"|between-subjects|within-subjects|mechanical turk|\bmturk\b|\bprolific\b")
_SURVEY     = r"\bquestionnaires?\b|\bsurvey(?:ed)?\b.{0,60}\b(?:respondents|participants|managers|employees|users|firms|data|sample)\b|\brespondents\b"
_TRACE      = r"\b(?:log|logs|log data|clickstreams?|click-stream|usage data|transaction(?:al)? data|browsing data|digital traces?)\b"
_UGC        = r"online reviews?|user-generated|social media (?:posts|data)|\btweets?\b|twitter|forum posts|reddit|weibo|product reviews"
_FINANCIAL  = r"stock (?:price|market|returns)|abnormal returns|event study|compustat|\bcrsp\b|financial (?:data|statements)|\b10-k\b|tobin'?s q"
_SIMULATION = r"\bsimulat(?:ion|ions|ed|e)\b|agent-based|monte carlo"
_FORMAL     = r"\bwe (?:prove|derive)\b|\btheorems?\b|closed-form|\bequilibri(?:um|a)\b|game[- ]theor|analytical (?:model|results)"
_PERFORMANCE = r"outperform|\baccuracy\b|precision and recall|\bF1\b|\bAUC\b|baseline (?:methods|models)|computational (?:efficiency|experiments)"

PATTERNS = {
    # methods — design
    "lab_experiment":          _LAB_EXP,
    "field_experiment":        r"field experiments?|\bA/B tests?|randomi[sz]ed (?:field|controlled) trials?|\bRCT\b",
    "natural_experiment":      r"natural experiment|quasi-experiment|exogenous (?:shock|variation|change)|difference-in-differences|regression discontinuity",
    "survey_study":            _SURVEY,
    "observational_archival":  r"panel data|archival data|secondary data|longitudinal data|transaction(?:al)? data|econometric|firm-level data",
    "case_study":              r"case stud(?:y|ies)|single case|multiple-case|in-depth case",
    "qualitative_field_study": _INTERVIEW + r"|ethnograph|fieldwork|participant observation|grounded theory",
    "action_research":         r"action research",
    "design_build_evaluate":   r"design science|design research|we (?:propose|develop|design|present) (?:a|an) (?:novel |new )?(?:method|approach|system|algorithm|artifact|tool|technique|prototype|framework)",
    "analytical_model":        _FORMAL + r"|stylized model|we model|optimal (?:pricing|policy|strategy|contract)",
    "simulation":              _SIMULATION,
    "literature_review":       r"literature review|review of (?:the )?literature|meta-analy|systematic review|\bwe review\b",
    "conceptual":              r"\b(?:conceptual|theoretical) (?:paper|framework|essay|analysis|development)|we (?:theorize|conceptualize)|this essay|theory development",
    "commentary":              r"\b(?:commentary|editorial|opinion|viewpoint|debate)\b",
    # methods — data source
    "questionnaire":           _SURVEY,
    "experimental_measures":   _LAB_EXP + r"|field experiments?",
    "interviews":              _INTERVIEW,
    "observation":             r"participant observation|field notes|ethnograph|observ(?:ed|ing|ation of) (?:meetings|work|practices|teams)",
    "digital_trace":           _TRACE,
    "user_generated_content":  _UGC,
    "financial_market_data":   _FINANCIAL,
    "documents_text":          r"\bdocuments\b|text corpus|corpora|press releases|patent data|annual reports|meeting minutes",
    "government_records":      r"administrative (?:data|records)|government (?:data|records)|\bcensus\b|public records|registry data|claims data",
    "firm_records":            r"(?:transaction|sales|purchase|order|customer|CRM|ERP) (?:data|records)|point-of-sale",
    "secondary_survey":        r"(?:secondary|existing|national(?:ly representative)?|household|panel) survey|current population survey|world values survey|survey conducted by",
    "sensor_device":           r"\bsensors?\b|wearable|eye[- ]track|\bEEG\b|\bfMRI\b|physiological|\bGPS\b|smartphone data|\bRFID\b|heart rate|skin conductance",
    "benchmark_dataset":       r"benchmark (?:data ?sets?|datasets?)|publicly available data ?sets?|standard data ?sets?|\bUCI\b",
    "simulated_data":          r"simulated data|synthetic data|simulation (?:study|experiments?)|monte carlo",
    # methods — analysis
    "sem_pls":                 r"structural equation|\bSEM\b|\bPLS\b|partial least squares|LISREL|confirmatory factor",
    "regression":              r"\bregressions?\b|econometric|panel data|fixed[- ]effects?|\blogit\b|\bprobit\b|hierarchical linear|multilevel model",
    "causal_identification":   r"difference-in-differences|instrumental variables?|regression discontinuity|propensity score|synthetic control|natural experiment|endogeneity|causal (?:effect|impact|identification)",
    "experimental_stats":      r"\bANOVA\b|\bMANOVA\b|\bANCOVA\b|t-tests?|between-subjects|within-subjects",
    "qualitative_coding":      r"grounded theory|thematic analysis|coding scheme|qualitative (?:data )?analysis|interpretive",
    "content_analysis":        r"content analysis",
    "machine_learning":        r"machine learning|deep learning|neural networks?|random forests?|support vector|gradient boosting|supervised learning|predictive model",
    "text_mining_nlp":         r"text mining|text analytics|natural language processing|\bNLP\b|topic model|\bLDA\b|sentiment analysis|word embeddings?|large language models?|\bLLMs?\b",
    "network_analysis":        r"network analysis|centrality|network structure|social networks? (?:data|analysis)",
    "optimization_derivation": r"optimi[sz]ation|we derive|closed-form|integer program|linear program|NP-hard|heuristic algorithm",
    "agent_based_simulation":  r"agent-based|monte carlo|simulation model|computational experiments?",
    "meta_analytic":           r"meta-analy",
    "bibliometric":            r"bibliometric|citation analysis|co-citation|scientometric",
    # level of analysis
    "individual":              r"\b(?:individuals?|users?|employees?|consumers?|participants|managers?|physicians|students|respondents)\b",
    "group_team":              r"\b(?:teams?|groups?|dyads?|dyadic|workgroups?)\b",
    "organization":            r"\b(?:firms?|organi[sz]ations?|compan(?:y|ies)|enterprises?)\b",
    "inter_organizational":    r"inter-?organi[sz]ational|supply chains?|alliances?|outsourcing|\bB2B\b|vendor|ecosystems?",
    "industry_market":         r"\b(?:industry|industries|markets?|platforms?|marketplaces?)\b",
    "society_country":         r"\b(?:countries|country-level|nations?|societ(?:y|al)|cross-country|citizens|public policy)\b",
    "artifact_system":         r"\balgorithms?\b|system design|\bartifacts?\b|prototype",
    "text_content":            _UGC + r"|content analysis|text mining|\bdocuments\b",
    # evidence type
    "self_reported":           _SURVEY + r"|self-report|perceived|intentions?",
    "observed_records":        _TRACE + r"|actual (?:usage|use|behavior|purchases)|purchase data",
    "experimental_measurement": _LAB_EXP + r"|field experiments?",
    "financial_archival":      _FINANCIAL + r"|archival data|panel data",
    "text_evidence":           _UGC + r"|content analysis|text mining|\bdocuments\b",
    "interview_accounts":      _INTERVIEW,
    "performance_benchmark":   _PERFORMANCE,
    "simulation_output":       _SIMULATION,
    "formal_proof":            _FORMAL,
    "historical_sources":      r"histor(?:y|ical) (?:analysis|account|sources|data|archives?)|archival sources|historiograph",
    # research focus — the ones embeddings cannot find by topic alone
    "technical_performance":   _PERFORMANCE + r"|latency|scalab|robustness",
    "health_biological_effects": r"health outcomes?|mortality|well-being|wellbeing|physiological|\bneuro|\bfMRI\b|\bEEG\b|\bbrain\b|anxiety|depression|mental health|technostress|burnout",
    "natural_mechanisms_materials": r"\bmaterials? (?:science|properties)|chemical|physical process|biolog",
    "environment_resources":   r"sustainab|environmental|green (?:IS|IT)|carbon|emissions|climate|ecolog|energy (?:consumption|efficiency)",
    "formal_theory_proof":     _FORMAL,
    "ethics_fairness":         r"\bethic|fairness|\bbias(?:es|ed)?\b|discriminat|inequalit|digital divide",
    "social_cultural_historical": r"\bcultur(?:e|al)\b|histor(?:y|ical)|discourse|narratives?|interpretive",
    # application domain
    "healthcare":              r"\b(?:health ?care|health|hospitals?|patients?|physicians?|clinical|medical|nurses?|telemedicine)\b",
    "finance":                 r"\b(?:bank(?:s|ing)?|financial (?:services|institutions)|fintech|loans?|lending|insurance|investors?|crowdfunding)\b",
    "education":               r"\b(?:education(?:al)?|students?|universit(?:y|ies)|schools?|MOOCs?|e-learning|classrooms?|teachers?)\b",
    "government":              r"\b(?:government|e-government|public sector|public administration|citizens?|municipal)\b",
    "retail":                  r"\b(?:retail(?:ers?|ing)?|e-commerce|online (?:shopping|stores?)|shoppers?|merchants?)\b",
    "manufacturing":           r"\b(?:manufactur\w*|factor(?:y|ies)|production lines?|industrial)\b",
}


def load_yaml(name):
    with open(os.path.join(TAXONOMY, name), encoding="utf-8") as f:
        return yaml.safe_load(f)


def categories():
    """Yield (facet, value_id, query) for every model-assigned category, level 2 included."""
    registry = load_yaml("facets.yaml")
    for facet in registry["facets"]:
        if facet["assigned_by"] != "model" or not facet.get("file"):
            continue
        data = load_yaml(facet["file"])
        for key in facet["lists"]:
            template = QUERY_TEMPLATE[f"{facet['file']}:{key}"]
            stack = list(data[key])
            while stack:
                v = stack.pop(0)
                stack.extend(v.get("children", []))
                parts = [v["name"], v.get("question"), v.get("note"), v.get("example")]
                parts += v.get("tags", []) + v.get("include", [])
                if isinstance(v.get("examples"), dict):
                    parts.append(v["examples"].get("positive"))
                text = ". ".join(str(p) for p in parts if p)
                yield facet["id"], v["id"], template.format(text=text)


def main():
    df    = pd.read_csv(CSV)                 # legacy labels
    clean = pd.read_csv(CLEAN_CSV)           # cleaned text, same rows (scripts/clean_corpus.py)
    emb   = np.load(EMBEDDINGS)
    assert len(df) == len(clean) == len(emb), "CSV, cleaned CSV and embeddings are not row-aligned"

    title    = clean["title"].fillna("").astype(str)
    abstract = clean["abstract"].fillna("").astype(str)
    journal  = clean["journal"].astype(str)

    # Only rows the labelling pipeline would label: no duplicate copies, no front matter,
    # a real English abstract. Editorials are kept apart as their own group.
    ready        = clean["label_ready"].eq(1).to_numpy()
    non_research = ready & clean["work_type"].eq("editorial").to_numpy()
    eligible     = ready & clean["work_type"].eq("article").to_numpy()

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(SEARCH_MODEL)
    cats  = list(categories())
    qvecs = model.encode([q for _, _, q in cats], normalize_embeddings=True)
    sims  = emb @ qvecs.T                                  # (papers, categories)

    rng  = np.random.default_rng(SEED)
    text = title + ". " + abstract
    ranked, members, source = [], [], []                   # per category
    for j, (_, value, _) in enumerate(cats):
        if value in PATTERNS:
            hit  = text.str.contains(PATTERNS[value], case=False, regex=True).to_numpy()
            rows = rng.permutation(np.flatnonzero(hit & eligible))   # any match, in random order
            ranked.append(rows); members.append(set(rows)); source.append("pattern")
        else:
            order = np.argsort(-sims[:, j])
            rows  = order[eligible[order]]
            ranked.append(rows); members.append(set(rows[:MEMBER_RANK])); source.append("embedding")

    picked = {}                                            # row -> (group, picked_for)

    def add(rows, group, n, picked_for=""):
        for r in rows:
            if n == 0:
                break
            if r not in picked:
                picked[r] = (group, picked_for)
                n -= 1

    # Fixed groups first, so category picks only fill what they do not already cover.
    add(rng.permutation(np.flatnonzero(non_research)), "non_research", 10)

    behavioral = df["is_behavioral"].astype(str).str.lower()
    user_words = abstract.str.contains(r"\b(?:users?|consumers?|customers?)\b", case=False, regex=True)
    pool = np.flatnonzero(eligible & user_words.to_numpy() & (behavioral == "false").to_numpy())
    add(rng.permutation(pool), "trap_user", 15)

    # Mentions AI exactly once, nothing AI-like in the title, and far from the AI topic.
    ai_once  = abstract.str.count(r"\b(?:AI|[Aa]rtificial [Ii]ntelligence|[Mm]achine [Ll]earning)\b") == 1
    ai_title = title.str.contains(
        r"\bAI\b|artificial|intelligen|learning|algorithm|\bbots?\b|chatbot|agent|neural|automat|"
        r"recommend|predict|analytics|data mining|expert system|knowledge-based|decision support|robot|"
        r"transformer|detect|classif",
        case=False, regex=True)
    ai_col   = next(j for j, (f, v, _) in enumerate(cats) if v == "ai_analytics_decision_support")
    pool = np.flatnonzero(eligible & ai_once.to_numpy() & ~ai_title.to_numpy())
    pool = pool[sims[pool, ai_col] < np.quantile(sims[pool, ai_col], 0.25)]
    add(rng.permutation(pool), "trap_ai", 15)

    add(rng.permutation(np.flatnonzero(eligible)), "random", 50)

    # Then, rarest category first, add candidates until TARGET likely members are in.
    for j in sorted(range(len(cats)), key=lambda j: len(members[j])):
        facet, value, _ = cats[j]
        have = sum(1 for r in picked if r in members[j])
        add(ranked[j], "category", max(0, TARGET - have), f"{facet}:{value}")

    rows = sorted(picked)
    sample = pd.DataFrame({
        "row":        rows,
        "group":      [picked[r][0] for r in rows],
        "picked_for": [picked[r][1] for r in rows],
        "journal":    journal.iloc[rows].to_numpy(),
        "year":       df["year"].iloc[rows].to_numpy(),
        "doi":        df["doi"].iloc[rows].to_numpy(),
        "title":      title.iloc[rows].to_numpy(),
    })
    sample.to_csv(OUT_SAMPLE, index=False)

    in_sample = set(rows)
    cover = pd.DataFrame([{
        "facet":            facet,
        "value":            value,
        "found_by":         source[j],
        "corpus_candidates": len(members[j]) if source[j] == "pattern" else None,
        "likely_in_sample": sum(1 for r in members[j] if r in in_sample),
        "example_title":    title.iloc[next((r for r in ranked[j] if r in in_sample), ranked[j][0])]
                            if len(ranked[j]) else None,
    } for j, (facet, value, _) in enumerate(cats)])
    cover.to_csv(OUT_COVER, index=False)

    print(f"{len(sample)} papers: " + ", ".join(f"{g} {n}" for g, n in sample["group"].value_counts().items()))
    short = cover[cover["likely_in_sample"] < TARGET]
    print(f"{len(cats)} categories; {len(cats) - len(short)} have >= {TARGET} likely members in the sample")
    for _, c in short.iterrows():
        print(f"  only {c.likely_in_sample}: {c.facet}:{c.value} (corpus candidates: {c.corpus_candidates})")
    print(f"\nwrote {os.path.relpath(OUT_SAMPLE, BACKEND)} and {os.path.relpath(OUT_COVER, BACKEND)}")


if __name__ == "__main__":
    main()
