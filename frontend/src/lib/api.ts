export type RepoStatus = 'queued' | 'indexing' | 'ready' | 'failed'
export type SearchMode = 'hybrid' | 'dense' | 'bm25'

export interface Repo {
  id: string
  url: string
  owner: string
  name: string
  status: RepoStatus
  job_id: string | null
  error: string | null
  indexed_at: string | null
  stats: {
    files?: number
    chunks?: number
    commit?: string
    languages?: Record<string, number>
    redactions?: Record<string, number>
  }
}
export interface Job {
  id: string
  status: 'queued' | 'running' | 'done' | 'failed'
  progress: number
}
export interface FileEntry {
  path: string
  language: string
}
export interface CodeSymbol {
  name: string
  kind: string
  start_line: number
}
export interface FileContent extends FileEntry {
  content: string
  symbols: CodeSymbol[]
}
export interface Graph {
  files: FileEntry[]
  imports: [from: string, to: string][]
}
export interface Hit {
  path: string
  symbol: string
  start_line: number
  end_line: number
  text: string
  score: number
}
export interface Passage extends Hit {
  n: number
  language: string
  url: string | null
}

export interface ImpactFile {
  path: string
  score: number
  named: boolean
  symbols: { name: string; start_line: number; end_line: number }[]
  relevant: boolean | null
}
export interface Impact {
  source: ImpactFile[]
  other: ImpactFile[]
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function failure(res: Response): Promise<ApiError> {
  const body = await res.json().catch(() => null)
  const detail = body?.detail
  // validation errors arrive as a list, everything else as a sentence
  const message = Array.isArray(detail) ? detail[0]?.msg?.replace(/^Value error, /, '') : detail
  return new ApiError(res.status, message || (res.status >= 500 ? 'The server is not reachable.' : 'Request failed.'))
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init).catch(() => {
    throw new ApiError(0, 'The server is not reachable.')
  })
  if (!res.ok) throw await failure(res)
  return res.status === 204 ? (undefined as T) : res.json()
}

const post = (body: unknown, signal?: AbortSignal, method = 'POST'): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
  signal,
})

export const api = {
  repos: () => request<Repo[]>('/repos'),
  repo: (id: string) => request<Repo>(`/repos/${id}`),
  addRepo: (url: string) => request<Repo>('/repos', post({ url })),
  job: (id: string) => request<Job>(`/jobs/${id}`),
  files: (id: string) => request<FileEntry[]>(`/repos/${id}/files`),
  file: (id: string, path: string) =>
    request<FileContent>(`/repos/${id}/files/content?path=${encodeURIComponent(path)}`),
  graph: (id: string) => request<Graph>(`/repos/${id}/graph`),
  impact: (id: string, text: string) => request<Impact>(`/repos/${id}/impact`, post({ text })),
  mark: (id: string, text: string, path: string, relevant: boolean | null) =>
    request<void>(`/repos/${id}/impact/marks`, post({ text, path, relevant }, undefined, 'PUT')),
  search: (id: string, query: string, mode: SearchMode) =>
    request<Hit[]>(`/repos/${id}/search`, post({ query, mode, k: 15 })),
}

export type AskEvent =
  | { type: 'sources'; data: { passages: Passage[] } }
  | { type: 'provider'; data: { name: string } }
  | { type: 'token'; data: { text: string } }
  | { type: 'citations'; data: { cited: number[]; problems: string[]; unsupported: string[] } }
  | {
      type: 'done'
      data: {
        status: 'answered' | 'refused'
        answer: string
        reason: string | null
        timings_ms: Record<string, number>
      }
    }
  | { type: 'error'; data: { message: string } }

/** EventSource cannot send a POST body, so this reads the event stream from fetch. */
export async function* ask(repoId: string, question: string, signal: AbortSignal): AsyncGenerator<AskEvent> {
  const res = await fetch(`/api/repos/${repoId}/ask`, post({ question }, signal))
  if (!res.ok || !res.body) throw await failure(res)
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += value
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() ?? '' // the last piece may be cut in the middle of an event
    for (const block of blocks) {
      const type = /^event: (.*)$/m.exec(block)?.[1]
      const data = /^data: (.*)$/m.exec(block)?.[1]
      if (type && data) yield { type, data: JSON.parse(data) } as AskEvent
    }
  }
}
