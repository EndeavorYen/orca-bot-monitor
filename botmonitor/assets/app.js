(function () {
  var root = document.documentElement;
  root.classList.add("js");
  function store(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
    } catch (err) { return null; }
  }
  function each(sel, fn, scope) { Array.prototype.forEach.call((scope || document).querySelectorAll(sel), fn); }
  function esc(v) { return window.CSS && CSS.escape ? CSS.escape(v) : String(v).replace(/["\\]/g, "\\$&"); }

  // Views. The inbox is the page; History (#history, the footer link) and
  // Office (?view=office, an easter egg) replace it until "back" is used.
  // The hash may carry more after "&" (#history&7d); only its first part names the view.
  function hashParts() { return (location.hash || "").replace(/^#/, "").split("&"); }
  function view() {
    var name = hashParts()[0] === "history" ? "history"
      : /[?&]view=office(?:&|#|$)/.test(location.search) ? "office" : "inbox";
    root.setAttribute("data-view", name);
    hideTip();
  }
  var hash = hashParts();
  window.addEventListener("hashchange", function () {
    view();
    var name = botFromHash();
    if (name) { if (!showPanel(name, null)) closePanel(false); } else { closePanel(false); }
    if (!name) window.scrollTo(0, 0);
  });

  // Timeline range: 24h or 7d, remembered too.
  var panel = document.getElementById("panel-timeline");
  var range = "24h";
  function setRange(r) {
    range = r;
    panel.classList.toggle("tl-7d", r === "7d");
    each("[data-set-range]", function (b) {
      b.setAttribute("aria-pressed", b.dataset.setRange === r ? "true" : "false");
    }, panel);
    store("obm.range", r);
    hideTip();
  }

  // Parts of the page that are re-wired after live mode swaps the content in.
  function wire() {
    if (panel) {
      setRange(range);
      // "Nothing to do" checks are hidden until asked for.
      var skip = document.getElementById("show-skipped");
      if (skip) {
        skip.checked = store("obm.skipped") === "1";
        panel.classList.toggle("show-skipped", skip.checked);
        skip.addEventListener("change", function () {
          panel.classList.toggle("show-skipped", skip.checked);
          store("obm.skipped", skip.checked ? "1" : "0");
        });
      }
    }
  }
  if (panel) {
    panel.addEventListener("click", function (ev) {
      var b = ev.target.closest("[data-set-range]");
      if (b) setRange(b.dataset.setRange);
    });
    range = hash.indexOf("7d") >= 0 ? "7d" : store("obm.range") === "7d" ? "7d" : "24h";
  }

  // Timeline tooltip: hover, keyboard focus or tap on a mark.
  var tip = document.getElementById("tip");
  var pinned = null;
  function place(el) {
    tip.textContent = el.getAttribute("data-tip") || el.getAttribute("aria-label");
    tip.hidden = false;
    var r = el.getBoundingClientRect();
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8);
    var y = r.top - h - 8;
    if (y < 8) y = r.bottom + 8;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  function hideTip() { if (tip) { tip.hidden = true; pinned = null; } }
  view();
  wire();
  function mark(target) { return target && target.closest ? target.closest(".tl .bar, .tl .run, .tl .ev, [data-tip]") : null; }
  document.addEventListener("pointerover", function (ev) {
    var m = mark(ev.target);
    if (m && ev.pointerType === "mouse") place(m);
  });
  document.addEventListener("pointerout", function (ev) {
    if (mark(ev.target) && !pinned) tip.hidden = true;
  });
  document.addEventListener("focusin", function (ev) {
    var m = mark(ev.target);
    if (m) place(m);
  });
  document.addEventListener("focusout", function (ev) {
    if (mark(ev.target) && !pinned) tip.hidden = true;
  });

  // Verb buttons without a link copy the Orca command and say so on the card.
  function copyText(value) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(value);
    return new Promise(function (ok, fail) {
      var area = document.createElement("textarea");
      area.value = value;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      var done = false;
      try { done = document.execCommand("copy"); } catch (err) { done = false; }
      document.body.removeChild(area);
      if (done) ok(); else fail(new Error("copy"));
    });
  }
  // The note after a copy, success or failure alike: a small card of its own that floats just under the card of the
  // button that was clicked (above it when the window has no room below), left of the button column when there is
  // room, so the buttons of the cards around it stay reachable. It covers nothing of its own card, pushes nothing,
  // and keeps the button free to try again. A success lets clicks through; a failure can be selected.
  function placeNote(note) {
    var card = note.closest(".act-card");
    if (!card) return;
    var c = card.getBoundingClientRect(), btn = card.querySelector(".go");
    var b = btn ? btn.getBoundingClientRect() : c;
    var w = note.offsetWidth, h = note.offsetHeight;
    var below = c.bottom + 4, up = c.top - 4 - h;
    var top = below + h > window.innerHeight - 8 && up >= 8 ? up : below;
    note.classList.toggle("up", top === up && up !== below);
    var left = b.left - 8 - w >= 8 ? b.left - 8 - w : Math.min(b.right - w, window.innerWidth - w - 8);
    note.style.left = Math.max(8, left) + "px";
    note.style.top = top + "px";
  }
  function showNote(note, text, good) {
    note.textContent = text;
    note.classList.toggle("bad", !good);
    note.hidden = false;
    placeNote(note);
    clearTimeout(note._t);
    if (good) note._t = setTimeout(function () { note.hidden = true; }, 6000);
  }
  function copied(btn, good) {
    var card = btn.closest(".act-card");
    var note = card && card.querySelector(".copied");
    if (note) showNote(note, btn.getAttribute(good ? "data-copied" : "data-copy-failed"), good);
  }
  function hideNotes(except) {
    each(".act-card .copied:not([hidden])", function (n) { if (n !== except) { clearTimeout(n._t); n.hidden = true; } });
  }
  function inNote(node) {
    var el = node && (node.nodeType === 1 ? node : node.parentElement);
    return !!(el && el.closest && el.closest(".copied"));
  }
  function selectingNote() {
    var sel = window.getSelection && window.getSelection();
    return !!(sel && !sel.isCollapsed && (inNote(sel.anchorNode) || inNote(sel.focusNode)));
  }
  var placing = false;
  function replaceNotes() {
    if (placing) return;
    placing = true;
    requestAnimationFrame(function () { placing = false; each(".act-card .copied:not([hidden])", placeNote); });
  }
  window.addEventListener("resize", replaceNotes);

  // Static files: how long ago the page was made, from the time written into it. One rounded unit, the same
  // rule as render.human_span. A page over a day old says so as a warning.
  var made = document.querySelector("p.made[data-at]");
  var spans = null;
  if (made) { try { spans = JSON.parse(made.getAttribute("data-spans")); } catch (err) { spans = null; } }
  function round(x) { return Math.floor(x + 0.5); }
  function unit(key, n) { return spans[key][n === 1 ? 0 : 1].replace("{n}", n); }
  function humanSpan(h) {
    h = Math.max(0, h);
    var n;
    if (h < 1) {
      n = Math.max(1, round(h * 60));
      if (n < 60) return unit("min", n);
    }
    if (h < 48) {
      n = round(h);
      if (n < 48) return unit("hour", n);
    }
    var d = h / 24;
    n = round(d);
    if (n < 60) return unit("day", n);
    n = round(d / 30.4375);
    if (n < 24) return unit("month", n);
    return unit("year", round(d / 365.25));
  }
  function madeAgo() {
    if (!made || !spans) return;
    var h = Math.max(0, (Date.now() - +made.getAttribute("data-at")) / 3600000);
    var ago = made.dataset.agoFmt.replace("{span}", humanSpan(h));
    var old = h >= 24;
    made.textContent = (old ? made.dataset.madeOld : made.dataset.madeAgo).replace("{ago}", ago);
    made.classList.toggle("old", old);
    made.hidden = false;
  }
  madeAgo();
  if (made) setInterval(madeAgo, 30000);

  // The bot panel: one click from the team or a spinning row. #bot=<name> opens it directly; Esc closes it and
  // the focus goes back to the button that opened it. Every bot's panel is already in the page (hidden).
  var panelState = null;  // {name, opener}: kept in the script, because a live refresh replaces the panels
  function botFromHash() {
    if (root.getAttribute("data-view") !== "inbox") return null;  // #history&bot=... is the timeline: no panel
    var m = /(?:^|&)bot=([^&]*)/.exec((location.hash || "").replace(/^#/, ""));
    if (!m) return null;
    try { return decodeURIComponent(m[1]); } catch (err) { return null; }
  }
  function panelFor(name) {
    var found = null, low = String(name).toLowerCase();
    each(".botpanel", function (p) { if (!found && p.getAttribute("data-panel-for") === name) found = p; });
    each(".botpanel", function (p) { if (!found && p.getAttribute("data-panel-for").toLowerCase() === low) found = p; });
    return found;
  }
  function openerFor(name, from) {
    var where = from && from.closest && from.closest("#sec-spin") ? "#sec-spin" : "#sec-team";
    return where + ' [data-bot="' + esc(name) + '"]';
  }
  // Opened from the spend statement (#bot=..&flag=..&back=..): the panel names the flag, and closing it
  // goes back to the statement. "back" must be the statement page itself, never another address.
  function fromSpend() {
    var h = (location.hash || "").replace(/^#/, "");
    var f = /(?:^|&)flag=([^&]*)/.exec(h), b = /(?:^|&)back=([^&]*)/.exec(h);
    if (!f || !b) return null;
    try {
      var back = decodeURIComponent(b[1]);
      if (!/^(?:spend|spend(?:\.[A-Za-z-]+)?\.html)(?:\?period=(?:7d|30d))?(?:#look-\d+-\d+)?$/.test(back)) return null;
      return { flag: decodeURIComponent(f[1]).slice(0, 300), back: back };
    } catch (err) { return null; }
  }
  function markFrom(p, spend) {
    var old = p.querySelector(".bp-from");
    if (old) old.parentNode.removeChild(old);
    if (!spend) return;
    var note = document.createElement("p");
    note.className = "bp-from";
    note.setAttribute("role", "note");
    note.textContent = spend.flag;
    var head = p.querySelector(".bp-head");
    head.parentNode.insertBefore(note, head.nextSibling);
  }
  function setHash(value) {
    try { history.replaceState(null, "", value ? "#bot=" + encodeURIComponent(value) : location.pathname + location.search); } catch (err) { /* file:// quirks */ }
  }
  // While the panel is open the page behind it cannot be reached (keyboard or screen reader).
  function setInert(on) {
    each("header.top, #live, #inbox > :not(.botpanel):not([data-scrim])", function (n) { n.inert = on; });
  }
  function showPanel(name, from, quiet) {
    var p = panelFor(name);
    if (!p) return false;
    each(".botpanel", function (x) { x.hidden = x !== p; });
    var scrim = document.querySelector("[data-scrim]");
    if (scrim) scrim.hidden = false;
    setInert(true);
    var real = p.getAttribute("data-panel-for");
    var same = quiet && panelState && panelState.name === real;  // a live refresh re-shows the same panel
    var spend = same ? panelState.spend : (from ? null : fromSpend());
    panelState = { name: real, opener: same ? panelState.opener : openerFor(real, from), spend: spend };
    markFrom(p, spend);
    hideTip();
    hideNotes(null);
    if (!quiet) { setHash(real); p.querySelector("[data-bp-close]").focus({ preventScroll: true }); }
    return true;
  }
  function closePanel(restoreFocus) {
    var st = panelState;
    if (!st) return;
    panelState = null;
    each(".botpanel", function (x) { x.hidden = true; });
    var scrim = document.querySelector("[data-scrim]");
    if (scrim) scrim.hidden = true;
    setInert(false);
    if (st.spend) { location.href = st.spend.back; return; }
    if (botFromHash() !== null) setHash(null);
    if (restoreFocus) {
      var back = document.querySelector(st.opener) || document.querySelector('#sec-team [data-bot="' + esc(st.name) + '"]');
      if (back) back.focus();
    }
  }
  function trapTab(ev) {
    var p = document.querySelector(".botpanel:not([hidden])");
    if (!p) return;
    var items = [];
    each('button,[href],input,select,textarea,[tabindex]:not([tabindex="-1"])', function (n) { if (n.offsetParent !== null) items.push(n); }, p);
    var first = items[0], last = items[items.length - 1], at = document.activeElement;
    if (!items.length) { ev.preventDefault(); p.focus(); return; }
    if (!p.contains(at)) { ev.preventDefault(); first.focus(); return; }
    if (ev.shiftKey && (at === first || at === p)) { ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && at === last) { ev.preventDefault(); first.focus(); }
  }

  // Office desks: tap toggles the card (hover and focus work through CSS).
  document.addEventListener("click", function (ev) {
    var target = ev.target;
    // Reading or selecting a note keeps it; it goes away on Esc, on the next copy, or with a click elsewhere.
    if (target.closest && target.closest(".copied")) return;
    var opener = target.closest ? target.closest("button[data-bot]") : null;
    if (opener) { showPanel(opener.getAttribute("data-bot"), opener); return; }
    if (panelState && target.closest && (target.closest("[data-bp-close]") || target.hasAttribute("data-scrim"))) {
      closePanel(true);
      return;
    }
    var btn = target.closest ? target.closest("button[data-copy]") : null;
    var keep = btn ? btn.closest(".act-card").querySelector(".copied") : null;
    if (btn || !selectingNote()) hideNotes(keep);  // text selected in a note: a click elsewhere leaves it alone
    if (btn) {
      copyText(btn.getAttribute("data-copy")).then(function () { copied(btn, true); }, function () { copied(btn, false); });
      return;
    }
    var m = mark(target);
    if (m) {
      if (pinned === m) { hideTip(); } else { place(m); pinned = m; }
      return;
    }
    hideTip();
    var desk = target.closest ? target.closest(".desk") : null;
    each(".desk.open", function (d) {
      if (d !== desk) d.classList.remove("open");
    });
    if (desk) desk.classList.toggle("open");
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Tab" && panelState) { trapTab(ev); return; }
    if (ev.key === "Escape") {
      if (panelState) { ev.preventDefault(); closePanel(true); return; }
      hideTip();
      hideNotes(null);
      each(".desk.open", function (d) { d.classList.remove("open"); });
      if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    }
  });
  window.addEventListener("scroll", function () { if (!pinned) tip.hidden = true; replaceNotes(); }, { passive: true });
  // A link to a bot (#bot=Orion) opens its panel when the page loads.
  (function () {
    var name = botFromHash();
    if (name) showPanel(name, null);
  })();

  // Live mode (monitor.py --serve): fetch new data while the page is visible and
  // swap the content in place. The server decides how often Orca is actually read.
  var live = document.getElementById("live");
  if (!live || !window.fetch) return;
  var text = live.querySelector(".live-text");
  var state = {};
  try { state = JSON.parse(live.getAttribute("data-state") || "{}"); } catch (err) { state = {}; }
  var skew = state.now ? state.now - Date.now() : 0;
  var offline = false;
  var pollMs = Math.max(2, +live.dataset.poll || 10) * 1000;
  var timer = null, busy = false;
  var PARTS = ["header.top", "#inbox", "#panel-office", "#panel-timeline"];

  function clean(m) { return String(m).replace(/[\s.。]+$/, ""); }
  function fmt(s, vars) { return s.replace(/\{(\w+)\}/g, function (m, k) { return k in vars ? vars[k] : m; }); }
  function age(ms) {
    var s = Math.max(0, Math.round(ms / 1000));
    return s < 60 ? fmt(live.dataset.liveSec, { n: s }) : fmt(live.dataset.liveMin, { n: Math.floor(s / 60) });
  }
  function paint() {
    var now = Date.now() + skew;
    var msg, bad = false;
    if (state.fetched_at) {
      msg = fmt(live.dataset.liveAge, { age: age(now - state.fetched_at) });
      if (state.error) {
        bad = true;
        msg += " · " + fmt(live.dataset.liveError, {
          time: new Date(state.error_at - skew).toLocaleTimeString(), msg: clean(state.error) });
      }
    } else if (state.error) {
      bad = true;
      msg = fmt(live.dataset.liveNodata, { msg: clean(state.error) });
    } else {
      msg = live.dataset.liveLoading;
    }
    if (offline) { bad = true; msg += " · " + live.dataset.liveOffline; }
    text.textContent = msg;
    live.classList.toggle("live-bad", bad);
    // Data that may be old (Orca read failed, or the server stopped): dim what it says.
    root.classList.toggle("stale", bad && !!state.fetched_at);
    live.dataset.fetchedAt = state.fetched_at || "";
  }

  // Across a swap keep: open folds (by id; other <details> and desk cards by
  // position), the "Copied" note of each card, and the keyboard focus.
  function keyOf(el) {
    if (!el || el === document.body) return null;
    // The button of a card is found by its card (two cards may link to the same page).
    var card = el.matches(".act-card .go") && el.closest(".act-card");
    if (card && card.getAttribute("data-card")) return '.act-card[data-card="' + esc(card.getAttribute("data-card")) + '"] .go';
    if (el.matches("[data-bp-close]")) return ".botpanel:not([hidden]) [data-bp-close]";
    if (el.matches(".botpanel")) return ".botpanel:not([hidden])";
    if (el.matches("button[data-bot]")) {
      return (el.closest("#sec-spin") ? "#sec-spin" : "#sec-team") + ' [data-bot="' + esc(el.getAttribute("data-bot")) + '"]';
    }
    if (el.id) return "#" + esc(el.id);
    if (el.matches("button[data-copy]")) return 'button[data-copy="' + esc(el.getAttribute("data-copy")) + '"]';
    if (el.matches("a.go[href]")) return 'a.go[href="' + esc(el.getAttribute("href")) + '"]';
    var det = el.matches("summary") && el.parentElement;
    if (det && det.id) return "#" + esc(det.id) + " > summary";
    return null;
  }
  function openIndexes(el, sel, isOpen) {
    var out = [];
    each(sel, function (n, i) { if (isOpen(n)) out.push(i); }, el);
    return out;
  }
  function swap(html) {
    var doc = new DOMParser().parseFromString(html, "text/html");
    var missing = PARTS.some(function (sel) { return !document.querySelector(sel) || !doc.querySelector(sel); });
    if (missing) { location.reload(); return; }
    hideTip();
    var focusKey = keyOf(document.activeElement);
    var openPanelEl = document.querySelector(".botpanel:not([hidden])");
    var panelScroll = openPanelEl ? openPanelEl.scrollTop : 0;
    PARTS.forEach(function (sel) {
      var cur = document.querySelector(sel);
      var folds = {}, openOther = [], notes = [];
      each("details", function (n, i) { if (n.id) folds[n.id] = n.open; else if (n.open) openOther.push(i); }, cur);
      each(".act-card .copied:not([hidden])", function (n) {
        var card = n.closest(".act-card");
        if (card && card.getAttribute("data-card")) {
          notes.push({ card: card.getAttribute("data-card"), text: n.textContent, bad: n.classList.contains("bad") });
        }
      }, cur);
      var desks = openIndexes(cur, ".desk", function (n) { return n.classList.contains("open"); });
      cur.innerHTML = doc.querySelector(sel).innerHTML;
      // Folds keep what the reader did, open or closed; one that is new (or has no id) keeps its default.
      Object.keys(folds).forEach(function (id) { var d = document.getElementById(id); if (d && cur.contains(d)) d.open = folds[id]; });
      var ds = cur.querySelectorAll("details"), dk = cur.querySelectorAll(".desk");
      openOther.forEach(function (i) { if (ds[i] && !ds[i].id) ds[i].open = true; });
      desks.forEach(function (i) { if (dk[i]) dk[i].classList.add("open"); });
      notes.forEach(function (n) {
        var card = cur.querySelector('.act-card[data-card="' + esc(n.card) + '"]');
        var note = card && card.querySelector(".copied");
        if (!note) return;
        showNote(note, n.text, !n.bad);
        if (!n.bad) { clearTimeout(note._t); note._t = setTimeout(function () { note.hidden = true; }, 3000); }
      });
    });
    // The open panel stays open on the new data (if that bot is gone, it closes).
    if (panelState) {
      var again = panelFor(panelState.name);
      if (again && showPanel(panelState.name, null, true)) { again.scrollTop = panelScroll; } else { closePanel(false); }
    }
    if (focusKey) {
      var back = document.querySelector(focusKey);
      if (back && back.focus) back.focus({ preventScroll: true });
    }
    if (doc.title) document.title = doc.title;
    wire();
  }

  function poll() {
    clearTimeout(timer);
    timer = null;
    if (document.hidden || busy) return;  // nobody is looking: ask for nothing
    busy = true;
    fetch("data?have=" + encodeURIComponent(state.version || 0), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (data) {
        offline = false;
        skew = data.now - Date.now();
        var html = data.html;
        delete data.html;
        state = data;
        if (html) swap(html);
      })
      .catch(function () { offline = true; })
      .then(function () {
        busy = false;
        paint();
        if (!document.hidden) timer = setTimeout(poll, pollMs);
      });
  }
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && !timer && !busy) poll();
  });
  setInterval(paint, 1000);
  paint();
  timer = setTimeout(poll, pollMs);
})();
