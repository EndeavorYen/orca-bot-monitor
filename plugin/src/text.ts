// The plugin's own words (the inbox itself is worded by monitor.py) and the small helpers both
// the panel and the worker use: the language pick, a short wait and what a failure means.
import type { Lang } from './protocol'

export const SETTINGS_PATH = {
  en: 'Settings → Plugins → Bot Monitor Inbox',
  'zh-TW': '設定 → 外掛 → Bot Monitor Inbox'
} as const

export const UI = {
  en: {
    refresh: 'Refresh',
    loading: 'Reading the monitor…',
    loadingHint: 'With real data this can take about 10 seconds.',
    startHere: 'Start here',
    open: '{verb}: open link',
    openHint: 'Opens the PR or page in your browser',
    runInTerminal: '{verb}: run this in a terminal',
    copyHint: 'Commands: select the text to copy it, then paste it into a terminal. The panel cannot copy or run it for you.',
    updated: 'Updated {time}',
    demo: 'Demo data',
    demoHint: 'Turn off "Demo data" in {path} to see your bots.',
    errorTitle: 'Could not read the monitor',
    retry: 'Try again',
    details: 'Details',
    statusError: 'Monitor error',
    fullPage: 'Open full page',
    fullPageHint: 'Opens the monitor page in your browser',
    fullPageFile: 'Full page: open this file in your browser (Orca can only open web links):',
    fullPageNone: 'Full page is not set up. Set "Full page" in {path} to the address python monitor.py --serve prints, or to the path of out/index.html.',
    spinning: 'Busy, no progress ({n})',
    statusTip: 'Click to refresh.',
    oldest: 'oldest waited {age}',
    first: 'first: {work}',
    hint: {
      python: 'Python was not found. Set "Python command" in {path} (for example python, py or a full path).',
      monitor: 'monitor.py was not found. Set "orca-bot-monitor folder" in {path} to the folder that holds monitor.py.',
      orca: 'The orca command did not answer. Check that the Orca CLI runs in a terminal (orca bot list --json).',
      timeout: 'The monitor took too long. Try again; if it keeps happening, run python monitor.py --json in a terminal.',
      other: 'Run python monitor.py --json in the orca-bot-monitor folder to see the full error.'
    }
  },
  'zh-TW': {
    refresh: '重新整理',
    loading: '正在讀取 monitor…',
    loadingHint: '真實資料大約要 10 秒。',
    startHere: '從這件開始',
    open: '{verb}：打開連結',
    openHint: '在瀏覽器打開 PR 或頁面',
    runInTerminal: '{verb}：在終端機執行',
    copyHint: '指令：選取文字複製，再貼到終端機執行。panel 無法替你複製或執行。',
    updated: '更新於 {time}',
    demo: '示範資料',
    demoHint: '到 {path} 關掉「Demo data」就會顯示你的 bot。',
    errorTitle: '讀不到 monitor',
    retry: '再試一次',
    details: '詳細',
    statusError: 'Monitor 錯誤',
    fullPage: '打開完整頁面',
    fullPageHint: '在瀏覽器打開 monitor 頁面',
    fullPageFile: '完整頁面：請在瀏覽器打開這個檔案（Orca 只能打開網頁連結）：',
    fullPageNone: '還沒設定完整頁面。請到 {path} 把「Full page」設成 python monitor.py --serve 顯示的網址，或 out/index.html 的路徑。',
    spinning: '很忙、沒進度（{n}）',
    statusTip: '點一下重新整理。',
    oldest: '最久等了 {age}',
    first: '第一件：{work}',
    hint: {
      python: '找不到 Python。請到 {path} 設定「Python command」（例如 python、py 或完整路徑）。',
      monitor: '找不到 monitor.py。請到 {path} 把「orca-bot-monitor folder」設成放 monitor.py 的資料夾。',
      orca: 'orca 指令沒有回應。請確認在終端機能跑 Orca CLI（orca bot list --json）。',
      timeout: 'monitor 跑太久了。請再試一次；一直發生的話，在終端機跑 python monitor.py --json。',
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

/** What a failure most likely means, from the error text monitor.py or Node gave. */
export function errorKind(error: string): ErrorKind {
  if (/spawn .*ENOENT|is not recognized|command not found/i.test(error)) return 'python'
  if (/can't open file|monitor\.py not found|monitor\.py.*(No such file|Errno 2)/i.test(error)) return 'monitor'
  if (/ETIMEDOUT|timed out|SIGTERM|killed/i.test(error)) return 'timeout'
  if (/WinError 2|No such file|did not print JSON|orca/i.test(error)) return 'orca'
  return 'other'
}

export function errorHint(error: string, lang: Lang): string {
  return fill(UI[lang].hint[errorKind(error)], { path: SETTINGS_PATH[lang] })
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
