import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './panel'
import { demoInbox } from './fixtures/demoInbox'
import type { InboxResult } from './protocol'

const dump = (view: { tree(): unknown }) => JSON.stringify(view.tree())

const ok: InboxResult = { ok: true, inbox: demoInbox, fetchedAt: Date.now(), demo: true, page: { kind: 'none' } }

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

test('keep an eye on, done today and team are folded sections in both languages', async () => {
  for (const [locale, attention, done, team] of [
    ['en-US', 'Keep an eye on (5)', 'Done today (2)', 'Team'],
    ['zh-TW', '要留意（5）', '今天完成（2）', '團隊']
  ] as const) {
    const host = mockHost({ settings: { language: 'auto' }, requests: { 'inbox.get': () => ok } })
    const view = await mount(panel, { host, locale })
    await view.settled()
    const tree = dump(view)
    for (const title of [attention, done, team]) assert.ok(tree.includes(`"title":"${title}"`), title)
    const count = (type: string) => tree.split(`"type":"${type}"`).length - 1
    assert.equal(count('Collapsible'), 3)
    // Rows line up with the neutral lists: 5 + 2 + 8 list items.
    assert.equal(count('ListItem'), 15)
    assert.ok(tree.includes('Lyra · '), tree)
    await view.unmount()
  }
})

test('an older monitor.py without sections still draws the inbox', async () => {
  const { attention, done_today, team, spinning, ...rest } = structuredClone(demoInbox)
  void [attention, done_today, team, spinning]
  const old = { ...rest, text: { en: { ...demoInbox.text.en }, 'zh-TW': { ...demoInbox.text['zh-TW'] } } }
  for (const l of ['en', 'zh-TW'] as const) {
    delete (old.text[l] as Record<string, unknown>).sections
  }
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, inbox: old }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.ok(view.find({ text: '3 things need you' }), dump(view))
  assert.ok(!dump(view).includes('"type":"Collapsible"'), dump(view))
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('spinning bots show once monitor.py sends them', async () => {
  const inbox = structuredClone(demoInbox)
  inbox.spinning = [{ kind: 'spinning', bot: 'Orion', at: inbox.now }]
  inbox.text.en.spinning = [{ kind_label: 'Busy, no progress', ref: 'task 9', title: 'Demo task', reason: '4 runs, no change', ago: '1 h ago' }]
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, inbox }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.ok(dump(view).includes('"title":"Busy, no progress (1)"'), dump(view))
  assert.ok(dump(view).includes('Orion · task 9 · Demo task'), dump(view))
  await view.unmount()
})

test('team with no bots says so', async () => {
  const inbox = structuredClone(demoInbox)
  inbox.team = []
  inbox.text.en.team = []
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, inbox }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.ok(dump(view).includes(demoInbox.text.en.sections!.team_empty), dump(view))
  await view.unmount()
})

test('open full page: a web address opens, a file is shown, nothing set says where to set it', async () => {
  const cases: [InboxResult['page'], (view: Awaited<ReturnType<typeof mount>>, host: ReturnType<typeof mockHost>) => Promise<void>][] = [
    [{ kind: 'url', url: 'http://127.0.0.1:8765/' }, async (view, host) => {
      await view.press({ text: 'Open full page' })
      assert.deepEqual(host.callsOf('shell.openExternal'), [{ url: 'http://127.0.0.1:8765/' }])
    }],
    [{ kind: 'file', path: 'C:\\demo\\out\\index.html' }, async (view) => {
      assert.ok(view.find({ text: 'C:\\demo\\out\\index.html' }), dump(view))
      assert.equal(view.find({ text: 'Open full page' }), null)
    }],
    [{ kind: 'none' }, async (view) => {
      assert.ok(dump(view).includes('Full page is not set up. Set \\"Full page\\" in Settings'), dump(view))
    }]
  ]
  for (const [page, check] of cases) {
    const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, page }) as InboxResult } })
    const view = await mount(panel, { host, locale: 'en-US' })
    await view.settled()
    await check(view, host)
    await view.unmount()
  }
})

test('a wrong monitor folder names the setting to fix', async () => {
  const host = mockHost({
    settings: { language: 'en' },
    requests: { 'inbox.get': () => ({ ok: false, error: 'monitor.py not found in C:\\nowhere', fetchedAt: 0 }) }
  })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.ok(dump(view).includes('monitor.py was not found. Set \\"orca-bot-monitor folder\\"'), dump(view))
  assert.ok(view.find({ text: 'monitor.py not found in C:\\nowhere' }), dump(view))
  await view.unmount()
})
