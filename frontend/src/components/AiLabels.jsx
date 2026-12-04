/**
 * AiLabels — the AI labels of one paper, grouped by facet. Each label opens to show the
 * abstract sentences the labelling models cited for it.
 *
 * `ai` is a paper's `ai_labels` from the API: { labels: [{facet, facet_name, value, name,
 * evidence}], theories: [{name, evidence}] }.
 */

const ACCENT = '#1a6a8a'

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

export default function AiLabels({ ai }) {
  if (!ai || (!ai.labels.length && !ai.theories.length)) return null

  const groups = []
  for (const l of ai.labels) {
    const last = groups[groups.length - 1]
    if (last && last.facet === l.facet) last.labels.push(l)
    else groups.push({ facet: l.facet, name: l.facet_name, labels: [l] })
  }
  if (ai.theories.length) {
    groups.push({ facet: 'theory', name: 'Theory', labels: ai.theories.map(t => ({ ...t, value: t.name })) })
  }

  return (
    <section style={{ marginTop: 16, padding: '14px 16px', background: '#f7fafb', borderRadius: 8 }}>
      <b style={{ fontSize: 13 }}>AI labels</b>
      <p style={{ fontSize: 12, color: '#777', margin: '4px 0 10px', lineHeight: 1.5 }}>
        Shown only when all three labelling models agree. Open a label to see the abstract sentences it rests on.
      </p>
      {groups.map(g => (
        <div key={g.facet} style={{ display: 'flex', flexWrap: 'wrap', gap: '0 12px', marginBottom: 6 }}>
          <div style={{ flex: '0 0 150px', fontSize: 12, fontWeight: 600, color: '#888', lineHeight: 1.6, paddingTop: 1 }}>
            {g.name}
          </div>
          <div style={{ flex: '1 1 240px', minWidth: 0 }}>
            {g.labels.map(l => <Label key={l.value} name={l.name} evidence={l.evidence} />)}
          </div>
        </div>
      ))}
    </section>
  )
}
