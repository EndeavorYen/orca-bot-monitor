/* Language switch.
   Static files: each file shows its own language. ?lang=<other> opens the
   other file; otherwise the page only follows the reader's own earlier click
   on the switch (localStorage). It never guesses from the browser language,
   so a single shared file always shows what it says.
   --serve: the server picks the language (?lang= > last click, kept in a
   cookie > config > browser) and puts it in the path (/en/, /zh-TW/); this
   script only remembers the click. */
(function () {
  "use strict";
  var nav = document.querySelector("nav.langsw");
  if (!nav) return;
  var KEY = "__STORE_KEY__";
  var COOKIE = "__COOKIE__";
  var cur = nav.getAttribute("data-lang");
  var live = nav.getAttribute("data-mode") === "live";
  var alts = {};
  try { alts = JSON.parse(nav.getAttribute("data-alts") || "{}"); } catch (err) { alts = {}; }
  function has(obj, k) { return Object.prototype.hasOwnProperty.call(obj, k); }

  function stored() { try { return localStorage.getItem(KEY); } catch (err) { return null; } }
  function store(v) {
    try { localStorage.setItem(KEY, v); } catch (err) { /* private mode */ }
    if (live) document.cookie = COOKIE + "=" + encodeURIComponent(v) + "; path=/; max-age=31536000; SameSite=Strict";
  }

  // The rest of the address (?view=office, #history) goes along to the other
  // language; only ?lang= is dropped, since the target page is that language.
  function carry() {
    var q = location.search.replace(/^\?/, "").split("&").filter(function (p) {
      return p && !/^lang(?:=|$)/i.test(p);
    }).join("&");
    return (q ? "?" + q : "") + location.hash;
  }

  // On the document, not the link: --serve swaps the header (and this link) in place.
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest ? ev.target.closest("nav.langsw a[data-lang-to]") : null;
    if (!a) return;
    store(a.getAttribute("data-lang-to"));
    a.setAttribute("href", a.getAttribute("href").split(/[?#]/)[0] + carry());
  });
  if (live) return;

  var known = {};  // lower-case code -> code, only languages this page can open
  Object.keys(alts).concat([cur]).forEach(function (c) { known[c.toLowerCase()] = c; });
  function lookup(v) {
    if (typeof v !== "string") return null;
    v = v.toLowerCase();
    return has(known, v) ? known[v] : null;
  }
  function go(code, keepQuery) {
    if (!code || code === cur || !has(alts, code)) return;
    location.replace(alts[code] + (keepQuery ? location.search + location.hash : carry()));
  }

  var m = /[?&]lang=([^&#]*)/.exec(location.search);
  var raw = null;
  if (m) { try { raw = decodeURIComponent(m[1]); } catch (err) { raw = null; } }
  var asked = lookup(raw);  // unknown or malformed ?lang= counts as none
  if (asked) { go(asked, true); return; }
  go(lookup(stored()), false);
})();
