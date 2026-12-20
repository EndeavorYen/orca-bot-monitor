// The panel <-> worker contract, declared once: src/panel.tsx and src/worker.ts both read it.
// The inbox shape is what `python monitor.py --json` prints (botmonitor/render.py inbox_view).
export {}

export type Lang = 'en' | 'zh-TW'

export interface InboxCard {
  kind: 'needs_you' | 'decided_idle' | 'mutual_wait'
  verb: 'answer' | 'nudge' | 'unblock'
  bot: string
  target: string | null
  since: number
  link: string | null
  command: string | null
}

export interface InboxCardText {
  kind_label: string
  ago: string
  ref: string
  title: string
  reason: string
  verb: string
}

export interface Inbox {
  schema: number
  now: number
  count: number
  watch: number
  redacted: boolean
  cards: InboxCard[]
  text: Record<Lang, { answer: string; sub: string; cards: InboxCardText[] }>
}

export type InboxResult =
  | { ok: true; inbox: Inbox; fetchedAt: number; demo: boolean }
  | { ok: false; error: string; fetchedAt: number }

declare module 'orca' {
  interface PluginRequests {
    /** The inbox, from the worker's cache when it is younger than the TTL; `force` reads again. */
    'inbox.get': { input: { force?: boolean; lang?: Lang }; output: InboxResult }
  }
  interface PluginPanelEvents {
    /** Posted to open panels after each read. */
    'inbox.changed': InboxResult
  }
}
