/* Language switch. Order: ?lang= > the reader's last choice on this page
   (localStorage) > the config's language > the browser language. The page
   was already rendered for ?lang= or the config; this only follows the last
   choice, or the browser language when the config sets none. */
(function () {
  "use strict";
  var nav = document.querySelector("nav.langsw");
  if (!nav) return;
  var KEY = "__STORE_KEY__";
  var cur = nav.getAttribute("data-lang");
  var live = nav.getAttribute("data-mode") === "live";
  var alts = {};
  try { alts = JSON.parse(nav.getAttribute("data-alts") || "{}"); } catch (err) { alts = {}; }

  function stored() { try { return localStorage.getItem(KEY); } catch (err) { return null; } }
  function store(v) { try { localStorage.setItem(KEY, v); } catch (err) { /* private mode */ } }

  // On the document, not the link: --serve swaps the header (and this link) in place.
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest ? ev.target.closest("nav.langsw a[data-lang-to]") : null;
    if (a) store(a.getAttribute("data-lang-to"));
  });

  var known = {};
  Object.keys(alts).concat([cur]).forEach(function (c) { known[c.toLowerCase()] = c; });
  function go(code, keepQuery) {
    if (!code || code === cur || !alts[code]) return;
    location.replace(alts[code] + (keepQuery ? location.search : "") + location.hash);
  }

  var m = /[?&]lang=([^&#]*)/.exec(location.search);
  var asked = m ? known[decodeURIComponent(m[1]).toLowerCase()] : null;  // unknown ?lang= counts as none
  if (asked) { go(asked, !live); return; }
  // --serve puts an asked-for language in the path (/zh-TW/): that is a choice too.
  if (live && location.pathname !== "/" && location.pathname !== "/index.html") return;
  if (nav.getAttribute("data-fixed") === "1" && !stored()) return;
  var want = stored();
  if (!want) want = /^zh/i.test(navigator.language || "") ? "zh-TW" : "en";
  go(known[String(want).toLowerCase()]);
})();
