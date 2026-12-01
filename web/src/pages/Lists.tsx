// Past councils, and the decision log.

import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import type { CouncilSummary, Decision } from '../api/types'
import { useBackend } from '../backend'
import { StatusBadge } from '../components/bits'
import { currentDecisions, historyOf } from '../decisions'
import { money, when } from '../format'

export function CouncilsPage() {
  const { backend } = useBackend()
  const [councils, setCouncils] = useState<CouncilSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    backend.listCouncils().then(setCouncils).catch((e: Error) => setError(e.message))
  }, [backend])

  return (
    <>
      <div className="page-head">
        <div><h1>Councils</h1><p>Every question you have put to the council, newest first.</p></div>
        <Link to="/"><button className="primary">New council</button></Link>
      </div>
      {error && <p className="error">{error}</p>}
      <section className="card">
        {councils === null ? <p className="muted">Loading…</p> : councils.length === 0 ? (
          <div className="empty">No councils yet. <Link to="/">Convene the first one.</Link></div>
        ) : (
          <ul className="list">
            {councils.map((c) => (
              <li key={c.id}>
                <div className="grow">
                  <Link to={`/councils/${c.id}`} className="title">{c.question}</Link>
                  <span className="small muted">{when(c.created_at)} · {c.live ? 'live' : 'no cost'} · {money(c.cost_usd)}</span>
                </div>
                <StatusBadge status={c.status} />
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}

export function DecisionsPage() {
  const { backend } = useBackend()
  const [params, setParams] = useSearchParams()
  const focus = params.get('history') ?? undefined
  const [all, setAll] = useState<Decision[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    backend.decisions().then(setAll).catch((e: Error) => setError(e.message))
  }, [backend])

  // Real and rehearsal decisions are separate logs with their own numbering.
  const real = (all ?? []).filter((d) => !d.rehearsal)
  const rehearsal = (all ?? []).filter((d) => d.rehearsal)
  const pool = params.get('log') === 'rehearsal' ? rehearsal : real
  const shown = all === null ? null : focus ? historyOf(pool, focus) : currentDecisions(real)
  const revisedBy = new Map(pool.filter((d) => d.revises).map((d) => [d.revises as string, d.decision_id]))

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{focus ? <>History of {focus}</> : 'Decisions'}</h1>
          <p>{focus
            ? 'This decision and everything it replaced, newest first. Only the first is in force.'
            : 'Decisions in force, newest first. Every new council receives these in its brief.'}</p>
        </div>
        {focus && <button onClick={() => setParams({})}>All current decisions</button>}
      </div>
      {error && <p className="error">{error}</p>}
      <section className="card">
        {shown === null ? <p className="muted">Loading…</p> : shown.length === 0 ? (
          <div className="empty">No decisions yet. They appear here when you record one after a council.</div>
        ) : (
          <ul className="list">
            {shown.map((d) => (
              <li key={d.decision_id} style={{ alignItems: 'flex-start' }}>
                <span className="badge mono">{d.decision_id}</span>
                <div className="grow">
                  <span className="title">{d.decision}</span>
                  {d.reason && <div className="small">Why: {d.reason}</div>}
                  <div className="small muted" style={{ marginTop: 4 }}>
                    {when(d.decided_at)}
                    {d.council_id && <> · from <Link to={`/councils/${d.council_id}`}>the council</Link> on “{d.question}”</>}
                    {!focus && d.revises && <> · <button className="link small" onClick={() => setParams({ history: d.decision_id })}>history</button></>}
                  </div>
                </div>
                {revisedBy.has(d.decision_id)
                  ? <span className="badge">replaced by {revisedBy.get(d.decision_id)}</span>
                  : <span className="badge ok">in force</span>}
              </li>
            ))}
          </ul>
        )}
      </section>
      {!focus && rehearsal.length > 0 && (
        <details className="card" style={{ marginTop: 16 }}>
          <summary>Rehearsal decisions ({currentDecisions(rehearsal).length})</summary>
          <p className="small muted">Made on rehearsal councils with stand-in members. Kept apart: they never reach a real council’s brief.</p>
          <ul className="list">
            {currentDecisions(rehearsal).map((d) => (
              <li key={`r-${d.decision_id}`}>
                <span className="badge mono">{d.decision_id}</span>
                <div className="grow">
                  <span className="title">{d.decision}</span>
                  <div className="small muted">{when(d.decided_at)} · on “{d.question}”</div>
                </div>
                <span className="badge warn">rehearsal</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  )
}
