"""Render the view model as one self-contained HTML page (no external files)."""
import datetime
import html
import os

from .analyze import SIGNALS, HOUR_MS, DAY_MS
from .i18n import strings
from .office import cubicle_svg, lounge_figure_svg, shirt_for

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

SIGNAL_ICON = {"spinning": "Zz", "stalled_worker": "↻", "failed_run": "✕", "stale_planned": "◌", "long_wait": "◷"}

e = html.escape


def _asset(name):
    with open(os.path.join(ASSETS, name), encoding="utf-8") as fh:
        return fh.read()


class Clock:
    def __init__(self, now_ms, tz_name, t):
        self.now = now_ms
        self.t = t
        self.tz = None
        if tz_name:
            try:
                from zoneinfo import ZoneInfo
                self.tz = ZoneInfo(tz_name)
            except Exception:
                self.tz = None

    def dt(self, ms):
        if self.tz is not None:
            return datetime.datetime.fromtimestamp(ms / 1000, self.tz)
        return datetime.datetime.fromtimestamp(ms / 1000).astimezone()

    def stamp(self, ms):
        return self.dt(ms).strftime("%Y-%m-%d %H:%M")

    def short(self, ms):
        return self.dt(ms).strftime("%m-%d %H:%M")

    def ago(self, ms):
        if not ms:
            return self.t["never"]
        h = (self.now - ms) / HOUR_MS
        if h < 1:
            return self.t["ago_min"].format(n=max(0, round(h * 60)))
        if h < 48:
            return self.t["ago_h"].format(n=f"{h:.1f}")
        return self.t["ago_d"].format(n=f"{h / 24:.1f}")


def signal_why(sig, t):
    k = sig["kind"]
    h = sig.get("idle_hours", 0)
    if k == "spinning":
        why = t["why_spinning"].format(h=h)
    elif k == "stalled_worker":
        why = t["why_stalled_worker"].format(n=sig.get("workers", 0), h=h)
    elif k == "stale_planned":
        why = t["why_stale_planned"].format(d=f"{h / 24:.1f}")
    elif k == "long_wait":
        why = t["why_long_wait"].format(d=f"{h / 24:.1f}")
    else:
        why = t["why_failed_run"].format(n=sig.get("count", 1), status=sig.get("status", ""))
    note = sig.get("note")
    return f"{why}: {note}" if note else why


def signal_tag(kind, t, short=False):
    sev = SIGNALS[kind]
    label = t[f"sig_{kind}"]
    return (f'<span class="tag {sev}"><span class="ic" aria-hidden="true">{SIGNAL_ICON[kind]}</span>'
            f'{e(label)}</span>')


def state_tag(bot, t):
    n = len(bot["signals"])
    if n:
        sev = "bad" if any(SIGNALS[s["kind"]] == "bad" for s in bot["signals"]) else "warn"
        label = t["state_1_signal"] if n == 1 else t["state_n_signals"].format(n=n)
        return f'<span class="tag {sev}"><span class="ic" aria-hidden="true">⚠</span>{e(label)}</span>'
    if bot["needs_you"]:
        return f'<span class="tag info"><span class="ic" aria-hidden="true">!</span>{e(t["state_needs"])}</span>'
    if not bot["open"]:
        return f'<span class="tag muted"><span class="ic" aria-hidden="true">–</span>{e(t["state_idle"])}</span>'
    return f'<span class="tag ok"><span class="ic" aria-hidden="true">✓</span>{e(t["state_ok"])}</span>'


def _bot_order(bots):
    def key(b):
        bad = sum(1 for s in b["signals"] if SIGNALS[s["kind"]] == "bad")
        return (-bad, -len(b["signals"]), -len(b["needs_you"]), -b["open"], b["name"].lower())
    return sorted(bots, key=key)


# ---------------------------------------------------------------- report

def render_report(model, t, clock):
    bots = _bot_order(model["bots"])
    rows = []
    for b in bots:
        c = b["counts"]
        failed = f' <span class="tag bad sm">{e(t["failed_n"].format(n=b["failed24"]))}</span>' if b["failed24"] else ""
        paused = f' <span class="tag muted sm">{e(t["paused"])}</span>' if b["paused"] else ""
        rows.append(
            f'<tr><th scope="row">{e(b["name"])}{paused}</th><td>{state_tag(b, t)}</td>'
            f'<td class="num">{c["in_progress"]}</td><td class="num">{c["waiting"]}</td>'
            f'<td class="num">{c["needs_you"]}</td><td class="num">{c["planned"]}</td>'
            f'<td class="num">{b["workers"]}</td><td class="num">{b["done24"]} / {b["done7"]}</td>'
            f'<td class="num">{b["ran24"]} / {b["runs24"]}{failed}</td>'
            f'<td><time title="{e(clock.stamp(b["last"])) if b["last"] else ""}">{e(clock.ago(b["last"]))}</time></td></tr>')
    overview = (
        '<div class="wrap"><table class="grid"><thead><tr>'
        + "".join(f'<th scope="col"{" class=num" if i > 1 and i < 9 else ""}>{e(t[k])}</th>' for i, k in enumerate(
            ["col_bot", "col_state", "col_inprog", "col_waiting", "col_needs", "col_planned", "col_workers",
             "col_done", "col_runs", "col_last"]))
        + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

    sig_rows = []
    for b in bots:
        for s in b["signals"]:
            ref = t["schedule"] if s["kind"] == "failed_run" else s["ref"]
            work = e(ref) if s["title"] == s["ref"] else f'{e(ref)} · {e(s["title"][:90])}'
            sig_rows.append(
                f'<tr><th scope="row">{e(b["name"])}</th><td>{signal_tag(s["kind"], t)}</td>'
                f'<td>{work}</td><td>{e(signal_why(s, t))}</td>'
                f'<td><time title="{e(clock.stamp(s["at"])) if s["at"] else ""}">{e(clock.ago(s["at"]))}</time></td></tr>')
    signals = (
        '<div class="wrap"><table class="grid stack"><thead><tr>'
        + "".join(f'<th scope="col">{e(t[k])}</th>' for k in ["col_bot", "col_signal", "col_work", "col_why", "col_last"])
        + "</tr></thead><tbody>" + "".join(sig_rows) + "</tbody></table></div>"
    ) if sig_rows else f'<p class="empty">✓ {e(t["no_signals"])}</p>'

    need_rows = []
    for b in bots:
        for n in b["needs_you"]:
            work = e(n["ref"]) if n["title"] == n["ref"] else f'{e(n["ref"])} · {e(n["title"][:90])}'
            need_rows.append(
                f'<tr><th scope="row">{e(b["name"])}</th><td>{work}</td><td>{e(n.get("note") or "")}</td>'
                f'<td><time>{e(clock.ago(n["at"]))}</time></td></tr>')
    needs = (
        '<div class="wrap"><table class="grid stack"><thead><tr>'
        + "".join(f'<th scope="col">{e(t[k])}</th>' for k in ["col_bot", "col_work", "col_note", "col_last"])
        + "</tr></thead><tbody>" + "".join(need_rows) + "</tbody></table></div>"
    ) if need_rows else f'<p class="empty">{e(t["no_needs"])}</p>'

    th = model["thresholds"]
    how = "".join(f"<li>{e(x)}</li>" for x in [
        t["how_spinning"].format(h=th["spinning_hours"]),
        t["how_stalled_worker"].format(h=th["stalled_worker_hours"]),
        t["how_stale_planned"].format(h=th["stale_planned_hours"]),
        t["how_long_wait"].format(h=th["long_wait_hours"]),
        t["how_failed_run"].format(h=th["failed_run_window_hours"]),
        t["how_needs"], t["how_counts"]])
    return (f'<h2>{e(t["overview"])}</h2>{overview}'
            f'<h2>{e(t["signals_h"])}</h2>{signals}'
            f'<h2>{e(t["needs_h"])}</h2>{needs}'
            f'<details class="how"><summary>{e(t["how_h"])}</summary><ul>{how}</ul></details>')


# ---------------------------------------------------------------- office

def _desk_card(b, t, clock):
    c = b["counts"]
    sig = "".join(f'<li>{signal_tag(s["kind"], t)} <span>{e(s["ref"] if s["kind"] != "failed_run" else t["schedule"])}'
                  f' · {e(signal_why(s, t))}</span></li>' for s in b["signals"][:6])
    sig = f'<ul class="sig">{sig}</ul>' if sig else ""
    return (
        f'<div class="card" role="tooltip" id="card-{e(b["id"])}"><b>{e(b["name"])}</b> {state_tag(b, t)}'
        f'<dl><dt>{e(t["col_inprog"])}</dt><dd>{c["in_progress"]}</dd><dt>{e(t["col_waiting"])}</dt><dd>{c["waiting"]}</dd>'
        f'<dt>{e(t["col_needs"])}</dt><dd>{c["needs_you"]}</dd><dt>{e(t["col_planned"])}</dt><dd>{c["planned"]}</dd>'
        f'<dt>{e(t["col_workers"])}</dt><dd>{b["workers"]}</dd><dt>{e(t["done_short"])}</dt><dd>{b["done24"]} / {b["done7"]}</dd>'
        f'<dt>{e(t["runs_short"])}</dt><dd>{b["ran24"]} / {b["runs24"]}</dd><dt>{e(t["col_last"])}</dt><dd>{e(clock.ago(b["last"]))}</dd></dl>'
        f'{sig}</div>')


def render_office(model, t, clock):
    bots = sorted(model["bots"], key=lambda b: b["name"].lower())
    desks, loungers = [], []
    for b in bots:
        shirt = shirt_for(b["name"])
        kinds = []
        for s in b["signals"]:
            if s["kind"] not in kinds:
                kinds.append(s["kind"])
        flags = "".join(signal_tag(k, t) for k in kinds[:2])
        if len(kinds) > 2:
            flags += f'<span class="tag muted">+{len(kinds) - 2}</span>'
        if b["needs_you"]:
            flags = f'<span class="tag info"><span class="ic" aria-hidden="true">!</span>{e(t["state_needs"])}</span>' + flags
        pose_label = t[f"pose_{b['pose']}"]
        desks.append(
            f'<div class="desk pose-{b["pose"]}" tabindex="0" aria-describedby="card-{e(b["id"])}">'
            f'<div class="flags">{flags}</div>'
            f'{cubicle_svg(b["pose"], shirt)}'
            f'<div class="plate"><b>{e(b["name"])}</b><span>{e(pose_label)}</span></div>'
            f'{_desk_card(b, t, clock)}</div>')
        if b["pose"] == "away":
            loungers.append(f'<figure class="lounge-seat"><div class="seat">{lounge_figure_svg(shirt)}</div>'
                            f'<figcaption>{e(b["name"])}</figcaption></figure>')
    lounge = ("".join(loungers) if loungers else f'<p class="empty">{e(t["lounge_empty"])}</p>')
    legend = "".join(f'<li><span class="lg lg-{p}" aria-hidden="true"></span>{e(t["pose_" + p])}</li>'
                     for p in ("typing", "stuck", "sleeping", "hand_raised", "thinking", "coffee", "away"))
    return (f'<p class="hint">{e(t["office_hint"])}</p>'
            f'<div class="floor"><div class="desks">{"".join(desks)}</div>'
            f'<section class="lounge" aria-label="{e(t["lounge"])}"><h3>{e(t["lounge"])}</h3>'
            f'<div class="sofa-row">{lounge}</div></section></div>'
            f'<details class="legend"><summary>{e(t["legend"])}</summary><ul>{legend}</ul></details>')


# ---------------------------------------------------------------- timeline

RUN_RANK = {"failed": 3, "ok": 2, "skipped": 1}


def _pct(at, start, span):
    return max(0.0, min(100.0, (at - start) / span * 100))


def _ticks(clock, start, end, days):
    out = []
    first = clock.dt(start).replace(minute=0, second=0, microsecond=0)
    if days:
        cur = first.replace(hour=0) + datetime.timedelta(days=1)
        step = datetime.timedelta(days=1)
        fmt = "%m-%d"
    else:
        cur = first + datetime.timedelta(hours=(3 - first.hour % 3) or 3)
        step = datetime.timedelta(hours=3)
        fmt = "%H:%M"
    while cur.timestamp() * 1000 < end:
        out.append((int(cur.timestamp() * 1000), cur.strftime(fmt)))
        cur += step
    return out


def _lane(b, t, clock, start, end, bin_ms):
    span = end - start
    tl = b["timeline"]
    # Worker segments.
    bars = []
    for w in sorted(tl["workers"], key=lambda w: w["start"]):
        if w["end"] < start or w["start"] > end:
            continue
        left = _pct(max(w["start"], start), start, span)
        width = max(0.6, _pct(min(w["end"], end), start, span) - left)
        state = t["worker_live"] if w["live"] else (w["state"] or t["worker_done"])
        label = w["label"] or w["title"]
        tip = (f'{b["name"]} · worker {state}\n{clock.short(w["start"])} → '
               f'{t["tl_now"] if w["live"] else clock.short(w["end"])}\n{w["ref"]}'
               + (f' · {label[:80]}' if label and label != w["ref"] else ""))
        cls = "bar live" if w["live"] else "bar"
        bars.append(f'<button type="button" class="{cls}" style="left:{left:.2f}%;width:{width:.2f}%" aria-label="{e(tip)}"></button>')

    # Runs, binned.
    bins = {}
    for r in tl["runs"]:
        if start <= r["at"] <= end:
            bins.setdefault((r["at"] - start) // bin_ms, []).append(r)
    runs = []
    for k, rs in sorted(bins.items()):
        worst = max(rs, key=lambda r: RUN_RANK[r["cat"]])["cat"]
        cnt = {c: sum(1 for r in rs if r["cat"] == c) for c in ("ok", "skipped", "failed")}
        head = t["runs_n"].format(n=len(rs)) + " · " + ", ".join(
            f'{t["run_" + c]} {n}' for c, n in cnt.items() if n)
        lines = [f'{b["name"]} · {clock.short(start + k * bin_ms)}', head]
        for r in [r for r in rs if r["cat"] != "skipped"][:4]:
            lines.append(f'{clock.short(r["at"])} {r["name"][:50]} ({r["status"]})'
                         + (f': {r["error"][:80]}' if r["error"] and r["cat"] == "failed" else ""))
        left = _pct(start + k * bin_ms + bin_ms / 2, start, span)
        runs.append(f'<button type="button" class="run {worst}" style="left:{left:.2f}%" aria-label="{e(chr(10).join(lines))}"></button>')

    # Item events, binned.
    ebins = {}
    for ev in tl["events"]:
        if start <= ev["at"] <= end:
            ebins.setdefault((ev["at"] - start) // bin_ms, []).append(ev)
    evs = []
    for k, es in sorted(ebins.items()):
        es.sort(key=lambda x: x["at"])
        kinds = {x["kind"] for x in es}
        cls = "closed" if "closed" in kinds else ("created" if "created" in kinds else "act")
        lines = [f'{b["name"]} · ' + t["events_n"].format(n=len(es))]
        for x in es[:5]:
            title = x["ref"] if x["title"] == x["ref"] else f'{x["ref"]} · {x["title"][:60]}'
            lines.append(f'{clock.short(x["at"])} {t["ev_" + x["kind"]]}: {title}')
        if len(es) > 5:
            lines.append(t["more"].format(n=len(es) - 5))
        left = _pct(start + k * bin_ms + bin_ms / 2, start, span)
        evs.append(f'<button type="button" class="ev {cls}" style="left:{left:.2f}%" aria-label="{e(chr(10).join(lines))}"></button>')

    return (f'<div class="lane"><div class="lane-name">{e(b["name"])}</div><div class="track">'
            f'<div class="row r-w" data-row="{e(t["tl_workers"])}">{"".join(bars)}</div>'
            f'<div class="row r-r" data-row="{e(t["tl_runs"])}">{"".join(runs)}</div>'
            f'<div class="row r-e" data-row="{e(t["tl_items"])}">{"".join(evs)}</div>'
            f'</div></div>')


def _timeline_range(model, t, clock, hours, bin_ms, key):
    end = model["now"]
    start = end - hours * HOUR_MS
    ticks = _ticks(clock, start, end, days=hours > 48)
    grid = "".join(
        f'<span class="tick{" odd" if n % 2 else ""}" style="left:{p:.2f}%">{"" if p > 94 else f"<i>{e(lbl)}</i>"}</span>'
        for n, (at, lbl) in enumerate(ticks) for p in [_pct(at, start, end - start)])
    lanes = "".join(_lane(b, t, clock, start, end, bin_ms) for b in sorted(model["bots"], key=lambda b: b["name"].lower()))
    return (f'<div class="tl" data-range="{key}"><div class="lane axis"><div class="lane-name"></div>'
            f'<div class="track">{grid}<span class="now-label">{e(t["tl_now"])}</span></div></div>'
            f'<div class="lanes"><div class="gridlines">{grid}<span class="now"></span></div>{lanes}</div></div>')


def render_timeline(model, t, clock):
    legend = (
        f'<ul class="tl-legend">'
        f'<li><span class="bar live sw" aria-hidden="true"></span>worker {e(t["worker_live"])}</li>'
        f'<li><span class="bar sw" aria-hidden="true"></span>worker {e(t["worker_done"])}</li>'
        f'<li><span class="run ok sw" aria-hidden="true"></span>{e(t["run_ok"])}</li>'
        f'<li><span class="run skipped sw" aria-hidden="true"></span>{e(t["run_skipped"])}</li>'
        f'<li><span class="run failed sw" aria-hidden="true"></span>{e(t["run_failed"])}</li>'
        f'<li><span class="ev created sw" aria-hidden="true"></span>{e(t["ev_created"])}</li>'
        f'<li><span class="ev act sw" aria-hidden="true"></span>{e(t["ev_activity"])}</li>'
        f'<li><span class="ev closed sw" aria-hidden="true"></span>{e(t["ev_closed"])}</li></ul>')
    toggle = (f'<div class="seg" role="group"><button type="button" data-set-range="24h" aria-pressed="true">{e(t["tl_24h"])}</button>'
              f'<button type="button" data-set-range="7d" aria-pressed="false">{e(t["tl_7d"])}</button></div>')
    return (f'<div class="tl-head">{toggle}{legend}</div>'
            + _timeline_range(model, t, clock, 24, 15 * 60 * 1000, "24h")
            + _timeline_range(model, t, clock, 24 * 7, 2 * HOUR_MS, "7d")
            + f'<p class="hint">{e(t["tl_hint"])}</p>')


# ---------------------------------------------------------------- page

def render_page(model, refresh=0, demo=False):
    t = strings(model["language"])
    clock = Clock(model["now"], model.get("timezone"), t)
    tot = model["totals"]
    title = model["title"] or t["default_title"]
    sub = [t["generated"].format(time=clock.stamp(model["now"])),
           t["summary"].format(bots=tot["bots"], flagged=tot["flagged"], needs=tot["needs_you"], workers=tot["workers"])]
    notes = [t["source"]]
    if model["redacted"]:
        notes.append(t["redacted"])
    if demo:
        notes.append(t["demo"])
    meta = f'<meta http-equiv="refresh" content="{int(refresh)}">' if refresh else ""
    tabs = [("report", t["tab_report"]), ("office", t["tab_office"]), ("timeline", t["tab_timeline"])]
    tab_html = "".join(
        f'<button type="button" role="tab" id="tab-{k}" aria-controls="panel-{k}" data-tab="{k}"'
        f' aria-selected="{"true" if i == 0 else "false"}">{e(label)}</button>' for i, (k, label) in enumerate(tabs))
    panels = (
        f'<section role="tabpanel" id="panel-report" aria-labelledby="tab-report" class="panel">{render_report(model, t, clock)}</section>'
        f'<section role="tabpanel" id="panel-office" aria-labelledby="tab-office" class="panel">{render_office(model, t, clock)}</section>'
        f'<section role="tabpanel" id="panel-timeline" aria-labelledby="tab-timeline" class="panel">{render_timeline(model, t, clock)}</section>')
    return (
        f'<!DOCTYPE html><html lang="{t["html_lang"]}"><head><meta charset="utf-8">{meta}'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="color-scheme" content="light dark"><title>{e(title)}</title>'
        f'<style>{_asset("style.css")}</style></head><body>'
        f'<header class="top"><div class="titles"><h1>{e(title)}</h1>'
        f'<p class="sub">{e(" · ".join(sub))}</p><p class="sub">{e(" ".join(notes))}</p></div>'
        f'<nav class="tabs" role="tablist">{tab_html}</nav></header>'
        f'<main>{panels}</main><div id="tip" role="status" hidden></div>'
        f'<script>{_asset("app.js")}</script></body></html>')
