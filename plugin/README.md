# Bot Monitor Inbox: Orca plugin

The orca-bot-monitor inbox inside Orca: does anything need you, and which item comes first?

- **Sidebar panel "Bot inbox"**:
  - The answer sentence ("3 things need you") in a red box, then one card per thing that needs you, oldest first. The first card is marked "Start here".
  - Below the cards, folded sections like the web inbox: **Keep an eye on (N)**, **Done today (N)**, **Team**, and later the spinning bots.
  - An **Open full page** action.
  - English or 繁體中文: it follows Orca's language, and the **Language** setting can pick one.
- **Status bar**: the count and the oldest wait, for example "🔔 3 · 6 days".
  - Red when the oldest has waited over a day, yellow when less, and "✓ 0" when nothing needs you.
  - "⚠ Monitor error" when the monitor could not be read; the tooltip says what to fix.
  - Click it to read again. The status bar never shows money.
- **Read-only**: the plugin never writes to Orca. Its only Orca access is its own settings.

![Inbox, English](docs/v0.1-inbox-en-349.png)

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
| Python command (`python`) | `python` | Command that runs Python 3: `python`, `python3`, `py`, or a full path |
| orca-bot-monitor folder (`monitorDir`) | empty | The folder that holds `monitor.py`. Empty means the folder above this plugin, which is right for a dev-loaded checkout. **Set it when the plugin is installed anywhere else.** |
| Demo data (`demo`) | on | Shows the made-up demo inbox. **Turn it off to see your own bots.** |
| Full page (`fullPage`) | empty | Where "Open full page" goes. Use the address `python monitor.py --serve` prints (for example `http://127.0.0.1:8765/`), which opens in your browser, or the path of the page `python monitor.py` writes (`out/index.html`), which the panel shows for you to open by hand (Orca only opens web links). Empty: the panel says it is not set up. |
| Refresh every (`refreshSeconds`) | 300 | How often the status bar reads again, from 60 to 3600 seconds. It takes effect after the plugin restarts. |
| Language (`language`) | Follow Orca | `en` or `zh-TW` to pick one |

The rules and the local config (`config.local.json`, thresholds, owner name and so on) are the monitor's own. The plugin passes nothing but `--json` (and `--demo`).

### Troubleshooting

| You see | Do this |
| --- | --- |
| "Python was not found" | Set **Python command** to a command that works in a terminal, such as `py` on Windows, or a full path. |
| "monitor.py was not found" | Set **orca-bot-monitor folder** to your checkout, the folder that holds `monitor.py`. |
| "The orca command did not answer" | Check that `orca bot list --json` works in a terminal on the same machine. |
| "The monitor took too long" | Try again. Real data reads every bot through the Orca CLI and takes about 10 seconds; the plugin gives up after 90 seconds. |
| Demo data when you expected your bots | Turn off **Demo data**. |
| "Full page is not set up" | Set **Full page** to the `--serve` address or the path of `out/index.html`. |
| Panel stuck on "Reading the monitor…" | Press refresh. `orca plugin logs local.bot-monitor-inbox --json` shows what the worker printed. |

To remove the plugin: `orca plugin dev unload plugin --json`.

## How it works

```
panel (components)  --plugin.request('inbox.get')-->  worker (Node, out of process)
                                                         └─ python monitor.py --json [--demo]
status bar  <--statusBar.update--  worker
```

- **One source of truth**: `monitor.py --json` (`botmonitor/render.py` `inbox_view`) prints the cards and the folded sections, worded in every language. The plugin only picks a language and lays them out. No rule lives in TypeScript.
- **Reads**: the status bar reads every *Refresh every* seconds. Panel reads reuse a 30-second cache, the same TTL as `--serve`. Only one Python process runs at a time, and parallel requests share it.
- **Compatibility**: fields are only ever added to the JSON. When an older `monitor.py` has no sections, the panel shows the cards only. `spinning` (PR-4) and `spend` (M-4) are optional blocks the panel picks up when they appear.

## Develop

```sh
orca plugin test plugin --json      # panel and worker tests; the worker runs the real monitor.py --demo --json
orca plugin check plugin --json     # renders the panel with the worker on a stand-in host
orca plugin validate plugin --json
orca plugin inspect plugin --json   # must show only trusted-worker + settings:own
npx -p typescript tsc -p plugin     # type check (Node types come from src/node-shims.d.ts)
python -m unittest                  # the monitor, including tests/test_inbox_json.py
```

`docs/` has screenshots captured in Orca with demo data only. The before and after of the UX pass, and the problem list, are in `docs/README.md`.
