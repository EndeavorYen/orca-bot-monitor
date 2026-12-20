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
  assert.equal(lastUpdate.text, '3')
  assert.equal(lastUpdate.tone, 'danger')
  assert.equal(lastUpdate.tooltip, '有 3 件事要你處理（示範資料）')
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
  assert.equal(updates[updates.length - 1].text, '!')
  assert.equal(updates[updates.length - 1].tooltip, 'Bot Monitor: could not read the monitor')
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
    fetchedAt: 0,
    inbox: {
      schema: 1, now: 0, count: 0, watch: 0, redacted: false, cards: [],
      text: { en: { answer: 'Nothing needs you', sub: '', cards: [] }, 'zh-TW': { answer: '沒有要你處理的事', sub: '', cards: [] } }
    }
  }
  assert.deepEqual(main.statusFor(r, 'en'), { id: 'count', text: '0', icon: 'bell', tone: 'success', tooltip: 'Nothing needs you' })
})
