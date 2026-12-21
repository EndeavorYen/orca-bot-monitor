// The plugin's own words (the inbox itself is worded by monitor.py) and the small helpers both
// the panel and the worker use: the language pick, a short wait and what a failure means.
import type { FullPage, Lang } from './protocol'

export const SETTINGS_PATH = {
  en: 'Settings → Plugins → Bot Monitor Inbox',
  'zh-TW': '設定 → 外掛 → Bot Monitor Inbox'
} as const

export const UI = {
  en: {
    refresh: 'Refresh',
    loading: 'Reading the monitor…',
    loadingHint: 'Real data takes about 10 seconds.',
    slow: 'This is taking longer than usual ({n} s). The monitor gives up after 90 s.',
    startHere: 'Start here',
    openLink: 'Open link',
    openHint: 'Opens the PR or page in your browser',
    selectCommand: '{verb}: select this command, then run it in a terminal',
    copyHint: 'Orca cannot copy with a click: select the command text and paste it into a terminal.',
    updated: 'Updated {time}',
    demo: 'Demo data',
    demoMarker: 'Demo',
    demoHint: 'Made up, not your bots. Turn off "Demo data" in {path}.',
    errorTitle: 'Could not read the monitor',
    retry: 'Try again',
    details: 'Raw message from the monitor',
    statusError: 'Monitor error',
    fullPage: 'Open full page',
    fullPageHint: 'Opens the monitor page in your browser',
    fullPageFile: 'Full page: Orca can only open web links, so open this file in your browser:',
    fullPageNone: 'Full page: not set up. Set "Full page" in {path} to http://127.0.0.1:8765/ (while python monitor.py --serve runs) or to the path of out/index.html.',
    spinning: 'Busy, no progress ({n})',
    statusTip: 'Click to refresh.',
    tabs: 'Bot inbox views',
    tabInbox: 'Inbox',
    tabSpend: 'Spend',
    spendLoading: 'Reading spend…',
    spendLoadingHint: 'Spend reads more than the inbox (30 days of tasks and the token logs). It gives up after 2 minutes.',
    spendErrorTitle: 'Could not read spend',
    spendMissingTitle: 'No spend data from this monitor',
    spendMissing: 'The monitor.py in use has no spend data. Update orca-bot-monitor to see spend here; the inbox works as before.',
    spendPendingTitle: 'Still collecting: these numbers are not final',
    spendStateTitle: 'No spend numbers yet',
    notFinal: 'Not final',
    notChecked: 'Not checked',
    statementOpen: 'Open the full statement in the browser',
    statementOpenHint: 'Opens the spend statement in your browser',
    statementFile: 'Full statement: Orca can only open web links, so open this file in your browser (python monitor.py --spend writes it):',
    statementNone: 'Full statement: set "Full page" in {path} to the --serve address to open it from here.',
    statementFallback: 'Full spend statement',
    worthView: 'View in statement',
    worthViewHint: 'Opens this card in the spend statement in your browser',
    evidence: 'Evidence ({n})',
    statusCount: '{n} · oldest {age}',
    oldest: 'oldest waited {age}',
    first: 'first: {work}',
    hint: {
      python: 'Python was not found. Set "Python command" in {path} (for example python, py or a full path).',
      pythonCmd: 'The Python command cannot be started. Use python.exe or a full path to it; .cmd and .bat files are not supported. Set "Python command" in {path}.',
      monitor: 'monitor.py was not found. Set "orca-bot-monitor folder" in {path} to the folder that holds monitor.py.',
      orca: 'The orca command did not answer. Check that the Orca CLI runs in a terminal (orca bot list --json).',
      timeout: 'The monitor took too long. Try again; if it keeps happening, run python monitor.py --json in a terminal.',
      tooLarge: 'The monitor printed more than the plugin reads. Run python monitor.py --json in a terminal and report it.',
      unexpected: 'The monitor printed something the plugin does not understand. Update orca-bot-monitor and the plugin together.',
      other: 'Run python monitor.py --json in the orca-bot-monitor folder to see the full error.'
    }
  },
  'zh-TW': {
    refresh: '重新整理',
    loading: '正在讀取 monitor…',
    loadingHint: '真實資料大約要 10 秒。',
    slow: '比平常久（{n} 秒）。超過 90 秒會放棄。',
    startHere: '從這件開始',
    openLink: '打開連結',
    openHint: '在瀏覽器打開 PR 或頁面',
    selectCommand: '{verb}：選取這行指令，貼到終端機執行',
    copyHint: 'Orca 不支援一鍵複製：請選取指令文字，貼到終端機執行。',
    updated: '更新於 {time}',
    demo: '示範資料',
    demoMarker: '示範',
    demoHint: '這是虛構的，不是你的 bot。到 {path} 關掉「Demo data」。',
    errorTitle: '讀不到 monitor',
    retry: '再試一次',
    details: 'monitor 回報的原始訊息',
    statusError: 'Monitor 錯誤',
    fullPage: '打開完整頁面',
    fullPageHint: '在瀏覽器打開 monitor 頁面',
    fullPageFile: '完整頁面：Orca 只能打開網頁連結，請在瀏覽器打開這個檔案：',
    fullPageNone: '完整頁面：還沒設定。到 {path} 把「Full page」設成 http://127.0.0.1:8765/（執行 python monitor.py --serve 時）或 out/index.html 的路徑。',
    spinning: '很忙、沒進度（{n}）',
    statusTip: '點一下重新整理。',
    tabs: 'Bot 收件匣分頁',
    tabInbox: '收件匣',
    tabSpend: '花費',
    spendLoading: '正在讀取花費…',
    spendLoadingHint: '花費要讀的比收件匣多（30 天的工作與 token 紀錄），超過 2 分鐘會放棄。',
    spendErrorTitle: '讀不到花費',
    spendMissingTitle: '這個 monitor 沒有花費資料',
    spendMissing: '目前用的 monitor.py 沒有花費資料。更新 orca-bot-monitor 才能在這裡看花費；收件匣照常運作。',
    spendPendingTitle: '還在讀取：這些數字還不是最終的',
    spendStateTitle: '還沒有花費數字',
    notFinal: '不是最終數字',
    notChecked: '沒有檢查',
    statementOpen: '在瀏覽器打開完整週報',
    statementOpenHint: '在瀏覽器打開花費週報',
    statementFile: '完整週報：Orca 只能打開網頁連結，請在瀏覽器打開這個檔案（python monitor.py --spend 會寫出它）：',
    statementNone: '完整週報：到 {path} 把「Full page」設成 --serve 的網址，就能從這裡打開。',
    statementFallback: '完整週報',
    worthView: '在週報看',
    worthViewHint: '在瀏覽器打開週報裡的這張卡',
    evidence: '證據（{n}）',
    statusCount: '{n} · 最久 {age}',
    oldest: '最久等了 {age}',
    first: '第一件：{work}',
    hint: {
      python: '找不到 Python。請到 {path} 設定「Python command」（例如 python、py 或完整路徑）。',
      pythonCmd: '無法啟動 Python 指令。請用 python.exe 或它的完整路徑，不支援 .cmd 與 .bat。到 {path} 設定「Python command」。',
      monitor: '找不到 monitor.py。請到 {path} 把「orca-bot-monitor folder」設成放 monitor.py 的資料夾。',
      orca: 'orca 指令沒有回應。請確認在終端機能跑 Orca CLI（orca bot list --json）。',
      timeout: 'monitor 跑太久了。請再試一次；一直發生的話，在終端機跑 python monitor.py --json。',
      tooLarge: 'monitor 輸出的內容超過外掛能讀的大小。請在終端機跑 python monitor.py --json 並回報。',
      unexpected: 'monitor 輸出的內容外掛看不懂。請把 orca-bot-monitor 和外掛一起更新。',
      other: '在 orca-bot-monitor 資料夾跑 python monitor.py --json 看完整錯誤。'
    }
  }
} as const

export type ErrorKind = keyof (typeof UI)['en']['hint']

export function fill(template: string, fields: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (m, k: string) => (k in fields ? fields[k] : m))
}

/** Orca's UI language, unless the plugin setting picks one. */
export function langFor(setting: unknown, locale: string): Lang {
  if (setting === 'en' || setting === 'zh-TW') return setting
  return /^zh\b/i.test(locale) ? 'zh-TW' : 'en'
}

/** Real failures of the orca CLI only, never a path that merely has an "orca" folder in it:
 *  - the orca command itself not found (spawn, cmd.exe, a shell, or Python's FileNotFoundError naming it);
 *  - a bare "[WinError 2]" with no file name, which is what monitor.py prints when it cannot start orca;
 *  - monitor.py's "`bot list` did not print JSON (exit N)";
 *  - Python's subprocess timeout for a command list that starts with orca. */
const ORCA_FAILURE = [
  /\bspawn orca(?:\.exe|\.cmd)? ENOENT\b/i,
  /'orca(?:\.exe)?' is not recognized/i,
  /(?:^|\s)orca(?:\.exe)?: (?:command )?not found/i,
  /No such file or directory: '(?:[^']*[\\/])?orca(?:\.exe)?'/i,
  /^\[WinError 2\][^:]*$/,
  /^`[^`]+` did not print JSON \(exit -?\d+\)$/,
  /TimeoutExpired: Command '\['(?:[^']*[\\/])?orca(?:\.exe)?'.*timed out after/i
]

/** What a failure most likely means, from the error text monitor.py, Python or Node gave. */
export function errorKind(error: string): ErrorKind {
  if (/EINVAL/.test(error)) return 'pythonCmd'
  // Before the python check: "'orca' is not recognized" is about orca, not Python.
  if (ORCA_FAILURE.some((re) => re.test(error))) return 'orca'
  if (/spawn .*ENOENT|is not recognized|command not found|Python was not found|Python command setting/i.test(error)) return 'python'
  if (/can't open file|monitor\.py not found|monitor\.py.*(No such file|Errno 2)|folder setting/i.test(error)) return 'monitor'
  if (/^timed out/i.test(error)) return 'timeout'
  if (/^output too large/i.test(error)) return 'tooLarge'
  if (/^unexpected output/i.test(error)) return 'unexpected'
  return 'other'
}

/** What to do about a failure. The spend tab's read is `monitor.py --json --spend`, so its hints
 *  name that command, not the inbox's `monitor.py --json`. */
export function errorHint(error: string, lang: Lang, spend = false): string {
  const hint = fill(UI[lang].hint[errorKind(error)], { path: SETTINGS_PATH[lang] })
  return spend ? hint.replace(/monitor\.py --json\b/g, 'monitor.py --json --spend') : hint
}

/** One worth-a-look card in the statement the --serve address serves; null when there is no web address. */
export function worthLink(page: FullPage | undefined, lang: Lang, period: string | null, anchor: string): string | null {
  const target = statementPage(page, lang)
  if (target.kind !== 'url' || !anchor) return null
  return `${target.url}${period ? `?period=${encodeURIComponent(period)}` : ''}#${encodeURIComponent(anchor)}`
}

/** "45 min", "6 h", "2.5 days" (zh-TW: "45 分鐘", "6 小時", "2.5 天"). */
export function shortWait(ms: number, lang: Lang): string {
  const h = Math.max(0, ms) / 3_600_000
  const zh = lang === 'zh-TW'
  if (h < 1) return zh ? `${Math.max(1, Math.round(h * 60))} 分鐘` : `${Math.max(1, Math.round(h * 60))} min`
  if (h < 48) return zh ? `${Math.round(h)} 小時` : `${Math.round(h)} h`
  const d = Math.round((h / 24) * 10) / 10
  return zh ? `${d} 天` : `${d} days`
}

export function clock(ms: number): string {
  const d = new Date(ms)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** Cut to `n` characters with an ellipsis; whitespace runs become one space. */
export function clip(value: unknown, n: number): string {
  const s = typeof value === 'string' ? value.replace(/\s+/g, ' ').trim() : value == null ? '' : String(value)
  return s.length <= n ? s : `${s.slice(0, n - 1)}…`
}

/** True when the label says what the reason already says (same first word, or first CJK character). */
export function repeats(label: string, reason: string): boolean {
  const first = (s: string) => {
    const t = s.trim().toLowerCase()
    const m = /^[a-z0-9]+/.exec(t)
    return m ? m[0] : t.charAt(0)
  }
  return Boolean(label && reason) && first(label) === first(reason)
}

/** The age is already in the reason ("You decided 6.0 days ago…"): its number appears there. */
export function ageInReason(ago: string, reason: string): boolean {
  const n = /\d+(?:\.\d+)?/.exec(ago)
  return Boolean(n && reason.includes(n[0]))
}

/** Card links are opened in the browser only when they are web links. */
export function webLink(value: unknown): string | null {
  return typeof value === 'string' && /^https?:\/\/\S+$/i.test(value.trim()) ? value.trim() : null
}

/** Where the full spend statement is, from the "Full page" setting: the --serve address's
 *  `/<lang>/spend`, or `spend.html` / `spend.<lang>.html` beside the static inbox file. */
export function statementPage(page: FullPage | undefined, lang: Lang): FullPage {
  if (page?.kind === 'url') {
    const origin = /^(https?:\/\/[^/?#\s]+)/i.exec(page.url)
    return origin ? { kind: 'url', url: `${origin[1]}/${lang}/spend` } : { kind: 'none' }
  }
  if (page?.kind === 'file') {
    const cut = Math.max(page.path.lastIndexOf('/'), page.path.lastIndexOf('\\'))
    return { kind: 'file', path: `${cut >= 0 ? page.path.slice(0, cut + 1) : ''}${lang === 'en' ? 'spend.html' : `spend.${lang}.html`}` }
  }
  return { kind: 'none' }
}
