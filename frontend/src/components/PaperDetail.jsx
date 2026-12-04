import { useEffect, useRef } from 'react'
import BehavioralBadge from './BehavioralBadge'
import AiLabels from './AiLabels'

function isValidDoi(doi) {
  if (!doi) return false
  // 10.5555 is ACM's internal prefix, not registered with DOI Foundation
  if (doi.startsWith('10.5555/')) return false
  return true
}

function scholarUrl(title) {
  return `https://scholar.google.com/scholar?q=${encodeURIComponent(`"${title}"`)}`
}

export default function PaperDetail({ paper, onClose }) {
  const dialogRef = useRef(null)
  const closeRef  = useRef(onClose)
  closeRef.current = onClose   // parent passes a new function each render

  // Esc closes; the page behind must not scroll while the dialog is open.
  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape') closeRef.current() }
    const prevOverflow = document.body.style.overflow
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    dialogRef.current?.focus()
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = prevOverflow
    }
  }, [])

  if (!paper) return null

  const link = isValidDoi(paper.doi)
    ? { href: `https://doi.org/${paper.doi}`, label: 'Open publisher page (DOI)' }
    : { href: scholarUrl(paper.title), label: 'Find on Google Scholar' }

  return (
    <div onClick={onClose}
      style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.45)', zIndex: 10001,
        display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="paper-detail-title"
        tabIndex={-1}
        onClick={e => e.stopPropagation()}
        style={{ background: '#fff', borderRadius: 12, padding: 32, maxWidth: 700, outline: 'none',
          width: '90%', maxHeight: '85vh', overflowY: 'auto', boxShadow: '0 20px 60px rgba(0,0,0,0.3)' }}>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <h3 id="paper-detail-title" style={{ margin: '0 16px 0 0', lineHeight: 1.4 }}>{paper.title}</h3>
          <button onClick={onClose} aria-label="Close" className="btn-plain"
            style={{ fontSize: 22, color: '#999', flexShrink: 0, lineHeight: 1 }}>✕</button>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', margin: '12px 0' }}>
          <Tag label={paper.venue || paper.platform || paper.journal} />
          <Tag label={paper.year} />
          {'is_behavioral' in paper && <BehavioralBadge value={paper.is_behavioral} />}
          {paper.confidence && <Tag label={`Confidence: ${paper.confidence}`} />}
        </div>

        {paper.authors && <p style={{ color: '#555', fontSize: 13, margin: '8px 0' }}>
          <b>Authors: </b>{paper.authors}
        </p>}

        {paper.theories_used && (
          <p style={{ color: '#555', fontSize: 13, margin: '8px 0' }}>
            <b>Theories: </b>{paper.theories_used}
          </p>
        )}

        {paper.reason && (
          <p style={{ color: '#555', fontSize: 13, margin: '8px 0' }}>
            <b>Classification reason: </b>{paper.reason}
          </p>
        )}

        <AiLabels ai={paper.ai_labels} />

        {paper.abstract && (
          <div style={{ marginTop: 16 }}>
            <b style={{ fontSize: 13 }}>Abstract</b>
            <p style={{ fontSize: 13, lineHeight: 1.7, color: '#444', marginTop: 8 }}>{paper.abstract}</p>
          </div>
        )}

        <p style={{ fontSize: 13, marginTop: 16, marginBottom: 0 }}>
          <a href={link.href} target="_blank" rel="noreferrer" style={{ color: '#1a6a8a' }}>
            {link.label} ↗
          </a>
          {paper.doi && (
            <span style={{ color: '#999', marginLeft: 12, fontSize: 12 }}>DOI: {paper.doi}</span>
          )}
        </p>
      </div>
    </div>
  )
}

function Tag({ label, color = '#374151', bg = '#e5e7eb' }) {
  return (
    <span style={{ background: bg, color, padding: '2px 10px', borderRadius: 12, fontSize: 12 }}>
      {label}
    </span>
  )
}
