# Panel and status bar before and after the UX pass

All images are captured in Orca with `orca plugin shot` from the dev-loaded plugin and show demo
data only (`monitor.py --demo`, or the demo inbox with one link or no cards). Widths: 280 px (narrow)
and the real sidebar width (349 px; the "480" ones were taken while the sidebar was wider). Only
the light theme: `plugin shot --theme dark` does nothing while Orca's window is visible ("capturing
in the current theme so the app is not repainted"). The panel uses Orca components only, so dark
follows Orca's theme without its own colours.

## Problems found (before) and what changed (after)

The review takes the view of an impatient user with the 5-second rule: within 5 seconds, can you tell
whether anything needs you, and which item comes first?

| # | Sev | Problem (before) | Image | After |
| --- | --- | --- | --- | --- |
| 1 | 3 | The first open sometimes stayed on grey skeleton bars with no words, and Refresh was greyed out. It looks broken. (Cause: the panel waited for `settings.get` before it read the inbox.) | `before-loading-stuck-280.png` | It reads at once. Loading is a spinner plus "Reading the monitor…" and how long real data takes. `after-loading-en-280.png` |
| 2 | 3 | Nothing says urgent: the answer is plain black text, and the most coloured thing on screen is the orange "Demo data" badge. | `before-inbox-zh-TW-280.png`, `before-inbox-en-349.png` | The answer sits in a red (danger) box. The demo note moved to the footer in a neutral badge. `after-inbox-zh-TW-280.png` |
| 3 | 3 | Which item comes first is not clear. All cards look the same, and the card title is the *kind* ("You decided, bot has not moved"), not the task. | same | The first card has a red frame, a red kind badge and "Start here". Every card leads with its task in bold and shows the age on the right. |
| 4 | 3 | The action is buried: a tiny muted "Nudge · Paste into a terminal:" at the bottom of each card. | same | Each card has a clear action line: "Nudge: run this in a terminal" and a block of command text. One note under the cards says honestly that the panel cannot copy or run the command for you. |
| 5 | 2 | A link card's button said only "催一下" (Nudge) with an external-link icon. It did not say that it opens a link. | `before-link-zh-TW-480.png` | The button now says "Nudge: open link" / "催一下：打開連結" and has a tooltip. It opens the link with `shell.openExternal` (tested). `after-link-en-wide.png` |
| 6 | 3 | The error state showed the raw "spawn python ENOENT" with no next step. | `before-error-zh-TW-280.png` | The error names the cause and the setting to fix ("Python was not found. Set "Python command" in Settings → Plugins → Bot Monitor Inbox"). It covers python, monitor.py, the orca CLI and timeouts, keeps the raw error under Details, and has a "Try again" button. `after-error-zh-TW-280.png`, `after-error-en-280.png` |
| 7 | 2 | The empty state was a bare heading over a blank panel. | `before-empty-en-480.png` | Orca's EmptyState with a check icon. `after-empty-zh-TW-280.png`, `after-empty-en-wide.png` |
| 8 | 2 | Mixed languages: "Updated 2 秒前" in an English panel (RelativeTime follows Orca's locale, not the plugin setting), and the Refresh label stayed Chinese after the setting changed to English. | `before-empty-en-480.png` | "Updated 02:13" is a plain clock time; all the panel's own words come from one table in the chosen language. |
| 9 | 2 | Status bar: a bare "🔔 3" gives no sense of how long things have waited. An error showed "⚠ !". The tooltip was only the answer sentence. | `before-statusbar-demo.png`, `before-statusbar-error.png` | Now "🔔 3 · 6 days". It is red when the oldest wait is over a day, yellow when it is under, and "✓ 0" in neutral when nothing needs you. An error shows "⚠ Monitor error" with the fix in the tooltip. The tooltip gives the answer, the oldest wait, the first item and "Click to refresh". `after-statusbar-demo.png`, `after-statusbar-empty.png`, `after-statusbar-error.png` |
| 10 | 1 | The Refresh button sat at the top in the most valuable spot. | all before | Refresh is a small icon button in the footer, and turns into a spinner while reading. |

## Still missing compared with the web inbox

- "Keep an eye on (N)", "Done today (N)" and "Team" appear only as counts in the answer's second line. `monitor.py --json` does not carry those lists yet.
- There is no link to the full page: the plugin does not know where the HTML page or the `--serve` address is.
- One-click copy: components panels have no clipboard API.

## v0.1: sections, full page, monitor folder

Captured in Orca with demo data. Each image shows the default sidebar width (349 px) or the narrow width (280 px).

| State | Images |
| --- | --- |
| Inbox, cards first, folded sections below | `v0.1-inbox-en-349.png` (the zh-TW 280 px shot was cropped by the shot tool and is replaced by `r1-inbox-zh-tw-280.png`) |
| Keep an eye on / Done today / Team folded, and "Open full page" for a `--serve` address | `v0.1-sections-fullpage-url-zh-tw-349.png` |
| Full page set to a file path (shown to open by hand; Orca only opens web links) | `v0.1-sections-fullpage-file-en-349.png`, `v0.1-fullpage-file-zh-tw-280.png` |
| Full page not set up | `v0.1-fullpage-not-set-en-280.png` |
| Nothing needs you, sections still there | `v0.1-empty-sections-en-280.png`, `v0.1-empty-sections-zh-tw-280.png` |
| Wrong monitor folder | `v0.1-error-monitor-folder-en-280.png`, `v0.1-error-monitor-folder-zh-tw-280.png` |
| Status bar | `v0.1-statusbar-en.png`, `v0.1-statusbar-zh-tw.png` |

The sections are shown folded: opening one with `plugin shot --act` needs Orca's window hidden.
Their contents (5 + 2 + 8 rows for the demo data) are checked by `src/panel.test.tsx`.

## Review round 1

Captured in Orca with demo data only (`monitor.py --demo`, or the demo inbox cut to one card so the
full page line is in view). Light theme only, for the reason above.

| State | Images |
| --- | --- |
| Demo inbox: "Demo data" on the first line, neutral box and cards (no red or yellow), copy note above the cards, "select and run in a terminal" on each action, the first card's age shown once | `r1-inbox-en-280.png`, `r1-inbox-en-349.png`, `r1-inbox-zh-tw-280.png`, `r1-inbox-zh-tw-349.png` |
| Full page with a `--serve` address: the address is shown next to the button | `r1-fullpage-url-en-280.png`, `r1-fullpage-url-zh-tw-280.png` |
| Full page set to a file: the path in a code block | `r1-fullpage-file-en-280.png`, `r1-fullpage-file-zh-tw-280.png` |
| Full page not set up: one readable instruction | `r1-fullpage-none-en-280.png`, `r1-fullpage-none-zh-tw-280.png` |
| Wrong monitor folder: the fix, then the raw message labelled as such | `r1-error-monitordir-en-280.png`, `r1-error-monitordir-zh-tw-280.png` |
| Status bar, demo: "Demo 3 · oldest 6 days" / 「示範 3 · 最久 6 天」, neutral (cropped to the plugin's own item, 2x) | `r1-statusbar-en.png`, `r1-statusbar-zh-tw.png` |
| Status bar, error | `r1-statusbar-error-en.png`, `r1-statusbar-error-zh-tw.png` |

About the cropped 280 px shots: `orca plugin shot --width 280` sometimes captures the layout from the
previous, wider shot and cuts its left side. Taking the shot again gives the right layout. Every
280 px image here was checked for text cut at the left edge.

Not captured: the folded sections opened, dark theme and real (non-demo) data. Opening sections
(`--act`) and dark theme need Orca's window hidden. Real data is never committed. The rows inside
the sections (title, the whole reason on its own line, then the age) are checked in
`plugin/src/panel.test.tsx`.

## Final round

| State | Images |
| --- | --- |
| Full page set to a long file path: the path wraps in the code view instead of scrolling its tail out of sight | `r2-fullpage-file-long-en-280.png` |
