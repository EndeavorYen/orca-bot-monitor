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
  window.addEventListener("hashchange", function () { view(); window.scrollTo(0, 0); });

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
  function copied(btn, good) {
    var card = btn.closest(".act-card");
    var note = card && card.querySelector(".copied");
    if (!note) return;
    note.textContent = btn.getAttribute(good ? "data-copied" : "data-copy-failed");
    note.classList.toggle("bad", !good);
    note.hidden = false;
    clearTimeout(note._t);
    if (good) note._t = setTimeout(function () { note.hidden = true; }, 6000);
  }
  function hideNotes(except) {
    each(".act-card .copied:not([hidden])", function (n) { if (n !== except) { clearTimeout(n._t); n.hidden = true; } });
  }

  // Static files: how long ago the page was made, from the time written into it.
  var made = document.querySelector("p.made[data-at]");
  function madeAgo() {
    if (!made) return;
    var h = Math.max(0, (Date.now() - +made.getAttribute("data-at")) / 3600000);
    var ago = h < 1 ? fill(made.dataset.agoMin, Math.round(h * 60))
      : h < 48 ? fill(made.dataset.agoH, h.toFixed(1)) : fill(made.dataset.agoD, (h / 24).toFixed(1));
    made.textContent = made.dataset.madeAgo.replace("{ago}", ago);
    made.hidden = false;
  }
  function fill(s, n) { return String(s).replace("{n}", n); }
  madeAgo();
  if (made) setInterval(madeAgo, 30000);

  // Office desks: tap toggles the card (hover and focus work through CSS).
  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("button[data-copy]") : null;
    var keep = btn ? btn.closest(".act-card").querySelector(".copied") : null;
    hideNotes(keep);
    if (btn) {
      copyText(btn.getAttribute("data-copy")).then(function () { copied(btn, true); }, function () { copied(btn, false); });
      return;
    }
    var m = mark(ev.target);
    if (m) {
      if (pinned === m) { hideTip(); } else { place(m); pinned = m; }
      return;
    }
    hideTip();
    var desk = ev.target.closest ? ev.target.closest(".desk") : null;
    each(".desk.open", function (d) {
      if (d !== desk) d.classList.remove("open");
    });
    if (desk) desk.classList.toggle("open");
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      hideTip();
      hideNotes(null);
      each(".desk.open", function (d) { d.classList.remove("open"); });
      if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    }
  });
  window.addEventListener("scroll", function () { if (!pinned) tip.hidden = true; }, { passive: true });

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
  function esc(v) { return window.CSS && CSS.escape ? CSS.escape(v) : String(v).replace(/["\\]/g, "\\$&"); }
  function keyOf(el) {
    if (!el || el === document.body) return null;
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
    PARTS.forEach(function (sel) {
      var cur = document.querySelector(sel);
      var openIds = [], openOther = [], notes = [];
      each("details", function (n, i) { if (n.open) { if (n.id) openIds.push(n.id); else openOther.push(i); } }, cur);
      each(".act-card .copied:not([hidden])", function (n) {
        var b = n.parentNode.querySelector("button[data-copy]");
        if (b) notes.push({ cmd: b.getAttribute("data-copy"), text: n.textContent, bad: n.classList.contains("bad") });
      }, cur);
      var desks = openIndexes(cur, ".desk", function (n) { return n.classList.contains("open"); });
      cur.innerHTML = doc.querySelector(sel).innerHTML;
      openIds.forEach(function (id) { var d = document.getElementById(id); if (d && cur.contains(d)) d.open = true; });
      var ds = cur.querySelectorAll("details"), dk = cur.querySelectorAll(".desk");
      openOther.forEach(function (i) { if (ds[i] && !ds[i].id) ds[i].open = true; });
      desks.forEach(function (i) { if (dk[i]) dk[i].classList.add("open"); });
      notes.forEach(function (n) {
        var b = cur.querySelector('button[data-copy="' + esc(n.cmd) + '"]');
        var note = b && b.closest(".act-card").querySelector(".copied");
        if (!note) return;
        note.textContent = n.text;
        note.classList.toggle("bad", n.bad);
        note.hidden = false;
        if (!n.bad) note._t = setTimeout(function () { note.hidden = true; }, 3000);
      });
    });
    if (focusKey) {
      var again = document.querySelector(focusKey);
      if (again && again.focus) again.focus({ preventScroll: true });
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
