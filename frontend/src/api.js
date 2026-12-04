/**
 * api.js — All backend requests are centralized here; components never construct URLs directly
 */

const BASE = import.meta.env.VITE_API_URL || ''

async function request(path, options = {}) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, options)
  } catch (e) {
    if (e.name === 'AbortError') throw e
    // Network failure: server unreachable, or still booting after sleeping.
    throw new Error("Can't reach the LitScope server. It may be starting up — please try again in a moment.")
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `The server returned an error (HTTP ${res.status}).`)
  }
  return res.json()
}

// ── Stats ──────────────────────────────────────────────────────────────────
export function fetchStats() {
  return request('/api/stats')
}

// ── Search ─────────────────────────────────────────────────────────────────
// labels: ["method.design:survey_study", ...]; with labels the query may be empty
// (papers with those labels are then listed newest first).
export function searchPapers({
  query = '', topK = 20, offset = 0, labels = [],
  yearMin = null, yearMax = null, journals = [], signal,
} = {}) {
  const params = new URLSearchParams()
  if (query)            params.set('q', query)
  params.set('top_k',  topK)
  params.set('offset', offset)
  if (labels.length)    params.set('labels', labels.join(','))
  if (yearMin != null)  params.set('year_min', yearMin)
  if (yearMax != null)  params.set('year_max', yearMax)
  if (journals.length)  params.set('journals', journals.join(','))
  return request(`/api/search?${params}`, { signal })
}

// ── AI label filters ───────────────────────────────────────────────────────
// Every label with how many papers picking it would leave, under the other filters.
export function fetchLabelFacets({ labels = [], yearMin = null, yearMax = null, journals = [], signal } = {}) {
  const params = new URLSearchParams()
  if (labels.length)    params.set('labels', labels.join(','))
  if (yearMin != null)  params.set('year_min', yearMin)
  if (yearMax != null)  params.set('year_max', yearMax)
  if (journals.length)  params.set('journals', journals.join(','))
  return request(`/api/labels/facets?${params}`, { signal })
}
