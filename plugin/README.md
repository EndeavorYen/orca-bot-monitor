# Bot Monitor Inbox — Orca plugin (spike)

**This is a feasibility spike, not a finished plugin.** It answers one question: can
orca-bot-monitor show its inbox inside Orca? It is not meant to be merged unless the owner decides so.

What it does:

- A sidebar panel (**Bot inbox**) with the answer sentence ("3 things need you") and one card per
  thing that needs you, in English or 繁體中文 (follows Orca's language; the plugin setting
  **Language** can pick one).
- A status bar item with the count and the oldest wait ("3 · 6 days"). It is red when the oldest waited over a day,
  yellow when under, "✓ 0" when nothing needs you, and "Monitor error" with the fix in its tooltip. Pressing it reads again.
- Loading, empty and error states. The error state says which setting to fix. Before and after screenshots and the
  problem list are in `docs/README.md`.
- No rule is reimplemented: the worker runs `python monitor.py --json` from the repo and only
  picks a language out of what it prints (`botmonitor/render.py` `inbox_view`).

## How it works

```
panel (components, sandboxed)  --plugin.request('inbox.get')-->  worker (Node, out of process)
                                                                   └─ execFile python monitor.py --json [--demo]
status bar  <--statusBar.update--  worker (every refreshSeconds, default 300 s; panel reads reuse a 30 s cache)
```

Settings (Orca → Settings → plugin):

| Key | Default | Meaning |
| --- | --- | --- |
| `python` | `python` | Command that runs Python 3 |
| `monitorDir` | empty | Folder with `monitor.py`; empty means the folder above this plugin (dev-loaded checkout) |
| `demo` | `true` | Use the made-up demo data (`--demo`); turn off to read Orca |
| `refreshSeconds` | `300` | Status bar refresh interval (60–3600) |
| `language` | `auto` | `auto` (Orca's language), `en`, `zh-TW` |

## Try it (needs the owner's approval in Orca)

```sh
orca plugin test plugin --json       # worker spawns the real monitor.py --demo --json; panel in en and zh-TW
orca plugin check plugin --json      # renders the panel with the worker on a stand-in host
orca plugin dev load plugin --json   # exit 3 approval_required: the owner approves in Orca
```

A card with a PR or web link opens it in the browser. Other cards show `orca bot item show <n>` as command text
to select and paste into a terminal, and the panel says so: components panels have no clipboard, and a panel
cannot type into a terminal.
