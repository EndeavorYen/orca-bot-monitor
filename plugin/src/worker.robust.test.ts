// What the worker does when monitor.py, Python, Node or the settings misbehave. Each test runs a
// fake monitor.py from a temp folder (made-up output only), so nothing depends on real Orca data.
import { execFile } from 'node:child_process'
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { assert, mockHost, mountWorker, test } from 'orca/testing'
import type { OrcaWorkerApi } from 'orca/worker'
import activate, * as main from './worker'
import { demoInbox } from './fixtures/demoInbox'
import type { Inbox, InboxResult } from './protocol'
import { clip, errorKind, webLink } from './text'

const WINDOWS = process.platform === 'win32'
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T

/** A folder with a monitor.py that runs `body` (Python). */
function fakeMonitor(body: string): string {
  const dir = mkdtempSync(join(tmpdir(), 'bmi-'))
  writeFileSync(join(dir, 'monitor.py'), body)
  return dir
}
/** A monitor.py that prints `out` exactly. */
function printing(out: string): string {
  const dir = fakeMonitor("import sys\nsys.stdout.write(open('out.txt', encoding='utf8').read())\n")
  writeFileSync(join(dir, 'out.txt'), out)
  return dir
}
const okJson = (inbox: unknown) => JSON.stringify({ ok: true, inbox })
const run = (dir: string, opts?: main.RunOptions) => main.runMonitor('python', dir, false, opts)
const errorOf = (r: InboxResult) => (r.ok ? '(ok)' : r.error)

test('non-JSON stdout is an error, not a crash', async () => {
  const r = await run(printing('Traceback? no, just words\n'))
  assert.equal(errorOf(r), 'unexpected output from monitor.py (not JSON)')
  assert.equal(errorKind(errorOf(r)), 'unexpected')
})

test('malformed JSON is an error', async () => {
  const r = await run(printing('{"ok": true, "inbox": {'))
  assert.equal(errorOf(r), 'unexpected output from monitor.py (not JSON)')
})

test('a non-string error is shown as text, and later reads still answer', async () => {
  const dir = printing(JSON.stringify({ ok: false, error: { x: 1 } }))
  assert.equal(errorOf(await run(dir)), '{"x":1}')
  const host = mockHost({ settings: { monitorDir: dir, language: 'en' } })
  const worker = await mountWorker(main, { host })
  for (let i = 0; i < 3; i++) {
    const r = (await worker.request('inbox.get', { force: true })) as InboxResult
    assert.equal(errorOf(r), '{"x":1}')
  }
  await worker.deactivate()
})

test('interpret never throws, whatever it is given', () => {
  const how = { timedOut: false, demo: false, timeoutMs: 1000 }
  for (const out of [undefined, null, 5, '[]', 'null', '{"ok":true}', '{"ok":true,"inbox":null}', '{"error":7}']) {
    const r = main.interpret(out, 42, null, how)
    assert.equal(r.ok, false)
  }
  assert.equal(errorOf(main.interpret('{"error":7}', '', null, how)), '7')
})

test('missing text is "unexpected output", and nothing is cached as ok', async () => {
  const inbox = clone(demoInbox) as Partial<Inbox>
  delete inbox.text
  const r = await run(printing(okJson(inbox)))
  assert.equal(errorOf(r), 'unexpected output from monitor.py: no text')
  const noZh = clone(demoInbox) as unknown as { text: Record<string, unknown> }
  delete noZh.text['zh-TW']
  assert.equal(main.checkInbox(noZh), 'no zh-TW text')
})

test('cards that do not match their text, or the count, are "unexpected output"', async () => {
  const fewer = clone(demoInbox)
  fewer.text.en.cards.pop()
  assert.equal(errorOf(await run(printing(okJson(fewer)))), 'unexpected output from monitor.py: en cards do not match')
  const count = clone(demoInbox)
  count.count = 9
  assert.equal(main.checkInbox(count), 'count does not match cards')
  const notList = clone(demoInbox) as unknown as Record<string, unknown>
  notList.team = { a: 1 }
  assert.equal(main.checkInbox(notList), 'team is not a list')
  const shortTeam = clone(demoInbox)
  shortTeam.text['zh-TW'].team = shortTeam.text['zh-TW'].team?.slice(1)
  assert.equal(main.checkInbox(shortTeam), 'zh-TW team do not match')
  assert.equal(main.checkInbox(demoInbox), null)
})

test('a timeout kills monitor.py and what it started', async () => {
  // monitor.py starts a child (as it starts `orca`), writes its pid, then hangs.
  const dir = fakeMonitor(
    [
      'import subprocess, sys, time',
      "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])",
      "open('child.pid', 'w').write(str(p.pid))",
      'time.sleep(60)',
      ''
    ].join('\n')
  )
  const started = Date.now()
  const r = await run(dir, { timeoutMs: 1500 })
  assert.equal(errorOf(r), 'timed out after 2 s')
  assert.equal(errorKind(errorOf(r)), 'timeout')
  assert.ok(Date.now() - started < 20_000, 'resolved soon after the timeout')
  const pid = Number(readFileSync(join(dir, 'child.pid'), 'utf8'))
  assert.ok(pid > 0)
  let alive = true
  for (let i = 0; i < 20 && alive; i++) {
    await sleep(250)
    alive = await isAlive(pid)
  }
  assert.equal(alive, false, `grandchild ${pid} still running`)
})

function isAlive(pid: number): Promise<boolean> {
  if (!WINDOWS) {
    try {
      process.kill(pid, 0)
      return Promise.resolve(true)
    } catch {
      return Promise.resolve(false)
    }
  }
  return new Promise((resolve) =>
    execFile('tasklist', ['/FI', `PID eq ${pid}`, '/NH'], { windowsHide: true, encoding: 'utf8' }, (_e, out) =>
      resolve(new RegExp(`\\b${pid}\\b`).test(out))
    )
  )
}

test('too much output is its own error, not "timed out"', async () => {
  const r = await run(fakeMonitor("import sys\nsys.stdout.write('x' * 50000)\n"), { maxBuffer: 1000 })
  assert.equal(errorOf(r), 'output too large (over 8 MB)')
  assert.equal(errorKind(errorOf(r)), 'tooLarge')
})

test('only http(s) card links survive', async () => {
  const inbox = clone(demoInbox)
  inbox.cards[0].link = 'javascript:alert(1)'
  inbox.cards[1].link = 'file:///C:/x'
  inbox.cards[2].link = 'https://example.com/pr/1'
  const r = await run(printing(okJson(inbox)))
  assert.ok(r.ok, errorOf(r))
  if (!r.ok) return
  assert.deepEqual(r.inbox.cards.map((c) => c.link), [null, null, 'https://example.com/pr/1'])
  assert.equal(webLink('HTTP://example.com'), 'HTTP://example.com')
  assert.equal(webLink('https://a b'), null)
  assert.equal(webLink(5), null)
})

test('long text is clipped', async () => {
  const inbox = clone(demoInbox)
  inbox.text.en.cards[0].title = 'T'.repeat(1000)
  inbox.text.en.cards[0].reason = 'R'.repeat(1000)
  inbox.text.en.answer = 'A'.repeat(1000)
  const r = await run(printing(okJson(inbox)))
  assert.ok(r.ok, errorOf(r))
  if (!r.ok) return
  assert.equal(r.inbox.text.en.cards[0].title.length, 160)
  assert.equal(r.inbox.text.en.cards[0].reason.length, 300)
  assert.equal(r.inbox.text.en.answer.length, 120)
  assert.ok(r.inbox.text.en.cards[0].title.endsWith('…'))
  const s = main.statusFor(r, 'en')
  assert.ok(s.tooltip.length <= 200, `tooltip is ${s.tooltip.length}`)
  assert.equal(clip('abc', 5), 'abc')
  assert.equal(clip(undefined, 5), '')
})

test('parsePage keeps a % in a Windows path, and a bad file:// does not throw', () => {
  assert.deepEqual(main.parsePage('C:\\a%zz\\index.html'), { kind: 'file', path: 'C:\\a%zz\\index.html' })
  assert.deepEqual(main.parsePage('C:\\a%20b\\index.html'), { kind: 'file', path: 'C:\\a%20b\\index.html' })
  assert.deepEqual(main.parsePage('file:///C:/a%zz/index.html'), { kind: 'file', path: 'C:/a%zz/index.html' })
  assert.deepEqual(main.parsePage(42), { kind: 'none' })
})

test('a .cmd python fails with a clear hint instead of hanging', async () => {
  if (!WINDOWS) return
  const dir = printing(okJson(demoInbox))
  const cmd = join(dir, 'python.cmd')
  writeFileSync(cmd, '@python %*\r\n')
  const r = await main.runMonitor(cmd, dir, false)
  assert.equal(r.ok, false)
  assert.match(errorOf(r), /EINVAL/)
  assert.equal(errorKind(errorOf(r)), 'pythonCmd')
  // Through the worker: the status bar leaves "…" and says what to do.
  const host = mockHost({ settings: { python: cmd, monitorDir: dir, language: 'en' } })
  const worker = await mountWorker(main, { host })
  await worker.request('inbox.get', { force: true })
  const updates = host.callsOf('statusBar.update') as { text: string; tooltip: string }[]
  assert.equal(updates[updates.length - 1].text, 'Monitor error')
  assert.match(updates[updates.length - 1].tooltip, /\.cmd/)
  await worker.deactivate()
})

test('a python setting that is not text is an error', async () => {
  const dir = printing(okJson(demoInbox))
  for (const python of [5, ['python'], { a: 1 }, true, '  ']) {
    const r = await main.runMonitor(python, dir, false)
    assert.equal(errorOf(r), 'the Python command setting is empty or not text')
    assert.equal(errorKind(errorOf(r)), 'python')
  }
  assert.equal(errorKind(errorOf(await main.runMonitor('python', 7, false))), 'monitor')
})

test('error kinds: the Store python stub, and paths that only contain "orca-bot-monitor"', () => {
  assert.equal(
    errorKind('Python was not found; run without arguments to install from the Microsoft Store, or disable this shortcut'),
    'python'
  )
  assert.equal(errorKind("python: can't open file 'D:\\orca-bot-monitor\\monitor.py'"), 'monitor')
  assert.equal(errorKind('ValueError: bad date in D:\\code\\orca-bot-monitor\\monitor.py'), 'other')

  assert.equal(errorKind('spawn EINVAL'), 'pythonCmd')
})

// ---- Settings changes, with a hand-made `orca` so the test controls when settings answer. ----

type Fake = {
  orca: OrcaWorkerApi
  set(key: string, value: unknown): void
  change(key: string): void
  updates: { text: string }[]
  release(): void
}
function fakeOrca(settings: Record<string, unknown>, hold = false): Fake {
  const values = { ...settings }
  const listeners: ((c: { key: string }) => void)[] = []
  const waiting: (() => void)[] = []
  const updates: { text: string }[] = []
  const orca = {
    settings: {
      get: (key: string) =>
        hold ? new Promise((r) => waiting.push(() => r(values[key] ?? null))) : Promise.resolve(values[key] ?? null),
      onDidChange: (fn: (c: { key: string }) => void) => {
        listeners.push(fn)
        return { dispose() {} }
      }
    },
    host: {
      call: async (method: string, params: { text: string }) => {
        if (method === 'statusBar.update') updates.push(params)
      }
    },
    panels: { handle: () => ({ dispose() {} }), post: () => undefined },
    commands: { register: () => ({ dispose() {} }) },
    log: () => undefined
  }
  return {
    orca: orca as unknown as OrcaWorkerApi,
    set: (k, v) => void (values[k] = v),
    change: (k) => listeners.forEach((fn) => fn({ key: k })),
    updates,
    release: () => {
      hold = false
      waiting.splice(0).forEach((go) => go())
    }
  }
}
/** Records setInterval delays while `fn` runs. */
async function intervals(fn: () => Promise<void>): Promise<number[]> {
  const real = globalThis.setInterval
  const seen: number[] = []
  globalThis.setInterval = ((cb: () => void, ms: number) => {
    seen.push(ms)
    return real(cb, ms)
  }) as typeof setInterval
  try {
    await fn()
  } finally {
    globalThis.setInterval = real
  }
  return seen
}
async function until(check: () => boolean, ms = 10_000): Promise<void> {
  const end = Date.now() + ms
  while (!check() && Date.now() < end) await sleep(50)
}

test('changing the language re-renders the status bar; refreshSeconds applies at once', async () => {
  const f = fakeOrca({ monitorDir: printing(okJson(demoInbox)), language: 'en', refreshSeconds: 300 })
  const seen = await intervals(async () => {
    activate(f.orca)
    await until(() => f.updates.length > 0)
    assert.equal(f.updates[f.updates.length - 1].text, '3 · oldest 6 days')
    f.set('language', 'zh-TW')
    f.change('language')
    await until(() => f.updates.length > 1)
    assert.equal(f.updates[f.updates.length - 1].text, '3 · 最久 6 天')
    f.set('refreshSeconds', 120)
    f.change('refreshSeconds')
    await sleep(100)
  })
  assert.deepEqual(seen, [300_000, 120_000])
  main.deactivate()
})

test('deactivate before the settings answer starts no refresh timer', async () => {
  const f = fakeOrca({ monitorDir: printing(okJson(demoInbox)), refreshSeconds: 60 }, true)
  const seen = await intervals(async () => {
    activate(f.orca)
    main.deactivate()
    f.release()
    await sleep(1500)
  })
  assert.deepEqual(seen, [])
  assert.equal(f.updates.length, 0, 'no status update after deactivate')
})

test('an older monitor.py without lists gives an answer that is plain JSON (no undefined)', async () => {
  const old = clone(demoInbox) as unknown as Record<string, unknown> & { text: Record<string, Record<string, unknown>> }
  for (const key of ['attention', 'done_today', 'team', 'spinning']) {
    delete old[key]
    for (const l of ['en', 'zh-TW']) delete old.text[l][key]
  }
  const r = await run(printing(okJson(old)))
  assert.ok(r.ok, errorOf(r))
  if (!r.ok) return
  assert.deepEqual(JSON.parse(JSON.stringify(r)), r)
  assert.equal('team' in r.inbox.text.en, false)
})

test('orca errors are real orca CLI failures, never a path with an orca folder in it', () => {
  // Real orca CLI failures, as monitor.py, Python, cmd.exe or a shell print them.
  for (const e of [
    '[WinError 2] The system cannot find the file specified',
    '[WinError 2] 系統找不到指定的檔案。',
    "[Errno 2] No such file or directory: 'orca'",
    "[Errno 2] No such file or directory: '/usr/local/bin/orca'",
    '`bot list` did not print JSON (exit 1)',
    "'orca' is not recognized as an internal or external command",
    'sh: orca: command not found',
    'spawn orca ENOENT',
    "TimeoutExpired: Command '['orca', 'bot', 'list', '--json']' timed out after 180 seconds"
  ]) {
    assert.equal(errorKind(e), 'orca', e)
  }
  // Paths with an orca folder (like Orca's own app data or workspaces) are not orca failures.
  const cases: [string, string][] = [
    ["python: can't open file 'D:\\data\\orca\\workspaces\\x\\monitor.py': [Errno 2] No such file or directory", 'monitor'],
    ['monitor.py not found in D:\\data\\Roaming\\orca\\x', 'monitor'],
    ['spawn D:\\data\\orca\\python\\python.exe ENOENT', 'python'],
    ["'D:\\data\\orca\\py.exe' is not recognized as an internal or external command", 'python'],
    ['/srv/orca/bin/python3: command not found', 'python'],
    ['ValueError: bad date in /srv/orca/monitor/config.local.json', 'other'],
    ["FileNotFoundError: [WinError 2] The system cannot find the file specified: 'D:\\data\\orca\\demo\\snapshot.json'", 'other'],
    ["[Errno 2] No such file or directory: '/srv/orca/demo/snapshot.json'", 'other'],
    ['KeyError: orca', 'other'],
    ['timed out after 90 s', 'timeout']
  ]
  for (const [e, kind] of cases) assert.equal(errorKind(e), kind, e)
})

test('every list row must be an object', async () => {
  const bad = clone(demoInbox) as unknown as Record<string, unknown[]> & { text: Record<string, Record<string, unknown[]>> }
  bad.attention[0] = 'not a row'
  assert.equal(errorOf(await run(printing(okJson(bad)))), 'unexpected output from monitor.py: a attention row is not an object')
  const badText = clone(demoInbox) as unknown as { text: Record<string, Record<string, unknown[]>> }
  badText.text['zh-TW'].team[0] = null
  assert.equal(main.checkInbox(badText), 'a zh-TW team row is not an object')
})

test('bot, target, command and name are clipped', async () => {
  const inbox = clone(demoInbox)
  inbox.cards[1].bot = 'B'.repeat(500)
  inbox.cards[1].target = 'T'.repeat(500)
  inbox.cards[1].command = 'orca orchestration send --to bot:Lyra --item 154 --body ' + '9'.repeat(1000)
  inbox.team![0].name = 'N'.repeat(500)
  inbox.attention![0].bot = 'A'.repeat(500)
  const r = await run(printing(okJson(inbox)))
  assert.ok(r.ok, errorOf(r))
  if (!r.ok) return
  assert.equal(r.inbox.cards[1].bot.length, 80)
  assert.equal(r.inbox.cards[1].target?.length, 80)
  assert.equal(r.inbox.cards[1].command?.length, 300)
  assert.equal(r.inbox.team![0].name.length, 80)
  assert.equal(r.inbox.attention![0].bot.length, 80)
  // Short values and nulls are untouched.
  assert.equal(r.inbox.cards[0].target, null)
  assert.equal(r.inbox.cards[0].command, demoInbox.cards[0].command)
})
