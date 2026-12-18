import { useRef, useState } from 'react'
import { askStream, uploadPdf, type Source, type StreamEvent } from './api'
import './App.css'

type Step = Extract<StreamEvent, { type: 'step' }>

interface Message {
  role: 'user' | 'assistant'
  text: string
  sources?: Source[]
  steps?: Step[]
}

export default function App() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const [agent, setAgent] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  async function onUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    setStatus(`Indexing ${file.name}...`)
    try {
      const r = await uploadPdf(file)
      setStatus(`Indexed ${r.filename} (${r.chunks} chunks)`)
    } catch (err) {
      setStatus(err instanceof Error ? err.message : 'Upload failed')
    }
    e.target.value = ''
  }

  async function send() {
    const question = input.trim()
    if (!question || busy) return
    setInput('')
    setBusy(true)
    // add the user message plus an empty assistant message that fills in as tokens arrive
    setMessages((m) => [...m, { role: 'user', text: question }, { role: 'assistant', text: '' }])
    // functional update: always builds on the latest state, even with many rapid token events
    const updateLast = (fn: (msg: Message) => Message) =>
      setMessages((m) => m.map((msg, i) => (i === m.length - 1 ? fn(msg) : msg)))

    abortRef.current = new AbortController()
    try {
      for await (const ev of askStream(question, abortRef.current.signal, agent)) {
        if (ev.type === 'sources') updateLast((msg) => ({ ...msg, sources: ev.sources }))
        else if (ev.type === 'step') updateLast((msg) => ({ ...msg, steps: [...(msg.steps ?? []), ev] }))
        else if (ev.type === 'token') updateLast((msg) => ({ ...msg, text: msg.text + ev.text }))
        else if (ev.type === 'error') updateLast((msg) => ({ ...msg, text: ev.detail }))
      }
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        updateLast((msg) => ({ ...msg, text: 'Something went wrong. Please try again.' }))
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="app">
      <header>
        <h1>The Retriever</h1>
        <label>
          <input type="checkbox" checked={agent} onChange={(e) => setAgent(e.target.checked)} /> Agent mode
        </label>
        <label className="upload">
          Upload PDF
          <input type="file" accept="application/pdf" onChange={onUpload} hidden />
        </label>
        <span className="status">{status}</span>
      </header>

      <section className="messages">
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <p>{m.text || (busy ? '...' : '')}</p>
            {m.steps && m.steps.length > 0 && (
              <details>
                <summary>{m.steps.length} agent steps</summary>
                {m.steps.map((s, i) => (
                  <blockquote key={i}>
                    <strong>{s.tool}</strong> {JSON.stringify(s.input)}
                    <br />
                    result: {s.result}
                  </blockquote>
                ))}
              </details>
            )}
            {m.sources && m.sources.length > 0 && (
              <details>
                <summary>{m.sources.length} sources</summary>
                {m.sources.map((s) => (
                  <blockquote key={s.id}>
                    <strong>[{s.id}] {s.source}, p.{s.page}</strong> (score {s.score})
                    <br />
                    {s.snippet}...
                  </blockquote>
                ))}
              </details>
            )}
          </div>
        ))}
      </section>

      <form onSubmit={(e) => { e.preventDefault(); send() }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask about your documents" />
        {busy ? (
          <button type="button" onClick={() => abortRef.current?.abort()}>Stop</button>
        ) : (
          <button type="submit">Send</button>
        )}
      </form>
    </main>
  )
}