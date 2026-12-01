// The app shell: picks a backend, then shows the header and the screens.

import { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { chooseBackend, type Backend } from './api/client'
import type { CouncilConfig } from './api/types'
import { BackendContext } from './backend'
import { money } from './format'
import CouncilPage from './pages/CouncilPage'
import { CouncilsPage, DecisionsPage } from './pages/Lists'
import NewCouncil from './pages/NewCouncil'

export function Shell({ backend }: { backend: Backend }) {
  const [config, setConfig] = useState<CouncilConfig | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refreshConfig = useCallback(async () => {
    try {
      setConfig(await backend.config())
    } catch (e) {
      setError((e as Error).message)
    }
  }, [backend])

  // Fetching from the harness is the external system this effect syncs with.
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { refreshConfig() }, [refreshConfig])

  // How many councils are waiting for Shajey, shown on the Councils tab.
  const location = useLocation()
  const [waiting, setWaiting] = useState(0)
  useEffect(() => {
    let cancelled = false
    const count = () => backend.listCouncils()
      .then((list) => { if (!cancelled) setWaiting(list.filter((c) => c.status === 'awaiting_decision').length) })
      .catch(() => {})
    count()
    const timer = setInterval(count, 4000)
    return () => { cancelled = true; clearInterval(timer) }
  }, [backend, location.pathname])

  if (error) return <main><p className="error">Could not reach the harness: {error}</p></main>
  if (!config) return <main><p className="muted">Connecting to the harness…</p></main>

  const { spent_usd, hard_cap_usd } = config.budget
  const used = Math.min(100, (spent_usd / hard_cap_usd) * 100)

  return (
    <BackendContext.Provider value={{ backend, config, refreshConfig }}>
      <header className="app-header">
        <Link to="/" className="brand"><img src="/favicon.svg" alt="" />Council</Link>
        <nav className="nav" aria-label="Main">
          <NavLink to="/" end>New council</NavLink>
          <NavLink to="/councils">
            Councils{waiting > 0 && <span className="count" title={`${waiting} waiting for your decision`} aria-label={`${waiting} waiting for your decision`}>{waiting}</span>}
          </NavLink>
          <NavLink to="/decisions">Decisions</NavLink>
        </nav>
        <div className="header-right">
          <ModeBadge kind={backend.kind} config={config} />
          <span className="budget" title="Spend across all providers, against the hard cap">
            Spent {money(spent_usd)} of {money(hard_cap_usd)}
            <span className="meter" aria-hidden="true"><div style={{ width: `${used}%` }} /></span>
          </span>
        </div>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<NewCouncil />} />
          <Route path="/councils" element={<CouncilsPage />} />
          <Route path="/councils/:id" element={<CouncilPage />} />
          <Route path="/decisions" element={<DecisionsPage />} />
          <Route path="*" element={<div className="empty">Page not found. <Link to="/">Start a council.</Link></div>} />
        </Routes>
      </main>
    </BackendContext.Provider>
  )
}

export default function App() {
  const [backend, setBackend] = useState<Backend | null>(null)
  useEffect(() => { chooseBackend().then(setBackend) }, [])
  if (!backend) return <main><p className="muted">Starting…</p></main>
  return <BrowserRouter><Shell backend={backend} /></BrowserRouter>
}

function ModeBadge({ kind, config }: { kind: Backend['kind']; config: CouncilConfig }) {
  if (kind === 'demo') {
    return <span className="badge warn" title="Simulated in the browser with canned text. Start the harness server for real councils.">Demo: canned text</span>
  }
  if (config.live_available) {
    return <span className="badge ok" title="Real models can be asked. Each live council shows its cost first.">Live ready</span>
  }
  return <span className="badge warn" title={config.live_blockers.join(' ')}>Rehearsal only: stand-in members</span>
}
