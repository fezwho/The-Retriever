import { create } from 'zustand'

import { ApiError, ask, type Passage } from './lib/api'

export type Theme = 'dark' | 'light'
type Phase = 'searching' | 'drafting' | 'answered' | 'refused' | 'error' | 'stopped'

export interface Exchange {
  id: number
  question: string
  phase: Phase
  text: string
  passages: Passage[]
  cited: number[]
  unsupported: string[]
  provider?: string
  reason?: string | null
  totalMs?: number
}

interface State {
  theme: Theme
  toggleTheme: () => void
  /** Conversations per repo. In memory only: they survive navigation, not a reload. */
  threads: Record<string, Exchange[]>
  /** The issue text last searched in the impact view, per repo. */
  issues: Record<string, string>
  setIssue: (repoId: string, text: string) => void
  ask: (repoId: string, question: string) => Promise<void>
  stop: (repoId: string) => void
  clear: (repoId: string) => void
}

const running = new Map<string, AbortController>()
let nextId = 1

export const useStore = create<State>()((set, get) => ({
  theme: document.documentElement.dataset.theme === 'light' ? 'light' : 'dark',
  toggleTheme: () => {
    const theme = get().theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('theme', theme)
    } catch {
      // private mode: the choice just lasts for this visit
    }
    set({ theme })
  },

  issues: {},
  setIssue: (repoId, text) => set(({ issues }) => ({ issues: { ...issues, [repoId]: text } })),

  threads: {},
  ask: async (repoId, question) => {
    running.get(repoId)?.abort()
    const controller = new AbortController()
    running.set(repoId, controller)
    const id = nextId++
    const update = (change: (e: Exchange) => Partial<Exchange>) =>
      set(({ threads }) => ({
        threads: {
          ...threads,
          [repoId]: (threads[repoId] ?? []).map((e) => (e.id === id ? { ...e, ...change(e) } : e)),
        },
      }))
    const entry: Exchange = { id, question, phase: 'searching', text: '', passages: [], cited: [], unsupported: [] }
    set(({ threads }) => ({ threads: { ...threads, [repoId]: [...(threads[repoId] ?? []), entry] } }))
    try {
      let finished = false
      for await (const event of ask(repoId, question, controller.signal)) {
        if (event.type === 'sources') update(() => ({ passages: event.data.passages }))
        else if (event.type === 'provider') update(() => ({ provider: event.data.name, phase: 'drafting' }))
        else if (event.type === 'token') update((e) => ({ text: e.text + event.data.text }))
        else if (event.type === 'citations')
          update(() => ({ cited: event.data.cited, unsupported: event.data.unsupported }))
        else if (event.type === 'done') {
          finished = true
          const { status, answer, reason, timings_ms } = event.data
          update(() => ({ phase: status, text: answer, reason, totalMs: timings_ms.total }))
        } else {
          finished = true
          update(() => ({ phase: 'error', text: event.data.message }))
        }
      }
      // an unfinished draft was never checked, so it must not stay on screen as an answer
      if (!finished) update(() => ({ phase: 'error', text: 'The connection ended before the answer was checked.' }))
    } catch (error) {
      if (controller.signal.aborted) update(() => ({ phase: 'stopped', text: '' }))
      else
        update(() => ({
          phase: 'error',
          text: error instanceof ApiError ? error.message : 'The connection ended before the answer was checked.',
        }))
    } finally {
      if (running.get(repoId) === controller) running.delete(repoId)
    }
  },
  stop: (repoId) => running.get(repoId)?.abort(),
  clear: (repoId) => {
    running.get(repoId)?.abort()
    set(({ threads }) => ({ threads: { ...threads, [repoId]: [] } }))
  },
}))
