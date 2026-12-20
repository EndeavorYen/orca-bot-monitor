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
        "lang_name": "English", "lang_switch": "Language",
        "item_ref": "task {n}", "item_ref_redacted": "task #{n}", "schedule_ref_redacted": "schedule #{n}",
        "tab_office": "Office",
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
        # inbox (the default page)
        "answer_act.one": "{n} thing needs you", "answer_act.other": "{n} things need you",
        "answer_none": "Nothing needs you",
        "answer_sub_act": "The oldest has waited {age}. Start at the top. {warn} to keep an eye on, {done} done today.",
        "answer_sub_calm": "{warn} to keep an eye on, {done} done today.",
        "acts_aria": "Things that need you, oldest first",
        "verb_answer": "Answer", "verb_nudge": "Nudge", "verb_unblock": "Unblock",
        "verb_open": "{verb}: open the link for {w}",
        "verb_copy": "{verb}: copy the Orca command for {w}",
        "verb_hidden": "Links and commands are hidden on a redacted page",
        "verb_copy_label": "{verb}: copy command",
        "copied": "Copied {cmd}. Paste it into a terminal to open {w}.",
        "copy_failed": "Could not copy. Paste this into a terminal to open {w}: {cmd}",
        "made_ago": "This page was made {ago}",
        "sec_attention": "Keep an eye on ({n})",
        "sec_done": "Done today ({n})",
        "sec_team": "Team",
        "team_empty": "No bots to show. Check the bot list in Orca or the config.",
        "team_none": "No open tasks",
        "team_counts": "{n} open, {done} done today",
        "st_act": "Needs you", "st_warn": "Keep an eye on", "st_working": "Working", "st_waiting": "Waiting", "st_idle": "No work",
        "footer_how": "Each card gives its reason in one line. The full rules are in the README.",
        "footer_history": "Timeline",
        "view_back": "Back to the inbox",
        # How long ago / how long: rounded to one unit (see render.human_span)
        "span_min.one": "{n} min", "span_min.other": "{n} min",
        "span_hour.one": "{n} hour", "span_hour.other": "{n} hours",
        "span_day.one": "{n} day", "span_day.other": "{n} days",
        "span_month.one": "{n} month", "span_month.other": "{n} months",
        "span_year.one": "{n} year", "span_year.other": "{n} years",
        "ago_fmt": "{span} ago",
        "made_old": "This page was made {ago}. It may be out of date: run the monitor again.",
        "list_sep": ", ",
        # spinning idle: the main page
        "sec_spin.one": "Spinning idle ({n})", "sec_spin.other": "Spinning idle ({n})",
        "spin_intro": "These bots keep using effort, but nothing is changing.",
        "answer_spin.one": "{n} bot spinning", "answer_spin.other": "{n} bots spinning",
        "spin_flag": "Spinning",
        "spin_rule_s1": "The schedule keeps waking it, but nothing changes",
        "spin_rule_s2": "The same failure keeps repeating",
        "spin_rule_s3": "It keeps retrying the same task with no progress",
        "spin_for": "for {span}",
        "spin_s1_detail.one": "Its schedule started it {n} time in the last {span}, and none of {bot}'s tasks changed.",
        "spin_s1_detail.other": "Its schedule started it {n} times in the last {span}, and none of {bot}'s tasks changed.",
        "spin_s2_detail.one": "The last run failed {ago}.",
        "spin_s2_detail.other": "Failed {n} times in a row, the latest {ago}.",
        "spin_s3_detail.one": "It tried this task {n} time in the last {span} and none left a PR. The task status never changed.",
        "spin_s3_detail.other": "It tried this task {n} times in the last {span} and none left a PR. The task status never changed.",
        "spin_s3_owner": "Counting started when you last replied.",
        "spin_s3_status": "Counting started at the last status change.",
        "spin_evidence": "Evidence: {text}",
        "spin_ev_s1.one": "started by its schedule {n} time in the last {span}",
        "spin_ev_s1.other": "started by its schedule {n} times in the last {span}",
        "spin_ev_s1_last": "last change on its tasks {ago}",
        "spin_ev_s1_none": "no change recorded on its tasks",
        "spin_ev_s2.one": "the last run failed",
        "spin_ev_s2.other": "the last {n} runs all failed",
        "spin_ev_error": "latest error: {error}",
        "spin_ev_s3.one": "{n} finished attempt in the last {span}, no PR, no status change",
        "spin_ev_s3.other": "{n} finished attempts in the last {span}, no PR, no status change",
        "spin_more": "Details",
        "more_aria": "{label}: {bot}",
        # the bot panel
        "panel_close": "Close",
        "panel_spin_h": "Spin check",
        "panel_dir_h": "Direction",
        "panel_hist_h": "Last {days} days",
        "panel_stale": "Orca could not be read just now, so this may be out of date.",
        "spin_ok_plain": "Not spinning: no rule matches.",
        "spin_ok_why": "Not spinning: {why}.",
        "spin_why_bot_paused": "the bot is paused",
        "spin_why_needs_you": "it is waiting on your answer",
        "spin_why_watching": "it is waiting and a scheduled check is watching",
        "spin_why_owner_paused": "you paused some of its work",
        "spin_why_live_worker": "it is being worked on right now",
        "dir_purpose": "What it is for",
        "dir_now": "Working on now",
        "dir_done_means": "Done means",
        "dir_unset": "Not set in Orca",
        "dir_hidden": "Hidden on a redacted page",
        "dir_none_now": "Nothing in progress",
        "dir_repos.one": "Its last finished task with a PR touched: {list}.",
        "dir_repos.other": "Its last {n} finished tasks with a PR touched: {list}.",
        "dir_repos_none": "No finished task with a PR yet, so there is no repo pattern.",
        "repo_ref_redacted": "repo #{n}",
        "hist_sum": "{done} done, {canceled} canceled",
        "hist_empty": "No tasks finished or canceled in the last {days} days.",
        "hist_more.one": "+{n} older task not shown",
        "hist_more.other": "+{n} older tasks not shown",
        "out_done": "Done", "out_canceled": "Canceled",
        "hist_reason": "Reason: {text}",
        "hist_took": "took {span}",
        "hist_pr": "PR {ref}",
        "hist_pr_state": "{pr} · {state}",
        "hist_pr_note": "PR states are as last seen by Orca.",
        "pr_hidden": "(hidden)",
        "pr_state_open": "open", "pr_state_merged": "merged", "pr_state_closed": "closed", "pr_state_draft": "draft",
        # levels
        "lvl_act": "Act", "lvl_warn": "Watch", "lvl_ok": "On track",
        "tip_lvl_act": "Red: you need to do something (answer, decide, or nudge a bot).",
        "tip_lvl_warn": "Yellow: a bot looks stuck. Worth a look, but nobody is waiting on you.",
        "tip_lvl_ok": "No red or yellow signal for this bot.",
        # office desk card
        "col_last": "Last update",
        "col_inprog": "In progress", "col_waiting": "Waiting",
        "col_planned": "Not started", "col_helpers": "Helpers working",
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
        "why_needs_you": "A question is waiting for your answer",
        "why_decided_idle": "You decided {decided} ago; no progress for {quiet} since",
        "why_mutual_wait": "Waiting on {b} for {span}, but {b} has no matching task",
        "why_stalled_worker.one": "{n} helper is working, but there is no update for {span}",
        "why_stalled_worker.other": "{n} helpers are working, but there is no update for {span}",
        "why_spinning": "Marked in progress, but no helper is on it; no update for {span}",
        "why_spinning_lost": "The last helper ended without reporting back; no update for {span}",
        "why_stale_planned": "Planned {span} ago and not started",
        "why_long_wait": "Waiting with no update for {span}, and no scheduled check to wake it",
        "why_failed_run.one": "Failed once in the last {h} h",
        "why_failed_run.other": "Failed {n} times in the last {h} h",
        "tip_needs_you": "The task is in Needs you: the bot asked you something and is waiting for the answer.",
        "tip_decided_idle": "You answered this task's question (or the task was created from your decision), and the bot has made no progress for more than {h} hours since. Only Planned or In progress tasks with no helper working count.",
        "tip_mutual_wait": "Bot A is Waiting and its note names bot B, nothing is scheduled to wake A, and B has no open task with the same task number or MR/issue code. After {h} hours this counts as stuck.",
        "tip_stalled_worker": "A helper is working on the task, but the task has had no update for more than {h} hours. The helper may be stuck or not reporting.",
        "tip_failed_run": "A scheduled task ended with an error in the last {h} hours. Still running is not an error.",
        "tip_spinning": "The task says In progress, but no helper is working on it and it has had no update for more than {h} hours.",
        "tip_stale_planned": "Planned with no update for more than {h} hours.",
        "tip_long_wait": "Waiting with no update for more than {h} hours, and no enabled schedule is linked to wake it.",
        # blockers
        "blks_you": "needs you {n}", "blks_human": "waiting review {n}", "blks_bot": "waiting on bot {n}",
        "blks_external": "waiting outside {n}", "blks_idle": "nobody on it {n}", "blks_working": "working {n}",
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
    },
    "zh-TW": {
        "html_lang": "zh-Hant", "default_title": "Bot 團隊監控",
        "lang_name": "中文", "lang_switch": "語言",
        "item_ref": "工作 {n}", "item_ref_redacted": "工作 #{n}", "schedule_ref_redacted": "定時工作 #{n}",
        "tab_office": "辦公室",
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
        "answer_act.one": "有 {n} 件事要你處理", "answer_act.other": "有 {n} 件事要你處理",
        "answer_none": "沒有要你處理的事",
        "answer_sub_act": "最久的已經等了 {age}，從最上面開始。要留意 {warn} 件，今天完成 {done} 件。",
        "answer_sub_calm": "要留意 {warn} 件，今天完成 {done} 件。",
        "acts_aria": "要你處理的事，等最久的在最上面",
        "verb_answer": "回答", "verb_nudge": "催一下", "verb_unblock": "解除卡住",
        "verb_open": "{verb}：打開{w}的連結",
        "verb_copy": "{verb}：複製{w}的 Orca 指令",
        "verb_hidden": "遮蔽模式不顯示連結與指令",
        "verb_copy_label": "{verb}：複製指令",
        "copied": "已複製 {cmd}，貼到終端機執行就能打開{w}。",
        "copy_failed": "無法自動複製。請把這行貼到終端機執行，打開{w}：{cmd}",
        "made_ago": "這個頁面是 {ago}產生的",
        "sec_attention": "要留意（{n}）",
        "sec_done": "今天完成（{n}）",
        "sec_team": "團隊",
        "team_empty": "沒有可顯示的 bot。請檢查 Orca 的 bot 清單或設定。",
        "team_none": "沒有未完成的工作",
        "team_counts": "未完成 {n} 件，今天完成 {done} 件",
        "st_act": "要你處理", "st_warn": "要留意", "st_working": "在做事", "st_waiting": "在等", "st_idle": "沒工作",
        "footer_how": "每張卡片都用一行寫出原因，完整規則見 README。",
        "footer_history": "時間軸",
        "view_back": "回到收件匣",
        "span_min.one": "{n} 分鐘", "span_min.other": "{n} 分鐘",
        "span_hour.one": "{n} 小時", "span_hour.other": "{n} 小時",
        "span_day.one": "{n} 天", "span_day.other": "{n} 天",
        "span_month.one": "{n} 個月", "span_month.other": "{n} 個月",
        "span_year.one": "{n} 年", "span_year.other": "{n} 年",
        "ago_fmt": "{span}前",
        "made_old": "這個頁面是 {ago}產生的，內容可能已經過時，請重新執行 monitor。",
        "list_sep": "、",
        "sec_spin.one": "空轉（{n}）", "sec_spin.other": "空轉（{n}）",
        "spin_intro": "這些 bot 一直在花力氣，但什麼都沒有變。",
        "answer_spin.one": "有 {n} 個 bot 在空轉", "answer_spin.other": "有 {n} 個 bot 在空轉",
        "spin_flag": "空轉中",
        "spin_rule_s1": "排程一直叫醒它，但什麼都沒變",
        "spin_rule_s2": "同樣的失敗一再重複",
        "spin_rule_s3": "同一件工作一試再試，沒有進度",
        "spin_for": "已持續 {span}",
        "spin_s1_detail.one": "最近 {span}內，排程啟動了它 {n} 次，{bot} 的工作都沒有變化。",
        "spin_s1_detail.other": "最近 {span}內，排程啟動了它 {n} 次，{bot} 的工作都沒有變化。",
        "spin_s2_detail.one": "最近一次執行失敗，是 {ago}的事。",
        "spin_s2_detail.other": "連續失敗 {n} 次，最近一次在 {ago}。",
        "spin_s3_detail.one": "最近 {span}內試了 {n} 次，都沒有留下 PR，工作的狀態也沒變。",
        "spin_s3_detail.other": "最近 {span}內試了 {n} 次，都沒有留下 PR，工作的狀態也沒變。",
        "spin_s3_owner": "從你上次回覆之後開始算。",
        "spin_s3_status": "從上次狀態改變之後開始算。",
        "spin_evidence": "依據：{text}",
        "spin_ev_s1.one": "最近 {span}內被排程啟動 {n} 次",
        "spin_ev_s1.other": "最近 {span}內被排程啟動 {n} 次",
        "spin_ev_s1_last": "它的工作上次變動是 {ago}",
        "spin_ev_s1_none": "它的工作都沒有變動紀錄",
        "spin_ev_s2.one": "最近一次執行失敗",
        "spin_ev_s2.other": "最近 {n} 次執行全部失敗",
        "spin_ev_error": "最新的錯誤：{error}",
        "spin_ev_s3.one": "最近 {span}內結束了 {n} 次嘗試，沒有 PR，狀態沒變",
        "spin_ev_s3.other": "最近 {span}內結束了 {n} 次嘗試，沒有 PR，狀態沒變",
        "spin_more": "詳情",
        "more_aria": "{label}：{bot}",
        "panel_close": "關閉",
        "panel_spin_h": "空轉檢查",
        "panel_dir_h": "方向",
        "panel_hist_h": "最近 {days} 天",
        "panel_stale": "剛才讀不到 Orca，這裡的內容可能已經過時。",
        "spin_ok_plain": "沒有空轉：沒有符合任何一條規則。",
        "spin_ok_why": "沒有空轉：{why}。",
        "spin_why_bot_paused": "這個 bot 已暫停",
        "spin_why_needs_you": "它在等你回答",
        "spin_why_watching": "它在等，而且有定時檢查在看著",
        "spin_why_owner_paused": "你暫停了它的部分工作",
        "spin_why_live_worker": "現在正在處理中",
        "dir_purpose": "這個 bot 負責",
        "dir_now": "現在在做",
        "dir_done_means": "完成的定義",
        "dir_unset": "Orca 沒有記載",
        "dir_hidden": "遮蔽模式不顯示",
        "dir_none_now": "目前沒有進行中的工作",
        "dir_repos.one": "最近完成且有 PR 的工作，動到：{list}。",
        "dir_repos.other": "最近完成且有 PR 的 {n} 件工作，動到：{list}。",
        "dir_repos_none": "還沒有完成且附 PR 的工作，看不出集中在哪個 repo。",
        "repo_ref_redacted": "repo #{n}",
        "hist_sum": "完成 {done}、取消 {canceled}",
        "hist_empty": "最近 {days} 天沒有完成或取消的工作。",
        "hist_more.one": "另有 {n} 件更早的沒有列出",
        "hist_more.other": "另有 {n} 件更早的沒有列出",
        "out_done": "完成", "out_canceled": "取消",
        "hist_reason": "原因：{text}",
        "hist_took": "花了 {span}",
        "hist_pr": "PR {ref}",
        "hist_pr_state": "{pr} · {state}",
        "hist_pr_note": "PR 的狀態是 Orca 最後看到的。",
        "pr_hidden": "（已隱藏）",
        "pr_state_open": "開啟中", "pr_state_merged": "已合併", "pr_state_closed": "已關閉", "pr_state_draft": "草稿",
        "lvl_act": "要處理", "lvl_warn": "注意", "lvl_ok": "順利",
        "tip_lvl_act": "紅色：要你出手（回答、拍板，或去催某個 bot）。",
        "tip_lvl_warn": "黃色：某個 bot 看起來卡住了，值得看一眼，但沒有在等你。",
        "tip_lvl_ok": "這個 bot 沒有紅色或黃色訊號。",
        "col_last": "最後更新",
        "col_inprog": "進行中", "col_waiting": "等待",
        "col_planned": "排了還沒開始", "col_helpers": "正在做事的分身",
        "paused": "已暫停",
        "sig_needs_you": "有問題等你回答",
        "sig_decided_idle": "你拍板了但 bot 還沒動",
        "sig_mutual_wait": "互等、對方沒接",
        "sig_stalled_worker": "分身疑似卡住",
        "sig_failed_run": "定時工作出錯",
        "sig_spinning": "標進行中但沒人在做",
        "sig_stale_planned": "排了但還沒開始",
        "sig_long_wait": "等待超過 {d} 天",
        "why_needs_you": "有問題在等你回答",
        "why_decided_idle": "你 {decided}前拍板，之後 {quiet}沒有新進展",
        "why_mutual_wait": "在等 {b} 已 {span}，但 {b} 沒有對應的工作",
        "why_stalled_worker.one": "有 {n} 個分身在做，但 {span}沒有更新",
        "why_stalled_worker.other": "有 {n} 個分身在做，但 {span}沒有更新",
        "why_spinning": "標進行中，但沒有分身在做，{span}沒有更新",
        "why_spinning_lost": "上次派出的分身沒回報就結束了，{span}沒有更新",
        "why_stale_planned": "排了 {span}還沒開始",
        "why_long_wait": "等了 {span}沒有更新，也沒有排定時檢查來叫醒它",
        "why_failed_run.one": "近 {h} 小時出錯一次",
        "why_failed_run.other": "近 {h} 小時出錯 {n} 次",
        "tip_needs_you": "工作狀態是「等你」：bot 問了你問題，在等答案。",
        "tip_decided_idle": "你回答過這件工作的問題（或這件工作是依你的決定開的），之後超過 {h} 小時 bot 沒有任何新進展。只看排了還沒開始或進行中、而且沒有分身在做的工作。",
        "tip_mutual_wait": "A bot 在等待，等待說明提到 B bot，A 沒有設定時檢查叫醒自己，而 B 手上沒有同一個工作編號或同一個 MR／issue 代號的未完成工作。等超過 {h} 小時就算卡住。",
        "tip_stalled_worker": "有分身在做這件工作，但工作超過 {h} 小時沒有更新，分身可能卡住或沒回報。",
        "tip_failed_run": "近 {h} 小時內有定時工作以錯誤結束。還在執行中不算錯誤。",
        "tip_spinning": "工作標進行中，但沒有分身在做，而且超過 {h} 小時沒有更新。",
        "tip_stale_planned": "排了還沒開始，超過 {h} 小時沒有更新。",
        "tip_long_wait": "等待中超過 {h} 小時沒有更新，也沒有連結啟用中的定時檢查來叫醒它。",
        "blks_you": "等你 {n}", "blks_human": "等審查 {n}", "blks_bot": "等其他 bot {n}",
        "blks_external": "等外部 {n}", "blks_idle": "沒人在做 {n}", "blks_working": "在做 {n}",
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
_NOT_PROSE = ("html_lang", "lang_name", "never")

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
        if isinstance(n, str):
            n = n.strip()  # " 12 " is task 12, not "task  12 "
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
