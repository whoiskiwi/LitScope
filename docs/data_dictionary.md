# LitScope data dictionary (v2, cross-disciplinary)

Draft 0.1 — 2026-12-02. Storage: one SQLite file built locally (`backend/data/litscope.db`).
The website serves a read-only snapshot exported from it. Labels reference the codebook in
`backend/taxonomy/` by facet id + concept id + codebook version.

The plan's five record groups map to tables as follows; the supporting tables make
fetching resumable and labels auditable.

| Group | Tables |
|---|---|
| Canonical works | `works`, `work_ids`, `works_fts` |
| Raw per-source records | `source_records`, `sources`, `fetch_state` |
| Versions & corrections | `relations` |
| Controlled vocabulary | `concepts` (loaded from `taxonomy/*.yaml`) |
| Per-paper labels & evidence | `labels`, `label_runs` |

Conventions: ids are TEXT; timestamps are ISO-8601 UTC; unknown values are NULL (never
empty strings); JSON columns hold arrays/objects as text.

---

## works — one row per scholarly work as readers see it

| Column | Type | Notes |
|---|---|---|
| work_id | TEXT PK | Internal id, stable across rebuilds (OpenAlex W-id when the work came from OpenAlex) |
| title | TEXT | Original title |
| abstract | TEXT NULL | NULL when no source provides one — the work is still indexed by title |
| abstract_source | TEXT NULL | Which source the abstract came from (`openalex`, `crossref`, …) |
| year | INTEGER NULL | Publication year |
| publication_date | TEXT NULL | Most precise date known |
| venue_id | TEXT NULL | OpenAlex source id (journal / conference) |
| venue_name | TEXT NULL | |
| work_type | TEXT | `article`, `review`, `conference-paper`, `preprint`, `working-paper`, `editorial`, `erratum`, `book-chapter`, … |
| language | TEXT NULL | ISO code; v1 indexes English only |
| authors_json | TEXT | Ordered `[{name, orcid, institutions:[…]}]` — original order preserved |
| landing_url | TEXT NULL | Publisher page |
| oa_status | TEXT NULL | `gold`, `green`, `hybrid`, `bronze`, `closed`, NULL = unknown |
| oa_url | TEXT NULL | Best open full-text location |
| is_retracted | INTEGER NULL | 1/0/NULL (unknown); see `relations` for the notice |
| cited_by_count | INTEGER NULL | From OpenAlex; for display/sorting, not ranking quality |
| openalex_topics_json | TEXT NULL | `[{id, name, score, subfield, field, domain}]`, primary first — feeds the discipline/topic facets |
| content_hash | TEXT | Hash of title + abstract; labels are reused while it is unchanged |
| created_at / updated_at | TEXT | |

## work_ids — every identifier a work is known by (drives deduplication)

| Column | Type | Notes |
|---|---|---|
| work_id | TEXT FK | |
| scheme | TEXT | `doi`, `openalex`, `pmid`, `pmcid`, `arxiv`, `mag`, `repec`, … |
| value | TEXT | Normalised (DOI lower-case, no `https://doi.org/`) |
| | | UNIQUE(scheme, value) — the same DOI can never belong to two works |

## works_fts — keyword index (SQLite FTS5)

Virtual table over `title`, `abstract`, `authors`, `venue_name`, English Porter stemming,
BM25 ranking. Rebuilt from `works`. Semantic vectors live beside it in the snapshot
(`embeddings.npy`, row-aligned with an exported `work_id` list).

## sources — one row per data source (the plan's source register)

| Column | Notes |
|---|---|
| source | `openalex`, `crossref`, `unpaywall`, `repec`, … |
| coverage | Disciplines / languages / document types it covers |
| auth_quota | Key needed? Daily budget? |
| may_store / may_display | What may be stored locally and shown publicly (bibliographic, abstract, full text) |
| update_mechanism | API cursor, `from_updated_date`, OAI-PMH, snapshot |
| status | `connected`, `link-out`, `awaiting-permission`, `unavailable` |
| last_success_at | Drives the public coverage page |

## source_records — raw record as each source returned it

| Column | Type | Notes |
|---|---|---|
| source | TEXT | |
| source_record_id | TEXT | The source's native id (W-id, DOI for Crossref, PMID, …) |
| work_id | TEXT FK | Which canonical work it was merged into |
| fetched_at | TEXT | |
| raw_json | BLOB | Compressed original payload, so fields can be re-derived later |
| | | UNIQUE(source, source_record_id) — re-fetching updates in place (idempotent) |

## fetch_state — resumable, incremental fetching

| Column | Notes |
|---|---|
| source, scope | e.g. (`openalex`, `journal:S33323087`) |
| cursor | Pagination cursor of an unfinished run |
| high_watermark | Latest `updated_date` seen; next run re-fetches from slightly before it (overlap window) |
| last_run_at, status, error | |

## relations — versions, corrections, duplicates

| Column | Notes |
|---|---|
| from_work_id, to_work_id | |
| relation | `preprint_of`, `version_of`, `correction_of`, `retraction_of`, `translation_of`, `duplicate_of` |
| evidence | `same_doi`, `crossref_update`, `title_author_year_match`, … |
| status | `auto` (certain: same identifier), `needs_review` (title-similar only), `confirmed`, `rejected` |

Merging rule: works are merged automatically only on a shared normalised identifier.
Title + author + year + venue similarity creates a `needs_review` candidate instead.
Generic titles ("Editorial", "Introduction to the Special Issue") never auto-merge.

## concepts — the controlled vocabulary

| Column | Notes |
|---|---|
| facet | Facet id from `taxonomy/facets.yaml` |
| concept_id | Label id (e.g. `observed_behavior`) |
| parent_id | Level-1 parent for level-2 values |
| name, definition | From the YAML |
| codebook_version | |

## labels — the accepted label for each (work, facet, value)

| Column | Type | Notes |
|---|---|---|
| work_id | TEXT FK | |
| facet | TEXT | |
| value | TEXT | `concept_id` for controlled facets; normalised text for extracted ones (subject, theory, …) |
| role | TEXT NULL | `primary` / `related` for primary-plus-related facets |
| evidence_text | TEXT NULL | Sentence copied verbatim from title/abstract; required for model labels |
| assigned_by | TEXT | `openalex`, `metadata`, `model_consensus`, `model_adjudicated`, `legacy`, `rule` |
| agreement | TEXT NULL | e.g. `3/3`, `2/3` — how many independent models chose it |
| codebook_version | TEXT | |
| content_hash | TEXT | Of the text the label was based on |
| | | A facet with no decidable value gets one row with value `pending` |

## label_runs — every model's raw answer (audit trail, agreement statistics)

| Column | Notes |
|---|---|
| work_id, model, codebook_version, prompt_hash | |
| output_json | The model's full JSON answer, including its evidence sentences |
| created_at, cost_usd | |

The legacy `is_behavioral` label is migrated into `labels` as facet `research_tradition`,
value `behavioral`, `assigned_by = legacy`, kept alongside (not replacing) new labels.
