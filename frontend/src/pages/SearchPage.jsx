import { useEffect, useRef, useState } from 'react'
import { searchPapers }    from '../api'
import PaperDetail         from '../components/PaperDetail'
import ResearchAngles      from '../components/ResearchAngles'
import BehavioralBadge     from '../components/BehavioralBadge'
import { useLocation, navigate } from '../router'
import { JOURNALS, FIRST_YEAR, LAST_YEAR, BEHAVIORAL_LABELED } from '../data/journals'

const PAGE_SIZE   = 20
const MAX_RESULTS = 100    // the backend's cap on offset + top_k (searcher.MAX_RESULTS)
const SLOW_MS     = 3000   // after this long, explain that the server may be waking up

const YEARS = Array.from({ length: LAST_YEAR - FIRST_YEAR + 1 }, (_, i) => LAST_YEAR - i)
const VALID_JOURNALS = new Set(JOURNALS.map(j => j.short))

// ── URL ⇄ search state ─────────────────────────────────────────────────────
// /search?q=…&from=2010&to=2024&j=MISQ,EJIS&beh=1

function parseSearch(search) {
  const p    = new URLSearchParams(search)
  const year = key => {
    const v = parseInt(p.get(key), 10)
    return Number.isFinite(v) ? v : null
  }
  return {
    q:              (p.get('q') || '').trim(),
    yearMin:        year('from'),
    yearMax:        year('to'),
    journals:       (p.get('j') || '').split(',').filter(j => VALID_JOURNALS.has(j)),
    onlyBehavioral: p.get('beh') === '1',
  }
}

function toUrl({ q, yearMin, yearMax, journals, onlyBehavioral }) {
  const p = new URLSearchParams()
  if (q)               p.set('q', q)
  if (yearMin != null) p.set('from', yearMin)
  if (yearMax != null) p.set('to', yearMax)
  if (journals.length) p.set('j', journals.join(','))
  if (onlyBehavioral)  p.set('beh', '1')
  const qs = p.toString().replace(/%2C/g, ',')   // keep "j=MISQ,EJIS" readable
  return qs ? `/search?${qs}` : '/search'
}

function apiFilters(s) {
  return { yearMin: s.yearMin, yearMax: s.yearMax, journals: s.journals, onlyBehavioral: s.onlyBehavioral }
}

// ── Result card ────────────────────────────────────────────────────────────

function shortAuthors(authors) {
  if (!authors) return null
  const names = authors.split(',').map(a => a.trim()).filter(Boolean)
  return names.length > 3 ? `${names.slice(0, 3).join(', ')} et al.` : names.join(', ')
}

function TheoryTag({ theory }) {
  return (
    <span style={{
      display: 'inline-block',
      background: '#e8f4f8',
      color: '#1a6a8a',
      borderRadius: 4,
      padding: '2px 8px',
      fontSize: 12,
      marginRight: 4,
      marginTop: 4,
    }}>
      {theory}
    </span>
  )
}

function ResultCard({ paper, rank, onSelect }) {
  const theories = paper.theories_used
    ? paper.theories_used.split(',').map(t => t.trim()).filter(Boolean)
    : []
  const authors = shortAuthors(paper.authors)

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => onSelect(paper)}
      onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(paper) } }}
      style={{
        background: '#fff',
        border: '1px solid #e0e0e0',
        borderRadius: 8,
        padding: '18px 22px',
        marginBottom: 14,
        cursor: 'pointer',
        transition: 'box-shadow 0.15s',
      }}
      onMouseEnter={e => e.currentTarget.style.boxShadow = '0 2px 12px rgba(0,0,0,0.1)'}
      onMouseLeave={e => e.currentTarget.style.boxShadow = 'none'}
    >
      {/* Title row */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
        <h4 style={{ margin: 0, fontSize: 15, lineHeight: 1.4, flex: 1 }}>
          <span style={{ color: '#aaa', fontWeight: 400, marginRight: 6 }}>{rank}.</span>
          {paper.title}
        </h4>
        <BehavioralBadge value={paper.is_behavioral} />
      </div>

      {/* Meta row */}
      <div style={{ marginTop: 6, fontSize: 13, color: '#666', display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        {authors && <span>{authors}</span>}
        <span><strong style={{ color: '#3d4449' }}>{paper.journal}</strong> · {paper.year}</span>
        <span style={{ color: '#999' }}>similarity {paper.similarity.toFixed(3)}</span>
      </div>

      {/* Theory tags */}
      {theories.length > 0 && (
        <div style={{ marginTop: 8 }}>
          {theories.map(t => <TheoryTag key={t} theory={t} />)}
        </div>
      )}

      {/* Abstract preview */}
      <p style={{ marginTop: 10, marginBottom: 0, fontSize: 13, color: '#555', lineHeight: 1.6 }}>
        {paper.abstract ? paper.abstract.slice(0, 220) + (paper.abstract.length > 220 ? '…' : '') : ''}
      </p>
    </div>
  )
}

// ── Filters ────────────────────────────────────────────────────────────────

function Filters({ state, onChange }) {
  const { yearMin, yearMax, journals, onlyBehavioral } = state
  const selectStyle = { width: 'auto', minWidth: 110, height: '2.4em', fontSize: 13, display: 'inline-block' }

  function toggleJournal(short) {
    const next = journals.includes(short) ? journals.filter(j => j !== short) : [...journals, short]
    // Keep the canonical order so equivalent selections give identical URLs.
    onChange({ journals: JOURNALS.map(j => j.short).filter(j => next.includes(j)) })
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginBottom: 24, fontSize: 13 }}>
      {/* Journals */}
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
        <span style={{ fontWeight: 600, color: '#3d4449', marginRight: 6, minWidth: 60 }}>Journals</span>
        <button
          className={`btn-plain chip${journals.length === 0 ? ' active' : ''}`}
          aria-pressed={journals.length === 0}
          onClick={() => onChange({ journals: [] })}
        >
          All
        </button>
        {JOURNALS.map(j => (
          <button
            key={j.short}
            title={j.name}
            className={`btn-plain chip${journals.includes(j.short) ? ' active' : ''}`}
            aria-pressed={journals.includes(j.short)}
            onClick={() => toggleJournal(j.short)}
          >
            {j.short}
          </button>
        ))}
      </div>

      {/* Years + behavioral */}
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
        <span style={{ fontWeight: 600, color: '#3d4449', marginRight: 6, minWidth: 60 }}>Years</span>
        <select
          aria-label="From year"
          value={yearMin ?? ''}
          onChange={e => onChange({ yearMin: e.target.value ? Number(e.target.value) : null })}
          style={selectStyle}
        >
          <option value="">Any</option>
          {YEARS.filter(y => yearMax == null || y <= yearMax).map(y => <option key={y} value={y}>{y}</option>)}
        </select>
        <span style={{ color: '#888' }}>to</span>
        <select
          aria-label="To year"
          value={yearMax ?? ''}
          onChange={e => onChange({ yearMax: e.target.value ? Number(e.target.value) : null })}
          style={selectStyle}
        >
          <option value="">Any</option>
          {YEARS.filter(y => yearMin == null || y >= yearMin).map(y => <option key={y} value={y}>{y}</option>)}
        </select>

        <span style={{ marginLeft: 18, display: 'inline-flex', alignItems: 'center' }}>
          <input
            type="checkbox"
            id="only-behavioral"
            checked={onlyBehavioral}
            onChange={e => onChange({ onlyBehavioral: e.target.checked })}
          />
          <label htmlFor="only-behavioral" style={{ margin: 0, fontSize: 13, color: '#3d4449' }}>
            Behavioral studies only
          </label>
        </span>
      </div>
      {onlyBehavioral && (
        <div style={{ color: '#8a6d3b', fontSize: 12 }}>
          Behavioral labels currently cover {BEHAVIORAL_LABELED.join(', ')} only; papers from the other journals are excluded by this filter.
        </div>
      )}
    </div>
  )
}

// ── Page ───────────────────────────────────────────────────────────────────

export default function SearchPage() {
  const { search } = useLocation()
  const state = parseSearch(search)
  const key   = toUrl(state)   // canonical form of the current search

  const [draft,       setDraft]       = useState(state.q)
  const [results,     setResults]     = useState(null)   // { key, query, total, items }
  const [loading,     setLoading]     = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [slow,        setSlow]        = useState(false)
  const [error,       setError]       = useState(null)
  const [selected,    setSelected]    = useState(null)
  const activeKey      = useRef(key)
  const resultsRef     = useRef(null)
  const scrollOnResult = useRef(false)

  // Run the search whenever the URL's search state changes (submit, filter, Back/Forward).
  useEffect(() => {
    activeKey.current = key
    setError(null)
    setLoadingMore(false)
    if (!state.q) { setResults(null); setLoading(false); return }

    const controller = new AbortController()
    const slowTimer  = setTimeout(() => setSlow(true), SLOW_MS)
    setLoading(true)
    setSlow(false)

    searchPapers({ query: state.q, topK: PAGE_SIZE, ...apiFilters(state), signal: controller.signal })
      .then(r => setResults({ key, query: r.query, total: r.total, items: r.results }))
      .catch(e => { if (e.name !== 'AbortError') setError(e.message) })
      .finally(() => {
        clearTimeout(slowTimer)
        if (!controller.signal.aborted) { setLoading(false); setSlow(false) }
      })

    return () => { controller.abort(); clearTimeout(slowTimer) }
  }, [key])

  // Keep the box in sync with the URL's query (Back/Forward, angle clicks), but don't
  // wipe an unsubmitted draft when only a filter changes.
  useEffect(() => { setDraft(state.q) }, [state.q])

  // After a research-angle click, bring the new results into view.
  useEffect(() => {
    if (results && scrollOnResult.current) {
      scrollOnResult.current = false
      resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [results])

  function update(changes, { replace = true } = {}) {
    navigate(toUrl({ ...state, ...changes }), { replace })
  }

  function submit(q = draft) {
    const trimmed = q.trim()
    if (trimmed) update({ q: trimmed }, { replace: false })
  }

  function loadMore() {
    const startKey = key
    setLoadingMore(true)
    searchPapers({ query: state.q, topK: PAGE_SIZE, offset: results.items.length, ...apiFilters(state) })
      .then(r => {
        if (activeKey.current !== startKey) return   // the search changed meanwhile
        setResults(prev => ({ ...prev, items: [...prev.items, ...r.results] }))
      })
      .catch(e => { if (activeKey.current === startKey) setError(e.message) })
      .finally(() => { if (activeKey.current === startKey) setLoadingMore(false) })
  }

  const filtersActive = state.yearMin != null || state.yearMax != null || state.journals.length > 0 || state.onlyBehavioral
  const shown   = results?.key === key ? results : null   // never show results of another search as current
  const reachable = shown ? Math.min(shown.total, MAX_RESULTS) : 0
  const canLoadMore = shown && shown.items.length < reachable

  return (
    <div>
      <h2 style={{ marginTop: 0 }}>Semantic Search</h2>
      <p style={{ color: '#666', marginTop: -8, marginBottom: 24 }}>
        Describe what you're looking for in natural language. LitScope finds papers by meaning, not just keywords.
      </p>

      {/* Search box */}
      <form
        role="search"
        onSubmit={e => { e.preventDefault(); submit() }}
        style={{ display: 'flex', gap: 8, marginBottom: 16, alignItems: 'stretch' }}
      >
        <input
          type="text"
          value={draft}
          onChange={e => setDraft(e.target.value)}
          aria-label="Search query"
          placeholder="e.g. How does trust affect technology adoption behavior?"
          style={{ flex: 1, padding: '10px 14px', fontSize: 15, borderRadius: 6, border: '1px solid #ccc', height: 'auto', lineHeight: 1.4 }}
        />
        <button type="submit" className="btn-plain btn-primary" disabled={!draft.trim()}>
          Search
        </button>
      </form>

      <Filters state={state} onChange={changes => update(changes)} />

      {/* Research angles — click-to-search browsable taxonomy */}
      <ResearchAngles
        key={state.q ? 'collapsed' : 'open'}
        defaultOpen={!state.q}
        activeQuery={state.q}
        onSelect={q => { scrollOnResult.current = true; update({ q }, { replace: false }) }}
      />

      {/* Loading */}
      {loading && (
        <div style={{ textAlign: 'center', padding: '16px 0 24px', color: '#888' }}>
          Searching…
          {slow && (
            <div style={{ fontSize: 13, marginTop: 6 }}>
              The server may be waking up from sleep — the first search can take up to a minute.
            </div>
          )}
        </div>
      )}

      {/* Error */}
      {error && (
        <div role="alert" style={{ color: '#c62828', background: '#ffebee', padding: '12px 16px', borderRadius: 6, marginBottom: 16 }}>
          {error}
        </div>
      )}

      {/* Results */}
      {shown && (
        <div ref={resultsRef} style={{ scrollMarginTop: 16 }}>
          {shown.total === 0 ? (
            <p style={{ color: '#666' }}>
              No papers match these filters. Try a wider year range or more journals.
            </p>
          ) : (
            <>
              <div style={{ fontSize: 13, color: '#666', marginBottom: 16 }}>
                Top {shown.items.length} of {shown.total.toLocaleString()} papers
                {filtersActive ? ' matching your filters' : ''}, ranked by similarity to <strong>"{shown.query}"</strong>
              </div>
              {shown.items.map((paper, i) => (
                <ResultCard key={paper.doi || i} paper={paper} rank={i + 1} onSelect={setSelected} />
              ))}
              <div style={{ textAlign: 'center', margin: '8px 0 24px' }}>
                {canLoadMore ? (
                  <button className="btn-plain btn-outline" onClick={loadMore} disabled={loadingMore}>
                    {loadingMore ? 'Loading…' : 'Load more'}
                  </button>
                ) : shown.items.length >= MAX_RESULTS && (
                  <span style={{ fontSize: 13, color: '#888' }}>
                    Showing the top {MAX_RESULTS} matches. Refine your query or filters to find others.
                  </span>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {selected && <PaperDetail paper={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}
