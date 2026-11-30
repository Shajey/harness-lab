// Working with the append-only decision log.

import type { Decision } from './api/types'

/** Decisions still in force: those no later decision revises. Newest first. */
export function currentDecisions(all: Decision[]): Decision[] {
  const revised = new Set(all.map((d) => d.revises).filter(Boolean))
  return all.filter((d) => !revised.has(d.decision_id)).reverse()
}

/** The full history behind a current decision: it, then what it replaced, and so on. */
export function historyOf(all: Decision[], decisionId: string): Decision[] {
  const byId = new Map(all.map((d) => [d.decision_id, d]))
  const chain: Decision[] = []
  let next = byId.get(decisionId)
  while (next && !chain.includes(next)) {
    chain.push(next)
    next = next.revises ? byId.get(next.revises) : undefined
  }
  return chain
}
