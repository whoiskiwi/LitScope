/**
 * journals.js — The journals in the corpus (AIS Senior Scholars' Basket of 8).
 *
 * `short` must match the backend's journal short names (backend/litscope/config.py
 * JOURNAL_SHORTS); it is the value sent in the search API's `journals` filter.
 */

export const JOURNALS = [
  { short: 'MISQ', name: 'MIS Quarterly' },
  { short: 'ISR',  name: 'Information Systems Research' },
  { short: 'JMIS', name: 'Journal of Management Information Systems' },
  { short: 'EJIS', name: 'European Journal of Information Systems' },
  { short: 'ISJ',  name: 'Information Systems Journal' },
  { short: 'JAIS', name: 'Journal of the Association for Information Systems' },
  { short: 'JIT',  name: 'Journal of Information Technology' },
  { short: 'JSIS', name: 'Journal of Strategic Information Systems' },
]

export const FIRST_YEAR = 1978
export const LAST_YEAR  = new Date().getFullYear()

// Journals whose papers have is_behavioral labels. The other five were added later and
// are not classified yet (backend/scripts/classify_missing.py) — update this list after
// running it, so the "Behavioral only" filter's note stays accurate.
export const BEHAVIORAL_LABELED = ['MISQ', 'ISR', 'JMIS']
