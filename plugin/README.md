# Bot Monitor Inbox: Orca plugin

The orca-bot-monitor inbox inside Orca: does anything need you, and which item comes first?

- **Sidebar panel "Bot inbox"**:
  - The answer sentence ("3 things need you") in a red box, then one card per thing that needs you, oldest first. The first card is marked "Start here" and has a red frame.
  - Below the cards, folded sections like the web inbox: **Keep an eye on (N)**, **Done today (N)**, **Team**, and later the spinning bots. Each row shows the whole reason on its own line.
  - An **Open full page** action, with the address next to it.
  - With **Demo data** on, the first line says "Demo data" and nothing is red or yellow, so made-up data never looks like a real alarm.
  - English or 繁體中文: it follows Orca's language, and the **Language** setting can pick one.
- **Spend tab "Spend" / 「花費」** (second tab of the panel): the spend statement's headline, its four key numbers and the things worth a look, worded by `monitor.py`, plus a way to open the full statement in the browser.
  - The first screen has the headline, the worth-a-look count and the open-statement button; each card's evidence is folded, and with a `--serve` address each card has **View in statement / 在週報看**, which opens that card in the statement.
  - It runs `python monitor.py --json --spend` only when the tab is shown (the panel remembers the last tab), with its own timeout (115 s) and its own 2-minute reuse. The inbox's own read stays `--json` and costs what it did before.
  - Still collecting: the numbers come under a "not final" note. An error, "waiting" or "off" shows the state and no numbers. Unpriced tokens are named, never shown as $0.
  - A `monitor.py` older than M-4 (no `spend` block, or no `--spend` flag) shows a message, not an error.
- **Status bar**: the count and the oldest wait, for example "🔔 3 · oldest 6 days" / 「🔔 3 · 最久 6 天」.
  - Red when the oldest has waited over a day, yellow when less, and "✓ 0" when nothing needs you.
  - Demo data reads "Demo 3 · oldest 6 days" / 「示範 3 · 最久 6 天」 in a neutral colour.
  - "⚠ Monitor error" when the monitor could not be read; the tooltip says what to fix.
  - Click it to read again. The status bar never shows money.
- **Read-only**: the plugin never writes to Orca. Its only Orca access is its own settings.

![Inbox with demo data, English](../docs/plugin/r1-inbox-en-349.png)

## Use it

### Install

The plugin is not in a catalog yet. Load it from a checkout of this repository:

```sh
git clone https://github.com/EndeavorYen/orca-bot-monitor.git
cd orca-bot-monitor
orca plugin dev load plugin --json
```

You need Python 3 on the same machine as Orca. Turn plugins on first under **Settings → Plugins** if Orca says `plugin_system_disabled`.

### Approve

The first load stops with `approval_required` (exit 3). Orca shows exactly what the plugin asks for:

- It runs its own code in a separate Node.js process on the Orca host, with your user account's access. The worker starts `python monitor.py --json` and reads what it prints.
- It reads and changes its own settings (`settings:own`).
- It adds the panel "Bot inbox", the command "Bot Monitor: refresh inbox" and one status bar item.

If you agree, run the command Orca printed, with the fingerprint Orca gave you: `orca plugin dev load plugin --json --approve <fingerprint>`. Later code updates in the same folder do not ask again. New access does.

### Settings

Find them under **Settings → Plugins → Bot Monitor Inbox**.

| Setting | Default | What it does |
| --- | --- | --- |
| Python command (`python`) | `python` | Command that runs Python 3: `python`, `python3`, `py`, or a full path to `python.exe`. A `.cmd` or `.bat` wrapper does not work: Node refuses to start one directly. |
| orca-bot-monitor folder (`monitorDir`) | empty | The folder that holds `monitor.py`. Empty means the folder above this plugin, which is right for a dev-loaded checkout. **Set it when the plugin is installed anywhere else.** |
| Demo data (`demo`) | off | Shows the made-up demo inbox instead of your bots. The panel and the status bar say "Demo" while it is on. |
| Full page (`fullPage`) | empty | Where "Open full page" goes. Use the address `python monitor.py --serve` prints (for example `http://127.0.0.1:8765/`), which opens in your browser, or the path of the page `python monitor.py` writes (`out/index.html`), which the panel shows for you to open by hand (Orca only opens web links). Empty: the panel says it is not set up. |
| Refresh every (`refreshSeconds`) | 300 | How often the status bar reads again, from 60 to 3600 seconds. A change applies at once. |
| Language (`language`) | Follow Orca | `en` or `zh-TW` to pick one. With *Follow Orca*, the status bar uses your system language until the panel first opens, then Orca's: Orca tells panels its language but not workers. A set language applies to the status bar at once. |

The rules and the local config (`config.local.json`, thresholds, owner name and so on) are the monitor's own. The plugin passes nothing but `--json` (and `--demo`, and `--spend` for the spend tab).

### Troubleshooting

| You see | Do this |
| --- | --- |
| "Python was not found" | Set **Python command** to a command that works in a terminal, such as `py` on Windows, or a full path. On Windows, the message "Python was not found; run without arguments to install from the Microsoft Store" comes from the Store shortcut, not a real Python: install Python, or turn the shortcut off under *Settings → Apps → Advanced app settings → App execution aliases*. |
| "The Python command cannot be started" (raw message has `EINVAL`) | The Python command is a `.cmd` or `.bat` file. Use `python.exe` or its full path instead. |
| "monitor.py was not found" | Set **orca-bot-monitor folder** to your checkout, the folder that holds `monitor.py`. |
| "The orca command did not answer" | Check that `orca bot list --json` works in a terminal on the same machine. |
| "The monitor took too long" | Try again. Real data reads every bot through the Orca CLI and takes about 10 seconds; the plugin gives up after 90 seconds and stops `monitor.py` and everything it started. |
| "The monitor printed more than the plugin reads" or "…something the plugin does not understand" | Run `python monitor.py --json` in the folder and check what it prints. The plugin reads at most 8 MB and only output in the shape it knows. |
| "Demo data" when you expected your bots | Turn off **Demo data** under Settings → Plugins → Bot Monitor Inbox. A copy that was loaded while demo was the default keeps it on until you turn it off. |
| "Full page: not set up" | Set **Full page** to the `--serve` address or the path of `out/index.html`. |
| Panel stuck on "Reading the monitor…" | Press refresh. `orca plugin logs local.bot-monitor-inbox --json` shows what the worker printed. |

To remove the plugin: `orca plugin dev unload plugin --json`.

### What Orca cannot do yet

- **No one-click copy.** Components panels have no clipboard API. Select the command text and paste it into a terminal.
- **No way to open an item or answer one from the plugin.** The plugin API has no call for them (`workspace.open` opens a workspace, not an item; `shell.openExternal` opens only http(s) and mailto links), and the CLI has no command that answers an item as you. So each card shows what it can honestly do: **Open chat** (the command `orca bot chats open <chat id> --bot <name or id> --focus` to paste into a terminal: Orca opens the chat that owns the task; it answers nothing), **Open link** (the PR or page), **View item** (`orca bot item show <n>`, which only shows the item), or **Nudge** / **Unblock** (an `orca orchestration send --to bot:<name or id> --item <n> --subject "Status check: task <n>"` or `"Unblock: task <n> is waiting on <other>"` `--body <your message>` command that mails the bot; replace `<your message>` with your text in single quotes, or the shell refuses it on purpose). The width of the panel at 280 px cannot be checked outside Orca; look at it in Orca. The plugin runs none of these; its only Orca access is its own settings.
- **No link into Settings.** Plugins cannot open the Settings page. The panel names the path (Settings → Plugins → Bot Monitor Inbox) instead.
- **Only web links open.** A file path for the full page is shown in a code block to open by hand.

## How it works

```
panel (components)  --plugin.request('inbox.get')-->  worker (Node, out of process)
                                                         └─ python monitor.py --json [--demo]
status bar  <--statusBar.update--  worker
spend tab   --plugin.request('spend.get')-->  worker  └─ python monitor.py --json --spend [--demo]   (only when the tab is shown)
```

- **One source of truth**: `monitor.py --json` (`botmonitor/render.py` `inbox_view`) prints the cards and the folded sections, worded in every language. The plugin only picks a language and lays them out. No rule lives in TypeScript.
- **Checks**: the worker checks the whole shape of what `monitor.py` printed (both languages, one text per card, matching counts, lists of objects) before it uses it. Anything else is an "unexpected output" error, never a crash. It clips long titles, reasons, names and commands and keeps only `http(s)` card links.
- **Reads**: the status bar reads every *Refresh every* seconds. Panel reads reuse a 30-second cache, the same TTL as `--serve`. Only one Python process runs at a time, and parallel requests share it.
- **Compatibility**: fields are only ever added to the JSON. When an older `monitor.py` has no sections, the panel shows the cards only. `spinning` (PR-4) is an optional block the panel picks up when it appears. `spend` (M-4) comes only with `--spend` (`botmonitor/statement.py` `json_view`), and the worker checks its shape like the inbox's.
- **Full statement link**: from the **Full page** setting: a `--serve` address opens `<address>/<lang>/spend`; a file path shows `spend.html` / `spend.zh-TW.html` beside it (written by `python monitor.py --spend`).

## Develop

```sh
orca plugin test plugin --json      # panel and worker tests; the worker runs the real monitor.py --demo --json
orca plugin check plugin --json     # renders the panel with the worker on a stand-in host
orca plugin validate plugin --json
orca plugin inspect plugin --json   # must show only trusted-worker + settings:own
npx -p typescript tsc -p plugin     # type check (Node types come from src/node-shims.d.ts)
python -m unittest                  # the monitor, including tests/test_inbox_json.py
```

`../docs/plugin/` has screenshots captured in Orca with demo data only. The before and after of the UX pass, and the problem list, are in `../docs/plugin/README.md`.
