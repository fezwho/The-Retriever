import { useQuery } from '@tanstack/react-query'
import { type KeyboardEvent, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'

import { api, type FileEntry } from '../lib/api'

interface Item {
  key: string
  path: string
  line?: number
  end?: number
  detail: string
}

/** Scores a file name match: every typed character in order, with runs and name starts worth more. */
function fuzzy(path: string, query: string): number {
  const text = path.toLowerCase()
  const name = text.lastIndexOf('/') + 1
  let score = 0
  let from = 0
  for (const char of query) {
    const at = text.indexOf(char, from)
    if (at < 0) return -1
    score += (at === from ? 4 : 1) + (at >= name ? 2 : 0) + (at === name ? 4 : 0)
    from = at + 1
  }
  return text.slice(name).includes(query) ? score + 50 : score
}

export function Palette({ repoId, files, onOpen, onClose }: { repoId: string; files: FileEntry[]; onOpen: (path: string, start?: number, end?: number) => void; onClose: () => void }) {
  const [text, setText] = useState('')
  const [index, setIndex] = useState(0)
  const dialog = useRef<HTMLDialogElement>(null)
  const query = useDeferredValue(text.trim())

  useEffect(() => dialog.current?.showModal(), []) // a native dialog traps focus and closes on Escape

  const [settled, setSettled] = useState('')
  useEffect(() => {
    const timer = setTimeout(() => setSettled(query), 250) // one search per pause, not per key
    return () => clearTimeout(timer)
  }, [query])
  const search = useQuery({
    queryKey: ['search', repoId, settled],
    queryFn: () => api.search(repoId, settled, 'hybrid'),
    enabled: settled.length >= 3,
  })
  const searching = search.isFetching || (query !== settled && query.length >= 3) // or about to, after the pause

  const names = useMemo<Item[]>(() => {
    const q = query.toLowerCase().replaceAll(' ', '')
    return files
      .map((f) => ({ path: f.path, score: q ? fuzzy(f.path, q) : 0 }))
      .filter((f) => f.score >= 0)
      .sort((a, b) => b.score - a.score || a.path.length - b.path.length)
      .slice(0, 6)
      .map((f) => ({ key: `f:${f.path}`, path: f.path, detail: '' }))
  }, [files, query])
  const code: Item[] =
    settled.length >= 3
      ? (search.data ?? []).slice(0, 8).map((h) => ({
          key: `c:${h.path}:${h.start_line}:${h.symbol}`,
          path: h.path,
          line: h.start_line,
          end: h.end_line,
          detail: h.symbol && !h.symbol.startsWith('<') ? h.symbol : (h.text.split('\n').find((line) => /\w/.test(line)) ?? '').trim(),
        }))
      : []
  const items = [...names, ...code]
  const current = Math.min(index, items.length - 1)

  const open = (item?: Item) => {
    if (!item) return
    onOpen(item.path, item.line, item.end)
    onClose()
  }
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown') setIndex(Math.min(current + 1, items.length - 1))
    else if (e.key === 'ArrowUp') setIndex(Math.max(current - 1, 0))
    else if (e.key === 'Enter') open(items[current])
    else return
    e.preventDefault()
  }

  const group = (title: string, list: Item[], offset: number) =>
    list.length > 0 && (
      <div role="group" aria-label={title} className="p-1.5">
        <p className="px-2.5 py-1 text-xs text-muted">{title}</p>
        {list.map((item, i) => (
          <div
            key={item.key}
            id={`option-${offset + i}`}
            role="option"
            aria-selected={offset + i === current}
            onMouseMove={() => setIndex(offset + i)}
            onClick={() => open(item)}
            className={`flex cursor-pointer items-baseline gap-3 rounded-md px-2.5 py-1.5 ${offset + i === current ? 'bg-raised' : ''}`}
          >
            <span className="min-w-0 truncate font-mono text-[13px]">
              {item.path}
              {item.line && <span className="text-muted">:{item.line}</span>}
            </span>
            {item.detail && <span className="ml-auto max-w-[45%] shrink-0 truncate text-xs text-muted">{item.detail}</span>}
          </div>
        ))}
      </div>
    )

  return (
    <dialog
      ref={dialog}
      aria-label="Go to file or search code"
      onClose={onClose}
      onClick={(e) => e.target === dialog.current && onClose()}
      className="mx-auto mt-[12vh] w-[min(640px,calc(100vw-2rem))] rounded-xl border border-line bg-panel text-ink shadow-2xl backdrop:bg-black/50"
    >
      <input
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setIndex(0)
        }}
        onKeyDown={onKeyDown}
        role="combobox"
        aria-expanded="true"
        aria-controls="palette-list"
        aria-activedescendant={current >= 0 ? `option-${current}` : undefined}
        aria-label="File name or description of the code"
        placeholder="File name, or describe the code you want"
        className="w-full border-b border-line bg-transparent px-4 py-3.5 text-[15px] outline-none placeholder:text-muted"
      />
      <div id="palette-list" role="listbox" aria-label="Results" className="max-h-[55vh] overflow-y-auto">
        {group('Files', names, 0)}
        {group('Code', code, names.length)}
        {searching && <p className="breathe px-4 pb-3 text-xs text-muted">Searching the code</p>}
        {search.isError && <p className="px-4 pb-3 text-xs text-bad">{search.error.message}</p>}
        {items.length === 0 && !searching && <p className="px-4 py-5 text-muted">No matches.</p>}
      </div>
    </dialog>
  )
}
