# Usage fixture (synthetic)

Hand-written test data for the token usage reader (design: [`docs/design/manager-view.md`](../../docs/design/manager-view.md) §2 and §6 M-0). Nothing here was copied from a real log: every id, name, path and time is made up, and all times fall on 2031-03-04 (UTC). The files have the same **shapes** as the real sources; [`shapes.json`](shapes.json) lists the fields the reader relies on.

| Path | Shape of |
| --- | --- |
| `claude/projects/<project>/<session>.jsonl` | Claude Code session logs: one row per content block, so one message can span several rows |
| `claude/projects/<project>/<session>/subagents/agent-<id>.jsonl` | a subagent's log: `isSidechain: true`, `sessionId` is the parent session |
| `codex/sessions/2031/03/04/rollout-….jsonl` | Codex session logs (one forked): `session_meta`, `turn_context` (model), `event_msg` / `token_count` |
| `orca/public.json` | public Orca CLI output: bots, items with `dispatch` links (epoch-ms windows), `worker-list` / `worker-show` (worktree of a dispatch) |
| `orca/internal.json` | rows of Orca's internal SQLite tables (opt-in, experimental); tests build temporary databases from them |

Ids are shaped like the real ones but use letters that are not hex digits (`sa000001-…`, `ctx_fxa1`), so they cannot be mistaken for real ids and pass `scripts/privacy_check.py`.

## Scenarios

Times are UTC on 2031-03-04. Bots: Atlas (`b-fx1`), Juno (`b-fx2`), Orion (`b-fx3`).

| Dispatch | Bot, item | Window | Worktree | Agent session(s) |
| --- | --- | --- | --- | --- |
| `ctx_fxe1` | Atlas, item 0 (only in the internal tables) | 09:00–09:30 | `/srv/fx/wt-epsilon` | Claude `sa000003` (cwd is a subfolder) |
| `ctx_fxa1` | Atlas, item 1 | 10:00–11:00 | `/srv/fx/wt-alpha` | Claude `sa000001` + subagent `agent-fx01` |
| `ctx_fxb1` | Juno, item 2 | 12:00–12:30 | `/srv/fx/wt-beta` | Claude `sa000002` (one session, reused) |
| `ctx_fxb2` | Juno, item 3 | 13:00–13:30 | `/srv/fx/wt-beta` | Claude `sa000002` |
| `ctx_fxb3` | Juno, item 3 | 14:00–14:30 | `/srv/fx/wt-beta` | `sa000002`, then `sb000002` after `/clear` at 14:10 |
| `ctx_fxc1` | Orion, item 4 | 15:00–16:00 | `/srv/fx/wt-gamma` | Codex `cx000001` |
| `ctx_fxc2` | Orion, item 4 | 16:30–still open | `/srv/fx/wt-gamma` | Codex `cx000001`, then its fork `cx000002` |
| `ctx_fxm1` | Juno, item 2 | none (`state: "missing"`, `startedAt: null`) | — | — |

What each part tests:

- **Duplicates**: `msg_fxa01` is written as 3 rows (thinking, text, tool use) with the same `message.id` and `requestId`; `msg_fxa02` as 2 rows, and once more in the subagent file. Each message counts once.
- **No `requestId`**: `msg_fxb02`.
- **Outside every window**: `msg_fxa04` (11:30, after `ctx_fxa1`), `msg_fxb04` (13:45, between two dispatches of the reused session), `msg_fxn01` (a chat in `/srv/fx/notes`, never a dispatch). These go to "unattributed".
- **Reused session**: `sa000002` serves `ctx_fxb1`, `ctx_fxb2` and `ctx_fxb3`; its messages are split by window.
- **Unknown model**: `msg_fxa03` uses `fx-model-mystery`, which no price table lists.
- **Zero-usage row**: `msg_fxa0s` (`<synthetic>`, an API error placeholder).
- **Fast mode**: `msg_fxb07` has `speed: "fast"`.
- **Broken line**: one assistant row in the `sa000001` log is cut off in the middle of its `usage` (as when a write is interrupted). It is skipped and counted.
- **Codex repeats**: the same `token_count` total is written twice at 15:05; usage is the change in `total_token_usage` (equal to `last_token_usage`).
- **Codex fork**: `cx000002` is forked from `cx000001` at 16:50 and repeats the parent's `session_meta` and `token_count` rows with their original timestamps; only its 16:55 row is new.
- **Trap for text parsers**: a tool call's input in `msg_fxa01` has its own `"model"` and `"usage"` keys.
- **Sentinel**: every piece of message text contains `ZQX-SENTINEL-CONTENT`. No output of the reader may contain it.
- **Time zones**: log rows use UTC ISO strings, the CLI's item links use epoch milliseconds, and `worker-show` / the internal tables use `YYYY-MM-DD HH:MM:SS` (UTC). The same instant appears in all three forms.
