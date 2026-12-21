// The bot panel's "spend and output" section (monitor.py --spend only): its markup waits in
// #bp-spend-data and goes into the panel when the panel opens, so the inbox page carries no money.
(function () {
  "use strict";
  var data = {};
  try { data = JSON.parse(document.getElementById("bp-spend-data").textContent) || {}; } catch (err) { return; }
  function fill(panel) {
    var slot = panel.querySelector("[data-spend-slot]");
    if (!slot || slot.getAttribute("data-filled")) return;
    var html = data[slot.getAttribute("data-spend-slot")];
    if (typeof html !== "string") return;
    slot.innerHTML = html;
    slot.setAttribute("data-filled", "1");
  }
  function watch(panel) {
    if (!panel.hidden) fill(panel);
    new MutationObserver(function () { if (!panel.hidden) fill(panel); })
      .observe(panel, { attributes: true, attributeFilter: ["hidden"] });
  }
  var panels = document.querySelectorAll(".botpanel");
  for (var i = 0; i < panels.length; i++) watch(panels[i]);
})();
