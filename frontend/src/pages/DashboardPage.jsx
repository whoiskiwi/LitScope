import { useEffect, useState } from 'react'
import { fetchStats } from '../api'
import { navigate, linkHandler } from '../router'
import StatCard      from '../components/StatCard'

const ACCENT = '#1a6a8a'

function searchUrl(q) {
  return `/search?${new URLSearchParams({ q })}`
}

function QuickSearch() {
  const [q, setQ] = useState('')
  return (
    <form
      role="search"
      onSubmit={e => { e.preventDefault(); if (q.trim()) navigate(searchUrl(q.trim())) }}
      style={{ display: 'flex', gap: 8, maxWidth: 640, margin: '0 0 12px' }}
    >
      <input
        type="text"
        value={q}
        onChange={e => setQ(e.target.value)}
        aria-label="Search query"
        placeholder="e.g. Why do employees resist mandatory enterprise systems?"
        style={{ flex: 1, padding: '10px 14px', fontSize: 15, borderRadius: 6, border: '1px solid #ccc', height: 'auto', lineHeight: 1.4 }}
      />
      <button type="submit" className="btn-plain btn-primary" disabled={!q.trim()}>Search</button>
    </form>
  )
}

function Panel({ title, children }) {
  return (
    <div style={{ flex: '1 1 340px', background: '#fff', borderRadius: 8, padding: 20, boxShadow: '0 1px 4px rgba(0,0,0,0.08)' }}>
      <h3 style={{ marginTop: 0, fontSize: '1em' }}>{title}</h3>
      {children}
    </div>
  )
}

export default function DashboardPage() {
  const [stats, setStats] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    fetchStats().then(setStats).catch(e => setError(e.message))
  }, [])

  return (
    <div>

      {/* Hero */}
      <div style={{ marginBottom: 40, paddingBottom: 36, borderBottom: '1px solid #e8e8e8' }}>
        <h1 style={{ fontSize: '2.2rem', lineHeight: 1.2, margin: '0 0 12px' }}>
          Find the Right IS Literature, Faster.
        </h1>
        <p style={{ fontSize: '0.75rem', letterSpacing: '0.12em', color: '#e05a4e',
          textTransform: 'uppercase', fontWeight: 600, margin: '0 0 20px' }}>
          Focused on Information Systems
        </p>
        <p style={{ color: '#555', lineHeight: 1.8, margin: '0 0 20px', maxWidth: 820 }}>
          LitScope indexes {stats ? <strong>{stats.total.toLocaleString()} papers</strong> : 'thousands of papers'} across
          the AIS Senior Scholars' Basket of 8 — MISQ, ISR, JMIS, EJIS, ISJ, JAIS, JIT, and JSIS — and lets you search
          by theory, topic, or natural-language question. Semantic search understands IS terminology, so you can
          find TAM studies, UTAUT papers, or privacy-calculus research in seconds instead of sifting through
          keyword matches.
        </p>
        <p style={{ color: '#555', lineHeight: 1.8, margin: '0 0 24px', maxWidth: 820 }}>
          Papers from MISQ, ISR and JMIS are also classified by the <strong>behavioral theories</strong> they use,
          so you can see the field's most-used theories and jump straight to the studies behind them.
        </p>
        <QuickSearch />
        <p style={{ color: '#888', fontSize: 13, margin: 0 }}>
          Or <a href="/search" onClick={linkHandler('/search')}>browse by research angle</a>.
        </p>
      </div>

      {error && (
        <p style={{ color: '#c62828' }}>Statistics are unavailable right now: {error}</p>
      )}
      {!stats && !error && <p style={{ color: '#888' }}>Loading statistics…</p>}

      {stats && (
        <>
          {/* Key numbers */}
          <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', marginBottom: 24 }}>
            <StatCard label="Papers indexed" value={stats.total.toLocaleString()} color={ACCENT} />
            <StatCard label="Journals" value={stats.by_platform.length} color={ACCENT} />
          </div>

          {/* Theories */}
          {stats.top_theories.length > 0 && (
            <Panel title="Most-used behavioral theories">
              <p style={{ fontSize: 13, color: '#888', margin: '-8px 0 8px' }}>
                Among classified papers. Click a theory to search for it.
              </p>
              {stats.top_theories.map(t => (
                <a
                  key={t.theory}
                  href={searchUrl(t.theory)}
                  onClick={linkHandler(searchUrl(t.theory))}
                  className="card-link"
                  style={{ display: 'flex', justifyContent: 'space-between',
                    padding: '6px 0', borderBottom: '1px solid #f0f0f0' }}
                >
                  <span>{t.theory}</span>
                  <span style={{ fontWeight: 600, color: ACCENT }}>{t.count}</span>
                </a>
              ))}
            </Panel>
          )}
        </>
      )}
    </div>
  )
}
