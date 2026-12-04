/**
 * router.js — Minimal client-side routing on the History API.
 *
 * The app has three pages, so a router library is unnecessary: the page is the path
 * ("/", "/search" or "/labels") and all search state lives in the query string, which makes
 * every search shareable, bookmarkable and reachable with the Back button.
 * Production hosting must rewrite unknown paths to /index.html (see vercel.json).
 */

import { useEffect, useState } from 'react'

const NAVIGATE_EVENT = 'litscope:navigate'

function currentLocation() {
  return { path: window.location.pathname, search: window.location.search }
}

/** Go to `to` (path + optional query). `replace` edits the current history entry. */
export function navigate(to, { replace = false } = {}) {
  if (to === window.location.pathname + window.location.search) return
  window.history[replace ? 'replaceState' : 'pushState'](null, '', to)
  window.dispatchEvent(new Event(NAVIGATE_EVENT))
}

/** Current { path, search }; re-renders on navigate() and on Back/Forward. */
export function useLocation() {
  const [location, setLocation] = useState(currentLocation)

  useEffect(() => {
    const update = () => setLocation(currentLocation())
    window.addEventListener('popstate', update)
    window.addEventListener(NAVIGATE_EVENT, update)
    return () => {
      window.removeEventListener('popstate', update)
      window.removeEventListener(NAVIGATE_EVENT, update)
    }
  }, [])

  return location
}

/** onClick handler for <a href> that navigates in-app but keeps ctrl/cmd-click working. */
export function linkHandler(to, onNavigate) {
  return e => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
    e.preventDefault()
    navigate(to)
    onNavigate?.()
  }
}
