import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './panel'
import { demoInbox } from './fixtures/demoInbox'
import type { InboxResult } from './protocol'

const dump = (view: { tree(): unknown }) => JSON.stringify(view.tree())

const ok: InboxResult = { ok: true, inbox: demoInbox, fetchedAt: Date.now(), demo: true }

for (const [locale, answer, verb] of [
  ['en-US', '3 things need you', 'Nudge'],
  ['zh-TW', '有 3 件事要你處理', '催一下']
] as const) {
  test(`shows the answer and the cards in ${locale}`, async () => {
    const host = mockHost({ settings: { language: 'auto' }, requests: { 'inbox.get': () => ok } })
    const view = await mount(panel, { host, locale })
    await view.settled()
    assert.ok(view.find({ text: answer }), dump(view))
    assert.ok(view.find({ text: 'orca bot item show 153' }), dump(view))
    assert.ok(dump(view).includes(verb), dump(view))
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.refusals, [])
    await view.unmount()
  })
}

test('the language setting wins over Orca', async () => {
  const host = mockHost({ settings: { language: 'zh-TW' }, requests: { 'inbox.get': () => ok } })
  const view = await mount(panel, { host })
  await view.settled()
  assert.ok(view.find({ text: '有 3 件事要你處理' }), dump(view))
  await view.unmount()
})

test('an error is shown', async () => {
  const host = mockHost({
    requests: { 'inbox.get': () => ({ ok: false, error: 'python not found', fetchedAt: 0 }) }
  })
  const view = await mount(panel, { host })
  await view.settled()
  assert.ok(dump(view).includes('Could not read the monitor'), dump(view))
  assert.ok(view.find({ text: 'python not found' }), dump(view))
  await view.unmount()
})

test('langFor', () => {
  assert.equal(panel.langFor('auto', 'zh-Hant-TW'), 'zh-TW')
  assert.equal(panel.langFor('auto', 'ja'), 'en')
  assert.equal(panel.langFor('en', 'zh-TW'), 'en')
})
