import { useState } from 'react'
import { DOMAINS } from '../data/researchAngles'

// The site template forces heavy styling on every <button> (tall height, uppercase,
// bold, thick ring). These resets neutralise that so chips render small and light.
const CHIP_RESET = {
  fontFamily:    'inherit',
  fontWeight:    500,
  textTransform: 'none',
  letterSpacing: 'normal',
  height:        'auto',
  lineHeight:    1.5,
  boxShadow:     'none',
  whiteSpace:    'nowrap',
}

/**
 * ResearchAngles — a collapsible panel of curated research angles.
 *
 * Clicking an angle fires onSelect(query), which the Search page routes into the
 * existing semantic search. Purely data-driven: it renders whatever DOMAINS contains,
 * and shows a domain switcher automatically once there is more than one domain.
 */
export default function ResearchAngles({ onSelect }) {
  const [open,     setOpen]     = useState(true)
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
      <div
        onClick={() => setOpen(v => !v)}
        style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          padding: '12px 16px', cursor: 'pointer', userSelect: 'none',
        }}
      >
        <span style={{ fontSize: 14, fontWeight: 600, color: '#333' }}>
          Browse by research angle
        </span>
        <span style={{ fontSize: 12, color: '#888' }}>{open ? '▾ hide' : '▸ show'}</span>
      </div>

      {open && (
        <div style={{ padding: '0 16px 16px' }}>
          {/* Domain switcher — only shown when multiple domains exist */}
          {DOMAINS.length > 1 && (
            <div style={{ marginBottom: 14, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {DOMAINS.map(d => (
                <button
                  key={d.id}
                  onClick={() => setDomainId(d.id)}
                  style={{
                    ...CHIP_RESET,
                    padding: '3px 12px', borderRadius: 6, fontSize: 12, cursor: 'pointer',
                    border: d.id === domainId ? '1px solid #1a6a8a' : '1px solid #ccc',
                    background: d.id === domainId ? '#1a6a8a' : '#fff',
                    color: d.id === domainId ? '#fff' : '#444',
                  }}
                >
                  {d.label}
                </button>
              ))}
            </div>
          )}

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
                    onClick={() => onSelect(angle.query)}
                    style={{
                      ...CHIP_RESET,
                      padding: '3px 11px', borderRadius: 14, border: '1px solid #e3b1b1',
                      background: '#fff', cursor: 'pointer', fontSize: 12,
                    }}
                    onMouseEnter={e => { e.currentTarget.style.borderColor = '#f56a6a'; e.currentTarget.style.background = '#fff5f5' }}
                    onMouseLeave={e => { e.currentTarget.style.borderColor = '#e3b1b1'; e.currentTarget.style.background = '#fff' }}
                  >
                    {angle.label}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
