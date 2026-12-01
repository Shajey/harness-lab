// UI tests: the whole app on the demo backend, with fake timers so phases advance
// instantly. They check what Shajey sees and can do, not implementation details.

import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createDemoBackend, slug } from '../api/demo'
import { Shell } from '../App'
import type { Council } from '../api/types'
import { currentPhase } from '../phase'
import { Prose } from '../components/bits'

function renderApp(path = '/') {
  const backend = createDemoBackend()
  render(<MemoryRouter initialEntries={[path]}><Shell backend={backend} /></MemoryRouter>)
  return backend
}

async function flush(ms = 0) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms) })
}

beforeEach(() => {
  vi.useFakeTimers()
  localStorage.clear()
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('convening a council', () => {
  it('runs every phase and shows a checked decision brief', async () => {
    renderApp()
    await flush()
    expect(screen.getByText('Demo: canned text')).toBeTruthy()

    const button = screen.getByRole('button', { name: 'Convene the council' }) as HTMLButtonElement
    expect(button.disabled).toBe(true) // no question yet

    fireEvent.change(screen.getByPlaceholderText(/SQLite or JSON/), { target: { value: 'SQLite or JSON for memory?' } })
    await flush(400)
    expect(screen.getByText(/5 model calls/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Convene the council' }))
    await flush(10_000)

    expect(screen.getByRole('heading', { name: 'SQLite or JSON for memory?' })).toBeTruthy()
    expect(screen.getByText('Waiting for your decision')).toBeTruthy()
    const brief = screen.getByRole('region', { name: 'Decision brief' })
    expect(within(brief).getByText('Where members disagree')).toBeTruthy()
    expect(within(brief).getByText('Chair recommends')).toBeTruthy()
    expect(within(brief).getByText('Provenance: 3 of 4 quotes verified')).toBeTruthy()
    expect(within(brief).getByText('not found')).toBeTruthy() // the unverified quote is flagged
    expect(within(brief).getByText("The chair's own points (from no member)")).toBeTruthy()
  })

  it('says plainly whose turn it is', async () => {
    renderApp()
    await flush()
    fireEvent.change(screen.getByPlaceholderText(/SQLite or JSON/), { target: { value: 'Whose turn?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Convene the council' }))
    await flush(1600)
    expect(screen.getByText(/The council is working. You don’t need to do anything yet./)).toBeTruthy()
    expect(screen.getByText(/Members are answering, each on their own \(1 of 2 in\)/)).toBeTruthy()

    await flush(10_000)
    expect(screen.getByText('Your turn: the council has finished.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Go to my decision' })).toBeTruthy()
    // The example council plus this one are both waiting, so the Councils tab shows 2.
    expect(screen.getByLabelText('2 waiting for your decision')).toBeTruthy()

    const panel = screen.getByRole('region', { name: 'Your decision' })
    fireEvent.change(within(panel).getByPlaceholderText(/One line/), { target: { value: 'because' } })
    fireEvent.click(within(panel).getByRole('button', { name: 'Record decision' }))
    await flush()
    expect(screen.getByText(/Done. You decided: Simple first, with a revisit trigger/)).toBeTruthy()
  })

  it('shows members answering before the critique', async () => {
    renderApp()
    await flush()
    fireEvent.change(screen.getByPlaceholderText(/SQLite or JSON/), { target: { value: 'A question?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Convene the council' }))
    await flush(1600)
    const claude = screen.getByRole('region', { name: "Claude's contribution" })
    expect(within(claude).getByText(/Start with the simplest option/)).toBeTruthy()
    expect(within(claude).getByText(/Waiting for every answer first/)).toBeTruthy()
  })

  async function conveneAndDecide(question: string, optionLabel: RegExp, reason: string, revises?: string) {
    fireEvent.click(screen.getByRole('link', { name: 'New council' }))
    await flush()
    fireEvent.change(screen.getByPlaceholderText(/SQLite or JSON/), { target: { value: question } })
    fireEvent.click(screen.getByRole('button', { name: 'Convene the council' }))
    await flush(10_000)
    const panel = screen.getByRole('region', { name: 'Your decision' })
    fireEvent.click(within(panel).getByLabelText(optionLabel))
    fireEvent.change(within(panel).getByPlaceholderText(/One line/), { target: { value: reason } })
    if (revises) {
      fireEvent.change(within(panel).getByLabelText('Replaces an earlier decision'), { target: { value: revises } })
    }
    fireEvent.click(within(panel).getByRole('button', { name: 'Record decision' }))
    await flush()
  }

  it('records a decision, and a later revision keeps the history', async () => {
    renderApp()
    await flush()
    await conveneAndDecide('SQLite or JSON?', /Robust foundation/, 'data must last')
    const decided = screen.getByRole('region', { name: 'Recorded decision' })
    expect(within(decided).getByText('Decided: Robust foundation, small surface')).toBeTruthy()

    await conveneAndDecide('Revisit storage?', /Simple first/, 'one user for now', 'D1')
    expect(screen.getByText(/Replaces D1/)).toBeTruthy()

    fireEvent.click(screen.getByRole('link', { name: 'Decisions' }))
    await flush()
    expect(screen.getByText('Simple first, with a revisit trigger')).toBeTruthy()
    expect(screen.queryByText('Robust foundation, small surface')).toBeNull() // replaced, so not in force

    fireEvent.click(screen.getByRole('button', { name: 'history' }))
    await flush()
    expect(screen.getByText('Robust foundation, small surface')).toBeTruthy()
    expect(screen.getByText('replaced by D2')).toBeTruthy()
  })

  it('needs a reason before recording', async () => {
    renderApp()
    await flush()
    fireEvent.change(screen.getByPlaceholderText(/SQLite or JSON/), { target: { value: 'Why?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Convene the council' }))
    await flush(10_000)
    const record = screen.getByRole('button', { name: 'Record decision' }) as HTMLButtonElement
    expect(record.disabled).toBe(true)
  })

  it('records nothing when Shajey closes without deciding', async () => {
    const backend = renderApp()
    await flush()
    fireEvent.change(screen.getByPlaceholderText(/SQLite or JSON/), { target: { value: 'Another?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Convene the council' }))
    await flush(10_000)
    fireEvent.click(screen.getByRole('button', { name: /close without deciding/ }))
    await flush()
    expect(screen.getByText('Closed without a decision')).toBeTruthy()
    expect(await backend.decisions()).toEqual([])
  })

  it('keeps live mode off when the harness says it is unavailable', async () => {
    renderApp()
    await flush()
    const live = screen.getByRole('checkbox', { name: /Ask the real models/ }) as HTMLInputElement
    expect(live.disabled).toBe(true)
    expect(screen.getAllByText(/Start the harness server for real councils/).length).toBeGreaterThan(0)
    expect(screen.getByText('This will be a rehearsal.')).toBeTruthy()
  })
})

describe('helpers', () => {
  it('derives the phase from what has arrived', () => {
    const base = { members: [{ name: 'A' }, { name: 'B' }], critique: true, status: 'running', phase: 'answers', answers: {}, critiques: {}, synthesis: null, synthesis_text: null } as unknown as Council
    expect(currentPhase({ ...base, phase: 'brief' })).toBe('brief')
    expect(currentPhase({ ...base, answers: { A: 'x' } })).toBe('answers')
    expect(currentPhase({ ...base, answers: { A: 'x', B: 'y' } })).toBe('critiques')
    expect(currentPhase({ ...base, answers: { A: 'x', B: 'y' }, critiques: { A: 'c', B: 'd' } })).toBe('synthesis')
    expect(currentPhase({ ...base, critique: false, answers: { A: 'x', B: 'y' } })).toBe('synthesis')
  })

  it('makes topic names from questions', () => {
    expect(slug('Should the harness store memory in SQLite or JSON?')).toBe('should-the-harness-store-memory-in')
  })

  it('renders model text without injecting markup', () => {
    render(<Prose text={'<img src=x onerror=alert(1)>\n\n- one\n- **two**'} />)
    expect(document.querySelector('img')).toBeNull()
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeTruthy()
    expect(screen.getByText('two').tagName).toBe('STRONG')
  })
})
