import type { FileEntry } from './api'

export type Import = [from: string, to: string]
export interface Placed {
  path: string
  x: number
  y: number
}

export const NODE_WIDTH = 190
export const NODE_HEIGHT = 46
const COLUMN = NODE_WIDTH + 90
const ROW = NODE_HEIGHT + 14
const MAX_ROWS = 14 // a longer column is split in two, so the view keeps a readable shape

export const isTest = (path: string) => /(^|\/)(tests?|__tests__)\/|(^|\/)(test_[^/]*|[^/]*\.(test|spec)\.\w+)$/.test(path)

function split(paths: string[]): string[][] {
  const columns = Math.ceil(paths.length / MAX_ROWS)
  const size = Math.ceil(paths.length / columns)
  return Array.from({ length: columns }, (_, i) => paths.slice(i * size, (i + 1) * size))
}

const column = (paths: string[], x: number): Placed[] =>
  paths.map((path, i) => ({ path, x, y: (i - (paths.length - 1) / 2) * ROW }))

/** One file in the middle, the files that import it on the left, the files it imports on the right. */
export function neighbours(path: string, imports: Import[]): Placed[] {
  const users = imports.filter(([, to]) => to === path).map(([from]) => from)
  const used = imports.filter(([from, to]) => from === path && !users.includes(to)).map(([, to]) => to)
  return [
    ...(users.length ? split(users).flatMap((c, i) => column(c, -(i + 1) * COLUMN)) : []),
    { path, x: 0, y: 0 },
    ...(used.length ? split(used).flatMap((c, i) => column(c, (i + 1) * COLUMN)) : []),
  ]
}

/** The most connected files. Left: files that mostly use others. Right: files that others mostly rely on.
 *  Ordering by import depth was tried first. Files that import each other in circles stretched it into one long line. */
export function overview(files: FileEntry[], imports: Import[], limit: number): Placed[] {
  const known = new Set(files.map((f) => f.path))
  const uses = new Map<string, number>()
  const used = new Map<string, number>()
  const count = (map: Map<string, number>, path: string) => map.set(path, (map.get(path) ?? 0) + 1)
  for (const [from, to] of imports) {
    if (!known.has(from) || !known.has(to)) continue
    count(uses, from)
    count(used, to)
  }
  const degree = (path: string) => (uses.get(path) ?? 0) + (used.get(path) ?? 0)
  const reliedOn = (path: string) => (used.get(path) ?? 0) / degree(path)
  const kept = [...known]
    .filter((path) => degree(path) > 0)
    .sort((a, b) => degree(b) - degree(a) || a.localeCompare(b))
    .slice(0, limit)
    .sort((a, b) => reliedOn(a) - reliedOn(b) || a.localeCompare(b))
  const columns = Math.max(3, Math.round(Math.sqrt(kept.length / 3)))
  const size = Math.max(1, Math.ceil(kept.length / columns))

  const placed: Placed[] = []
  const y = new Map<string, number>()
  for (let i = 0; i < columns; i++) {
    const paths = kept.slice(i * size, (i + 1) * size)
    // level with the files already placed that it is linked to, which keeps the lines short
    const pull = new Map(
      paths.map((path) => {
        const linked = imports.flatMap(([a, b]) => (a === path ? [b] : b === path ? [a] : [])).filter((p) => y.has(p))
        return [path, linked.reduce((sum, p) => sum + y.get(p)!, 0) / Math.max(1, linked.length)]
      }),
    )
    paths.sort((a, b) => pull.get(a)! - pull.get(b)! || a.localeCompare(b))
    for (const node of column(paths, i * COLUMN)) {
      placed.push(node)
      y.set(node.path, node.y)
    }
  }
  return placed
}
