export interface Source {
  id: number
  source: string
  page: number
  score: number
  snippet: string
}

export type StreamEvent =
  | { type: 'sources'; sources: Source[] }
  | { type: 'step'; tool: string; input: Record<string, unknown>; result: string }
  | { type: 'token'; text: string }
  | { type: 'done' }
  | { type: 'error'; detail: string }

export async function* askStream(question: string, signal: AbortSignal, agent = false): AsyncGenerator<StreamEvent> {
  const res = await fetch(agent ? '/api/agent/stream' : '/api/ask/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message: question }),
    signal,
  })
  if (!res.ok || !res.body) throw new Error(`Request failed: ${res.status}`)

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    const blocks = buffer.split('\n\n')   // one SSE event per blank-line-separated block
    buffer = blocks.pop() ?? ''           // the last piece may be incomplete, so keep it
    for (const block of blocks) {
      const event = /^event: (.+)$/m.exec(block)?.[1]
      const data = /^data: (.+)$/m.exec(block)?.[1]
      if (!event || !data) continue
      yield { type: event, ...JSON.parse(data) } as StreamEvent
    }
  }
}

export async function uploadPdf(file: File): Promise<{ filename: string; chunks: number }> {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch('/api/documents', { method: 'POST', body: form })
  if (!res.ok) throw new Error((await res.json()).detail ?? 'Upload failed')
  return res.json()
}
