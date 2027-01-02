import type { FileEntry } from './api'

export interface Row {
  path: string
  name: string
  depth: number
  folder: boolean
}

interface Node {
  folders: Map<string, Node>
  files: string[]
}

const byName = (a: string, b: string) => a.localeCompare(b, undefined, { sensitivity: 'base' })

function build(files: FileEntry[]): Node {
  const root: Node = { folders: new Map(), files: [] }
  for (const { path } of files) {
    const parts = path.split('/')
    let node = root
    for (const part of parts.slice(0, -1)) {
      if (!node.folders.has(part)) node.folders.set(part, { folders: new Map(), files: [] })
      node = node.folders.get(part)!
    }
    node.files.push(parts.at(-1)!)
  }
  return root
}

/** The visible rows of the tree, folders first, given which folders are open. */
export function visibleRows(files: FileEntry[], open: ReadonlySet<string>): Row[] {
  const rows: Row[] = []
  const walk = (node: Node, prefix: string, depth: number) => {
    for (const name of [...node.folders.keys()].sort(byName)) {
      const path = prefix + name
      rows.push({ path, name, depth, folder: true })
      if (open.has(path)) walk(node.folders.get(name)!, `${path}/`, depth + 1)
    }
    for (const name of node.files.sort(byName)) rows.push({ path: prefix + name, name, depth, folder: false })
  }
  walk(build(files), '', 0)
  return rows
}

export const parents = (path: string): string[] =>
  path
    .split('/')
    .slice(0, -1)
    .map((_, i, parts) => parts.slice(0, i + 1).join('/'))
