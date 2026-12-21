// The worker's spend read (M-4): opt-in, its own timeout, the status bar never shows money, and an
// older monitor.py without spend is a message, not an error. Fake monitor.py files print made-up output.
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { assert, mockHost, mountWorker, test } from 'orca/testing'
import * as main from './worker'
import { demoInbox } from './fixtures/demoInbox'
import { demoSpend } from './fixtures/demoSpend'
import type { InboxResult, SpendResult } from './protocol'

const MONEY = /[$€£¥]|\bUSD\b|NT\$|元/

function fakeMonitor(body: string): string {
  const dir = mkdtempSync(join(tmpdir(), 'bmi-spend-'))
  writeFileSync(join(dir, 'monitor.py'), body)
  return dir
}
/** A monitor.py that writes its arguments to args.txt (one run per line) and prints `out`. */
function recording(out: string): string {
  const dir = fakeMonitor(
    "import sys\nopen('args.txt', 'a', encoding='utf8').write(' '.join(sys.argv[1:]) + '\\n')\n" +
      "sys.stdout.write(open('out.txt', encoding='utf8').read())\n"
  )
  writeFileSync(join(dir, 'out.txt'), out)
  return dir
}
const statusTexts = (host: { callsOf(m: string): unknown[] }) =>
  (host.callsOf('statusBar.update') as { text: string; tooltip: string }[]).map((u) => `${u.text} | ${u.tooltip}`)

test('reads monitor.py --demo --json --spend and leaves the status bar alone', async () => {
  const host = mockHost({ settings: { demo: true, language: 'en' } })
  const worker = await mountWorker(main, { host })
  await worker.request('inbox.get', { force: true })
  const before = statusTexts(host)
  const r = (await worker.request('spend.get', { force: true })) as SpendResult
  assert.ok(r.ok, r.ok ? '' : r.error)
  if (!r.ok || !r.spend) return
  assert.equal(r.spend.status, 'ok')
  assert.equal(r.spend.text.en.headline, '≈ $154 spent, 34 delivered')
  assert.equal(r.spend.text['zh-TW'].headline, '估計花了 $154，交付 34 件')
  assert.deepEqual(statusTexts(host), before)
  for (const line of statusTexts(host)) assert.ok(!MONEY.test(line), line)
  assert.deepEqual(worker.refusals, [])
  await worker.deactivate()
})

test('the inbox call never asks for spend; only the spend tab does', async () => {
  const dir = recording(JSON.stringify({ ok: true, inbox: demoInbox, spend: demoSpend }))
  const host = mockHost({ settings: { monitorDir: dir, language: 'en' } })
  const worker = await mountWorker(main, { host })
  await worker.request('inbox.get', { force: true })
  const inboxRuns = readFileSync(join(dir, 'args.txt'), 'utf8').trim().split('\n')
  assert.ok(inboxRuns.every((a) => a === '--json'), inboxRuns.join(' / '))
  await worker.request('spend.get', {})
  const runs = readFileSync(join(dir, 'args.txt'), 'utf8').trim().split('\n')
  assert.equal(runs[runs.length - 1], '--json --spend')
  // A second spend read inside its TTL reuses the answer.
  await worker.request('spend.get', {})
  assert.equal(readFileSync(join(dir, 'args.txt'), 'utf8').trim().split('\n').length, runs.length)
  await worker.deactivate()
})

test('an older monitor.py: no spend block, or no --spend flag at all, is a message, not an error', async () => {
  const noBlock = await main.runSpend('python', recording(JSON.stringify({ ok: true, inbox: demoInbox })), false)
  assert.ok(noBlock.ok && noBlock.spend === null, JSON.stringify(noBlock))
  const old = fakeMonitor(
    "import sys\nsys.stderr.write('usage: monitor.py [-h]\\nmonitor.py: error: unrecognized arguments: --spend\\n')\nsys.exit(2)\n"
  )
  const noFlag = await main.runSpend('python', old, false)
  assert.ok(noFlag.ok && noFlag.spend === null, JSON.stringify(noFlag))
})

test('a spend block the plugin does not understand is an error, never a crash', async () => {
  const bad = JSON.parse(JSON.stringify(demoSpend))
  bad.text.en.worth = []
  const r = await main.runSpend('python', recording(JSON.stringify({ ok: true, inbox: demoInbox, spend: bad })), false)
  assert.ok(!r.ok && /^unexpected output from monitor\.py: en spend worth does not match$/.test(r.error), JSON.stringify(r))
  for (const spend of [5, 'x', [], { schema: 2 }, { schema: 1, status: 'ok' }]) {
    const how = { timedOut: false, demo: false, timeoutMs: 1000 }
    const res = main.interpretSpend(JSON.stringify({ ok: true, spend }), '', null, how)
    assert.equal(res.ok, false, JSON.stringify(spend))
  }
})

test('the spend read has its own timeout', async () => {
  const slow = fakeMonitor('import time\ntime.sleep(30)\n')
  const r = await main.runSpend('python', slow, false, { timeoutMs: 300 })
  assert.ok(!r.ok && /^timed out after 0 s$/.test(r.error), JSON.stringify(r))
  assert.equal(main.SPEND_TIMEOUT_MS > main.RUN_TIMEOUT_MS, true)
})

test('statusFor never shows money', () => {
  const ok: InboxResult = { ok: true, inbox: demoInbox, fetchedAt: 0, demo: false, page: { kind: 'none' } }
  const results: InboxResult[] = [ok, { ...ok, demo: true }, { ok: false, error: 'spawn python ENOENT', fetchedAt: 0 }]
  for (const r of results) {
    for (const lang of ['en', 'zh-TW'] as const) {
      const s = main.statusFor(r, lang)
      assert.ok(!MONEY.test(`${s.text} ${s.tooltip}`), `${s.text} | ${s.tooltip}`)
    }
  }
})
