import { useEffect, useRef, useState } from 'react'
import { fetchLabeled }  from '../api'
import PaperDetail       from '../components/PaperDetail'
import { useLocation, navigate } from '../router'
import { shortAuthors }  from '../format'

const PAGE_SIZE   = 20
const SLOW_MS     = 3000
const CARD_FACETS = ['is_topic', 'method.design', 'method.data_source']   // labels shown on result cards
const CARD_CHIPS  = 6
const OPEN_FACETS = ['is_topic', 'method.design']   // filter groups open by default on wide screens
const narrowMedia = window.matchMedia('(max-width: 736px)')

// ── URL ⇄ filters ──────────────────────────────────────────────────────────
// /labels?f=method.design:survey_study,is_topic:platforms_ecommerce

function parseFilters(search) {
  const f = new URLSearchParams(search).get('f') || ''
  return [...new Set(f.split(',').map(s => s.trim()).filter(s => /^[\w.]+:\w+$/.test(s)))].sort()
}

function toUrl(filters) {
  return filters.length ? `/labels?f=${filters.join(',')}` : '/labels'
}

// ── Result card ────────────────────────────────────────────────────────────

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

function TheoryChip({ name }) {
  return (
    <span style={{ display: 'inline-block', background: '#e8f4f8', color: '#1a6a8a', borderRadius: 4,
      padding: '2px 8px', fontSize: 12, marginRight: 4, marginTop: 4 }}>
      {name}
    </span>
  )
}

function LabeledCard({ paper, filters, onSelect }) {
  const { labels, theories } = paper.ai_labels
  const onCard = CARD_FACETS.flatMap(f => labels.filter(l => l.facet === f)).slice(0, CARD_CHIPS)
  const more   = labels.length - onCard.length
  const authors = shortAuthors(paper.authors)

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => onSelect(paper)}
      onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(paper) } }}
      style={{ background: '#fff', border: '1px solid #e0e0e0', borderRadius: 8, padding: '18px 22px',
        marginBottom: 14, cursor: 'pointer', transition: 'box-shadow 0.15s' }}
      onMouseEnter={e => e.currentTarget.style.boxShadow = '0 2px 12px rgba(0,0,0,0.1)'}
      onMouseLeave={e => e.currentTarget.style.boxShadow = 'none'}
    >
      <h4 style={{ margin: 0, fontSize: 15, lineHeight: 1.4 }}>{paper.title}</h4>
      <div style={{ marginTop: 6, fontSize: 13, color: '#666', display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        {authors && <span>{authors}</span>}
        <span><strong style={{ color: '#3d4449' }}>{paper.journal}</strong> · {paper.year}</span>
      </div>
      <div style={{ marginTop: 8 }}>
        {onCard.map(l => <LabelChip key={`${l.facet}:${l.value}`} label={l}
                                    active={filters.includes(`${l.facet}:${l.value}`)} />)}
        {more > 0 && <span style={{ fontSize: 12, color: '#888', marginLeft: 2 }}>+{more} more</span>}
      </div>
      {theories.length > 0 && (
        <div style={{ marginTop: 2 }}>
          {theories.map(t => <TheoryChip key={t.name} name={t.name} />)}
        </div>
      )}
    </div>
  )
}

// ── Filters ────────────────────────────────────────────────────────────────

function ValueChip({ facet, v, onToggle, sub }) {
  return (
    <button
      className={`btn-plain chip${sub ? ' sub' : ''}${v.selected ? ' active' : ''}`}
      aria-pressed={v.selected}
      onClick={() => onToggle(`${facet}:${v.value}`)}
    >
      {v.name}<span className="count">{v.count}</span>
    </button>
  )
}

function FacetGroup({ facet, onToggle, defaultOpen }) {
  const visible = facet.values.filter(v => v.count > 0 || v.selected)
  if (!visible.length) return null
  const picked = facet.values.filter(v => v.selected).length

  // Research focus: each sub-focus follows its parent on the parent's line.
  const lines = facet.facet === 'research_focus'
    ? visible.filter(v => !v.parent || !visible.some(p => p.value === v.parent))
        .map(v => [v, ...visible.filter(c => c.parent === v.value)])
    : [visible]

  return (
    <details open={defaultOpen || picked > 0} style={{ marginBottom: 10 }}>
      <summary style={{ cursor: 'pointer', fontWeight: 600, color: '#3d4449', fontSize: 13, marginBottom: 6 }}>
        {facet.name}{picked > 0 && <span style={{ color: '#1a6a8a', fontWeight: 400 }}> · {picked} selected</span>}
      </summary>
      {lines.map((line, i) => (
        <div key={i} style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 6 }}>
          {line.map(v => <ValueChip key={v.value} facet={facet.facet} v={v} onToggle={onToggle} sub={!!v.parent} />)}
        </div>
      ))}
    </details>
  )
}

// ── Page ───────────────────────────────────────────────────────────────────

export default function LabelsPage() {
  const { search } = useLocation()
  const filters = parseFilters(search)
  const key     = toUrl(filters)

  const [data,        setData]        = useState(null)   // { key, meta, facets, total, papers }
  const [loading,     setLoading]     = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [slow,        setSlow]        = useState(false)
  const [error,       setError]       = useState(null)
  const [selected,    setSelected]    = useState(null)
  const [wide]                        = useState(!narrowMedia.matches)
  const activeKey = useRef(key)

  useEffect(() => {
    activeKey.current = key
    setError(null)
    setLoadingMore(false)
    const controller = new AbortController()
    const slowTimer  = setTimeout(() => setSlow(true), SLOW_MS)
    setLoading(true)
    setSlow(false)

    fetchLabeled({ filters, limit: PAGE_SIZE, signal: controller.signal })
      .then(r => setData({ key, ...r }))
      .catch(e => { if (e.name !== 'AbortError') setError(e.message) })
      .finally(() => {
        clearTimeout(slowTimer)
        if (!controller.signal.aborted) { setLoading(false); setSlow(false) }
      })
    return () => { controller.abort(); clearTimeout(slowTimer) }
  }, [key])

  function toggle(f) {
    const next = filters.includes(f) ? filters.filter(x => x !== f) : [...filters, f].sort()
    navigate(toUrl(next))
  }

  function loadMore() {
    const startKey = key
    setLoadingMore(true)
    fetchLabeled({ filters, offset: data.papers.length, limit: PAGE_SIZE })
      .then(r => {
        if (activeKey.current !== startKey) return
        setData(prev => ({ ...prev, papers: [...prev.papers, ...r.papers] }))
      })
      .catch(e => { if (activeKey.current === startKey) setError(e.message) })
      .finally(() => { if (activeKey.current === startKey) setLoadingMore(false) })
  }

  const shown = data?.key === key || loading ? data : null   // while a new filter loads, keep the old list dimmed
  const meta  = data?.meta

  return (
    <div>
      <h2 style={{ marginTop: 0 }}>Labeled Papers</h2>
      <p style={{ color: '#666', marginTop: -8, marginBottom: 8, lineHeight: 1.6 }}>
        Three AI models (MiniMax, DeepSeek and Qwen) read each paper's title and abstract and labeled it
        against a fixed codebook. A label appears only when all three agree, and every label was checked
        against a reference answer written independently of the models.
      </p>
      <p style={{ color: '#888', fontSize: 13, marginBottom: 24 }}>
        {meta ? `${meta.papers} papers · ${meta.labels.toLocaleString()} labels · ` : ''}
        a pilot chosen to cover every category of the codebook; the rest of the collection is not labeled yet.
      </p>

      {error && (
        <div role="alert" style={{ color: '#c62828', background: '#ffebee', padding: '12px 16px', borderRadius: 6, marginBottom: 16 }}>
          {error}
          {filters.length > 0 && (
            <button className="btn-plain" style={{ marginLeft: 12, textDecoration: 'underline' }}
              onClick={() => navigate('/labels')}>Clear filters</button>
          )}
        </div>
      )}

      {data && (
        <div style={{ marginBottom: 20, fontSize: 13 }}>
          {data.facets.map(f => <FacetGroup key={f.facet} facet={f} onToggle={toggle}
                                            defaultOpen={wide && OPEN_FACETS.includes(f.facet)} />)}
        </div>
      )}

      {loading && !data && (
        <div style={{ textAlign: 'center', padding: '16px 0 24px', color: '#888' }}>
          Loading…
          {slow && <div style={{ fontSize: 13, marginTop: 6 }}>The server may be waking up from sleep — this can take up to a minute.</div>}
        </div>
      )}

      {shown && (
        <div style={{ opacity: loading ? 0.6 : 1 }}>
          <div style={{ fontSize: 13, color: '#666', marginBottom: 16, display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
            <span>
              {shown.total === 0 ? 'No papers carry all of these labels.'
                : `${shown.papers.length} of ${shown.total} papers${filters.length ? ' with all selected labels' : ''}, newest first`}
            </span>
            {filters.length > 0 && (
              <button className="btn-plain" style={{ color: '#1a6a8a', textDecoration: 'underline' }}
                onClick={() => navigate('/labels')}>Clear all</button>
            )}
          </div>
          {shown.papers.map(p => <LabeledCard key={p.row} paper={p} filters={filters} onSelect={setSelected} />)}
          {shown.papers.length < shown.total && (
            <div style={{ textAlign: 'center', margin: '8px 0 24px' }}>
              <button className="btn-plain btn-outline" onClick={loadMore} disabled={loadingMore}>
                {loadingMore ? 'Loading…' : 'Load more'}
              </button>
            </div>
          )}
        </div>
      )}

      {selected && <PaperDetail paper={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}
