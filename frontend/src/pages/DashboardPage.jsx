import { useEffect, useState } from 'react'
import { fetchStats } from '../api'

export default function DashboardPage() {
  const [stats, setStats] = useState(null)

  useEffect(() => {
    fetchStats().then(setStats).catch(() => {})
  }, [])

  return (
    <div>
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
    </div>
  )
}
