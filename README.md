# orca-bot-monitor

A local progress page for a team of Orca bots. It reads items and automation runs through the Orca CLI, then writes **one self-contained HTML file**. The page works offline, loads nothing from a CDN, and needs only the Python 3 standard library. It never writes to Orca.

The page answers one question first: **does anything need me, and what do I do about it?**

| Desktop | Phone |
| --- | --- |
| ![Inbox, desktop](docs/design/img/pr2/after-en-desktop.png) | ![Inbox, phone](docs/design/img/pr2/after-en-mobile.png) |

*Screenshots use the made-up demo data in `demo/` (`python3 monitor.py --demo`).*

From top to bottom:

1. **The answer**: one large sentence, "3 things need you" or "Nothing needs you", with one line under it (how long the oldest has waited, how many things to keep an eye on, how many were done today). A static file also says how long ago it was made; in live mode the page dims when its data may be stale.
2. **One card per thing that needs you**, oldest wait first; the first card has a frame. Each card says what kind of thing it is (*Question for you*, *You decided, bot has not moved*, *Waiting on each other*), the task, the bot, one line of reason, and **one button** that says what it does, never more:
   - *Question for you*: **Copy "open chat" command**. It copies `orca bot chats open <chat id> --bot <name or id> --focus`; paste it into a terminal and Orca opens the chat that owns the task and moves its window there. The command answers nothing: you write the answer in that chat (Orca has no command that answers an item as you, so no button says "Answer" or starts with "Open"). Without a chat id (an older Orca) the card shows a secondary **No chat found: copy view command** button, which copies `orca bot item show <n>` and only shows the item, plus a line saying where to find the work in Orca (under the bot); the PR link, when there is one, is a plain link below the button.
   - *You decided, bot has not moved* and *Waiting on each other*: **Nudge {bot}: copy command** / **Unblock: copy command for {bot}**. Both copy `orca orchestration send --to bot:<name or id> --item <n> --type question --subject "<subject>" --body <your message>`, which mails the bot that owns the task, and the two differ: a nudge's subject is `Status check: task <n>`; an unblock's is `Unblock: task <n> is waiting on <other bot>` and goes to the bot that is waiting (it owns the item), so the card says who receives it and why. A bot whose name has spaces is addressed by its id (`bot:<id>`); a bot with neither a plain name nor a plain id gets a **Can't message {bot}: copy view command** button instead, never a silent downgrade. You write the message: `<your message>` is left unquoted on purpose, so bash, PowerShell and cmd.exe all refuse the command until you replace it with your text in single quotes (double quotes in cmd.exe; double quotes expand `$()` in bash), and nothing is sent before you run it.
   - A card that copies a command keeps its PR or web link as a plain **Open link →** under the reason.
   - After a click, the note inside the card says what to do first (paste it into a terminal), then what the command does, and that a placeholder left as it is errors on purpose and sends nothing. It does not repeat the command, sits in the card (it cannot cover the next card's title) and stays until you press Esc, copy again or click elsewhere. The tooltip says what was copied. The monitor itself never runs a write command; it only reads (`bot list`, `bot item list/show`, `automations`, `worker-list/show`).
   - With `--redact` the button is only a label (no link, no command).
3. **Keep an eye on (N)**, folded: bots that look stuck but nothing waits on you, one line of reason each.
4. **Done today (N)**, folded.
5. **Team**, folded: each bot with one status (*Needs you*, *Keep an eye on*, *Working*, *Waiting*, *No work*), what it is on now, and open / done-today counts.
6. A footer with a **Timeline** link: the old timeline (the last 24 hours or 7 days, one lane per bot, with helper runs, scheduled checks and task events). It stays as it was for now.

The old pixel-art office is still there as an easter egg: add `?view=office` to the page address. It is not in the navigation.

Light and dark themes follow `prefers-color-scheme`, and the page also works at phone width. Every status color comes with an icon or a text label, so color is never the only cue.

## Signals: three levels

| Level | Signal | Rule (default threshold) |
| --- | --- | --- |
| **Act** (red) | Question for you | the task is in Needs you |
| | You decided, bot has not moved | you answered (or the task was made from your decision), then no bot progress for 48 h; Planned or In progress, no helper working |
| | Waiting on each other | A is Waiting, its note names bot B, nothing is scheduled to wake A, B has no matching open task, for over 24 h |
| **Watch** (yellow) | Helper may be stuck | a live helper, but no update for 6 h |
| | Scheduled task error | a scheduled run ended in an error in the last 24 h |
| | Marked in progress, nobody on it | In progress, no live helper, no update for 2 h |
| | Planned, not started | Planned, no update for 48 h |
| | Waiting over 3 days | Waiting, no update for 72 h, and no enabled schedule linked |
| **FYI** (grey) | Scheduled task still running | run status `dispatching`, `running`, `queued` and so on; never an error |
| | Watched on purpose | would be "waiting over 3 days", but an enabled schedule is linked or the note says monitoring |
| | Paused by you | would be "planned, not started", but you paused or postponed it |

### How the rules decide

This section replaces the long explanation that used to sit at the bottom of the page; each card and row now gives its own reason in one line.

Each rule uses a structured field first and falls back to text matching (Chinese and English) only when no field answers the question.

- **You decided**: (1) an event on the task whose actor is the owner (an answer, or the status change with cause `answer` that ends Needs you); (2) a pointer in the task text to an owner event on another task (`item 12 e345`), checked by reading that task; (3) text fallback: the description names the owner plus a decision word (decided, approved, 拍板, 同意…), and the creation time is used. Progress means any bot event after that; owner input and Orca reminders do not count. Events come from `orca bot item show <n> --json`, only for open Planned and In progress tasks, cached in `out/.event-cache.json` by last event id.
- **Paused by you**: `snoozedUntil` in the future, or the owner moved the task back to Planned (not by answering a question); else the latest note with text names the owner plus a pause word (pause, postpone, defer, on hold, 暫停, 延後, 擱置, 先不…).
- **Watched on purpose**: an enabled `automation` link on the task; else the wait note says monitoring, alert, every N minutes, daily, 監控, 告警, 每 30 分…
- **Waiting on each other**: B counts as having picked it up when one of B's open tasks shares a task number with A in either direction (`item 12`, `task 12`, `工作 12`) or the same MR/issue code (`!12`, `#34`, with the repo name when given) in its title, wait note or description.
- **Scheduled checks**: "had work" means the run started and handed out work; "nothing to do" means its quick precheck found nothing and it skipped. Still starting or running is never an error.
- **Done today** counts tasks closed as done since local midnight. "Last update" means any comment, status or link change on a task.
- **Who it waits on** (used by the Office easter egg): Needs you → you. Waiting → a person named right after a wait word (`等 ALEX`, `waiting for @alex`) or listed in `humans` → people; else another bot named in the note → that bot; else review or approval words → people; else outside, schedule or paused. In progress with a helper → bot working; otherwise nobody on it.

### History, direction and idle spinning

The model carries three things per bot. The page shows them in the **Spinning idle** section (only when a bot is spinning, open by default, right under the cards, each row with a "Details →" button), in the "Spinning" sentence under the big answer, and in the **bot panel**: click a bot in the Team list (or that button) to open it on the right (at the bottom on a phone), or link to it with `#bot=<name>`. Esc closes it and puts the focus back on the button. The panel holds the spin check (the rules that match, with their evidence, or why the bot is not spinning), the direction, and the last 14 days; a PR's state there is what Orca last saw, not a live lookup (the panel says so once above the list; a redacted page shows only open, merged, closed or draft). They come only from Orca (no `gh`, no network).

- **History**: done and canceled tasks closed in the last 14 days, with their PRs (`pr` links, and PRs Orca attached to a helper), the PR state Orca last saw (marked `pr_state_source: "orca_last_seen"`; it is not a live lookup), the cancel reason (`closeNote`), and how long each took (created → closed, plus total helper time).
- **Direction**, as facts side by side with no score: what the bot is for (`specialty` in `orca bot list`), its In progress tasks with their "done means" (`doneMeans`), and which repos the PRs of its 5 newest done tasks with a PR went to (canceled tasks do not count; repo names compare case-insensitively). Cancel reasons, purpose and done-means are cleaned like other notes (links, ids and hashes removed) and clipped.
- **Idle spinning**: the bot keeps using resources while nothing moves. A task Waiting with a watch is never spinning; a Waiting task with no watch can still count toward S1.

| Rule | Spinning when (default) | Threshold keys |
| --- | --- | --- |
| S1 runs | at least 3 scheduled runs really woke the agent (`ok_run_statuses`) in 24 h, and none of the bot's tasks had any activity in that time | `spin_runs`, `spin_window_hours` |
| S2 failures | the last 3 finished runs of one enabled schedule all failed, the newest within 24 h | `spin_failures`, `spin_window_hours` |
| S3 attempts | one open Planned or In progress task has at least 4 finished helpers that produced no PR, started in the last 48 h (2 × `spin_window_hours`) and after the latest status change (by the owner or the bot) or owner event of any kind on the task; an owner answer restarts the count, it is not progress | `spin_attempts`, `spin_window_hours` |

Never spinning: a paused bot (every rule). For S1 and S3, a task in Needs you, a task Waiting with an enabled schedule linked or a monitoring note (S1 then ignores that schedule's runs; if the link does not match a known schedule, S1 stays quiet for the bot), a snoozed task, or a Planned task you paused (the pause wording rules apply to Planned only, as elsewhere on the page). Skipped runs (`skipped_precheck`) are not wake-ups. A live helper that has gone quiet stays "helper may be stuck" and is not S1. The model says why a check did not apply (`spin.excluded`, `spin.s1_excluded`, `spin.item_exclusions`: `needs_you`, `watching`, `owner_paused`, `live_worker`, `bot_paused`). S2 only looks at runs from the last 7 days and needs the newest failure within 24 h, so a schedule that runs less often than every 24 h may not trigger it. Spinning thresholds must be whole numbers of at least 1; other values fall back to the default with a warning. With `--redact`, titles, cancel reasons, purpose, done-means, repo names and PR numbers are left out of the model.

### Token usage and cost (data only, not shown yet)

The model also carries `usage`: tokens and an estimated cost per dispatch, task, bot and period (7 and 30 days), how much of it could be tied to a bot (coverage), and where each number came from. A later page will show it. The design is in [`docs/design/manager-view.md`](docs/design/manager-view.md) §2.3 and §3.1.

- **Source**: the agents' own local session logs: Claude Code (`~/.claude/projects`, `$CLAUDE_CONFIG_DIR`, Orca's Claude profiles) and Codex (`~/.codex/sessions`, `$CODEX_HOME`, Orca's Codex home). Only these fields are read: message id, request id, time, model, the token counts (with service tier and speed), and the working folder (`cwd`). Besides these, attribution needs two ids and one path, and nothing else: the Claude Code row's `sessionId`, and the Codex `session_meta` row's `payload.id` and `payload.cwd` (the session id and working folder; not message text). **Message text is never kept, cached or output.** The reader runs only when `usage.enabled` is exactly `true`: `"usage": {"enabled": false}`, `"usage": false`, or any other value (`"false"`, `"no"`, `0`, `null`, a typo) turns it off, so no log, database or CLI call is touched; a value that is not `true` or `false` is reported as `setting_error`.
- **Counted once**: one message is often written as several rows (one per content block) and can also appear in another log (a subagent, a resumed or forked session); rows with the same message id and request id count once. For Codex, a repeated `token_count` total is not new usage, and a fork's copied rows count once.
- **Tied to a dispatch by time**: a message counts for a dispatch when its time falls inside the dispatch's window and its working folder is inside the dispatch's worktree (from `orca orchestration worker-list`, followed page by page, and `worker-show`, at most `cli_lookups_per_build` calls per build, cached; an answer without a finished window or a worktree is asked again after 10 minutes while the link is live or completed; a stopped or failed link is asked once). The window starts at the earlier of the task link's `startedAt` and `worker-show`'s `dispatchedAt` (the link is often written late), and ends at the later of the link's `settledAt` and `worker-show`'s `completedAt`; a window still running means "until now", and a link that stopped or failed without an end is closed, not open. Windows are half-open (start included, end not), so a message exactly where one window ends and the next begins belongs to the next. Where windows overlap, a session that is known to work for only one of them (from its other messages, or from the internal databases) decides. One worker session often serves several dispatches, so a session's total is never used. A message that falls in no window, or in more than one, goes to **unattributed**, and is never spread over bots; the model says why: `outside_window` (its session or folder belongs to dispatches, but not at that time), `not_a_dispatch` (no dispatch knows its session or folder, such as your own chats or a bot's home chat) or `ambiguous`. Times are compared as UTC: text with a zone offset (`Z`, `+08:00`) is converted, text without one is UTC, and numbers are epoch milliseconds (or seconds, when small).
- **Task and bot** totals are the sums of their dispatches. **Coverage** is the share of all tokens in the period that could be tied to a dispatch. Each period also lists its **gaps** and says `complete`: the page reads closed tasks for the last 15 days. Only a spend collect (`source.collect(cfg, spend=True)`; no page asks for it yet) pages back 30, keeping the older ones apart in the snapshot's `older_items`. A period longer than what the snapshot lists has the gap `older_dispatches_not_listed` (with a note) and is never `complete`; the internal databases close that gap.
- **Cost** is an estimate at API prices, not a bill: `tokens × price` per token type (input, output, cache read, cache write 5 min, cache write 1 h) from the `prices` table in `config.local.json`, which you fill in from the provider's price page (`as_of` is the day you copied it; older than 90 days is flagged). A model with a `variants` entry for `fast` (or a service tier) uses that price for such messages; a message whose speed or service tier has no `variants` entry is unpriced (shown as `model (variant)`), not priced as standard. A model, or a token type, missing from the table is **unpriced**: its tokens are listed but left out of the cost, never counted as 0. Without a table there are only token counts. `config.example.json` has a made-up table with made-up model names.
- **Known limit of the public path**: another session working in the same folder at the same time (for example a coordinator in a worker's worktree) counts for that dispatch, because only the folder and the time are known.
- **Orca's internal databases** (experimental, opt-in with `"orca_internal": true`): read-only, they add the dispatch's agent session ids (so a session that moved to another folder still counts, `/clear` is followed, and a session that belongs to another Orca session is no longer counted just for sharing the folder), worktrees, and dispatches the task list no longer shows. Such a dispatch has no `worker-show` answer, so its window ends at the later of `dispatch_contexts.completed_at` and `bot_work.closed_at` (workers often go on after `completed_at`); one without `closed_at` has no reliable end, and every period it starts in gets the gap `internal_dispatch_without_end` and is not `complete`. Numbers found only this way are marked experimental and their share of coverage is shown separately. A missing, locked or unreadable database, table or column only lowers coverage (`internal_source` is `ok`, `partial` or `unavailable`, with the missing parts listed); each database is opened once, read-only, and given up after 0.2 s if locked. If a table is there but its contents changed shape (for example the JSON that holds the session ids, a time that no longer parses, or `bot_work.closed_at` gone), `internal_source` is `schema_changed` with the places listed, and the numbers fall back to the public path.
- **Speed**: each log is cached by size, modification time and a hash of its first 4 KB in `out/.usage-cache.json` (on Linux and macOS readable by your user only; on Windows it gets the access rights of the `out/` folder); a log that grew is read from where the last read stopped, a log that was rewritten is read again, and logs last written before the period are not opened. A damaged cache entry is read again instead of trusted. Known limit: a log rewritten with the same first 4 KB and a larger size is taken as appended to (agent logs are only ever appended to). A cold read stops after `read_budget_seconds` and finishes on the next builds, so `--serve` stays within its read interval. `reading_complete` says whether every log was read and every CLI lookup answered (logs that could not be opened are counted as `unreadable` and make it `false`); `complete` also needs every period to be without gaps. Folder names are compared without case only on Windows.

### Spend metrics and labels

`botmonitor/spend.py` builds the `spend` model from the usage numbers above, the tasks and their history, and the config. The spend statement (below) shows it; the inbox, `--json` and the inbox's model do not (demo mode carries `{"status": "demo"}` there). The design is [`docs/design/manager-view.md`](docs/design/manager-view.md) §3 and §6 M-2. It uses no LLM, no keyword or text matching and never reads message text; there are no scores and no rankings. Activity (tokens, dispatches, commits) is reported as level L0 and never counts as output.

- **Periods**: 7 days and 30 days (`usage.periods_days`). "Cost, no delivery", overlap and "no work" always look 30 days back.
- **Delivery levels**: L1 done with nothing to check, L2 done with a PR / URL / file link, L3 L2 whose PR Orca last saw as `merged` (no `gh` call, and `pr_state_source` says so). A bot declared `{"name": "Lyra", "role": "research"}` (or `review`) in the config `bots` is not expected to leave a PR, so its L1 counts as delivered. The model never judges whether a task's done-means was met: it lists the original text beside the deliverables.
- **Buckets**: every attributed message falls into exactly one of `delivered`, `spinning`, `canceled_by_bot`, `direction_changed` (the owner cancelled), `canceled_unknown`, `waiting_on_you`, `done_without_evidence`, `in_progress_with_progress`, `in_progress_no_progress`, `progress_unknown` (the model cannot tell whether the task moved: no events for it, or a PR / URL link with no time; also work after a task was delivered before the period), `item_unknown`, tried in that order; they add up to the attributed cost. Unattributed spend is listed separately and blamed on no bot. Without a price table every cost is `null` (tokens only); a model with no price is unpriced, not 0.
- **Spinning** takes the hits above as time windows. S3 covers one task's spend. S1 covers the bot's window but takes only what would otherwise be `in_progress_no_progress` (waiting on you, a watched wait, canceled, progressed and done spend keep their bucket). S2 slices no spend: the spend cannot be tied to the failing schedule's runs. They are the hits of **now** (`coverage: current_hits_only`), so spinning that ended earlier in a 7- or 30-day period is not found. When S1 cannot be judged (a watch that matches no known schedule) or an S3 task's events cannot be read, the status is `partial:<reason>`. Without a spin model the model says `spin_source: unavailable` and that bucket is `not_evaluated`, never "no spinning". The same goes for the canceled split: without events for closed tasks nobody knows who canceled, so `canceled_by_bot` and `direction_changed` are `not_evaluated` (`closer_events_unavailable`) and the money sits in `canceled_unknown`. `waste.unknown_tokens` / `unknown_cost` report what the model could not place (`canceled_unknown`, `progress_unknown`, `item_unknown`); none of it is a waste candidate, none of it is "clean". A bucket's `delivered` needs the task to be completed inside the period.
- **Labels** (each raised only when all its evidence holds; each exclusion that applies is recorded in `checked_not_flagged` with a reason code): `busy_no_progress` (an open task whose spend is at least `busy_cost_multiple` times the bot's median spend per task, or at least `busy_cost_amount`; when some of the bot's spend in the period has no price, the same test runs on tokens with `busy_tokens` and the evidence says `basis: tokens`; at least `busy_dispatches` workers since the owner last touched it; no status event; no new PR / URL / file link; no new commit on its worktrees), `done_without_evidence`, `cost_no_delivery` (30 days), `overlap` (same PR, or the same folder at the same time, 30 days) and `no_work` (30 days; idle costs nothing and is not waste; like `cost_no_delivery` it needs 30 days of closed tasks, runs and logs, and a known bot age, otherwise it is `delivery_history_incomplete`, `runs_history_incomplete`, `spend_history_incomplete` or `bot_age_unverifiable`; "has spent" means tokens, priced or not). `labels_status` says for each label (and the spinning bucket and the canceled split) `evaluated` or `not_evaluated:<reason>`. If an exclusion cannot be checked because its data is missing (no events for a closed task, no git, no handoff list, unknown bot age, closed-task list shorter than 30 days), the label is not raised and the entry says why.
- **Coverage** under `coverage_min_pct` (80) sets `low_coverage` on the period.
- **Thresholds** are in `thresholds` (`busy_cost_multiple`, `busy_cost_amount`, `busy_tokens`, `busy_dispatches`, `coverage_min_pct`); `busy_dispatches` is a whole number of at least 1 (like the spinning ones), other bad values fall back to the default. A task whose events could not be read has no entry in the snapshot's `events` (unknown), never an empty list. Events come from `orca bot item show`: for open Planned and In progress tasks and, only on a spend collect, for tasks closed in the last 30 days that are canceled or done with no PR / URL / file link. Those are read newest first, at most `closed_events_per_build` (24) per build, and cached by the task's last event id; until all are read the canceled split and `done_without_evidence` are `not_evaluated:closer_events_pending` (`closer_events_pending` counts them). A PR / URL / file link gets its time from the `linked` event that added it; a link no event dates leaves `busy_no_progress` unraised with `link_time_unknown`.

### The spend statement: spend and output

A separate page read top to bottom (design [`docs/design/manager-view.md`](docs/design/manager-view.md) §5 option B, §6 M-3): one sentence ("Spent $154, delivered 34", or tokens when there is no price table; always marked as an API-price estimate with the price table's `as_of`, and a warning when that is over 90 days old), four numbers (cost per delivered task, spinning, waiting on you, not tied to a bot, with coverage and a low-coverage warning under `coverage_min_pct`), where the money went (one bar for the team), the things worth a look sorted by amount (each with its evidence values, a button that copies the task's Orca command or opens its PR, and a link to the bot's panel in the inbox), what was checked and not flagged and why, what could not be checked this time (from `labels_status`: never shown as 0 or clean), and one row per bot (sorted by spend; no scores, no ranks). The period switch flips between 7 and 30 days; "cost, no delivery", overlap and "no work" always look 30 days back. While closed tasks, helper folders or logs are still being read, the page says "Still collecting: N left" and fades the numbers.

- `--serve`: `/<lang>/spend?period=7d|30d`, linked as *Spend and output →* beside the Team heading and in the inbox footer. It is built on its own thread (it reads more: closed tasks for 30 days and their events), so the inbox never waits for it; until the first build is done the page says so and asks again by itself.
- Static files: `python3 monitor.py --spend` also writes `spend.html` (English) and `spend.zh-TW.html` beside `--out`. Without `--spend` nothing extra is read or written (the inbox link then has no page behind it).
- The five label names can be reworded in the config (`spend_wording`, for example `{"busy_no_progress": {"zh-TW": "...", "en": "..."}}`); the rules and evidence stay the same.
- `--redact` hides task titles, task numbers, done-means and closing notes; item ids and dispatch ids are never shown. Without `--redact`, done-means and closing notes have links, ids and hashes removed like other notes.
- `python3 monitor.py --demo --spend` (or `--serve --demo`) shows a made-up statement from `demo/spend.json` with a fictional price table.

Plain words throughout: a running agent session is a *helper* (分身), an Orca item is a *task* (工作). Notes shown on the page have links, ids and hashes removed.

## Install

```sh
git clone https://github.com/EndeavorYen/orca-bot-monitor.git
cd orca-bot-monitor
python3 monitor.py --demo --out out/demo.html   # try it with demo data
python3 monitor.py                              # real data -> out/index.html
python3 monitor.py --serve                      # live page that stays fresh while open
```

You need Python 3.9 or newer and the Orca CLI. The CLI command is taken from `$ORCA_CLI_COMMAND` and falls back to `orca`.

**Windows:** run `python` (or `py`) wherever this README says `python3`, for example `python monitor.py --demo --out out/demo.html`. Orca's output is always read as UTF-8, so you do not need `PYTHONUTF8=1` or `chcp 65001`, even when the system code page is cp950 or another non-UTF-8 one.

```
python3 monitor.py [--config FILE] [--out out/index.html] [--refresh 300]
                   [--redact] [--demo] [--lang en|zh-TW|pseudo] [--dump-snapshot FILE] [--json] [--spend]
                   [--serve [--port 8765] [--ttl 30] [--no-browser]]
```

- `--refresh N` makes the page reload itself every N seconds. `0` turns this off. The default comes from the config (300).
- `--redact` replaces task titles with `task #1`, `task #2` (`工作 #1` in Chinese) and so on, replaces schedule names with `schedule #1` and so on, and drops wait notes, owner questions, run errors and helper titles. Card buttons become plain labels: no link and no copy command (the command would show the task number). Bot names, counts and timings stay. Use it when you want to share a screenshot.
- `--demo` renders `demo/snapshot.json`. Demo mode never calls Orca and never reads `config.local.json`.
- `--lang` sets the default language. Every run also writes the other language next to `--out` (`out/index.zh-TW.html` beside an English `out/index.html`, or `out/index.en.html` beside a Chinese one); the link at the top right of the page switches between them and is labelled in the other language ("中文" on the English page, "English" on the Chinese one).
- Which language opens. **Static files:** each file shows its own language, so a single shared file always reads as it says; `?lang=` opens the other file, and after a reader clicks the switch the files follow that choice (kept in the browser). The browser language is never used for static files. **Live mode:** `?lang=`, then the reader's last click on the switch (a cookie), then `language` in the config, then the browser language (any Chinese opens zh-TW, anything else English).
- `language` in the config may be written `en`, `EN`, `zh-TW`, `zh_TW`, `zh-tw` or `zh`. Anything else prints one warning and uses the default.
- `--json` prints the inbox as JSON on stdout (UTF-8) and writes no page. It holds the answer sentence and the cards (each with its `action` — `open_link`, `copy_chat`, `copy_view`, `copy_message` or `none` — plus its `link` and the `command` to copy, which is `null` for `open_link`; the per-language text adds `action_label` and `action_hint`), plus the folded sections Keep an eye on, Done today and Team, all worded in every language. Errors print `{"ok": false, "error": ...}` and exit 2. Fields are only ever added. The Orca plugin in `plugin/` reads it, so the rules stay in one place.
- `--lang pseudo` (or `?lang=pseudo` in live mode) is a test language for layout and missing strings: English about 40% longer, accented and in brackets. Plain English on that page is text that skipped the string table.

## Configuration

Copy `config.example.json` to `config.local.json` and edit the copy. `config.local.json` is git-ignored. Every key is optional:

| Key | Default | Meaning |
| --- | --- | --- |
| `bots` | `null` | bots to show: names, or `{"name": "Lyra", "role": "research"}` to declare a role; `null` asks `orca bot list` |
| `exclude_bots` | `[]` | bot names to hide |
| `title` | `null` | page title |
| `language` | `null` | `"en"` or `"zh-TW"`; `null` writes English first for static files and follows the browser in live mode |
| `timezone` | `null` | IANA zone for times; `null` uses the machine's zone |
| `orca_command` | `null` | path to the Orca CLI |
| `refresh_seconds` | `300` | auto-reload interval |
| `thresholds` | see above | `spinning_hours`, `stalled_worker_hours`, `stale_planned_hours`, `long_wait_hours`, `failed_run_window_hours`, `decided_idle_hours` (48), `mutual_wait_hours` (24), `spin_runs` (3), `spin_failures` (3), `spin_attempts` (4), `spin_window_hours` (24), `busy_cost_multiple` (2), `busy_cost_amount` (`null`), `busy_tokens` (10000000), `busy_dispatches` (3), `coverage_min_pct` (80) |
| `bot_aliases` | `{}` | other names a bot goes by in notes, e.g. `{"Juno": ["JN"]}` |
| `humans` | `[]` | people's names; a wait note naming one counts as waiting on a person |
| `event_cache` | `"out/.event-cache.json"` | cache for task events; `null` turns it off. Written to a temp file and renamed, so two monitor processes (the plugin's inbox and spend tab) never leave a half-written cache |
| `closed_events_per_build` | `24` | spend collect only: at most this many `bot item show` calls for closed tasks per build (a whole number of at least 1) |
| `usage` | see `botmonitor/config.py` | token usage reader: `enabled` (`true`; `false` reads nothing), `claude_dirs` / `codex_dirs` (`null`: the usual places), `periods_days` (`[7, 30]`), `cache` (`"out/.usage-cache.json"`), `read_budget_seconds` (10), `cli_lookups_per_build` (24), `orca_internal` (`false`; experimental), `orca_data_dir` (`null`: this OS's Orca folder) |
| `prices` | `null` | API prices for the cost estimate: `as_of`, `currency`, `per_tokens` (1,000,000) and `models` → `{"input", "output", "cache_read", "cache_write_5m", "cache_write_1h", "variants": {"fast": {...}}}`; see `config.example.json` (made-up prices) |
| `ok_run_statuses`, `in_flight_run_statuses`, `skipped_run_statuses`, `failed_run_statuses` | see `botmonitor/config.py` | how run statuses are read; an unknown status counts as still running unless it contains fail, error, timeout, abort or crash |

## Live mode: always fresh when you open it

```sh
python3 monitor.py --serve          # Windows: double-click monitor-serve.cmd
```

This starts a small web server on `http://127.0.0.1:8765/` (this machine only) and opens the page in your browser. No Orca automation, scheduled task or background service is needed. Close the window (or press Ctrl+C) to stop it.

- **Fresh while you look.** The open page asks the server for new data every 10 seconds and swaps the content in place, without a full reload; the view (inbox, Timeline or Office), the 24 h / 7 d choice and open lists stay as they were. A line under the header says how many seconds ago the data was read.
- **Nothing runs when nobody looks.** Orca is read only when a page asks. A hidden tab (minimized, or another tab in front) stops asking, and asks again the moment you come back. With no page open the server just sleeps.
- **A cap on Orca reads.** One read is reused for `--ttl` seconds (default 30, minimum 5), however many tabs are open; requests that arrive during a read wait for that same read. So the data on screen is at most about `ttl` + 10 seconds plus one read old (about 45 seconds with the defaults), and Orca is read at most once every 30 seconds.
- **Failures do not break the page.** If a read fails, the page keeps the last good data and shows the error and its time next to the age; a failed read also waits `ttl` before the next try. If the server itself stops, the page says so and keeps the last data. Before the first successful read you see a short "could not read Orca yet" page that retries by itself.
- **Safe defaults.** The server binds to 127.0.0.1 only and answers only requests addressed to `127.0.0.1` or `localhost`. It still never writes to Orca. If port 8765 is taken by another running monitor, it opens that one instead of starting a second; if it is taken by something else, a free port is used.
- **Both languages from one read.** Every page lives at `/en/`, `/zh-TW/` (or `/pseudo/`). `/` redirects there, choosing `?lang=`, then your last click on the switch, then the config language, then the browser's; `/zh-TW` without the slash redirects too, and so does any other path (`/fr/`, `/zh-TW//`): to the page `/` would pick. The server keeps the read data, not a finished page, and words it per language, so switching language never reads Orca again.
- All the usual options apply: `--config`, `--lang`, `--redact`, `--demo` (try `python3 monitor.py --serve --demo`). `--out` and `--refresh` are not used in this mode.

`monitor-serve.cmd` runs `py -3 monitor.py --serve` (or `python` when the `py` launcher is missing) from the repository folder, and passes extra options through, for example `monitor-serve.cmd --lang zh-TW`. To put it on the desktop, right-click it and choose *Send to > Desktop (create shortcut)*.

## Run it every 10 minutes with an Orca automation

If you prefer a static file (for example, to open it from another tool), the original way still works:

Create an Orca automation that runs every 10 minutes, and put the monitor in the automation's **precheck** instead of in its prompt:

```sh
python3 ~/orca-bot-monitor/monitor.py --out ~/orca-bot-monitor/out/index.html; exit 1
```

A precheck that exits non-zero makes Orca skip the run. The page is regenerated, but no agent is ever woken up and no tokens are spent. Then open `out/index.html` in a browser and leave it open; it reloads itself every `refresh_seconds`.

## Privacy design

This repository is public. Real data must stay on your machine:

- Real bot names and settings go in `config.local.json`, which is git-ignored. The repository ships only `config.example.json`, which uses made-up bots.
- Generated pages and screenshots of real data go in `out/`, which is git-ignored.
- `demo/` and `docs/` contain only made-up data with generic task titles.
- `--redact` hides titles and notes, so you can share a screenshot.
- The token usage reader takes only ids, times, model names, token counts, session ids and working folders from agent logs, never message text; its cache stays in `out/`. `"usage": {"enabled": false}` turns it off.
- `scripts/privacy_check.py` scans every tracked file, and with `--commits` every commit message as well. It looks for email addresses, home-directory paths, token-shaped strings, UUIDs, long hex ids and Orca dispatch ids. It also reads a local, git-ignored `.privacy-denylist` with one term per line, where you can list your real bot names, product names and host names. See `.privacy-denylist.example`. CI runs the check on every push.

Before you push, run:

```sh
python3 -m unittest
python3 scripts/privacy_check.py --commits
```

## Development

- `botmonitor/source.py`: read-only collection through the Orca CLI, and the demo loader
- `botmonitor/analyze.py`: signal levels, who each task waits on, trends, office poses, timeline marks and redaction
- `botmonitor/rules.py`: the structured-first rules (owner decisions, pauses, watched waits, references) and their text fallbacks
- `botmonitor/render.py`, `office.py`, `assets/`: the HTML, the pixel sprites, the CSS and JS
- `botmonitor/serve.py`: `--serve` mode, the local server and the rate-limited page cache
- `botmonitor/usage.py`: token usage from agent logs, deduped, tied to dispatches by time, priced; coverage and sources
- `scripts/screenshots.py`: screenshots of each view with headless Chrome or Chromium (`--mobile`, `--dark`)
- `demo/usage/`: a made-up fixture with the shapes of agent session logs (Claude Code, Codex) and of the Orca dispatch rows, for the token usage reader that later versions add; `shapes.json` lists the fields the reader relies on (see [`demo/usage/README.md`](demo/usage/README.md))
- `scripts/usage_shape_check.py`: checks this machine's real logs and Orca data against `demo/usage/shapes.json`, read-only; prints only field names and counts (`--orca-cli`, `--orca-internal`)
- `tests/`: unittest suites for every signal rule, redaction, demo output, the privacy check and the usage fixture's shapes

## 繁體中文說明

這是 Orca bot 團隊的本機工作進度監控頁。它透過 Orca CLI 只讀各 bot 的工作與定時檢查紀錄，產生一個自給自足的 HTML 檔。頁面不載入外部資源，離線也能開，只需要 Python 3 標準函式庫。

- **一打開就回答「有沒有事要我做」**：最上面一句大字（「有 3 件事要你處理」或「沒有要你處理的事」）加一行補充；下面每件事一張卡片，等最久的在最上面、第一張加框；每張卡片一行原因和一個按鈕（回答／催一下／解除卡住）。按鈕只寫它真的會做的事：「等你回答」的卡片是「打開對話：複製開啟指令」（複製 `orca bot chats open <chat id> --bot <名稱> --focus`，貼到終端機執行後 Orca 會打開負責這個工作的對話；指令本身不會回答，Orca 也沒有能代你回答的指令，要回答請在那個對話裡寫）；沒有對話 id 時是「打開連結 →」（PR 或網頁），再沒有就是「查看工作：複製查看指令」（`orca bot item show <n>`，只顯示工作）；「催一下」「解除卡住」是「複製訊息指令」（複製 `orca orchestration send --to bot:<名稱> --item <n> ... --body <your message>`，傳給負責這個工作的 bot；`<your message>` 故意不加引號，你換成自己要說的話（加引號）之前 shell 會拒絕執行，所以不會誤送）。提示與「已複製」都會寫出複製了什麼、會做什麼。monitor 自己不執行任何寫入指令。`--redact` 時按鈕只是標籤。再往下是收合的「要留意（N）」「今天完成（N）」「團隊」，頁尾有「時間軸」連結（舊的時間軸）。舊的辦公室畫面保留成彩蛋：網址加 `?view=office`。
- **訊號分三級**：要處理（紅：等你回答、你拍板了但 bot 還沒動、互等而對方沒接）、注意（黃：分身疑似卡住、定時工作出錯、標進行中但沒人在做、排了但還沒開始、等待超過 3 天）、僅供參考（灰：定時工作執行中、長期監看、你暫停的）。灰色不上紅黃。
- **判斷方式**：先看結構化欄位（事件的發起者是不是擁有者、狀態變更的原因、連結的定時檢查是否啟用、暫緩時間），沒有才用中英文字比對。完整規則見上方英文〈How the rules decide〉（原本頁面最下方的長說明已移到那裡）；每張卡片自帶一行原因。
- **紀錄、方向與空轉**（畫面：有 bot 空轉時，答案下面一句「🌀 有 N 個 bot 在空轉」，卡片下方展開「空轉」區塊；團隊裡每個 bot 是一顆按鈕，點一下在右側（手機在底部）打開面板：空轉檢查、方向、最近 14 天；網址加 `#bot=<名稱>` 可以直接打開，Esc 關閉並把焦點放回原按鈕；PR 狀態是 Orca 最後看到的，不是即時查詢）：每個 bot 的 14 天紀錄（完成／取消、PR 與 Orca 記下的 PR 狀態、取消原因、耗時）；方向只並列事實、不打分數（用途、進行中工作與「完成的定義」、最近 PR 集中在哪些 repo）；空轉三條規則 S1（24 小時內真的叫醒 agent ≥ 3 次但工作都沒動）、S2（同一個定時工作最近 3 次都失敗）、S3（同一件工作 48 小時內、最後一次狀態變更之後 ≥ 4 個分身結束且沒產出 PR；你在該工作上有任何動作就重新計算，不算進展）。門檻在 `thresholds` 的 `spin_runs`、`spin_failures`、`spin_attempts`、`spin_window_hours`。有監看的等待、等你回答、你暫停（只看 Planned）或 snooze、bot 暫停、`skipped_precheck` 都不算空轉；沒有監看的等待仍可能算進 S1。少於每 24 小時跑一次的定時工作可能不會觸發 S2。只讀 Orca，不呼叫 `gh`。
- **用量與花費（目前只在資料裡，畫面還沒顯示）**：讀 agent 自己的本機紀錄（Claude Code、Codex），只取訊息 id、request id、時間、model、token 數、session id 與工作資料夾，**不讀、不存、不輸出任何訊息文字**（session id 來自 Claude Code 的 `sessionId` 與 Codex 的 `payload.id` / `payload.cwd`）；只有 `usage.enabled` 恰好是 `true` 才會讀，其他任何值都視為關閉。同一則訊息多列只算一次；每則訊息依時間落在哪個 dispatch 的時間窗、且工作資料夾在該 dispatch 的 worktree 裡，才算給那個 dispatch（工作與 bot 是 dispatch 的加總），落不進或同時落進多個窗的列為「無法歸屬」，不攤給任何 bot，並算出覆蓋率。畫面只讀最近 15 天的已結束工作。只有為花費收集時（`collect(spend=True)`，目前沒有任何畫面要求）才往回翻到 30 天，較舊的另存在 snapshot 的 `older_items`；30 天內「取消」或「完成但沒有 PR / URL / 檔案 link」的工作另外各呼叫一次 `bot item show`（最新的先讀，每次最多 `closed_events_per_build` 個，預設 24，依最後事件 id 快取），全部讀完前相關項目是 `not_evaluated:closer_events_pending`。花費是「以 API 價格估算」，價格表放在 `config.local.json` 的 `prices` 並寫上 `as_of`；表上沒有的 model 標「未定價」、不算進總額（不是算 0）。Orca 內部資料庫是實驗性、需手動開啟（`"orca_internal": true`）的唯讀備援，缺資料庫、缺表或缺欄位時只會讓覆蓋率變低。
- **時間軸（歷史）**：預設隱藏「沒事跳過」的檢查，可勾選顯示；圖例用文字說明形狀。
- **Windows**：把本文的 `python3` 換成 `python`（或 `py`）。Orca 的輸出一律以 UTF-8 讀取，系統碼頁是 cp950 也能正常執行，不需要設 `PYTHONUTF8=1` 或 `chcp 65001`。
- **設定**：把 `config.example.json` 複製成 `config.local.json`（已列入 gitignore）再修改。`"language": "zh-TW"` 預設顯示中文介面（也接受 `zh_TW`、`zh-tw`、`zh`、`EN` 等寫法；不認得的值會印一行警告並用預設語言）；`bot_aliases`、`humans` 可補充 bot 別名與審查者名字。
- **語言切換**：每次執行都會同時產生兩種語言，`--out` 是預設語言，另一種放在旁邊（例如英文的 `out/index.html` 旁邊是 `out/index.zh-TW.html`）。頁面右上角的按鈕用另一種語言標示（中文頁顯示「English」、英文頁顯示「中文」）。開哪一種語言：**靜態檔**每個檔案顯示它自己的語言（只分享一個檔案也不會被轉走），`?lang=` 會開另一個檔案，按過切換鈕之後才會跟著那次選擇（存在瀏覽器）；靜態檔不看瀏覽器語言。**即時模式**的順序是 `?lang=` → 上次按切換鈕的選擇（cookie）→ 設定檔 `language` → 瀏覽器語言。`--lang pseudo`（即時模式用 `?lang=pseudo`）是測試用的假語言：英文加長約 40%、加重音符號與括號，頁面上沒被括號包住的英文就是沒走字串表的寫死文字。
- **即時模式（建議）**：執行 `python monitor.py --serve`，或在 Windows 上雙擊 `monitor-serve.cmd`。它會在本機 `http://127.0.0.1:8765/` 開一個小伺服器（只綁 127.0.0.1，外部連不到）並自動打開瀏覽器，不需要 Orca 排程、Windows 排程或開機常駐服務；關掉視窗或按 Ctrl+C 就停止。
  - 頁面開著時每 10 秒向伺服器要新資料，只替換內容、不整頁重新載入，目前的畫面（收件匣、歷史或辦公室）、24 小時／7 天選擇和展開的清單都會保留。頁首下方會顯示「資料是 N 秒前讀的」。
  - 沒人看就不跑：只有頁面來要資料時才讀 Orca；分頁被縮小或切到背景就停止詢問，切回來立刻更新。
  - 讀 Orca 有上限：同一份資料在 `--ttl` 秒內（預設 30，最少 5）重用，開幾個分頁都一樣；讀取進行中的其他請求會等同一次結果。所以畫面上的資料最多約舊 `ttl` + 10 秒再加一次讀取時間（預設約 45 秒），Orca 最多每 30 秒讀一次。
  - 失敗不會整頁壞掉：讀 Orca 失敗時保留上一份資料，並顯示錯誤與發生時間；失敗後一樣等 `ttl` 秒才重試。伺服器本身停掉時，頁面也會提示並保留最後的資料。第一次就讀不到時，會先顯示「還讀不到 Orca」的頁面並自動重試。
  - 兩種語言共用同一次讀取：頁面一律在 `/en/`、`/zh-TW/`（或 `/pseudo/`），`/` 與 `?lang=` 會轉過去，`/zh-TW` 少了斜線也會轉；伺服器快取的是讀到的資料而不是做好的頁面，切換語言不會多讀 Orca。
  - 一樣不寫入 Orca。8765 埠被另一個監控頁占用時，會直接打開那一個而不是再開一個；被其他程式占用時改用空的埠。`--config`、`--lang`、`--redact`、`--demo` 照常可用（可以先試 `python monitor.py --serve --demo`）；此模式不使用 `--out` 與 `--refresh`。
  - 想放到桌面：在 `monitor-serve.cmd` 上按右鍵 →「傳送到 → 桌面（建立捷徑）」。額外參數可以直接接在後面，例如 `monitor-serve.cmd --lang zh-TW`。
- **花費與產出（週報）**：收件匣「團隊」標題旁與頁尾有「花費與產出 →」連結。`--serve` 下是 `/<語言>/spend?period=7d|30d`，在自己的執行緒建立，不會拖慢收件匣；靜態檔要加 `--spend` 才會輸出 `spend.html`、`spend.zh-TW.html`。頁面由上往下：一句大字（花多少、交付幾件；以 API 價格估算並標價格表日期）、四個數字、錢花到哪、值得看一下（依金額排序，每件列證據並一鍵打開工作或 bot 詳情）、檢查過不標記、這次沒有檢查的項目、每個 bot 的帳本（依花費排序，沒有分數與名次）。還在收集資料時會顯示「還在收集：剩 N 項」。五個標籤名稱可以用設定檔的 `spend_wording` 改字，規則不變。
- **排程（靜態檔，原本的用法仍可用）**：建立一個每 10 分鐘跑的 Orca 自動化，在 precheck 裡執行 `python3 monitor.py ...; exit 1`。precheck 以非 0 結束，Orca 就會略過這次執行，不會叫醒 agent，也不花 token。
- **隱私**：真實資料只會留在本機，`config.local.json`、`out/`、`.privacy-denylist` 都不進 git。分享截圖前請用 `--redact` 遮蔽標題與備註。push 前請先跑 `python3 scripts/privacy_check.py --commits`。

## License

MIT, see [LICENSE](LICENSE).
