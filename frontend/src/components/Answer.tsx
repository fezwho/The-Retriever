import { Check, CircleAlert, ExternalLink, SearchX } from 'lucide-react'
import Markdown from 'react-markdown'

import type { Passage } from '../lib/api'
import { remarkCitations } from '../lib/remarkCitations'
import type { Exchange } from '../store'

type Open = (passage: Passage) => void

const place = (p: Passage) => `${p.path}:${p.start_line}-${p.end_line}`

function Chip({ n, passage, checked, onOpen }: { n: string; passage?: Passage; checked: boolean; onOpen: Open }) {
  if (!passage) return <span className="text-muted">[{n}]</span>
  return (
    <button
      type="button"
      title={place(passage)}
      aria-label={`Source ${n}: ${place(passage)}`}
      onClick={() => onOpen(passage)}
      className={`mx-0.5 inline-grid h-[18px] min-w-[18px] place-items-center rounded px-1 align-[1px] font-mono text-[11px] font-medium transition-colors ${
        checked ? 'bg-evidence-soft text-evidence hover:bg-evidence hover:text-bg' : 'bg-raised text-muted'
      }`}
    >
      {n}
    </button>
  )
}

function Sources({ exchange, onOpen }: { exchange: Exchange; onOpen: Open }) {
  const { passages, cited } = exchange
  if (passages.length === 0) return null
  const row = (p: Passage) => (
    <li key={p.n} className="flex items-center">
      <button
        type="button"
        onClick={() => onOpen(p)}
        className="group flex min-w-0 flex-1 items-center gap-2 rounded-md px-1.5 py-1 text-left hover:bg-raised"
      >
        <span className={`w-4 shrink-0 text-center font-mono text-[11px] ${cited.includes(p.n) ? 'text-evidence' : 'text-muted'}`}>
          {p.n}
        </span>
        <span className="min-w-0 truncate font-mono text-xs">
          {p.path}
          <span className="text-muted">
            :{p.start_line}-{p.end_line}
          </span>
        </span>
      </button>
      {p.url && (
        <a
          href={p.url}
          target="_blank"
          rel="noreferrer"
          aria-label={`Open ${place(p)} on GitHub`}
          className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-ink"
        >
          <ExternalLink size={13} />
        </a>
      )}
    </li>
  )
  const used = passages.filter((p) => cited.includes(p.n))
  const rest = passages.filter((p) => !cited.includes(p.n))
  return (
    <div className="mt-4 -ml-1.5">
      {used.length > 0 && <ul>{used.map(row)}</ul>}
      {rest.length > 0 && (
        <details>
          <summary className="cursor-pointer rounded-md px-1.5 py-1 text-xs text-muted hover:text-ink">
            {used.length > 0 ? `${rest.length} more passages were read` : `${rest.length} passages were read`}
          </summary>
          <ul>{rest.map(row)}</ul>
        </details>
      )}
    </div>
  )
}

function Status({ exchange }: { exchange: Exchange }) {
  const { phase, cited, provider, totalMs } = exchange
  const cost = totalMs !== undefined && (
    <span className="ml-auto pl-2 font-mono text-[11px] whitespace-nowrap text-muted">
      {provider && `${provider} `}
      {(totalMs / 1000).toFixed(1)} s
    </span>
  )
  const line = (content: React.ReactNode, tone = 'text-muted') => (
    <p className={`mt-3 flex items-center gap-1.5 text-xs ${tone}`}>
      {content}
      {cost}
    </p>
  )
  if (phase === 'searching') return line(<span className="breathe">Searching the code</span>)
  if (phase === 'drafting') return line(<span className="breathe">Draft, citations not checked yet</span>)
  if (phase === 'answered')
    return line(
      <>
        <Check size={14} />
        {cited.length === 1 ? '1 citation checked' : `${cited.length} citations checked`}
      </>,
      'text-good',
    )
  if (phase === 'refused') return line(exchange.reason && <span>Why: {exchange.reason}.</span>)
  if (phase === 'stopped') return line('Stopped')
  return null
}

export function Answer({ exchange, onOpen }: { exchange: Exchange; onOpen: Open }) {
  const { phase, text, passages } = exchange
  const problem = phase === 'refused' || phase === 'error'
  return (
    <article className="py-6">
      <h3 className="mb-3 text-[15px] font-medium text-balance">{exchange.question}</h3>
      {problem ? (
        <p className={`flex items-start gap-2 ${phase === 'error' ? 'text-bad' : ''}`}>
          {phase === 'error' ? (
            <CircleAlert size={16} className="mt-0.5 shrink-0" />
          ) : (
            <SearchX size={16} className="mt-0.5 shrink-0 text-muted" />
          )}
          {text}
        </p>
      ) : (
        <div className={`answer transition-colors duration-500 ${phase === 'drafting' ? 'text-muted' : ''}`}>
          <Markdown
            remarkPlugins={[remarkCitations]}
            components={{
              a: ({ href, children }) => {
                const n = /^#cite-(\d+)$/.exec(href ?? '')?.[1]
                if (!n) return <>{children}</> // text written by a model may not carry links to other sites
                return (
                  <Chip n={n} passage={passages[Number(n) - 1]} checked={phase === 'answered'} onOpen={onOpen} />
                )
              },
              img: () => null, // nor load images: an address can leak data
            }}
          >
            {text}
          </Markdown>
        </div>
      )}
      <Status exchange={exchange} />
      {phase === 'answered' && exchange.unsupported.length > 0 && (
        <p className="mt-2 text-xs text-muted">
          Not found word for word in the sources:{' '}
          {exchange.unsupported.map((name, i) => (
            <span key={name}>
              {i > 0 && ', '}
              <code className="font-mono break-words">{name}</code>
            </span>
          ))}
        </p>
      )}
      {phase !== 'drafting' && phase !== 'searching' && <Sources exchange={exchange} onOpen={onOpen} />}
    </article>
  )
}
