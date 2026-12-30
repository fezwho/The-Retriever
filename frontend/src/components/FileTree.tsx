import { useVirtualizer } from '@tanstack/react-virtual'
import { ChevronRight } from 'lucide-react'
import { type KeyboardEvent, useEffect, useMemo, useRef, useState } from 'react'

import type { FileEntry } from '../lib/api'
import { parents, visibleRows } from '../lib/tree'

export function FileTree({ files, selected, onSelect }: { files: FileEntry[]; selected: string | null; onSelect: (path: string) => void }) {
  const [toggled, setToggled] = useState<Record<string, boolean>>({})
  const [focus, setFocus] = useState(0)
  const scroller = useRef<HTMLDivElement>(null)

  const rows = useMemo(() => {
    // the folders of the open file are open unless the user closed them
    const open = new Set(selected ? parents(selected) : [])
    for (const [path, isOpen] of Object.entries(toggled)) {
      if (isOpen) open.add(path)
      else open.delete(path)
    }
    return visibleRows(files, open).map((row) => ({ ...row, open: open.has(row.path) }))
  }, [files, selected, toggled])

  // only the rows on screen exist in the DOM, so a repo with thousands of files stays fast
  const virtual = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scroller.current,
    estimateSize: () => 28,
    overscan: 12,
  })

  const selectedIndex = rows.findIndex((r) => r.path === selected)
  useEffect(() => {
    if (selectedIndex >= 0) virtual.scrollToIndex(selectedIndex, { align: 'auto' })
  }, [selectedIndex, virtual])

  const activate = (index: number) => {
    const row = rows[index]
    if (!row) return
    setFocus(index)
    if (row.folder) setToggled((t) => ({ ...t, [row.path]: !row.open }))
    else onSelect(row.path)
  }

  const onKeyDown = (e: KeyboardEvent) => {
    const row = rows[focus]
    const move = (to: number) => {
      const next = Math.max(0, Math.min(rows.length - 1, to))
      setFocus(next)
      virtual.scrollToIndex(next)
    }
    if (e.key === 'ArrowDown') move(focus + 1)
    else if (e.key === 'ArrowUp') move(focus - 1)
    else if (e.key === 'Home') move(0)
    else if (e.key === 'End') move(rows.length - 1)
    else if (e.key === 'Enter' || e.key === ' ') activate(focus)
    else if (e.key === 'ArrowRight' && row?.folder && !row.open) activate(focus)
    else if (e.key === 'ArrowLeft' && row?.folder && row.open) activate(focus)
    else return
    e.preventDefault()
  }

  return (
    <div
      ref={scroller}
      role="tree"
      aria-label="Files"
      tabIndex={0}
      onKeyDown={onKeyDown}
      aria-activedescendant={rows[focus] ? `row-${focus}` : undefined}
      className="group/tree h-full overflow-auto px-2 py-1 outline-none"
    >
      <div className="relative w-full" style={{ height: virtual.getTotalSize() }}>
        {virtual.getVirtualItems().map((item) => {
          const row = rows[item.index]
          const active = row.path === selected
          return (
            <div
              key={row.path}
              id={`row-${item.index}`}
              role="treeitem"
              aria-level={row.depth + 1}
              aria-expanded={row.folder ? row.open : undefined}
              aria-selected={active}
              title={row.path}
              onClick={() => activate(item.index)}
              className={`absolute flex h-7 w-full items-center gap-1 rounded-md pr-2 text-[13px] select-none ${
                active ? 'bg-raised text-ink' : 'text-muted hover:bg-panel hover:text-ink'
              } ${item.index === focus ? 'group-focus-visible/tree:ring-2 group-focus-visible/tree:ring-ink' : ''}`}
              style={{ transform: `translateY(${item.start}px)`, paddingLeft: 6 + row.depth * 14 }}
            >
              <ChevronRight
                size={14}
                className={`shrink-0 transition-transform ${row.folder ? '' : 'invisible'} ${row.open ? 'rotate-90' : ''}`}
              />
              <span className="truncate">{row.name}</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
