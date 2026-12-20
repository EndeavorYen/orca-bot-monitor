"""UI strings and language choice. Set "language" in the config to "en" or "zh-TW".

Every visible word comes from ``STRINGS``; nothing falls back to another
language, so a missing key raises instead of showing English on a Chinese page.
A key may have count forms: ``"key.one"`` and ``"key.other"``, picked by
``t("key", n=...)``; Chinese only needs ``"key.other"``.

``?lang=pseudo`` is a test language: English made about 40% longer, with every
letter accented and each string in brackets. Plain English on that page is a
hard-coded string that skipped this table.

Wording rule: plain words only. No worker, dispatch, precheck, lane or ids
in anything a reader sees; a running agent session is a "helper" (分身) and
an Orca item is a "task" (工作).
"""

STRINGS = {
    "en": {
        "html_lang": "en", "default_title": "Bot team monitor",
        "lang_name": "English", "lang_switch": "Language", "list_sep": ", ",
        "item_ref": "task {n}", "item_ref_redacted": "task #{n}", "schedule_ref_redacted": "schedule #{n}",
        "tab_report": "Report", "tab_office": "Office", "tab_timeline": "Timeline",
        "generated": "Updated {time}",
        "source": "Read-only view of the bots' tasks and scheduled checks",
        "redacted": "Redacted: task titles and notes are hidden",
        "demo": "Demo data",
        # live mode (--serve)
        "live_age": "Data read {age} ago",
        "live_sec": "{n} s", "live_min": "{n} min",
        "live_loading": "Reading Orca…",
        "live_error": "Could not read Orca at {time}: {msg}. Showing the last good data.",
        "live_nodata": "Could not read Orca yet: {msg}. Retrying.",
        "live_offline": "The monitor server is not answering. Showing the last data it sent.",
        "live_note": "Updates while this page is open; Orca is read at most once every {ttl} s.",
        # headline
        "hl_act": "For you: {n}",
        "hl_act_none": "For you: nothing right now",
        "hl_warn": "Really stuck: {n}",
        "hl_warn_none": "Really stuck: nothing",
        "hl_bots": "{working} bots working, {waiting} waiting, {idle} with no work",
        "hl_more": "+{n} more below",
        "hl_aria": "Summary",
        "hl_mutual": "{a} is waiting on {b}, who has not picked it up ({n})",
        # levels
        "lvl_act": "Act", "lvl_warn": "Watch", "lvl_ok": "On track",
        "tip_lvl_act": "Red: you need to do something (answer, decide, or nudge a bot).",
        "tip_lvl_warn": "Yellow: a bot looks stuck. Worth a look, but nobody is waiting on you.",
        "tip_lvl_ok": "No red or yellow signal for this bot.",
        # sections
        "sec_act": "For you",
        "sec_warn": "Really stuck",
        "sec_blockers": "Who is it waiting on",
        "sec_trend": "Trend",
        "sec_overview": "Each bot",
        "sec_info": "FYI only",
        "sec_how": "How everything is worked out",
        "none_act": "Nothing needs you right now.",
        "none_warn": "Nothing looks stuck.",
        "none_info": "Nothing here.",
        "mutual_h": "Waiting on each other",
        "mutual_row": "waits on",
        "mutual_note": "{n} task(s), waiting {d} days; {b} has no matching task.",
        "col_bot": "Bot", "col_work": "Task", "col_why": "Why", "col_last": "Last update",
        "col_signal": "Signal", "col_question": "Details",
        "col_state": "State", "col_inprog": "In progress", "col_waiting": "Waiting", "col_needs": "Needs you",
        "col_planned": "Not started", "col_helpers": "Helpers working",
        "col_done": "Done today / 7 days", "col_checks": "Scheduled checks 24 h",
        "checks_fmt": "had work {ok} · nothing to do {skip}",
        "checks_failed": "errors {n}",
        "paused": "paused",
        # signals
        "sig_needs_you": "Question for you",
        "sig_decided_idle": "You decided, bot has not moved",
        "sig_mutual_wait": "Waiting on each other",
        "sig_stalled_worker": "Helper may be stuck",
        "sig_failed_run": "Scheduled task error",
        "sig_spinning": "Marked in progress, nobody on it",
        "sig_stale_planned": "Planned, not started",
        "sig_long_wait": "Waiting over {d} days",
        "sig_watching": "Watched on purpose",
        "sig_paused": "Paused by you",
        "sig_run_in_flight": "Scheduled task still running",
        "why_needs_you": "A question is waiting for your answer",
        "why_decided_idle": "You decided {d} days ago; no progress for {q} since",
        "why_mutual_wait": "Waiting on {b} for {d} days, but {b} has no matching task",
        "why_stalled_worker": "{n} helper(s) working, but no update for {h} h",
        "why_spinning": "Marked in progress, but no helper is on it; no update for {h} h",
        "why_spinning_lost": "The last helper ended without reporting back; no update for {h} h",
        "why_stale_planned": "Planned {d} days ago and not started",
        "why_long_wait": "Waiting with no update for {d} days, and no scheduled check to wake it",
        "why_failed_run": "{n} error(s) in the last {h} h",
        "why_watching_schedule": "A scheduled check keeps an eye on it, so waiting is expected",
        "why_watching_text": "Long-term monitoring, so waiting is expected",
        "why_paused": "You paused or postponed it, so leaving it is expected",
        "why_run_in_flight": "Still running ({n}), not a failure",
        "tip_needs_you": "The task is in Needs you: the bot asked you something and is waiting for the answer.",
        "tip_decided_idle": "You answered this task's question (or the task was created from your decision), and the bot has made no progress for more than {h} hours since. Only Planned or In progress tasks with no helper working count.",
        "tip_mutual_wait": "Bot A is Waiting and its note names bot B, nothing is scheduled to wake A, and B has no open task with the same task number or MR/issue code. After {h} hours this counts as stuck.",
        "tip_stalled_worker": "A helper is working on the task, but the task has had no update for more than {h} hours. The helper may be stuck or not reporting.",
        "tip_failed_run": "A scheduled task ended with an error in the last {h} hours. Still running is not an error.",
        "tip_spinning": "The task says In progress, but no helper is working on it and it has had no update for more than {h} hours.",
        "tip_stale_planned": "Planned with no update for more than {h} hours.",
        "tip_long_wait": "Waiting with no update for more than {h} hours, and no enabled schedule is linked to wake it.",
        "tip_watching": "Waiting for a long time on purpose: an enabled schedule is linked, or the note says it is ongoing monitoring.",
        "tip_paused": "Planned and parked by you: the last note names the owner and a pause or postpone word, or the owner moved it back to Planned.",
        "tip_run_in_flight": "A scheduled task is still starting or running. It used to be counted as an error by mistake.",
        # blockers
        "blk_you": "You", "blk_human": "People (reviewers etc.)", "blk_bot": "Another bot",
        "blk_external": "Outside, schedule or paused", "blk_idle": "Nobody on it", "blk_working": "Bot working",
        "blks_you": "needs you {n}", "blks_human": "waiting review {n}", "blks_bot": "waiting on bot {n}",
        "blks_external": "waiting outside {n}", "blks_idle": "nobody on it {n}", "blks_working": "working {n}",
        "tip_blk_you": "The task is in Needs you.",
        "tip_blk_human": "Waiting, and the note names a person or a review, approval or sign-off.",
        "tip_blk_bot": "Waiting, and the note names another bot on this page.",
        "tip_blk_external": "Waiting on something else (CI, a date, a deploy), or paused by you.",
        "tip_blk_idle": "In progress with no helper working, or planned and not started.",
        "tip_blk_working": "In progress with a helper working on it now.",
        "blk_waiting_on": "waits on {b}",
        "waits_h": "How long things have waited",
        "wait_lt1": "under 1 day", "wait_1_3": "1–3 days", "wait_gt3": "over 3 days",
        "longest_h": "Longest waits",
        "days_fmt": "{d} days",
        # trend
        "trend_created": "New", "trend_done": "Done",
        "trend_open": "Open now: {n}",
        "trend_aria": "New and done tasks per day for the last 14 days.",
        "trend_numbers": "Show the numbers",
        "col_day": "Day",
        "week_h": "Done this week vs last week",
        "week_note": "This week means the last 7 days; last week the 7 days before.",
        "col_this_week": "This week", "col_last_week": "Last week", "col_change": "Change",
        "team": "Whole team",
        # how
        "how_levels": "Levels: red means you have to act, yellow means a bot looks stuck, grey means it would have looked bad but a rule says it is fine.",
        "how_headline": "Headline: \"For you\" counts red signals (questions for you, your decisions the bot has not acted on, waits on a bot that never picked them up). \"Really stuck\" counts yellow signals. Bots: working means a helper is on something now; waiting means open tasks but no helper; no work means no open task.",
        "how_decided": "You decided, bot has not moved: the decision time is found, in order, from (1) an event on the task whose actor is the owner, such as an answer or the status change that ends Needs you; (2) a pointer in the task text to an owner event on another task (task number plus event id); (3) text fallback: the description names the owner plus a decision word (decided, approved, 拍板, 同意…), and then the creation time is used. Progress after that means any bot event; owner input and Orca reminders do not count.",
        "how_paused": "Paused by you: snoozed, or the owner moved it back to Planned (structured), or the latest note names the owner plus a pause word (pause, postpone, defer, on hold, 暫停, 延後, 擱置, 先不…).",
        "how_watching": "Watched on purpose: an enabled schedule is linked to the task (structured), or the wait note says monitoring, alert, every N minutes, daily and so on.",
        "how_runs": "Scheduled checks: had work means it ran and handed out work; nothing to do means its quick check found nothing and it skipped. Still starting or running is grey, never an error.",
        "how_blockers": "Who it waits on: Needs you → you. Waiting → a person named right after \"waiting for\", else another bot named in the note, else review or approval words → people, else outside. In progress with a helper → bot working; otherwise nobody on it.",
        "how_mutual": "Waiting on each other: see the tip on that signal. Matching uses the task number (\"task 12\" or \"item 12\") in either direction, or the same MR/issue code (\"!12\", \"#34\") with its repo name when given.",
        "how_trend": "Trend: tasks created and closed as done per local day. Open now counts open tasks on the page.",
        "how_counts": "Done today / 7 days counts tasks closed as done. Last update means any comment, status or link change on a task.",
        # office
        "pose_typing": "Typing: a helper is working",
        "pose_sleeping": "Asleep at desk: marked in progress, nobody on it",
        "pose_stuck": "Sweating: a helper may be stuck",
        "pose_hand_raised": "Hand up, red frame: you need to act",
        "pose_waiting": "Waiting for a reply",
        "pose_thinking": "At desk: work planned, nothing running",
        "pose_away": "In the lounge: no open tasks",
        "light_h": "Light above the head: green on track, yellow worth a look, red you need to act.",
        "doing_working": "Working on: {w}", "doing_you": "Waiting for you: {w}", "doing_idle": "Not started: {w}",
        "doing_wait": "Waiting: {w}", "doing_paused": "Paused: {w}", "doing_inprog": "Marked in progress: {w}",
        "empty_desk": "Empty desk",
        "today_done": "Done today",
        "today_none": "Nothing finished today yet.",
        "lounge": "Lounge",
        "lounge_empty": "Nobody in the lounge.",
        "office_hint": "Tap a desk to see what was finished today.",
        "legend": "Legend",
        # timeline
        "tl_24h": "24 hours", "tl_7d": "7 days",
        "tl_workers": "helpers", "tl_runs": "checks", "tl_items": "tasks",
        "tl_now": "now",
        "tl_show_skipped": "Show checks that had nothing to do",
        "run_ok": "had work", "run_skipped": "nothing to do", "run_failed": "error", "run_in_flight": "running",
        "lg_worker_live": "bar with stripes: helper working now",
        "lg_worker_done": "plain bar: helper finished",
        "lg_run_ok": "filled square: check had work",
        "lg_run_skipped": "hollow circle: nothing to do (hidden by default)",
        "lg_run_failed": "triangle: error",
        "lg_run_in_flight": "hollow square: still running",
        "lg_ev_created": "orange diamond: task created",
        "lg_ev_act": "grey diamond: task updated",
        "lg_ev_closed": "green diamond: task closed",
        "ev_created": "created", "ev_closed": "closed", "ev_waiting": "started waiting", "ev_activity": "last update",
        "runs_n": "{n} checks", "events_n": "{n} task events", "more": "+{n} more",
        "worker_live": "working", "worker_done": "finished", "helper": "helper",
        "tl_hint": "Hover or tap a mark for details. The red line is now.",
        "ago_min": "{n} min ago", "ago_h": "{n} h ago", "ago_d": "{n} days ago", "never": "—",
        "h_fmt": "{n} h", "d_fmt": "{n} days",
    },
    "zh-TW": {
        "html_lang": "zh-Hant", "default_title": "Bot 團隊監控",
        "lang_name": "中文", "lang_switch": "語言", "list_sep": "、",
        "item_ref": "工作 {n}", "item_ref_redacted": "工作 #{n}", "schedule_ref_redacted": "定時工作 #{n}",
        "tab_report": "報表", "tab_office": "辦公室", "tab_timeline": "時間軸",
        "generated": "更新時間 {time}",
        "source": "資料來自各 bot 的工作與定時檢查紀錄（只讀）",
        "redacted": "已遮蔽：工作標題與備註都已隱藏",
        "demo": "示範資料",
        "live_age": "資料是 {age}前讀的",
        "live_sec": "{n} 秒", "live_min": "{n} 分鐘",
        "live_loading": "正在讀取 Orca…",
        "live_error": "{time} 讀取 Orca 失敗：{msg}。目前顯示的是上一份資料。",
        "live_nodata": "還讀不到 Orca：{msg}。會自動重試。",
        "live_offline": "監看伺服器沒有回應，目前顯示的是它最後送來的資料。",
        "live_note": "頁面開著才會更新；Orca 最多每 {ttl} 秒讀一次。",
        "hl_act": "要你處理：{n} 件",
        "hl_act_none": "要你處理：目前沒有",
        "hl_warn": "真的卡住：{n} 件",
        "hl_warn_none": "真的卡住：沒有",
        "hl_bots": "{working} 個 bot 在做事、{waiting} 個在等、{idle} 個沒工作",
        "hl_more": "還有 {n} 件，見下方",
        "hl_aria": "摘要",
        "hl_mutual": "{a} 在等 {b}，{b} 沒接（{n} 件）",
        "lvl_act": "要處理", "lvl_warn": "注意", "lvl_ok": "順利",
        "tip_lvl_act": "紅色：要你出手（回答、拍板，或去催某個 bot）。",
        "tip_lvl_warn": "黃色：某個 bot 看起來卡住了，值得看一眼，但沒有在等你。",
        "tip_lvl_ok": "這個 bot 沒有紅色或黃色訊號。",
        "sec_act": "要你處理",
        "sec_warn": "真的卡住",
        "sec_blockers": "卡在誰身上",
        "sec_trend": "趨勢",
        "sec_overview": "各 bot 總覽",
        "sec_info": "僅供參考",
        "sec_how": "怎麼判斷的（完整說明）",
        "none_act": "目前沒有要你處理的事。",
        "none_warn": "目前沒有卡住的工作。",
        "none_info": "這裡沒有東西。",
        "mutual_h": "互等清單",
        "mutual_row": "在等",
        "mutual_note": "{n} 件，已等 {d} 天；{b} 沒有對應的工作。",
        "col_bot": "Bot", "col_work": "工作", "col_why": "原因", "col_last": "最後更新",
        "col_signal": "狀況", "col_question": "補充說明",
        "col_state": "狀態", "col_inprog": "進行中", "col_waiting": "等待", "col_needs": "等你",
        "col_planned": "排了還沒開始", "col_helpers": "正在做事的分身",
        "col_done": "完成 今天 / 7 天", "col_checks": "定時檢查 24 小時",
        "checks_fmt": "有事做 {ok} 次／沒事跳過 {skip} 次",
        "checks_failed": "出錯 {n} 次",
        "paused": "已暫停",
        "sig_needs_you": "有問題等你回答",
        "sig_decided_idle": "你拍板了但 bot 還沒動",
        "sig_mutual_wait": "互等、對方沒接",
        "sig_stalled_worker": "分身疑似卡住",
        "sig_failed_run": "定時工作出錯",
        "sig_spinning": "標進行中但沒人在做",
        "sig_stale_planned": "排了但還沒開始",
        "sig_long_wait": "等待超過 {d} 天",
        "sig_watching": "長期監看",
        "sig_paused": "你暫停的",
        "sig_run_in_flight": "定時工作執行中",
        "why_needs_you": "有問題在等你回答",
        "why_decided_idle": "你 {d} 天前拍板，之後 {q} 沒有新進展",
        "why_mutual_wait": "在等 {b} 已 {d} 天，但 {b} 沒有對應的工作",
        "why_stalled_worker": "有 {n} 個分身在做，但 {h} 小時沒有更新",
        "why_spinning": "標進行中，但沒有分身在做，{h} 小時沒有更新",
        "why_spinning_lost": "上次派出的分身沒回報就結束了，{h} 小時沒有更新",
        "why_stale_planned": "排了 {d} 天還沒開始",
        "why_long_wait": "等了 {d} 天沒有更新，也沒有排定時檢查來叫醒它",
        "why_failed_run": "近 {h} 小時出錯 {n} 次",
        "why_watching_schedule": "有定時檢查在盯，等待是正常的",
        "why_watching_text": "這是長期監看，等待是正常的",
        "why_paused": "你決定暫停或延後，先放著是正常的",
        "why_run_in_flight": "還在執行中（{n} 次），不是失敗",
        "tip_needs_you": "工作狀態是「等你」：bot 問了你問題，在等答案。",
        "tip_decided_idle": "你回答過這件工作的問題（或這件工作是依你的決定開的），之後超過 {h} 小時 bot 沒有任何新進展。只看排了還沒開始或進行中、而且沒有分身在做的工作。",
        "tip_mutual_wait": "A bot 在等待，等待說明提到 B bot，A 沒有設定時檢查叫醒自己，而 B 手上沒有同一個工作編號或同一個 MR／issue 代號的未完成工作。等超過 {h} 小時就算卡住。",
        "tip_stalled_worker": "有分身在做這件工作，但工作超過 {h} 小時沒有更新，分身可能卡住或沒回報。",
        "tip_failed_run": "近 {h} 小時內有定時工作以錯誤結束。還在執行中不算錯誤。",
        "tip_spinning": "工作標進行中，但沒有分身在做，而且超過 {h} 小時沒有更新。",
        "tip_stale_planned": "排了還沒開始，超過 {h} 小時沒有更新。",
        "tip_long_wait": "等待中超過 {h} 小時沒有更新，也沒有連結啟用中的定時檢查來叫醒它。",
        "tip_watching": "刻意長期等待：連結了啟用中的定時檢查，或等待說明寫的是長期監看。",
        "tip_paused": "排了但被你暫停：最後一則說明同時提到擁有者和暫停／延後一類的字，或是擁有者自己把它改回「排了還沒開始」。",
        "tip_run_in_flight": "定時工作還在派出或執行中。舊版會誤算成失敗。",
        "blk_you": "等你", "blk_human": "等人類（審查者等）", "blk_bot": "等其他 bot",
        "blk_external": "等外部、排程或暫停", "blk_idle": "沒人在做", "blk_working": "bot 正在做",
        "blks_you": "等你 {n}", "blks_human": "等審查 {n}", "blks_bot": "等其他 bot {n}",
        "blks_external": "等外部 {n}", "blks_idle": "沒人在做 {n}", "blks_working": "在做 {n}",
        "tip_blk_you": "工作狀態是「等你」。",
        "tip_blk_human": "等待中，說明裡點名了某個人，或提到審查、核准、簽核。",
        "tip_blk_bot": "等待中，說明裡提到這頁上的另一個 bot。",
        "tip_blk_external": "在等別的東西（CI、某個日期、部署），或是你暫停的。",
        "tip_blk_idle": "標進行中但沒有分身在做，或排了還沒開始。",
        "tip_blk_working": "進行中，現在有分身在做。",
        "blk_waiting_on": "在等 {b}",
        "waits_h": "等待多久了",
        "wait_lt1": "不到 1 天", "wait_1_3": "1–3 天", "wait_gt3": "超過 3 天",
        "longest_h": "等最久的 5 件",
        "days_fmt": "{d} 天",
        "trend_created": "新增", "trend_done": "完成",
        "trend_open": "目前未完成：{n} 件",
        "trend_aria": "近 14 天每天新增與完成的工作數。",
        "trend_numbers": "看數字",
        "col_day": "日期",
        "week_h": "本週完成 vs 上週完成",
        "week_note": "本週指最近 7 天，上週指再往前 7 天。",
        "col_this_week": "本週", "col_last_week": "上週", "col_change": "變化",
        "team": "全隊",
        "how_levels": "等級：紅色是要你出手，黃色是某個 bot 看起來卡住，灰色是乍看像問題、但規則判斷其實沒事。",
        "how_headline": "頁首：「要你處理」算紅色訊號（等你回答的問題、你拍板了但 bot 還沒動、在等某個 bot 但對方沒接）。「真的卡住」算黃色訊號。bot 在做事＝現在有分身在做；在等＝有未完成工作但沒有分身在做；沒工作＝沒有未完成工作。",
        "how_decided": "你拍板了但 bot 還沒動：拍板時間依序這樣找：(1) 工作上有擁有者本人的事件，例如回答，或因回答而結束「等你」的狀態變更；(2) 工作說明指向另一件工作上的擁有者事件（寫了工作編號加事件編號）；(3) 文字備援：說明同時寫了擁有者和拍板、決定、同意、核准等字，這時用工作建立時間當拍板時間。之後的「進展」指任何 bot 的事件，擁有者的留言和 Orca 的提醒不算。",
        "how_paused": "你暫停的：設了暫緩時間，或擁有者自己改回排了還沒開始（結構化欄位）；否則看最後一則有文字的說明，同時提到擁有者和暫停、延後、擱置、先不、on hold、paused、defer 等字。",
        "how_watching": "長期監看：工作連結了啟用中的定時檢查（結構化欄位），或等待說明寫了監控、告警、每 N 分鐘、每天等字。",
        "how_runs": "定時檢查：「有事做」是真的執行並派出工作；「沒事跳過」是先快速檢查、沒事就跳過。還在派出或執行中算灰色，不算出錯。",
        "how_blockers": "卡在誰身上：狀態「等你」→ 等你。等待中 →「等」字後面直接點名某個人 → 等人類；否則說明提到另一個 bot → 等其他 bot；否則提到審查、核准 → 等人類；其餘 → 等外部。進行中有分身在做 → bot 正在做；其餘 → 沒人在做。",
        "how_mutual": "互等：見該狀況的提示。對應方式是任一方向的工作編號（「工作 12」），或同一個 MR／issue 代號（「!12」、「#34」，有寫 repo 名稱時連 repo 一起比）。",
        "how_trend": "趨勢：每天（依設定時區）新建的工作數與以「完成」結案的工作數。目前未完成是頁面上所有未完成工作。",
        "how_counts": "完成 今天 / 7 天：以「完成」結案的工作數。最後更新指工作上的留言、狀態或連結變動。",
        "pose_typing": "敲鍵盤：有分身在做事",
        "pose_sleeping": "趴桌睡覺：標進行中但沒人在做",
        "pose_stuck": "冒汗：分身疑似卡住",
        "pose_hand_raised": "舉手＋紅框：要你處理",
        "pose_waiting": "等回覆",
        "pose_thinking": "坐在位子上：有排工作但沒在跑",
        "pose_away": "在休息區：沒有未完成的工作",
        "light_h": "頭上的燈：綠色順利、黃色要注意、紅色要你處理。",
        "doing_working": "正在做：{w}", "doing_you": "等你回覆：{w}", "doing_idle": "還沒開始：{w}",
        "doing_wait": "等回覆：{w}", "doing_paused": "暫停中：{w}", "doing_inprog": "標進行中：{w}",
        "empty_desk": "空位",
        "today_done": "今天完成",
        "today_none": "今天還沒有完成的工作。",
        "lounge": "休息區",
        "lounge_empty": "休息區沒有人。",
        "office_hint": "點桌子看今天完成了什麼。",
        "legend": "圖例",
        "tl_24h": "24 小時", "tl_7d": "7 天",
        "tl_workers": "分身", "tl_runs": "定時檢查", "tl_items": "工作",
        "tl_now": "現在",
        "tl_show_skipped": "顯示「沒事跳過」的檢查",
        "run_ok": "有事做", "run_skipped": "沒事跳過", "run_failed": "出錯", "run_in_flight": "執行中",
        "lg_worker_live": "斜紋長條：分身正在做",
        "lg_worker_done": "素色長條：分身做完了",
        "lg_run_ok": "實心方塊：定時檢查有事做",
        "lg_run_skipped": "空心圓：沒事跳過（預設隱藏）",
        "lg_run_failed": "三角形：出錯",
        "lg_run_in_flight": "空心方塊：還在執行",
        "lg_ev_created": "橘色菱形：新建工作",
        "lg_ev_act": "灰色菱形：工作有更新",
        "lg_ev_closed": "綠色菱形：工作結案",
        "ev_created": "新建", "ev_closed": "結案", "ev_waiting": "開始等待", "ev_activity": "最後更新",
        "runs_n": "{n} 次定時檢查", "events_n": "{n} 個工作事件", "more": "還有 {n} 個",
        "worker_live": "正在做", "worker_done": "做完了", "helper": "分身",
        "tl_hint": "滑鼠移到標記上（手機點一下）看細節。紅線是現在。",
        "ago_min": "{n} 分鐘前", "ago_h": "{n} 小時前", "ago_d": "{n} 天前", "never": "—",
        "h_fmt": "{n} 小時", "d_fmt": "{n} 天",
    },
}


LANGUAGES = ("en", "zh-TW")
PSEUDO = "pseudo"
DEFAULT_LANGUAGE = "en"
# The language each page's switch leads to (the pseudo page leads back to English).
SWITCH_TO = {"en": "zh-TW", "zh-TW": "en", PSEUDO: "en"}
# --serve: the switch stores the reader's choice here so "/" can open it.
LANG_COOKIE = "orca_bot_monitor_lang"
# Keys that are not prose: the pseudo language keeps them as they are.
_NOT_PROSE = ("html_lang", "list_sep", "lang_name", "never")

_PLAIN = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_ACCENTED = "àƀçđéƒĝĥíĵķĺɱñóƥʠŕšŧúṽŵẋýžÀƁÇĐÉƑĜĤÍĴĶĹṀÑÓƤǪŔŠŦÚṼŴẊÝŽ"
_ACCENT = str.maketrans(_PLAIN, _ACCENTED)


class Strings(dict):
    """One language's strings. ``t["key"]`` or ``t("key", n=3, ...)``; a missing key raises KeyError."""

    def __init__(self, table, lang):
        super().__init__(table)
        self.lang = lang

    def __missing__(self, key):
        raise KeyError(f"UI string {key!r} is missing for language {self.lang!r}")

    def __call__(self, key, n=None, **fields):
        if n is not None:
            form = "one" if n == 1 and f"{key}.one" in self else "other"
            if f"{key}.{form}" in self:
                key = f"{key}.{form}"
            fields["n"] = n
        return self[key].format(**fields)


class Ref(str):
    """A label such as "task 12": a string key and a number, worded per page language.

    Its plain string value is the English wording, so code and tests that only
    compare text keep working; ``localize`` swaps in the page language.
    """

    def __new__(cls, key, n):
        obj = super().__new__(cls, STRINGS[DEFAULT_LANGUAGE][key].format(n=n))
        obj.key = key
        obj.n = n
        return obj

    def __reduce__(self):
        return (Ref, (self.key, self.n))

    def text(self, t):
        return t[self.key].format(n=self.n)


def localize(value, t):
    """Copy of a view model with every ``Ref`` worded in ``t``'s language."""
    if isinstance(value, Ref):
        return value.text(t)
    if isinstance(value, dict):
        return {k: localize(v, t) for k, v in value.items()}
    if isinstance(value, list):
        return [localize(v, t) for v in value]
    if isinstance(value, tuple):
        return tuple(localize(v, t) for v in value)
    return value


def _pseudo_text(text):
    out, depth = [], 0
    for ch in text:  # keep {placeholders} intact
        depth += ch == "{"
        out.append(ch if depth else ch.translate(_ACCENT))
        depth -= ch == "}" and depth > 0
    body = "".join(out)
    pad = "·" * max(1, round(len(text) * 0.4))
    return f"[{body} {pad}]"


def pseudo_strings():
    return {k: v if k in _NOT_PROSE else _pseudo_text(v) for k, v in STRINGS[DEFAULT_LANGUAGE].items()}


def strings(lang):
    """The string table for ``lang`` ("en", "zh-TW" or "pseudo"). Unknown languages raise ValueError."""
    if lang == PSEUDO:
        return Strings(pseudo_strings(), PSEUDO)
    if lang not in STRINGS:
        raise ValueError(f"unknown language {lang!r}")
    return Strings(STRINGS[lang], lang)


# Other spellings people put in a config or URL (compared lower-case, "_" read as "-").
_ALIASES = {"zh": "zh-tw", "zh-hant": "zh-tw", "zh-hant-tw": "zh-tw"}


def known_language(value, pseudo=True):
    """The language code for ``value``, or None when it is not one we have.

    Case and separator do not matter: "EN" -> "en"; "zh", "zh_TW", "zh-tw" -> "zh-TW".
    """
    if not isinstance(value, str):
        return None
    value = value.strip().lower().replace("_", "-")
    value = _ALIASES.get(value, value)
    for code in LANGUAGES + ((PSEUDO,) if pseudo else ()):
        if value == code.lower():
            return code
    return None


def config_language(value):
    """(code or None, warning or None) for the config's ``language``. Unknown values warn, never raise."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, None
    code = known_language(value, pseudo=False)
    if code:
        return code, None
    return None, (f"warning: unknown language {value!r} in the config; using the default "
                  f"({' or '.join(LANGUAGES)} are supported)")


def browser_language(accept_language):
    """zh-TW when the browser's preferred language is any Chinese, else English."""
    best, best_q = None, -1.0
    for part in (accept_language or "").split(","):
        tag, _, params = part.strip().partition(";")
        if not tag:
            continue
        q = 1.0
        if params.strip().startswith("q="):
            try:
                q = float(params.strip()[2:])
            except ValueError:
                q = 0.0
        if q > best_q:
            best, best_q = tag.strip().lower(), q
    return "zh-TW" if best and best.startswith("zh") else DEFAULT_LANGUAGE


def pick_language(requested=None, configured=None, accept_language=None, chosen=None):
    """``?lang=`` > the reader's last choice on the switch > config ``language`` > browser language.

    Unknown values are skipped. ``chosen`` is the last choice, which ``--serve``
    reads from a cookie the switch sets. Static files never use the browser
    language: each file shows its own language (see ``assets/lang.js``).
    """
    return (known_language(requested) or known_language(chosen, pseudo=False)
            or known_language(configured, pseudo=False) or browser_language(accept_language))
