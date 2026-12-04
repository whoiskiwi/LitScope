/**
 * LabelFilters — the AI label part of the "Browse by research angle" panel.
 *
 * Shows every facet (research topic, tradition, design, data source, …) with its values
 * as toggle chips; each chip carries how many papers picking it would leave under the
 * other filters (from GET /api/labels/facets). Picks combine with OR within a facet and
 * AND across facets, and with the query or research angle above.
 */

const OPEN_FACETS = ['is_topic', 'research_tradition', 'method.design']   // open by default on wide screens
const narrowMedia = window.matchMedia('(max-width: 736px)')

function ValueChip({ facet, v, onToggle, sub }) {
  return (
    <button
      className={`btn-plain chip${sub ? ' sub' : ''}${v.selected ? ' active' : ''}`}
      aria-pressed={v.selected}
      onClick={() => onToggle(`${facet}:${v.value}`)}
    >
      {v.name}<span className="count">{v.count.toLocaleString()}</span>
    </button>
  )
}

function FacetGroup({ facet, onToggle }) {
  const visible = facet.values.filter(v => v.count > 0 || v.selected)
  if (!visible.length) return null
  const picked = facet.values.filter(v => v.selected).length
  const open   = picked > 0 || (!narrowMedia.matches && OPEN_FACETS.includes(facet.facet))

  // Research focus: each sub-focus follows its parent on the parent's line.
  const lines = facet.facet === 'research_focus'
    ? visible.filter(v => !v.parent || !visible.some(p => p.value === v.parent))
        .map(v => [v, ...visible.filter(c => c.parent === v.value)])
    : [visible]

  return (
    <details open={open} style={{ marginBottom: 10 }}>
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

export default function LabelFilters({ facets, selected, onToggle, onClear }) {
  if (!facets?.meta) return null
  const { meta } = facets

  return (
    <div style={{ borderTop: '1px solid #e0e0e0', paddingTop: 14, marginTop: 4 }}>
      <div style={{ display: 'flex', gap: 12, alignItems: 'baseline', flexWrap: 'wrap', marginBottom: 4 }}>
        <span style={{ fontSize: 12, fontWeight: 600, color: '#1a6a8a', textTransform: 'uppercase', letterSpacing: 0.4 }}>
          AI labels · filter · pilot of {meta.papers} papers
        </span>
        {selected.length > 0 && (
          <button className="btn-plain" style={{ fontSize: 12, color: '#1a6a8a', textDecoration: 'underline' }}
            onClick={onClear}>Clear labels</button>
        )}
      </div>
      <p style={{ fontSize: 12, color: '#777', margin: '0 0 12px', lineHeight: 1.6 }}>
        Three AI models (MiniMax, DeepSeek and Qwen) read each paper's title and abstract and labeled it
        against a fixed codebook. A label appears only when all three agree, and every label was checked
        against a reference answer written independently of the models. So far these labels cover
        a {meta.papers}-paper pilot; Behavioral also includes earlier labels for MISQ, ISR and JMIS.
        Picks combine with the research angle or query above.
      </p>
      <div style={{ fontSize: 13 }}>
        {facets.facets.map(f => <FacetGroup key={f.facet} facet={f} onToggle={onToggle} />)}
      </div>
    </div>
  )
}
