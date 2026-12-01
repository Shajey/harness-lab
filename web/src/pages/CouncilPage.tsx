// One council: progress, the decision brief, deciding, the members, and what happened.

import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { Council, TraceEvent } from '../api/types'
import { useBackend } from '../backend'
import { Prose, StatusBadge } from '../components/bits'
import { money, when } from '../format'
import { DecidePanel, DecidedCard, DecisionBrief, MemberColumns, NextStep, PhaseTracker } from '../components/CouncilParts'

export const POLL_MS = 800

export default function CouncilPage() {
  const { id = '' } = useParams()
  const { backend, refreshConfig } = useBackend()
  const [council, setCouncil] = useState<Council | null>(null)
  const [error, setError] = useState<string | null>(null)
  const decideRef = useRef<HTMLDivElement>(null)
  const [decideVisible, setDecideVisible] = useState(false)

  const load = useCallback(async () => {
    try {
      setCouncil(await backend.getCouncil(id))
      setError(null)
    } catch (e) {
      setError((e as Error).message)
    }
  }, [backend, id])

  // Fetching from the harness is the external system this effect syncs with.
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { load() }, [load])

  // While members are working, ask for updates; stop once the round has finished.
  const running = council?.status === 'running'
  useEffect(() => {
    if (!running) return
    const timer = setInterval(load, POLL_MS)
    return () => clearInterval(timer)
  }, [running, load])

  // Show the "your turn" bar at the bottom only while the decide panel is off screen.
  const awaiting = council?.status === 'awaiting_decision'
  useEffect(() => {
    const panel = decideRef.current
    if (!awaiting || !panel || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(([entry]) => setDecideVisible(entry.isIntersecting))
    observer.observe(panel)
    return () => observer.disconnect()
  }, [awaiting])

  const goToDecision = () => {
    decideRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    decideRef.current?.querySelector<HTMLElement>('input, button')?.focus({ preventScroll: true })
  }

  if (error && !council) return <p className="error">Could not load this council: {error}</p>
  if (!council) return <p className="muted">Loading…</p>

  const afterDecision = async () => { await load(); await refreshConfig() }

  return (
    <>
      <div className="page-head">
        <div style={{ minWidth: 0 }}>
          <p className="small muted" style={{ marginTop: 0 }}><Link to="/councils">Councils</Link> / <span className="mono">{council.id}</span></p>
          <h1>{council.question}</h1>
          <p className="small">
            {when(council.created_at)} · {council.live ? 'Live' : 'No cost run'} · Cost so far {money(council.cost_usd)}
          </p>
        </div>
        <StatusBadge status={council.status} />
      </div>

      {!council.live && (
        <p className="notice small" role="note" style={{ marginTop: 0 }}>
          <strong>Rehearsal council.</strong> The members are stand-ins with a fixed script and did not read
          your question. Everything below shows how a council works, not real advice.
        </p>
      )}
      <PhaseTracker council={council} />
      <NextStep council={council} onGoToDecision={goToDecision} />

      {(council.synthesis || council.synthesis_text) && (
        <>
          <div className="section-title"><h2>Decision brief</h2><span className="muted small">written by the chair, checked by the harness</span></div>
          <section className="card" aria-label="Decision brief">
            {council.synthesis
              ? <DecisionBrief synthesis={council.synthesis} members={council.members} />
              : <><p className="notice small">This engine returns the chair’s brief as text, so points cannot be checked automatically.</p><Prose text={council.synthesis_text ?? ''} /></>}
          </section>
        </>
      )}

      {council.status === 'awaiting_decision' && (
        <div ref={decideRef} id="decide" style={{ marginTop: 16, scrollMarginTop: 80 }}>
          <DecidePanel council={council} onDone={afterDecision} />
        </div>
      )}
      {awaiting && !decideVisible && (
        <div className="sticky-turn" role="region" aria-label="Your turn">
          <span><strong>Your turn:</strong> the council is waiting for your decision.</span>
          <button className="primary" onClick={goToDecision}>Decide now</button>
        </div>
      )}
      {council.decision && <div style={{ marginTop: 16 }}><DecidedCard decision={council.decision} /></div>}

      <div className="section-title"><h2>Members</h2><span className="muted small">each answered alone first; critiques saw the others only as “Member A/B”</span></div>
      <MemberColumns council={council} />

      <div className="section-title"><h2>What happened</h2></div>
      <section className="card stack">
        <details>
          <summary>The brief every member received</summary>
          <pre className="brief-text">{council.brief}</pre>
        </details>
        <Timeline id={council.id} refreshKey={`${council.status}-${Object.keys(council.answers).length}-${Object.keys(council.critiques).length}`} />
      </section>
    </>
  )
}

function Timeline({ id, refreshKey }: { id: string; refreshKey: string }) {
  const { backend } = useBackend()
  const [events, setEvents] = useState<TraceEvent[]>([])
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (!open) return
    backend.trace(id).then(setEvents).catch(() => setEvents([]))
  }, [backend, id, open, refreshKey])

  return (
    <details onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary>Timeline from the trace ({open ? events.length : '…'} events)</summary>
      {events.length === 0 ? <p className="muted small">No events yet.</p> : (
        <ol className="timeline">
          {events.map((e) => (
            <li key={e.seq}>
              <span className="seq">{e.seq}</span>
              <span className="time">{e.time.slice(11, 19)}</span>
              <span className="ev">{e.summary}</span>
              <span className="mono small muted">{e.cost_usd ? money(e.cost_usd) : ''}</span>
            </li>
          ))}
        </ol>
      )}
    </details>
  )
}
