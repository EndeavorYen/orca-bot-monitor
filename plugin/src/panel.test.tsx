import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './panel'
import { demoInbox } from './fixtures/demoInbox'
import type { InboxResult } from './protocol'
import { UI } from './text'

const dump = (view: { tree(): unknown }) => JSON.stringify(view.tree())
/** How a string sits inside `dump`'s JSON. */
const escaped = (s: string) => JSON.stringify(s).slice(1, -1)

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
    assert.ok(view.find({ text: demoInbox.cards[0].command as string }), dump(view))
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
  // A nudge copies a message command and keeps its link as a second button, labelled for what it opens.
  assert.ok(view.find({ text: demoInbox.cards[0].command as string }), dump(view))
  await view.press({ text: 'Open link' })
  assert.deepEqual(host.callsOf('shell.openExternal'), [{ url: 'https://example.com/demo/pull/153' }])
  assert.ok(view.find({ text: demoInbox.cards[1].command as string }), dump(view))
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
      // The address is shown next to the button, so the person knows what opens.
      assert.ok(view.find({ text: 'http://127.0.0.1:8765/' }), dump(view))
    }],
    [{ kind: 'file', path: 'C:\\demo\\out\\index.html' }, async (view) => {
      // Shown in a code view that wraps, so a long path never hides its tail.
      assert.ok(dump(view).includes('"type":"CodeView","props":{"code":"C:\\\\demo\\\\out\\\\index.html","wrap":true'), dump(view))
      assert.equal(view.find({ text: 'Open full page' }), null)
    }],
    [{ kind: 'none' }, async (view) => {
      // Plain readable text (not grey small print) with both ways to set it up.
      assert.ok(dump(view).includes('{"type":"Text","props":{"size":"sm"},"children":["Full page: not set up. Set \\"Full page\\" in Settings'), dump(view))
      assert.ok(dump(view).includes('http://127.0.0.1:8765/') && dump(view).includes('out/index.html'), dump(view))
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

// ---- Review round 1 ----

const real: InboxResult = { ...ok, demo: false }

test('demo data says so on the first line of the answer box, in a neutral box', async () => {
  for (const [locale, marker] of [['en-US', 'Demo data'], ['zh-TW', '示範資料']] as const) {
    const host = mockHost({ settings: { language: 'auto' }, requests: { 'inbox.get': () => ok } })
    const view = await mount(panel, { host, locale })
    await view.settled()
    const tree = dump(view)
    const box = tree.indexOf('"type":"Box"')
    assert.ok(tree.indexOf(`"children":["${marker}"]`) > box, tree)
    assert.ok(tree.indexOf(`"children":["${marker}"]`) < tree.indexOf('"type":"Heading"'), 'marker before the answer')
    assert.ok(tree.includes('"border":true,"background":"muted"'), tree)
    assert.ok(!tree.includes('danger'), 'demo is never red')
    assert.ok(!tree.includes('"tone":"warning"'), 'demo is never yellow')
    await view.unmount()
  }
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => real } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.ok(!dump(view).includes('Demo data'), dump(view))
  assert.ok(dump(view).includes('"border":"danger","background":"danger"'), dump(view))
  assert.ok(dump(view).includes('"border":"danger","radius":"md","padding":"sm","background":"card"'), 'the first real card is red')
  await view.unmount()
})

test('rows show the whole reason on its own line, without a repeated kind label', async () => {
  const inbox = structuredClone(demoInbox)
  const long = 'A long demo reason that would never fit on one line in a 280 px sidebar, so it must wrap rather than be cut'
  inbox.text.en.attention![0].reason = long
  inbox.text.en.attention![0].kind_label = 'Stalled'
  inbox.text.en.attention![1].kind_label = 'Planned, not started'
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, inbox }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  const tree = dump(view)
  // A row is a ListItem with Text children, not title/description props a sidebar truncates.
  assert.ok(tree.includes(`{"type":"Text","props":{"size":"sm"},"children":["${long}"]}`), tree)
  assert.ok(!/"type":"ListItem","props":\{[^}]*"(title|description)"/.test(tree), tree)
  // "Planned, not started" repeats "Planned 2.9 days ago…": only the age stays.
  assert.ok(!tree.includes('Planned, not started'), tree)
  assert.ok(tree.includes('Stalled · 4.1 days ago'), tree)
  await view.unmount()
})

test('the age is shown once on a card whose reason already says it', async () => {
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ok } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  const tree = dump(view)
  // The first card's reason says "6.0 days ago": no separate "6.0 days ago" badge.
  assert.ok(!tree.includes('"children":["6.0 days ago"]'), tree)
  // Other cards keep their age.
  assert.ok(tree.includes('"children":["40.8 h ago"]'), tree)
  await view.unmount()
})

test('the copy note is said once, above the cards, and each action says where to run it', async () => {
  for (const [locale, note, line] of [
    ['en-US', 'Orca cannot copy with a click', 'Nudge: select this command, then run it in a terminal'],
    ['zh-TW', 'Orca 不支援一鍵複製', '催一下：選取這行指令，貼到終端機執行']
  ] as const) {
    const host = mockHost({ settings: { language: 'auto' }, requests: { 'inbox.get': () => ok } })
    const view = await mount(panel, { host, locale })
    await view.settled()
    const tree = dump(view)
    assert.equal(tree.split(note).length - 1, 1, tree)
    assert.ok(tree.indexOf(note) < tree.indexOf(escaped(demoInbox.cards[0].command as string)), 'note before the first card')
    assert.ok(tree.includes(line), tree)
    if (locale === 'zh-TW') assert.ok(!/panel/i.test(tree.slice(tree.indexOf('"type":"Heading"'))), 'no English "panel" in zh text')
    await view.unmount()
  }
})

test('a card link that is not http(s) is never opened', async () => {
  const inbox = structuredClone(demoInbox)
  inbox.cards[0].link = 'javascript:alert(1)'
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, inbox }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.equal(view.find({ text: 'Open link' }), null)
  assert.ok(view.find({ text: demoInbox.cards[0].command as string }), dump(view))
  assert.deepEqual(host.callsOf('shell.openExternal'), [])
  await view.unmount()
})

test('a card without its text is skipped, not a crash', async () => {
  const inbox = structuredClone(demoInbox)
  inbox.text.en.cards = inbox.text.en.cards.slice(0, 1)
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, inbox }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.deepEqual(view.errors, [])
  assert.ok(view.find({ text: demoInbox.cards[0].command as string }), dump(view))
  assert.equal(view.find({ text: demoInbox.cards[1].command as string }), null)
  await view.unmount()
})

test('error details are labelled as the raw message', async () => {
  const host = mockHost({
    settings: { language: 'zh-TW' },
    requests: { 'inbox.get': () => ({ ok: false, error: 'Python was not found; run without arguments to install from the Microsoft Store', fetchedAt: 0 }) }
  })
  const view = await mount(panel, { host })
  await view.settled()
  const tree = dump(view)
  assert.ok(tree.includes('monitor 回報的原始訊息'), tree)
  assert.ok(tree.includes('找不到 Python'), tree)
  await view.unmount()
})

test('loading: the 10 s note only for real data, and a warning when slow', async () => {
  const shown = async (props: { l: 'en' | 'zh-TW'; demo: boolean | null; slow: number | null }) => {
    const view = await mount({ default: () => panel.Loading(props) }, { host: mockHost() })
    const tree = dump(view)
    await view.unmount()
    return tree
  }
  assert.ok((await shown({ l: 'en', demo: false, slow: null })).includes('Real data takes about 10 seconds.'))
  assert.ok(!(await shown({ l: 'en', demo: true, slow: null })).includes('10 seconds'))
  assert.ok(!(await shown({ l: 'en', demo: null, slow: null })).includes('10 seconds'))
  const slow = await shown({ l: 'zh-TW', demo: false, slow: 25 })
  assert.ok(slow.includes('{"type":"Text","props":{"size":"sm","tone":"warning"},"children":["比平常久（25 秒）。超過 90 秒會放棄。"]}'), slow)
})

test('the panel asks the worker whether the data is demo', async () => {
  let modeAsked = 0
  const host = mockHost({ requests: { 'inbox.get': () => real, 'inbox.mode': () => (modeAsked++, { demo: false }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.equal(modeAsked, 1)
  await view.unmount()
})

// ---- Item 679: each button says what it does, and the plugin does none of it.

const WRITE_CALLS = /^(terminal\.|agent\.|commands\.|workspace\.|editor\.|automation\.|clipboard)/
const LABEL = {
  'en-US': { copy_chat: 'Open chat', copy_view: 'View item', copy_message: ['Nudge', 'Unblock'], open: 'Open link' },
  'zh-TW': { copy_chat: '打開對話', copy_view: '查看工作', copy_message: ['催一下', '解除卡住'], open: '打開連結' }
} as const

for (const locale of ['en-US', 'zh-TW'] as const) {
  test(`${locale}: every card's label matches its action and its command`, async () => {
    const lang = locale === 'zh-TW' ? 'zh-TW' : 'en'
    const host = mockHost({ settings: { language: 'auto' }, requests: { 'inbox.get': () => ok } })
    const view = await mount(panel, { host, locale })
    await view.settled()
    const tree = dump(view)
    demoInbox.cards.forEach((card, i) => {
      const text = demoInbox.text[lang].cards[i]
      assert.equal(panel.actionOf(card), card.action)
      assert.ok(card.command && tree.includes(escaped(card.command)), `${i}: ${tree}`)
      assert.ok(text.action_hint && tree.includes(text.action_hint), `${i}: the hint says what the command does`)
      if (card.action === 'copy_chat') {
        assert.match(card.command as string, /^orca bot chats open [A-Za-z0-9._:-]+ --bot [A-Za-z0-9._-]+ --focus$/)
        assert.equal(text.verb, LABEL[locale].copy_chat)
        assert.ok(tree.includes(locale === 'zh-TW' ? `${text.verb}：選取這行指令，貼到終端機執行` : `${text.verb}: select this command, then run it in a terminal`), tree)
        assert.ok(/not answer|不會回答/.test(text.action_hint ?? ''), 'the hint says it answers nothing')
      } else {
        assert.equal(card.action, 'copy_message')
        assert.match(card.command as string, /^orca orchestration send --to bot:[A-Za-z0-9._-]+ --item \d+ --type question --subject "(Status check: task \d+|Unblock: task \d+ is waiting on [A-Za-z0-9._ -]+)" --body <your message>$/)
        assert.ok(/single quotes|單引號/.test(text.action_hint ?? ''), 'the hint says single quotes')
        assert.ok(/errors on purpose|故意出錯/.test(text.action_hint ?? ''), 'the hint says the placeholder errors on purpose')
        assert.ok(!card.command?.includes(text.action_hint ?? '\u0000'))
        assert.ok(LABEL[locale].copy_message.includes(text.verb), text.verb)
        assert.ok(tree.includes(locale === 'zh-TW' ? `${text.verb}：選取這行指令，貼到終端機執行` : `${text.verb}: select this command, then run it in a terminal`), tree)
      }
      assert.ok(!/回答|Answer/.test(text.verb + (text.action_label ?? '')), 'no label promises an answer')
    })
    assert.deepEqual(view.errors, [])
    await view.unmount()
  })

  test(`${locale}: a link opens a page and nothing else runs; no write call is ever made`, async () => {
    const inbox = structuredClone(demoInbox)
    inbox.cards.forEach((c) => (c.link = 'https://example.com/demo/pull/1'))
    // What monitor.py sends once the answer card has a link: it opens the link and copies nothing.
    inbox.cards[2].action = 'open_link'
    inbox.cards[2].command = null
    const host = mockHost({ settings: { language: 'auto' }, requests: { 'inbox.get': () => ({ ...ok, inbox }) } })
    const view = await mount(panel, { host, locale })
    await view.settled()
    // A card with no chat to open (an older Orca) opens its link and shows no command; the others keep their command.
    const tree = dump(view)
    assert.ok(!tree.includes('orca bot chats open'), 'an open_link card shows no command')
    assert.equal(tree.split(`"children":["${LABEL[locale].open}"]`).length - 1, 3, tree)
    for (let i = 0; i < 3; i++) await view.press({ text: LABEL[locale].open })
    assert.equal(host.callsOf('shell.openExternal').length, 3)
    const writes = host.calls.filter((c) => WRITE_CALLS.test(c.method))
    assert.deepEqual(writes, [])
    assert.deepEqual(view.refusals, [])
    await view.unmount()
  })
}

test('an older monitor without action: a link opens, otherwise the view command is shown', async () => {
  const old = structuredClone(demoInbox)
  for (const c of old.cards) delete c.action
  old.cards[0].command = 'orca bot item show 153'
  old.cards[1].link = 'https://example.com/demo/pull/154'
  const host = mockHost({ settings: { language: 'en' }, requests: { 'inbox.get': () => ({ ...ok, inbox: old }) } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  assert.equal(panel.actionOf(old.cards[0]), 'copy_view')
  assert.equal(panel.actionOf(old.cards[1]), 'open_link')
  assert.ok(view.find({ text: 'orca bot item show 153' }), dump(view))
  assert.ok(view.find({ text: 'Open link' }), dump(view))
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('the plugin string table has the same keys in English and Chinese', async () => {
  const keys = (o: Record<string, unknown>, prefix = ''): string[] =>
    Object.entries(o).flatMap(([k, v]) => (typeof v === 'object' && v !== null ? keys(v as Record<string, unknown>, `${prefix}${k}.`) : [`${prefix}${k}`]))
  assert.deepEqual(keys(UI['zh-TW']).sort(), keys(UI.en).sort())
  for (const k of ['openLink', 'selectCommand']) assert.ok(k in UI.en && k in UI['zh-TW'], k)
  assert.ok(!('open' in UI.en) && !('runInTerminal' in UI.en), 'the old "{verb}: open link" / "run" wording is gone')
})
