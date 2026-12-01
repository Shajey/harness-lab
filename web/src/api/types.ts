// The contract between the Council web app and the harness.
//
// The browser never talks to a model. It talks to the local harness server
// (apps/web_server.py), which runs councils through the engine, so the budget, the gate
// and the trace apply exactly as they do in the terminal. This file mirrors
// docs/api/council-api.md; keep the two in step.

export type Phase = 'brief' | 'answers' | 'critiques' | 'synthesis' | 'decision'

export type CouncilStatus =
  | 'running' // members or the chair are still working
  | 'awaiting_decision' // the brief is ready; Shajey has not decided
  | 'decided' // a decision was recorded
  | 'closed' // Shajey chose not to decide
  | 'stopped' // stopped early, usually by the budget
  | 'failed' // an error; see stopped_reason

export interface MemberInfo {
  name: string // what Shajey sees, e.g. "Claude"
  model: string // catalogue name, e.g. "claude-sonnet-5-5"
  provider: string // "anthropic", "openai", "fake", ...
}

export interface Budget {
  spent_usd: number
  soft_stop_usd: number
  hard_cap_usd: number
}

export interface CouncilConfig {
  engine: string // which engine is behind the server, e.g. "offline" or "demo"
  members: MemberInfo[]
  chair: MemberInfo
  critique: boolean // default for new councils
  critique_optional: boolean // whether this engine can skip the critique round
  live_available: boolean
  live_blockers: string[] // why live is not available, in plain words
  budget: Budget
}

export interface EstimateRequest {
  question: string
  context: string
  critique: boolean
  live: boolean
}

export interface Estimate {
  worst_case_usd: number
  calls: number
  earlier_decisions: number
}

export type NewCouncilRequest = EstimateRequest

export interface QuoteCheck {
  member: string
  quote: string
  verified: boolean // the quote was found word for word in the member's own text
}

export interface Point {
  text: string
  sources: string[] // member names, or "chair"
  checks: QuoteCheck[]
}

export interface Position {
  member: string
  position: string
  check: QuoteCheck | null
}

export interface Disagreement {
  point: string
  positions: Position[]
}

export interface Option {
  title: string
  description: string
  pros: string[]
  cons: string[]
  sources: string[]
}

export interface Synthesis {
  summary: string
  agreements: Point[]
  disagreements: Disagreement[]
  options: Option[]
  recommended_option: number | null // 1-based
  reasoning: string
  would_change_if: string
  open_questions: string[]
  chair_additions: string[]
  provenance: { verified: number; total: number; unknown_labels: string[] }
}

// Decisions are append-only. Changing your mind is a new decision that `revises` an
// earlier one; the earlier one stays as history. "Current" means not revised by any other.
export interface Decision {
  decision_id: string // D1, D2, ...
  council_id: string // "" if decided without a council
  question: string
  decision: string // Shajey's words, or the chosen option's title
  reason: string
  decided_at: string // ISO time
  revises: string | null // the decision_id this one replaces
  // True for decisions made on rehearsal (stand-in) councils. They live in a separate log
  // and never reach a live council's brief.
  rehearsal?: boolean
}

export interface Council {
  id: string
  question: string
  created_at: string
  status: CouncilStatus
  phase: Phase // the phase in progress, or the last one reached
  live: boolean
  critique: boolean
  members: MemberInfo[]
  chair: MemberInfo
  brief: string
  answers: Record<string, string> // member name -> answer
  critiques: Record<string, string> // member name -> critique
  synthesis: Synthesis | null // structured brief, when the engine provides one
  synthesis_text: string | null // the chair's text, when it is not structured
  cost_usd: number
  stopped_reason: string | null
  decision: Decision | null
}

export type CouncilSummary = Pick<
  Council,
  'id' | 'question' | 'created_at' | 'status' | 'cost_usd' | 'live'
>

export interface DecideRequest {
  option?: number // 1-based option from the synthesis
  text?: string // or Shajey's own words
  reason: string
  revises?: string // the decision_id this replaces, if Shajey is changing an earlier decision
}

export interface TraceEvent {
  seq: number
  time: string
  type: string
  summary: string // one readable line, as `python -m harness.trace` prints it
  cost_usd: number | null
}
