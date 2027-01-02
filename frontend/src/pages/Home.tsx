import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, RotateCw } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { IconButton, Logo, Progress, ThemeToggle } from '../components/ui'
import { api, type Repo } from '../lib/api'
import { isBusy, useRepos } from '../lib/useRepo'

const count = (n: number | undefined, word: string) => `${(n ?? 0).toLocaleString()} ${word}`

function RepoRow({ repo, onReindex }: { repo: Repo; onReindex: () => void }) {
  const languages = Object.entries(repo.stats.languages ?? {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([name]) => name)
  const title = (
    <span className="text-base">
      <span className="text-muted">{repo.owner}/</span>
      <span className="font-medium">{repo.name}</span>
    </span>
  )
  return (
    <li className="grid gap-x-6 gap-y-3 py-5 sm:grid-cols-[minmax(0,1fr)_16rem_auto] sm:items-center">
      <div className="min-w-0">
        {repo.status === 'ready' ? (
          <Link to={`/r/${repo.id}`} className="underline-offset-4 hover:underline">
            {title}
          </Link>
        ) : (
          title
        )}
        {repo.status === 'failed' && <p className="mt-1 text-sm break-words text-bad">{repo.error}</p>}
        {repo.status === 'ready' && (
          <p className="mt-0.5 text-sm text-muted">
            {count(repo.stats.files, 'files')}, {count(repo.stats.chunks, 'passages')}
            {languages.length > 0 && `, mostly ${languages.join(', ')}`}
          </p>
        )}
      </div>
      <div className="text-sm text-muted">
        {isBusy(repo) ? (
          <Progress repo={repo} />
        ) : (
          repo.status === 'ready' &&
          repo.stats.commit && (
            <a
              href={`${repo.url}/tree/${repo.stats.commit}`}
              target="_blank"
              rel="noreferrer"
              className="font-mono text-xs hover:text-ink"
            >
              at {repo.stats.commit.slice(0, 7)}
            </a>
          )
        )}
      </div>
      <div className="flex items-center gap-1 sm:justify-end">
        <IconButton label={`Index ${repo.name} again`} onClick={onReindex} disabled={isBusy(repo)}>
          <RotateCw size={15} />
        </IconButton>
        {repo.status === 'ready' && (
          <Link
            to={`/r/${repo.id}`}
            className="flex items-center gap-1.5 rounded-md bg-raised px-3 py-1.5 text-sm font-medium transition-colors hover:bg-line"
          >
            Open <ArrowRight size={14} />
          </Link>
        )}
      </div>
    </li>
  )
}

export function Home() {
  const [url, setUrl] = useState('')
  const repos = useRepos()
  const queryClient = useQueryClient()
  const add = useMutation({
    mutationFn: api.addRepo,
    onSuccess: () => {
      setUrl('')
      return queryClient.invalidateQueries({ queryKey: ['repos'] })
    },
  })

  return (
    <div className="min-h-full">
      <header className="mx-auto flex max-w-5xl items-center justify-between px-5 py-4">
        <Logo />
        <ThemeToggle />
      </header>
      <main className="mx-auto max-w-5xl px-5 pt-14 pb-20 sm:pt-24">
        <h1 className="max-w-2xl text-4xl leading-[1.2] font-semibold tracking-tight text-balance sm:text-5xl">
          Ask a codebase. <span className="rounded-md bg-evidence-soft box-decoration-clone px-2 -mx-2">See the exact lines.</span>
        </h1>
        <p className="mt-5 max-w-xl text-base text-pretty text-muted">
          Every answer cites the code it came from, and the citations are checked before you see them as final. If the
          code does not answer your question, you are told so.
        </p>
        <form
          className="mt-9 max-w-xl"
          onSubmit={(e) => {
            e.preventDefault()
            if (url.trim()) add.mutate(url.trim())
          }}
        >
          <label htmlFor="repo-url" className="mb-2 block text-sm font-medium">
            Public GitHub repository
          </label>
          <div className="flex gap-2">
            <input
              id="repo-url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://github.com/encode/httpx"
              spellCheck={false}
              autoComplete="off"
              aria-invalid={add.isError}
              aria-describedby={add.isError ? 'repo-error' : undefined}
              className="min-w-0 flex-1 rounded-lg border border-line bg-panel px-3.5 py-2.5 font-mono text-sm placeholder:text-muted"
            />
            <button
              type="submit"
              disabled={!url.trim() || add.isPending}
              className="rounded-lg bg-ink px-4 py-2.5 text-sm font-medium text-bg transition-opacity hover:opacity-85 disabled:opacity-40"
            >
              Index
            </button>
          </div>
          {add.isError && (
            <p id="repo-error" role="alert" className="mt-2 text-sm text-bad">
              {add.error.message}
            </p>
          )}
        </form>

        <section className="mt-20" aria-labelledby="repos-title">
          <h2 id="repos-title" className="border-b border-line pb-3 text-sm font-medium text-muted">
            Repositories
          </h2>
          {repos.isPending && <div className="breathe mt-5 h-11 rounded-lg bg-panel" />}
          {repos.isError && (
            <p role="alert" className="py-6 text-sm">
              {repos.error.message}{' '}
              <button type="button" className="underline underline-offset-4" onClick={() => repos.refetch()}>
                Try again
              </button>
            </p>
          )}
          {repos.data?.length === 0 && (
            <p className="py-6 text-sm text-muted">Nothing indexed yet. Paste a repository address above to start.</p>
          )}
          <ul className="divide-y divide-line">
            {repos.data?.map((repo) => (
              <RepoRow key={repo.id} repo={repo} onReindex={() => add.mutate(repo.url)} />
            ))}
          </ul>
        </section>
      </main>
    </div>
  )
}
