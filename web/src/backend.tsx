// Makes the chosen backend and its council configuration available to every screen.

import { createContext, useContext } from 'react'
import type { Backend } from './api/client'
import type { CouncilConfig, MemberInfo } from './api/types'

export interface BackendState {
  backend: Backend
  config: CouncilConfig
  refreshConfig: () => Promise<void>
}

export const BackendContext = createContext<BackendState | null>(null)

export function useBackend(): BackendState {
  const state = useContext(BackendContext)
  if (!state) throw new Error('useBackend must be used inside BackendContext')
  return state
}

/** Each seat gets a colour class: members by position, the chair its own. */
export function seatClass(name: string, members: MemberInfo[]): string {
  if (name.toLowerCase() === 'chair') return 'seat-chair'
  const index = members.findIndex((m) => m.name === name)
  return index >= 0 ? `seat-${(index % 3) + 1}` : 'seat-chair'
}
