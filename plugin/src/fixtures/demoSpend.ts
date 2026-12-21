// Made-up demo data: what `python monitor.py --demo --json --spend` prints (its "spend"). Regenerate, never hand-edit.
import type { Spend } from '../protocol'

export const demoSpend: Spend = {
  "schema": 1,
  "status": "ok",
  "pending": {
    "closers": 0,
    "lookups": 0,
    "logs": 0,
    "total": 0
  },
  "period": "7d",
  "days": 7,
  "redacted": false,
  "priced": true,
  "kpis": [
    {
      "key": "per_delivery",
      "state": "evaluated"
    },
    {
      "key": "spinning",
      "state": "evaluated"
    },
    {
      "key": "waiting",
      "state": "evaluated"
    },
    {
      "key": "waste",
      "state": "evaluated"
    }
  ],
  "worth": [
    {
      "label": "busy_no_progress",
      "bots": [
        "Atlas"
      ],
      "days30": false,
      "anchor": "look-7-1"
    },
    {
      "label": "cost_no_delivery",
      "bots": [
        "Rigel"
      ],
      "days30": true,
      "anchor": "look-7-2"
    },
    {
      "label": "done_without_evidence",
      "bots": [
        "Mira"
      ],
      "days30": false,
      "anchor": "look-7-3"
    },
    {
      "label": "done_without_evidence",
      "bots": [
        "Mira"
      ],
      "days30": false,
      "anchor": "look-7-4"
    },
    {
      "label": "overlap",
      "bots": [
        "Juno",
        "Vega"
      ],
      "days30": true,
      "anchor": "look-7-5"
    }
  ],
  "text": {
    "en": {
      "title": "Spend and output",
      "period": "Last 7 days",
      "state": "",
      "collecting": "",
      "headline": "≈ $154 spent, 34 delivered",
      "unpriced": "+ 28k tokens unpriced",
      "parts": "34 delivered = 28 merged + 3 with a PR or link, not merged + 3 said done by a research bot",
      "range": "03-03 → 03-10 · An estimate at API prices, not a bill. Price table as of 2026-02-15.",
      "warnings": [
        "28k tokens use a model the price table does not list; they are left out of the money, not counted as 0."
      ],
      "kpis": [
        {
          "label": "Cost per delivered task",
          "value": "$4.53",
          "note": "The headline's spend ÷ tasks delivered (unpriced tokens left out)"
        },
        {
          "label": "Spinning",
          "value": "$10.20",
          "note": ""
        },
        {
          "label": "Spent on work waiting on you",
          "value": "$9.36",
          "note": ""
        },
        {
          "label": "Spend worth a look",
          "value": "$39.00",
          "note": "25% of the headline. Spinning, canceled by the bot, in progress but not moving"
        }
      ],
      "worth_head": "5 things worth a look",
      "worth_sub": "Evidence only, no verdict. Open one to decide for yourself. 2 of them come from the 30-day checks.",
      "worth": [
        {
          "label": "Busy, no progress",
          "who": "Atlas",
          "amount": "$24.00",
          "span": "",
          "work": "task 102 · Add rate limit headers",
          "evidence": [
            "Spent $24.00 on this task in the period, 8.3× the bot's median per task",
            "4 helpers sent since 03-03",
            "No status change since the first helper",
            "No new PR, URL or file link",
            "No new commit in its folder"
          ]
        },
        {
          "label": "Cost, no delivery",
          "who": "Rigel",
          "amount": "$13.08",
          "span": "30 days",
          "work": "",
          "evidence": [
            "Spent $13.08 in 30 days, delivered nothing with something to check"
          ]
        },
        {
          "label": "Said done, nothing to check",
          "who": "Mira",
          "amount": "$9.36",
          "span": "",
          "work": "task 151 · Migrate config loader",
          "evidence": [
            "Closed as done by the bot, with no PR, URL or file link",
            "No commit in its folder since the first helper",
            "Done means: Settings load from one file and the old loader is gone",
            "Closing note: Moved the loader, details in run commit"
          ]
        },
        {
          "label": "Said done, nothing to check",
          "who": "Mira",
          "amount": "$4.08",
          "span": "",
          "work": "task 152 · Bump lint rules",
          "evidence": [
            "Closed as done by the bot, with no PR, URL or file link",
            "No commit in its folder since the first helper",
            "Done means: Lint passes with the new rules on every package"
          ]
        },
        {
          "label": "Overlap with another bot",
          "who": "Juno ↔ Vega",
          "amount": "",
          "span": "30 days",
          "work": "",
          "evidence": [
            "Both linked to acme/web-app#212"
          ]
        }
      ],
      "not_evaluated": [],
      "open_statement": "Full spend statement"
    },
    "zh-TW": {
      "title": "花費與產出",
      "period": "最近 7 天",
      "state": "",
      "collecting": "",
      "headline": "估計花了 $154，交付 34 件",
      "unpriced": "+ 28k token 未定價",
      "parts": "交付 34 件 = 28 件已 merge + 3 件有 PR 或連結、還沒 merge + 3 件研究型 bot 回報完成",
      "range": "03-03 → 03-10 · 以 API 價格估算，不是帳單。價格表日期 2026-02-15。",
      "warnings": [
        "有 28k token 用的 model 不在價格表上；它們不算進金額，也不當成 0。"
      ],
      "kpis": [
        {
          "label": "每件交付的成本",
          "value": "$4.53",
          "note": "標題的總花費 ÷ 交付件數（未定價的 token 不算進去）"
        },
        {
          "label": "空轉",
          "value": "$10.20",
          "note": ""
        },
        {
          "label": "卡在你這裡的工作已花",
          "value": "$9.36",
          "note": ""
        },
        {
          "label": "值得看的花費",
          "value": "$39.00",
          "note": "佔標題花費 25%。空轉、bot 自己取消、進行中沒進度"
        }
      ],
      "worth_head": "有 5 件值得看一下",
      "worth_sub": "只列證據，不下結論；打開看完再決定。 其中 2 件是 30 天的。",
      "worth": [
        {
          "label": "很忙、沒進度",
          "who": "Atlas",
          "amount": "$24.00",
          "span": "",
          "work": "工作 102 · Add rate limit headers",
          "evidence": [
            "這段期間在這件工作花了 $24.00，是這個 bot 每件工作中位數的 8.3 倍",
            "從 03-03 起派了 4 次分身",
            "從第一次派分身到現在，狀態沒變過",
            "沒有新增 PR、URL 或檔案連結",
            "它的 1 個資料夾沒有新 commit"
          ]
        },
        {
          "label": "有花費、沒交付",
          "who": "Rigel",
          "amount": "$13.08",
          "span": "30 天",
          "work": "",
          "evidence": [
            "30 天內花了 $13.08，沒有任何有東西可查的交付"
          ]
        },
        {
          "label": "說完成、沒東西可查",
          "who": "Mira",
          "amount": "$9.36",
          "span": "",
          "work": "工作 151 · Migrate config loader",
          "evidence": [
            "bot 自己標成完成，但沒有 PR、URL 或檔案連結",
            "從第一次派分身起，它的資料夾沒有 commit",
            "完成的定義：Settings load from one file and the old loader is gone",
            "結案說明：Moved the loader, details in run commit"
          ]
        },
        {
          "label": "說完成、沒東西可查",
          "who": "Mira",
          "amount": "$4.08",
          "span": "",
          "work": "工作 152 · Bump lint rules",
          "evidence": [
            "bot 自己標成完成，但沒有 PR、URL 或檔案連結",
            "從第一次派分身起，它的資料夾沒有 commit",
            "完成的定義：Lint passes with the new rules on every package"
          ]
        },
        {
          "label": "和別的 bot 重疊",
          "who": "Juno ↔ Vega",
          "amount": "",
          "span": "30 天",
          "work": "",
          "evidence": [
            "兩個都連到 acme/web-app#212"
          ]
        }
      ],
      "not_evaluated": [],
      "open_statement": "完整週報"
    }
  }
}
