import { useEffect, useState } from 'react'
import DashboardPage from './pages/DashboardPage'
import SearchPage    from './pages/SearchPage'
import { useLocation, linkHandler, navigate } from './router'

const NAV = [
  { path: '/',       label: 'Dashboard', icon: 'fa-chart-bar' },
  { path: '/search', label: 'Search',    icon: 'fa-search' },
]

// Below this width the template shows the sidebar as an overlay (main.css "large").
const narrowMedia = window.matchMedia('(max-width: 1280px)')

/**
 * Sidebar open/closed state. Replaces the template's jQuery main.js, which ran
 * before React rendered and so never attached to #sidebar: open by default on
 * wide screens, collapsed by default on narrow ones.
 */
function useSidebar() {
  const [narrow, setNarrow] = useState(narrowMedia.matches)
  const [open,   setOpen]   = useState(!narrowMedia.matches)

  useEffect(() => {
    const onChange = e => { setNarrow(e.matches); setOpen(!e.matches) }
    narrowMedia.addEventListener('change', onChange)
    return () => narrowMedia.removeEventListener('change', onChange)
  }, [])

  // The template keeps transitions off until this class is removed after load.
  useEffect(() => {
    const t = setTimeout(() => document.body.classList.remove('is-preload'), 100)
    return () => clearTimeout(t)
  }, [])

  return { narrow, open, setOpen }
}

export default function App() {
  const { path, search } = useLocation()
  const page = NAV.find(n => n.path !== '/' && path.startsWith(n.path))?.path || '/'

  // The labeled-papers page became the AI label filters on Search: keep old links working.
  useEffect(() => {
    if (path.startsWith('/labels')) {
      const f = new URLSearchParams(search).get('f')
      navigate(f ? `/search?lab=${f}` : '/search', { replace: true })
    }
  }, [path, search])

  const sidebar = useSidebar()
  const closeIfNarrow = () => { if (sidebar.narrow) sidebar.setOpen(false) }

  useEffect(() => {
    document.title = page === '/search' ? 'Search — LitScope' : 'LitScope — IS Literature Search'
  }, [page])

  return (
    <div id="wrapper">

      {/* Main Content — tapping it dismisses the overlay sidebar on narrow screens */}
      <div id="main" onClick={sidebar.open ? closeIfNarrow : undefined}>
        <div className="inner">

          {/* Header */}
          <header id="header">
            <a href="/" className="logo" onClick={linkHandler('/')}>
              <strong>LitScope</strong> — IS Literature Explorer
            </a>
          </header>

          {/* Page Content */}
          {page === '/'       && <DashboardPage />}
          {page === '/search' && <SearchPage />}

        </div>
      </div>

      {/* Sidebar */}
      <div id="sidebar" className={sidebar.open ? '' : 'inactive'}>
        <div className="inner">

          {/* Navigation */}
          <nav id="menu">
            <header className="major">
              <h2>Menu</h2>
            </header>
            <ul>
              {NAV.map(n => (
                <li key={n.path}>
                  <a
                    href={n.path}
                    onClick={linkHandler(n.path, closeIfNarrow)}
                    aria-current={page === n.path ? 'page' : undefined}
                    style={{ fontWeight: page === n.path ? 700 : 'normal' }}
                  >
                    <span className={`icon solid ${n.icon}`} style={{ marginRight: 8 }} />
                    {n.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>

        </div>
        <a
          href="#sidebar"
          className="toggle"
          aria-label={sidebar.open ? 'Hide menu' : 'Show menu'}
          aria-expanded={sidebar.open}
          onClick={e => { e.preventDefault(); sidebar.setOpen(v => !v) }}
        >
          Toggle
        </a>
      </div>

    </div>
  )
}
