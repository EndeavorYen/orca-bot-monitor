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

export interface AttentionRow {
  kind: string
  bot: string
  at: number | null
}
export interface AttentionText {
  kind_label: string
  ref: string
  title: string
  reason: string
  ago: string
}
export interface DoneRow {
  bot: string
  at: number
}
export interface DoneText {
  ref: string
  title: string
  ago: string
}
export type TeamState = 'act' | 'warn' | 'working' | 'waiting' | 'idle'
export interface TeamRow {
  name: string
  state: TeamState
  paused: boolean
  open: number
  done_today: number
  last: number | null
}
export interface TeamText {
  state_label: string
  doing: string
  paused_label: string
  counts: string
  ago: string
}

export interface InboxText {
  answer: string
  sub: string
  cards: InboxCardText[]
  /** Section titles and the lists below the cards; absent from an older monitor.py. */
  sections?: { attention: string; done: string; team: string; team_empty: string; spinning?: string }
  attention?: AttentionText[]
  done_today?: DoneText[]
  team?: TeamText[]
  spinning?: AttentionText[]
}

/** What `monitor.py --json` prints under "inbox". Fields are only ever added; each neutral list
 *  lines up index for index with the list of the same name under `text[lang]`. */
export interface Inbox {
  schema: number
  now: number
  count: number
  watch: number
  redacted: boolean
  cards: InboxCard[]
  attention?: AttentionRow[]
  done_today?: DoneRow[]
  team?: TeamRow[]
  /** Extension point for the spinning section (PR-4): null or absent until the monitor has it. */
  spinning?: AttentionRow[] | null
  text: Record<Lang, InboxText>
}

/** Where "Open full page" goes: an http(s) address (opened in the browser), a file path (shown
 *  to open by hand: Orca only opens http, https and mailto links), or nothing configured. */
export type FullPage = { kind: 'url'; url: string } | { kind: 'file'; path: string } | { kind: 'none' }

export type InboxResult =
  | { ok: true; inbox: Inbox; fetchedAt: number; demo: boolean; page: FullPage }
  | { ok: false; error: string; fetchedAt: number; page?: FullPage }

declare module 'orca' {
  interface PluginRequests {
    /** The inbox, from the worker's cache when it is younger than the TTL; `force` reads again. */
    'inbox.get': { input: { force?: boolean; lang?: Lang }; output: InboxResult }
    /** Quick: whether the next read uses demo data (the loading state words itself by it). */
    'inbox.mode': { output: { demo: boolean } }
  }
  interface PluginPanelEvents {
    /** Posted to open panels after each read. */
    'inbox.changed': InboxResult
  }
}
