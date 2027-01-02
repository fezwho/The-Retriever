import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, X } from 'lucide-react'
import { useState } from 'react'

import { api, type Impact, type ImpactFile, type Repo } from '../lib/api'
import { useStore } from '../store'

const MIN = 10 // the API limits
const MAX = 10_000

type Open = (path: string, start?: number, end?: number) => void

function Mark({ label, active, onClick, children }: {
  label: string
  active: boolean
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={active}
      onClick={onClick}
      className={`grid size-7 place-items-center rounded-md border transition-colors ${
        active ? 'border-ink bg-ink text-bg' : 'border-line text-muted hover:text-ink'
      }`}
    >
      {children}
    </button>
  )
}

function FileRow({ file, top, onOpen, onMark }: {
  file: ImpactFile
  top: number
  onOpen: Open
  onMark: (relevant: boolean | null) => void
}) {
  const best = file.symbols[0]
  return (
    <li className={`flex items-start gap-4 py-3.5 transition-opacity ${file.relevant === false ? 'opacity-50' : ''}`}>
      <div className="min-w-0 flex-1">
        <button
          type="button"
          onClick={() => onOpen(file.path, best?.start_line, best?.end_line)}
          className="max-w-full truncate text-left font-mono text-[13px] underline-offset-4 hover:underline"
        >
          {file.path}
        </button>
        {file.named && <span className="ml-2 text-xs text-muted">named in the text</span>}
        {file.symbols.length > 0 && (
          <ul className="mt-1.5 flex flex-wrap gap-1.5">
            {file.symbols.map((s) => (
              <li key={s.name} className="max-w-full">
                <button
                  type="button"
                  title={`Lines ${s.start_line} to ${s.end_line}`}
                  onClick={() => onOpen(file.path, s.start_line, s.end_line)}
                  className="max-w-full truncate rounded-md bg-raised px-2 py-0.5 font-mono text-xs text-muted hover:text-ink"
                >
                  {s.name}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="mt-1.5 hidden w-24 items-center gap-2 sm:flex" title="Search score. It orders the files and is not a probability.">
        <div className="h-1 flex-1 overflow-hidden rounded-full bg-raised">
          <div className="h-full rounded-full bg-muted" style={{ width: `${top ? (file.score / top) * 100 : 0}%` }} />
        </div>
        <span className="font-mono text-[11px] text-muted tabular-nums">{file.score.toFixed(2)}</span>
      </div>
      <div className="flex gap-1">
        <Mark
          label={`${file.path} is relevant`}
          active={file.relevant === true}
          onClick={() => onMark(file.relevant === true ? null : true)}
        >
          <Check size={14} />
        </Mark>
        <Mark
          label={`${file.path} is not relevant`}
          active={file.relevant === false}
          onClick={() => onMark(file.relevant === false ? null : false)}
        >
          <X size={14} />
        </Mark>
      </div>
    </li>
  )
}

export function ImpactView({ repo, onOpen }: { repo: Repo; onOpen: Open }) {
  // kept in the store: opening a result leaves this view, and Back must find the text and the list again
  const submitted = useStore((s) => s.issues[repo.id] ?? '')
  const setIssue = useStore((s) => s.setIssue)
  const [text, setText] = useState(submitted)
  const queryClient = useQueryClient()
  const queryKey = ['impact', repo.id, repo.indexed_at, submitted]
  const impact = useQuery({
    queryKey,
    queryFn: () => api.impact(repo.id, submitted),
    enabled: submitted !== '',
    staleTime: Infinity,
  })
  const mark = useMutation({
    mutationFn: ({ path, relevant }: { path: string; relevant: boolean | null }) =>
      api.mark(repo.id, submitted, path, relevant),
    onSuccess: (_, { path, relevant }) => {
      const apply = (files: ImpactFile[]) => files.map((f) => (f.path === path ? { ...f, relevant } : f))
      queryClient.setQueryData<Impact>(queryKey, (old) => old && { source: apply(old.source), other: apply(old.other) })
    },
  })

  const list = (files: ImpactFile[]) => {
    const top = Math.max(0, ...files.map((f) => f.score))
    return (
      <ul className="divide-y divide-line">
        {files.map((file) => (
          <FileRow
            key={file.path}
            file={file}
            top={top}
            onOpen={onOpen}
            onMark={(relevant) => mark.mutate({ path: file.path, relevant })}
          />
        ))}
      </ul>
    )
  }
  const ready = text.trim().length >= MIN
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-5 py-6">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (ready) setIssue(repo.id, text.trim())
          }}
        >
          <label htmlFor="issue" className="text-lg font-semibold tracking-tight">
            Which code does this concern?
          </label>
          <p id="issue-help" className="mt-1 mb-3 text-muted">
            Paste an issue, a pull request description or a traceback.
          </p>
          <textarea
            id="issue"
            aria-describedby="issue-help"
            value={text}
            maxLength={MAX}
            rows={6}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) e.currentTarget.form?.requestSubmit()
            }}
            className="block w-full resize-y rounded-lg border border-line bg-panel px-3.5 py-2.5"
          />
          <div className="mt-2.5 flex items-center justify-between gap-3">
            <span className="text-xs text-muted">
              {text.length > MAX - 1000 ? `${MAX - text.length} characters left` : ''}
            </span>
            <button
              type="submit"
              disabled={!ready || impact.isFetching}
              className="rounded-lg bg-ink px-4 py-2 font-medium text-bg transition-opacity hover:opacity-85 disabled:opacity-40"
            >
              Find files
            </button>
          </div>
        </form>

        {impact.isFetching && <p className="breathe mt-8 text-muted">Searching the code</p>}
        {impact.isError && (
          <p role="alert" className="mt-8 text-bad">
            {impact.error.message}
          </p>
        )}
        {mark.isError && (
          <p role="alert" className="mt-8 text-bad">
            The mark was not saved. {mark.error.message}
          </p>
        )}
        {impact.data && !impact.isFetching && (
          <section aria-label="Likely files" className="mt-8">
            <h2 className="border-b border-line pb-2.5 text-sm font-medium text-muted">Likely files, best match first</h2>
            {impact.data.source.length > 0 ? (
              list(impact.data.source)
            ) : (
              <p className="py-5 text-muted">No source files matched.</p>
            )}
            {impact.data.other.length > 0 && (
              <details className="mt-4">
                <summary className="cursor-pointer py-1 text-sm text-muted hover:text-ink">
                  {impact.data.other.length} tests, docs and config files
                </summary>
                {list(impact.data.other)}
              </details>
            )}
            <p className="mt-5 text-xs text-muted">
              This is a search, so some files will not fit. Your marks are saved with this text.
            </p>
          </section>
        )}
      </div>
    </div>
  )
}
