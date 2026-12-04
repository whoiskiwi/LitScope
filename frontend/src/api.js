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
export function searchPapers({
  query, topK = 20, offset = 0, onlyBehavioral = false,
  yearMin = null, yearMax = null, journals = [], signal,
} = {}) {
  const params = new URLSearchParams()
  params.set('q',      query)
  params.set('top_k',  topK)
  params.set('offset', offset)
  if (onlyBehavioral)   params.set('only_behavioral', 'true')
  if (yearMin != null)  params.set('year_min', yearMin)
  if (yearMax != null)  params.set('year_max', yearMax)
  if (journals.length)  params.set('journals', journals.join(','))
  return request(`/api/search?${params}`, { signal })
}

// ── AI-labelled papers ─────────────────────────────────────────────────────
// filters: ["method.design:survey_study", "is_topic:platforms_ecommerce", ...]
export function fetchLabeled({ filters = [], offset = 0, limit = 20, signal } = {}) {
  const params = new URLSearchParams()
  if (filters.length) params.set('f', filters.join(','))
  params.set('offset', offset)
  params.set('limit',  limit)
  return request(`/api/labels?${params}`, { signal })
}
