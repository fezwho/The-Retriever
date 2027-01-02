import { useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'

import { AskPanel } from '../components/AskPanel'
import CodeViewer, { type LineRange } from '../components/CodeViewer'
import { FileTree } from '../components/FileTree'
import { ImpactView } from '../components/ImpactView'
import { Palette } from '../components/Palette'
import { Logo, Progress, ThemeToggle } from '../components/ui'
import { api, type Repo } from '../lib/api'
import { isBusy, useRepo } from '../lib/useRepo'

const GraphView = lazy(() => import('../components/GraphView'))

type Tab = 'files' | 'code' | 'ask'
type View = 'code' | 'graph' | 'impact'
const VIEWS: [View, string][] = [
  ['code', 'Code'],
  ['graph', 'Graph'],
  ['impact', 'Impact'],
]
const TABS: [Tab, string][] = [
  ['files', 'Files'],
  ['code', 'Explore'],
  ['ask', 'Ask'],
]
const MOD = navigator.platform.startsWith('Mac') ? '⌘' : 'Ctrl '

function parseRange(value: string | null): LineRange | null {
  const match = /^(\d+)-(\d+)$/.exec(value ?? '')
  return match ? { start: Number(match[1]), end: Number(match[2]) } : null
}

function CodePane({ repo }: { repo: Repo }) {
  const [params] = useSearchParams()
  const { key } = useLocation()
  const [jump, setJump] = useState<{ line: number; at: string } | null>(null)
  const path = params.get('file')
  const lines = params.get('lines')
  const linked = useMemo(() => parseRange(lines), [lines])
  const outline = useMemo(() => (jump && jump.at === key ? { start: jump.line, end: jump.line } : null), [jump, key])
  const file = useQuery({
    queryKey: ['file', repo.id, repo.stats.commit, path],
    queryFn: () => api.file(repo.id, path!),
    enabled: path !== null,
    staleTime: Infinity, // the commit is part of the key
  })

  if (!path)
    return (
      <div className="grid h-full place-items-center p-8 text-center text-muted">
        <p className="max-w-xs text-balance">
          Choose a file, press <kbd className="font-mono text-ink">{MOD}K</kbd> to search, or ask a question.
        </p>
      </div>
    )
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-11 shrink-0 items-center gap-3 border-b border-line px-4">
        <h2 className="min-w-0 truncate font-mono text-[13px]" title={path}>
          {path}
          {linked && (
            <span className="text-evidence">
              :{linked.start}-{linked.end}
            </span>
          )}
        </h2>
        {file.data && file.data.symbols.length > 0 && (
          <select
            aria-label="Go to symbol"
            value=""
            onChange={(e) => setJump({ line: Number(e.target.value), at: key })}
            className="ml-auto w-28 shrink-0 sm:w-44 truncate rounded-md bg-raised px-2 py-1 text-xs text-ink"
          >
            <option value="">{file.data.symbols.length} symbols</option>
            {file.data.symbols.map((s) => (
              <option key={`${s.name}:${s.start_line}`} value={s.start_line}>
                {s.name}
              </option>
            ))}
          </select>
        )}
      </div>
      <div className="min-h-0 flex-1">
        {file.isPending && <p className="breathe p-5 text-muted">Opening file</p>}
        {file.isError && (
          <p role="alert" className="p-5 text-bad">
            {file.error.message}
          </p>
        )}
        {file.data && (
          <CodeViewer
            file={file.data}
            range={outline ?? linked}
            cited={outline === null}
            visit={outline ? `${key}:${outline.start}` : key}
          />
        )}
      </div>
    </div>
  )
}

function Ready({ repo }: { repo: Repo }) {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [tab, setTab] = useState<Tab>(params.has('file') ? 'code' : 'ask') // small screens show one panel
  const [palette, setPalette] = useState(false)
  const question = useRef<HTMLTextAreaElement>(null)
  const files = useQuery({ queryKey: ['files', repo.id, repo.stats.commit], queryFn: () => api.files(repo.id) })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && e.target.closest('input, textarea, select, dialog')
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPalette(true)
      } else if (e.key === '/' && !typing) {
        e.preventDefault()
        setTab('ask')
        question.current?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  // the open file and lines live in the address, so a citation can be shared and Back works
  const view = VIEWS.find(([name]) => name === params.get('view'))?.[0] ?? 'code'
  const show = useCallback(
    (view: View, path: string | null, lines?: string) => {
      const next = new URLSearchParams()
      if (view !== 'code') next.set('view', view)
      if (path) next.set('file', path)
      if (lines) next.set('lines', lines)
      navigate(`?${next}`)
      setTab('code')
    },
    [navigate],
  )
  const open = useCallback(
    (path: string, start?: number, end?: number) => show('code', path, start && end ? `${start}-${end}` : undefined),
    [show],
  )
  const focus = useCallback((path: string | null) => show('graph', path), [show])

  const pane = (name: Tab) => `${tab === name ? 'block' : 'hidden'} min-h-0 min-w-0 lg:block`
  return (
    <>
      <header className="flex h-13 shrink-0 items-center gap-3 border-b border-line px-4">
        <Logo />
        <a
          href={repo.stats.commit ? `${repo.url}/tree/${repo.stats.commit}` : repo.url}
          target="_blank"
          rel="noreferrer"
          title="Open this version on GitHub"
          className="hidden min-w-0 truncate rounded-md px-2 py-1 text-muted hover:bg-raised hover:text-ink sm:block"
        >
          {repo.owner}/{repo.name}
          {repo.stats.commit && <span className="ml-2 font-mono text-xs">{repo.stats.commit.slice(0, 7)}</span>}
        </a>
        <button
          type="button"
          onClick={() => setPalette(true)}
          className="ml-auto flex items-center gap-2 rounded-md border border-line px-2.5 py-1.5 text-xs text-muted transition-colors hover:text-ink"
        >
          <Search size={14} />
          <span className="hidden sm:inline">Find files and code</span>
          <kbd className="hidden font-mono sm:inline">{MOD}K</kbd>
        </button>
        <ThemeToggle />
      </header>
      <main className="grid min-h-0 flex-1 lg:grid-cols-[250px_minmax(0,1fr)_minmax(360px,30vw)]">
        <nav aria-label="Files" className={`${pane('files')} border-line lg:border-r`}>
          {files.isPending && <p className="breathe p-4 text-muted">Loading files</p>}
          {files.isError && (
            <p role="alert" className="p-4 text-bad">
              {files.error.message}
            </p>
          )}
          {files.data && <FileTree files={files.data} selected={params.get('file')} onSelect={view === 'graph' ? focus : open} />}
        </nav>
        <div className={pane('code')}>
          <div className="flex h-full min-h-0 flex-col">
            <div className="flex h-10 shrink-0 items-end gap-4 border-b border-line px-4" role="group" aria-label="View">
              {VIEWS.map(([name, label]) => (
                <button
                  key={name}
                  type="button"
                  aria-pressed={view === name}
                  onClick={() => show(name, params.get('file'))}
                  className={`-mb-px border-b-2 pb-2 text-[13px] ${
                    view === name ? 'border-ink font-medium text-ink' : 'border-transparent text-muted hover:text-ink'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="min-h-0 flex-1">
              <Suspense fallback={null}>
                {view === 'graph' ? (
                  <GraphView repo={repo} path={params.get('file')} onFocus={focus} onOpen={open} />
                ) : view === 'impact' ? (
                  <ImpactView repo={repo} onOpen={open} />
                ) : (
                  <CodePane repo={repo} />
                )}
              </Suspense>
            </div>
          </div>
        </div>
        <div className={`${pane('ask')} border-line bg-panel lg:border-l`}>
          <AskPanel repoId={repo.id} inputRef={question} onOpen={(p) => open(p.path, p.start_line, p.end_line)} />
        </div>
      </main>
      <div role="tablist" aria-label="Panels" className="grid shrink-0 grid-cols-3 border-t border-line lg:hidden">
        {TABS.map(([name, label]) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={tab === name}
            onClick={() => setTab(name)}
            className={`py-3 text-sm ${tab === name ? 'font-medium text-ink' : 'text-muted'}`}
          >
            {label}
          </button>
        ))}
      </div>
      {palette && files.data && (
        <Palette repoId={repo.id} files={files.data} onOpen={open} onClose={() => setPalette(false)} />
      )}
    </>
  )
}

export default function Workspace() {
  const { repoId = '' } = useParams()
  const repo = useRepo(repoId)
  if (repo.data?.status === 'ready')
    return (
      <div className="flex h-dvh flex-col">
        <Ready key={repo.data.id} repo={repo.data} />
      </div>
    )
  return (
    <div className="flex h-dvh flex-col">
      <header className="flex h-13 items-center justify-between px-4">
        <Logo />
        <ThemeToggle />
      </header>
      <main className="grid flex-1 place-items-center p-6">
        <div className="w-full max-w-sm">
          {repo.isPending && <p className="breathe text-muted">Opening repository</p>}
          {repo.isError && <p role="alert">{repo.error.message}</p>}
          {repo.data && (
            <>
              <h1 className="mb-4 text-lg font-semibold">
                {repo.data.owner}/{repo.data.name}
              </h1>
              {isBusy(repo.data) ? <Progress repo={repo.data} /> : <p className="text-bad">{repo.data.error}</p>}
            </>
          )}
          <Link to="/" className="mt-6 inline-block underline underline-offset-4">
            All repositories
          </Link>
        </div>
      </main>
    </div>
  )
}
