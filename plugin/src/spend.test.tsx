// The spend tab (M-4): read only when it is opened, and every state said as a state.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './panel'
import { demoInbox } from './fixtures/demoInbox'
import { demoSpend } from './fixtures/demoSpend'
import type { FullPage, InboxResult, Spend, SpendResult } from './protocol'
import { statementPage } from './text'

const dump = (view: { tree(): unknown }) => JSON.stringify(view.tree())
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T
const inbox: InboxResult = { ok: true, inbox: demoInbox, fetchedAt: Date.now(), demo: true, page: { kind: 'none' } }
const spendOk = (spend: Spend | null, page: FullPage = { kind: 'none' }): SpendResult => ({
  ok: true,
  spend,
  fetchedAt: Date.now(),
  demo: true,
  page
})

/** Mounts the panel with `spend` as the worker's answer; counts the spend reads. */
async function open(
  spend: SpendResult | (() => SpendResult),
  locale = 'en-US',
  settings: Record<string, string> = { language: 'auto' },
  persisted?: { plugin?: Record<string, unknown> }
) {
  let reads = 0
  const host = mockHost({
    settings,
    requests: {
      'inbox.get': () => inbox,
      'spend.get': () => {
        reads += 1
        return typeof spend === 'function' ? spend() : spend
      }
    }
  })
  const view = await mount(panel, { host, locale, persisted })
  await view.settled()
  return { view, host, reads: () => reads }
}

async function toSpend(view: Awaited<ReturnType<typeof open>>['view']) {
  await view.select({ type: 'Tabs' }, 'spend')
  await view.settled()
}

test('the spend tab reads nothing until it is opened, then once', async () => {
  const { view, reads } = await open(spendOk(demoSpend))
  assert.equal(reads(), 0)
  assert.ok(view.find({ text: '3 things need you' }), dump(view))
  await toSpend(view)
  assert.equal(reads(), 1)
  assert.ok(view.find({ text: '≈ $154 spent, 34 delivered' }), dump(view))
  assert.ok(view.find({ text: '+ 28k tokens unpriced' }), dump(view))
  assert.ok(view.find({ text: '5 things worth a look' }), dump(view))
  assert.ok(dump(view).includes('Cost per delivered task'), dump(view))
  // Back to the inbox and to spend again: the answer is kept, no new read.
  await view.select({ type: 'Tabs' }, 'inbox')
  await toSpend(view)
  assert.equal(reads(), 1)
  assert.deepEqual(view.errors, [])
  assert.deepEqual(view.refusals, [])
  await view.unmount()
})

test('the spend tab follows the language setting', async () => {
  const { view } = await open(spendOk(demoSpend), 'en-US', { language: 'zh-TW' })
  await toSpend(view)
  assert.ok(view.find({ text: '估計花了 $154，交付 34 件' }), dump(view))
  assert.ok(view.find({ text: '有 5 件值得看一下' }), dump(view))
  await view.unmount()
})

test('an older monitor.py without a spend block shows a message, not an error', async () => {
  const { view } = await open(spendOk(null))
  await toSpend(view)
  assert.ok(dump(view).includes('No spend data from this monitor'), dump(view))
  assert.ok(!dump(view).includes('Could not read spend'), dump(view))
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('pending numbers are marked not final, under the state', async () => {
  const pending = clone(demoSpend)
  pending.pending = { closers: 2, lookups: 0, logs: 1, total: 3 }
  pending.text.en.collecting = 'Still reading: who closed 2 tasks · 1 log file. The numbers below are not final.'
  const { view } = await open(spendOk(pending))
  await toSpend(view)
  const summary = view.summary().join('\n')
  assert.ok(dump(view).includes('Still collecting: these numbers are not final'), dump(view))
  assert.ok(view.find({ text: 'Not final' }), dump(view))
  assert.ok(summary.indexOf('Still collecting') < summary.indexOf('≈ $154 spent'), summary)
  assert.ok(dump(view).includes('Still reading: who closed 2 tasks'), dump(view))
  await view.unmount()
})

test('an error or waiting spend shows the state and no numbers', async () => {
  for (const status of ['error', 'waiting', 'off']) {
    const s = clone(demoSpend)
    s.status = status
    s.kpis = []
    s.worth = []
    for (const l of ['en', 'zh-TW'] as const) {
      s.text[l] = { ...s.text[l], state: `state ${status}`, headline: '', unpriced: '', parts: '', range: '', warnings: [], kpis: [], worth: [], worth_head: '', worth_sub: '' }
    }
    const { view } = await open(spendOk(s))
    await toSpend(view)
    assert.ok(dump(view).includes('No spend numbers yet'), status)
    assert.ok(view.find({ text: `state ${status}` }), dump(view))
    assert.ok(!/\$\d/.test(dump(view)), dump(view))
    await view.unmount()
  }
})

test('a failed read is an error with a retry', async () => {
  let n = 0
  const { view, reads } = await open(() => (n++ === 0 ? { ok: false, error: 'timed out after 115 s', fetchedAt: 0 } : spendOk(demoSpend)))
  await toSpend(view)
  assert.ok(dump(view).includes('Could not read spend'), dump(view))
  assert.ok(dump(view).includes('The monitor took too long'), dump(view))
  await view.press({ text: 'Try again' })
  await view.settled()
  assert.equal(reads(), 2)
  assert.ok(view.find({ text: '≈ $154 spent, 34 delivered' }), dump(view))
  await view.unmount()
})

test('unpriced spend is shown as monitor.py words it, never as $0', async () => {
  const s = clone(demoSpend)
  s.text.en.headline = 'Used 40k tokens, delivered 0'
  s.text.en.kpis = s.text.en.kpis.map((k) => ({ ...k, value: 'Unpriced (40k tokens)' }))
  const { view } = await open(spendOk(s))
  await toSpend(view)
  assert.ok(dump(view).includes('Unpriced (40k tokens)'), dump(view))
  assert.ok(!/\$0(?:\.0+)?(?!\d)/.test(dump(view)), dump(view))
  await view.unmount()
})

test('the full statement opens in the browser from a --serve address', async () => {
  const { view, host } = await open(spendOk(demoSpend, { kind: 'url', url: 'http://127.0.0.1:8765/zh-TW/' }))
  await toSpend(view)
  await view.press({ text: 'Open the full statement in the browser' })
  assert.deepEqual(host.callsOf('shell.openExternal'), [{ url: 'http://127.0.0.1:8765/en/spend' }])
  await view.unmount()
})

test('statementPage', () => {
  assert.deepEqual(statementPage({ kind: 'url', url: 'http://127.0.0.1:8765/' }, 'zh-TW'), { kind: 'url', url: 'http://127.0.0.1:8765/zh-TW/spend' })
  assert.deepEqual(statementPage({ kind: 'file', path: 'C:\\demo\\out\\index.html' }, 'en'), { kind: 'file', path: 'C:\\demo\\out\\spend.html' })
  assert.deepEqual(statementPage({ kind: 'file', path: '/srv/out/index.html' }, 'zh-TW'), { kind: 'file', path: '/srv/out/spend.zh-TW.html' })
  assert.deepEqual(statementPage({ kind: 'none' }, 'en'), { kind: 'none' })
})

test('a remembered spend tab reads spend when the panel opens', async () => {
  const { view, reads } = await open(spendOk(demoSpend), 'en-US', { language: 'en' }, { plugin: { tab: 'spend' } })
  assert.equal(reads(), 1)
  assert.ok(view.find({ text: '≈ $154 spent, 34 delivered' }), dump(view))
  assert.deepEqual(view.refusals, [])
  await view.unmount()
})
