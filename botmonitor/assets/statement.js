/* The spend statement: the period switch (both periods are in the page) and the copy buttons. */
(function () {
  "use strict";
  var root = document.documentElement;
  function show(period, push) {
    if (!document.querySelector('.s-period[data-period="' + period + '"]')) return;
    root.setAttribute("data-period", period);
    Array.prototype.forEach.call(document.querySelectorAll("[data-period-to]"), function (a) {
      if (a.getAttribute("data-period-to") === period) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    if (push) {
      try { history.replaceState(null, "", "?period=" + period + location.hash); } catch (err) { /* file:// quirks */ }
    }
  }
  var m = /(?:^|[?&])period=(7d|30d)(?:&|$)/.exec(location.search);
  if (m) show(m[1], false);
  document.addEventListener("click", function (ev) {
    var target = ev.target;
    var a = target.closest ? target.closest("[data-period-to]") : null;
    if (a) {
      ev.preventDefault();
      show(a.getAttribute("data-period-to"), true);
      return;
    }
    var btn = target.closest ? target.closest("button[data-copy]") : null;
    if (!btn) return;
    var note = btn.parentNode.querySelector(".copied");
    function done(good) {
      if (!note) return;
      note.textContent = btn.getAttribute(good ? "data-copied" : "data-copy-failed");
      note.className = "copied" + (good ? "" : " bad");
      note.hidden = false;
      clearTimeout(note._t);
      if (good) note._t = setTimeout(function () { note.hidden = true; }, 4000);
    }
    var value = btn.getAttribute("data-copy");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(value).then(function () { done(true); }, function () { done(false); });
    } else {
      done(false);
    }
  });
})();
