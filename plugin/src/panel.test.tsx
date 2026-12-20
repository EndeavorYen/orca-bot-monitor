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
    requests: { 'inbox.get': () => ({ ok: false, error: 'spawn python ENOENT', fetchedAt: 0 }) }
  })
  const view = await mount(panel, { host })
  await view.settled()
  assert.ok(dump(view).includes('Could not read the monitor'), dump(view))
  // Says what to do, keeps the raw error as details, and offers a retry.
  assert.ok(dump(view).includes('Python was not found. Set \\"Python command\\"'), dump(view))
  assert.ok(view.find({ text: 'spawn python ENOENT' }), dump(view))
  assert.ok(view.find({ text: 'Try again' }), dump(view))
  await view.unmount()
})

test('the first card is marked and a link card opens the link on press', async () => {
  const linked = structuredClone(demoInbox)
  linked.cards[0].link = 'https://example.com/demo/pull/153'
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, inbox: linked }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.ok(view.find({ text: 'Start here' }), dump(view))
  await view.press({ text: 'Nudge: open link' })
  assert.deepEqual(host.callsOf('shell.openExternal'), [{ url: 'https://example.com/demo/pull/153' }])
  assert.ok(view.find({ text: 'orca bot item show 154' }), dump(view))
  await view.unmount()
})

test('nothing needs you is an empty state', async () => {
  const empty = { ...demoInbox, count: 0, cards: [], text: {
    en: { answer: 'Nothing needs you', sub: '1 to keep an eye on, 0 done today.', cards: [] },
    'zh-TW': { answer: '沒有要你處理的事', sub: '要留意 1 件，今天完成 0 件。', cards: [] }
  } }
  const host = mockHost({ settings: { language: 'auto' }, requests: { 'inbox.get': () => ({ ...ok, inbox: empty }) } })
  const view = await mount(panel, { host, locale: 'zh-TW' })
  await view.settled()
  assert.ok(view.summary().some((line) => line.includes('沒有要你處理的事')), view.summary().join('\n'))
  await view.unmount()
})

test('a slow first read still ends in the inbox', async () => {
  let answer: (r: InboxResult) => void = () => undefined
  const host = mockHost({ requests: { 'inbox.get': () => new Promise<InboxResult>((resolve) => (answer = resolve)) } })
  const mounted = mount(panel, { host, locale: 'en-US' })
  await new Promise((r) => setTimeout(r, 50))
  answer(ok)
  const view = await mounted
  await view.settled()
  assert.ok(view.find({ text: '3 things need you' }), dump(view))
  await view.unmount()
})

test('langFor', () => {
  assert.equal(panel.langFor('auto', 'zh-Hant-TW'), 'zh-TW')
  assert.equal(panel.langFor('auto', 'ja'), 'en')
  assert.equal(panel.langFor('en', 'zh-TW'), 'en')
})
