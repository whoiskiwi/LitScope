"""
litscope/cleaning.py — Clean titles and abstracts before indexing or labelling.

The abstract field from publishers often carries more than the abstract: a leading
"Abstract" label, glued keyword lists, acknowledgments, INFORMS History/Funding notes,
author bios, copyright lines. Some records hold no abstract at all, only a bio or a
section label such as "Research Spotlight". Labelling models would treat all of that as
evidence, so clean_abstract() strips it and says what kind of text is left.
"""

import re

# ── Titles ───────────────────────────────────────────────────────────────────────
# MISQ titles end with a footnote marker glued to the last word ("…Research1").
_TITLE_FOOTNOTE = re.compile(r"(?<=[A-Za-z?)\"”’])1$|\s*[*∗†]+$")


def clean_title(title: str) -> str:
    return _TITLE_FOOTNOTE.sub("", str(title).strip()).strip()


def normalize_title(title: str) -> str:
    """Lower-case alphanumerics only — the key for spotting duplicate records."""
    return re.sub(r"[^a-z0-9]+", " ", clean_title(title).lower()).strip()


# ── Abstracts ────────────────────────────────────────────────────────────────────
_END = r"(?<=[.!?”\")\]])"          # tails start right after a sentence end

# Section labels in front of the abstract, stripped repeatedly. "Abstract" is matched
# case-sensitively so that "Abstraction is…" survives while "ABSTRACTDigital…" is split.
_LABEL_PREFIXES = [
    re.compile(r"^\s*(?:ABSTRACT|Abstract|SUMMARY|Summary)(?![a-z])\s*[:.\-–—]?\s*"),
    re.compile(r"^\s*(?:Research Spotlights?|Abstract for Practice and Policy|"
               r"Practice[-\s]*(?:(?:and|or|/)[-\s]*Policy[-\s]*)?(?:(?:Oriented|Based)\s*)?Abstract|"
               r"\(practice and policy[- ]oriented abstract\)|Copyright\s*©[^.]{0,80}\.)\s*[:.\-–—]?\s*", re.I),
]

# A sentence that only a biography would contain.
_BIO_SENTENCE = re.compile(
    r"\b(?:is|was)\s(?:an?\s|the\s)?(?:[\w\-]+\s){0,4}?(?:professor|lecturer|"
    r"(?:doctoral|Ph\.?\s?D\.?)\s(?:student|candidate)|postdoc\w*|research (?:scientist|associate|fellow))\b"
    r"|received (?:his|her|their) (?:Ph\.?\s?D|doctorate)|research interests? (?:include|are|focus)", re.I)

# Each tail pattern cuts from its match to the end of the text.
_TAILS = [
    ("keywords",        re.compile(_END + r"\s*(?:KEY ?WORDS?|Key ?[Ww]ords(?: and [Pp]hrases)?)\s*:", re.S)),
    ("acknowledgments", re.compile(_END + r"\s*Acknowledge?ments\s*:?\s*(?=[A-Z])", re.S)),
    ("informs_notes",   re.compile(_END + r"\s*(?:History|Funding|Supplemental Material|"
                                   r"Data Ethics & Reproducibility Note)\s*:", re.S)),
    ("author_bio",      re.compile(_END + r"\s*(?=(?:[A-Z][\w.\-’']*\s){1,4}(?:is|was)\s(?:an?\s|the\s)?"
                                   r"(?:[\w\-]+\s){0,3}?(?:professor|lecturer|doctoral|Ph\.?D|"
                                   r"postdoc\w*|candidate|scientist)\b)", re.S)),
    ("copyright",       re.compile(r"\s*(?:Copyright\s*)?(?:©|\([cC]\))\s*(?:\d{4}|[A-Z]).{0,200}$", re.S)),
    # A reference-list entry glued on after the last sentence, with its footnote number:
    # "…adoption.88 Sun Yin, H.H.; Langenheldt, K.; … [Taylor & Francis Online], [Google Scholar]"
    ("reference",       re.compile(_END + r"\d{0,3}\s*(?=[A-Z][\w\-’']+(?: [A-Z][\w\-’']+)*, (?:[A-Z]\.)+[;,]"
                                   r".{0,500}?\[(?:Taylor & Francis Online|Google Scholar|Web of Science|CrossRef))", re.S)),
]

# Whole-field contents that are not an abstract.
_BIO_ONLY    = re.compile(r"^(?:[A-Z][\w.\-’']*\s){1,4}\((?:“|\")")      # "Sulin Ba (“ Title ”) is a professor…"
_NOT_ABSTRACT = re.compile(
    r"^(?:Funding\s*:|We wish to thank|The authors? (?:thank|acknowledge|gratefully)|"
    r"This work was downloaded from|The file attached to this record|Reference EPFL|"
    r"The About Our Authors section)", re.I)
# A bare citation ("…" European Journal of Information Systems, 5(4), p. 221) in a short field.
_CITATION = re.compile(r"(?:Journal|Quarterly|Systems|Research)\b[^.]{0,40}[:,]\s*(?:Vol\.?\s*)?\d+\s*"
                       r"(?:\(\d+\)|, No\.? ?\d+),?\s*pp?\.")
_MIN_ABSTRACT = 100     # shorter than this after cleaning = no real abstract left
_AFFILIATION  = re.compile(r"\b(?:University|College of|Department of|School of|Institute of)\b")


def _sentence_start(text: str, pos: int) -> int:
    """Where the sentence containing `pos` begins. "E." in "Diane E. Bailey" is not an end."""
    ends = list(re.finditer(r"(?<![A-Z])[.!?”\")]\s*(?=[A-Z])", text[:pos]))
    return ends[-1].end() if ends else 0

_NON_ENGLISH = re.compile(r"\b(?:les|des|une|dans|pour|avec|der|die|und|nicht|los|las|para|del)\b")


def clean_abstract(abstract) -> dict:
    """
    Returns {"text", "status", "removed"}:
      status   ok | truncated | not_abstract | non_english | missing
      text     the cleaned abstract, or None unless status is ok/truncated/non_english
      removed  names of the parts that were cut (e.g. ["label", "keywords", "author_bio"])
    """
    if abstract is None or (isinstance(abstract, float)) or not str(abstract).strip():
        return {"text": None, "status": "missing", "removed": []}

    text, removed = str(abstract).strip(), []

    if _BIO_ONLY.match(text) or _NOT_ABSTRACT.match(text):
        return {"text": None, "status": "not_abstract", "removed": ["whole_field"]}

    while True:
        before = text
        for prefix in _LABEL_PREFIXES:
            text = prefix.sub("", text, count=1)
        if text == before:
            break
        if "label" not in removed:
            removed.append("label")

    # JMIS/ISR records whose "abstract" is the authors' biographies, possibly after an
    # author list with affiliations; otherwise bios start mid-text and are cut there.
    bio = _BIO_SENTENCE.search(text)
    if bio and (bio.start() < 250 or _AFFILIATION.search(text[:300])):
        return {"text": None, "status": "not_abstract", "removed": removed + ["whole_field"]}
    if bio:
        text = text[:_sentence_start(text, bio.start())].rstrip()
        removed.append("author_bio")

    for name, pattern in _TAILS:
        m = pattern.search(text)
        if m and m.start() > 0:
            text = text[:m.start()].rstrip()
            removed.append(name)

    # A label or keyword list with no sentence in it ("academic paper reviews,
    # Information Systems, Theory"), or a fragment left after cutting, is not an abstract.
    if (len(text) < _MIN_ABSTRACT or (len(text) < 150 and not re.search(r"[.!?]", text))
            or (len(text) < 250 and _CITATION.search(text))):
        return {"text": None, "status": "not_abstract", "removed": removed + ["whole_field"]}

    status = "ok"
    if re.search(r"(?:\.\.\.|…)$", text):
        text, status = re.sub(r"\s*(?:\.\.\.|…)$", "", text), "truncated"
    hits = len(_NON_ENGLISH.findall(text))
    if hits >= 4 or (hits >= 2 and len(text) < 400):
        status = "non_english"
    return {"text": text, "status": status, "removed": removed}


# ── Record type ──────────────────────────────────────────────────────────────────
_FRONT_MATTER = re.compile(
    r"^(?:acknowledge?ments? (?:to|of) (?:the )?reviewers|reviewers\b|call for papers|erratum|"
    r"corrigendum|correction to|retraction|table of contents|contents\b|index\b|masthead|"
    r"in memoriam|obituary|list of reviewers|thanks to (?:our |the )?reviewers)", re.I)
_EDITORIAL = re.compile(
    r"^(?:editorial|editor[’'`s]* comments?|from the editor|guest editors?[’'`s]* introduction|"
    r"introduction to (?:the )?special|special (?:issue|section)\b|preface|foreword|editor[’'`s]* introduction)",
    re.I)


def work_type(title: str) -> str:
    """front_matter (reviewer lists, errata…: never labelled), editorial, or article."""
    t = clean_title(title)
    if _FRONT_MATTER.match(t):
        return "front_matter"
    if _EDITORIAL.match(t):
        return "editorial"
    return "article"
