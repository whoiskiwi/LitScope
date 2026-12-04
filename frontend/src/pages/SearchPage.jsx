import { useEffect, useRef, useState } from 'react'
import { searchPapers, fetchLabelFacets } from '../api'
import PaperDetail         from '../components/PaperDetail'
import ResearchAngles      from '../components/ResearchAngles'
import LabelFilters        from '../components/LabelFilters'
import BehavioralBadge     from '../components/BehavioralBadge'
import { useLocation, navigate } from '../router'
import { shortAuthors }  from '../format'
import { JOURNALS, FIRST_YEAR, LAST_YEAR } from '../data/journals'

const PAGE_SIZE   = 20
const MAX_RESULTS = 100    // the backend's cap on offset + top_k (searcher.MAX_RESULTS)
const SLOW_MS     = 3000   // after this long, explain that the server may be waking up
const BEHAVIORAL  = 'research_tradition:behavioral'
const CARD_FACETS = ['is_topic', 'method.design', 'method.data_source']   // AI labels shown on result cards
const CARD_CHIPS  = 6

const YEARS = Array.from({ length: LAST_YEAR - FIRST_YEAR + 1 }, (_, i) => LAST_YEAR - i)
const VALID_JOURNALS = new Set(JOURNALS.map(j => j.short))

// ── URL ⇄ search state ─────────────────────────────────────────────────────
// /search?q=…&from=2010&to=2024&j=MISQ,EJIS&lab=method.design:survey_study,research_tradition:behavioral
// Older links: beh=1 is the Behavioral label.

function parseSearch(search) {
  const p    = new URLSearchParams(search)
  const year = key => {
    const v = parseInt(p.get(key), 10)
    return Number.isFinite(v) ? v : null
  }
  const labels = (p.get('lab') || '').split(',').map(s => s.trim()).filter(s => /^[\w.]+:\w+$/.test(s))
  if (p.get('beh') === '1') labels.push(BEHAVIORAL)
  return {
    q:        (p.get('q') || '').trim(),
    yearMin:  year('from'),
    yearMax:  year('to'),
    journals: (p.get('j') || '').split(',').filter(j => VALID_JOURNALS.has(j)),
    labels:   [...new Set(labels)].sort(),
  }
}

function toUrl({ q, yearMin, yearMax, journals, labels }) {
  const p = new URLSearchParams()
  if (q)               p.set('q', q)
  if (yearMin != null) p.set('from', yearMin)
  if (yearMax != null) p.set('to', yearMax)
  if (journals.length) p.set('j', journals.join(','))
  if (labels.length)   p.set('lab', labels.join(','))
  const qs = p.toString().replace(/%2C/g, ',').replace(/%3A/g, ':')   // keep "j=MISQ,EJIS" readable
  return qs ? `/search?${qs}` : '/search'
}

function apiFilters(s) {
  return { yearMin: s.yearMin, yearMax: s.yearMax, journals: s.journals, labels: s.labels }
}

// ── Result card ────────────────────────────────────────────────────────────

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

function LabelChip({ label, active }) {
  return (
    <span style={{
      display: 'inline-block', borderRadius: 4, padding: '2px 8px', fontSize: 12, marginRight: 4, marginTop: 4,
      background: active ? '#1a6a8a' : '#eef1f3', color: active ? '#fff' : '#3d4449',
    }}>
      {label.name}
    </span>
  )
}

function ResultCard({ paper, rank, selectedLabels, onSelect }) {
  // Only labels checked against blind references are shown: the AI labels (none wrong on the
  // pilot). The earlier classifier's theory names were wrong about one time in five.
  const ai      = paper.ai_labels
  const onCard  = ai ? CARD_FACETS.flatMap(f => ai.labels.filter(l => l.facet === f)).slice(0, CARD_CHIPS) : []
  const more    = ai ? ai.labels.length - onCard.length : 0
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
        <BehavioralBadge paper={paper} />
      </div>

      {/* Meta row */}
      <div style={{ marginTop: 6, fontSize: 13, color: '#666', display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        {authors && <span>{authors}</span>}
        <span><strong style={{ color: '#3d4449' }}>{paper.journal}</strong> · {paper.year}</span>
        {paper.similarity != null && <span style={{ color: '#999' }}>similarity {paper.similarity.toFixed(3)}</span>}
      </div>

      {/* AI labels and theories */}
      {ai && (
        <div style={{ marginTop: 8 }}>
          {onCard.map(l => <LabelChip key={`${l.facet}:${l.value}`} label={l}
                                      active={selectedLabels.includes(`${l.facet}:${l.value}`)} />)}
          {more > 0 && <span style={{ fontSize: 12, color: '#888', marginLeft: 2 }}>+{more} more</span>}
          {ai.theories.length > 0 && (
            <div>{ai.theories.map(t => <TheoryTag key={t.name} theory={t.name} />)}</div>
          )}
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
  const { yearMin, yearMax, journals } = state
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

      {/* Years */}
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
      </div>
    </div>
  )
}

// ── Page ───────────────────────────────────────────────────────────────────

export default function SearchPage() {
  const { search } = useLocation()
  const state = parseSearch(search)
  const key   = toUrl(state)   // canonical form of the current search

  // Two ways in, shown as tabs: ask a question (semantic search) or pick exact labels (filter).
  // Both feed the same result list and share the journal/year filters. A labels-only URL opens
  // on the filter tab; anything with a query opens on search.
  const [tab,         setTab]         = useState(state.labels.length && !state.q ? 'filter' : 'search')
  const [draft,       setDraft]       = useState(state.q)
  const [results,     setResults]     = useState(null)   // { key, query, total, items }
  const [loading,     setLoading]     = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [slow,        setSlow]        = useState(false)
  const [error,       setError]       = useState(null)
  const [selected,    setSelected]    = useState(null)
  const [facets,      setFacets]      = useState(null)   // AI label filters with counts
  const activeKey      = useRef(key)
  const resultsRef     = useRef(null)
  const scrollOnResult = useRef(false)

  const browsing = !state.q && state.labels.length > 0   // labels only: list papers newest first

  // Old links (beh=1) and unsorted labels: show the canonical URL.
  useEffect(() => {
    if (window.location.pathname + window.location.search !== key) navigate(key, { replace: true })
  }, [key])

  // Run the search whenever the URL's search state changes (submit, filter, Back/Forward).
  useEffect(() => {
    activeKey.current = key
    setError(null)
    setLoadingMore(false)
    if (!state.q && !state.labels.length) { setResults(null); setLoading(false); return }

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

  // Label counts depend on the labels picked and the journal/year filters, not on the query.
  const facetKey = JSON.stringify([state.labels, state.journals, state.yearMin, state.yearMax])
  useEffect(() => {
    const controller = new AbortController()
    fetchLabelFacets({ ...apiFilters(state), signal: controller.signal })
      .then(setFacets)
      .catch(() => {})   // the panel simply stays as it was; search errors are shown below
    return () => controller.abort()
  }, [facetKey])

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

  function toggleLabel(label) {
    const next = state.labels.includes(label) ? state.labels.filter(l => l !== label) : [...state.labels, label]
    scrollOnResult.current = false
    update({ labels: next.sort() }, { replace: false })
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

  const filtersActive = state.yearMin != null || state.yearMax != null || state.journals.length > 0
  const shown   = results?.key === key ? results : null   // never show results of another search as current
  const reachable = shown ? (browsing ? shown.total : Math.min(shown.total, MAX_RESULTS)) : 0
  const withLabels = state.labels.length > 0 ? ' with all selected labels' : ''
  const canLoadMore = shown && shown.items.length < reachable

  return (
    <div>
      <h2 style={{ marginTop: 0, marginBottom: 14 }}>Search</h2>

      {/* Two ways in: a semantic question, or an exact-label filter */}
      <div role="tablist" style={{ display: 'flex', gap: 2, borderBottom: '1px solid #e0e0e0', marginBottom: 20 }}>
        {[
          { id: 'search', label: 'Semantic search' },
          { id: 'filter', label: 'Filter papers' },
        ].map(t => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            className="btn-plain"
            onClick={() => setTab(t.id)}
            style={{
              padding: '8px 16px', fontSize: 14, fontWeight: 600, borderRadius: 0, marginBottom: -1,
              color: tab === t.id ? '#1a6a8a' : '#888',
              borderBottom: `2px solid ${tab === t.id ? '#1a6a8a' : 'transparent'}`,
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'search' ? (
        <>
          <p style={{ color: '#666', marginTop: 0, marginBottom: 20 }}>
            Ask in natural language — e.g. “When do doctors accept an AI's recommendation?” — or pick a
            prepared topic below. LitScope ranks papers by how closely they match your meaning, not just keywords.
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

          {/* Prepared topics — each runs a semantic search */}
          <ResearchAngles
            defaultOpen
            activeQuery={state.q}
            onSelect={q => { scrollOnResult.current = true; update({ q }, { replace: false }) }}
          />
        </>
      ) : (
        <>
          <p style={{ color: '#666', marginTop: 0, marginBottom: 20 }}>
            Tick the exact labels you want — e.g. <em>AI &amp; Decision Support</em> + <em>Healthcare</em> +{' '}
            <em>Lab / Online Experiment</em> — to list every paper that carries all of them, newest first.
          </p>

          <Filters state={state} onChange={changes => update(changes)} />

          <div style={{ border: '1px solid #e0e0e0', borderRadius: 8, background: '#fafafa',
                        padding: '16px', marginBottom: 28 }}>
            <LabelFilters facets={facets} selected={state.labels} onToggle={toggleLabel}
                          onClear={() => update({ labels: [] }, { replace: false })} />
          </div>
        </>
      )}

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
              {state.labels.length
                ? 'No papers carry all of these labels under these filters. Remove a label or widen the filters.'
                : 'No papers match these filters. Try a wider year range or more journals.'}
            </p>
          ) : (
            <>
              <div style={{ fontSize: 13, color: '#666', marginBottom: 16 }}>
                {browsing ? (
                  <>{shown.items.length} of {shown.total.toLocaleString()} papers{withLabels}
                    {filtersActive ? ' matching your filters' : ''}, newest first</>
                ) : (
                  <>Top {shown.items.length} of {shown.total.toLocaleString()} papers{withLabels}
                    {filtersActive ? ' matching your filters' : ''}, ranked by similarity to <strong>"{shown.query}"</strong></>
                )}
              </div>
              {shown.items.map((paper, i) => (
                <ResultCard key={paper.doi || i} paper={paper} rank={i + 1} selectedLabels={state.labels}
                            onSelect={setSelected} />
              ))}
              <div style={{ textAlign: 'center', margin: '8px 0 24px' }}>
                {canLoadMore ? (
                  <button className="btn-plain btn-outline" onClick={loadMore} disabled={loadingMore}>
                    {loadingMore ? 'Loading…' : 'Load more'}
                  </button>
                ) : !browsing && shown.items.length >= MAX_RESULTS && (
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
