import { useEffect, useState } from 'react'
import { fetchStats } from '../api'
import { linkHandler } from '../router'

const ACCENT = '#e05a4e'

function Card({ step, title, tagline, children }) {
  return (
    <div style={{
      flex: '1 1 320px', minWidth: 0, border: '1px solid #e7e7e7', borderRadius: 10,
      padding: '22px 24px', background: '#fff',
    }}>
      <p style={{
        fontSize: '0.72rem', letterSpacing: '0.1em', color: ACCENT, textTransform: 'uppercase',
        fontWeight: 700, margin: '0 0 10px',
      }}>{step}</p>
      <h2 style={{ fontSize: '1.15rem', margin: '0 0 6px' }}>{title}</h2>
      <p style={{ color: '#222', fontWeight: 600, margin: '0 0 12px' }}>{tagline}</p>
      <p style={{ color: '#555', lineHeight: 1.75, margin: 0, fontSize: '0.92rem' }}>{children}</p>
    </div>
  )
}

export default function DashboardPage() {
  const [stats, setStats] = useState(null)

  useEffect(() => {
    fetchStats().then(setStats).catch(() => {})
  }, [])

  const total = stats ? stats.total.toLocaleString() : 'thousands of'

  return (
    <div>
      <h1 style={{ fontSize: '2.2rem', lineHeight: 1.2, margin: '0 0 12px' }}>
        Find the Right IS Literature, Faster.
      </h1>
      <p style={{ fontSize: '0.75rem', letterSpacing: '0.12em', color: ACCENT,
        textTransform: 'uppercase', fontWeight: 600, margin: '0 0 20px' }}>
        Focused on Information Systems
      </p>
      <p style={{ color: '#555', lineHeight: 1.8, margin: '0 0 28px', maxWidth: 820 }}>
        LitScope indexes <strong>{total} papers</strong> across the AIS Senior Scholars' Basket of 8 —
        MISQ, ISR, JMIS, EJIS, ISJ, JAIS, JIT, and JSIS. It gives you two complementary ways to find
        what you need: <strong>search by meaning</strong>, and <strong>filter by research features</strong>.
      </p>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, maxWidth: 900, margin: '0 0 24px' }}>
        <Card
          step="① Semantic Search"
          title="Search by meaning, not keywords"
          tagline="Ask a question. Name a theory. Describe an idea."
        >
          A <strong>bge-large embedding model fine-tuned on IS literature</strong> reads your query for
          what it <em>means</em>, not the exact words. Search <em>“technology acceptance”</em> and it also
          surfaces TAM, UTAUT, and perceived-ease-of-use studies that share none of those terms — ranked
          by relevance in seconds, instead of scrolling through keyword matches.
        </Card>

        <Card
          step="② Feature Filters"
          title="Narrow by research angle"
          tagline="Topic · research tradition · research focus · application domain."
        >
          Every paper is auto-tagged across IS facets by a <strong>three-model LLM consensus</strong>,
          distilled into a fast classifier that labels the whole catalogue on the core facets. Stack
          filters — e.g. <em>healthcare</em> + <em>platforms</em> + <em>behavioral</em> — to carve the
          library down to the exact slice you want, then browse or search within it.
        </Card>
      </div>

      <p style={{ color: '#555', lineHeight: 1.8, margin: '0 0 22px', maxWidth: 820 }}>
        <strong>Better together:</strong> filter to a research area first, then run a semantic query inside
        it — or search broadly and tighten the results with feature filters afterwards.
      </p>

      <a
        href="/search"
        onClick={linkHandler('/search')}
        style={{
          display: 'inline-block', background: ACCENT, color: '#fff', textDecoration: 'none',
          fontWeight: 600, padding: '11px 22px', borderRadius: 8, fontSize: '0.95rem',
        }}
      >
        Start searching →
      </a>
    </div>
  )
}
