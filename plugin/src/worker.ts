// The worker: runs `python monitor.py --json` (the real monitor rules), caches the answer, keeps
// the status bar count current and answers the panel. It reimplements no rule: it only picks a
// language out of what monitor.py printed.
import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { OrcaWorkerApi } from 'orca/worker'
import type { FullPage, Inbox, InboxResult, Lang } from './protocol'
import { errorHint, fill, shortWait, UI } from './text'

/** A panel read within this many ms reuses the last answer (monitor.py --serve uses 30 s). */
export const TTL_MS = 30_000
/** Real mode makes several `orca bot` calls; give it time, but never hang forever. */
const RUN_TIMEOUT_MS = 90_000
const STATUS_ID = 'count'

let timer: ReturnType<typeof setInterval> | undefined

export function defaultMonitorDir(): string {
  // src/worker.ts -> the repo root, where monitor.py is, for a dev-loaded checkout.
  return fileURLToPath(new URL('../../', import.meta.url))
}

/** The "Full page" setting: an http(s) address, a file path (file:// allowed), or nothing. */
export function parsePage(value: unknown): FullPage {
  const v = typeof value === 'string' ? value.trim() : ''
  if (!v) return { kind: 'none' }
  if (/^https?:\/\//i.test(v)) return { kind: 'url', url: v }
  const path = v.replace(/^file:\/\/\/?/i, (m) => (/^[A-Za-z]:/.test(v.slice(m.length)) ? '' : '/'))
  return { kind: 'file', path: decodeURIComponent(path) }
}

export function runMonitor(python: string, dir: string, demo: boolean): Promise<InboxResult> {
  // Say plainly when the folder is wrong, instead of Python's "can't open file".
  if (!existsSync(join(dir, 'monitor.py'))) {
    return Promise.resolve({ ok: false, error: `monitor.py not found in ${dir}`, fetchedAt: Date.now() })
  }
  const args = ['-X', 'utf8', 'monitor.py', '--json', ...(demo ? ['--demo'] : [])]
  return new Promise((resolve) => {
    execFile(
      python,
      args,
      { cwd: dir, timeout: RUN_TIMEOUT_MS, windowsHide: true, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 },
      (err, stdout, stderr) => {
        const fetchedAt = Date.now()
        let parsed: { ok?: boolean; inbox?: Inbox; error?: string } | undefined
        try {
          parsed = JSON.parse(String(stdout))
        } catch {
          parsed = undefined
        }
        if (parsed?.ok && parsed.inbox && parsed.inbox.schema === 1) {
          resolve({ ok: true, inbox: parsed.inbox, fetchedAt, demo, page: { kind: 'none' } })
          return
        }
        const killed = Boolean(err && (err as { killed?: boolean }).killed)
        const why = killed
          ? `timed out after ${RUN_TIMEOUT_MS / 1000} s`
          : parsed?.error || String(stderr).trim().split('\n').pop() || err?.message || 'no output'
        resolve({ ok: false, error: why.slice(0, 500), fetchedAt })
      }
    )
  })
}

export function pickLang(setting: unknown, fallback: Lang): Lang {
  return setting === 'en' || setting === 'zh-TW' ? setting : fallback
}

/** Count plus the oldest wait at a glance; the tone says how urgent; the tooltip says what first. */
export function statusFor(result: InboxResult, lang: Lang) {
  const t = UI[lang]
  if (!result.ok) {
    return {
      id: STATUS_ID,
      text: t.statusError,
      icon: 'warning' as const,
      tone: 'warning' as const,
      tooltip: `${t.errorTitle}. ${errorHint(result.error, lang)} ${t.statusTip}`
    }
  }
  const { inbox } = result
  const text = inbox.text[lang]
  const demo = result.demo ? ` (${t.demo})` : ''
  if (inbox.count === 0) {
    return { id: STATUS_ID, text: '0', icon: 'check' as const, tone: 'neutral' as const, tooltip: `${text.answer}. ${text.sub}${demo}` }
  }
  const waited = inbox.now - inbox.cards[0].since
  const age = shortWait(waited, lang)
  const first = text.cards[0]
  const work = first.title ? `${first.ref} · ${first.title}` : first.ref
  return {
    id: STATUS_ID,
    text: `${inbox.count} · ${age}`,
    icon: 'bell' as const,
    tone: waited >= 24 * 3_600_000 ? ('danger' as const) : ('warning' as const),
    tooltip: `${text.answer}, ${fill(t.oldest, { age })}${demo}. ${fill(t.first, { work })}. ${t.statusTip}`
  }
}

export default function activate(orca: OrcaWorkerApi): void {
  let last: InboxResult | undefined
  let inflight: Promise<InboxResult> | undefined
  let panelLang: Lang = 'en'

  async function setting<T>(key: string, fallback: T): Promise<T> {
    const value = await orca.settings.get(key)
    return value === undefined || value === null || value === '' ? fallback : (value as T)
  }

  async function read(force: boolean): Promise<InboxResult> {
    if (!force && last && Date.now() - last.fetchedAt < TTL_MS) return last
    if (inflight) return inflight
    inflight = (async () => {
      const python = await setting('python', 'python')
      const dir = await setting('monitorDir', defaultMonitorDir())
      const demo = await setting('demo', true)
      const result = { ...(await runMonitor(python, dir, demo)), page: parsePage(await setting('fullPage', '')) }
      if (!result.ok) orca.log(`monitor.py failed: ${result.error}`)
      last = result
      const lang = pickLang(await setting('language', 'auto'), panelLang)
      await orca.host.call('statusBar.update', statusFor(result, lang)).catch((e: Error) => orca.log(`statusBar.update: ${e.message}`))
      orca.panels.post('inbox.changed', result)
      return result
    })()
    try {
      return await inflight
    } finally {
      inflight = undefined
    }
  }

  orca.panels.handle('inbox.get', async (input) => {
    const { force, lang } = input ?? {}
    if (lang) panelLang = lang
    return read(Boolean(force))
  })
  orca.commands.register('refresh', async () => {
    const r = await read(true)
    return r.ok ? r.inbox.text[pickLang(await setting('language', 'auto'), panelLang)].answer : r.error
  })

  void read(false)
  void setting('refreshSeconds', 300).then((s) => {
    const seconds = Math.min(3600, Math.max(60, Number(s) || 300))
    timer = setInterval(() => void read(true), seconds * 1000)
  })
}

export function deactivate(): void {
  if (timer) clearInterval(timer)
  timer = undefined
}
