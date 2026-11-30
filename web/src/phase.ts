// Which phase a council is in, worked out from what has arrived, so any engine's
// updates show progress even if it reports only answers and critiques.

import type { Council, Phase } from './api/types'

export function currentPhase(c: Council): Phase {
  if (c.status === 'awaiting_decision' || c.synthesis || c.synthesis_text) return 'decision'
  const n = c.members.length
  const answers = Object.keys(c.answers).length
  const critiques = Object.keys(c.critiques).length
  if (answers < n) return answers === 0 && c.phase === 'brief' ? 'brief' : 'answers'
  if (c.critique && critiques < n) return 'critiques'
  return 'synthesis'
}
