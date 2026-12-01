// Convene a council: the question, optional context, and what it may cost.

import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { Estimate } from '../api/types'
import { useBackend } from '../backend'
import { SourceChip } from '../components/bits'
import { money } from '../format'

const MAX_CONTEXT_CHARS = 60_000

export default function NewCouncil() {
  const { backend, config } = useBackend()
  const navigate = useNavigate()
  const [question, setQuestion] = useState('')
  const [context, setContext] = useState('')
  const [critique, setCritique] = useState(config.critique)
  const [live, setLive] = useState(false)
  const [estimate, setEstimate] = useState<Estimate | null>(null)
  // The cost confirmation applies to one exact setup; changing the setup clears it.
  const setupKey = `${live}-${critique}`
  const [confirmedFor, setConfirmedFor] = useState<string | null>(null)
  const confirmCost = confirmedFor === setupKey
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Re-estimate as the inputs change, after a short pause in typing.
  useEffect(() => {
    let cancelled = false
    const timer = setTimeout(() => {
      backend.estimate({ question, context, critique, live })
        .then((e) => { if (!cancelled) setEstimate(e) })
        .catch(() => { if (!cancelled) setEstimate(null) })
    }, 300)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [backend, question, context, critique, live])

  async function loadFile(file: File | undefined) {
    if (!file) return
    const text = await file.text()
    setContext(text.slice(0, MAX_CONTEXT_CHARS))
  }

  const tooLong = context.length > MAX_CONTEXT_CHARS
  const canSubmit = question.trim().length > 3 && !busy && !tooLong && (!live || confirmCost)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (!canSubmit) return
    setBusy(true)
    setError(null)
    try {
      const council = await backend.createCouncil({ question: question.trim(), context, critique, live })
      navigate(`/councils/${council.id}`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Convene the council</h1>
          <p>Ask once. Every member gets the same brief and answers alone, then they critique each other anonymously, and the chair writes one brief for you to decide from.</p>
        </div>
      </div>

      <div className="grid-2" style={{ gridTemplateColumns: 'minmax(0, 2fr) minmax(260px, 1fr)', alignItems: 'start' }}>
        <form className="card" onSubmit={submit} aria-label="New council">
          <label className="field">
            <span>Question</span>
            <textarea className="question" aria-label="Question" value={question} onChange={(e) => setQuestion(e.target.value)}
                      placeholder="For example: Should the harness store memory in SQLite or JSON?" autoFocus />
          </label>

          <label className="field">
            <span>Context (optional)</span>
            <textarea aria-label="Context" value={context} onChange={(e) => setContext(e.target.value)}
                      placeholder="Paste notes, a spec, or earlier discussion. Every member sees the same context." rows={5} />
            <small>
              Or load a text file: <input type="file" accept=".md,.txt,.markdown,.json,.toml,.py,.ts" onChange={(e) => loadFile(e.target.files?.[0])} aria-label="Load context from a file" />
              {' '}{context.length > 0 && `${context.length.toLocaleString()} characters.`}
              {' '}Never include passwords or API keys: the brief is sent to outside providers in live mode.
            </small>
            {tooLong && <p className="error">Context is limited to {MAX_CONTEXT_CHARS.toLocaleString()} characters.</p>}
          </label>

          {config.critique_optional && (
          <label className="toggle">
            <input type="checkbox" checked={critique} onChange={(e) => setCritique(e.target.checked)} />
            <span><strong>Cross-critique round</strong><span className="muted small">Each member reads the others’ answers, without names, and critiques them.</span></span>
          </label>
          )}

          <label className="toggle">
            <input type="checkbox" checked={live} disabled={!config.live_available} onChange={(e) => setLive(e.target.checked)} />
            <span>
              <strong>Ask the real models (live)</strong>
              <span className="muted small">
                {config.live_available ? 'Costs money. You confirm the worst case before anything is sent.' : config.live_blockers.join(' ')}
              </span>
            </span>
          </label>

          {live && estimate && (
            <label className="toggle notice">
              <input type="checkbox" checked={confirmCost} onChange={(e) => setConfirmedFor(e.target.checked ? setupKey : null)} />
              <span>I accept a cost of up to <strong>{money(estimate.worst_case_usd)}</strong> for this council ({estimate.calls} model calls). The usual cost is much lower.</span>
            </label>
          )}

          {error && <p className="error">{error}</p>}
          <div className="actions">
            <button className="primary" type="submit" disabled={!canSubmit}>{busy ? 'Convening…' : 'Convene the council'}</button>
            <span className="muted small">{live ? 'Live: real models, costs money' : 'Rehearsal: stand-in members, no cost'}</span>
          </div>
          {!live && <RehearsalNote liveAvailable={config.live_available} blockers={config.live_blockers} />}
        </form>

        <aside className="card" aria-label="Who is on the council">
          <h2>The council</h2>
          <ul className="list" style={{ marginTop: 8 }}>
            {config.members.map((m) => (
              <li key={m.name}><SourceChip name={m.name} members={config.members} /><span className="grow mono small muted">{m.model}</span></li>
            ))}
            <li><SourceChip name="chair" members={config.members} /><span className="grow mono small muted">{config.chair.model}</span></li>
          </ul>
          {estimate && (
            <div className="stack small" style={{ marginTop: 16 }}>
              <div>{estimate.calls} model calls in this round.</div>
              <div>Worst-case cost: <strong>{live ? money(estimate.worst_case_usd) : '$0 (not live)'}</strong></div>
              <div>{estimate.earlier_decisions} earlier decision{estimate.earlier_decisions === 1 ? '' : 's'} will be included in the brief.</div>
            </div>
          )}
          {!config.live_available && (
            <p className="small notice" style={{ marginTop: 16 }}>These are the real models, used only in live councils. In a rehearsal, stand-ins take their seats.</p>
          )}
          <p className="small muted" style={{ marginTop: 16 }}>Members and the chair are set in <span className="mono">config/</span>. Members critique each other without names, and the decision brief shows where every point came from.</p>
        </aside>
      </div>
    </>
  )
}

function RehearsalNote({ liveAvailable, blockers }: { liveAvailable: boolean; blockers: string[] }) {
  return (
    <div className="notice small" style={{ marginTop: 16 }} role="note">
      <strong>This will be a rehearsal.</strong> The members are stand-ins that follow a fixed
      script: they do not read your question, so their answers are placeholders, not advice.
      A rehearsal shows how a council runs (independent answers, anonymous critique, the
      chair’s brief, your decision) at no cost. Rehearsal decisions are kept apart from real ones.
      {liveAvailable ? (
        <div style={{ marginTop: 8 }}>For real answers, tick <em>Ask the real models (live)</em> above.</div>
      ) : (
        <div style={{ marginTop: 8 }}>
          For real answers: {blockers.join(' ')} For example, in a terminal:
          <pre className="brief-text" style={{ marginTop: 6 }}>{'export ANTHROPIC_API_KEY=…   # from your password manager\nexport OPENAI_API_KEY=…\nuv run council-web --live'}</pre>
        </div>
      )}
    </div>
  )
}
