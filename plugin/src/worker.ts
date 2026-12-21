// The worker: runs `python monitor.py --json` (the real monitor rules), checks what it printed,
// caches the answer, keeps the status bar current and answers the panel. It reimplements no
// rule: it only picks a language out of what monitor.py printed.
import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { OrcaWorkerApi } from 'orca/worker'
import type { FullPage, Inbox, InboxResult, Lang, Spend, SpendResult } from './protocol'
import { clip, errorHint, fill, langFor, shortWait, UI, webLink } from './text'

/** A panel read within this many ms reuses the last answer (monitor.py --serve uses 30 s). */
export const TTL_MS = 30_000
/** Real mode makes several `orca bot` calls; give it time, but never hang forever. */
export const RUN_TIMEOUT_MS = 90_000
export const MAX_OUTPUT = 8 * 1024 * 1024
/** The spend tab reads more than the inbox (30 days of closed tasks, token logs): its own, longer
 *  timeout, and a longer reuse, so reopening the tab does not read again at once. */
/** Under the panel's longest request wait (120 s), so the panel always hears the answer. */
export const SPEND_TIMEOUT_MS = 115_000
export const SPEND_TTL_MS = 120_000
const STATUS_ID = 'count'
const LANGS: Lang[] = ['en', 'zh-TW']
const LISTS = ['attention', 'done_today', 'team'] as const
const WINDOWS = process.platform === 'win32'

type Child = { pid?: number }
const running = new Set<Child>()
let timer: ReturnType<typeof setInterval> | undefined
let active = false

export function defaultMonitorDir(): string {
  // src/worker.ts -> the repo root, where monitor.py is, for a dev-loaded checkout.
  return fileURLToPath(new URL('../../', import.meta.url))
}

/** The "Full page" setting: an http(s) address, a file path, or nothing. Only file:// inputs are
 *  URL-decoded, so a Windows path with a % in it stays as typed. */
export function parsePage(value: unknown): FullPage {
  const v = typeof value === 'string' ? value.trim() : ''
  if (!v) return { kind: 'none' }
  if (/^https?:\/\//i.test(v)) return { kind: 'url', url: v }
  if (/^file:\/\//i.test(v)) {
    const rest = v.replace(/^file:\/\//i, '')
    const path = /^\/[A-Za-z]:/.test(rest) ? rest.slice(1) : rest
    try {
      return { kind: 'file', path: decodeURIComponent(path) }
    } catch {
      return { kind: 'file', path }
    }
  }
  return { kind: 'file', path: v }
}

/** Ends a run and everything it started (monitor.py starts `orca` processes). */
export function killTree(pid: number | undefined): void {
  if (!pid) return
  if (WINDOWS) {
    try {
      execFile('taskkill', ['/PID', String(pid), '/T', '/F'], { windowsHide: true }, () => undefined)
    } catch {
      /* already gone */
    }
    return
  }
  for (const target of [-pid, pid]) {
    try {
      process.kill(target, 'SIGKILL')
      return
    } catch {
      /* try the next one */
    }
  }
}

const isArray = (v: unknown): v is unknown[] => Array.isArray(v)
const isObject = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !isArray(v)

/** Why `inbox` is not what this plugin can draw, or null when it is. */
export function checkInbox(inbox: unknown): string | null {
  if (!isObject(inbox)) return 'no inbox'
  if (inbox.schema !== 1) return `schema ${String(inbox.schema)}`
  if (!isArray(inbox.cards)) return 'cards is not a list'
  if (inbox.count !== inbox.cards.length) return 'count does not match cards'
  if (typeof inbox.now !== 'number') return 'no time'
  if (!inbox.cards.every((c) => isObject(c) && typeof c.since === 'number')) return 'a card has no time'
  if (!isObject(inbox.text)) return 'no text'
  for (const key of LISTS) {
    if (inbox[key] !== undefined && !isArray(inbox[key])) return `${key} is not a list`
  }
  if (inbox.spinning !== undefined && inbox.spinning !== null && !isArray(inbox.spinning)) return 'spinning is not a list'
  for (const key of [...LISTS, 'spinning'] as const) {
    const rows = inbox[key]
    if (isArray(rows) && !rows.every(isObject)) return `a ${key} row is not an object`
  }
  for (const l of LANGS) {
    const text = inbox.text[l]
    if (!isObject(text)) return `no ${l} text`
    if (typeof text.answer !== 'string') return `no ${l} answer`
    if (!isArray(text.cards) || text.cards.length !== inbox.cards.length) return `${l} cards do not match`
    if (!text.cards.every(isObject)) return `${l} card text is not an object`
    for (const key of [...LISTS, 'spinning'] as const) {
      const rows = inbox[key]
      if (isArray(rows) && rows.length && (!isArray(text[key]) || (text[key] as unknown[]).length !== rows.length)) {
        return `${l} ${key} do not match`
      }
      if (isArray(text[key]) && !(text[key] as unknown[]).every(isObject)) return `a ${l} ${key} row is not an object`
    }
  }
  return null
}

/** Long monitor text stays readable in a sidebar: titles and reasons are cut, links checked. */
export function tidyInbox(inbox: Inbox): Inbox {
  const name = (v: string | null) => (v === null ? null : clip(v, 80))
  const out: Inbox = {
    ...inbox,
    cards: inbox.cards.map((c) => ({
      ...c,
      bot: clip(c.bot, 80),
      target: name(c.target),
      command: c.command === null ? null : clip(c.command, 300),
      link: webLink(c.link)
    }))
  }
  // Row names (bot, target, name) are clipped like card names; other row fields are numbers or kinds.
  const names = <T,>(rows: T[] | null | undefined): T[] | null | undefined =>
    rows?.map((r) => {
      const o: Record<string, unknown> = { ...(r as Record<string, unknown>) }
      for (const k of ['bot', 'target', 'name']) if (typeof o[k] === 'string') o[k] = clip(o[k], 80)
      return o as T
    }) ?? rows
  for (const key of LISTS) if (inbox[key] !== undefined) (out as unknown as Record<string, unknown>)[key] = names(inbox[key] as unknown[])
  if (inbox.spinning !== undefined) out.spinning = names(inbox.spinning)
  out.text = { ...inbox.text }
  const cut = <T,>(rows: T[] | undefined): T[] | undefined =>
    rows?.map((r) => {
      const o: Record<string, unknown> = { ...(r as Record<string, unknown>) }
      for (const [k, v] of Object.entries(o)) {
        if (typeof v === 'string') o[k] = clip(v, k === 'reason' || k === 'action_hint' ? 300 : k === 'title' || k === 'doing' ? 160 : 120)
      }
      return o as T
    })
  for (const l of LANGS) {
    const t = inbox.text[l]
    const lang = { ...t, answer: clip(t.answer, 120), sub: clip(t.sub, 300), cards: cut(t.cards) ?? [] }
    // Only lists monitor.py sent: an `undefined` value is not JSON, and Orca refuses the answer.
    for (const key of [...LISTS, 'spinning'] as const) {
      if (t[key] !== undefined) lang[key] = cut(t[key] as unknown[]) as never
    }
    out.text[l] = lang
  }
  return out
}

/** What one finished run means. Never throws. */
export function interpret(
  stdout: unknown,
  stderr: unknown,
  err: (Error & { code?: unknown }) | null,
  how: { timedOut: boolean; demo: boolean; timeoutMs: number }
): InboxResult {
  const fetchedAt = Date.now()
  const fail = (error: string): InboxResult => ({ ok: false, error: clip(error, 500), fetchedAt })
  if (how.timedOut) return fail(`timed out after ${Math.round(how.timeoutMs / 1000)} s`)
  if (err && err.code === 'ERR_CHILD_PROCESS_STDIO_MAXBUFFER') return fail(`output too large (over ${MAX_OUTPUT / 1024 / 1024} MB)`)
  const out = typeof stdout === 'string' ? stdout : ''
  let parsed: unknown
  try {
    parsed = out.trim() ? JSON.parse(out) : undefined
  } catch {
    parsed = undefined
  }
  if (isObject(parsed) && parsed.ok === true) {
    const why = checkInbox(parsed.inbox)
    if (why) return fail(`unexpected output from monitor.py: ${why}`)
    return { ok: true, inbox: tidyInbox(parsed.inbox as Inbox), fetchedAt, demo: how.demo, page: { kind: 'none' } }
  }
  if (isObject(parsed) && parsed.error !== undefined && parsed.error !== null) {
    return fail(typeof parsed.error === 'string' ? parsed.error : JSON.stringify(parsed.error))
  }
  const lastErr = typeof stderr === 'string' ? (stderr.trim().split('\n').pop() ?? '') : ''
  if (lastErr) return fail(lastErr)
  if (err) return fail(err.message || String(err.code))
  if (out.trim()) return fail('unexpected output from monitor.py (not JSON)')
  return fail('no output from monitor.py')
}

export interface RunOptions {
  timeoutMs?: number
  maxBuffer?: number
}

type Failure = { ok: false; error: string; fetchedAt: number }
type Interpret<R> = (
  stdout: unknown,
  stderr: unknown,
  err: (Error & { code?: unknown }) | null,
  how: { timedOut: boolean; demo: boolean; timeoutMs: number }
) => R

/** Runs monitor.py once with `extra` arguments. Always resolves, whatever Python, Node or the settings do. */
function spawnMonitor<R>(
  python: unknown,
  dir: unknown,
  demo: boolean,
  extra: string[],
  read: Interpret<R | Failure>,
  timeoutMs: number,
  maxBuffer: number
): Promise<R | Failure> {
  const fail = (error: string): Promise<Failure> => Promise.resolve({ ok: false, error, fetchedAt: Date.now() })
  if (typeof python !== 'string' || !python.trim()) return fail('the Python command setting is empty or not text')
  if (typeof dir !== 'string' || !dir.trim()) return fail('the orca-bot-monitor folder setting is empty or not text')
  // Say plainly when the folder is wrong, instead of Python's "can't open file".
  if (!existsSync(join(dir, 'monitor.py'))) return fail(`monitor.py not found in ${dir}`)
  const args = ['-X', 'utf8', 'monitor.py', '--json', ...extra, ...(demo ? ['--demo'] : [])]
  return new Promise((resolve) => {
    let settled = false
    let timedOut = false
    let child: Child | undefined
    let killer: ReturnType<typeof setTimeout> | undefined
    const finish = (r: R | Failure) => {
      if (settled) return
      settled = true
      if (killer) clearTimeout(killer)
      if (child) running.delete(child)
      resolve(r)
    }
    try {
      child = execFile(
        python,
        args,
        { cwd: dir, windowsHide: true, encoding: 'utf8', maxBuffer, detached: !WINDOWS },
        (err, stdout, stderr) => {
          try {
            if (err && err.code === 'ERR_CHILD_PROCESS_STDIO_MAXBUFFER') killTree(child?.pid)
            finish(read(stdout, stderr, err, { timedOut, demo, timeoutMs }))
          } catch (e) {
            finish({ ok: false, error: `unexpected output from monitor.py: ${(e as Error).message}`, fetchedAt: Date.now() })
          }
        }
      ) as Child
    } catch (e) {
      // e.g. spawn EINVAL for a .cmd or .bat file, or an argument Node refuses.
      const code = (e as Error & { code?: string }).code
      finish({ ok: false, error: clip(`${code ? `${code}: ` : ''}${(e as Error).message}`, 500), fetchedAt: Date.now() })
      return
    }
    if (settled) return
    running.add(child)
    killer = setTimeout(() => {
      timedOut = true
      killTree(child?.pid)
    }, timeoutMs)
  })
}

/** Runs `monitor.py --json` once (the inbox). Always resolves. */
export function runMonitor(python: unknown, dir: unknown, demo: boolean, opts: RunOptions = {}): Promise<InboxResult> {
  return spawnMonitor<InboxResult>(python, dir, demo, [], interpret, opts.timeoutMs ?? RUN_TIMEOUT_MS, opts.maxBuffer ?? MAX_OUTPUT)
}

/** Runs `monitor.py --json --spend` once (the spend tab), with its own timeout. Always resolves. */
export function runSpend(python: unknown, dir: unknown, demo: boolean, opts: RunOptions = {}): Promise<SpendResult> {
  return spawnMonitor<SpendResult>(python, dir, demo, ['--spend'], interpretSpend, opts.timeoutMs ?? SPEND_TIMEOUT_MS, opts.maxBuffer ?? MAX_OUTPUT)
}

const isText = (v: unknown): v is string => typeof v === 'string'
const allText = (v: unknown): boolean => isArray(v) && v.every(isText)

/** Why `spend` is not what this plugin can draw, or null when it is. */
export function checkSpend(spend: unknown): string | null {
  if (!isObject(spend)) return 'spend is not an object'
  if (spend.schema !== 1) return `spend schema ${String(spend.schema)}`
  if (!isText(spend.status)) return 'spend has no status'
  const p = spend.pending
  if (!isObject(p) || typeof p.total !== 'number') return 'spend has no pending count'
  if (!isArray(spend.kpis) || !spend.kpis.every(isObject)) return 'spend kpis is not a list of objects'
  if (!isArray(spend.worth) || !spend.worth.every(isObject)) return 'spend worth is not a list of objects'
  if (!isObject(spend.text)) return 'spend has no text'
  for (const l of LANGS) {
    const t = spend.text[l]
    if (!isObject(t)) return `no ${l} spend text`
    for (const k of ['title', 'state', 'collecting', 'headline', 'unpriced', 'parts', 'range', 'worth_head', 'worth_sub', 'open_statement']) {
      if (!isText(t[k])) return `${l} spend ${k} is not text`
    }
    if (!allText(t.warnings) || !allText(t.not_evaluated)) return `${l} spend notes are not text`
    if (!isArray(t.kpis) || t.kpis.length !== spend.kpis.length) return `${l} spend kpis do not match`
    if (!t.kpis.every((k) => isObject(k) && isText(k.label) && isText(k.value) && isText(k.note))) return `a ${l} kpi is not text`
    if (!isArray(t.worth) || t.worth.length !== spend.worth.length) return `${l} spend worth does not match`
    if (!t.worth.every((w) => isObject(w) && ['label', 'who', 'amount', 'span', 'work'].every((k) => isText(w[k])) && allText(w.evidence))) {
      return `a ${l} worth row is not text`
    }
  }
  return null
}

/** Spend text stays readable in a sidebar: long lines are cut, lists are capped. */
export function tidySpend(spend: Spend): Spend {
  const MAX_ROWS = 30
  const out: Spend = { ...spend, kpis: spend.kpis.slice(0, 8), worth: spend.worth.slice(0, MAX_ROWS).map((w) => ({ ...w, bots: (w.bots ?? []).map((b) => clip(b, 80)) })), text: { ...spend.text } }
  for (const l of LANGS) {
    const t = spend.text[l]
    out.text[l] = {
      ...t,
      title: clip(t.title, 80),
      period: clip(t.period, 40),
      state: clip(t.state, 300),
      collecting: clip(t.collecting, 300),
      headline: clip(t.headline, 160),
      unpriced: clip(t.unpriced, 120),
      parts: clip(t.parts, 300),
      range: clip(t.range, 300),
      warnings: t.warnings.slice(0, 6).map((w) => clip(w, 300)),
      kpis: t.kpis.slice(0, 8).map((k) => ({ label: clip(k.label, 80), value: clip(k.value, 80), note: clip(k.note, 300) })),
      worth_head: clip(t.worth_head, 160),
      worth_sub: clip(t.worth_sub, 300),
      worth: t.worth.slice(0, MAX_ROWS).map((w) => ({
        label: clip(w.label, 80),
        who: clip(w.who, 160),
        amount: clip(w.amount, 80),
        span: clip(w.span, 40),
        work: clip(w.work, 160),
        evidence: w.evidence.slice(0, 8).map((x) => clip(x, 300))
      })),
      not_evaluated: t.not_evaluated.slice(0, 10).map((x) => clip(x, 300)),
      open_statement: clip(t.open_statement, 80)
    }
  }
  return out
}

/** An older monitor.py that does not know `--spend` at all (argparse refuses it). */
const NO_SPEND_FLAG = /unrecognized arguments:.*--spend/

/** What one finished `--json --spend` run means. A monitor.py without a spend block is not an
 *  error: the tab says so. Never throws. */
export function interpretSpend(
  stdout: unknown,
  stderr: unknown,
  err: (Error & { code?: unknown }) | null,
  how: { timedOut: boolean; demo: boolean; timeoutMs: number }
): SpendResult {
  const fetchedAt = Date.now()
  const page: FullPage = { kind: 'none' }
  if (!how.timedOut && typeof stderr === 'string' && NO_SPEND_FLAG.test(stderr)) {
    return { ok: true, spend: null, fetchedAt, demo: how.demo, page }
  }
  const out = typeof stdout === 'string' ? stdout : ''
  let parsed: unknown
  try {
    parsed = out.trim() ? JSON.parse(out) : undefined
  } catch {
    parsed = undefined
  }
  if (!how.timedOut && isObject(parsed) && parsed.ok === true) {
    if (parsed.spend === undefined || parsed.spend === null) return { ok: true, spend: null, fetchedAt, demo: how.demo, page }
    const why = checkSpend(parsed.spend)
    if (why) return { ok: false, error: clip(`unexpected output from monitor.py: ${why}`, 500), fetchedAt }
    return { ok: true, spend: tidySpend(parsed.spend as Spend), fetchedAt, demo: how.demo, page }
  }
  // Errors read the same way as the inbox's.
  const r = interpret(stdout, stderr, err, how)
  return r.ok ? { ok: false, error: 'unexpected output from monitor.py: no spend', fetchedAt } : r
}

export function pickLang(setting: unknown, fallback: Lang): Lang {
  return setting === 'en' || setting === 'zh-TW' ? setting : fallback
}

/** Count plus the oldest wait at a glance; the tone says how urgent (never for demo data); the
 *  tooltip says what first. */
export function statusFor(result: InboxResult, lang: Lang) {
  const t = UI[lang]
  if (!result.ok) {
    return {
      id: STATUS_ID,
      text: t.statusError,
      icon: 'warning' as const,
      tone: 'warning' as const,
      tooltip: clip(`${t.errorTitle}. ${errorHint(result.error, lang)} ${t.statusTip}`, 200)
    }
  }
  const { inbox, demo } = result
  const text = inbox.text[lang]
  const mark = demo ? `${t.demoMarker} ` : ''
  const demoTip = demo ? ` (${t.demo})` : ''
  if (inbox.count === 0) {
    return {
      id: STATUS_ID,
      text: `${mark}0`,
      icon: 'check' as const,
      tone: 'neutral' as const,
      tooltip: clip(`${text.answer}. ${text.sub}${demoTip}`, 200)
    }
  }
  const waited = inbox.now - inbox.cards[0].since
  const age = shortWait(waited, lang)
  const first = text.cards[0]
  const work = first.title ? `${first.ref} · ${first.title}` : first.ref
  return {
    id: STATUS_ID,
    text: mark + fill(t.statusCount, { n: String(inbox.count), age }),
    icon: 'bell' as const,
    tone: demo ? ('neutral' as const) : waited >= 24 * 3_600_000 ? ('danger' as const) : ('warning' as const),
    tooltip: clip(`${text.answer}, ${fill(t.oldest, { age })}${demoTip}. ${t.statusTip} ${fill(t.first, { work })}`, 200)
  }
}

function systemLocale(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().locale
  } catch {
    return 'en'
  }
}

export default function activate(orca: OrcaWorkerApi): void {
  active = true
  let last: InboxResult | undefined
  let inflight: Promise<InboxResult> | undefined
  // Workers are not told Orca's language: the system language until a panel reports Orca's.
  let orcaLang: Lang = langFor('auto', systemLocale())

  async function setting<T>(key: string, fallback: T): Promise<T> {
    try {
      const value = await orca.settings.get(key)
      return value === undefined || value === null || value === '' ? fallback : (value as T)
    } catch {
      return fallback
    }
  }

  async function showStatus(): Promise<void> {
    if (!last || !active) return
    const lang = pickLang(await setting('language', 'auto'), orcaLang)
    await orca.host.call('statusBar.update', statusFor(last, lang)).catch((e: Error) => orca.log(`statusBar.update: ${e.message}`))
  }

  async function read(force: boolean): Promise<InboxResult> {
    if (!force && last && Date.now() - last.fetchedAt < TTL_MS) return last
    if (inflight) return inflight
    inflight = (async () => {
      let result: InboxResult
      try {
        const python = await setting<unknown>('python', 'python')
        const dir = await setting<unknown>('monitorDir', defaultMonitorDir())
        const demo = (await setting<unknown>('demo', false)) === true
        result = { ...(await runMonitor(python, dir, demo)), page: parsePage(await setting('fullPage', '')) }
      } catch (e) {
        result = { ok: false, error: clip(`unexpected: ${(e as Error).message}`, 500), fetchedAt: Date.now() }
      }
      if (!result.ok) orca.log(`monitor.py failed: ${result.error}`)
      last = result
      await showStatus()
      orca.panels.post('inbox.changed', result)
      return result
    })()
    try {
      return await inflight
    } finally {
      inflight = undefined
    }
  }

  async function schedule(): Promise<void> {
    const seconds = Math.min(3600, Math.max(60, Number(await setting('refreshSeconds', 300)) || 300))
    if (!active) return // deactivated while the setting was read: start no interval
    if (timer) clearInterval(timer)
    timer = setInterval(() => void read(true).catch((e: Error) => orca.log(`refresh: ${e.message}`)), seconds * 1000)
  }

  orca.panels.handle('inbox.get', async (input) => {
    const { force, lang } = input ?? {}
    if ((lang === 'en' || lang === 'zh-TW') && lang !== orcaLang) {
      orcaLang = lang
      void showStatus()
    }
    return read(Boolean(force))
  })
  orca.panels.handle('inbox.mode', async () => ({ demo: (await setting<unknown>('demo', false)) === true }))

  // The spend tab: only when a panel asks (the tab is opened or refreshed). It never touches the
  // status bar, which shows no money.
  let lastSpend: SpendResult | undefined
  let spendInflight: Promise<SpendResult> | undefined
  orca.panels.handle('spend.get', async (input) => {
    const force = Boolean(input?.force)
    if (!force && lastSpend && Date.now() - lastSpend.fetchedAt < SPEND_TTL_MS) return lastSpend
    if (spendInflight) return spendInflight
    spendInflight = (async () => {
      let result: SpendResult
      try {
        const python = await setting<unknown>('python', 'python')
        const dir = await setting<unknown>('monitorDir', defaultMonitorDir())
        const demo = (await setting<unknown>('demo', false)) === true
        result = { ...(await runSpend(python, dir, demo)), page: parsePage(await setting('fullPage', '')) }
      } catch (e) {
        result = { ok: false, error: clip(`unexpected: ${(e as Error).message}`, 500), fetchedAt: Date.now() }
      }
      if (!result.ok) orca.log(`monitor.py --spend failed: ${result.error}`)
      lastSpend = result
      return result
    })()
    try {
      return await spendInflight
    } finally {
      spendInflight = undefined
    }
  })
  orca.commands.register('refresh', async () => {
    const r = await read(true)
    return r.ok ? r.inbox.text[pickLang(await setting('language', 'auto'), orcaLang)].answer : r.error
  })
  orca.settings.onDidChange(({ key }) => {
    if (key === 'language') void showStatus()
    else if (key === 'refreshSeconds') void schedule()
    else if (['python', 'monitorDir', 'demo', 'fullPage'].includes(key)) {
      lastSpend = undefined
      void read(true).catch(() => undefined)
    }
  })

  void read(false).catch((e: Error) => orca.log(`first read: ${e.message}`))
  void schedule()
}

export function deactivate(): void {
  active = false
  if (timer) clearInterval(timer)
  timer = undefined
  for (const child of running) killTree(child.pid)
  running.clear()
}
