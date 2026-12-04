/**
 * AiLabels — the AI labels of one paper, laid out as the architecture of a paper's tags:
 * what it's about (topic), which tradition, what it focuses on, then — nested together —
 * how the study was done (design, data, analysis, evidence, assignment), where it applies,
 * and finally its theories. Each label opens to show the abstract sentences cited for it.
 * This mirrors the filter panel (LabelFilters) so one paper and the whole corpus read the same.
 *
 * `ai` is a paper's `ai_labels` from the API: { labels: [{facet, facet_name, value, name,
 * evidence}], theories: [{name, evidence}] }.
 */

const ACCENT = '#1a6a8a'

const BEFORE  = ['is_topic', 'research_tradition', 'research_focus']                                 // what / tradition / focus
const METHODS = ['method.design', 'method.data_source', 'method.analysis', 'evidence_type', 'manipulation']
const AFTER   = ['application_domain']
const PLACED  = new Set([...BEFORE, ...METHODS, ...AFTER])

function Label({ name, evidence }) {
  return (
    <details className="ai-label" style={{ marginBottom: 4 }}>
      <summary style={{ cursor: 'pointer', fontSize: 13, color: '#3d4449', lineHeight: 1.6 }}>
        {name}
      </summary>
      {evidence.length > 0 && (
        <div style={{ margin: '4px 0 8px 14px', paddingLeft: 10, borderLeft: `3px solid ${ACCENT}33` }}>
          {evidence.map((s, i) => (
            <p key={i} style={{ fontSize: 12, color: '#666', lineHeight: 1.6, margin: '0 0 4px' }}>{s}</p>
          ))}
        </div>
      )}
    </details>
  )
}

function Group({ g }) {
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0 12px', marginBottom: 6 }}>
      <div style={{ flex: '0 0 150px', fontSize: 12, fontWeight: 600, color: '#888', lineHeight: 1.6, paddingTop: 1 }}>
        {g.name}
      </div>
      <div style={{ flex: '1 1 240px', minWidth: 0 }}>
        {g.labels.map(l => <Label key={l.value} name={l.name} evidence={l.evidence} />)}
      </div>
    </div>
  )
}

export default function AiLabels({ ai }) {
  if (!ai || (!ai.labels.length && !ai.theories.length)) return null

  // Bucket this paper's labels by facet, keeping each facet's display name.
  const byFacet = new Map()
  for (const l of ai.labels) {
    if (!byFacet.has(l.facet)) byFacet.set(l.facet, { facet: l.facet, name: l.facet_name, labels: [] })
    byFacet.get(l.facet).labels.push(l)
  }
  const groupsFor = keys => keys.map(f => byFacet.get(f)).filter(Boolean)
  const extras    = [...byFacet.values()].filter(g => !PLACED.has(g.facet))   // facets the API added since
  const methods   = groupsFor(METHODS)

  return (
    <section style={{ marginTop: 16, padding: '14px 16px', background: '#f7fafb', borderRadius: 8 }}>
      <b style={{ fontSize: 13 }}>AI labels</b>
      <p style={{ fontSize: 12, color: '#777', margin: '4px 0 10px', lineHeight: 1.5 }}>
        Shown only when all three labelling models agree. Open a label to see the abstract sentences it rests on.
      </p>

      {groupsFor(BEFORE).map(g => <Group key={g.facet} g={g} />)}

      {methods.length > 0 && (
        <div style={{ margin: '2px 0 8px', paddingLeft: 13, borderLeft: '2px solid #dde3e5' }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: '#6a7378', marginBottom: 6 }}>
            How the study was done
          </div>
          {methods.map(g => <Group key={g.facet} g={g} />)}
        </div>
      )}

      {groupsFor(AFTER).map(g => <Group key={g.facet} g={g} />)}
      {extras.map(g => <Group key={g.facet} g={g} />)}

      {ai.theories.length > 0 && (
        <Group g={{ facet: 'theory', name: 'Theory', labels: ai.theories.map(t => ({ ...t, value: t.name })) }} />
      )}
    </section>
  )
}
