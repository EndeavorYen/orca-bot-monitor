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
        # The one button on a card says what it does: open a link, or copy a command (to open the chat that owns the
        # item, to message its bot, or only to view it). Nothing here writes to Orca. Each `act_copy_*` is the button,
        # `act_aria_*` its tooltip (what is copied), `act_hint_*` what to do with it (the note after the click).
        "act_view": "View item", "act_nudge": "Nudge", "act_unblock": "Unblock", "act_link": "Open link",
        "act_open_chat": "Open chat", "act_none": "No action available",
        "act_none_tip": "This card has no chat, link or task number to act on",
        "act_copy_chat": "Copy \"open chat\" command",
        "act_aria_chat": "Copies a command that switches Orca to the chat that owns {w}; it does not answer",
        "act_hint_chat": "Paste it into a terminal and press Enter: Orca switches to the chat that owns {w}. "
                         "Write your answer there; this command does not answer.",
        "act_copy_nudge": "Nudge {bot}: copy command",
        "act_aria_nudge": "Copies a command that asks {bot}, who owns {w}, for a status check; nothing is sent until you run it",
        "act_hint_nudge": "Paste it into a terminal, replace <your message> with your text in single quotes (double quotes "
                          "in cmd.exe), then press Enter to send it to {bot}, who owns {w}. Left as it is, the command "
                          "errors on purpose and sends nothing.",
        "act_copy_unblock": "Unblock: copy command for {bot}",
        "act_aria_unblock": "Copies a command that messages {bot}, the waiting bot that owns {w}; nothing is sent until you run it",
        "act_hint_unblock": "This goes to {bot}, the bot that is waiting and owns {w}. Paste it into a terminal, replace "
                            "<your message> with your text in single quotes (double quotes in cmd.exe), then press Enter. "
                            "Left as it is, the command errors on purpose and sends nothing.",
        "act_copy_view": "No chat found: copy view command",
        "act_aria_view": "Copies a command that only prints {w} in a terminal; no chat was found for it",
        "act_hint_view": "Paste it into a terminal: it only prints {w} and cannot answer. No chat was found: look for {w} "
                         "under {bot} in Orca.",
        "act_where": "No chat found for this task. In Orca, look for {w} under {bot}.",
        "act_copy_view_msg": "Can't message {bot}: copy view command",
        "act_aria_view_msg": "Copies a command that only prints {w} in a terminal; {bot} has no name or id that is safe in a command",
        "act_hint_view_msg": "Paste it into a terminal: it only prints {w} and sends no message to {bot}.",
        "act_aria_link": "Opens the page linked to {w} in your browser",
        "act_hint_link": "Opens the page linked to {w} in your browser.",
        "verb_hidden": "Links and commands are hidden on a redacted page",
        "copied": "Copied. {hint}",
        "copy_failed": "Could not copy. {hint} Command: {cmd}",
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
        "spend_link": "Spend and output",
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
        "panel_spend_h": "Spend and output ({days} days)",
        "panel_spend_off": "Spend is not shown in the inbox. What {bot} spent and delivered this week is in the spend statement.",
        "panel_spend_bot": "See {bot} in the statement",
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
        "act_view": "查看工作", "act_nudge": "催一下", "act_unblock": "解除卡住", "act_link": "打開連結",
        "act_open_chat": "打開對話", "act_none": "沒有可用的動作",
        "act_none_tip": "這張卡片沒有對話、連結或工作編號可以操作",
        "act_copy_chat": "複製「打開對話」指令",
        "act_aria_chat": "複製一行指令，貼到終端機執行後 Orca 會切到負責{w} 的對話；它不會回答",
        "act_hint_chat": "貼到終端機按 Enter，Orca 會切到負責{w} 的對話。請在那裡寫下答案，這個指令本身不會回答。",
        "act_copy_nudge": "催 {bot}：複製指令",
        "act_aria_nudge": "複製一行指令，用來請負責{w} 的 {bot} 回報進度；你執行之前不會送出任何東西",
        "act_hint_nudge": "貼到終端機，把 <your message> 換成你要說的話（bash、PowerShell 用單引號，cmd.exe 用雙引號），"
                          "按 Enter 才會傳給負責{w} 的 {bot}。沒換的話指令會故意出錯，不會送出任何東西。",
        "act_copy_unblock": "解除卡住：複製給 {bot} 的指令",
        "act_aria_unblock": "複製一行指令，用來傳訊息給正在等的 {bot}（它負責{w}）；你執行之前不會送出任何東西",
        "act_hint_unblock": "訊息會傳給正在等的 {bot}，它負責{w}。貼到終端機，把 <your message> 換成你要說的話"
                            "（bash、PowerShell 用單引號，cmd.exe 用雙引號），按 Enter。沒換的話指令會故意出錯，"
                            "不會送出任何東西。",
        "act_copy_view": "找不到對話：複製查看指令",
        "act_aria_view": "複製一行指令，只會在終端機印出{w}；找不到它的對話",
        "act_hint_view": "貼到終端機：它只會印出{w}，不能回答。找不到對話：請在 Orca 的 {bot} 底下自己找{w}。",
        "act_where": "找不到這個工作的對話。請在 Orca 的 {bot} 底下找{w}。",
        "act_copy_view_msg": "無法傳訊息給 {bot}：複製查看指令",
        "act_aria_view_msg": "複製一行指令，只會在終端機印出{w}；{bot} 沒有能安全放進指令的名稱或 id",
        "act_hint_view_msg": "貼到終端機：它只會印出{w}，不會傳訊息給 {bot}。",
        "act_aria_link": "在瀏覽器打開{w} 的連結頁面",
        "act_hint_link": "在瀏覽器打開{w} 連結的頁面。",
        "verb_hidden": "遮蔽模式不顯示連結與指令",
        "copied": "已複製。{hint}",
        "copy_failed": "無法自動複製。{hint}指令：{cmd}",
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
        "spend_link": "花費與產出",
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
        "panel_spend_h": "花費與產出（{days} 天）",
        "panel_spend_off": "收件匣不顯示花費。{bot} 這週花了多少、交出什麼，在週報裡。",
        "panel_spend_bot": "在週報看 {bot}",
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


# The spend statement (botmonitor/statement.py, design manager-view §5 option B). Its own table, so
# the inbox's "no unused keys" check stays about the inbox. Same rules: plain words, no ids, nothing
# falls back to another language. The five label names can be reworded in the config
# (``spend_wording``); the rules and evidence behind them cannot (design §3.5, D7).
SPEND_STRINGS = {
    "en": {
        "html_lang": "en",
        "page_title": "Spend and output",
        "back": "Back to the inbox",
        "period_7d": "Last 7 days", "period_30d": "Last 30 days", "period_aria": "Period",
        "generated": "Updated {time}",
        "demo": "Demo data and a made-up demo price table",
        "redacted": "Redacted: task titles and notes are hidden",
        # headline
        "head_spent": "≈ {money} spent, {n} delivered",
        "head_tokens": "Used {tokens} tokens, delivered {n}",
        "head_none": "No spend this period",
        "range": "{start} → {end}",
        "estimate": "An estimate at API prices, not a bill. Price table as of {date}.",
        "estimate_no_date": "An estimate at API prices, not a bill. The price table has no date.",
        "prices_stale": "The price table is more than 90 days old ({date}). Update it in the config.",
        "prices_none": "No price table, so this shows tokens, not money. Add prices to the config to see money.",
        "unpriced": "{tokens} tokens use a model the price table does not list; they are left out of the money, not counted as 0.",
        "off": "Token reading is off, so there is nothing to show. Turn on \"usage\" in the config.",
        "error": "The statement could not be built this time. The inbox is not affected.",
        "waiting": "Reading token logs and Orca. This page fills in by itself.",
        "collecting_note": "Still reading: {what}. The numbers below are not final.",
        "collecting_closers.one": "who closed {n} task", "collecting_closers.other": "who closed {n} tasks",
        "collecting_lookups.one": "{n} helper's folder", "collecting_lookups.other": "{n} helpers' folders",
        "collecting_logs.one": "{n} log file", "collecting_logs.other": "{n} log files",
        # KPIs
        "kpi_aria": "Key numbers",
        "kpi_per_delivery": "Cost per delivered task",
        "kpi_per_delivery_tokens": "Tokens per delivered task",
        "kpi_per_delivery_none": "Nothing delivered",
        "first_look": "Worth a look first: {what}",
        "kpi_spinning": "Spinning",
        "kpi_waiting": "Spent on work waiting on you",
        "kpi_coverage": "{pct}% of tokens tied to a bot",
        "kpi_not_evaluated": "Not checked",
        "kpi_partial": "Partly checked: {why}",
        "low_coverage": "Low coverage: only {pct}% of tokens could be tied to a bot (below {min}%). The rest is not in any bot's numbers.",
        "all_unattributed": "None of the tokens could be tied to a bot, so there is no per-bot ledger and nothing to compare.",
        # where the money went
        "where_h": "Where the money went",
        "where_h_tokens": "Where the tokens went",
        "bar_aria": "Spend by what it bought",
        "bucket_not_evaluated": "not checked: {why}",
        "bucket_partial": "partly checked: {why}",
        "b_delivered": "Delivered",
        "b_spinning": "Spinning",
        "b_canceled_by_bot": "Canceled by the bot",
        "b_direction_changed": "You canceled (direction changed)",
        "b_canceled_unknown": "Canceled, by whom unknown",
        "b_waiting_on_you": "Waiting on you",
        "b_done_without_evidence": "Said done, nothing to check",
        "b_in_progress_with_progress": "In progress, moving",
        "b_in_progress_no_progress": "In progress, not moving",
        "b_progress_unknown": "Cannot tell if it moved",
        "b_item_unknown": "Task not in the list",
        "b_unattributed": "Not tied to a bot",
        "waste_note": "{money} ({pct}%) went to spinning, canceled-by-the-bot and not-moving work (the bracket under the bar). Grey parts are money the page cannot place; they are not counted as waste.",
        # worth a look
        "look_h.one": "{n} thing worth a look", "look_h.other": "{n} things worth a look",
        "look_none": "Nothing worth a look",
        "look_sub": "Evidence only, no verdict. Open one to decide for yourself.",
        "look_30d": "30 days",
        "label_busy_no_progress": "Busy, no progress",
        "label_done_without_evidence": "Said done, nothing to check",
        "label_cost_no_delivery": "Cost, no delivery",
        "label_overlap": "Overlap with another bot",
        "label_no_work": "No work in 30 days",
        "spent_tokens": "{tokens} tokens",
        "open_bot": "{bot} details",
        "open_bot_aria": "Bot details for {bot}",
        "open_pr": "Open the PR",
        "copy_task": "Copy the command to view {w}",
        "copy_task_aria": "Copy the Orca command that shows {w}",
        "copied": "Copied {cmd}. Paste it into a terminal to view {w}.",
        "copy_failed": "Could not copy. Paste this into a terminal to view {w}: {cmd}",
        "ev_cost_multiple": "Spent {money} on this task in the period, {x}× the bot's median per task",
        "ev_tokens_multiple": "Spent {money} on this task in the period. Some of the bot's spend has no price, so this is weighed in tokens: {tokens} tokens, {x}× the bot's median per task",
        "ev_dispatches": "{n} helpers sent since {since}",
        "ev_dispatches_reset": "{n} helpers sent since you last touched it ({since})",
        "ev_no_status": "No status change since the first helper",
        "ev_no_links": "No new PR, URL or file link",
        "ev_no_commits.one": "No new commit in its folder", "ev_no_commits.other": "No new commit in its {n} folders",
        "ev_skipped_role": "Links and commits not looked at: you set this bot up for research or review",
        "ev_closed_by": "Closed as done by the bot, with no PR, URL or file link",
        "ev_no_commit_since": "No commit in its folder since the first helper",
        "ev_done_means": "Done means: {text}",
        "ev_close_note": "Closing note: {text}",
        "ev_notes_hidden": "Done means and closing note are hidden on a redacted page",
        "ev_no_done_means": "No \"done means\" was written for this task",
        "ev_cost_no_delivery": "Spent {money} in 30 days, delivered nothing with something to check",
        "ev_overlap_pr": "Both linked to {pr}",
        "ev_overlap_worktree": "Helpers of both worked in the same folder at the same time",
        "ev_no_work": "No task and no real wake-up in 30 days",
        "ev_idle_free": "An idle seat costs nothing (a skipped check does not wake the bot)",
        "pr_hidden": "the same PR",
        # checked, not flagged
        "checked_h": "Looked at, not listed",
        "checked_sub": "Why something with spend is not on the list above.",
        "checked_none": "Nothing was set aside.",
        "not_eval_h": "Not checked this time",
        "not_eval_sub": "These could not be checked. Not checked is not the same as clean.",
        "not_eval_row": "{label}: {why}",
        "label_spinning": "Spinning",
        "label_canceled_split": "Who canceled a task",
        "why_needs_you": "the task is waiting on your answer",
        "why_owner_paused": "you paused or snoozed the task",
        "why_bot_paused": "the bot is paused",
        "why_watching": "it is watching something on purpose",
        "why_live_single_dispatch": "one helper is still running, so it is a long task, not a repeat",
        "why_events_unavailable": "its status history could not be read",
        "why_link_time_unknown": "when a link was added is unknown, so \"no new link\" cannot be shown",
        "why_git_unavailable": "the git history of its folder could not be read",
        "why_new_commit": "there is a new commit in its folder",
        "why_role_research": "you set this bot up for research or review, where no PR is normal",
        "why_closed_by_owner": "you closed it yourself",
        "why_closer_unverifiable": "who closed it is unknown",
        "why_commits_found": "there are commits in its folder",
        "why_bot_age_unverifiable": "how long the bot has existed is unknown",
        "why_bot_new": "the bot is less than 30 days old",
        "why_waiting_on_you": "some of its tasks wait on you ({money} held up)",
        "why_waiting_on_you_tokens": "some of its tasks wait on you",
        "why_delivery_history_incomplete": "closed tasks are listed only for the last {days} days",
        "why_spend_history_incomplete": "token logs were read only for the last {days} days",
        "why_runs_history_incomplete": "scheduled checks are listed only for the last {days} days",
        "why_handoff_unverifiable": "there is no list of formal hand-offs between bots",
        "why_formal_handoff": "they handed the work over formally",
        "why_unknown": "no reason given",
        "ne_git_source_unavailable": "git history cannot be read here",
        "ne_events_unavailable": "task status histories could not be read",
        "ne_closer_events_pending": "still reading who closed some tasks",
        "ne_closer_events_unavailable": "who closed a task cannot be read",
        "ne_delivery_history_incomplete": "closed tasks are not listed for 30 days yet",
        "ne_spend_history_incomplete": "token logs are not read for 30 days yet",
        "ne_bot_age_unverifiable": "how long each bot has existed is unknown",
        "ne_handoff_source_unavailable": "there is no list of formal hand-offs between bots",
        "ne_runs_history_incomplete": "scheduled checks are listed only for 7 days",
        "ne_spin_source_unavailable": "the spinning rules did not run",
        "ne_s1_watch_unmatched": "a watched schedule cannot be tied to its runs",
        "ne_s3_events_unavailable": "some task histories could not be read",
        "ne_unknown": "the reason is not known",
        # ledger
        "ledger_h": "Each bot",
        "ledger_sub": "Sorted by spend. No scores and no ranks: read each row on its own. “Where it went” uses the colours of the bar above.",
        "col_bot": "Bot", "col_spend": "Spend", "col_out": "Delivered", "col_split": "Where it went", "col_open": "Still open",
        "open_line": "{open} open · {canceled} canceled",
        "role_research": "research",
        "no_spend": "—",
        "foot": "Activity (tokens, helpers, commits) is never counted as output.",
        "collecting_tag": "Numbers still filling in",
        "head_unpriced": "+ {tokens} tokens unpriced",
        "delivered_parts": "{n} delivered = {parts}",
        "part_plus": " + ",
        "part_merged": "{n} merged",
        "part_linked": "{n} with a PR or link, not merged",
        "part_research": "{n} said done by a research bot",
        "delivered_basis": "As Orca last saw them",
        "prices_cover_none": "The price table lists none of the models used in this period, so this shows tokens, not money. Add those models to the price table to see money.",
        "unpriced_only": "Unpriced ({tokens} tokens)",
        "unpriced_plus": "{money} + {tokens} tokens unpriced",
        "kpi_per_delivery_note": "The headline's spend ÷ tasks delivered",
        "kpi_unpriced_left_out": " (unpriced tokens left out)",
        "kpi_waste": "Spend worth a look",
        "kpi_waste_share": "{pct}% of the headline. ",
        "kpi_waste_note": "Spinning, canceled by the bot, in progress but not moving",
        "kpi_waste_missing": "; not checked: {what}",
        "list_sep": ", ",
        "who_sep": ": ",
        "where_total": "Total {amount}, the same as the headline",
        "waste_brace": "Worth a look: {pct}%",
        "unattr_line": "Not tied to a bot: {amount} ({pct}%)",
        "look_none_unchecked.one": "Nothing found worth a look, but {n} check could not run this time (see below)",
        "look_none_unchecked.other": "Nothing found worth a look, but {n} checks could not run this time (see below)",
        "look_none_all": "Cannot tell what is worth a look: none of the checks could run this time",
        "look_30d_count.one": "{n} of them comes from the 30-day checks.",
        "look_30d_count.other": "{n} of them come from the 30-day checks.",
        "spend_banner": "The spend statement flagged “{label}”: {what}. The spinning check in this panel is a different check: it looks at failed schedules, not at spend.",
        "checked_row.one": "“{label}” not listed for {n} task, because {why}",
        "checked_row.other": "“{label}” not listed for {n} tasks, because {why}",
        "out_merged": "{n} merged",
        "out_linked": "{n} with a PR or link",
        "out_research": "{n} said done (research, counted)",
        "out_said": "{n} said done, nothing to check",
        "out_none": "Nothing delivered",
        "error_stale": "The last update failed, so these numbers may be out of date. Trying again.",
        "tokens_k": "{n}k", "tokens_m": "{n}M",
    },
    "zh-TW": {
        "html_lang": "zh-Hant",
        "page_title": "花費與產出",
        "back": "回收件匣",
        "period_7d": "最近 7 天", "period_30d": "最近 30 天", "period_aria": "期間",
        "generated": "更新於 {time}",
        "demo": "示範資料與虛構的示範價格表",
        "redacted": "已遮蔽：工作標題與說明不顯示",
        "head_spent": "估計花了 {money}，交付 {n} 件",
        "head_tokens": "用了 {tokens} token，交付 {n} 件",
        "head_none": "這段期間沒有花費",
        "range": "{start} → {end}",
        "estimate": "以 API 價格估算，不是帳單。價格表日期 {date}。",
        "estimate_no_date": "以 API 價格估算，不是帳單。價格表沒有日期。",
        "prices_stale": "價格表已超過 90 天（{date}），請到設定檔更新。",
        "prices_none": "沒有價格表，所以只顯示 token，不顯示金額。在設定檔加上價格表就會顯示金額。",
        "unpriced": "有 {tokens} token 用的 model 不在價格表上；它們不算進金額，也不當成 0。",
        "off": "token 讀取已關閉，沒有東西可以顯示。請在設定檔開啟「usage」。",
        "error": "這次無法產生週報。收件匣不受影響。",
        "waiting": "正在讀 token 紀錄與 Orca，這頁會自己更新。",
        "collecting_note": "還在讀：{what}。下面的數字還不是最終的。",
        "collecting_closers.other": "{n} 件工作是誰結案的",
        "collecting_lookups.other": "{n} 個分身的資料夾",
        "collecting_logs.other": "{n} 個紀錄檔",
        "kpi_aria": "重點數字",
        "kpi_per_delivery": "每件交付的成本",
        "kpi_per_delivery_tokens": "每件交付的 token",
        "kpi_per_delivery_none": "沒有交付",
        "first_look": "最先值得看：{what}",
        "kpi_spinning": "空轉",
        "kpi_waiting": "卡在你這裡的工作已花",
        "kpi_coverage": "{pct}% 的 token 能對到 bot",
        "kpi_not_evaluated": "沒有檢查",
        "kpi_partial": "只檢查了一部分：{why}",
        "low_coverage": "覆蓋率偏低：只有 {pct}% 的 token 能對到 bot（低於 {min}%）。其餘的不在任何 bot 的數字裡。",
        "all_unattributed": "沒有任何 token 能對到 bot，所以沒有每個 bot 的帳本，也沒有可比較的東西。",
        "where_h": "錢花到哪裡",
        "where_h_tokens": "token 用在哪裡",
        "bar_aria": "花費依換到什麼分段",
        "bucket_not_evaluated": "沒有檢查：{why}",
        "bucket_partial": "只檢查了一部分：{why}",
        "b_delivered": "已交付",
        "b_spinning": "空轉",
        "b_canceled_by_bot": "bot 自己取消",
        "b_direction_changed": "你取消的（方向改變）",
        "b_canceled_unknown": "已取消，不知道是誰",
        "b_waiting_on_you": "在等你",
        "b_done_without_evidence": "說完成、沒東西可查",
        "b_in_progress_with_progress": "進行中、有進度",
        "b_in_progress_no_progress": "進行中、沒進度",
        "b_progress_unknown": "看不出有沒有進度",
        "b_item_unknown": "工作不在清單裡",
        "b_unattributed": "對不到 bot 的花費",
        "waste_note": "{money}（{pct}%）花在空轉、bot 自己取消、沒進度的工作上（長條下的括號）。灰色是頁面無法判斷的部分，不算浪費。",
        "look_h.other": "有 {n} 件值得看一下",
        "look_none": "沒有值得看一下的事",
        "look_sub": "只列證據，不下結論；打開看完再決定。",
        "look_30d": "30 天",
        "label_busy_no_progress": "很忙、沒進度",
        "label_done_without_evidence": "說完成、沒東西可查",
        "label_cost_no_delivery": "有花費、沒交付",
        "label_overlap": "和別的 bot 重疊",
        "label_no_work": "30 天沒工作",
        "spent_tokens": "{tokens} token",
        "open_bot": "{bot} 詳情",
        "open_bot_aria": "{bot} 的 bot 詳情",
        "open_pr": "打開 PR",
        "copy_task": "複製「查看{w}」指令",
        "copy_task_aria": "複製顯示{w} 的 Orca 指令",
        "copied": "已複製 {cmd}。貼到終端機就能查看{w}。",
        "copy_failed": "無法複製。請把這段貼到終端機查看{w}：{cmd}",
        "ev_cost_multiple": "這段期間在這件工作花了 {money}，是這個 bot 每件工作中位數的 {x} 倍",
        "ev_tokens_multiple": "這段期間在這件工作花了 {money}。這個 bot 有部分花費未定價，所以改用 token 計算：{tokens} token，是這個 bot 每件工作中位數的 {x} 倍",
        "ev_dispatches": "從 {since} 起派了 {n} 次分身",
        "ev_dispatches_reset": "從你上次動它（{since}）起派了 {n} 次分身",
        "ev_no_status": "從第一次派分身到現在，狀態沒變過",
        "ev_no_links": "沒有新增 PR、URL 或檔案連結",
        "ev_no_commits.other": "它的 {n} 個資料夾沒有新 commit",
        "ev_skipped_role": "不看連結與 commit：你把這個 bot 設成研究或 review 型",
        "ev_closed_by": "bot 自己標成完成，但沒有 PR、URL 或檔案連結",
        "ev_no_commit_since": "從第一次派分身起，它的資料夾沒有 commit",
        "ev_done_means": "完成的定義：{text}",
        "ev_close_note": "結案說明：{text}",
        "ev_notes_hidden": "已遮蔽的頁面不顯示完成的定義與結案說明",
        "ev_no_done_means": "這件工作沒有寫「完成的定義」",
        "ev_cost_no_delivery": "30 天內花了 {money}，沒有任何有東西可查的交付",
        "ev_overlap_pr": "兩個都連到 {pr}",
        "ev_overlap_worktree": "兩邊的分身在同一時間用同一個資料夾",
        "ev_no_work": "30 天內沒有工作，也沒有真的被叫醒",
        "ev_idle_free": "閒置不花錢（跳過的定時檢查不會叫醒 bot）",
        "pr_hidden": "同一個 PR",
        "checked_h": "看過了，沒有列出來的原因",
        "checked_sub": "有花費卻沒列在上面的，以及原因。",
        "checked_none": "沒有被排除的項目。",
        "not_eval_h": "這次沒有檢查",
        "not_eval_sub": "這些這次沒辦法檢查。沒有檢查不等於沒問題。",
        "not_eval_row": "{label}：{why}",
        "label_spinning": "空轉",
        "label_canceled_split": "工作是誰取消的",
        "why_needs_you": "這件工作在等你回答",
        "why_owner_paused": "你暫停或延後了這件工作",
        "why_bot_paused": "這個 bot 已暫停",
        "why_watching": "它是刻意在監看某件事",
        "why_live_single_dispatch": "只有一個分身還在跑，是長任務，不是重複",
        "why_events_unavailable": "讀不到它的狀態紀錄",
        "why_link_time_unknown": "不知道連結是什麼時候加的，所以無法證明「沒有新連結」",
        "why_git_unavailable": "讀不到它資料夾的 git 紀錄",
        "why_new_commit": "它的資料夾有新 commit",
        "why_role_research": "你把這個 bot 設成研究或 review 型，沒有 PR 是正常的",
        "why_closed_by_owner": "是你自己結案的",
        "why_closer_unverifiable": "不知道是誰結案的",
        "why_commits_found": "它的資料夾有 commit",
        "why_bot_age_unverifiable": "不知道這個 bot 建立多久",
        "why_bot_new": "這個 bot 建立不到 30 天",
        "why_waiting_on_you": "它有工作在等你（卡住 {money}）",
        "why_waiting_on_you_tokens": "它有工作在等你",
        "why_delivery_history_incomplete": "已結案的工作只列得到最近 {days} 天",
        "why_spend_history_incomplete": "token 紀錄只讀了最近 {days} 天",
        "why_runs_history_incomplete": "定時檢查只列得到最近 {days} 天",
        "why_handoff_unverifiable": "沒有 bot 之間正式交接的清單",
        "why_formal_handoff": "它們之間有正式交接",
        "why_unknown": "沒有寫原因",
        "ne_git_source_unavailable": "這裡讀不到 git 紀錄",
        "ne_events_unavailable": "讀不到工作的狀態紀錄",
        "ne_closer_events_pending": "還在讀部分工作是誰結案的",
        "ne_closer_events_unavailable": "讀不到工作是誰結案的",
        "ne_delivery_history_incomplete": "已結案的工作還列不到 30 天",
        "ne_spend_history_incomplete": "token 紀錄還讀不到 30 天",
        "ne_bot_age_unverifiable": "不知道每個 bot 建立多久",
        "ne_handoff_source_unavailable": "沒有 bot 之間正式交接的清單",
        "ne_runs_history_incomplete": "定時檢查只列得到 7 天",
        "ne_spin_source_unavailable": "空轉規則沒有執行",
        "ne_s1_watch_unmatched": "有一個監看中的定時工作對不到它的執行紀錄",
        "ne_s3_events_unavailable": "有些工作的紀錄讀不到",
        "ne_unknown": "原因不明",
        "ledger_h": "每個 bot",
        "ledger_sub": "依花費排序。沒有分數、沒有名次：每一列各自看。「花在哪」的顏色同上方長條。",
        "col_bot": "Bot", "col_spend": "花費", "col_out": "交付", "col_split": "花在哪", "col_open": "還開著",
        "open_line": "{open} 件未完成 · {canceled} 件取消",
        "role_research": "研究型",
        "no_spend": "—",
        "foot": "活動量（token、分身、commit）永遠不算產出。",
        "collecting_tag": "數字還在補齊",
        "head_unpriced": "+ {tokens} token 未定價",
        "delivered_parts": "交付 {n} 件 = {parts}",
        "part_plus": " + ",
        "part_merged": "{n} 件已 merge",
        "part_linked": "{n} 件有 PR 或連結、還沒 merge",
        "part_research": "{n} 件研究型 bot 回報完成",
        "delivered_basis": "依 Orca 最後的狀態",
        "prices_cover_none": "價格表上沒有這段期間用到的任何 model，所以只顯示 token，不顯示金額。把這些 model 加進價格表就會顯示金額。",
        "unpriced_only": "未定價（{tokens} token）",
        "unpriced_plus": "{money} + {tokens} token 未定價",
        "kpi_per_delivery_note": "標題的總花費 ÷ 交付件數",
        "kpi_unpriced_left_out": "（未定價的 token 不算進去）",
        "kpi_waste": "值得看的花費",
        "kpi_waste_share": "佔標題花費 {pct}%。",
        "kpi_waste_note": "空轉、bot 自己取消、進行中沒進度",
        "kpi_waste_missing": "；沒有檢查：{what}",
        "list_sep": "、",
        "who_sep": "：",
        "where_total": "合計 {amount}，和標題相同",
        "waste_brace": "值得看 {pct}%",
        "unattr_line": "對不到 bot 的花費：{amount}（{pct}%）",
        "look_none_unchecked.other": "沒找到值得看的事，但有 {n} 項這次沒辦法檢查（見下方）",
        "look_none_all": "這次沒辦法判斷哪些值得看：所有檢查都沒辦法執行",
        "look_30d_count.other": "其中 {n} 件是 30 天的。",
        "spend_banner": "週報標出「{label}」：{what}。這個面板裡的空轉檢查是另一種檢查，看的是排程失敗，不是花費。",
        "checked_row.other": "{n} 件「{label}」沒列出，因為{why}",
        "out_merged": "{n} 件已 merge",
        "out_linked": "{n} 件有 PR 或連結",
        "out_research": "{n} 件研究型回報完成（算交付）",
        "out_said": "{n} 件只說完成",
        "out_none": "沒有交付",
        "error_stale": "上一次更新失敗，下面的數字可能是舊的。正在重試。",
        "tokens_k": "{n}k", "tokens_m": "{n}M",
    },
}
# The bot panel's "spend and output" section in the inbox and the plugin's spend tab (M-4), on top of
# SPEND_STRINGS (``panel_strings``). Kept apart so SPEND_STRINGS stays the statement page's own words.
SPEND_PANEL_STRINGS = {
    "en": {
        "panel_open_statement": "Full spend statement",
        "panel_spent": "Spend",
        "panel_out": "Delivered",
        "panel_flags": "Worth a look",
        "panel_flags_n": "Worth a look ({n})",
        "panel_waiting": "Spend is still being read. Check again in a minute.",
        "panel_flags_none": "Nothing worth a look for this bot",
        "panel_flags_none_unchecked": "Nothing found for this bot, but some checks could not run (below)",
        "panel_ne_h": "Not checked this time",
        "panel_open_card": "See it in the statement",
        "panel_open_card_aria": "“{label}” in the spend statement",
        "panel_no_bot": "No spend tied to this bot",
        "panel_estimate": "An estimate at API prices, not a bill",
        "panel_tokens_only": "No price table: tokens, not money",
        "panel_prices_cover_none": "The price table lists none of the models used: tokens, not money",
    },
    "zh-TW": {
        "panel_open_statement": "完整週報",
        "panel_spent": "花費",
        "panel_out": "交付",
        "panel_flags": "值得看",
        "panel_flags_n": "值得看（{n}）",
        "panel_waiting": "花費還在讀取中，過一分鐘再看。",
        "panel_flags_none": "這個 bot 沒有值得看的事",
        "panel_flags_none_unchecked": "這個 bot 沒找到值得看的事，但有些檢查沒辦法執行（見下方）",
        "panel_ne_h": "這次沒有檢查",
        "panel_open_card": "在週報看這件",
        "panel_open_card_aria": "週報裡的「{label}」",
        "panel_no_bot": "沒有對到這個 bot 的花費",
        "panel_estimate": "以 API 價格估算，不是帳單",
        "panel_tokens_only": "沒有價格表：只顯示 token，不顯示金額",
        "panel_prices_cover_none": "價格表上沒有用到的任何 model：只顯示 token，不顯示金額",
    },
}

# Labels the owner may reword in the config (``spend_wording``): {label: {language: text}}.
SPEND_WORDING_KEYS = ("busy_no_progress", "done_without_evidence", "cost_no_delivery", "overlap", "no_work")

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


def spend_strings(lang, wording=None):
    """The spend statement's strings for ``lang`` ("en", "zh-TW" or "pseudo").

    ``wording`` is the config's ``spend_wording``: {label: {language: text}} for the five label
    names in SPEND_WORDING_KEYS. Anything else in it, or a value that is not plain text, is ignored."""
    return _spend_table(lang, wording, (SPEND_STRINGS,))


def panel_strings(lang, wording=None):
    """``spend_strings`` plus SPEND_PANEL_STRINGS: the words of the bot panel's spend section and of
    the ``spend`` block of ``monitor.py --json --spend``."""
    return _spend_table(lang, wording, (SPEND_STRINGS, SPEND_PANEL_STRINGS))


def _spend_table(lang, wording, tables):
    base = DEFAULT_LANGUAGE if lang == PSEUDO else lang
    if base not in SPEND_STRINGS:
        raise ValueError(f"unknown language {lang!r}")
    table = {}
    for source in tables:
        table.update(source[base])
    if isinstance(wording, dict):
        for label in SPEND_WORDING_KEYS:
            mine = wording.get(label)
            text = mine.get(base) if isinstance(mine, dict) else None
            if isinstance(text, str) and text.strip() and "{" not in text:
                table[f"label_{label}"] = " ".join(text.split())[:60]
    if lang == PSEUDO:
        table = {k: v if k in _NOT_PROSE else _pseudo_text(v) for k, v in table.items()}
    return Strings(table, lang)
