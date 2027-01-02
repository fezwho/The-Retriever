import assert from 'node:assert/strict'
import { test } from 'node:test'

import { ask, type AskEvent } from './api.ts'
import { isTest, neighbours, overview } from './graph.ts'
import { remarkCitations } from './remarkCitations.ts'
import { parents, visibleRows } from './tree.ts'

const files = ['b.py', 'src/z.py', 'src/lib/a.py', 'A.md'].map((path) => ({ path, language: 'x' }))

test('the tree lists folders first and hides closed ones', () => {
  assert.deepEqual(visibleRows(files, new Set()).map((r) => r.path), ['src', 'A.md', 'b.py'])
  assert.deepEqual(
    visibleRows(files, new Set(['src', 'src/lib'])).map((r) => `${r.depth} ${r.path}`),
    ['0 src', '1 src/lib', '2 src/lib/a.py', '1 src/z.py', '0 A.md', '0 b.py'],
  )
  assert.deepEqual(parents('src/lib/a.py'), ['src', 'src/lib'])
})

test('citations become links, code is left alone', () => {
  const tree = {
    type: 'root',
    children: [
      { type: 'text', value: 'Yes [1, 12]. No [x].' },
      { type: 'inlineCode', value: 'items[0]' },
    ],
  }
  remarkCitations()(tree)
  const urls = tree.children.map((n) => (n as { url?: string }).url).filter(Boolean)
  assert.deepEqual(urls, ['#cite-1', '#cite-12'])
  assert.equal(tree.children.at(-1)?.value, 'items[0]')
})

test('the event stream survives cuts inside events and inside characters', async (t) => {
  const bytes = new TextEncoder().encode(
    'event: token\ndata: {"text": "naïve ✓"}\n\nevent: error\ndata: {"message": "stop"}\n\n',
  )
  for (const size of [1, 7, bytes.length]) {
    const body = new ReadableStream({
      start(controller) {
        for (let i = 0; i < bytes.length; i += size) controller.enqueue(bytes.slice(i, i + size))
        controller.close()
      },
    })
    t.mock.method(globalThis, 'fetch', async () => new Response(body))
    const events: AskEvent[] = []
    for await (const event of ask('r', 'q', new AbortController().signal)) events.push(event)
    assert.deepEqual(events, [
      { type: 'token', data: { text: 'naïve ✓' } },
      { type: 'error', data: { message: 'stop' } },
    ])
  }
})

test('the overview goes from files that use others to files others rely on, even with a circle', () => {
  const entries = ['a', 'b', 'c', 'alone'].map((path) => ({ path, language: 'x' }))
  const imports: [string, string][] = [['a', 'b'], ['a', 'c'], ['b', 'c'], ['c', 'b']]
  const placed = overview(entries, imports, 80)
  assert.deepEqual(placed.map((p) => p.path), ['a', 'b', 'c']) // a file without imports is not drawn
  assert.ok(placed[0].x < placed[1].x && placed[1].x <= placed[2].x)
  assert.equal(overview(entries, imports, 2).length, 2)
})

test('a file sits between its importers and its imports, and nothing overlaps', () => {
  const imports: [string, string][] = [
    ...Array.from({ length: 30 }, (_, i): [string, string] => [`user${i}`, 'x']),
    ['x', 'used'],
    ['x', 'user0'], // imports each other: drawn once
  ]
  const placed = neighbours('x', imports)
  assert.equal(placed.length, 32)
  assert.equal(new Set(placed.map((p) => `${p.x},${p.y}`)).size, 32)
  assert.ok(placed.every((p) => (p.path.startsWith('user') ? p.x < 0 : p.path === 'x' ? p.x === 0 : p.x > 0)))
})

test('test files are recognized', () => {
  assert.deepEqual(
    ['tests/a.py', 'pkg/test_a.py', 'web/a.test.ts', 'httpx/_api.py', 'src/latest.py', 'contest/a.py'].map(isTest),
    [true, true, true, false, false, false],
  )
})
