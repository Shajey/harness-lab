// How the app reaches the harness.
//
// Two backends share one interface:
//   * "server": the local harness server (/api), the real thing.
//   * "demo":   an in-browser simulation (demo.ts), used when no server is running or
//               when the URL has ?demo. It never calls a model and costs nothing.
// The app chooses once at start-up and shows which one is active in the header.

import { createDemoBackend } from './demo'
import type {
  Council,
  CouncilConfig,
  CouncilSummary,
  DecideRequest,
  Decision,
  Estimate,
  EstimateRequest,
  NewCouncilRequest,
  TraceEvent,
} from './types'

export interface Backend {
  kind: 'server' | 'demo'
  config(): Promise<CouncilConfig>
  estimate(req: EstimateRequest): Promise<Estimate>
  createCouncil(req: NewCouncilRequest): Promise<Council>
  listCouncils(): Promise<CouncilSummary[]>
  getCouncil(id: string): Promise<Council>
  decide(id: string, req: DecideRequest): Promise<Decision>
  closeCouncil(id: string): Promise<Council>
  decisions(): Promise<Decision[]> // every decision, oldest first, including revised ones
  trace(id: string): Promise<TraceEvent[]>
}

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!response.ok) {
    let message = response.statusText
    try {
      const body = await response.json()
      message = body.detail ?? message
    } catch {
      // the body was not JSON; keep the status text
    }
    throw new ApiError(response.status, message)
  }
  return response.json() as Promise<T>
}

const post = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) })

export function createServerBackend(): Backend {
  return {
    kind: 'server',
    config: () => call('/config'),
    estimate: (req) => call('/estimate', post(req)),
    createCouncil: (req) => call('/councils', post(req)),
    listCouncils: () => call('/councils'),
    getCouncil: (id) => call(`/councils/${encodeURIComponent(id)}`),
    decide: (id, req) => call(`/councils/${encodeURIComponent(id)}/decision`, post(req)),
    closeCouncil: (id) => call(`/councils/${encodeURIComponent(id)}/close`, post({})),
    decisions: () => call('/decisions'),
    trace: (id) => call(`/councils/${encodeURIComponent(id)}/trace`),
  }
}

/** Use the server if it answers, otherwise fall back to the demo. */
export async function chooseBackend(search: string = window.location.search): Promise<Backend> {
  if (new URLSearchParams(search).has('demo')) return createDemoBackend()
  try {
    const server = createServerBackend()
    await server.config()
    return server
  } catch {
    return createDemoBackend()
  }
}
