// Records the demo video of the running app: npm run demo (the stack must be up and httpx indexed).
// Everything on screen is the real app with real answers, at real speed. Needs ffmpeg on PATH or in FFMPEG.
import { execFileSync } from 'node:child_process'
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { chromium } from '@playwright/test'

const BASE = process.env.DEMO_URL ?? 'http://localhost:8080'
const OUT = resolve(import.meta.dirname, '../../status/demo')
const FRAMES = join(OUT, 'frames')
const VIEW = { width: 1536, height: 864 }
const SCALE = 1.25 // 1920 x 1080 pixels
rmSync(FRAMES, { recursive: true, force: true })
mkdirSync(FRAMES, { recursive: true })

// Drawn on the graphics chip: on the CPU the recording itself made answers four times slower
const browser = await chromium.launch({ channel: 'msedge', args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
const context = await browser.newContext({ viewport: VIEW, deviceScaleFactor: SCALE, colorScheme: 'dark' })
const page = await context.newPage()
page.setDefaultTimeout(30_000)

// The cursor and the captions are the only things added to the app.
await page.addInitScript(() => {
  const setup = () => {
    if (document.getElementById('demo-layer')) return
    const layer = document.createElement('div')
    layer.id = 'demo-layer'
    layer.innerHTML = `<style>
      #demo-layer{position:fixed;inset:0;width:100%;height:100%;max-width:none;max-height:none;margin:0;padding:0;border:0;background:none;color:inherit;overflow:hidden;pointer-events:none;font-family:'Geist Variable',sans-serif}
      #demo-cursor{position:absolute;left:0;top:0;width:22px;height:22px;transition:transform .55s cubic-bezier(.3,0,.15,1);transform:translate(760px,520px);filter:drop-shadow(0 2px 3px #0009)}
      #demo-ring{position:absolute;left:-13px;top:-13px;width:32px;height:32px;border-radius:50%;border:2px solid #e9b44c;opacity:0}
      #demo-ring.on{animation:ring .45s ease-out}@keyframes ring{from{opacity:1;transform:scale(.3)}to{opacity:0;transform:scale(1.4)}}
      #demo-caption{position:absolute;left:50%;bottom:34px;transform:translate(-50%,10px);opacity:0;transition:opacity .3s,transform .3s;background:#ecebe6;color:#131417;border-radius:12px;padding:12px 22px;font-size:21px;font-weight:560;letter-spacing:-.01em;box-shadow:0 14px 44px #000a;white-space:nowrap}
      #demo-caption.on{opacity:1;transform:translate(-50%,0)}
      #demo-card{position:absolute;inset:0;background:#131417;color:#ecebe6;display:grid;place-content:center;justify-items:start;gap:16px;opacity:0;transition:opacity .45s}
      #demo-card.on{opacity:1}#demo-card>*{animation:rise .7s cubic-bezier(.2,.7,.2,1) both}#demo-card>:nth-child(2){animation-delay:.15s}#demo-card>:nth-child(n+3){animation-delay:.3s}@keyframes rise{from{opacity:0;transform:translateY(14px)}}#demo-card h1{font-size:62px;font-weight:640;letter-spacing:-.035em;line-height:1.08;max-width:1050px}
      #demo-card p{font-size:25px;color:#a19f97;max-width:1000px;line-height:1.45}#demo-card b{color:#e9b44c;font-weight:560}</style>
      <div id="demo-caption"></div><div id="demo-cursor"><div id="demo-ring"></div><svg viewBox="0 0 22 22"><path d="M3 2l15 8.2-6.6 1.7L8 18.5z" fill="#fff" stroke="#131417" stroke-width="1.4"/></svg></div><div id="demo-card"></div>`
    layer.popover = 'manual' // the top layer, so that captions stay above the app's dialogs
    document.documentElement.append(layer)
    layer.showPopover()
  }
  if (document.documentElement) setup()
  document.addEventListener('DOMContentLoaded', setup)
})
const wait = (ms) => page.waitForTimeout(ms)
const caption = (text) =>
  page.evaluate((t) => {
    const el = document.getElementById('demo-caption')
    const layer = document.getElementById('demo-layer')
    layer.hidePopover()
    layer.showPopover() // back on top of a dialog that has just opened
    if (t) el.textContent = t
    el.classList.toggle('on', !!t)
  }, text)
const card = (html) =>
  page.evaluate((h) => {
    const el = document.getElementById('demo-card')
    if (h) el.innerHTML = h
    el.classList.toggle('on', !!h)
  }, html)
const moveTo = async (locator) => {
  await locator.scrollIntoViewIfNeeded()
  const box = await locator.boundingBox()
  const [x, y] = [box.x + Math.min(box.width / 2, 160), box.y + box.height / 2]
  await page.evaluate(([a, b]) => (document.getElementById('demo-cursor').style.transform = `translate(${a}px,${b}px)`), [x, y])
  await wait(620)
  await page.mouse.move(x, y)
}
const click = async (locator) => {
  await moveTo(locator)
  await page.evaluate(() => {
    const ring = document.getElementById('demo-ring')
    ring.classList.remove('on')
    void ring.offsetWidth
    ring.classList.add('on')
  })
  await locator.click()
}
const type = (locator, text) => locator.pressSequentially(text, { delay: 32 })

// CDP frames instead of Playwright's own video, which is limited to 1 Mbit/s and blurs code
const cdp = await context.newCDPSession(page)
const frames = []
cdp.on('Page.screencastFrame', ({ data, metadata, sessionId }) => {
  const file = `${String(frames.length).padStart(5, '0')}.jpg`
  frames.push({ file, at: metadata.timestamp, data }) // written at the end, to keep the disk and CPU free
  cdp.send('Page.screencastFrameAck', { sessionId }).catch(() => {})
})
const scenes = []
const scene = (name) => scenes.push({ name, at: Date.now() / 1000 })
const question = page.getByLabel('Your question')
const answers = []
const ask = async (text, done) => {
  await click(question)
  await type(question, text)
  await wait(250)
  await page.keyboard.press('Enter')
  const started = Date.now()
  await done()
  answers.push({ question: text, seconds: (Date.now() - started) / 1000 })
}

await page.goto(BASE, { waitUntil: 'networkidle' })
await card('<i></i>')
await wait(600)
await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 90, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 2 })

scene('title')
await card('<h1>Ask a codebase anything.<br>Get the lines that prove it.</h1><p>The Retriever</p>')
await wait(3400)
await card('')
scene('repos')
await caption('Any public GitHub repo, indexed on a laptop')
await wait(3000)
await click(page.getByRole('listitem').filter({ hasText: 'httpx' }).getByRole('link', { name: 'Open' }))
await question.waitFor()
await caption('')

scene('ask')
await ask('What are the default connection pool limits?', () => page.getByText(/citations? checked/).waitFor())
await caption('Every citation is checked against the code')
await wait(3000)
scene('refuse')
await caption('Ask about something that is not there')
await ask('How do I set up Kerberos authentication?', () => page.getByText('I could not find this in the indexed code.').waitFor())
await caption('It refuses instead of making something up')
await wait(3200)

scene('source')
await click(page.getByRole('button', { name: /^Source \d+: httpx\/_config\.py/ }).first())
await page.locator('.cited-line').first().waitFor()
await caption('One click opens the exact lines')
await wait(3600)

scene('search')
await caption('')
await page.keyboard.press('Control+k')
const palette = page.getByLabel('File name or description of the code')
await palette.waitFor()
await caption('Search by meaning, not only by name')
await type(palette, 'retry a failed connection')
await page.getByRole('listbox', { name: 'Results' }).getByRole('option').nth(2).waitFor()
await wait(3000)
await page.keyboard.press('Escape')

scene('graph')
await caption('See how the files depend on each other')
await click(page.getByRole('button', { name: 'Graph', exact: true }))
await page.locator('.react-flow__node').first().waitFor()
await wait(1600)
await click(page.locator('.react-flow__node').getByTitle('httpx/_models.py'))
await wait(3000)

scene('impact')
await caption('Paste an issue, get the files it probably touches')
await click(page.getByRole('button', { name: 'Impact', exact: true }))
const issue = page.getByLabel('Which code does this concern?')
await click(issue)
await type(issue, 'Digest auth fails when the server sends a second challenge')
await click(page.getByRole('button', { name: 'Find files', exact: true }))
await page.getByRole('region', { name: 'Likely files' }).waitFor()
await wait(3600)
await caption('')

scene('end')
await card(
  '<h1>The Retriever</h1><p>12 of 12 trick questions refused. <b>Every citation checked in code.</b></p><p>React, TypeScript, FastAPI, Postgres, Qdrant, Docker</p><p><b>github.com/fezwho/The-Retriever</b></p>',
)
await wait(4200)
await cdp.send('Page.stopScreencast')
const end = Date.now() / 1000
await browser.close()

for (const f of frames) writeFileSync(join(FRAMES, f.file), f.data, 'base64')
const list = frames.map((f, i) => `file 'frames/${f.file}'\nduration ${((frames[i + 1]?.at ?? end) - f.at).toFixed(4)}`)
writeFileSync(join(OUT, 'frames.txt'), `${list.join('\n')}\nfile 'frames/${frames.at(-1).file}'\n`)
const encode = '-y -loglevel error -f concat -safe 0 -i frames.txt -vf fps=30,scale=1920:1080:flags=lanczos:in_range=pc:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709,format=yuv420p -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -c:v libx264 -preset slow -crf 18 -movflags +faststart'
execFileSync(process.env.FFMPEG ?? 'ffmpeg', [...encode.split(' '), 'the-retriever-demo.mp4'], { cwd: OUT, stdio: 'inherit' })
rmSync(FRAMES, { recursive: true, force: true })
rmSync(join(OUT, 'frames.txt'))
const report = { seconds: +(end - frames[0].at).toFixed(1), frames: frames.length, answers, scenes: scenes.map((s) => ({ ...s, at: +(s.at - frames[0].at).toFixed(1) })) }
writeFileSync(join(OUT, 'report.json'), `${JSON.stringify(report, null, 1)}\n`)
console.log(JSON.stringify(report))
