// The pieces of the council screen: progress, members, the decision brief, deciding.

import { useEffect, useState } from 'react'
import type { Council, Decision, MemberInfo, Phase, QuoteCheck, Synthesis } from '../api/types'
import { seatClass, useBackend } from '../backend'
import { currentDecisions } from '../decisions'
import { when } from '../format'
import { currentPhase } from '../phase'
import { Prose, SourceChip, SourceChips } from './bits'

// --- Progress ---------------------------------------------------------------------------

const PHASES: Array<[Phase, string]> = [
  ['brief', 'Brief'],
  ['answers', 'Answers'],
  ['critiques', 'Critique'],
  ['synthesis', 'Synthesis'],
  ['decision', 'Your decision'],
]

export function PhaseTracker({ council }: { council: Council }) {
  const phases = PHASES.filter(([p]) => council.critique || p !== 'critiques')
  const finished = ['decided', 'closed'].includes(council.status)
  const current = currentPhase(council)
  const at = phases.findIndex(([p]) => p === current)
  return (
    <div className="phases" role="list" aria-label="Council progress">
      {phases.map(([phase, label], i) => {
        const state = finished || i < at ? 'done' : i === at ? 'current' : ''
        return (
          <div key={phase} role="listitem" className={`phase ${state}`}
               aria-current={state === 'current' ? 'step' : undefined}>
            {label}
          </div>
        )
      })}
    </div>
  )
}

// --- Members side by side ---------------------------------------------------------------

export function MemberColumns({ council }: { council: Council }) {
  return (
    <div className="grid-2">
      {council.members.map((m) => {
        const answer = council.answers[m.name]
        const critique = council.critiques[m.name]
        const running = council.status === 'running'
        return (
          <section key={m.name} className={`card member-col ${seatClass(m.name, council.members)}`}
                   aria-label={`${m.name}'s contribution`}>
            <h3><SourceChip name={m.name} members={council.members} /> <span className="muted small mono">{council.live ? m.model : 'stand-in'}</span></h3>
            <div className="card-body">
              {answer ? <Prose text={answer} /> : running ? <Waiting text="Writing an answer, alone" /> : <p className="waiting">No answer.</p>}
              {council.critique && (
                <div className="critique">
                  <h4>Critique of the others (seen anonymously)</h4>
                  {critique ? <Prose text={critique} /> : running && answer ? <Waiting text="Waiting for every answer first" /> : <p className="waiting">—</p>}
                </div>
              )}
            </div>
          </section>
        )
      })}
    </div>
  )
}

function Waiting({ text }: { text: string }) {
  return (
    <div aria-busy="true">
      <p className="waiting">{text}…</p>
      <div className="skeleton" style={{ width: '90%' }} />
      <div className="skeleton" style={{ width: '70%' }} />
    </div>
  )
}

// --- The decision brief -----------------------------------------------------------------

export function DecisionBrief({ synthesis, members }: { synthesis: Synthesis; members: MemberInfo[] }) {
  const s = synthesis
  return (
    <div>
      <div className="brief-summary"><Prose text={s.summary} /></div>

      {s.agreements.length > 0 && (
        <div className="brief-block">
          <h3>Where members agree</h3>
          {s.agreements.map((p, i) => (
            <div className="point" key={i}>
              <div>{p.text} <SourceChips names={p.sources} members={members} /></div>
              {p.checks.map((c, j) => <Evidence key={j} check={c} />)}
            </div>
          ))}
        </div>
      )}

      {s.disagreements.length > 0 && (
        <div className="brief-block">
          <h3>Where members disagree</h3>
          {s.disagreements.map((d, i) => (
            <div className="point" key={i}>
              <strong>{d.point}</strong>
              <div className="positions">
                {d.positions.map((p, j) => (
                  <div key={j} className={`position ${seatClass(p.member, members)}`}>
                    <SourceChip name={p.member} members={members} />
                    <div>{p.position}</div>
                    {p.check && <Evidence check={p.check} hideMember />}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {s.options.length > 0 && (
        <div className="brief-block">
          <h3>Options</h3>
          <div className="options">
            {s.options.map((o, i) => (
              <div key={i} className={`option ${s.recommended_option === i + 1 ? 'recommended' : ''}`}>
                {s.recommended_option === i + 1 && <span className="badge accent rec-flag">Chair recommends</span>}
                <h4><span className="num">{i + 1}</span>{o.title}</h4>
                <SourceChips names={o.sources} members={members} />
                {o.description && <p className="small muted" style={{ marginTop: 8 }}>{o.description}</p>}
                <ul>
                  {o.pros.map((p, j) => <li key={`p${j}`} className="pro">{p}</li>)}
                  {o.cons.map((c, j) => <li key={`c${j}`} className="con">{c}</li>)}
                </ul>
              </div>
            ))}
          </div>
          {s.recommended_option && (
            <div className="recommendation">
              <strong>Chair's recommendation: option {s.recommended_option}.</strong> {s.reasoning}
              {s.would_change_if && <div className="small" style={{ marginTop: 6 }}>Would change if: {s.would_change_if}</div>}
            </div>
          )}
        </div>
      )}

      {s.open_questions.length > 0 && (
        <div className="brief-block">
          <h3>Open questions for you</h3>
          <ul>{s.open_questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
        </div>
      )}

      {s.chair_additions.length > 0 && (
        <div className="brief-block">
          <h3>The chair's own points (from no member)</h3>
          <div className="chair-points"><ul>{s.chair_additions.map((a, i) => <li key={i}>{a}</li>)}</ul></div>
        </div>
      )}

      <Provenance synthesis={s} />
    </div>
  )
}

function Evidence({ check, hideMember }: { check: QuoteCheck; hideMember?: boolean }) {
  return (
    <span className="evidence">
      {!hideMember && <>{check.member}: </>}<q>{check.quote}</q>{' '}
      {check.verified
        ? <span className="badge ok" title="Found word for word in this member's own text">verified</span>
        : <span className="unverified" title="Not found in this member's text: check it">not found</span>}
    </span>
  )
}

export function Provenance({ synthesis }: { synthesis: Synthesis }) {
  const { verified, total, unknown_labels } = synthesis.provenance
  const all = total > 0 && verified === total
  return (
    <div className="provenance">
      <span className={`badge ${all ? 'ok' : total === 0 ? '' : 'warn'}`}>
        Provenance: {verified} of {total} quotes verified
      </span>
      <span className="muted">
        {all ? 'Every quoted point was found in the member’s own words.'
          : total === 0 ? 'The chair gave no quotes to check.'
          : 'Points marked “not found” could not be matched to the member’s text. Check them before relying on them.'}
      </span>
      {unknown_labels.length > 0 && <span className="badge bad">Unknown members cited: {unknown_labels.join(', ')}</span>}
    </div>
  )
}

// --- Deciding ---------------------------------------------------------------------------

export function DecidePanel({ council, onDone }: { council: Council; onDone: () => void }) {
  const { backend } = useBackend()
  const options = council.synthesis?.options ?? []
  const [choice, setChoice] = useState<string>(
    council.synthesis?.recommended_option ? String(council.synthesis.recommended_option) : options.length ? '1' : 'own',
  )
  const [own, setOwn] = useState('')
  const [reason, setReason] = useState('')
  const [revises, setRevises] = useState('')
  const [current, setCurrent] = useState<Decision[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // Only decisions of the same kind can be revised: rehearsal with rehearsal, real with real.
    backend.decisions()
      .then((all) => {
        const rehearsal = backend.kind === 'server' && !council.live
        setCurrent(currentDecisions(all.filter((d) => Boolean(d.rehearsal) === rehearsal)))
      })
      .catch(() => setCurrent([]))
  }, [backend, council.live])

  const ready = (choice === 'own' ? own.trim().length > 0 : true) && reason.trim().length > 0

  async function record() {
    setBusy(true)
    setError(null)
    try {
      const base = { reason: reason.trim(), revises: revises || undefined }
      await backend.decide(council.id, choice === 'own' ? { ...base, text: own.trim() } : { ...base, option: Number(choice) })
      onDone()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function close() {
    setBusy(true)
    try {
      await backend.closeCouncil(council.id)
      onDone()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card decide" aria-label="Your decision">
      <h2>Your decision</h2>
      <p className="muted small" style={{ marginTop: 4 }}>
        The council advises; you decide. Nothing is recorded until you press Record.
        {!council.live && ' This is a rehearsal, so the decision goes into the rehearsal log and never reaches a real council.'}
      </p>
      <div role="radiogroup" aria-label="Choose an option" style={{ marginTop: 12 }}>
        {options.map((o, i) => (
          <label key={i} className={`choice ${choice === String(i + 1) ? 'selected' : ''}`}>
            <input type="radio" name="choice" value={i + 1} checked={choice === String(i + 1)} onChange={() => setChoice(String(i + 1))} />
            <span><strong>{i + 1}. {o.title}</strong> <SourceChips names={o.sources} members={council.members} /></span>
          </label>
        ))}
        <label className={`choice ${choice === 'own' ? 'selected' : ''}`}>
          <input type="radio" name="choice" value="own" checked={choice === 'own'} onChange={() => setChoice('own')} />
          <span style={{ flex: 1 }}>
            <strong>{options.length ? 'Something else, in my own words' : 'My decision, in my own words'}</strong>
            {choice === 'own' && (
              <input type="text" aria-label="Your decision" style={{ marginTop: 8 }} value={own}
                     onChange={(e) => setOwn(e.target.value)} placeholder="What did you decide?" autoFocus />
            )}
          </span>
        </label>
      </div>
      <label className="field" style={{ marginTop: 12 }}>
        <span>Why</span>
        <input type="text" value={reason} onChange={(e) => setReason(e.target.value)}
               placeholder="One line. Later councils will see this reason." />
      </label>
      {current.length > 0 && (
        <label className="field">
          <span>Does this replace an earlier decision?</span>
          <select value={revises} onChange={(e) => setRevises(e.target.value)} aria-label="Replaces an earlier decision">
            <option value="">No, it is a new decision</option>
            {current.map((d) => <option key={d.decision_id} value={d.decision_id}>{d.decision_id}: {d.decision}</option>)}
          </select>
          <small>The earlier decision stays in the log as history, marked as replaced.</small>
        </label>
      )}
      {error && <p className="error">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={!ready || busy} onClick={record}>Record decision</button>
        <button disabled={busy} onClick={close}>Not now, close without deciding</button>
      </div>
    </section>
  )
}

export function DecidedCard({ decision }: { decision: Decision }) {
  return (
    <section className="card decided" aria-label="Recorded decision">
      <div className="actions" style={{ justifyContent: 'space-between' }}>
        <h2>Decided: {decision.decision}</h2>
        <span className="badge ok">{decision.decision_id} · {when(decision.decided_at)}</span>
      </div>
      {decision.reason && <p style={{ marginTop: 8 }}>Why: {decision.reason}</p>}
      <p className="small muted">
        {decision.revises ? <>Replaces {decision.revises}, which stays in the log as history. </> : null}
        Later councils will receive this decision in their brief.
      </p>
    </section>
  )
}

// --- What happens next ------------------------------------------------------------------

/**
 * One plain sentence at the top of the page saying whose turn it is. Shajey should never
 * have to scroll to find out whether to wait, read, or decide.
 */
export function NextStep({ council, onGoToDecision }: { council: Council; onGoToDecision: () => void }) {
  const n = council.members.length
  const answers = Object.keys(council.answers).length
  const critiques = Object.keys(council.critiques).length
  const phase = currentPhase(council)

  if (council.status === 'running') {
    const doing =
      phase === 'brief' ? 'Sending the same brief to every member.'
        : phase === 'answers' ? `Members are answering, each on their own (${answers} of ${n} in).`
          : phase === 'critiques' ? `Members are critiquing each other’s answers (${critiques} of ${n} in).`
            : 'The chair is writing the decision brief.'
    return (
      <div className="next-step working" role="status" aria-live="polite">
        <span className="spinner" aria-hidden="true" />
        <div>
          <strong>The council is working. You don’t need to do anything yet.</strong>
          <div className="small">{doing} When it finishes, this banner will tell you it is your turn.</div>
        </div>
      </div>
    )
  }
  if (council.status === 'awaiting_decision') {
    return (
      <div className="next-step yours" role="status" aria-live="polite">
        <span className="step-icon" aria-hidden="true">→</span>
        <div>
          <strong>Your turn: the council has finished.</strong>
          <div className="small">Read the decision brief below, then record your decision (or close without deciding).</div>
        </div>
        <button className="primary" onClick={onGoToDecision}>Go to my decision</button>
      </div>
    )
  }
  if (council.status === 'decided' && council.decision) {
    return (
      <div className="next-step done" role="status">
        <span className="step-icon" aria-hidden="true">✓</span>
        <div>
          <strong>Done. You decided: {council.decision.decision}</strong>
          <div className="small">Recorded as {council.decision.decision_id}. Every later council will see it.</div>
        </div>
      </div>
    )
  }
  if (council.status === 'closed') {
    return (
      <div className="next-step" role="status">
        <div><strong>Closed without a decision.</strong><div className="small">Nothing was recorded.</div></div>
      </div>
    )
  }
  return (
    <div className="next-step stopped" role="status">
      <div>
        <strong>This council stopped before it finished.</strong>
        <div className="small">{council.stopped_reason ?? 'See the timeline below for what happened.'}</div>
      </div>
    </div>
  )
}
