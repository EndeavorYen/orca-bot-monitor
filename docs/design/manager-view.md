# 「老闆 / HR 視角」：錢花到哪、換到什麼、誰在浪費

> 狀態：**owner 已核准選項 B 與 §7 全部建議預設（2026-12-21）**，並依 architect 的修正更新 §3.2、§3.5、§3.7、§7（D5、D6、D7）。本 PR 只有文件、靜態 prototype 與截圖，沒有任何 production 程式碼。
> 依循 cowork skill 的 Stage 1（Design First）。接續 [`next-phase.md`](next-phase.md)，特別是 §3.4（Orca 給得出什麼）與 §3.5（先例）。
> 所有「已驗證」的說法都是 2026-12-21 在本機用**唯讀**指令實際跑出來的；只記欄位名稱、資料形狀與筆數，**沒有把任何 transcript、prompt、標題、名稱或路徑放進 repo**。

## 0. 一頁摘要

- **Owner 的問題**：把這個專案當成老闆／HR／專案經理來看。bot 燒 token（薪水），換到什麼產出？指派的工作做到哪、和指派的差多少？誰在浪費、誰在裝忙、誰是多餘的？
- **最大的修正**：`next-phase.md` §3.4.1 說「Orca 給不出 token / 花費」。這句**只對 `orca` CLI 成立**。本機實測發現三條路（§2）：
  1. **Orca plugin host API `agent.listSessions`**（host API 1.9）每個 session 有 `totalTokens`：**官方介面，但只有一個總數**，無法分 input / output / cache，所以不能準確換算成錢。
  2. **Agent 自己的本機紀錄**：Claude Code 的 session JSONL 每則 assistant 訊息有 `message.usage`（input / output / cache read / cache write 分開）與 `timestamp`；Codex 的 session JSONL 有 `token_count` 事件。ccusage 就是讀這些。
  3. **Orca 內部資料庫**（`orchestration.db`、`bot-work.sqlite`、`agent-session-domain.db`、`orca-claude-usage.json`）能把 **bot → dispatch → Orca session → agent session → token** 串起來。本機 1,289 個 dispatch 中 **1,010 個（78%）**能串到有 token 的 Claude session。但這些是**未公開的內部格式**，隨 Orca 版本會變。
- **歸屬（attribution）是關鍵**：一個 worker session 常常接好幾個 dispatch（本機 272 個 session 被重用，最多 17 次），所以**不能用「整個 session 的總數」**，要用每則訊息的 `timestamp` 落在哪個 dispatch 的 `dispatchedAt`～`completedAt` 之間來切。切不到的 token 列成「無法歸屬」，**不平均攤給任何 bot**。
- **指標**（§3）：花費、交付（分 4 級，活動量永遠不算產出）、完成 vs 指派、浪費、「很忙、沒進度」（取代「裝忙」這個字）、多餘／重疊。每個標籤都附**需要的證據**與**必須排除的誤報**；畫面只列證據，不給分數，不用 LLM 或關鍵字比對。
- **建議**（§5）：**選項 B「週報」**當主體（獨立頁，不動收件匣的 5 秒答案），把選項 A 的 bot 帳本放在週報底部，選項 C 的「bot 面板加一段花費與產出」放到後面的 PR。
- **PR 拆分**（§6）：M-0 用去識別化 fixture 鎖定資料形狀 → M-1 用量讀取與歸屬（只有資料）→ M-2 指標與標籤（只有 model）→ M-3 週報頁 → M-4 bot 面板與 plugin。
- **已決定**（§7，2026-12-21）：owner 接受全部建議預設，主體採選項 B。L3「已 merge」改用 Orca 自己記錄的 PR 狀態（不呼叫 `gh`）；Orca 內部資料庫只當唯讀、需手動開啟、在畫面上標「實驗性」的備援。

---

## 1. 把 owner 的問題拆成可回答的問題

| # | Owner 的話 | 拆成可量測的問題 | 需要的資料 |
| --- | --- | --- | --- |
| Q1 | 錢花到哪裡 | 每個 bot（和每件工作）這段期間花了多少 token、約多少錢？ | token 用量 + 歸屬到 bot / item |
| Q2 | 換到什麼產出 | 這段期間交付了什麼？（PR、merge、有可查證連結的完成工作） | item 狀態、PR link、PR 狀態 |
| Q3 | 指派的做到哪、差多少 | 每件指派的工作現在在哪一步？離「完成的定義」還差什麼？ | item `done_means`、狀態事件、link |
| Q4 | 誰在浪費 | 哪些花費沒有換到任何東西？（取消、空轉、失敗） | Q1 × 結果 |
| Q5 | 誰在裝忙 | 誰的花費高、活動多，但工作的狀態沒前進、也沒留下可查的東西？ | Q1 × 狀態事件 × link × git |
| Q6 | 誰是多餘的 | 誰長期有花費卻沒交付？誰和別的 bot 在做同一件事？ | Q1、Q2 跨 30 天；跨 bot 的 PR / worktree 重疊 |

Q1 是其他題的分母，所以先處理資料可行性。

---

## 2. 資料可行性（先講能不能，再講怎麼算）

### 2.1 怎麼驗證的

- 全部是唯讀：JSON 用 Python 讀；SQLite 用 `file:<db>?mode=ro` 開；只印欄位名稱、型別、筆數與 join 成功率。字串值一律在印出前把英數字換成 `x`，只看形狀。
- 沒有呼叫任何付費 API；沒有用 `gh` 查 PR 狀態。
- scratch 腳本放在暫存目錄，沒有 commit。

### 2.2 可行性總表

狀態：**已驗證**（本機實際讀到欄位且 join 成功）／**部分**（欄位存在，但有缺口）／**未驗證**（只有文件或推論）／**不可能**（資料不存在）。

| 資料 | 在哪裡 | 能回答 | 狀態 | 證據（只有形狀與筆數） |
| --- | --- | --- | --- | --- |
| Claude Code 每則訊息的 token | `<claude profile>/projects/<project>/<session>.jsonl` | Q1 | **已驗證** | `type=assistant` 的列有 `message.usage`：`input_tokens`、`output_tokens`、`cache_read_input_tokens`、`cache_creation_input_tokens`、`cache_creation.*`、`service_tier`、`speed`；另有 `message.id`、`message.model`、`requestId`、`timestamp`、`sessionId`、`cwd`、`gitBranch`。**同一則訊息會分成多列**（抽樣：17 列只有 9 個不同的 `message.id`），必須去重 |
| dispatched worker 的 transcript 裡有 dispatch id | 同上，第一則 user 訊息（worker preamble） | Q1 歸屬 | **已驗證** | 含 `Your task ID is: task_…`、`--dispatch-id ctx_…`、`Your Orca session ID is: orca_session_id:…`。可當**備援**歸屬，但這是 prompt 文字，格式不保證 |
| Codex 每回合的 token | `<codex home>/sessions/**/*.jsonl` | Q1 | **已驗證**（形狀） | `event_msg` / `token_count` 的 `info.total_token_usage` 與 `info.last_token_usage`：`input_tokens`、`cached_input_tokens`、`cache_write_input_tokens`、`output_tokens`、`reasoning_output_tokens`、`total_tokens`。**未驗證**能否對到 Orca session |
| Orca plugin `agent.listSessions` | plugin host API 1.9（`orca plugin types` 產生的 `orca-host/index.d.ts`） | Q1（粗） | **部分** | 型別：`{ sessionId, agent, title, workspaceId, hostId, branch, createdAt, updatedAt, messageCount, totalTokens, running }`。說明寫明不含 Antigravity IDE 對話與 subagent transcript。**只有總數**，無法分 cache read（便宜很多）與 output（貴很多），換算成錢會嚴重失真。**未驗證**：`sessionId` 是 Orca session id 還是 agent 自己的 id（要在 plugin worker 裡實際呼叫才知道；本 PR 沒有載入 plugin） |
| Orca plugin `agents.list` | 同上 | 現在誰在跑 | **已驗證**（型別） | `{ terminalId, title, agent, state, stateStartedAt, sessionId?, task?: { title } }`，沒有 token |
| `orca` CLI | `orca --help`、`orca agent-context --json`（442 個指令） | — | **不可能**（token） | schema 裡 `token` 只出現在分頁參數；`agent list --json` 的欄位是 `agent, hostId, kind, lastAssistantMessage, orcaSessionId, paneKey, repo, state, title, updatedAt, workspace, worktreeId`；`orchestration worker-show --full` 有 `dispatchedAt`、`completedAt`、`worktreeId`、`launch.effective.model`，沒有用量 |
| Orca 自己彙整的 Claude 用量 | `<Orca 資料目錄>/orca-claude-usage.json`（內部） | Q1 | **部分** | `sessions[]`：`sessionId, firstTimestamp, lastTimestamp, model, lastCwd, lastGitBranch, primaryWorktreeId, primaryRepoId, turnCount, totalInputTokens, totalOutputTokens, totalCacheReadTokens, totalCacheWriteTokens, totalCacheWrite1hTokens, locationBreakdown[]`；`dailyAggregates[]` 依日 × model × project。本機 1,149 個 session、日彙整 889 列。**缺口**：只有 Claude；最後一次掃描是 7 天前（`scanState.lastScanCompletedAt`），不保證新鮮；是 session 總數，不能切 dispatch |
| bot → dispatch | `<Orca 資料目錄>/bot-work.sqlite` 表 `bot_work`（內部） | 歸屬 | **已驗證** | 欄位 `bot_id, task_id, dispatch_id, created_at, closed_at, close_reason`；722 列全部有 `dispatch_id`，其中 696 個能在 `dispatch_contexts` 找到 |
| dispatch → Orca session、時間窗 | `orchestration.db` 表 `dispatch_contexts`、`worker_dispatches`（內部） | 歸屬 | **已驗證** | `assignee_orca_session_id`（1,289 / 1,291 有值）、`dispatched_at`、`completed_at`、`worktree_id`；CLI `dispatch-show` / `worker-show` 也給得出時間與 worktree（**這部分有公開介面**） |
| Orca session → agent session | `agent-session-domain.db` 表 `agent_session_records`（內部） | 歸屬 | **已驗證** | `record_json.providerHandleChain[].handle = { provider, sessionId, leafUuid }`。Claude 的 938 個 Orca session 中 781 個能對到用量檔的 `sessionId` |
| 串起來：dispatch → token | 上面三者 join | Q1 | **已驗證** | 1,289 個有 session 的 dispatch：1,165 個能找到 Claude session、**1,010 個（78%）有 token**。其餘是 Antigravity / pi / Grok 等沒有本機用量紀錄的 agent，或用量檔沒掃到 |
| 依 worktree 歸屬（另一條路） | `worker_dispatches.worktree_id` × 用量檔 `primaryWorktreeId` / `locationBreakdown[].worktreeId` | Q1 | **部分** | 兩邊格式相同；671 個 dispatch worktree 中 548 個對得到。但一個 worktree 最多被 36 個 dispatch 用過，**只能當交叉檢查**，不能單獨用 |
| 同一 session 接多個 dispatch | 同上 | 歸屬風險 | **已驗證** | 272 個 Orca session 被 >1 個 dispatch 使用，最多 17 次 → 必須用訊息 `timestamp` 切時間窗 |
| bot 自己的對話（不是 worker）的花費 | `orchestration.db` 的 `bot_conversation_acts_for.session_id` 等 | Q1 | **未驗證** | 有 session id 欄位，但沒確認它能對到哪個 agent session、用哪個帳號跑 |
| item 狀態、done-means、取消 | `orca bot item list --json`（公開）；`bot-items.sqlite` 的 `items`（內部） | Q2、Q3 | **已驗證**（內部欄位）／**部分**（CLI JSON 是否帶 `done_means` 仍待 fixture 確認，同 next-phase §3.4.2） | `items` 有 `done_means`（670 件中 666 件有值）、`close_note`、`status`（`done` 632、`canceled` 26、`working` 10…）、`closed_at` |
| PR link | `item_links.kind = pr`（內部）；`orca bot item link` 文件（公開） | Q2 | **已驗證** | link `kind` 有 `dispatch` 790、`pr` 474、`url` 189、`automation` 21；394 件 item 有 PR link。（解答 next-phase §3.2 的「PR link 的 kind 名稱」：是 `pr`） |
| Orca 記錄的 PR 狀態 | `orca bot item list --json` 中 item link 的 `pr.state`（公開；PR-3 已合併的 `botmonitor/history.py:69-90` `item_prs()` 在讀） | Q2（L3） | **已驗證**（程式已合併） | `kind = pr` 的 link（以及帶 PR 的 dispatch link）上的 `pr.state`：`merged`、`closed`、`open`、`draft`。這是 **Orca 最後一次看到的狀態**，不是即時查詢；`history.py` 在 model 裡標 `pr_state_source: "orca_last_seen"`。不需要 `gh`、網路或登入 |
| Orca 看到的 PR 事件 | `agent-session-domain.db` 的 `pr_chat_actions`（`opened` / `pushed`）、`pr_check_events`（`success` / `failure`）（內部） | Q2 | **部分** | 只有開 PR、push 與 check 結果；merge 狀態改用上一列的 `pr.state` |
| Orca 統計 | `orca-stats.json`（內部） | — | **部分** | `totalAgentsSpawned`、`totalPRsCreated`、`totalAgentTimeMs`、`countedPRs[]`（PR URL）。全域累計，沒有 bot 維度 |
| 訂閱額度 | `orca-usage-readings.json`（內部） | Q1 的「錢」 | **未驗證**（語意） | `series` 以 `local|<provider>|<id>` 為 key，`windowMinutes` 是 300 或 10080（5 小時與 7 天視窗），點是 3 個整數。看起來是訂閱額度用量，**沒驗證**三個數字的意思 |
| git 產出 | dispatch 的 `worktree_id` 指到的 worktree：`git log --numstat` | Q5 的反證 | **已驗證**（可行） | 標準 git，唯讀。只用來回答「有沒有留下 commit」，**不當產出量** |
| 分身內部的迴圈 | transcript 的 tool call 序列 | Q5 | **可行但不做** | 要讀 transcript **內容**，違反 §7 D4 的隱私預設 |

### 2.3 歸屬的做法（建議）

```
bot ──bot_work──▶ dispatch(ctx_…) ──dispatch_contexts──▶ Orca session + [dispatchedAt, completedAt]
                                                     │
                     agent_session_records.providerHandleChain[].handle.sessionId
                                                     ▼
                     agent session JSONL：每則 assistant 訊息（依 message.id + requestId 去重）
                     timestamp ∈ [dispatchedAt, completedAt] → 算給這個 dispatch
                     其餘 → 「無法歸屬」（列出總額，不攤）
```

- **item 的花費** = 連到該 item 的 dispatch 花費總和（`item_links.kind = dispatch`）。本機 429 件 item 有 dispatch，最多一件 26 個。
- **bot 的花費** = 它的 dispatch 花費總和 +（若 D5 核准）bot 自己對話的花費。
- **覆蓋率**一定要顯示：「這段期間 94% 的 token 能對到 bot」。覆蓋率低於門檻（建議 80%）時，頁面最上方顯示警告，所有排名改成灰色。

**失敗模式**：同一則訊息多列（不去重會重算約 2 倍）；時鐘不同步（timestamp 是 UTC，Orca 的時間是 epoch ms，要統一）；`/clear` 會換 Claude session id（Orca 的 `providerHandleChain` 會多一節，要全部算）；subagent transcript 在另外的檔案（ccusage 也要另外處理）；沒有本機紀錄的 agent（Antigravity、pi、Grok）只能顯示「未知」。

### 2.4 「錢」的定義問題

本機有 5 小時與 7 天視窗的額度序列（未驗證語意），**owner 很可能是訂閱制**。訂閱制下多用一個 token 不會多付錢，「錢」其實是**額度**。所以：

- 主數字叫「**以 API 價格估算**」（API-equivalent），清楚標示不是帳單。Claude Code 官方文件也說它自己的 cost metric 是近似值，帳單要看 console（[monitoring-usage](https://code.claude.com/docs/en/monitoring-usage)：「Cost metrics are approximations」）。
- 次要數字（若 D1 選訂閱制）：佔週額度的百分比。

---

## 3. 指標定義（第一原理）

原則（沿用 next-phase §3.4.2、§3.4.3）：
1. 每個數字都要能點開看到算它的原始事件。
2. **不用 LLM、不用關鍵字比對**判斷「做得好不好」「像不像在做事」。
3. 指控性的標籤只是「值得看一下」，**列證據、不下結論**；每個標籤都有明確的排除條件，被排除時也要顯示「檢查過、不標記：原因」，讓「沒被標記」也能解釋。
4. **活動量（token、訊息數、dispatch 數、commit 數、行數）永遠不算產出。** 這是量測開發者最有名的坑（§4）。

### 3.1 花費（Cost）

- **公式**：`cost(msg) = Σ_type tokens(type) × price(model, type)`，type ∈ {input, output, cache_read, cache_write_5m, cache_write_1h}。bot / item / period 的花費是去重後訊息的加總。
- **價格表**：`config.local.json` 的 `prices`，每個 model 一列，附 `as_of` 日期；不知道的 model 顯示「未定價」並**不算進總額**（不是算 0）。本 PR 的 prototype 用虛構的「示範價格表」，不放任何真實價格。
- **資料**：§2.3。
- **失敗模式**：價格過期（頁面顯示 `as_of`，超過 90 天提示）；`totalTokens` 路線無法分 type（只能顯示 token 數，不能顯示錢）；`service_tier` / `speed`（例如 fast mode）可能有不同價格，價格表要能依這兩個欄位分列。

### 3.2 交付（Output）：分 4 級，頁面顯示每級各幾件

| 級 | 定義 | 資料 | 算不算「交付」 |
| --- | --- | --- | --- |
| L0 活動 | token、dispatch、commit、行數 | §2.2 | **不算**，只當證據 |
| L1 說完成 | item `status = done`，但沒有 PR / URL / 檔案 link | item、`item_links` | **不算**交付，列在「說完成、但沒東西可查」 |
| L2 有東西可查 | item `done` 且有 `pr` / `url` / 檔案 link | 同上 | **算**（預設的「交付」） |
| L3 已 merge | L2 且連結的 PR `pr.state = merged`（Orca 最後看到的狀態） | item link 的 `pr.state`（`history.py` `item_prs()`，不呼叫 `gh`） | 算，並另外計數；畫面標「依 Orca 最後看到的狀態」 |

**L3 的失敗模式**：Orca 沒再看到的 PR（例如在 GitHub 上 merge 後 Orca 沒有更新）會停在舊狀態，所以 merge 數是「依 Orca 最後看到的狀態」，可能**少算**，不會多算；`pr.state` 缺席時算 L2、不猜。

研究、review 這類工作本來就不產 PR：owner 可以在 config 把 bot 標成 `role: research`（**owner 宣告的結構化欄位**，不是從文字猜），這類 bot 的 L1 視為交付。

### 3.3 完成 vs 指派（Completion & gap）

- **指派**：這段期間存在過的 item（含期間內新建與期間開始時仍開著的）。
- **完成率** = 期間內關成 `done`（L2 以上）的件數 ÷ 指派件數。
- **差距**以每件列出，不算一個總分：狀態、開了多久、`done_means` 原文、最後一個 link、最後一次狀態事件距今多久、花了多少。
- **「是否達到 done-means」不自動判斷**：done-means 是自然語言，判斷要 LLM 或關鍵字，兩者都違反原則。頁面把 `done_means` 和交付物（PR 連結、`close_note`）並排，讓 owner 一眼核對。
- **失敗模式**：item 被拆成多件（舊件取消、新件完成）會讓完成率看起來低；以 `close_note` 原文呈現，不做推論。

### 3.4 浪費（Waste）：花費依「換到什麼」分桶

每筆已歸屬的花費落入**一個**桶（優先順序由上而下）：

| 桶 | 條件 | 算浪費嗎 |
| --- | --- | --- |
| 已交付 | 所屬 item 在期間內以 L2+ 完成 | 否 |
| 空轉 | 訊息時間落在 S1–S3 空轉窗內（next-phase §3.4.3） | **是（候選）** |
| 已取消 | 所屬 item 期間內被取消 | **視取消者**：bot 自己放棄 → 候選；owner 取消（方向改變）→ 否，標「方向改變」 |
| 在等你 | 所屬 item 處於 `needs_you`，或 owner 暫停 / snooze | 否（卡在 owner，不是 bot 的錯） |
| 說完成、沒東西可查 | 所屬 item 以 L1 完成 | 待 owner 核對 |
| 進行中、有進度 | 所屬 item 期間內有狀態事件或新 link | 否 |
| 進行中、沒進度 | 以上皆非 | 候選（進入 §3.5 的檢查） |
| 無法歸屬 | §2.3 切不到 | 單獨列，不怪任何 bot |

**浪費（候選）** = 空轉 + bot 自己放棄的取消 + 進行中沒進度。永遠以**金額 + 佔比 + 點開看事件**呈現。

### 3.5 「很忙、沒進度」（取代「裝忙」）

Owner 原本用的詞是「**裝忙**」和「**冗員**」。文件刻意在畫面上改用「**很忙、沒進度**」（busy, no progress）和「**有花費、沒交付**」（cost, no delivery）：「裝忙」「冗員」都是在判斷動機或人的價值，而我們只觀察得到**行為**（花費、dispatch、狀態事件、link、commit）。Owner 之後若想換用自己的詞，**只能改 config 裡的文案**（標籤字串），不改判斷規則與證據條件。

- **需要的證據（全部成立才標）**：同一件 open item，期間內 (a) 花費 ≥ 該 bot 期間花費中位數的 2 倍或 ≥ config 門檻；(b) ≥ 3 次 dispatch；(c) 從第一次 dispatch 起**沒有任何狀態事件**；(d) 沒有新增 PR / URL / 檔案 link；(e) dispatch 的 worktree 在這段時間**沒有新 commit**。畫面逐條列出 (a)–(e) 的實際值。
- **必須排除**：item 是 `needs_you` 或 owner 暫停 / snooze；Waiting 且有啟用的監看（`rules.watching`）；bot 被暫停；owner 在 item 上有事件後重新計算（借 OpenHands `mark_resumed`）；`role: research` 的 bot 不看 (d)(e)；live 分身只有 1 個且還沒結束（長任務，沒有「重複」證據，維持 next-phase 的「要留意」）。
- **和 S3 空轉的關係**：S3 只看 dispatch 次數；這條加上了花費與 git 反證。S3 成立時花費一律進「空轉」桶。

### 3.6 「說完成、但沒東西可查」

- **證據**：item 以 `done` 關閉，沒有 PR / URL / 檔案 link，且連結 worktree 期間內沒有 commit。逐件列出 `done_means` 與 `close_note` 原文。
- **排除**：`role: research` 的 bot；owner 自己關閉的 item（actor 是 owner）。
- **這不是「說謊」的指控**：很多工作的產出是一段回覆。標籤的目的是讓 owner 抽查。

### 3.7 多餘與重疊（Redundancy / overlap）

（Owner 的原詞是「冗員」；畫面用「有花費、沒交付」，理由見 §3.5。）

- **有花費、沒交付**：30 天內花費 > 0 且 L2+ 交付 = 0。**排除**：同期間有 item 在等 owner（顯示「卡在你」的金額）；`role: research`；bot 建立不到 30 天。
- **30 天沒工作**：沒有 item、沒有真的叫醒的 run。**注意它不花錢**（precheck 跳過不叫醒 agent），所以只是「閒置席位」，不是浪費；頁面明講「閒置時不花錢」。
- **重疊**：兩個 bot 在同一期間 (a) 連到同一個 PR，或 (b) 有 dispatch 用同一個 worktree、時間窗重疊。**不做文字相似度**（違反原則）。**排除**：bot 之間有正式的交接（`bot_requests` / item 上的 bot 互等，next-phase 的「unblock」）。

### 3.8 刻意不做

- 不做「生產力分數」「bot 排行榜第一名／最後一名」。帳本可以依花費排序，但不合成單一分數（SPACE 的核心論點，§4）。
- 不讀 transcript 內容判斷「有沒有認真做」。
- 不呼叫任何付費 API；不把資料送出本機。

---

## 4. 先例調查（2026-12-21 即時查證）

| 先例 | 查證方式 | 它做什麼（已驗證的部分） | 借什麼 | 不適合 / 坑 |
| --- | --- | --- | --- | --- |
| [Claude Code monitoring（OpenTelemetry）](https://code.claude.com/docs/en/monitoring-usage) | 下載官方文件 `.md` 搜尋 | metric：`claude_code.cost.usage`（USD）、`token.usage`、`lines_of_code.count`、`commit.count`、`pull_request.count`、`active_time.total`；屬性 `session.id`；可用 `OTEL_RESOURCE_ATTRIBUTES` 加自訂屬性；文件明寫「Cost metrics are approximations」 | (1) 成本是**估算**的誠實標示；(2) 若 Orca 啟動 worker 時能設 `OTEL_RESOURCE_ATTRIBUTES=orca.dispatch_id=…`，歸屬就不需要時間窗（**未驗證** Orca 是否支援，列為給 Orca 的功能建議） | 預設關閉，要架 OTLP collector；本專案只用標準函式庫、不跑伺服器 |
| [Claude Code analytics](https://code.claude.com/docs/en/analytics) | 搜尋官方文件 | Team / Enterprise 管理者儀表板：lines accepted、suggestion accept rate、DAU、sessions；contribution metrics（PR、行數）刻意保守、承認低估 | 「只算高信心的歸屬，寧可低估」 | 是組織層級、雲端，不是本機 bot 團隊 |
| [ccusage/ccusage](https://github.com/ccusage/ccusage)（19,987★，最後 push 2026-12-20） | `gh api` + README | 讀本機 agent CLI 紀錄，daily / weekly / monthly / session 報表；支援 Claude Code、Codex、pi、Antigravity、Grok 等；有 Claude 5 小時視窗報表、`--offline`、`--no-cost` | 讀哪些檔、如何去重（GitHub code search 顯示其 Claude adapter `rust/adapters/claude/src/source.rs` 出現 `requestId`；細節未讀，我們的去重規則以本機實測為準）；報表依期間 | 不知道 Orca 的 bot / dispatch；是 Node / Rust 工具，不能併進標準函式庫 Python |
| [Maciek-roboblog/Claude-Code-Usage-Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor)（8,834★，2026-12-16） | `gh api` | 即時 Claude Code 用量監看，含預測與警告 | 訂閱額度視角（「這週還剩多少」） | 個人額度工具，沒有產出的概念 |
| [ColeMurray/claude-code-otel](https://github.com/ColeMurray/claude-code-otel)（530★，最後 push 2025-06-17） | `gh api` | OTel + Grafana 的 Claude Code 觀測堆疊 | 「花費 × 產出」放同一張儀表板 | 一年半沒更新；要架整套服務 |
| [Langfuse token & cost tracking](https://langfuse.com/docs/observability/features/token-and-cost-tracking)（[repo](https://github.com/langfuse/langfuse) 38,853★） | 搜尋官方文件 | 依 model 定義的「每種 usage type 一個價格」乘上用量推算成本；可自訂 model 價格；ingest 的成本優先於推算 | **價格表的資料結構**（model × usage type）與「實際值優先、推算值次之」 | 要在 agent 程式裡加 SDK 並架服務 |
| [AgentOps-AI/agentops](https://github.com/AgentOps-AI/agentops)（6,019★，2026-06-25） | `gh api` | agent 監看、LLM 成本追蹤 | — | 同上，需要 SDK |
| [The SPACE of Developer Productivity](https://queue.acm.org/detail.cfm?id=3454124)（ACM Queue, 2021） | 搜尋 | 生產力不能用單一數字；分 Satisfaction、Performance、Activity、Communication、Efficiency 五面；**Activity 是最常見也最常被誤用的** | 「活動量不是產出」寫進 §3 原則 4；帳本不合成單一分數 | bot 沒有 satisfaction；只借原則 |
| [DORA four keys](https://dora.dev/guides/dora-metrics-four-keys)（[fourkeys repo](https://github.com/dora-team/fourkeys) 已 archived） | 搜尋 + `gh api` | 速度（部署頻率、lead time）與穩定度（change fail rate、復原時間）要一起看 | 「交付」要和「品質反證」並列：之後可加「merge 後被 revert」 | 以部署為單位；我們以 item / PR 為單位 |
| Beck & Orosz 對 McKinsey 的回應（[Pragmatic Engineer 1](https://newsletter.pragmaticengineer.com/p/measuring-developer-productivity)、[2](https://newsletter.pragmaticengineer.com/p/measuring-developer-productivity-part-2)；[LeadDev](https://leaddev.com/process/what-mckinsey-got-wrong-about-developer-productivity)） | 搜尋 | 量測會改變行為：人會為分數最佳化、產生垃圾資料；只量 effort / output 會漏掉 outcome / impact；分數會被拿去決定裁員 | **bot 也會被分數「教壞」**：如果 bot 的 prompt 或 owner 的指示開始追求「交付數」，就會出現切碎 PR、關掉沒做完的 item。所以：(1) 不給分數；(2) 交付分級；(3) 頁面永遠附證據 | 對象是人；但「Goodhart 效應」對會讀自己指標的 agent 一樣成立 |

**結論**：沒有現成工具同時知道「Orca 的 bot / dispatch」與「token」。用量的讀法借 ccusage，價格表結構借 Langfuse，「估算、保守、承認低估」借 Claude Code 官方，「不合成分數、活動不是產出」借 SPACE 與 Beck / Orosz。

---

## 5. 資訊架構：三個選項

約束：收件匣的 5 秒答案（「有沒有事要我做」）不能被擠掉。「錢」不是每天要行動的事，所以不放進收件匣的大字。

三個 prototype 在 `docs/design/prototype/`，純靜態 HTML、`file://` 可開，共用 `manager-shared.js`（**全部是虛構資料**、虛構的示範價格表）與 `manager.css`。網址參數 `?lang=zh-TW|en`、`?period=7d|30d`。截圖：headless Chromium（Playwright），desktop 1366×768（full page）、mobile 390×844；12 張都量過 `scrollWidth`，沒有水平溢出、沒有缺字串、沒有 console 錯誤。

### 選項 A：團隊帳本（Team ledger）— 獨立頁、可排序的表

`prototype/m-a-ledger.html`（`#expand` 展開所有有證據的列）

| | zh-TW | EN |
| --- | --- | --- |
| Desktop | ![](img/manager/m-a-zh-desktop.png) | ![](img/manager/m-a-en-desktop.png) |
| Mobile | ![](img/manager/m-a-zh-mobile.png) | ![](img/manager/m-a-en-mobile.png) |

- 4 個 KPI（花費、交付、每件交付成本、無法歸屬）→ 每個 bot 一列：花費、交付分級、未完成 / 取消、「花在哪」小長條、標籤。點一列展開證據；被排除的標籤顯示成「✕」並寫原因。
- **好**：最快回答「誰最花錢、換到什麼」；可排序。**壞**：表格天生鼓勵「排名」，正是 §4 警告的坑；mobile 變成很長的卡片清單；沒有「錢花到哪」的全隊總覽。

### 選項 B：週報（Weekly statement）— 獨立頁、由上往下讀

`prototype/m-b-statement.html`

| | zh-TW | EN |
| --- | --- | --- |
| Desktop | ![](img/manager/m-b-zh-desktop.png) | ![](img/manager/m-b-en-desktop.png) |
| Mobile | ![](img/manager/m-b-zh-mobile.png) | ![](img/manager/m-b-en-mobile.png) |

- 一句大字「花了 $149，交付 6 件」→ 4 個 KPI（每件交付成本、空轉、在等你、無法歸屬）→ **錢花到哪**（全隊一條分桶長條 + 圖例）→ **有 N 件值得看一下**（依金額排序，每件列證據與「打開工作 / bot 詳情」）→ **檢查過、不標記**（Rigel 在等你、Lyra 是研究型…）→ 每個 bot 的帳本。
- **好**：順序就是 owner 問的順序（多少 → 換到什麼 → 花到哪 → 哪裡怪 → 每個人）；「不標記」也有解釋，降低誤會；可以當週 / 月報分享或存檔。**壞**：比 A 長；要多一頁。

### 選項 C：內嵌（Inline）— 不加新頁

`prototype/m-c-inline.html`（`#bot=Nova` 直接打開面板）

| | zh-TW | EN |
| --- | --- | --- |
| Desktop | ![](img/manager/m-c-zh-desktop.png) | ![](img/manager/m-c-en-desktop.png) |
| Mobile | ![](img/manager/m-c-zh-mobile.png) | ![](img/manager/m-c-en-mobile.png) |

- 收件匣不變，答案下方多一行「本週：花費 $149，交付 6 件，4 件值得看 →」；團隊按鈕上多「花費 · PR 數」和標籤；bot 面板多一段「花費與產出（7 天）」。
- **好**：零新導覽；看單一 bot 很順。**壞**：沒有跨 bot 的比較，回答不了「誰在浪費我的錢」；團隊按鈕放金額會讓每天打開的頁面帶著「成本焦慮」，干擾 5 秒答案。

### 比較

| | A 帳本 | B 週報 | C 內嵌 |
| --- | --- | --- | --- |
| 不破壞收件匣的 5 秒答案 | 好（獨立頁） | 好（獨立頁） | 普通（多一行、按鈕多數字） |
| 回答「錢花到哪」 | 普通（只有每列小條） | **最好** | 差（只有單一 bot） |
| 回答「誰在浪費 / 很忙沒進度」 | 好 | **最好**（依金額排序的證據） | 差 |
| 「沒標記」有解釋 | 有（✕） | **有（獨立段落）** | 只在面板 |
| 鼓勵排名的風險 | **高** | 中 | 低 |
| mobile | 普通 | 好 | 好 |
| 實作大小 | 中 | 中 | 小（但依賴 PR-4 面板） |

### 建議：B 當主體，A 的帳本放在 B 底部，C 的面板段落放到後面

- 週報是一個獨立 view：`--serve` 下 `/<lang>/spend?period=7d`，靜態模式多輸出 `spend.html`；收件匣頁尾與「團隊」標題旁一個連結「花費與產出 →」。**收件匣本身不加任何數字**（C 的那一行先不做，等 owner 用過週報再決定）。
- 期間預設 7 天，可切 30 天（多餘 / 閒置的判斷固定看 30 天）。
- **Plugin（#9）怎麼呈現**：status bar 維持顯示「要你處理」的數字（不放錢，理由同上）；sidebar panel 加第二個分頁「花費」，內容是週報前三段（大字、KPI、值得看的事）＋「在瀏覽器打開完整週報」。資料來源 `monitor.py --json` 增加 `spend` 區塊（同一份 model）。若 owner 選 D3 的 plugin 路線，plugin worker 可以直接呼叫 `agent.listSessions` 補上 Python 拿不到的 `totalTokens`（只顯示 token 數，不換算成錢）。

---

## 6. PR 拆分

每個 PR 都要 CI 全綠；不得修改既有測試斷言、`.github/workflows/`、`scripts/privacy_check.py`（next-phase §9.3 的 judge 範圍）。

### M-0　去識別化的用量 fixture（只加 fixture 與形狀測試）

- **範圍**：`demo/usage/` 下合成的 Claude JSONL（含同一 `message.id` 分多列、`/clear` 換 session、subagent 檔）、Codex JSONL、合成的 dispatch 時間窗表。**全部手寫，不從真實檔案複製**。加一個測試只驗證 fixture 的欄位形狀與 §2.2 一致。
- **驗收**：`privacy_check.py` 通過；fixture 裡沒有任何真實路徑、email、id（形狀相同但值是合成的）。
- **Negative test**：fixture 中混入一列 `type=user` 的文字內容 → 讀取器（M-1）不得輸出它的任何字元。
- **大小**：小。

### M-1　用量讀取與歸屬（只有資料層，畫面不變）

- **範圍**：`botmonitor/usage.py`：讀 agent JSONL 的 **usage 欄位**（`message.id`、`requestId`、`timestamp`、`model`、`usage.*`），依 §2.3 切 dispatch 時間窗；dispatch 時間窗來自公開 CLI（`orca orchestration dispatch-show` / `worker-show`）或 Orca 內部檔（依 D5）；每個 session 一個快取（檔案大小 + mtime），不重讀。只讀、只用標準函式庫。
- **驗收**：(1) 去重：同一 `message.id` 多列只算一次；(2) 一個 session 接 3 個 dispatch 時，token 依時間窗分給 3 個 dispatch，總和不變；(3) 窗外的 token 進「無法歸屬」；(4) 覆蓋率計算正確；(5) 全部只用 fixture，測試不碰真實 home 目錄（沿用隔離做法：`HOME` / `USERPROFILE` / `APPDATA` 指到暫存目錄）。
- **Negative test**：讀取器的輸出（model、HTML、JSON、log）中，搜尋 fixture 裡 user / assistant 文字內容的任何片段 → 0 筆；JSONL 有壞行 → 跳過並計數，不 crash；未知 model → 「未定價」，不算 0；設定關閉讀 transcript（D4 = 否）→ 完全不開檔。
- **降級要求**：公開介面（CLI / plugin API / agent 本機 JSONL）是主路徑。Orca 內部資料庫**不存在、打不開、或 schema 變了**（缺表、缺欄、JSON 形狀不同）時，M-1 必須照常產出結果，只是覆蓋率較低；不得 crash、不得靜默把缺的部分算成 0。內部資料庫路徑預設關閉（config 開啟），開啟時畫面標「實驗性」並顯示它多貢獻了多少覆蓋率。測試：fixture 分別缺整個 DB、缺一張表、缺一個欄位 → exit 0、覆蓋率下降且數字正確、model 帶 `internal_source: unavailable`。
- **大小**：中。

### M-2　指標與標籤（只有 model，畫面不變）

- **範圍**：`spend` model：§3.1 花費（價格表 config）、§3.2 交付分級、§3.3 完成與差距、§3.4 分桶、§3.5–§3.7 標籤與排除；門檻放 `config.py` 的 `thresholds`。`role` 欄位放 config 的 `bots`。
- **驗收**：每個標籤一個正例；每個分桶的總和 = 已歸屬花費；既有測試不改仍通過。
- **Negative test（誤報）**：`needs_you` 的 item 花再多 → 不標「很忙沒進度」，花費進「在等你」；owner 取消 → 進「方向改變」不算浪費；`role: research` 完成沒 PR → 不標；閒置 30 天 → 標「沒工作」且花費 0、不進浪費；有一個新 commit → (e) 不成立、不標；owner 介入後只 dispatch 1 次 → 不標；兩個 bot 透過正式交接連到同一 PR → 不標重疊；覆蓋率 < 80% → model 帶 `low_coverage`。
- **大小**：中。

### M-3　週報頁（選項 B）

- **範圍**：`spend` view（serve 與靜態），zh-TW / en / pseudo；收件匣頁尾與團隊區加連結；`--redact` 下隱藏 item 標題、`done_means`、`close_note`。
- **驗收**：1366×768 與 390×844 第一屏看得到大字句與「值得看」的第一件；收件匣在加連結後，next-phase §9.1 的第一屏量測不退步；從週報到任一件證據 1 次點擊。
- **Negative test**：0 花費 0 交付 → 顯示「這段期間沒有花費」而不是除以 0；全部是無法歸屬 → 顯示覆蓋率警告、不列排名；價格表缺 → 只顯示 token；pseudo-locale 在 390 寬沒有水平溢出。
- **大小**：中。

### M-4　bot 面板段落與 plugin 分頁（選項 C 的一部分 + #9）

- **範圍**：bot 面板（PR-4 #10）加「花費與產出」；`monitor.py --json` 加 `spend`；plugin panel 加「花費」分頁。
- **驗收 / Negative test**：status bar 不出現金額；plugin 在 `spend` 缺席時（舊版 monitor）不報錯。
- **大小**：小到中；依賴 #10、#9 的去留。

順序：M-0 → M-1 → M-2 → M-3 → M-4。M-0、M-1 可以和 #10 平行。

---

## 7. Owner 的決定（已決定：2026-12-21 接受全部建議預設）

Owner 核准選項 B（週報），並接受下表每一項的建議預設。D5、D6、D7 依 architect 的修正寫成最終版本。

| # | 決定 | 選項 | **決定（＝建議預設）** |
| --- | --- | --- | --- |
| D1 | **錢怎麼算** | (a) API 價格估算；(b) 訂閱額度百分比；(c) 兩者 | **(a)**，標「以 API 價格估算」。價格表由 owner 從官方價格頁填入 `config.local.json` 並寫上 `as_of`；repo 只放虛構範例。若確認是訂閱制，再加 (b) |
| D2 | **期間** | 7 天 / 30 天 / 自訂 | **7 天為預設、可切 30 天**；「多餘 / 閒置」固定看 30 天 |
| D3 | **用量來源** | (a) 讀 agent 本機 JSONL（分 type，能算錢）；(b) plugin `agent.listSessions`（官方，只有總數）；(c) 兩者 | **(a)**，plugin 存在時用 (b) 交叉檢查 |
| D4 | **transcript 隱私** | 讀 JSONL 時只取 usage 相關欄位 / 完全不讀 | **只讀 `message.id`、`requestId`、`timestamp`、`model`、`usage.*` 與 session 的 `cwd`**；不讀、不存、不輸出任何訊息文字；可用 config 完全關閉。dispatch id 優先從 Orca 取得，**不靠解析 prompt 文字** |
| D5 | **能不能讀 Orca 內部資料庫** | (a) 可以（覆蓋率高，但 Orca 升級可能壞掉）；(b) 只用公開 CLI / plugin API | **公開介面優先**：dispatch 時間窗等一律先用公開 CLI / plugin API / agent 本機 JSONL。Orca 內部資料庫只當**唯讀、需在 config 手動開啟（opt-in）的備援**，畫面上標「**實驗性**」並**顯示覆蓋率**（含它多補了多少）。內部資料庫缺席或 schema 改變時 M-1 照常運作、覆蓋率較低（§6 M-1 的降級要求）。同時向 Orca 提功能請求（在 CLI 或 plugin API 公開 dispatch 的 agent session id，或讓 worker 帶 `OTEL_RESOURCE_ATTRIBUTES`） |
| D6 | **PR merge 狀態** | 呼叫 `gh` / 用 Orca 記錄的 `pr.state` | **用 Orca 記錄的 `pr.state`，不呼叫 `gh`**（PR-3 `history.py` 已在讀）。L3「已 merge」計數標「依 Orca 最後看到的狀態」 |
| D7 | **要顯示哪些標籤** | 全部 / 部分 | **顯示**「很忙、沒進度」「說完成、沒東西可查」「有花費、沒交付（30 天）」「重疊」「30 天沒工作」；**不顯示**任何分數、排名名次。Owner 原本說「裝忙」「冗員」，畫面刻意不用（只看得到行為，§3.5）；owner 之後可只透過 config 文案改字，規則不變 |
| D8 | **研究 / review 型 bot** | 在 config 宣告 `role` / 不分 | **在 config 宣告**，避免把正常的「沒 PR」當成問題 |

---

## 附錄：證據怎麼產生的

- 資料形狀：Python 3.13 唯讀讀取（JSON、`sqlite3` 的 `mode=ro`），只印 key、型別、筆數與 join 結果；字串值在印出前把英數字換成 `x`。腳本在暫存目錄，未 commit。
- CLI：`orca --help`、`orca agent-context --json`、`orca agent list --json`（只看欄位名）、`orca orchestration worker-show --json --full`（只看本 dispatch 的欄位名）、`orca plugin types <tmp>`（產生型別定義到暫存目錄）。
- 先例：`gh api repos/<owner>/<repo>`（stars、最後 push、archived），官方文件以 `curl` 下載 `.md` 後搜尋；其餘來自網頁搜尋，表中只寫有來源支持的內容。
- 截圖：Playwright headless Chromium 開 `file://` 的 prototype；同一支腳本量 `document.documentElement.scrollWidth` 並收集 console error（12 張皆 0）。
