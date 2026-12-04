/**
 * LabelFilters — the AI label part of the "Browse by research angle" panel.
 *
 * Shows every facet (research topic, tradition, focus, method, …) with its values as
 * toggle chips; each chip carries how many papers picking it would leave under the other
 * filters (from GET /api/labels/facets). Picks combine with OR within a facet and AND
 * across facets, and with the query or research angle above.
 *
 * The facets are laid out as the architecture of one paper's tags, not in API order:
 * what it's about (topic), which tradition, what it focuses on, then — nested together —
 * how the study was done (design, data, analysis, evidence, assignment), then where it
 * applies. SECTIONS below drives that order and grouping; the API may return facets in
 * any order and add new ones (they fall through ungrouped at the end).
 */

const OPEN_FACETS = ['is_topic', 'research_tradition', 'method.design']   // open by default on wide screens
const narrowMedia = window.matchMedia('(max-width: 736px)')

// The visible architecture. Each section is one or more facet ids; a section with a
// `title` is a nested group (the facets inside it are read as one thing).
const SECTIONS = [
  { facets: ['is_topic'] },
  { facets: ['research_tradition'] },
  { facets: ['research_focus'] },
  {
    title: 'How the study was done',
    hint:  'Design, data, analysis and evidence describe one method — read them together.',
    facets: ['method.design', 'method.data_source', 'method.analysis', 'evidence_type', 'manipulation'],
  },
  { facets: ['application_domain'] },
]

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

  const byKey   = Object.fromEntries(facets.facets.map(f => [f.facet, f]))
  const grouped = new Set(SECTIONS.flatMap(s => s.facets))
  // Any facet the API returns that the architecture doesn't place: show it, ungrouped, at the end.
  const leftovers = facets.facets.filter(f => !grouped.has(f.facet))

  const renderFacets = keys =>
    keys.map(k => byKey[k]).filter(Boolean)
        .map(f => <FacetGroup key={f.facet} facet={f} onToggle={onToggle} />)

  return (
    <div>
      <div style={{ display: 'flex', gap: 12, alignItems: 'baseline', flexWrap: 'wrap', marginBottom: 4 }}>
        <span style={{ fontSize: 12, fontWeight: 600, color: '#1a6a8a', textTransform: 'uppercase', letterSpacing: 0.4 }}>
          AI labels · what each paper is tagged with · pilot of {meta.papers} papers
        </span>
        {selected.length > 0 && (
          <button className="btn-plain" style={{ fontSize: 12, color: '#1a6a8a', textDecoration: 'underline' }}
            onClick={onClear}>Clear labels</button>
        )}
      </div>
      <p style={{ fontSize: 12, color: '#777', margin: '0 0 14px', lineHeight: 1.6 }}>
        Three AI models (MiniMax, DeepSeek and Qwen) read each paper's title and abstract and labeled it
        against a fixed codebook. A label appears only when all three agree, and every label was checked
        against a reference answer written independently of the models. So far these labels cover
        a {meta.papers}-paper pilot; Behavioral also includes earlier labels for MISQ, ISR and JMIS.
        Labels combine with each other and with the journal and year filters above; a paper is shown only
        when it carries all of them.
      </p>

      <div style={{ fontSize: 13 }}>
        {SECTIONS.map((section, i) =>
          section.title ? (
            <div key={i} style={{
              margin: '2px 0 12px', paddingLeft: 13, borderLeft: '2px solid #d6dde0',
            }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: '#3d4449', marginBottom: 1 }}>
                {section.title}
              </div>
              {section.hint && (
                <p style={{ fontSize: 12, color: '#999', margin: '0 0 8px', lineHeight: 1.5 }}>{section.hint}</p>
              )}
              {renderFacets(section.facets)}
            </div>
          ) : (
            <div key={i}>{renderFacets(section.facets)}</div>
          )
        )}
        {leftovers.map(f => <FacetGroup key={f.facet} facet={f} onToggle={onToggle} />)}
      </div>

      <p style={{ fontSize: 11, color: '#999', margin: '6px 0 0', lineHeight: 1.6 }}>
        Each paper also carries its theories (named freely, e.g. the technology acceptance model) and
        other open-text fields — these show on the paper itself, not as filters here.
      </p>
    </div>
  )
}
