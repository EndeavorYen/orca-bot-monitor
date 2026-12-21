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
  /** What the card's one button really does; older monitors do not send it. `copy_view` only shows the item,
   *  `copy_chat` opens the chat that owns the item in Orca (it answers nothing), `copy_message` is a command that
   *  messages the bot (the owner fills in `<your message>`). */
  action?: 'open_link' | 'copy_chat' | 'copy_view' | 'copy_message' | 'none'
  /** The command to select and run in a terminal, for `copy_view`, `copy_chat` and `copy_message`; null otherwise. */
  command: string | null
}

export interface InboxCardText {
  kind_label: string
  ago: string
  ref: string
  title: string
  reason: string
  /** The short name of the action: "View item", "Open chat", "Nudge", "Unblock" or "Open link". */
  verb: string
  /** The full button wording and what it copies or opens, in this language (newer monitors only). */
  action_label?: string
  action_hint?: string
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

/** The `spend` block of `monitor.py --json --spend` (botmonitor/statement.py json_view): the spend
 *  statement's headline, key numbers and things worth a look. Neutral lists line up index for index
 *  with the lists of the same name under `text[lang]`. `status` other than "ok", or `pending.total`
 *  above 0, means the numbers are not final (or there are none). */
export interface SpendPending {
  closers: number
  lookups: number
  logs: number
  total: number
}
export interface SpendKpi {
  key: string
  state: 'evaluated' | 'partial' | 'not_evaluated'
}
export interface SpendWorth {
  label: string
  bots: string[]
  days30: boolean
  /** The card's id in the statement page (`#look-7-1`). */
  anchor: string
}
export interface SpendKpiText {
  label: string
  value: string
  note: string
}
export interface SpendWorthText {
  label: string
  who: string
  amount: string
  span: string
  work: string
  evidence: string[]
}
export interface SpendText {
  title: string
  period: string
  /** Why there are no numbers (status other than "ok"); empty otherwise. */
  state: string
  /** What is still being read; empty when nothing is. */
  collecting: string
  headline: string
  unpriced: string
  parts: string
  range: string
  warnings: string[]
  kpis: SpendKpiText[]
  worth_head: string
  worth_sub: string
  worth: SpendWorthText[]
  not_evaluated: string[]
  open_statement: string
}
export interface Spend {
  schema: number
  status: string
  pending: SpendPending
  period: string | null
  days: number | null
  redacted: boolean
  priced: boolean | null
  kpis: SpendKpi[]
  worth: SpendWorth[]
  text: Record<Lang, SpendText>
}

/** `spend: null`: the monitor.py in use has no spend block (older than M-4). */
export type SpendResult =
  | { ok: true; spend: Spend | null; fetchedAt: number; demo: boolean; page: FullPage }
  | { ok: false; error: string; fetchedAt: number; page?: FullPage }

declare module 'orca' {
  interface PluginRequests {
    /** The spend tab: `monitor.py --json --spend`, run only when asked (the tab opens or refreshes). */
    'spend.get': { input: { force?: boolean }; output: SpendResult }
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
