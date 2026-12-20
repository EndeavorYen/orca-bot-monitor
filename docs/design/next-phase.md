# 下一階段設計：從第一原理重做 Dashboard（含 zh-TW / EN）

> 狀態：**設計提案，等待 owner 核准**。本 PR 只有文件、截圖與靜態 prototype，沒有改任何 production 程式碼。
> 依循 cowork skill 的 Stage 1（Design First）。所有關於程式的敘述都附 `file:line`，所有指令結果都是實際執行的輸出。

## 0. 一頁摘要

- **Owner 的問題**：「看不懂 dashboard，太複雜、不直覺。」量測結果吻合：現在的頁面有 **33 種要背的視覺概念**、報表有 **7 個區塊**、整頁約 **2,573 個英文字**，而且整頁**沒有任何一個「下一步」按鈕**（§2）。
- **開發者打開 monitor 真正想問的只有一題**：「**現在有沒有事要我做？做哪件？**」其次才是「有沒有東西壞掉／卡住」、「今天完成了什麼」（§3）。
- **建議**：採用 **選項 A「收件匣」** 當資訊架構骨幹，再加上選項 C 的吉祥物與口語問候作為「好玩」的那一層；Office 和 Timeline 從預設畫面移除（§5、§6）。
- **i18n**：把語言從「產生頁面時決定」改成「頁面上一個按鈕切換」，字串表維持在一個地方，另加 pseudo-locale 測長字串版面（§7）。
- **先修一個現有問題**：`main` 的 CI 從 PR #1 起就是紅的，原因是 privacy check 擋到 squash merge 自動加上的 `Co-authored-by` email，以及每個 PR 的 run 都會掃到 GitHub 自動產生的 merge commit（訊息裡有兩個 40 位 sha）。這個檢查本身屬於「judge」，必須用獨立、經 owner 核准的 `ci:` PR 修（§1.5、§8 PR-0）。
- **PR 拆分**：PR-0 修 CI，PR-1 i18n 地基（畫面不變），PR-2 新資訊架構，PR-3 好玩層與舊視圖下架。每個 PR 都能單獨測試（§8）。

---

## 1. 現況

### 1.1 這個工具在做什麼

透過 Orca CLI **唯讀**讀取各 bot 的 item、automation、run，產生一個自給自足的 HTML 頁面（不連 CDN、只用 Python 標準函式庫）。

| 層 | 檔案 | 職責 |
| --- | --- | --- |
| 進入點 | `monitor.py:63-97` | argparse；靜態檔模式寫 `--out`，`--serve` 走即時模式（`monitor.py:83-84`） |
| 資料收集 | `botmonitor/source.py:81-124` | `orca bot list`、`bot item list`（分頁）、`automations list`、`automations runs`；只對 open 的 Planned / In progress item 呼叫 `bot item show` 取事件（`source.py:154-198`），以 last event id 快取 |
| 設定 | `botmonitor/config.py:11-49` | `DEFAULTS`；`config.local.json`（git-ignored）覆蓋 |
| 規則 | `botmonitor/rules.py` | 結構化欄位優先、文字比對備援：owner 決定（`rules.py:140-165`）、owner 暫停（`rules.py:175-196`）、刻意監看（`rules.py:199-207`） |
| 分析 | `botmonitor/analyze.py:139-220` | snapshot → view model：11 種訊號、6 種「卡在誰」、7 種姿勢、趨勢 |
| 呈現 | `botmonitor/render.py:588-617`、`office.py`、`assets/` | 三個分頁（Report / Office / Timeline）組成一頁 HTML |
| 即時模式 | `botmonitor/serve.py` | 綁 127.0.0.1、檢查 Host header（`serve.py:89-93`）、`PageCache` 每 `ttl` 秒最多讀一次 Orca（`serve.py:29-73`） |
| 字串 | `botmonitor/i18n.py:8`、`334-336` | `STRINGS["en"]`、`STRINGS["zh-TW"]` 各 207 個 key，缺的 key 回落英文 |

### 1.2 如何執行

```sh
python monitor.py --demo --out out/demo.html     # 假資料，不碰 Orca
python monitor.py                                # 真資料 -> out/index.html
python monitor.py --serve --demo --port 9461 --no-browser   # 即時模式（UX QA 用這個）
```

### 1.3 實際存在的檢查指令與結果（2026-12-20，Windows、Python 3.13.2）

repo 沒有 typecheck，也沒有 build 步驟（純 Python 標準函式庫）。CI 跑三步（`.github/workflows/ci.yml:19-25`）：unit test、privacy check、demo render。

| 指令 | Exit code | 輸出重點 |
| --- | --- | --- |
| `python -m unittest` | **0** | `Ran 72 tests in 2.564s` / `OK` |
| `python scripts/privacy_check.py --commits` | **1** | `privacy check FAILED: 2 finding(s) in 34 files, 4 commit messages, no local denylist`（兩筆都在 commit message 第 3 行：email） |
| `python monitor.py --demo --out <tmp>/demo.html` | **0** | `8 bots, 3 for you, 5 stuck, 3 fyi` |
| `python -m compileall -q botmonitor monitor.py scripts tests` | **0** | （無輸出） |
| `ruff check .`（ruff 0.12.0，repo 沒有設定，僅供參考） | **1** | `Found 14 errors.`：E741 ×4、F841 ×5、E731 ×4、F541 ×1 |

GitHub Actions（`gh run list`）：`main` 上 #1、#2 的 push run 都是 `failure`，失敗步驟就是 privacy check：

```
Ran 72 tests in 1.424s
OK
privacy check FAILED: 2 finding(s) in 34 files, 4 commit messages, no local denylist
##[error]Process completed with exit code 1.
```

### 1.4 已知缺口與技術債

| # | 問題 | 證據 |
| --- | --- | --- |
| D1 | **CI 紅燈，原因有兩個**：(a) squash merge 在 commit message 加了 `Co-authored-by: <GitHub noreply email>`，email 規則一律擋；(b) **每個 PR 的 `pull_request` run** 都會掃到 GitHub 自動產生的 merge commit，它的訊息是 `Merge <40 位 sha> into <40 位 sha>`，被 hex id 規則擋下。所以 PR #1 的 push run 綠、pull_request run 紅；本 PR 的 run 也是 4 筆 finding（2 筆 email、2 筆 hex id） | `scripts/privacy_check.py:24`（email）、`:31`（hex id）；commit `fec6173`、`a6f494c` 第 3 行；本 PR 的 Actions run 50642755871 |
| D2 | 語言在產生頁面時就固定，頁面上不能切換 | `render.py:590`（`t = strings(model["language"])`）、`monitor.py:37-38` |
| D3 | 字串外還有一處依語言寫死的分支（頓號 vs 逗號） | `render.py:216` |
| D4 | Item 上的 PR / URL 連結完全沒讀；只看 `dispatch` 和 `automation` 兩種 link | `analyze.py:229`、`analyze.py:275`、`rules.py:203`；`orca bot item --help` 有 `link  Link workers, PRs, URLs or files to an item` |
| D5 | 頁面沒有任何「去處理」的入口，只有標籤和說明 | `render.py:154-182`（headline 只有文字與錨點連結） |
| D6 | `--serve` 模式下設定檔讀取失敗會被靜默吞掉 | `monitor.py:55-58`（`except Exception: cfg = copy.deepcopy(DEFAULTS)`） |
| D7 | `subprocess.TimeoutExpired`（180 秒）沒有被靜態模式的錯誤處理接住，會直接 traceback | `source.py:43` 的 `timeout=180`；`monitor.py:87` 只接 `OrcaError, FileNotFoundError` |
| D8 | 未文件化的設定 key `other_bots` | `analyze.py:129`；`config.py` 的 `DEFAULTS` 與 README 都沒有 |
| D9 | 每個 open Planned / In progress item 都要一次 `bot item show`（N+1），靠快取緩解 | `source.py:154-198` |
| D10 | 小型 lint 債（未用變數等），不影響行為 | 見 §1.3 ruff 輸出 |

D5 到 D8 會在新資訊架構裡順手處理或明確列為不做；D1 是 PR-0。

### 1.5 為什麼 D1 不能「順手修」

privacy check 是 CI gate，也就是 judge。依 cowork skill 的 Anti-Tamper Guard，功能 PR 不得放寬 gate；放寬必須是獨立的 `ci:` PR，附上「放寬的那條仍會擋真 email」的 negative test，並經 owner 核准。歷史 commit 不能改寫（會改 `main` 歷史），所以只能調整規則。

---

## 2. 現在的 dashboard 為什麼難讀

截圖來自隔離執行：`python monitor.py --serve --demo --port 9461 --no-browser`，`HOME`、`USERPROFILE`、`APPDATA`、`LOCALAPPDATA` 都指到空的暫存目錄，`ORCA_CLI_COMMAND` 指到不存在的路徑（真的呼叫 Orca 就會失敗）。結束後只 kill 自己啟動的 PID，暫存目錄仍是空的。截圖工具：headless Chromium（Playwright），desktop 1366×768、mobile 390×844。

| | Report | Office | Timeline |
| --- | --- | --- | --- |
| Desktop | ![](img/current-report-desktop.png) | ![](img/current-office-desktop.png) | ![](img/current-timeline-desktop.png) |
| Mobile | ![](img/current-report-mobile.png) | ![](img/current-office-mobile.png) | ![](img/current-timeline-mobile.png) |

具體問題（用 UX reviewer 的「5 秒規則」與「System-Guesses-Next」檢查）：

1. **5 秒內看不出要按什麼**。頁首寫「For you: 3」，下面列了 3 個標籤，但沒有任何按鈕或連結可以「回答」「催一下」。使用者知道有事，卻不知道下一步（D5）。→ Sev-3。
2. **同一份清單出現兩次**。頁首的 For you 清單（`render.py:154-182`）和 Report 第一區塊的 For you 表格（`render.py:202`）內容相同；desktop 第一屏有一半在重複。
3. **要背的概念太多**：11 種訊號（`analyze.py:27-39`）、6 種「卡在誰」（`analyze.py:43`）、7 種 Office 姿勢（`analyze.py:45`，README 需要一張對照表才看得懂）、Timeline 圖例 9 種形狀。合計 **33 種**。
4. **Report 有 7 個區塊**（`render.py:363-377`）：For you、Really stuck、Who is it waiting on、Trend、Each bot、FYI only、說明。其中 FYI 的定義就是「不用處理」，Trend 和「卡在誰」堆疊長條對「現在要做什麼」沒有幫助。
5. **術語**：「helper」「Really stuck」「FYI only」「Waiting on each other」「You decided, bot has not moved」要讀過說明才懂；說明區塊每段 60 字以上（`i18n.py:125-130`）。
6. **「Really stuck: 5」只給數字**，要往下捲才看得到是哪 5 件。
7. **Office 第一屏看不到要你處理的桌子**：desktop 截圖裡 3 張紅框桌子有 2 張在 fold 以下；姿勢要對照表才能解讀。
8. **Timeline 在 mobile 先要讀 9 行圖例**，資料才出現。
9. **語言不能在頁面上切換**（D2）。

量測（scratch 腳本計算第一屏可見文字量；CJK 每 2 字算 1 詞）：

| 頁面 | Desktop 第一屏 | Mobile 第一屏 | 第一屏有沒有「下一步」按鈕 |
| --- | --- | --- | --- |
| 現在（Report，en） | 251 | 171 | **沒有** |
| 現在（Report，zh-TW） | 270 | 181 | **沒有** |
| 選項 A（en / zh-TW） | 252 / 237 | 127 / 130 | 有（第一張卡片） |
| 選項 B（en） | 296 | 102 | 有 |
| 選項 C（en） | 216 | 128 | 有 |

老實說：「第一屏字數」對 desktop 的鑑別力很弱（A 的 desktop 數字包含整頁 footer）。真正的差別在「第一屏有沒有答案句＋按鈕」和「要背幾種概念」。§9 的 RSI 指標因此不用字數當主指標。

---

## 3. 第一原理：開發者打開 monitor 時真正的問題

### 3.1 問題排序（依「有用程度」）

| 順位 | 開發者的問題 | 需要的動作 | Orca 資料來源 |
| --- | --- | --- | --- |
| **1** | **現在有沒有事要我做？做哪件？** | 回答 / 催 / 解開 | `status == needs_you` 與 `question.text/gist`（`analyze.py:288-291`）；owner 決定後沒進度，來自 `bot item show` 事件（`source.py:170`、`rules.py:140-165`）；bot 互等（`analyze.py:409-440`） |
| 2 | 有沒有東西壞掉或卡住？（可以晚點看） | 打開看 | run `status`（`source.py:107-113`、`analyze.py:87-100`、`341-367`）；dispatch link `state` 與 `lastActivityAt`（`analyze.py:272-328`） |
| 3 | 今天完成了什麼？（安心感） | 無 | `status == done` 與 `closedAt`（`analyze.py:333-339`） |
| 4 | 每個 bot 在做什麼？ | 需要時才展開 | live dispatch link（`analyze.py:229`）、`wait.text` |
| 5 | 歷史與趨勢 | 很少 | `createdAt`、`closedAt`（`analyze.py:485-510`） |

demo snapshot 實際有的 item 欄位（實際讀檔輸出）：
`['closedAt', 'createdAt', 'lastActivityAt', 'links', 'number', 'question', 'status', 'title', 'uid', 'updatedAt', 'wait']`；
link 欄位：`['kind', 'settledAt', 'startedAt', 'state', 'title']`；run 欄位：`['automationId', 'error', 'id', 'scheduledFor', 'startedAt', 'status']`。

### 3.2 現在沒用到、但對第 1 題很有價值的資料

- **Item 上的 PR / URL link**（D4）：「催一下」或「解開」最常見的下一步是打開那個 PR。**未驗證**：真實 JSON 裡 PR / URL link 的 `kind` 名稱是什麼，PR-2 開工前要先用 fixture 確認（只讀，不碰真實設定）。
- **Orca item 的深層連結**：**未驗證** Orca 是否有可從瀏覽器開啟的 item URL。沒有的話，按鈕改成「複製指令」，例如 `orca bot item show 127`。這是 §10 的待決事項。

### 3.3 要刪掉或藏起來的東西

| 現有 | 處理 | 原因 |
| --- | --- | --- |
| 頁首清單 + Report「For you」表格（兩份） | **合併成一份**行動清單 | 重複 |
| 「Who is it waiting on」堆疊長條與等待時長分桶（`render.py:231-272`） | **刪除** | 不回答第 1 題；每張卡片改用一句「為什麼」 |
| Trend 14 天（`render.py:274-321`） | **刪除**（預設畫面） | 第 5 順位；需要時另開歷史頁 |
| FYI only（`render.py:346-351`） | **刪除** | 定義上就是不用處理 |
| 整段說明（`render.py:353-361`、`i18n.py:125-130`） | **移到 README** | 每張卡片自帶一行原因 |
| Each bot 表格（`render.py:323-344`） | **收合**成「團隊」 | 第 4 順位 |
| Office 分頁（`render.py:412-446`） | **從預設下架**，好玩的部分改由吉祥物與用詞承擔 | 7 種姿勢需要對照表；狀態靠姿勢編碼違反 5 秒規則 |
| Timeline 分頁（`render.py:544-558`） | **從預設下架**，保留成「歷史」連結 | 第 5 順位；9 種圖例 |
| 11 種訊號名稱 | 收斂成 **3 個動詞**（回答 / 催一下 / 解開）+ **4 種「要留意」** | 使用者只需要知道「我要做什麼」 |

**不刪的**：`rules.py` 的判斷邏輯和 `analyze.py` 的訊號計算都保留，它們是正確性的核心，也有 40 個測試（`tests/test_signals.py`）。重做的是**呈現與資訊架構**，不是規則。

---

## 4. 三個選項（視覺方向 + 資訊架構）

三個 prototype 都在 `docs/design/prototype/`，純靜態 HTML，直接用瀏覽器打開即可（`file://` 也可以）。共用 `shared.js`：同一份虛構資料（與 `demo/` 相同的 bot 名稱）、同一份 zh-TW / EN 字串表、語言切換按鈕。按鈕在 prototype 裡只會跳出提示「這裡會在 Orca 打開…」。

網址加 `?lang=zh-TW`、`?lang=en`，或 `?lang=pseudo`（加長約 40% 並加上括號的假語系，用來抓寫死的字串和撐破的版面）。

### 選項 A：收件匣（Inbox）—「今天要我做什麼」

`prototype/a-inbox.html`

| | zh-TW | EN |
| --- | --- | --- |
| Desktop | ![](img/a-inbox-zh-desktop.png) | ![](img/a-inbox-en-desktop.png) |
| Mobile | ![](img/a-inbox-zh-mobile.png) | ![](img/a-inbox-en-mobile.png) |

Pseudo-locale（長字串壓力測試）：![](img/a-inbox-pseudo-mobile.png)

- **資訊架構**：一句大字答案（「有 3 件事要你處理」/「沒有要你處理的事」）→ 依等待時間排序的行動卡片，每張一個動詞按鈕＋一行原因 → 收合的「要留意（5）」「今天完成（5）」「團隊」。
- **5 秒規則**：答案在第一行；desktop 和 mobile 的第一屏都看得到第一張卡片和它的按鈕。
- **System-Guesses-Next**：第一張卡片加框，副標寫「從最上面開始」。
- **好玩**：招手的手勢做 2 次微動畫（`prefers-reduced-motion` 時停止）；沒事時的文案「安心寫 code 吧」。
- **取捨**：最清楚，但「團隊全貌」要多點一下；個性比較少。
- **風險**：低。只換呈現層，view model 幾乎不用改。
- **大小**：中（render 層重寫約 300–400 行，刪除約 400 行）。

### 選項 B：團隊看板（Team board）—「每個 bot 現在怎樣」

`prototype/b-board.html`

| | zh-TW | EN |
| --- | --- | --- |
| Desktop | ![](img/b-board-zh-desktop.png) | ![](img/b-board-en-desktop.png) |
| Mobile | ![](img/b-board-zh-mobile.png) | ![](img/b-board-en-mobile.png) |

- **資訊架構**：4 個計數按鈕（要你處理 / 留意 / 做事中 / 有空，可點來篩選）→ 每個 bot 一張卡片，依緊急度排序，卡片內列出該 bot 的事項與按鈕。
- **好玩**：每個 bot 一張小臉，表情就是狀態（同時有文字標籤，不只靠表情）。
- **取捨**：一眼看到團隊全貌，適合 bot 多的情況。但**「3 要你處理」數的是 bot，不是事情**，和使用者真正的問題（幾件事）不一致；事項分散在各卡片，mobile 第一屏只看得到一件。
- **風險**：中。5 秒規則有疑慮（數字的單位會讓人搞混）。
- **大小**：中。

### 選項 C：船員簡報（Crew briefing）—「吉祥物跟你報告」

`prototype/c-briefing.html`

| | zh-TW | EN |
| --- | --- | --- |
| Desktop | ![](img/c-briefing-zh-desktop.png) | ![](img/c-briefing-en-desktop.png) |
| Mobile | ![](img/c-briefing-zh-mobile.png) | ![](img/c-briefing-en-mobile.png) |

- **資訊架構**：吉祥物（小虎鯨）＋依時段的問候與一句總結 → 對話泡泡式的動態：要你處理 / 要留意（預設只顯示 2 件）/ 今日戰果 → 右側「團隊脈動」（mobile 移到下方）。
- **好玩**：最有個性。吉祥物有事時招手、沒事時噴水；尾巴微動畫（reduced-motion 時停止）。
- **取捨**：最有溫度，但文字量最大；泡泡在中文窄螢幕會斷成多行（mobile 截圖可見）；問候語每天看會膩。
- **風險**：中。可愛容易蓋過清楚，需要嚴格控制文案長度。
- **大小**：中偏大（插圖與動畫要做 light / dark 兩套）。

### 比較

| | A 收件匣 | B 團隊看板 | C 船員簡報 |
| --- | --- | --- | --- |
| 5 秒內回答「要我做什麼」 | **最好** | 普通（數字單位是 bot） | 好 |
| 看到團隊全貌 | 要多點一下 | **最好** | 好（側欄） |
| 好玩 | 少 | 中 | **最多** |
| 長字串 / 中英切換的耐受度 | **最好**（單欄、按鈕自動換行） | 好 | 普通（泡泡） |
| 實作風險 | **低** | 中 | 中 |

---

## 5. 建議：A 當骨幹，加上 C 的個性

**建議採用選項 A 的資訊架構**，再把 C 的兩樣東西放進 A 的答案區塊：

1. 小型吉祥物（有事招手、沒事噴水）放在答案句左邊，取代現在的 ✋。
2. 口語化的狀態文案（「沒有要你處理的事，安心寫 code 吧」），但**卡片內的文字保持中性、精確**。

B 的「每個 bot 一張臉」放進收合的「團隊」區塊。

**好玩的界線**：個性只出現在 (1) 答案區塊的吉祥物和問候、(2) 空狀態文案、(3) 只播 1–2 次的微動畫。狀態一律有文字；顏色和表情都不是唯一線索；`prefers-reduced-motion` 時所有動畫停止。

**為什麼不是 B**：使用者的問題單位是「事情」，B 的主數字單位是「bot」。**為什麼不是單純 C**：每天看的工具，文字量和重複的問候語會變成噪音。

---

## 6. 新資訊架構（建議版）

```
┌ 頁首：團隊名 · 「12 秒前更新」 · [English / 中文] 切換
├ 答案區塊（唯一的大字）
│   有事：🐋招手  「有 N 件事要你處理」  副標：最久等了多久、另有幾件要留意、今天完成幾件
│   沒事：🐋噴水  「沒有要你處理的事」  副標：同上
├ 行動卡片（依等待時間由久到新，第一張加框）
│   [種類 · 多久前]  標題 · bot（→ 對方 bot）       [動詞按鈕 →]
│   一行原因
├ ▸ 要留意（N）     壞掉的排程、沒回報的分身、沒人在做、擱太久
├ ▸ 今天完成（N）
├ ▸ 團隊           每個 bot 一行：狀態文字 + 正在做什麼
└ 頁尾：「怎麼判斷的？每張卡片一行說明，完整規則見 README」 · 歷史（Timeline）連結
```

- 動詞按鈕的目標依序：item 上的 PR / URL link（§3.2，待驗證）→ Orca item 深層連結（待驗證）→ 複製 `orca bot item show <n>` 指令。
- `--redact` 照舊生效：卡片標題換成 `工作 #n`，原因句只保留結構化部分（例如「已等 4 天」），不顯示 wait note。

---

## 7. i18n 設計

### 7.1 現況

- 好的部分：`i18n.py` 已經是 key 制，en 與 zh-TW 各 207 個 key、完全對齊（實際用 Python 比對：`missing in zh []`、`missing in en []`）；`test_demo_output.py:89` 會逐一檢查字串表。
- 缺的部分：語言在 render 時固定（D2）；`render.py:216` 有寫死的分支（D3）；沒有 pseudo-locale；沒有「key 沒被用到」的檢查。

### 7.2 提案

1. **字串只有一個來源**：繼續用 `i18n.py`；所有可見文字（包括 `app.js` 要用的，現在透過 `data-*` 傳，`render.py:561-571`）都從這裡出。分隔符號這類語言差異也變成 key（`list_sep`: `", "` / `"、"`），刪掉 `render.py:216` 的分支。
2. **複數 / 數量**：英文需要 `1 thing` / `2 things`，中文不需要。key 允許 `{"one": ..., "other": ...}` 兩種形式，由 `t(key, n=...)` 選；中文只填 `other`。
3. **預設語言**：`?lang=` > 頁面上次選擇（`localStorage`）> config `language` > 瀏覽器語言（`zh*` → `zh-TW`，其他 → `en`）。理由：owner 明確選過的要優先；第一次打開跟著瀏覽器。
4. **切換方式**：
   - 現在的 view model 幾乎是語言中立的（訊號是代碼和數字），只有 `Redactor` 用到字串（`analyze.py:48-80`）。把 `item_ref` 這類格式化移到 render，就能「**一次讀 Orca、兩種語言 render**」。
   - `--serve` 模式：`PageCache` 改成快取 snapshot / model，而不是 HTML；`/?lang=en` 依語言 render（render 很便宜，Orca 讀取次數不變）。
   - 靜態檔模式：同時輸出 `index.html`（預設語言）與另一語言的檔案，切換按鈕是相對連結。不把兩種語言塞進同一頁，因為現在一頁約 200 KB（實測 en 202,963 bytes、zh-TW 209,179 bytes），塞兩份會加倍。
   - 切換按鈕**用另一個語言標示**（中文頁顯示「English」、英文頁顯示「中文」），看不懂目前語言的人也找得到。
5. **版面耐受長短字串**：按鈕 `white-space: nowrap` 但容器可換行；標題 `overflow-wrap: anywhere`；大標 `text-wrap: balance`；不用固定寬度。英文通常比中文長 1.5–2 倍，所以用 **pseudo-locale（英文加長約 40% 加括號）** 當壓力測試：沒被括號包住的字就是寫死的字串（prototype 已示範：`?lang=pseudo`）。
6. **字型**：`system-ui, "Segoe UI", "Noto Sans TC", "Microsoft JhengHei", sans-serif`，不載外部字型（維持離線原則）。

### 7.3 i18n 的驗收檢查（可自動化）

- en 與 zh-TW 的 key 集合相同；沒有被 render 用到的 key 為 0。
- 用 pseudo-locale render demo，HTML 的可見文字中，不在字串表也不在資料裡的英文詞為 0。
- pseudo-locale 在 390×844 下 `document.documentElement.scrollWidth <= 390`（prototype 實測：A / B / C 在 en、zh-TW、pseudo 都沒有水平溢出）。

---

## 8. PR 拆分計畫

每個 PR 都要 CI 全綠；功能 PR 不得修改 `tests/` 裡既有的斷言、`.github/workflows/`、`scripts/privacy_check.py`（Anti-Tamper）。

### PR-0　`ci:` privacy check 不再誤擋 GitHub 自動產生的內容（**需要 owner 核准，因為是改 judge**）

- **範圍**：(a) 只放行 commit message 中 `Co-authored-by:` / `Signed-off-by:` trailer 裡、網域是 `users.noreply.github.com` 的 email；(b) 處理 `pull_request` run 的合成 merge commit。(b) 有兩種做法，建議第一種：讓 `actions/checkout` 檢出 PR 的 head sha（`ref: ${{ github.event.pull_request.head.sha }}`），就不會掃到合成 merge commit；另一種是在掃描時跳過訊息完全符合 `Merge <40 位 hex> into <40 位 hex>` 的 commit。檔案內容的規則完全不變。
- **驗收**：`python scripts/privacy_check.py --commits` 在目前的 `main` exit 0；`main` 的 push run 與 PR 的 pull_request run 都轉綠。
- **Negative test**：
  - commit message 正文（非 trailer）出現 noreply email → 仍然擋。
  - trailer 裡是一般 email（非 noreply 網域）→ 仍然擋。
  - **tracked 檔案**裡出現 noreply email → 仍然擋。
  - 一般 commit message 裡出現 40 位 hex（不是合成 merge 的格式）→ 仍然擋。
- **大小**：小（約 20–30 行 + 4 個測試）。

### PR-1　i18n 地基（畫面完全不變）

- **範圍**：語言中立的 model（字串格式化從 `analyze.py` 移到 render）；`t()` 支援數量形式；`list_sep` 取代 `render.py:216`；pseudo-locale；`--serve` 依 `?lang=` render 並快取 model；靜態模式輸出兩個語言檔；頁面上的語言切換按鈕。
- **驗收**：
  - 舊畫面在 en / zh-TW 的 HTML 除了新增的語言切換按鈕外，和 PR 前**完全相同**（差異測試：同一份 demo snapshot、同一個語言，新舊輸出 diff）。
  - `--serve` 下切換語言，`PageCache.reads`（`serve.py:42`）不增加。
  - §7.3 的三項檢查都進測試。
- **Negative test**：未知的 `?lang=xx` 回落預設語言而不是 500；字串表缺 key 時測試失敗（不是靜默回落）；`--redact` 在兩種語言下都不洩漏標題（沿用 `tests/test_redact.py` 的做法，新增 en 切換到 zh-TW 的情境）。
- **大小**：中。

### PR-2　新資訊架構（選項 A）

- **範圍**：新的 Report 取代舊的三個分頁：答案區塊、行動卡片、要留意、今天完成、團隊；刪除 §3.3 列出的區塊；Timeline 改成頁尾的「歷史」連結（暫時保留舊 render）；動詞按鈕先做「複製指令」，PR / URL link 若 fixture 驗證可行就一起做。
- **驗收**：
  - 在 1366×768 和 390×844，答案句與第一張行動卡片的按鈕都在第一屏內（headless 量測進測試）。
  - 沒事時顯示「沒有要你處理的事」，不顯示空清單。
  - 既有 40 個訊號測試（`tests/test_signals.py`）不改一行仍然通過，證明規則沒有變。
  - UX reviewer（Gate B）給 `CONVINCED`。
- **Negative test**：0 件要處理、0 個 bot、Orca 讀取失敗（沿用 `--serve` 保留上一份資料的行為，`serve.py:57-66`）、標題超長（200 字元）、全部 bot 暫停；`--redact` 下卡片不出現 wait note。
- **大小**：中偏大。

### PR-3　好玩層 + 舊視圖下架

- **範圍**：吉祥物（inline SVG，light / dark 兩套）、空狀態文案、只播 1–2 次的微動畫；「團隊」區塊的小臉；Office 分頁移除（或依 §10 的決定保留為彩蛋）。
- **驗收**：`prefers-reduced-motion` 時沒有任何動畫；所有狀態都有文字；頁面大小不超過 PR-2 的 110%。
- **Negative test**：dark mode 對比度（文字 ≥ 4.5:1）；吉祥物圖檔不連外部資源（沿用 `test_demo_output.py` 的「不載外部資源」檢查）。
- **大小**：小到中。

順序：PR-0 → PR-1 → PR-2 → PR-3。PR-1 和 PR-2 可以平行開發，但 PR-2 要 rebase 在 PR-1 上，字串才會走新的 `t()`。

---

## 9. 輕量 RSI 迴圈

`controlled-rsi-architecture.md` 的完整 Red / Blue 架構適用於「有隱藏答案、會被重複刷分」的情境。這個專案沒有隱藏答案，問題也不是生成出來的，**所以不建完整 Red / Blue**，只取三樣：不可修改的 judge、被拒絕變更的紀錄、輕量的定期自我檢查。

### 9.1 自我量測訊號（便宜、可自動化）

一支 `scripts/ux_budget.py`（屬於 judge，見 9.3），對 demo snapshot 和幾個邊界 fixture render 後，用 headless 瀏覽器量：

| 指標 | 門檻（初始值，之後只能由 owner 調整） |
| --- | --- |
| 答案句在 1366×768 / 390×844 第一屏內 | 必須 |
| 第一張行動卡片的按鈕在第一屏內 | 必須 |
| 預設畫面要背的概念數（不同狀態標籤 + 圖例項目） | ≤ 8（現在是 33） |
| 三種語系（en / zh-TW / pseudo）在 390 寬的水平溢出 | 0 |
| 缺 key / 未用 key / 寫死字串 | 0 |
| `--serve` 下切換語言的額外 Orca 讀取 | 0 |

### 9.2 迴圈

1. 每個 PR 合併後，作者寫 **10 行以內**的自我檢討：哪個指標動了、有沒有變差、下一個最值得做的一件事。
2. **被拒絕的變更記錄**在 `docs/rsi/ledger.md`（變更、被拒原因、日期）。提出下一個變更前要先讀它，避免重提同樣的想法。
3. **每週一次輕巡檢**（沿用 README 的 Orca automation precheck 方式：precheck 跑 `ux_budget.py` 和 `python -m unittest`，全部通過就 `exit 1` 讓 Orca 跳過，不叫醒 agent、不花 token）。只有指標退步時才開工作。
4. **停損**：同一個指標連續 2 個 PR 沒進步，就停下來回到設計討論，不再微調。

### 9.3 Judge 對改進方完全唯讀

以下屬於 judge。改進方（實作 worker）**不能修改**，要改只能開獨立 PR、經 owner 核准：

- `tests/` 裡既有的測試斷言、`demo/snapshot.json` 和邊界 fixture
- `.github/workflows/ci.yml`
- `scripts/privacy_check.py`、`scripts/ux_budget.py` 和它的門檻
- 本文件 §9.1 的門檻表與 UX reviewer 的 rubric

在 CI 加一個機械式的路徑檢查：PR 標題不是 `ci:` / `test:` 開頭卻改到上述路徑就失敗。**這個路徑檢查本身也屬於 judge**，在 PR-0 的同一類 owner 核准流程下加入。

---

## 10. 需要 owner 決定的事

1. **核准建議的方向**（A + C 的個性），還是要選 B 或 C？
2. **Office 分頁**：完全移除，還是保留成彩蛋（例如 `?view=office`，不出現在導覽列）？它是現在最「好玩」的部分，但違反 5 秒規則。
3. **預設語言**：照 §7.2 跟著瀏覽器（建議），還是固定 zh-TW？
4. **PR-0 放寬 privacy check**：核准只放行 trailer 裡的 GitHub noreply email？
5. 動詞按鈕在沒有 Orca 深層連結時，「複製指令」可以接受嗎？

---

## 11. Project binding（cowork skill `templates/project-binding.md`）

```markdown
## Co-Work Project Binding (architect-claude-cowork)

- **Project Name**: `orca-bot-monitor`
- **Local Repo Path**: `D:/Code/orca-bot-monitor`
- **GitHub / GitLab Repo**: `EndeavorYen/orca-bot-monitor`
- **Orca Repo Selector**: `orca-bot-monitor`
- **Coordinator Role**: Architect + Project Leader
- **Worker Pool (Claude Code)**: 依 skill 預設（Opus medium 設計 / Sonnet high 實作與 review）
- **Build & Test Commands**:
  - Typecheck: 無（純 Python 標準函式庫；可選 `python -m compileall -q botmonitor monitor.py scripts tests`）
  - Test: `python -m unittest`
  - Build: 無；CI 另跑 `python scripts/privacy_check.py --commits` 與 `python monitor.py --demo --out out/demo.html`
- **Local App Start Command (for UX QA)**:
  HOME=<tmp> USERPROFILE=<tmp> APPDATA=<tmp> LOCALAPPDATA=<tmp> ORCA_CLI_COMMAND=<tmp>/no-such-orca
  python monitor.py --serve --demo --port <9400-9899> --no-browser
- **Real User Config File to Protect**: repo 根目錄的 `config.local.json`（若存在）、`out/.event-cache.json`，以及 Orca 自己的設定與資料目錄。demo 模式不讀 `config.local.json`（`monitor.py:29-31`）、不呼叫 Orca CLI。
- **Mock / Trial Mode**: `--demo`（讀 `demo/snapshot.json`，不碰 Orca）；`--fixture <path>`（隱藏參數，`monitor.py:70`）可指定其他假資料。沒有付費 API。
- **UX Surface**: `web-desktop+mobile`（1366×768 與 390×844，light / dark）
- **Primary Language for Owner Reports**: Traditional Chinese
- **Adaptation & Overrides**:
  - 本專案的 judge 範圍見 docs/design/next-phase.md §9.3。
  - 改 judge 的 PR 必須以 `ci:` 或 `test:` 開頭，並經 owner 核准。
```

---

## 附錄：本文件的證據怎麼產生的

- 截圖：Playwright headless Chromium，對隔離的 `--serve --demo`（port 9461）與 `file://` 的 prototype 拍攝；scratch 腳本放在 repo 外，沒有 commit。
- 「第一屏字數」與水平溢出：同一個 scratch 腳本在頁面上計算（`document.documentElement.scrollWidth`）。
- 隔離證明：暫存 `HOME` / `APPDATA` / `LOCALAPPDATA` 在執行後仍是空目錄；`git status` 只出現 `docs/design/`（沒有產生 `out/` 或事件快取）；只 kill 自己啟動的 PID（13164），之後 port 9461 已關閉。
