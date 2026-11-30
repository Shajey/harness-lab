// Small shared building blocks.

import type { CouncilStatus, MemberInfo } from '../api/types'
import { seatClass } from '../backend'

export function SourceChip({ name, members }: { name: string; members: MemberInfo[] }) {
  const label = name.toLowerCase() === 'chair' ? 'Chair' : name
  return <span className={`chip ${seatClass(name, members)}`}>{label}</span>
}

export function SourceChips({ names, members }: { names: string[]; members: MemberInfo[] }) {
  if (names.length === 0) return <span className="badge">no source given</span>
  return (
    <span className="chips">
      {names.map((n) => <SourceChip key={n} name={n} members={members} />)}
    </span>
  )
}

const STATUS: Record<CouncilStatus, [string, string]> = {
  running: ['In progress', 'accent'],
  awaiting_decision: ['Waiting for your decision', 'warn'],
  decided: ['Decided', 'ok'],
  closed: ['Closed without a decision', ''],
  stopped: ['Stopped early', 'bad'],
  failed: ['Failed', 'bad'],
}

export function StatusBadge({ status }: { status: CouncilStatus }) {
  const [label, tone] = STATUS[status]
  return <span className={`badge ${tone}`}>{label}</span>
}

/**
 * Renders model text as paragraphs, bullet lists and headings, without HTML injection:
 * text is never inserted as markup. Bold (**x**) is shown as plain emphasis.
 */
const BULLET = /^\s*([-*•]|\d+[.)])\s+/
const HEADING = /^\s*#{1,4}\s+(.*)$/

type Block = { kind: 'p' | 'ul' | 'h'; lines: string[] }

export function Prose({ text }: { text: string }) {
  // Group lines: a heading stands alone, consecutive bullets form a list, and other
  // consecutive lines form a paragraph. A blank line ends the current group.
  const blocks: Block[] = []
  for (const line of text.trim().split('\n')) {
    const last = blocks[blocks.length - 1]
    if (!line.trim()) {
      blocks.push({ kind: 'p', lines: [] })
    } else if (HEADING.test(line)) {
      blocks.push({ kind: 'h', lines: [line.replace(HEADING, '$1')] })
    } else if (BULLET.test(line)) {
      if (last?.kind === 'ul') last.lines.push(line.replace(BULLET, ''))
      else blocks.push({ kind: 'ul', lines: [line.replace(BULLET, '')] })
    } else if (last?.kind === 'p') {
      last.lines.push(line.trim())
    } else {
      blocks.push({ kind: 'p', lines: [line.trim()] })
    }
  }
  return (
    <>
      {blocks.filter((b) => b.lines.length > 0).map((b, i) =>
        b.kind === 'h' ? <h4 key={i} className="prose-heading">{inline(b.lines[0])}</h4>
          : b.kind === 'ul' ? <ul key={i}>{b.lines.map((l, j) => <li key={j}>{inline(l)}</li>)}</ul>
          : <p key={i}>{inline(b.lines.join(' '))}</p>,
      )}
    </>
  )
}

function inline(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return parts.map((part, i) =>
    part.startsWith('**') && part.endsWith('**') ? <strong key={i}>{part.slice(2, -2)}</strong> : part,
  )
}
