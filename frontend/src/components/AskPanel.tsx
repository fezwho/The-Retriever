import { ArrowUp, Square, Trash2 } from 'lucide-react'
import { type RefObject, useEffect, useRef, useState } from 'react'

import type { Passage } from '../lib/api'
import { type Exchange, useStore } from '../store'
import { Answer } from './Answer'
import { IconButton } from './ui'

const NONE: Exchange[] = []
const STARTERS = [
  'What does this project do, and where is its entry point?',
  'How are errors defined and raised?',
  'How is configuration loaded?',
]
const MAX = 500 // the API limit

export function AskPanel({ repoId, inputRef, onOpen }: { repoId: string; inputRef: RefObject<HTMLTextAreaElement | null>; onOpen: (p: Passage) => void }) {
  const [draft, setDraft] = useState('')
  const thread = useStore((s) => s.threads[repoId] ?? NONE)
  const { ask, stop, clear } = useStore()
  const scroller = useRef<HTMLDivElement>(null)
  const last = thread.at(-1)
  const busy = last?.phase === 'searching' || last?.phase === 'drafting'

  useEffect(() => {
    const el = scroller.current
    if (el) el.scrollTop = el.scrollHeight
  }, [thread.length])

  useEffect(() => {
    const el = scroller.current // follow the text, unless the reader has scrolled up
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 140) el.scrollTop = el.scrollHeight
  }, [last?.text, last?.phase])

  const submit = (question: string) => {
    if (question.trim().length < 3 || busy) return
    setDraft('')
    void ask(repoId, question.trim())
  }

  return (
    <section aria-label="Ask" className="flex h-full min-h-0 flex-col">
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto px-5">
        {thread.length === 0 ? (
          <div className="py-6">
            <h2 className="text-lg font-semibold tracking-tight">What do you want to know?</h2>
            <p className="mt-1.5 text-muted">Answers use only the code in this repository. Pick a citation to see its lines.</p>
            <ul className="mt-5 space-y-1.5">
              {STARTERS.map((question) => (
                <li key={question}>
                  <button
                    type="button"
                    onClick={() => submit(question)}
                    className="w-full rounded-lg border border-line px-3 py-2.5 text-left transition-colors hover:bg-raised"
                  >
                    {question}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="divide-y divide-line" aria-live="polite" aria-busy={busy}>
            {thread.map((exchange) => (
              <Answer key={exchange.id} exchange={exchange} onOpen={onOpen} />
            ))}
          </div>
        )}
      </div>
      <form
        className="border-t border-line p-3"
        onSubmit={(e) => {
          e.preventDefault()
          submit(draft)
        }}
      >
        <div className="rounded-xl border border-line bg-bg p-1.5 focus-within:border-muted">
          <textarea
            ref={inputRef}
            value={draft}
            maxLength={MAX}
            rows={2}
            aria-label="Your question"
            placeholder="Ask about this code"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                submit(draft)
              }
            }}
            className="block w-full resize-none bg-transparent px-2 py-1 outline-none placeholder:text-muted"
          />
          <div className="flex items-center justify-between pl-2">
            <span className="text-xs text-muted">
              {draft.length > MAX - 100 ? `${MAX - draft.length} characters left` : 'Each question is answered on its own'}
            </span>
            <div className="flex gap-1">
              {thread.length > 0 && !busy && (
                <IconButton label="Clear questions" onClick={() => clear(repoId)}>
                  <Trash2 size={15} />
                </IconButton>
              )}
              {busy ? (
                <IconButton label="Stop" onClick={() => stop(repoId)}>
                  <Square size={13} fill="currentColor" />
                </IconButton>
              ) : (
                <button
                  type="submit"
                  aria-label="Ask"
                  disabled={draft.trim().length < 3}
                  className="grid size-8 place-items-center rounded-lg bg-ink text-bg transition-opacity disabled:opacity-30"
                >
                  <ArrowUp size={16} />
                </button>
              )}
            </div>
          </div>
        </div>
      </form>
    </section>
  )
}
