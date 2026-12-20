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
    ]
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
      lang_label: "Language"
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
      lang_label: "語言"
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
