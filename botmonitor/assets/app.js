(function () {
  var root = document.documentElement;
  root.classList.add("js");
  function store(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
    } catch (err) { return null; }
  }

  // Tabs: URL hash wins, then the last tab used, then the first tab.
  var tabs = Array.prototype.slice.call(document.querySelectorAll("[data-tab]"));
  function show(name, remember) {
    var found = tabs.some(function (t) { return t.dataset.tab === name; });
    if (!found) name = tabs[0].dataset.tab;
    tabs.forEach(function (t) {
      var on = t.dataset.tab === name;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      document.getElementById("panel-" + t.dataset.tab).classList.toggle("active", on);
    });
    if (remember) store("obm.tab", name);
    hideTip();
  }
  tabs.forEach(function (t, i) {
    t.addEventListener("click", function () {
      show(t.dataset.tab, true);
      if (history.replaceState) history.replaceState(null, "", "#" + t.dataset.tab);
    });
    t.addEventListener("keydown", function (ev) {
      var d = ev.key === "ArrowRight" ? 1 : ev.key === "ArrowLeft" ? -1 : 0;
      if (!d) return;
      var next = tabs[(i + d + tabs.length) % tabs.length];
      next.click();
      next.focus();
    });
  });
  var hash = (location.hash || "").replace("#", "").split("&");
  show(hash[0] || store("obm.tab") || "report", !!hash[0]);

  // Timeline range: 24h or 7d, remembered too.
  var panel = document.getElementById("panel-timeline");
  function setRange(r) {
    panel.classList.toggle("tl-7d", r === "7d");
    Array.prototype.forEach.call(panel.querySelectorAll("[data-set-range]"), function (b) {
      b.setAttribute("aria-pressed", b.dataset.setRange === r ? "true" : "false");
    });
    store("obm.range", r);
    hideTip();
  }
  panel.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-set-range]");
    if (b) setRange(b.dataset.setRange);
  });
  setRange(hash.indexOf("7d") >= 0 ? "7d" : store("obm.range") === "7d" ? "7d" : "24h");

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

  // Headline links jump to the report section.
  Array.prototype.forEach.call(document.querySelectorAll("[data-goto]"), function (a) {
    a.addEventListener("click", function (ev) {
      ev.preventDefault();
      show(a.dataset.goto, true);
      var target = document.querySelector(a.getAttribute("href"));
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });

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

  // Office desks: tap toggles the card (hover and focus work through CSS).
  document.addEventListener("click", function (ev) {
    var m = mark(ev.target);
    if (m) {
      if (pinned === m) { hideTip(); } else { place(m); pinned = m; }
      return;
    }
    hideTip();
    var desk = ev.target.closest ? ev.target.closest(".desk") : null;
    Array.prototype.forEach.call(document.querySelectorAll(".desk.open"), function (d) {
      if (d !== desk) d.classList.remove("open");
    });
    if (desk) desk.classList.toggle("open");
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      hideTip();
      Array.prototype.forEach.call(document.querySelectorAll(".desk.open"), function (d) { d.classList.remove("open"); });
      if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    }
  });
  window.addEventListener("scroll", function () { if (!pinned) tip.hidden = true; }, { passive: true });
})();
