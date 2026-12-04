import { useState } from 'react'
import { DOMAINS } from '../data/researchAngles'

/**
 * ResearchAngles — a collapsible panel of curated research angles.
 *
 * Clicking an angle fires onSelect(query), which the Search page routes into the
 * existing semantic search, and collapses the panel so the results come into view.
 * The angle whose query is the current search (activeQuery) is highlighted.
 * Purely data-driven: it renders whatever DOMAINS contains, and shows a domain
 * switcher automatically once there is more than one domain.
 * `children` (the AI label filters) render below the angles; while labels are picked
 * (keepOpen) an angle click leaves the panel open so the two can be combined.
 */
export default function ResearchAngles({ onSelect, activeQuery, defaultOpen = true, keepOpen = false, children }) {
  const [open,     setOpen]     = useState(defaultOpen)
  const [domainId, setDomainId] = useState(DOMAINS[0]?.id)

  const domain = DOMAINS.find(d => d.id === domainId) || DOMAINS[0]
  if (!domain) return null

  return (
    <div style={{
      border: '1px solid #e0e0e0',
      borderRadius: 8,
      background: '#fafafa',
      marginBottom: 28,
      overflow: 'hidden',
    }}>
      {/* Header */}
      <button
        className="btn-plain"
        onClick={() => setOpen(v => !v)}
        aria-expanded={open}
        style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          width: '100%', padding: '12px 16px', userSelect: 'none',
        }}
      >
        <span style={{ fontSize: 14, fontWeight: 600, color: '#333' }}>
          Browse by research angle
        </span>
        <span style={{ fontSize: 12, color: '#888' }}>{open ? '▾ hide' : '▸ show'}</span>
      </button>

      {open && (
        <div style={{ padding: '0 16px 16px' }}>
          {/* Domain switcher — only shown when multiple domains exist */}
          {DOMAINS.length > 1 && (
            <div style={{ marginBottom: 14, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {DOMAINS.map(d => (
                <button
                  key={d.id}
                  onClick={() => setDomainId(d.id)}
                  className={`btn-plain chip${d.id === domainId ? ' active' : ''}`}
                  aria-pressed={d.id === domainId}
                  style={{ borderRadius: 6 }}
                >
                  {d.label}
                </button>
              ))}
            </div>
          )}

          <div style={{ fontSize: 12, fontWeight: 600, color: '#1a6a8a', textTransform: 'uppercase',
                        letterSpacing: 0.4, marginBottom: 4 }}>
            Topics · search all papers by meaning
          </div>
          <p style={{ fontSize: 12, color: '#777', margin: '0 0 12px', lineHeight: 1.6 }}>
            Each topic runs a prepared query; results are ranked by how closely they match it.
          </p>

          {/* Groups */}
          {domain.groups.map(group => (
            <div key={group.level} style={{ display: 'flex', gap: 14, marginBottom: 14, alignItems: 'baseline', flexWrap: 'wrap' }}>
              <div style={{
                flex: '0 0 150px', fontSize: 12, fontWeight: 600,
                color: '#1a6a8a', textTransform: 'uppercase', letterSpacing: 0.4,
              }}>
                {group.level}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, flex: 1, minWidth: 240 }}>
                {group.angles.map(angle => (
                  <button
                    key={angle.label}
                    title={angle.query}
                    onClick={() => { if (!keepOpen) setOpen(false); onSelect(angle.query) }}
                    className={`btn-plain chip${angle.query === activeQuery ? ' active' : ''}`}
                    aria-pressed={angle.query === activeQuery}
                  >
                    {angle.label}
                  </button>
                ))}
              </div>
            </div>
          ))}

          {children}
        </div>
      )}
    </div>
  )
}
