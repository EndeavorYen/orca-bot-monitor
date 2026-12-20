/* Shared by the three "manager view" prototypes (docs/design/prototype/m-*.html).
 *
 * Prototype only: NOT production code. Every number here is SYNTHETIC. Bot
 * names are the same fictional crew as demo/snapshot.json. Prices are a made-up
 * "demo price table", not any provider's real prices.
 *
 * The data is already shaped like the view model proposed in
 * docs/design/manager-view.md §4 (per bot, per period), so each prototype only
 * lays it out differently.
 *
 * Language: ?lang=zh-TW | en (default: localStorage "obm.lang", then browser).
 * Period:   ?period=7d | 30d (only 7d has full synthetic detail; 30d scales it).
 */
(function (global) {
  "use strict";

  // ------------------------------------------------------------ data (7 days)
  // cost: estimated USD at the demo price table (API-equivalent).
  // buckets split each bot's cost by what the tokens were attached to:
  //   delivered: items closed done that have a PR / URL / file link
  //   claimed:   items closed done with no artifact link (bot says done, nothing to check)
  //   open:      open items that moved this period (status event or new link)
  //   you:       items in needs_you / waiting on the owner
  //   canceled:  items canceled this period
  //   spin:      tokens inside a spin window (rules S1-S3 from next-phase.md §3.4.3)
  // unattributed tokens (no dispatch window covers them) are a team-level line.
  var BOTS = [
    { name: "Vega", role: "build", cost: 41.2, dispatches: 9, sessions: 7,
      out: { merged: 3, pr: 4, claimed: 0, canceled: 0, open: 1 },
      buckets: { delivered: 34.9, claimed: 0, open: 6.3, you: 0, canceled: 0, spin: 0 },
      flags: [] },
    { name: "Nova", role: "build", cost: 38.6, dispatches: 11, sessions: 6,
      out: { merged: 0, pr: 0, claimed: 0, canceled: 1, open: 2 },
      buckets: { delivered: 0, claimed: 0, open: 7.1, you: 0, canceled: 4.4, spin: 27.1 },
      flags: [
        { type: "busy", item: 161,
          ev: ["ev_attempts", "ev_nostatus", "ev_nopr", "ev_nocommit"],
          vars: { attempts: 6, hours: 41, cost: "27.10" } }
      ] },
    { name: "Juno", role: "build", cost: 22.4, dispatches: 5, sessions: 4,
      out: { merged: 1, pr: 2, claimed: 0, canceled: 0, open: 1 },
      buckets: { delivered: 18.0, claimed: 0, open: 4.4, you: 0, canceled: 0, spin: 0 },
      flags: [
        { type: "overlap", item: 158, other: "Vega",
          ev: ["ev_samepr", "ev_samewindow"], vars: { pr: "web#212", other: "Vega" } }
      ] },
    { name: "Rigel", role: "build", cost: 16.8, dispatches: 4, sessions: 3,
      out: { merged: 0, pr: 0, claimed: 0, canceled: 0, open: 0 },
      buckets: { delivered: 0, claimed: 0, open: 2.1, you: 14.7, canceled: 0, spin: 0 },
      flags: [],
      excluded: { type: "noout", why: "ex_you", vars: { n: 3 } } },
    { name: "Mira", role: "build", cost: 12.3, dispatches: 3, sessions: 3,
      out: { merged: 0, pr: 0, claimed: 2, canceled: 0, open: 0 },
      buckets: { delivered: 0, claimed: 12.3, open: 0, you: 0, canceled: 0, spin: 0 },
      flags: [
        { type: "claimed", item: 149, ev: ["ev_donenolink", "ev_nocommit", "ev_donemeans"],
          vars: { n: 2 } }
      ] },
    { name: "Lyra", role: "research", cost: 9.7, dispatches: 3, sessions: 2,
      out: { merged: 0, pr: 0, claimed: 3, canceled: 0, open: 0 },
      buckets: { delivered: 0, claimed: 9.7, open: 0, you: 0, canceled: 0, spin: 0 },
      flags: [],
      excluded: { type: "claimed", why: "ex_research", vars: {} } },
    { name: "Orion", role: "build", cost: 1.9, dispatches: 1, sessions: 1,
      out: { merged: 0, pr: 0, claimed: 0, canceled: 0, open: 1 },
      buckets: { delivered: 0, claimed: 0, open: 1.9, you: 0, canceled: 0, spin: 0 },
      flags: [],
      note: "note_s2" },
    { name: "Atlas", role: "build", cost: 0, dispatches: 0, sessions: 0,
      out: { merged: 0, pr: 0, claimed: 0, canceled: 0, open: 0 },
      buckets: { delivered: 0, claimed: 0, open: 0, you: 0, canceled: 0, spin: 0 },
      flags: [ { type: "idle", ev: ["ev_idle30", "ev_idle0"], vars: { days: 30 } } ] }
  ];
  var TEAM = {
    name: "Demo bot team",
    unattributed: 6.4,          // tokens no dispatch window covers (shown, never spread)
    coverage: 0.94,             // share of known tokens tied to a bot
    unknownAgents: 2,           // sessions whose agent has no local usage log
    priceAsOf: "2026-12-01",
    period: "2026-12-14 → 2026-12-20"
  };
  var BUCKETS = ["delivered", "claimed", "open", "you", "canceled", "spin"];

  // ------------------------------------------------------------ strings
  function plural(n, one, many) { return n === 1 ? one : many; }
  var STRINGS = {
    en: {
      switch_to: "中文",
      title_a: "Option A · Team ledger", title_b: "Option B · Weekly statement", title_c: "Option C · Inline",
      demo_badge: "Synthetic demo data · demo price table",
      period_7d: "Last 7 days", period_30d: "Last 30 days",
      back_inbox: "← Inbox",
      spent: "Spent", delivered: "Delivered", per_delivery: "Cost per delivery", unattributed: "Not tied to a bot",
      spent_note: function (v) { return "API-equivalent estimate, prices as of " + v.d; },
      delivered_note: function (v) { return v.merged + " merged (as last seen by Orca), " + v.pr + " PRs"; },
      unattr_note: function (v) { return Math.round(v.c * 100) + "% of tokens tied to a bot"; },
      b_delivered: "Delivered (done, with a PR or link)", b_claimed: "Done, nothing to check",
      b_open: "In progress, moving", b_you: "Waiting on you", b_canceled: "Canceled", b_spin: "Spinning",
      b_unattr: "Not tied to a bot",
      where_money: "Where the money went",
      questions: function (v) { return v.n + " " + plural(v.n, "thing", "things") + " worth a look"; },
      questions_sub: "Evidence only. Nothing here is a verdict; open it and decide.",
      no_questions: "Nothing looks off this period.",
      checked: "Checked, not flagged",
      col_bot: "Bot", col_cost: "Cost", col_out: "Delivered", col_gap: "Open / canceled",
      col_where: "Where it went", col_flag: "Look at",
      ledger: "Each bot",
      f_busy: "Busy, no progress", f_overlap: "Overlaps another bot", f_claimed: "Done, nothing to check",
      f_idle: "No work in 30 days", f_noout: "Cost, no delivery",
      ev_attempts: function (v) { return v.attempts + " worker attempts in " + v.hours + " h on task " + v.item; },
      ev_nostatus: "no status change on that task since the first attempt",
      ev_nopr: "no PR or link added",
      ev_nocommit: "no commits in the linked worktree",
      ev_samepr: function (v) { return "both bots linked " + v.pr + " this week"; },
      ev_samewindow: "their workers ran in overlapping hours",
      ev_donenolink: function (v) { return v.n + " tasks closed as done with no PR, URL or file link"; },
      ev_donemeans: "\u201cdone means\u201d is shown next to each one for you to check",
      ev_idle30: function (v) { return "no task and no woken run in " + v.days + " days"; },
      ev_idle0: "costs nothing while idle (precheck skips do not wake it)",
      ex_you: function (v) { return "Not flagged: " + v.n + " of its tasks are waiting on you."; },
      ex_research: "Not flagged: you marked it a research bot, so done without a PR is normal.",
      note_s2: "Its nightly check failed 3 times in a row (S2), but failed launches spent almost nothing.",
      cost_of: function (v) { return "$" + v.c + " on it"; },
      open_task: "Open task", open_bot: "Bot details", open_pr: "Open PR",
      out_line: function (v) { return v.merged + " merged · " + v.pr + " PRs · " + v.claimed + " done w/o link"; },
      gap_line: function (v) { return v.open + " open · " + v.canceled + " canceled"; },
      no_cost: "$0",
      footer: "How each number is computed, and what it cannot see: docs/design/manager-view.md §3–§4.",
      // option C
      inbox_hero: "Nothing needs you",
      inbox_sub: "Write code in peace. 3 things finished today.",
      week_line: function (v) { return "This week: $" + v.spent + " spent, " + v.del + " delivered, " + v.q + " worth a look"; },
      sec_team: "Team",
      panel_money: "Cost and output (7 days)",
      panel_tokens: function (v) { return v.d + " worker runs in " + v.s + " sessions"; },
      close: "Close",
      role_research: "research",
      toast_open: function (v) { return "Prototype: would open " + v.what; }
    },
    "zh-TW": {
      switch_to: "English",
      title_a: "選項 A · 團隊帳本", title_b: "選項 B · 週報", title_c: "選項 C · 內嵌",
      demo_badge: "虛構示範資料 · 示範價格表",
      period_7d: "最近 7 天", period_30d: "最近 30 天",
      back_inbox: "← 收件匣",
      spent: "花費", delivered: "交付", per_delivery: "每件交付的成本", unattributed: "無法歸屬",
      spent_note: function (v) { return "以 API 價格估算，價格表日期 " + v.d; },
      delivered_note: function (v) { return v.merged + " 件已 merge（依 Orca 最後看到的狀態）、" + v.pr + " 個 PR"; },
      unattr_note: function (v) { return Math.round(v.c * 100) + "% 的 token 能對到 bot"; },
      b_delivered: "已交付（完成且有 PR 或連結）", b_claimed: "說完成、但沒東西可查",
      b_open: "進行中、有進度", b_you: "在等你", b_canceled: "已取消", b_spin: "空轉",
      b_unattr: "無法歸屬",
      where_money: "錢花到哪裡",
      questions: function (v) { return "有 " + v.n + " 件值得看一下"; },
      questions_sub: "只列證據，不下結論；打開看完再決定。",
      no_questions: "這段期間沒有看起來不對的地方。",
      checked: "檢查過、不標記",
      col_bot: "Bot", col_cost: "花費", col_out: "交付", col_gap: "未完成／取消",
      col_where: "花在哪", col_flag: "要看",
      ledger: "每個 bot",
      f_busy: "很忙、沒進度", f_overlap: "和別的 bot 重疊", f_claimed: "說完成、沒東西可查",
      f_idle: "30 天沒工作", f_noout: "有花費、沒交付",
      ev_attempts: function (v) { return "工作 " + v.item + " 在 " + v.hours + " 小時內派了 " + v.attempts + " 次分身"; },
      ev_nostatus: "從第一次派分身到現在，這件工作的狀態沒變過",
      ev_nopr: "沒有新增 PR 或連結",
      ev_nocommit: "連結的 worktree 沒有新 commit",
      ev_samepr: function (v) { return "兩個 bot 這週都連到 " + v.pr; },
      ev_samewindow: "兩邊的分身在重疊的時段執行",
      ev_donenolink: function (v) { return v.n + " 件標成完成，但沒有 PR、URL 或檔案連結"; },
      ev_donemeans: "每件旁邊列出「完成的定義」，由你判斷",
      ev_idle30: function (v) { return v.days + " 天內沒有工作，也沒有真的被叫醒"; },
      ev_idle0: "閒置時不花錢（precheck 跳過不會叫醒它）",
      ex_you: function (v) { return "不標記：它有 " + v.n + " 件工作在等你。"; },
      ex_research: "不標記：你把它設成研究型 bot，完成而沒有 PR 是正常的。",
      note_s2: "夜間檢查連續失敗 3 次（S2），但啟動失敗幾乎沒花錢。",
      cost_of: function (v) { return "花了 $" + v.c; },
      open_task: "打開工作", open_bot: "bot 詳情", open_pr: "打開 PR",
      out_line: function (v) { return v.merged + " 件 merge · " + v.pr + " 個 PR · " + v.claimed + " 件無連結完成"; },
      gap_line: function (v) { return v.open + " 件未完成 · " + v.canceled + " 件取消"; },
      no_cost: "$0",
      footer: "每個數字怎麼算、看不到什麼：docs/design/manager-view.md §3–§4。",
      inbox_hero: "沒有要你處理的事",
      inbox_sub: "安心寫 code 吧。今天完成 3 件。",
      week_line: function (v) { return "本週：花費 $" + v.spent + "，交付 " + v.del + " 件，" + v.q + " 件值得看"; },
      sec_team: "團隊",
      panel_money: "花費與產出（7 天）",
      panel_tokens: function (v) { return v.s + " 個 session、" + v.d + " 次分身"; },
      close: "關閉",
      role_research: "研究型",
      toast_open: function (v) { return "Prototype：這裡會打開 " + v.what; }
    }
  };

  function pickLang() {
    var q = (location.search.match(/[?&]lang=([\w-]+)/) || [])[1];
    if (q && STRINGS[q]) return q;
    try { var s = localStorage.getItem("obm.lang"); if (s && STRINGS[s]) return s; } catch (e) { /* file:// */ }
    return /^zh/i.test(navigator.language || "") ? "zh-TW" : "en";
  }
  var lang = pickLang();
  var period = (location.search.match(/[?&]period=(7d|30d)/) || [])[1] || "7d";
  // 30d view: scale the synthetic week so the toggle is clickable (counts rounded).
  if (period === "30d") {
    BOTS.forEach(function (b) {
      b.cost = +(b.cost * 4.1).toFixed(2); b.dispatches = Math.round(b.dispatches * 4); b.sessions = Math.round(b.sessions * 4);
      Object.keys(b.out).forEach(function (k) { b.out[k] = Math.round(b.out[k] * 4); });
      Object.keys(b.buckets).forEach(function (k) { b.buckets[k] = +(b.buckets[k] * 4.1).toFixed(2); });
    });
    TEAM.unattributed = +(TEAM.unattributed * 4.1).toFixed(2);
    TEAM.period = "2026-11-21 → 2026-12-20";
  }

  function t(key, vars) {
    var v = (STRINGS[lang] || STRINGS.en)[key];
    if (v === undefined) v = STRINGS.en[key];
    if (v === undefined) return "⟦" + key + "⟧";
    return typeof v === "function" ? v(vars || {}) : v;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function money(x) { return "$" + x.toFixed(x >= 100 ? 0 : 2); }

  function totals() {
    var spent = TEAM.unattributed, merged = 0, pr = 0, by = {};
    BUCKETS.forEach(function (b) { by[b] = 0; });
    BOTS.forEach(function (b) {
      spent += b.cost; merged += b.out.merged; pr += b.out.pr;
      BUCKETS.forEach(function (k) { by[k] += b.buckets[k]; });
    });
    by.unattr = TEAM.unattributed;
    return { spent: spent, merged: merged, pr: pr, delivered: pr, by: by };
  }
  function flags() {
    var out = [];
    BOTS.forEach(function (b) { b.flags.forEach(function (f) { out.push({ bot: b, f: f }); }); });
    return out;
  }
  function flagCost(x) {
    var b = x.bot, f = x.f;
    if (f.type === "busy") return b.buckets.spin;
    if (f.type === "claimed") return b.buckets.claimed;
    if (f.type === "overlap") return b.buckets.delivered;
    return 0;
  }
  function evidence(f) {
    var vars = Object.assign({ item: "#" + f.item }, f.vars);
    return f.ev.map(function (k) { return t(k, vars); });
  }

  function setLang(next) {
    try { localStorage.setItem("obm.lang", next); } catch (e) { /* ignore */ }
    location.search = "?lang=" + next + "&period=" + period;
  }
  function setPeriod(next) { location.search = "?lang=" + lang + "&period=" + next; }

  function header(titleKey, extra) {
    document.documentElement.lang = lang;
    document.title = t(titleKey);
    var h = document.getElementById("hdr");
    h.innerHTML =
      '<span class="team">' + esc(TEAM.name) + '</span>' +
      '<span class="badge">' + esc(t("demo_badge")) + '</span>' +
      (extra || "") +
      '<span class="grow"></span>' +
      '<span class="seg" role="group">' +
        '<button type="button" data-p="7d" aria-pressed="' + (period === "7d") + '">' + esc(t("period_7d")) + '</button>' +
        '<button type="button" data-p="30d" aria-pressed="' + (period === "30d") + '">' + esc(t("period_30d")) + '</button>' +
      '</span>' +
      '<button type="button" class="lang">' + esc(t("switch_to")) + '</button>';
    h.querySelector(".lang").onclick = function () { setLang(lang === "zh-TW" ? "en" : "zh-TW"); };
    Array.prototype.forEach.call(h.querySelectorAll("[data-p]"), function (b) {
      b.onclick = function () { setPeriod(b.getAttribute("data-p")); };
    });
  }
  function toast(what) {
    var el = document.getElementById("toast");
    if (!el) { el = document.createElement("div"); el.id = "toast"; el.setAttribute("role", "status"); document.body.appendChild(el); }
    el.textContent = t("toast_open", { what: what });
    el.className = "show";
    clearTimeout(toast._t); toast._t = setTimeout(function () { el.className = ""; }, 1800);
  }
  // stacked bar of buckets; values in USD
  function bar(by, total) {
    var keys = BUCKETS.concat(["unattr"]);
    var segs = keys.filter(function (k) { return by[k] > 0; }).map(function (k) {
      var pct = by[k] / total * 100;
      return '<span class="seg-' + k + '" style="width:' + pct.toFixed(2) + '%" title="' + esc(t("b_" + k)) + ' ' + money(by[k]) + '"></span>';
    }).join("");
    return '<div class="bar" role="img" aria-label="' + esc(t("where_money")) + '">' + segs + '</div>';
  }
  function legend(by, total) {
    var keys = BUCKETS.concat(["unattr"]);
    return '<ul class="legend">' + keys.filter(function (k) { return by[k] > 0; }).map(function (k) {
      return '<li><span class="sw seg-' + k + '"></span><span class="lk">' + esc(t("b_" + k)) + '</span><b>' + money(by[k]) +
        '</b><span class="pc">' + Math.round(by[k] / total * 100) + '%</span></li>';
    }).join("") + '</ul>';
  }

  global.OBMM = {
    BOTS: BOTS, TEAM: TEAM, BUCKETS: BUCKETS, STRINGS: STRINGS, t: t, esc: esc, money: money, lang: lang,
    period: period, totals: totals, flags: flags, flagCost: flagCost, evidence: evidence,
    header: header, toast: toast, bar: bar, legend: legend
  };
})(window);
