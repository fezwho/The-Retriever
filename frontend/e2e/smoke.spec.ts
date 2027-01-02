import { expect, type Page, test } from '@playwright/test'

// The API is answered here, so this checks the interface only: no database, no models, no network.

const ID = '11111111-1111-1111-1111-111111111111'
const AUTH = Array.from({ length: 80 }, (_, i) => (i === 39 ? 'def build_header(challenge):' : `line_${i + 1} = ${i}`))
const REPO = {
  id: ID,
  url: 'https://github.com/acme/shop',
  owner: 'acme',
  name: 'shop',
  status: 'ready',
  job_id: null,
  error: null,
  indexed_at: '2026-12-31T10:00:00Z',
  stats: { files: 3, chunks: 12, commit: 'abcdef1234567', languages: { python: 3 } },
}
const FILES = ['shop/__init__.py', 'shop/auth.py', 'shop/client.py'].map((path) => ({ path, language: 'python' }))
const PASSAGE = {
  n: 1, path: 'shop/auth.py', start_line: 40, end_line: 44, symbol: 'build_header', language: 'python',
  score: 3, text: 'def build_header(challenge):', url: null,
}
const event = (type: string, data: unknown) => `event: ${type}\ndata: ${JSON.stringify(data)}\n\n`
const DRAFT = event('sources', { passages: [PASSAGE] }) + event('provider', { name: 'groq' }) + event('token', { text: 'The draft says [1].' })

async function mockApi(page: Page, answer: string) {
  const marks: unknown[] = []
  await page.route('**/api/**', async (route) => {
    const request = route.request()
    const { pathname, searchParams } = new URL(request.url())
    const path = pathname.replace('/api', '')
    const json = (body: unknown) => route.fulfill({ json: body })
    if (path === '/repos') return json([REPO])
    if (path === `/repos/${ID}`) return json(REPO)
    if (path === `/repos/${ID}/files`) return json(FILES)
    if (path === `/repos/${ID}/files/content`)
      return json({ path: searchParams.get('path'), language: 'python', content: AUTH.join('\n'), symbols: [] })
    if (path === `/repos/${ID}/graph`)
      return json({ files: FILES, imports: [['shop/__init__.py', 'shop/client.py'], ['shop/client.py', 'shop/auth.py']] })
    if (path === `/repos/${ID}/ask`) return route.fulfill({ contentType: 'text/event-stream', body: answer })
    if (path === `/repos/${ID}/impact`) {
      const symbols = [{ name: 'build_header', start_line: 40, end_line: 44 }]
      return json({ source: [{ path: 'shop/auth.py', score: 0.4, named: true, symbols, relevant: null }], other: [] })
    }
    if (path === `/repos/${ID}/impact/marks`) {
      marks.push(request.postDataJSON())
      return route.fulfill({ status: 204 })
    }
    if (path === `/repos/${ID}/search`) return json([PASSAGE])
    return route.fulfill({ status: 404, json: { detail: `not mocked: ${path}` } })
  })
  return marks
}

let problems: string[]
test.beforeEach(({ page }) => {
  problems = []
  page.on('pageerror', (error) => problems.push(error.message))
  page.on('console', (message) => message.type() === 'error' && problems.push(message.text()))
})
test.afterEach(() => expect(problems).toEqual([]))

test('open a repo, ask, and follow the citation to its lines', async ({ page }) => {
  const text = 'It is built in `build_header` [1].'
  await mockApi(
    page,
    DRAFT +
      event('citations', { cited: [1], problems: [], unsupported: [] }) +
      event('done', { status: 'answered', answer: text, reason: null, timings_ms: { total: 4200 } }),
  )
  await page.goto('/')
  await page.getByRole('link', { name: 'Open' }).click()
  await page.getByLabel('Your question').fill('How is the header built?')
  await page.keyboard.press('Enter')

  await expect(page.getByText('1 citation checked')).toBeVisible()
  await expect(page.getByText('The draft says')).toHaveCount(0)
  await page.getByRole('button', { name: 'Source 1: shop/auth.py:40-44' }).first().click()
  await expect(page).toHaveURL(/file=shop%2Fauth\.py&lines=40-44/)
  await expect(page.locator('.cited-line')).toHaveCount(5)
  await expect(page.locator('.view-line', { hasText: 'build_header' })).toBeInViewport()
})

test('a refusal or a cut connection removes the unchecked draft', async ({ page }) => {
  const refusal = 'I could not find this in the indexed code.'
  await mockApi(
    page,
    DRAFT + event('done', { status: 'refused', answer: refusal, reason: 'the draft answer has no citation', timings_ms: { total: 900 } }),
  )
  await page.goto(`/r/${ID}`)
  await page.getByLabel('Your question').fill('How does it use gRPC?')
  await page.keyboard.press('Enter')
  await expect(page.getByText(refusal)).toBeVisible()
  await expect(page.getByText('The draft says')).toHaveCount(0)

  await page.unrouteAll()
  await mockApi(page, DRAFT) // ends without `done`
  await page.getByLabel('Your question').fill('And over HTTP?')
  await page.keyboard.press('Enter')
  await expect(page.getByText('The connection ended before the answer was checked.')).toBeVisible()
  await expect(page.getByText('The draft says')).toHaveCount(0)
})

test('walk the import graph and open a file from it', async ({ page }) => {
  await mockApi(page, '')
  await page.goto(`/r/${ID}`)
  await page.getByRole('button', { name: 'Graph' }).click()
  await expect(page.locator('.react-flow__node')).toHaveCount(3)
  await page.locator('.react-flow__node').getByTitle('shop/client.py').click()
  await expect(page.getByText('imports 1, imported by 1')).toBeVisible()
  await page.getByRole('button', { name: 'Open code' }).click()
  await expect(page.getByRole('heading', { name: 'shop/client.py' })).toBeVisible()
})

test('find the files for an issue, mark one, and come back to the list', async ({ page }) => {
  const marks = await mockApi(page, '')
  await page.goto(`/r/${ID}?view=impact`)
  await page.getByLabel('Which code does this concern?').fill('Login fails after a redirect')
  await page.getByRole('button', { name: 'Find files', exact: true }).click()
  const yes = page.getByRole('button', { name: 'shop/auth.py is relevant' })
  await yes.click()
  await expect(yes).toHaveAttribute('aria-pressed', 'true')
  expect(marks).toEqual([{ text: 'Login fails after a redirect', path: 'shop/auth.py', relevant: true }])

  await page.getByRole('button', { name: 'build_header' }).click()
  await expect(page.locator('.cited-line')).toHaveCount(5)
  await page.goBack()
  await expect(yes).toHaveAttribute('aria-pressed', 'true')
})

test('search does not claim "No matches" before it has searched', async ({ page }) => {
  await mockApi(page, '')
  await page.goto(`/r/${ID}`)
  await page.getByRole('button', { name: /Find files and code/ }).click()
  await page.getByLabel('File name or description of the code').fill('retry a failed connection')
  await expect(page.getByText(/^(No matches\.|Searching the code)$/)).toHaveText('Searching the code', { timeout: 200 })
  await expect(page.getByRole('option', { name: /shop\/auth\.py/ })).toBeVisible()
})
