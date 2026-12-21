// Made-up demo data: what `python monitor.py --demo --json` prints (its "inbox"). Regenerate, never hand-edit.
import type { Inbox } from '../protocol'

export const demoInbox: Inbox = {
  "schema": 1,
  "now": 1773151200000,
  "count": 3,
  "watch": 5,
  "redacted": false,
  "cards": [
    {
      "kind": "decided_idle",
      "verb": "nudge",
      "bot": "Rigel",
      "target": null,
      "since": 1772632800000,
      "link": null,
      "action": "copy_message",
      "command": "orca orchestration send --to bot:Rigel --item 153 --type question --subject \"Status check: task 153\" --body <your message>"
    },
    {
      "kind": "mutual_wait",
      "verb": "unblock",
      "bot": "Lyra",
      "target": "Nova",
      "since": 1773004320000,
      "link": null,
      "action": "copy_message",
      "command": "orca orchestration send --to bot:Lyra --item 154 --type question --subject \"Unblock: task 154 is waiting on Nova\" --body <your message>"
    },
    {
      "kind": "needs_you",
      "verb": "answer",
      "bot": "Vega",
      "target": null,
      "since": 1773142200000,
      "link": null,
      "action": "copy_chat",
      "command": "orca bot chats open demo-chat-127 --bot Vega --focus"
    }
  ],
  "attention": [
    {
      "kind": "long_wait",
      "bot": "Lyra",
      "at": 1772798400000
    },
    {
      "kind": "stale_planned",
      "bot": "Rigel",
      "at": 1772899200000
    },
    {
      "kind": "stalled_worker",
      "bot": "Orion",
      "at": 1773123840000
    },
    {
      "kind": "spinning",
      "bot": "Juno",
      "at": 1773132480000
    },
    {
      "kind": "failed_run",
      "bot": "Orion",
      "at": 1773137640000
    }
  ],
  "done_today": [
    {
      "bot": "Juno",
      "at": 1773108825765
    },
    {
      "bot": "Nova",
      "at": 1773105879971
    }
  ],
  "team": [
    {
      "name": "Lyra",
      "state": "act",
      "paused": false,
      "open": 3,
      "done_today": 0,
      "last": 1773142080000
    },
    {
      "name": "Rigel",
      "state": "act",
      "paused": false,
      "open": 3,
      "done_today": 0,
      "last": 1773149400000
    },
    {
      "name": "Vega",
      "state": "act",
      "paused": false,
      "open": 2,
      "done_today": 0,
      "last": 1773150480000
    },
    {
      "name": "Orion",
      "state": "warn",
      "paused": false,
      "open": 2,
      "done_today": 0,
      "last": 1773129600000
    },
    {
      "name": "Juno",
      "state": "warn",
      "paused": false,
      "open": 3,
      "done_today": 1,
      "last": 1773132480000
    },
    {
      "name": "Atlas",
      "state": "working",
      "paused": false,
      "open": 5,
      "done_today": 0,
      "last": 1773150120000
    },
    {
      "name": "Mira",
      "state": "waiting",
      "paused": false,
      "open": 2,
      "done_today": 0,
      "last": 1773132540000
    },
    {
      "name": "Nova",
      "state": "idle",
      "paused": false,
      "open": 0,
      "done_today": 1,
      "last": 1773105879971
    }
  ],
  "spinning": null,
  "text": {
    "en": {
      "answer": "3 things need you",
      "sub": "The oldest has waited 6.0 days. Start at the top. 5 to keep an eye on, 2 done today.",
      "cards": [
        {
          "kind_label": "You decided, bot has not moved",
          "ago": "6.0 days ago",
          "ref": "task 153",
          "title": "Switch image CDN",
          "reason": "You decided 6.0 days ago; no progress for 6.0 days since",
          "verb": "Nudge",
          "action_label": "Nudge Rigel: copy command",
          "action_hint": "Paste it into a terminal, replace <your message> with your text in single quotes (double quotes in cmd.exe), then press Enter to send it to Rigel, who owns task 153. Left as it is, the command errors on purpose and sends nothing."
        },
        {
          "kind_label": "Waiting on each other",
          "ago": "40.8 h ago",
          "ref": "task 154",
          "title": "Publish release notes",
          "reason": "Waiting on Nova for 1.7 days, but Nova has no matching task",
          "verb": "Unblock",
          "action_label": "Unblock: copy command for Lyra",
          "action_hint": "This goes to Lyra, the bot that is waiting and owns task 154. Paste it into a terminal, replace <your message> with your text in single quotes (double quotes in cmd.exe), then press Enter. Left as it is, the command errors on purpose and sends nothing."
        },
        {
          "kind_label": "Question for you",
          "ago": "2.5 h ago",
          "ref": "task 127",
          "title": "Choose cache eviction policy",
          "reason": "Pick LRU or TTL-based eviction for the session cache",
          "verb": "Open chat",
          "action_label": "Copy \"open chat\" command",
          "action_hint": "Paste it into a terminal and press Enter: Orca switches to the chat that owns task 127. Write your answer there; this command does not answer."
        }
      ],
      "sections": {
        "attention": "Keep an eye on (5)",
        "done": "Done today (2)",
        "team": "Team",
        "team_empty": "No bots to show. Check the bot list in Orca or the config."
      },
      "attention": [
        {
          "kind_label": "Waiting over 3 days",
          "ref": "task 136",
          "title": "Release mobile build 4.2",
          "reason": "Waiting with no update for 4.1 days, and no scheduled check to wake it",
          "ago": "4.1 days ago"
        },
        {
          "kind_label": "Planned, not started",
          "ref": "task 147",
          "title": "Evaluate new queue library",
          "reason": "Planned 2.9 days ago and not started",
          "ago": "2.9 days ago"
        },
        {
          "kind_label": "Helper may be stuck",
          "ref": "task 120",
          "title": "Speed up nightly export",
          "reason": "1 helper is working, but there is no update for 8 h",
          "ago": "7.6 h ago"
        },
        {
          "kind_label": "Marked in progress, nobody on it",
          "ref": "task 114",
          "title": "Fix flaky checkout test",
          "reason": "Marked in progress, but no helper is on it; no update for 5 h",
          "ago": "5.2 h ago"
        },
        {
          "kind_label": "Scheduled task error",
          "ref": "Nightly export check",
          "title": "",
          "reason": "Failed 5 times in the last 24 h",
          "ago": "3.8 h ago"
        }
      ],
      "done_today": [
        {
          "ref": "task 116",
          "title": "Speed up search index build",
          "ago": "11.8 h ago"
        },
        {
          "ref": "task 146",
          "title": "Trim unused CSS",
          "ago": "12.6 h ago"
        }
      ],
      "team": [
        {
          "state_label": "Needs you",
          "doing": "Waiting: Publish release notes",
          "paused_label": "",
          "counts": "3 open, 0 done today",
          "ago": "2.5 h ago"
        },
        {
          "state_label": "Needs you",
          "doing": "Not started: Switch image CDN",
          "paused_label": "",
          "counts": "3 open, 0 done today",
          "ago": "30 min ago"
        },
        {
          "state_label": "Needs you",
          "doing": "Waiting for you: Choose cache eviction policy",
          "paused_label": "",
          "counts": "2 open, 0 done today",
          "ago": "12 min ago"
        },
        {
          "state_label": "Keep an eye on",
          "doing": "Working on: Speed up nightly export",
          "paused_label": "",
          "counts": "2 open, 0 done today",
          "ago": "6.0 h ago"
        },
        {
          "state_label": "Keep an eye on",
          "doing": "Marked in progress: Fix flaky checkout test",
          "paused_label": "",
          "counts": "3 open, 1 done today",
          "ago": "5.2 h ago"
        },
        {
          "state_label": "Working",
          "doing": "Working on: Refactor auth middleware",
          "paused_label": "",
          "counts": "5 open, 0 done today",
          "ago": "18 min ago"
        },
        {
          "state_label": "Waiting",
          "doing": "Paused: Try new chart library",
          "paused_label": "",
          "counts": "2 open, 0 done today",
          "ago": "5.2 h ago"
        },
        {
          "state_label": "No work",
          "doing": "No open tasks",
          "paused_label": "",
          "counts": "0 open, 1 done today",
          "ago": "12.6 h ago"
        }
      ]
    },
    "zh-TW": {
      "answer": "有 3 件事要你處理",
      "sub": "最久的已經等了 6.0 天，從最上面開始。要留意 5 件，今天完成 2 件。",
      "cards": [
        {
          "kind_label": "你拍板了但 bot 還沒動",
          "ago": "6.0 天前",
          "ref": "工作 153",
          "title": "Switch image CDN",
          "reason": "你 6.0 天前拍板，之後 6.0 天 沒有新進展",
          "verb": "催一下",
          "action_label": "催 Rigel：複製指令",
          "action_hint": "貼到終端機，把 <your message> 換成你要說的話（bash、PowerShell 用單引號，cmd.exe 用雙引號），按 Enter 才會傳給負責工作 153 的 Rigel。沒換的話指令會故意出錯，不會送出任何東西。"
        },
        {
          "kind_label": "互等、對方沒接",
          "ago": "40.8 小時前",
          "ref": "工作 154",
          "title": "Publish release notes",
          "reason": "在等 Nova 已 1.7 天，但 Nova 沒有對應的工作",
          "verb": "解除卡住",
          "action_label": "解除卡住：複製給 Lyra 的指令",
          "action_hint": "訊息會傳給正在等的 Lyra，它負責工作 154。貼到終端機，把 <your message> 換成你要說的話（bash、PowerShell 用單引號，cmd.exe 用雙引號），按 Enter。沒換的話指令會故意出錯，不會送出任何東西。"
        },
        {
          "kind_label": "有問題等你回答",
          "ago": "2.5 小時前",
          "ref": "工作 127",
          "title": "Choose cache eviction policy",
          "reason": "Pick LRU or TTL-based eviction for the session cache",
          "verb": "打開對話",
          "action_label": "複製「打開對話」指令",
          "action_hint": "貼到終端機按 Enter，Orca 會切到負責工作 127 的對話。請在那裡寫下答案，這個指令本身不會回答。"
        }
      ],
      "sections": {
        "attention": "要留意（5）",
        "done": "今天完成（2）",
        "team": "團隊",
        "team_empty": "沒有可顯示的 bot。請檢查 Orca 的 bot 清單或設定。"
      },
      "attention": [
        {
          "kind_label": "等待超過 3 天",
          "ref": "工作 136",
          "title": "Release mobile build 4.2",
          "reason": "等了 4.1 天沒有更新，也沒有排定時檢查來叫醒它",
          "ago": "4.1 天前"
        },
        {
          "kind_label": "排了但還沒開始",
          "ref": "工作 147",
          "title": "Evaluate new queue library",
          "reason": "排了 2.9 天還沒開始",
          "ago": "2.9 天前"
        },
        {
          "kind_label": "分身疑似卡住",
          "ref": "工作 120",
          "title": "Speed up nightly export",
          "reason": "有 1 個分身在做，但 8 小時沒有更新",
          "ago": "7.6 小時前"
        },
        {
          "kind_label": "標進行中但沒人在做",
          "ref": "工作 114",
          "title": "Fix flaky checkout test",
          "reason": "標進行中，但沒有分身在做，5 小時沒有更新",
          "ago": "5.2 小時前"
        },
        {
          "kind_label": "定時工作出錯",
          "ref": "Nightly export check",
          "title": "",
          "reason": "近 24 小時出錯 5 次",
          "ago": "3.8 小時前"
        }
      ],
      "done_today": [
        {
          "ref": "工作 116",
          "title": "Speed up search index build",
          "ago": "11.8 小時前"
        },
        {
          "ref": "工作 146",
          "title": "Trim unused CSS",
          "ago": "12.6 小時前"
        }
      ],
      "team": [
        {
          "state_label": "要你處理",
          "doing": "等回覆：Publish release notes",
          "paused_label": "",
          "counts": "未完成 3 件，今天完成 0 件",
          "ago": "2.5 小時前"
        },
        {
          "state_label": "要你處理",
          "doing": "還沒開始：Switch image CDN",
          "paused_label": "",
          "counts": "未完成 3 件，今天完成 0 件",
          "ago": "30 分鐘前"
        },
        {
          "state_label": "要你處理",
          "doing": "等你回覆：Choose cache eviction policy",
          "paused_label": "",
          "counts": "未完成 2 件，今天完成 0 件",
          "ago": "12 分鐘前"
        },
        {
          "state_label": "要留意",
          "doing": "正在做：Speed up nightly export",
          "paused_label": "",
          "counts": "未完成 2 件，今天完成 0 件",
          "ago": "6.0 小時前"
        },
        {
          "state_label": "要留意",
          "doing": "標進行中：Fix flaky checkout test",
          "paused_label": "",
          "counts": "未完成 3 件，今天完成 1 件",
          "ago": "5.2 小時前"
        },
        {
          "state_label": "在做事",
          "doing": "正在做：Refactor auth middleware",
          "paused_label": "",
          "counts": "未完成 5 件，今天完成 0 件",
          "ago": "18 分鐘前"
        },
        {
          "state_label": "在等",
          "doing": "暫停中：Try new chart library",
          "paused_label": "",
          "counts": "未完成 2 件，今天完成 0 件",
          "ago": "5.2 小時前"
        },
        {
          "state_label": "沒工作",
          "doing": "沒有未完成的工作",
          "paused_label": "",
          "counts": "未完成 0 件，今天完成 1 件",
          "ago": "12.6 小時前"
        }
      ]
    }
  }
}
