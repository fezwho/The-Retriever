import { Moon, Sun } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router'

import type { Repo } from '../lib/api'
import { useProgress } from '../lib/useRepo'
import { useStore } from '../store'

export function Logo() {
  return (
    <Link to="/" className="flex items-center gap-2.5 font-semibold tracking-tight whitespace-nowrap">
      <svg viewBox="0 0 20 20" className="size-5" aria-hidden="true">
        <path d="M3 4h14M3 16h9" stroke="var(--muted)" strokeWidth="2" strokeLinecap="round" />
        <rect x="1" y="7.5" width="18" height="5" rx="1.5" fill="var(--evidence)" />
      </svg>
      The Retriever
    </Link>
  )
}

export function IconButton({ label, children, ...rest }: { label: string; children: ReactNode } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className="grid size-8 shrink-0 place-items-center rounded-md text-muted transition-colors hover:bg-raised hover:text-ink disabled:opacity-40"
      {...rest}
    >
      {children}
    </button>
  )
}

export function ThemeToggle() {
  const { theme, toggleTheme } = useStore()
  return (
    <IconButton label={theme === 'dark' ? 'Use light theme' : 'Use dark theme'} onClick={toggleTheme}>
      {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
    </IconButton>
  )
}

export function Progress({ repo }: { repo: Repo }) {
  const progress = useProgress(repo)
  // the steps the worker reports: clone up to 15%, then embedding
  const step = repo.status === 'queued' ? 'Waiting for a worker' : progress < 15 ? 'Cloning' : 'Embedding code'
  return (
    <div className="w-full">
      <div className="mb-1.5 flex justify-between text-xs text-muted">
        <span>{step}</span>
        <span className="font-mono tabular-nums">{progress}%</span>
      </div>
      <div
        role="progressbar"
        aria-label={`Indexing ${repo.name}`}
        aria-valuenow={progress}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1 overflow-hidden rounded-full bg-raised"
      >
        <div className="h-full rounded-full bg-ink transition-[width] duration-700" style={{ width: `${progress}%` }} />
      </div>
    </div>
  )
}
