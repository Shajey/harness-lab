// A council simulated in the browser, for trying the app without the harness server.
//
// It follows the same contract as the server and moves through the same phases on a
// timer, so every screen can be seen and tested. All text is canned and labelled
// "(demo)". Nothing is sent anywhere and nothing costs money.

import { currentDecisions } from '../decisions'
import type { Backend } from './client'
import type {
  Council,
  CouncilConfig,
  CouncilSummary,
  Decision,
  Estimate,
  MemberInfo,
  NewCouncilRequest,
  Synthesis,
  TraceEvent,
} from './types'

const MEMBERS: MemberInfo[] = [
  { name: 'Claude', model: 'demo', provider: 'demo' },
  { name: 'ChatGPT', model: 'demo', provider: 'demo' },
]
const CHAIR: MemberInfo = { name: 'Chair', model: 'demo', provider: 'demo' }
const STORAGE_KEY = 'council-demo-decisions'

// Milliseconds each step takes, so progress is visible but quick.
export const DEMO_STEP_MS = { brief: 400, answer: 1100, critique: 900, synthesis: 1400 }

const ANSWERS: Record<string, string> = {
  Claude:
    '(demo) Start with the simplest option that can be reversed later. Simplicity keeps ' +
    'the design easy to inspect while real usage teaches us what matters.\n\n' +
    'The main risk is outgrowing it and paying for a migration. I would set a clear ' +
    'trigger for revisiting the choice, such as a size or speed limit.',
  ChatGPT:
    '(demo) Choose the more robust option now, because changing it later will be costly. ' +
    'Early structure prevents rework once real data depends on it.\n\n' +
    'The risk is effort spent on robustness we may never need, so keep the first ' +
    'version small even if the foundation is stronger.',
}

const CRITIQUES: Record<string, string> = {
  Claude:
    '(demo) I agree that the first version should stay small. I disagree that changing ' +
    'later is necessarily costly: a clean boundary makes it cheap. Every answer missed ' +
    'how we will measure success.',
  ChatGPT:
    '(demo) I agree that a revisit trigger is useful. I disagree that simplicity alone ' +
    'is enough, because data written today must still be readable tomorrow. I keep my ' +
    'recommendation.',
}

function demoSynthesis(): Synthesis {
  return {
    summary:
      '(demo) Both members want a small first version. They disagree on whether to invest ' +
      'in a stronger foundation now or later.',
    agreements: [
      {
        text: 'Keep the first version small.',
        sources: ['Claude', 'ChatGPT'],
        checks: [
          { member: 'Claude', quote: 'I agree that the first version should stay small.', verified: true },
          { member: 'ChatGPT', quote: 'keep the first version small', verified: true },
        ],
      },
    ],
    disagreements: [
      {
        point: 'How much structure to build now',
        positions: [
          {
            member: 'Claude',
            position: 'Start simple, with a clear trigger for revisiting.',
            check: { member: 'Claude', quote: 'Start with the simplest option that can be reversed later.', verified: true },
          },
          {
            member: 'ChatGPT',
            position: 'Build the stronger foundation now.',
            check: { member: 'ChatGPT', quote: 'robustness always pays for itself', verified: false },
          },
        ],
      },
    ],
    options: [
      {
        title: 'Simple first, with a revisit trigger',
        description: 'Ship the simplest version and agree now on the signal that forces a rethink.',
        pros: ['Fast to build and easy to inspect', 'Learning comes from real usage'],
        cons: ['A migration may be needed later'],
        sources: ['Claude'],
      },
      {
        title: 'Robust foundation, small surface',
        description: 'Invest in the storage layer now, but keep the visible features minimal.',
        pros: ['Avoids rework once data accumulates'],
        cons: ['Slower start', 'May build for needs that never come'],
        sources: ['ChatGPT'],
      },
      {
        title: 'Decide after measuring',
        description: 'Run both for a week on real questions and compare.',
        pros: ['Grounded in evidence'],
        cons: ['Costs a week'],
        sources: ['chair'],
      },
    ],
    recommended_option: 1,
    reasoning: '(demo) The two options are close, and the simple one teaches more, sooner.',
    would_change_if: 'Data written now had to stay readable for years.',
    open_questions: ['(demo) How soon would the larger version really be needed?'],
    chair_additions: ['(demo) Decide how success will be measured before building.'],
    provenance: { verified: 3, total: 4, unknown_labels: [] },
  }
}

function readDecisions(): Decision[] {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]') as Decision[]
  } catch {
    return []
  }
}

function writeDecisions(decisions: Decision[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(decisions))
  } catch {
    // storage unavailable (private window); decisions last for this page only
  }
}

export function slug(text: string): string {
  return (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).slice(0, 6).join('-') || 'untitled'
}

export function createDemoBackend(): Backend {
  const councils = new Map<string, Council>()
  const traces = new Map<string, TraceEvent[]>()
  let memoryDecisions = readDecisions()
  let counter = 0

  const log = (id: string, type: string, summary: string) => {
    const events = traces.get(id) ?? []
    events.push({ seq: events.length + 1, time: new Date().toISOString(), type, summary, cost_usd: 0 })
    traces.set(id, events)
  }

  const schedule = (council: Council) => {
    const steps: Array<[number, () => void]> = []
    let t = DEMO_STEP_MS.brief
    for (const m of council.members) {
      t += DEMO_STEP_MS.answer
      steps.push([t, () => {
        council.phase = 'answers'
        council.answers = { ...council.answers, [m.name]: ANSWERS[m.name] ?? '(demo) An answer.' }
        log(council.id, 'model_response', `<- answer from ${m.name}`)
      }])
    }
    if (council.critique) {
      for (const m of council.members) {
        t += DEMO_STEP_MS.critique
        steps.push([t, () => {
          council.phase = 'critiques'
          council.critiques = { ...council.critiques, [m.name]: CRITIQUES[m.name] ?? '(demo) A critique.' }
          log(council.id, 'model_response', `<- critique from ${m.name}`)
        }])
      }
    }
    t += DEMO_STEP_MS.synthesis
    steps.push([t, () => {
      council.phase = 'decision'
      council.synthesis = demoSynthesis()
      council.status = 'awaiting_decision'
      log(council.id, 'synthesis_checked', 'provenance: 3/4 quotes verified')
    }])
    for (const [delay, step] of steps) setTimeout(step, delay)
  }

  // A finished example council, so the decision brief can be seen without waiting.
  const exampleQuestion = 'Should the harness store memory in SQLite or JSON?'
  councils.set('example', {
    id: 'example',
    question: exampleQuestion,
    created_at: '2026-11-30T09:00:00.000Z',
    status: 'awaiting_decision',
    phase: 'decision',
    live: false,
    critique: true,
    members: MEMBERS,
    chair: CHAIR,
    brief: `## Question\n${exampleQuestion}`,
    answers: { ...ANSWERS },
    critiques: { ...CRITIQUES },
    synthesis: demoSynthesis(),
    synthesis_text: null,
    cost_usd: 0,
    stopped_reason: null,
    decision: null,
  })
  log('example', 'council_started', `COUNCIL on '${exampleQuestion}' (example)`)

  const get = (id: string): Council => {
    const council = councils.get(id)
    if (!council) throw new Error(`No council ${id}`)
    return council
  }

  return {
    kind: 'demo',
    async config(): Promise<CouncilConfig> {
      return {
        engine: 'demo',
        members: MEMBERS,
        chair: CHAIR,
        critique: true,
        critique_optional: true,
        live_available: false,
        live_blockers: ['Demo mode runs in the browser only. Start the harness server for real councils.'],
        budget: { spent_usd: 0, soft_stop_usd: 45, hard_cap_usd: 50 },
      }
    },
    async estimate(req): Promise<Estimate> {
      return {
        worst_case_usd: 0,
        calls: MEMBERS.length * (req.critique ? 2 : 1) + 1,
        earlier_decisions: currentDecisions(memoryDecisions).length,
      }
    },
    async createCouncil(req: NewCouncilRequest): Promise<Council> {
      counter += 1
      const id = `demo-${Date.now().toString(36)}-${counter}`
      const council: Council = {
        id,
        question: req.question,
        created_at: new Date().toISOString(),
        status: 'running',
        phase: 'brief',
        live: false,
        critique: req.critique,
        members: MEMBERS,
        chair: CHAIR,
        brief: `## Question\n${req.question}` + (req.context.trim() ? `\n\n## Context\n${req.context}` : ''),
        answers: {},
        critiques: {},
        synthesis: null,
        synthesis_text: null,
        cost_usd: 0,
        stopped_reason: null,
        decision: null,
      }
      councils.set(id, council)
      log(id, 'council_started', `COUNCIL on '${req.question}'`)
      schedule(council)
      return { ...council }
    },
    async listCouncils(): Promise<CouncilSummary[]> {
      return [...councils.values()]
        .sort((a, b) => b.created_at.localeCompare(a.created_at))
        .map(({ id, question, created_at, status, cost_usd, live }) => ({
          id, question, created_at, status, cost_usd, live,
        }))
    },
    async getCouncil(id) {
      return structuredClone(get(id))
    },
    async decide(id, req) {
      const council = get(id)
      if (council.status !== 'awaiting_decision') throw new Error('This council is not waiting for a decision.')
      const option = req.option ? council.synthesis?.options[req.option - 1] : undefined
      const text = option?.title ?? req.text?.trim()
      if (!text) throw new Error('Choose an option or write your decision.')
      if (req.revises && !memoryDecisions.some((d) => d.decision_id === req.revises)) {
        throw new Error(`No decision ${req.revises} to revise.`)
      }
      const decision: Decision = {
        decision_id: `D${memoryDecisions.length + 1}`,
        council_id: id,
        question: council.question,
        decision: text,
        reason: req.reason,
        decided_at: new Date().toISOString(),
        revises: req.revises ?? null,
      }
      memoryDecisions = [...memoryDecisions, decision]
      writeDecisions(memoryDecisions)
      council.decision = decision
      council.status = 'decided'
      log(id, 'state_committed', `decision ${decision.decision_id} recorded`)
      return decision
    },
    async closeCouncil(id) {
      const council = get(id)
      council.status = 'closed'
      return structuredClone(council)
    },
    async decisions() {
      return [...memoryDecisions]
    },
    async trace(id) {
      return [...(traces.get(id) ?? [])]
    },
  }
}
