/* Shared by the three design prototypes (docs/design/prototype/*.html).
 *
 * Prototype only: NOT production code. Data is made up (same fictional bots as
 * demo/snapshot.json). It is already shaped like the "view model" the redesign
 * proposes, so each prototype only lays it out differently.
 *
 * i18n approach being prototyped:
 *   - every visible string comes from STRINGS[lang][key]; markup uses
 *     data-i18n="key" (text) or a render function calls t(key, vars)
 *   - plural / count-dependent strings are functions of n (English needs
 *     "1 thing" vs "2 things"; Chinese does not)
 *   - language: ?lang= in the URL > localStorage "obm.lang" > navigator.language
 *     (zh* -> zh-TW, else en)
 *   - ?lang=pseudo is a pseudo-locale: English padded ~40% and bracketed, to
 *     check that layouts survive long strings and that nothing is hardcoded.
 */
(function (global) {
  "use strict";

  var HOUR = 3600e3, DAY = 24 * HOUR;
  var NOW = Date.UTC(2026, 2, 10, 6, 0); // fixed "now" so screenshots are stable

  // ---------------------------------------------------------------- data
  // kind: answer | nudge | unblock (needs the developer)  ->  "act"
  //       broken | idle | quiet                            ->  "check"
  var DATA = {
    now: NOW,
    fetchedAgoSec: 12,
    team: "Demo bot team",
    act: [
      { id: 127, bot: "Vega", kind: "answer", title: { en: "Choose cache eviction policy", "zh-TW": "選擇快取淘汰策略" },
        detail: { en: "LRU or TTL-based eviction for the session cache?", "zh-TW": "Session 快取要用 LRU 還是 TTL 淘汰？" }, since: NOW - 2.5 * HOUR },
      { id: 153, bot: "Rigel", kind: "nudge", title: { en: "Switch image CDN", "zh-TW": "更換圖片 CDN" },
        detail: { en: "You approved this 6 days ago. Nothing has happened since.", "zh-TW": "你 6 天前已核准，之後沒有任何進度。" }, since: NOW - 6 * DAY },
      { id: 154, bot: "Lyra", kind: "unblock", other: "Nova", title: { en: "Publish release notes", "zh-TW": "發布版本說明" },
        detail: { en: "Lyra handed the final edit to Nova 1.7 days ago. Nova has no task for it.", "zh-TW": "Lyra 1.7 天前把最後修稿交給 Nova，但 Nova 沒有對應的工作。" }, since: NOW - 1.7 * DAY }
    ],
    check: [
      { id: "s1", bot: "Orion", kind: "broken", title: { en: "Nightly export check", "zh-TW": "夜間匯出檢查" },
        detail: { en: "Failed 5 times in the last 24 h.", "zh-TW": "過去 24 小時失敗 5 次。" }, since: NOW - 3.8 * HOUR },
      { id: 120, bot: "Orion", kind: "stuck", title: { en: "Speed up nightly export", "zh-TW": "加速夜間匯出" },
        detail: { en: "A helper is running but has not reported for 8 h.", "zh-TW": "分身在跑，但 8 小時沒有回報。" }, since: NOW - 8 * HOUR },
      { id: 114, bot: "Juno", kind: "idle", title: { en: "Fix flaky checkout test", "zh-TW": "修正不穩定的結帳測試" },
        detail: { en: "Marked in progress, but nobody has worked on it for 5 h.", "zh-TW": "標示進行中，但 5 小時沒人在做。" }, since: NOW - 5 * HOUR },
      { id: 136, bot: "Lyra", kind: "quiet", title: { en: "Release mobile build 4.2", "zh-TW": "發布行動版 4.2" },
        detail: { en: "Waiting 4 days with nothing scheduled to wake it.", "zh-TW": "已等 4 天，沒有排程會叫醒它。" }, since: NOW - 4.1 * DAY },
      { id: 147, bot: "Rigel", kind: "quiet", title: { en: "Evaluate new queue library", "zh-TW": "評估新的佇列函式庫" },
        detail: { en: "Planned 3 days ago and not started.", "zh-TW": "3 天前排入，尚未開始。" }, since: NOW - 2.9 * DAY }
    ],
    done: [
      { id: 151, bot: "Atlas", title: { en: "Rotate API keys", "zh-TW": "輪替 API 金鑰" }, at: NOW - 1.2 * HOUR },
      { id: 149, bot: "Mira", title: { en: "Add dark mode to settings", "zh-TW": "設定頁加入深色模式" }, at: NOW - 3 * HOUR },
      { id: 146, bot: "Juno", title: { en: "Upgrade test runner", "zh-TW": "升級測試執行器" }, at: NOW - 4.5 * HOUR },
      { id: 144, bot: "Vega", title: { en: "Cache warm-up script", "zh-TW": "快取預熱腳本" }, at: NOW - 6 * HOUR },
      { id: 141, bot: "Atlas", title: { en: "Fix login redirect loop", "zh-TW": "修正登入重新導向迴圈" }, at: NOW - 9 * HOUR }
    ],
    // state: act | check | working | waiting | free
    bots: [
      { name: "Vega", state: "act", now: { en: "Asking you: cache eviction policy", "zh-TW": "在問你：快取淘汰策略" }, done: 1, open: 3 },
      { name: "Rigel", state: "act", now: { en: "Waiting on your go-ahead to move", "zh-TW": "等你的決定落地" }, done: 0, open: 3 },
      { name: "Lyra", state: "act", now: { en: "Stuck waiting on Nova", "zh-TW": "卡在等 Nova" }, done: 0, open: 2 },
      { name: "Orion", state: "check", now: { en: "Helper silent for 8 h", "zh-TW": "分身 8 小時沒回報" }, done: 0, open: 2 },
      { name: "Juno", state: "check", now: { en: "Nobody on the flaky test", "zh-TW": "不穩定測試沒人在做" }, done: 1, open: 2 },
      { name: "Atlas", state: "working", now: { en: "Refactoring auth middleware", "zh-TW": "重構驗證中介層" }, done: 2, open: 1 },
      { name: "Mira", state: "working", now: { en: "Building chart export", "zh-TW": "製作圖表匯出" }, done: 1, open: 2 },
      { name: "Nova", state: "free", now: { en: "No open work", "zh-TW": "目前沒有工作" }, done: 0, open: 0 }
    ],

    // ---- v2 (owner feedback: history, direction, idle spinning). Used by a-inbox.html only;
    // b-board / c-briefing keep the v1 data so their screenshots still match.
    // Spinning = effort keeps being spent but nothing changes state. Each entry names the
    // measurable rule (S1-S3, see next-phase.md) and the Orca fields it came from.
    spin: [
      { bot: "Orion", rule: "S2", replaces: "s1", title: { en: "Nightly export check", "zh-TW": "夜間匯出檢查" },
        detail: { en: "Failed 5 times in a row since yesterday; each failure starts a new attempt.", "zh-TW": "從昨天起連續失敗 5 次，每次失敗都會再試一次。" },
        evidence: { en: "5 runs dispatch_failed in a row", "zh-TW": "連續 5 次 run 狀態 dispatch_failed" }, since: NOW - 20 * HOUR },
      { bot: "Juno", rule: "S3", replaces: 114, id: 114, title: { en: "Fix flaky checkout test", "zh-TW": "修正不穩定的結帳測試" },
        detail: { en: "4 helpers tried this in 2 days. Still In progress, no status change.", "zh-TW": "2 天內派了 4 次分身，仍是進行中，狀態沒變。" },
        evidence: { en: "4 settled dispatch links, 0 status events", "zh-TW": "4 個已結束的 dispatch link，0 個狀態事件" }, since: NOW - 2 * DAY },
      { bot: "Mira", rule: "S1", title: { en: "Daily triage schedule", "zh-TW": "每日分流排程" },
        detail: { en: "Woke a helper 6 times in 24 h. None of Mira's tasks changed.", "zh-TW": "24 小時內叫醒分身 6 次，Mira 的工作都沒有變化。" },
        evidence: { en: "6 runs completed, 0 bot events on any task", "zh-TW": "6 次 run completed，所有工作 0 個 bot 事件" }, since: NOW - 24 * HOUR }
    ],
    // Per-bot panel: direction, 14-day history, spinning check.
    // purpose: from `orca bot list` ("what each is for"; exact JSON field not verified).
    // outcome: done | canceled (Orca statuses). pr: from item links (pr:<owner/repo#n>); merge state
    // is NOT in Orca, so the prototype shows the PR reference only.
    detail: {
      Orion: {
        purpose: { en: "Keeps the data pipeline fast and healthy", "zh-TW": "讓資料管線又快又穩" },
        focus: { en: "Speed up nightly export", "zh-TW": "加速夜間匯出" },
        doneMeans: { en: "Nightly export finishes in under 20 min for 3 nights", "zh-TW": "連續 3 晚夜間匯出在 20 分鐘內完成" },
        repoShare: { n: 4, of: 5, repo: "data-pipeline" },
        history: [
          { id: 118, outcome: "done", title: { en: "Add export timing metrics", "zh-TW": "加入匯出耗時指標" }, at: NOW - 2 * DAY, pr: "data-pipeline#88" },
          { id: 112, outcome: "done", title: { en: "Parallelize table dumps", "zh-TW": "平行化資料表匯出" }, at: NOW - 5 * DAY, pr: "data-pipeline#84" },
          { id: 109, outcome: "canceled", title: { en: "Move export to new cluster", "zh-TW": "把匯出搬到新叢集" }, at: NOW - 7 * DAY, reason: { en: "Owner: not this quarter", "zh-TW": "Owner：這季不做" } },
          { id: 104, outcome: "done", title: { en: "Fix export retry", "zh-TW": "修正匯出重試" }, at: NOW - 10 * DAY, pr: "data-pipeline#80" },
          { id: 101, outcome: "done", title: { en: "Update docs site footer", "zh-TW": "更新文件網站頁尾" }, at: NOW - 12 * DAY, pr: "docs-site#40" }
        ],
        spin: "S2", worker: { en: "Helper on task 120 silent for 8 h (watch, not spinning: it may be a long job)", "zh-TW": "工作 120 的分身 8 小時沒回報（列為留意，不算空轉：可能是長任務）" }
      },
      Vega: {
        purpose: { en: "Owns caching and performance", "zh-TW": "負責快取與效能" },
        focus: { en: "Choose cache eviction policy", "zh-TW": "選擇快取淘汰策略" },
        doneMeans: { en: "Owner picked a policy and it is documented", "zh-TW": "Owner 選定策略並寫入文件" },
        repoShare: { n: 3, of: 3, repo: "web-app" },
        history: [
          { id: 144, outcome: "done", title: { en: "Cache warm-up script", "zh-TW": "快取預熱腳本" }, at: NOW - 6 * HOUR, pr: "web-app#212" },
          { id: 138, outcome: "done", title: { en: "Measure cache hit rate", "zh-TW": "量測快取命中率" }, at: NOW - 4 * DAY, pr: "web-app#205" }
        ],
        spin: null, notSpin: { en: "Waiting for your answer, so not spinning.", "zh-TW": "在等你回答，所以不算空轉。" }
      }
    }
  };

  // ---------------------------------------------------------------- strings
  function plural(n, one, many) { return n === 1 ? one : many; }
  var STRINGS = {
    en: {
      lang_name: "English", switch_to: "中文",
      updated: function (v) { return "Updated " + v.s + " s ago"; },
      demo: "Prototype · made-up data",
      // the one answer
      hero_act: function (v) { return v.n + " " + plural(v.n, "thing needs", "things need") + " you"; },
      hero_none: "Nothing needs you. Go build something.",
      hero_sub_act: function (v) { return "Oldest has waited " + v.age + ". Start at the top."; },
      hero_sub_check: function (v) { return v.n + " more to keep an eye on, " + v.done + " finished today."; },
      // verbs (what YOU do) per kind
      verb_answer: "Answer", verb_nudge: "Nudge", verb_unblock: "Unblock", verb_open: "Open",
      kind_answer: "Question for you", kind_nudge: "You decided, nothing moved", kind_unblock: "Bots waiting on each other",
      kind_done: "Done",
      kind_broken: "Scheduled check failing", kind_stuck: "Helper went quiet", kind_idle: "Nobody on it", kind_quiet: "Sitting too long",
      sec_check: function (v) { return "Keep an eye on (" + v.n + ")"; },
      sec_done: function (v) { return "Finished today (" + v.n + ")"; },
      sec_team: "The team",
      sec_wins: "Wins",
      ago: function (v) { return v.t + " ago"; },
      h: function (v) { return v.n + " h"; }, d: function (v) { return v.n + " d"; }, m: function (v) { return v.n + " min"; },
      task: function (v) { return "task " + v.n; },
      state_act: "Needs you", state_check: "Check", state_working: "Working", state_waiting: "Waiting", state_free: "Free",
      done_n: function (v) { return v.n + " done today"; },
      open_n: function (v) { return v.n + " open"; },
      toast_open: function (v) { return "Prototype: would open " + v.what + " in Orca"; },
      show_all: "Show all", hide: "Hide",
      greet_morning: "Good morning", greet_day: "Hi", greet_evening: "Evening",
      brief_act: function (v) { return "Your crew needs you for " + v.n + " " + plural(v.n, "thing", "things") + "."; },
      brief_check: function (v) { return v.n + " " + plural(v.n, "thing looks", "things look") + " off, but can wait."; },
      brief_done: function (v) { return "They shipped " + v.n + " " + plural(v.n, "task", "tasks") + " today."; },
      mood_act: "Waving at you", mood_calm: "All calm on deck",
      footer_how: "How does it decide? Each card says why in one line. Full rules live in the README.",
      pulse: "Team pulse", legend_tip: "Every color also has a word, so color is never the only clue.",
      lang_label: "Language",
      // v2: spinning, history, direction
      sec_spin: function (v) { return "Spinning: effort with no progress (" + v.n + ")"; },
      hero_sub_spin: function (v) { return v.n + " " + plural(v.n, "bot is", "bots are") + " spinning."; },
      spin_S1: "Schedule keeps waking it, nothing changes",
      spin_S2: "Same failure over and over",
      spin_S3: "Helpers keep retrying, no progress",
      evidence: "Evidence",
      bot_more: "History, direction",
      panel_direction: "Direction", panel_purpose: "What it is for", panel_focus: "Working toward now", panel_done_means: "Done means",
      panel_repo: function (v) { return v.n + " of the last " + v.of + " finished tasks touched " + v.repo + "."; },
      panel_history: "Last 14 days",
      history_sum: function (v) { return v.done + " done, " + v.canceled + " canceled"; },
      outcome_done: "Done", outcome_canceled: "Canceled",
      panel_spin: "Spinning check", state_spin: "Spinning",
      no_spin: "Not spinning.",
      merge_unknown: "merge state not in Orca",
      no_detail: "Prototype shows full details for Orion and Vega only.",
      close: "Close"
    },
    "zh-TW": {
      lang_name: "中文", switch_to: "English",
      updated: function (v) { return v.s + " 秒前更新"; },
      demo: "原型 · 虛構資料",
      hero_act: function (v) { return "有 " + v.n + " 件事要你處理"; },
      hero_none: "沒有要你處理的事，安心寫 code 吧。",
      hero_sub_act: function (v) { return "最久的已等 " + v.age + "，從最上面開始。"; },
      hero_sub_check: function (v) { return "另有 " + v.n + " 件要留意，今天完成 " + v.done + " 件。"; },
      verb_answer: "回答", verb_nudge: "催一下", verb_unblock: "解開", verb_open: "打開",
      kind_answer: "等你回答", kind_nudge: "你拍板了，但沒動", kind_unblock: "bot 互相在等",
      kind_done: "完成",
      kind_broken: "排程檢查一直失敗", kind_stuck: "分身沒有回報", kind_idle: "沒人在做", kind_quiet: "擱太久了",
      sec_check: function (v) { return "要留意（" + v.n + "）"; },
      sec_done: function (v) { return "今天完成（" + v.n + "）"; },
      sec_team: "團隊",
      sec_wins: "今日戰果",
      ago: function (v) { return v.t + "前"; },
      h: function (v) { return v.n + " 小時"; }, d: function (v) { return v.n + " 天"; }, m: function (v) { return v.n + " 分鐘"; },
      task: function (v) { return "工作 " + v.n; },
      state_act: "要你處理", state_check: "留意", state_working: "做事中", state_waiting: "等待中", state_free: "有空",
      done_n: function (v) { return "今天完成 " + v.n; },
      open_n: function (v) { return v.n + " 件未完成"; },
      toast_open: function (v) { return "原型：這裡會在 Orca 打開" + v.what; },
      show_all: "全部顯示", hide: "收起",
      greet_morning: "早安", greet_day: "嗨", greet_evening: "晚安",
      brief_act: function (v) { return "你的團隊有 " + v.n + " 件事在等你。"; },
      brief_check: function (v) { return v.n + " 件看起來怪怪的，但可以晚點看。"; },
      brief_done: function (v) { return "今天已經完成 " + v.n + " 件工作。"; },
      mood_act: "在跟你招手", mood_calm: "一切平靜",
      footer_how: "怎麼判斷的？每張卡片用一行說明原因，完整規則見 README。",
      pulse: "團隊脈動", legend_tip: "每個顏色都附文字，不會只靠顏色辨識。",
      lang_label: "語言",
      sec_spin: function (v) { return "空轉：一直花力氣但沒進度（" + v.n + "）"; },
      hero_sub_spin: function (v) { return "有 " + v.n + " 個 bot 在空轉。"; },
      spin_S1: "排程一直叫醒它，但什麼都沒變",
      spin_S2: "同樣的失敗一再重複",
      spin_S3: "分身一試再試，沒有進度",
      evidence: "依據",
      bot_more: "歷史・方向",
      panel_direction: "方向", panel_purpose: "這個 bot 負責", panel_focus: "現在朝向", panel_done_means: "完成的定義",
      panel_repo: function (v) { return "最近完成的 " + v.of + " 件裡，有 " + v.n + " 件動到 " + v.repo + "。"; },
      panel_history: "最近 14 天",
      history_sum: function (v) { return "完成 " + v.done + "、取消 " + v.canceled; },
      outcome_done: "完成", outcome_canceled: "取消",
      panel_spin: "空轉檢查", state_spin: "空轉中",
      no_spin: "沒有空轉。",
      merge_unknown: "Orca 沒有 merge 狀態",
      no_detail: "原型只為 Orion 與 Vega 示範完整內容。",
      close: "關閉"
    }
  };

  // Pseudo-locale: English, ~40% longer, bracketed. Exposes hardcoded strings
  // (they will not be bracketed) and layouts that break on long text.
  function pseudo(s) { return "[" + s.replace(/[aeiou]/g, function (c) { return c + c; }) + " ~~~]"; }
  STRINGS.pseudo = {};
  Object.keys(STRINGS.en).forEach(function (k) {
    var v = STRINGS.en[k];
    STRINGS.pseudo[k] = typeof v === "function" ? function (a) { return pseudo(v(a)); } : pseudo(v);
  });

  // ---------------------------------------------------------------- i18n helpers
  function pickLang() {
    var q = (location.search.match(/[?&]lang=([\w-]+)/) || [])[1];
    if (q && STRINGS[q]) return q;
    try { var s = localStorage.getItem("obm.lang"); if (s && STRINGS[s]) return s; } catch (e) { /* file:// */ }
    return /^zh/i.test(navigator.language || "") ? "zh-TW" : "en";
  }
  var lang = pickLang();
  function t(key, vars) {
    var table = STRINGS[lang] || STRINGS.en;
    var v = key in table ? table[key] : STRINGS.en[key];
    if (v === undefined) return "⟦" + key + "⟧"; // missing key is loud, never silent
    return typeof v === "function" ? v(vars || {}) : v;
  }
  function L(obj) { // localized data field ({en, zh-TW}); pseudo uses English
    if (!obj || typeof obj === "string") return obj || "";
    return obj[lang] || obj.en;
  }
  function age(ms) {
    var h = ms / HOUR;
    if (h < 1) return t("m", { n: Math.max(1, Math.round(ms / 60e3)) });
    if (h < 48) return t("h", { n: Math.round(h) });
    return t("d", { n: Math.round(h / 24) });
  }
  function setLang(next) {
    try { localStorage.setItem("obm.lang", next); } catch (e) { /* ignore */ }
    var url = location.pathname + "?lang=" + next + location.hash;
    location.replace(url);
  }
  function applyStatic(root) {
    document.documentElement.lang = lang === "pseudo" ? "en" : lang;
    Array.prototype.forEach.call((root || document).querySelectorAll("[data-i18n]"), function (el) {
      el.textContent = t(el.getAttribute("data-i18n"));
    });
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function toast(msg) {
    var el = document.getElementById("toast");
    if (!el) { el = document.createElement("div"); el.id = "toast"; el.setAttribute("role", "status"); document.body.appendChild(el); }
    el.textContent = msg; el.className = "show";
    clearTimeout(toast._t); toast._t = setTimeout(function () { el.className = ""; }, 2200);
  }
  function langButton() { // one button, labelled in the OTHER language, so a lost user can always find it
    var b = document.createElement("button");
    b.type = "button"; b.className = "lang"; b.textContent = t("switch_to");
    b.setAttribute("aria-label", t("lang_label") + ": " + t("switch_to"));
    b.addEventListener("click", function () { setLang(lang === "zh-TW" ? "en" : "zh-TW"); });
    return b;
  }

  global.OBM = { DATA: DATA, STRINGS: STRINGS, t: t, L: L, age: age, lang: lang, setLang: setLang,
                 applyStatic: applyStatic, esc: esc, toast: toast, langButton: langButton };
})(window);
