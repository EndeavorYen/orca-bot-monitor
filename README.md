# orca-bot-monitor

A local progress page for a team of Orca bots. It reads items and automation runs through the Orca CLI, then writes **one self-contained HTML file**. The page works offline, loads nothing from a CDN, and needs only the Python 3 standard library. It never writes to Orca.

The page has three views. A tab bar at the top switches between them, and the page remembers the last view you used.

| Report | Office | Timeline |
| --- | --- | --- |
| ![Report view](docs/screenshot-report.png) | ![Office view](docs/screenshot-office.png) | ![Timeline view](docs/screenshot-timeline.png) |

*Screenshots use the made-up demo data in `demo/` (`python3 monitor.py --demo`).*

- **Report**: a summary table per bot (in progress, waiting, needs you, planned, live workers, done in 24h / 7d, automation runs in 24h, last activity), then the list of signals, then what is waiting on you. A `How each signal is computed` section at the bottom explains every rule.
- **Office**: a pixel-art office with one desk per bot, drawn with inline SVG and CSS only. Each pose shows the bot's state:

  | Pose | State |
  | --- | --- |
  | typing, screen lit | a worker is running |
  | asleep on the desk (Zzz) | idle spin |
  | sweating, spinner on screen | a worker looks stuck |
  | hand up, "!" overhead | an item needs your decision |
  | coffee | only Waiting items |
  | sitting at the desk | open work, nothing running and no signal yet |
  | in the lounge | no open items |

  Tags above a desk name its signals. Hover a desk, or tap it on a phone, to see its numbers. Under `prefers-reduced-motion` the animations stop and the poses stay.
- **Timeline**: the last 24 hours, or the last 7 days, with one lane per bot. Each lane shows worker runs (from dispatch start and settle times), automation runs (ran, skipped and failed each have their own shape and color) and item events (created, last activity, closed). A red line marks "now". Hover or tap a mark to see its details.

Light and dark themes follow `prefers-color-scheme`, and the page also works at phone width. Every status color comes with an icon or a text label, so color is never the only cue.

## Signals

| Signal | Rule (default threshold) |
| --- | --- |
| Idle spin | In progress, no live worker (dispatch state `working`, `ready` or `running`), quiet for more than 2 h |
| Worker stalled | has a live worker, but the item has been quiet for more than 6 h |
| Sitting idle | Planned and untouched for more than 48 h |
| Long wait | Waiting and untouched for more than 72 h |
| Run failed | an automation run in the last 24 h ended in a failure status |

**Needs you** is listed apart from the signals. Such an item is blocked on the owner, so it does not count against the bot. A bot with no open items is shown as **Idle**, which is not a signal either. Every threshold can be changed in the config.

## Install

```sh
git clone https://github.com/EndeavorYen/orca-bot-monitor.git
cd orca-bot-monitor
python3 monitor.py --demo --out out/demo.html   # try it with demo data
python3 monitor.py                              # real data -> out/index.html
```

You need Python 3.9 or newer and the Orca CLI. The CLI command is taken from `$ORCA_CLI_COMMAND` and falls back to `orca`.

```
python3 monitor.py [--config FILE] [--out out/index.html] [--refresh 300]
                   [--redact] [--demo] [--lang en|zh-TW] [--dump-snapshot FILE]
```

- `--refresh N` makes the page reload itself every N seconds. `0` turns this off. The default comes from the config (300).
- `--redact` replaces item titles with `item #1`, `item #2` and so on, replaces schedule names with `schedule #1` and so on, and drops wait notes, owner questions, run errors and worker titles. Bot names, numbers and timings stay. Use it when you want to share a screenshot.
- `--demo` renders `demo/snapshot.json`. Demo mode never calls Orca and never reads `config.local.json`.

## Configuration

Copy `config.example.json` to `config.local.json` and edit the copy. `config.local.json` is git-ignored. Every key is optional:

| Key | Default | Meaning |
| --- | --- | --- |
| `bots` | `null` | bot names to show; `null` asks `orca bot list` |
| `exclude_bots` | `[]` | bot names to hide |
| `title` | `null` | page title |
| `language` | `"en"` | `"en"` or `"zh-TW"` |
| `timezone` | `null` | IANA zone for times; `null` uses the machine's zone |
| `orca_command` | `null` | path to the Orca CLI |
| `refresh_seconds` | `300` | auto-reload interval |
| `thresholds` | see above | `spinning_hours`, `stalled_worker_hours`, `stale_planned_hours`, `long_wait_hours`, `failed_run_window_hours` |

## Run it every 10 minutes with an Orca automation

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
- `scripts/privacy_check.py` scans every tracked file, and with `--commits` every commit message as well. It looks for email addresses, home-directory paths, token-shaped strings, UUIDs, long hex ids and Orca dispatch ids. It also reads a local, git-ignored `.privacy-denylist` with one term per line, where you can list your real bot names, product names and host names. See `.privacy-denylist.example`. CI runs the check on every push.

Before you push, run:

```sh
python3 -m unittest
python3 scripts/privacy_check.py --commits
```

## Development

- `botmonitor/source.py`: read-only collection through the Orca CLI, and the demo loader
- `botmonitor/analyze.py`: counts, signals, office poses, timeline marks and redaction
- `botmonitor/render.py`, `office.py`, `assets/`: the HTML, the pixel sprites, the CSS and JS
- `scripts/screenshots.py`: screenshots of each view with headless Chrome or Chromium (`--mobile`, `--dark`)
- `tests/`: unittest suites for signals, redaction, demo output and the privacy check

## 繁體中文說明

這是 Orca bot 團隊的本機工作進度監控頁。它透過 Orca CLI 只讀 items 與排程執行紀錄，產生一個自給自足的 HTML 檔。頁面不載入外部資源，離線也能開，只需要 Python 3 標準函式庫。

- **三個視圖**：報表（總覽表、訊號清單、等你決定的事）、擬人辦公室（像素風，每個 bot 一張桌子，動作反映狀態）、時間軸（近 24 小時或 7 天，每個 bot 一條泳道，上面有排程執行、item 事件與 worker 區段）。
- **訊號**：空轉、worker 疑似卡住、放著沒動、等太久、排程失敗，門檻都可以在設定檔調整。「等你決定」單獨列出，不算 bot 偷懶；沒有任何 open item 的 bot 標「閒置」，也不算訊號。
- **設定**：把 `config.example.json` 複製成 `config.local.json`（已列入 gitignore）再修改。把 `"language"` 設成 `"zh-TW"` 就會顯示中文介面。沒有指定 `bots` 時，會自動用 `orca bot list` 抓清單。
- **排程**：建立一個每 10 分鐘跑的 Orca 自動化，在 precheck 裡執行 `python3 monitor.py ...; exit 1`。precheck 以非 0 結束，Orca 就會略過這次執行，所以不會叫醒 agent，也不花 token。
- **隱私**：真實資料只會留在本機，`config.local.json`、`out/`、`.privacy-denylist` 都不進 git。分享截圖前請用 `--redact` 遮蔽標題與備註。push 前請先跑 `python3 scripts/privacy_check.py --commits`。

## License

MIT, see [LICENSE](LICENSE).
