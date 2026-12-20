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
      "command": "orca bot item show 153"
    },
    {
      "kind": "mutual_wait",
      "verb": "unblock",
      "bot": "Lyra",
      "target": "Nova",
      "since": 1773004320000,
      "link": null,
      "command": "orca bot item show 154"
    },
    {
      "kind": "needs_you",
      "verb": "answer",
      "bot": "Vega",
      "target": null,
      "since": 1773142200000,
      "link": null,
      "command": "orca bot item show 127"
    }
  ],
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
          "verb": "Nudge"
        },
        {
          "kind_label": "Waiting on each other",
          "ago": "40.8 h ago",
          "ref": "task 154",
          "title": "Publish release notes",
          "reason": "Waiting on Nova for 1.7 days, but Nova has no matching task",
          "verb": "Unblock"
        },
        {
          "kind_label": "Question for you",
          "ago": "2.5 h ago",
          "ref": "task 127",
          "title": "Choose cache eviction policy",
          "reason": "Pick LRU or TTL-based eviction for the session cache",
          "verb": "Answer"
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
          "verb": "催一下"
        },
        {
          "kind_label": "互等、對方沒接",
          "ago": "40.8 小時前",
          "ref": "工作 154",
          "title": "Publish release notes",
          "reason": "在等 Nova 已 1.7 天，但 Nova 沒有對應的工作",
          "verb": "解除卡住"
        },
        {
          "kind_label": "有問題等你回答",
          "ago": "2.5 小時前",
          "ref": "工作 127",
          "title": "Choose cache eviction policy",
          "reason": "Pick LRU or TTL-based eviction for the session cache",
          "verb": "回答"
        }
      ]
    }
  }
}
