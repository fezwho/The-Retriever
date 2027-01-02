import '@xyflow/react/dist/base.css'

import { useQuery } from '@tanstack/react-query'
import { Controls, type Edge, Handle, type Node, type NodeProps, Position, ReactFlow } from '@xyflow/react'
import { createContext, useContext, useMemo, useState } from 'react'

import { api, type Repo } from '../lib/api'
import { isTest, neighbours, NODE_HEIGHT, NODE_WIDTH, overview } from '../lib/graph'

const LIMIT = 80 // above this the overview is a hairball

type FileNode = Node<{ path: string; focus: boolean; mutual: boolean }, 'file'>
interface Actions {
  pick: (path: string) => void
  hover: (path: string | null) => void
  near: Set<string> | null
}
const GraphActions = createContext<Actions>({ pick: () => {}, hover: () => {}, near: null })

function FileCard({ data }: NodeProps<FileNode>) {
  const { pick, hover, near } = useContext(GraphActions)
  const cut = data.path.lastIndexOf('/') + 1
  return (
    <>
      <Handle type="target" position={Position.Left} className="opacity-0" />
      <button
        type="button"
        title={data.path}
        aria-current={data.focus || undefined}
        onClick={() => pick(data.path)}
        onMouseEnter={() => hover(data.path)}
        onMouseLeave={() => hover(null)}
        onFocus={() => hover(data.path)}
        onBlur={() => hover(null)}
        style={{ width: NODE_WIDTH, height: NODE_HEIGHT }}
        className={`pointer-events-auto flex flex-col justify-center rounded-lg border px-3 text-left leading-tight transition-opacity ${
          data.focus ? 'border-ink bg-ink text-bg' : 'border-line bg-panel hover:border-muted'
        } ${near && !near.has(data.path) ? 'opacity-25' : ''}`}
      >
        <span className="w-full truncate font-mono text-[13px]">{data.path.slice(cut)}</span>
        {(cut > 0 || data.mutual) && (
          <span className={`w-full truncate text-[11px] ${data.focus ? 'opacity-70' : 'text-muted'}`}>
            {data.mutual ? 'import each other' : data.path.slice(0, cut - 1)}
          </span>
        )}
      </button>
      <Handle type="source" position={Position.Right} className="opacity-0" />
    </>
  )
}
const nodeTypes = { file: FileCard }

export default function GraphView({ repo, path, onFocus, onOpen }: {
  repo: Repo
  path: string | null
  onFocus: (path: string | null) => void
  onOpen: (path: string) => void
}) {
  const [tests, setTests] = useState(false)
  const [hovered, setHovered] = useState<string | null>(null)
  const graph = useQuery({
    queryKey: ['graph', repo.id, repo.indexed_at],
    queryFn: () => api.graph(repo.id),
    staleTime: Infinity,
  })
  const inGraph = path !== null && (graph.data?.files.some((f) => f.path === path) ?? false)
  const focus = inGraph ? path : null

  const view = useMemo(() => {
    if (!graph.data) return null
    const show = (p: string) => tests || p === focus || !isTest(p)
    const files = graph.data.files.filter((f) => show(f.path))
    const imports = graph.data.imports.filter(([a, b]) => show(a) && show(b))
    const placed = focus ? neighbours(focus, imports) : overview(files, imports, LIMIT)
    const shown = new Set(placed.map((p) => p.path))
    const pairs = new Set(imports.map(([a, b]) => `${a}>${b}`))
    const mutual = (p: string) => focus !== null && pairs.has(`${p}>${focus}`) && pairs.has(`${focus}>${p}`)
    return {
      total: files.length,
      nodes: placed.map(
        ({ path: p, x, y }): FileNode => ({
          id: p,
          type: 'file',
          position: { x, y },
          width: NODE_WIDTH,
          height: NODE_HEIGHT,
          data: { path: p, focus: p === focus, mutual: mutual(p) },
        }),
      ),
      // Around one file, only its own imports: the links between its neighbours would bury them.
      // Two files that import each other get one line and a note, since the second would loop around the picture.
      imports: imports.filter(
        ([a, b]) => shown.has(a) && shown.has(b) && (!focus || b === focus || (a === focus && !mutual(b))),
      ),
      users: focus ? imports.filter(([, b]) => b === focus).length : 0,
      used: focus ? imports.filter(([a]) => a === focus).length : 0,
    }
  }, [graph.data, focus, tests])

  const near = useMemo(() => {
    if (!hovered || focus || !view) return null
    return new Set([hovered, ...view.imports.filter((i) => i.includes(hovered)).flat()])
  }, [hovered, focus, view])
  const edges = useMemo(
    () =>
      (view?.imports ?? []).map(([source, target]): Edge => {
        const lit = hovered === source || hovered === target
        return {
          id: `${source}>${target}`,
          source,
          target,
          style: { stroke: lit ? 'var(--ink)' : 'var(--muted)', opacity: lit ? 0.9 : hovered && !focus ? 0.06 : 0.3 },
        }
      }),
    [view, hovered, focus],
  )
  const actions = useMemo(
    () => ({ pick: (p: string) => (p === focus ? onOpen(p) : onFocus(p)), hover: setHovered, near }),
    [focus, near, onFocus, onOpen],
  )

  if (graph.isPending) return <p className="breathe p-5 text-muted">Reading imports</p>
  if (graph.isError)
    return (
      <p role="alert" className="p-5 text-bad">
        {graph.error.message}
      </p>
    )
  if (graph.data.imports.length === 0)
    return (
      <p className="p-5 text-muted">
        No imports between files were found. The graph reads Python, JavaScript and TypeScript.
      </p>
    )
  const button = 'shrink-0 rounded-md bg-raised px-2.5 py-1 text-xs font-medium text-ink hover:bg-line'
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex min-h-11 shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-4 py-1.5 text-xs text-muted">
        {focus && view ? (
          <p className="min-w-0 truncate">
            <span className="font-mono text-[13px] text-ink">{focus}</span> imports {view.used}, imported by {view.users}
          </p>
        ) : (
          <p>
            {path && !inGraph && `${path} is not a code file. `}
            {view?.nodes.length} of {view?.total} files, the ones others rely on are to the right
          </p>
        )}
        <label className="ml-auto flex cursor-pointer items-center gap-1.5">
          <input type="checkbox" checked={tests} onChange={(e) => setTests(e.target.checked)} className="accent-(--ink)" />
          Tests
        </label>
        {focus && (
          <>
            <button type="button" className={button} onClick={() => onFocus(null)}>
              All files
            </button>
            <button type="button" className={button} onClick={() => onOpen(focus)}>
              Open code
            </button>
          </>
        )}
      </div>
      <div className="min-h-0 flex-1">
        <GraphActions value={actions}>
          <ReactFlow
            key={`${focus}:${tests}`} // a new picture gets a fresh fit to the pane
            nodes={view?.nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            fitView
            fitViewOptions={{ padding: { x: '20px', top: '20px', bottom: '56px' }, maxZoom: 1 }}
            minZoom={0.15}
            maxZoom={1.6}
            nodesDraggable={false}
            nodesConnectable={false}
            nodesFocusable={false}
            edgesFocusable={false}
            elementsSelectable={false}
            aria-label="Import graph"
          >
            <Controls showInteractive={false} orientation="horizontal" />
          </ReactFlow>
        </GraphActions>
      </div>
    </div>
  )
}
