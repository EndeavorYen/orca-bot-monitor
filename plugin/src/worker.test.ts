// Runs the real worker over a mock host. It spawns the real `python monitor.py --demo --json`
// from the repo root, so it also proves a worker can run a child process and read its output.
import { assert, mockHost, mountWorker, test } from 'orca/testing'
import * as main from './worker'
import type { InboxResult } from './protocol'

test('reads monitor.py --demo --json and updates the status bar', async () => {
  const host = mockHost({ settings: { demo: true, language: 'auto' } })
  const worker = await mountWorker(main, { host })
  const r = (await worker.request('inbox.get', { force: true, lang: 'zh-TW' })) as InboxResult
  assert.ok(r.ok, r.ok ? '' : r.error)
  if (!r.ok) return
  assert.equal(r.demo, true)
  assert.equal(r.inbox.count, 3)
  assert.equal(r.inbox.text.en.answer, '3 things need you')
  assert.equal(r.inbox.text['zh-TW'].answer, '有 3 件事要你處理')
  const updates = host.callsOf('statusBar.update') as { text: string; tone: string; tooltip: string }[]
  const lastUpdate = updates[updates.length - 1]
  // Demo data is marked and never alarming: a demo marker and a neutral tone, even at 6 days.
  assert.equal(lastUpdate.text, '示範 3 · 最久 6 天')
  assert.equal(lastUpdate.tone, 'neutral')
  assert.equal(lastUpdate.tooltip, '有 3 件事要你處理, 最久等了 6 天 (示範資料). 點一下重新整理。 第一件：工作 153 · Switch image CDN')
  assert.ok(lastUpdate.tooltip.length <= 200)
  // A second read inside the TTL reuses the answer: no new process, no new status update.
  const before = updates.length
  await worker.request('inbox.get', {})
  assert.equal(host.callsOf('statusBar.update').length, before)
  assert.deepEqual(worker.refusals, [])
  await worker.deactivate()
})

test('a missing python shows an error, not a crash', async () => {
  const host = mockHost({ settings: { python: 'no-such-python-for-spike', language: 'en' } })
  const worker = await mountWorker(main, { host })
  const r = (await worker.request('inbox.get', { force: true })) as InboxResult
  assert.equal(r.ok, false)
  const updates = host.callsOf('statusBar.update') as { text: string; tooltip: string }[]
  assert.equal(updates[updates.length - 1].text, 'Monitor error')
  assert.match(updates[updates.length - 1].tooltip, /Python was not found\. Set "Python command"/)
  await worker.deactivate()
})

test('the refresh command reads again; parallel reads share one python run', async () => {
  const host = mockHost({ settings: { demo: true, language: 'en' } })
  const worker = await mountWorker(main, { host })
  await worker.request('inbox.get', {})
  const before = host.callsOf('statusBar.update').length
  assert.equal(await worker.command('refresh'), '3 things need you')
  assert.equal(host.callsOf('statusBar.update').length, before + 1)
  await Promise.all([1, 2, 3].map(() => worker.request('inbox.get', { force: true })))
  assert.equal(host.callsOf('statusBar.update').length, before + 2)
  await worker.deactivate()
})

test('statusFor: zero is calm', () => {
  const r: InboxResult = {
    ok: true,
    demo: false,
    page: { kind: 'none' },
    fetchedAt: 0,
    inbox: {
      schema: 1, now: 0, count: 0, watch: 0, redacted: false, cards: [],
      text: { en: { answer: 'Nothing needs you', sub: '', cards: [] }, 'zh-TW': { answer: '沒有要你處理的事', sub: '', cards: [] } }
    }
  }
  assert.deepEqual(main.statusFor(r, 'en'), { id: 'count', text: '0', icon: 'check', tone: 'neutral', tooltip: 'Nothing needs you.' })
})

test('statusFor: a fresh wait is a warning, not red', () => {
  const H = 3_600_000
  const card = { kind: 'needs_you', verb: 'answer', bot: 'Vega', target: null, since: 10 * H, link: null, command: null } as const
  const cardText = { kind_label: 'Question for you', ago: '2 h ago', ref: 'task 1', title: '', reason: '', verb: 'Answer' }
  const r: InboxResult = {
    ok: true,
    demo: false,
    page: { kind: 'none' },
    fetchedAt: 0,
    inbox: {
      schema: 1, now: 12 * H, count: 1, watch: 0, redacted: false, cards: [card],
      text: { en: { answer: '1 thing needs you', sub: '', cards: [cardText] }, 'zh-TW': { answer: '有 1 件事要你處理', sub: '', cards: [cardText] } }
    }
  }
  const s = main.statusFor(r, 'en')
  assert.equal(s.text, '1 · oldest 2 h')
  assert.equal(s.tone, 'warning')
})

test('a wrong monitor folder is a clear error, without running python', async () => {
  const host = mockHost({ settings: { monitorDir: 'C:\\definitely\\not\\here', language: 'en' } })
  const worker = await mountWorker(main, { host })
  const r = (await worker.request('inbox.get', { force: true })) as InboxResult
  assert.equal(r.ok, false)
  if (r.ok) return
  assert.match(r.error, /^monitor\.py not found in C:\\definitely\\not\\here$/)
  const updates = host.callsOf('statusBar.update') as { tooltip: string }[]
  assert.match(updates[updates.length - 1].tooltip, /monitor\.py was not found/)
  await worker.deactivate()
})

test('the full page setting is passed to the panel', async () => {
  const host = mockHost({ settings: { demo: true, fullPage: ' http://127.0.0.1:8765/ ' } })
  const worker = await mountWorker(main, { host })
  const r = (await worker.request('inbox.get', { force: true })) as InboxResult
  assert.deepEqual(r.page, { kind: 'url', url: 'http://127.0.0.1:8765/' })
  if (r.ok) assert.equal(r.inbox.team?.length, 8)
  await worker.deactivate()
})

test('parsePage', () => {
  assert.deepEqual(main.parsePage(''), { kind: 'none' })
  assert.deepEqual(main.parsePage(undefined), { kind: 'none' })
  assert.deepEqual(main.parsePage('https://example.com/x'), { kind: 'url', url: 'https://example.com/x' })
  assert.deepEqual(main.parsePage('C:\\demo\\out\\index.html'), { kind: 'file', path: 'C:\\demo\\out\\index.html' })
  assert.deepEqual(main.parsePage('file:///C:/demo/out/index.html'), { kind: 'file', path: 'C:/demo/out/index.html' })
  assert.deepEqual(main.parsePage('file:///srv/demo/out/index%20a.html'), { kind: 'file', path: '/srv/demo/out/index a.html' })
})
