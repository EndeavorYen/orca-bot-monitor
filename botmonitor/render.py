"""Render the view model as one self-contained HTML page (no external files).

All wording happens here: the view model is language-neutral, so the same
model renders in any language (``render_page(model, lang=...)``).
"""
import datetime
import html
import json
import os

from .analyze import BLOCKERS, DAY_MS, HOUR_MS, SIGNALS
from .i18n import PSEUDO, SWITCH_TO, localize, strings
from .office import cubicle_svg, lounge_figure_svg, shirt_for

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

LEVEL_ICON = {"act": "!", "warn": "⚠", "info": "i", "ok": "✓"}
SIGNAL_ICON = {"needs_you": "?", "decided_idle": "✋", "mutual_wait": "⇄", "stalled_worker": "↻", "failed_run": "✕",
               "spinning": "Zz", "stale_planned": "◌", "long_wait": "◷", "watching": "◉", "paused": "Ⅱ",
               "run_in_flight": "…"}
BLOCKER_ICON = {"you": "!", "human": "☺", "bot": "⇄", "external": "◷", "idle": "◌", "working": "▶"}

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

    def day(self, ms):
        return self.dt(ms).strftime("%m-%d")

    def ago(self, ms):
        if not ms:
            return self.t["never"]
        h = (self.now - ms) / HOUR_MS
        if h < 1:
            return self.t["ago_min"].format(n=max(0, round(h * 60)))
        if h < 48:
            return self.t["ago_h"].format(n=f"{h:.1f}")
        return self.t["ago_d"].format(n=f"{h / 24:.1f}")


def _span(hours, t):
    return t["h_fmt"].format(n=f"{hours:.0f}") if hours < 48 else t["d_fmt"].format(n=f"{hours / 24:.1f}")


def tip_for(kind, t, th):
    h = {"decided_idle": th["decided_idle_hours"], "mutual_wait": th["mutual_wait_hours"],
         "stalled_worker": th["stalled_worker_hours"], "failed_run": th["failed_run_window_hours"],
         "spinning": th["spinning_hours"], "stale_planned": th["stale_planned_hours"],
         "long_wait": th["long_wait_hours"]}.get(kind, 0)
    return t[f"tip_{kind}"].format(h=h)


def signal_label(kind, t, th):
    return t[f"sig_{kind}"].format(d=round(th["long_wait_hours"] / 24))


def signal_why(sig, t, th):
    k = sig["kind"]
    h = sig.get("idle_hours", 0)
    if k == "needs_you":
        return t["why_needs_you"]
    if k == "decided_idle":
        return t["why_decided_idle"].format(d=sig["decided_days"], q=_span(sig["quiet_hours"], t))
    if k == "mutual_wait":
        return t["why_mutual_wait"].format(b=sig["target"], d=sig["wait_days"])
    if k == "stalled_worker":
        return t["why_stalled_worker"].format(n=sig.get("workers", 0), h=f"{h:.0f}")
    if k == "spinning":
        return t["why_spinning_lost" if sig.get("lost_worker") else "why_spinning"].format(h=f"{h:.0f}")
    if k == "stale_planned":
        return t["why_stale_planned"].format(d=f"{h / 24:.1f}")
    if k == "long_wait":
        return t["why_long_wait"].format(d=f"{h / 24:.1f}")
    if k == "failed_run":
        return t["why_failed_run"].format(n=sig.get("count", 1), h=th["failed_run_window_hours"])
    if k == "watching":
        return t["why_watching_schedule" if sig.get("how") == "schedule" else "why_watching_text"]
    if k == "paused":
        return t["why_paused"]
    return t["why_run_in_flight"].format(n=sig.get("count", 1))


def tag(level, label, tip, icon=None, sm=False):
    """A colored label with an icon; its explanation shows on hover, focus or tap."""
    icon = LEVEL_ICON.get(level, "") if icon is None else icon
    cls = f"tag {level}{' sm' if sm else ''}"
    return (f'<span class="{cls}" tabindex="0" data-tip="{e(tip)}">'
            f'<span class="ic" aria-hidden="true">{e(icon)}</span>{e(label)}</span>')


def signal_tag(kind, t, th, sm=False):
    return tag(SIGNALS[kind], signal_label(kind, t, th), tip_for(kind, t, th), SIGNAL_ICON[kind], sm)


def level_tag(level, t, n=None):
    label = t[f"lvl_{level}"] + (f" {n}" if n else "")
    return tag(level, label, t[f"tip_lvl_{level}"])


def work_cell(ref, title):
    if not title or title == ref:
        return e(ref)
    return f'{e(ref)} · {e(title[:90])}'


def _time(clock, at):
    return f'<time title="{e(clock.stamp(at)) if at else ""}">{e(clock.ago(at))}</time>'


def _table(head, rows, t, cls="grid stack"):
    return ('<div class="wrap"><table class="' + cls + '"><thead><tr>'
            + "".join(f'<th scope="col"{" class=num" if k.startswith("#") else ""}>{e(t[k.lstrip("#")])}</th>' for k in head)
            + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def _empty(text, ok=True):
    return f'<p class="empty">{"✓ " if ok else ""}{e(text)}</p>'


def _bot_order(bots):
    rank = {"act": 0, "warn": 1, "ok": 2}
    return sorted(bots, key=lambda b: (rank[b["level"]], -b["n_act"], -b["n_warn"], -b["open"], b["name"].lower()))


def blockers_text(blockers, t, limit=3):
    parts = [(k, n) for k, n in sorted(blockers.items(), key=lambda kv: (-kv[1], BLOCKERS.index(kv[0]))) if n]
    return "・".join(t[f"blks_{k}"].format(n=n) for k, n in parts[:limit])


# ---------------------------------------------------------------- headline

def render_headline(model, t):
    tot = model["totals"]
    act = model["act"]
    items = []
    mutual_seen = set()
    for s in act:
        if s["kind"] == "mutual_wait":
            pair = (s["bot"], s["target"])
            if pair in mutual_seen:
                continue
            mutual_seen.add(pair)
            n = sum(1 for x in act if x["kind"] == "mutual_wait" and (x["bot"], x["target"]) == pair)
            items.append(f'<li>{signal_tag("mutual_wait", t, model["thresholds"], sm=True)} '
                         f'{e(t["hl_mutual"].format(a=pair[0], b=pair[1], n=n))}</li>')
            continue
        items.append(f'<li>{signal_tag(s["kind"], t, model["thresholds"], sm=True)} <b>{e(s["bot"])}</b> · '
                     f'{work_cell(s["ref"], s["title"])}</li>')
    shown = items[:6]
    more = f'<li class="more">{e(t["hl_more"].format(n=len(items) - 6))}</li>' if len(items) > 6 else ""
    act_line = (t["hl_act"].format(n=len(act)) if act else t["hl_act_none"])
    warn_line = (t["hl_warn"].format(n=tot["warn"]) if tot["warn"] else t["hl_warn_none"])
    bots_line = t["hl_bots"].format(working=tot["working_bots"], waiting=tot["waiting_bots"], idle=tot["idle_bots"])
    return (
        f'<section class="headline" aria-label="{e(t["hl_aria"])}">'
        f'<div class="hl hl-act{" on" if act else ""}"><a href="#sec-act" data-goto="report">{e(act_line)}</a>'
        + (f'<ul>{"".join(shown)}{more}</ul>' if shown else "") + '</div>'
        f'<div class="hl hl-warn{" on" if tot["warn"] else ""}"><a href="#sec-warn" data-goto="report">{e(warn_line)}</a></div>'
        f'<div class="hl hl-bots"><span>{e(bots_line)}</span></div>'
        '</section>')


# ---------------------------------------------------------------- report

def _signal_rows(sigs, t, th, clock, with_level=False, note=False):
    rows = []
    for s in sigs:
        note_html = ""
        if note and s.get("note"):
            note_html = f'<td class="note">{e(s["note"])}</td>'
        elif note:
            note_html = '<td class="note"></td>'
        rows.append(
            f'<tr><th scope="row">{e(s["bot"])}</th><td>{signal_tag(s["kind"], t, th)}</td>'
            f'<td>{work_cell(s["ref"], s["title"])}</td><td>{e(signal_why(s, t, th))}</td>{note_html}'
            f'<td>{_time(clock, s["at"])}</td></tr>')
    return rows


def render_act(model, t, clock):
    th = model["thresholds"]
    if not model["act"]:
        return _empty(t["none_act"])
    rows = _signal_rows(model["act"], t, th, clock, note=True)
    return _table(["col_bot", "col_signal", "col_work", "col_why", "col_question", "col_last"], rows, t)


def render_mutual(model, t):
    if not model["mutual"]:
        return ""
    lis = []
    for m in model["mutual"]:
        d = max(x["wait_days"] for x in m["items"])
        works = t["list_sep"].join(e(x["ref"]) for x in m["items"])
        lis.append(f'<li><b>{e(m["from"])}</b> <span class="arrow" aria-label="{e(t["mutual_row"])}">→</span> '
                   f'<b>{e(m["to"])}</b> {tag("act", t["sig_mutual_wait"], tip_for("mutual_wait", t, model["thresholds"]), "⇄", sm=True)}'
                   f'<div class="sub2">{works} · {e(t["mutual_note"].format(n=len(m["items"]), d=d, b=m["to"]))}</div></li>')
    return f'<h3 class="h3">{e(t["mutual_h"])}</h3><ul class="mutual">{"".join(lis)}</ul>'


def render_warn(model, t, clock):
    th = model["thresholds"]
    body = (_table(["col_bot", "col_signal", "col_work", "col_why", "col_last"],
                   _signal_rows(model["warn"], t, th, clock), t)
            if model["warn"] else _empty(t["none_warn"]))
    return body + render_mutual(model, t)


def render_blockers(model, t, clock):
    total = sum(model["blockers"].values()) or 1
    segs, keys = [], []
    for k in BLOCKERS:
        n = model["blockers"][k]
        if not n:
            continue
        pct = n / total * 100
        label = f'{t["blk_" + k]} {n}'
        segs.append(f'<span class="seg-{k}" style="width:{pct:.2f}%" tabindex="0" data-tip="{e(label + " · " + t["tip_blk_" + k])}">'
                    f'{e(str(n)) if pct > 4 else ""}</span>')
    legend = "".join(
        f'<li><span class="sw seg-{k}" aria-hidden="true">{BLOCKER_ICON[k]}</span>{e(t["blk_" + k])} <b>{model["blockers"][k]}</b></li>'
        for k in BLOCKERS)
    groups = []
    for k in BLOCKERS:
        rows = [o for o in model["blocked_items"] if o["blocker"] == k]
        if not rows:
            continue
        lis = []
        for o in rows:
            extra = f' · {e(t["blk_waiting_on"].format(b=o["blocker_bot"]))}' if o.get("blocker_bot") else ""
            if o.get("paused"):
                extra += f' · {e(t["sig_paused"])}'
            note = f'<div class="sub2">{e(o["note"])}</div>' if o.get("note") else ""
            lis.append(f'<li><b>{e(o["bot"])}</b> · {work_cell(o["ref"], o["title"])}{extra} · '
                       f'<span class="muted">{e(clock.ago(o["at"]))}</span>{note}</li>')
        groups.append(f'<details class="blk"><summary><span class="sw seg-{k}" aria-hidden="true">{BLOCKER_ICON[k]}</span>'
                      f'{e(t["blk_" + k])} ({len(rows)})</summary><ul>{"".join(lis)}</ul></details>')
    b = model["wait_buckets"]
    buckets = "".join(
        f'<div class="bucket b-{k}"><b>{b[k]}</b><span>{e(t[lab])}</span></div>'
        for k, lab in (("lt1", "wait_lt1"), ("d1_3", "wait_1_3"), ("gt3", "wait_gt3")))
    longest = "".join(
        f'<li><b>{e(o["bot"])}</b> · {work_cell(o["ref"], o["title"])} · '
        f'<span class="muted">{e(t["days_fmt"].format(d=f"{(model["now"] - o["wait_since"]) / DAY_MS:.1f}"))}</span></li>'
        for o in model["longest_waits"])
    return (f'<div class="panelbox"><div class="stackbar" role="img" aria-label="{e(" · ".join(t["blk_" + k] + " " + str(model["blockers"][k]) for k in BLOCKERS))}">'
            f'{"".join(segs)}</div><ul class="blk-legend">{legend}</ul>{"".join(groups)}</div>'
            f'<h3 class="h3">{e(t["waits_h"])}</h3><div class="buckets">{buckets}</div>'
            + (f'<h3 class="h3">{e(t["longest_h"])}</h3><ol class="longest">{longest}</ol>' if longest else ""))


def render_trend(model, t, clock):
    tr = model["trend"]
    n = len(tr["days"])
    W, H, L, R, T, B = 960, 240, 34, 14, 14, 26
    top = max(tr["created"] + tr["done"] + [1])
    step = 5 if top <= 25 else 10 if top <= 60 else 20 if top <= 120 else 50
    ymax = ((top + step - 1) // step) * step
    x = lambda i: L + (W - L - R) * (i / max(1, n - 1))
    y = lambda v: T + (H - T - B) * (1 - v / ymax)
    grid = "".join(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="g"/>'
                   f'<text x="{L - 6}" y="{y(v) + 4:.1f}" class="yl">{v}</text>' for v in range(0, ymax + 1, step))
    xl = "".join(f'<text x="{x(i):.1f}" y="{H - 8}" class="xl">{e(clock.day(d))}</text>'
                 for i, d in enumerate(tr["days"]) if i % 2 == (n - 1) % 2)

    def line(vals, cls):
        pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))
        dots = "".join(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="3" class="{cls}"/>' for i, v in enumerate(vals))
        return f'<polyline points="{pts}" class="{cls}" fill="none"/>{dots}'

    svg = (f'<svg class="trend" viewBox="0 0 {W} {H}" role="img" aria-label="{e(t["trend_aria"])}">{grid}{xl}'
           f'{line(tr["created"], "l-created")}{line(tr["done"], "l-done")}</svg>')
    legend = (f'<ul class="trend-legend"><li><span class="ln l-created" aria-hidden="true"></span>{e(t["trend_created"])}</li>'
              f'<li><span class="ln l-done" aria-hidden="true"></span>{e(t["trend_done"])}</li>'
              f'<li class="open-now">{e(t["trend_open"].format(n=model["totals"]["open"]))}</li></ul>')
    nums = "".join(f'<tr><th scope="row">{e(clock.day(d))}</th><td class="num">{c}</td><td class="num">{dn}</td></tr>'
                   for d, c, dn in zip(tr["days"], tr["created"], tr["done"]))
    numbers = (f'<details class="nums"><summary>{e(t["trend_numbers"])}</summary><div class="wrap"><table class="grid mini"><thead><tr>'
               f'<th scope="col">{e(t["col_day"])}</th><th scope="col" class="num">{e(t["trend_created"])}</th>'
               f'<th scope="col" class="num">{e(t["trend_done"])}</th></tr></thead><tbody>{nums}</tbody></table></div></details>')

    def change(a, b):
        d = a - b
        if d > 0:
            return f'<span class="up">▲ {d}</span>'
        if d < 0:
            return f'<span class="down">▼ {-d}</span>'
        return '<span class="muted">＝</span>'

    bots = sorted(model["bots"], key=lambda b: b["name"].lower())
    tw = sum(b["done7"] for b in bots)
    lw = sum(b["done_prev7"] for b in bots)
    rows = [f'<tr class="team"><th scope="row">{e(t["team"])}</th><td class="num">{tw}</td><td class="num">{lw}</td><td class="num">{change(tw, lw)}</td></tr>']
    rows += [f'<tr><th scope="row">{e(b["name"])}</th><td class="num">{b["done7"]}</td><td class="num">{b["done_prev7"]}</td>'
             f'<td class="num">{change(b["done7"], b["done_prev7"])}</td></tr>' for b in bots]
    week = (f'<h3 class="h3">{e(t["week_h"])}</h3><p class="hint">{e(t["week_note"])}</p>'
            + _table(["col_bot", "#col_this_week", "#col_last_week", "#col_change"], rows, t, cls="grid mini"))
    return f'<div class="panelbox">{legend}{svg}{numbers}</div>{week}'


def render_overview(model, t, clock):
    th = model["thresholds"]
    rows = []
    for b in _bot_order(model["bots"]):
        c = b["counts"]
        n = b["n_act"] if b["level"] == "act" else b["n_warn"] if b["level"] == "warn" else None
        state = level_tag(b["level"], t, n)
        blk = blockers_text(b["blockers"], t)
        state += f'<div class="sub2">{e(blk)}</div>' if blk else ""
        paused = f' {tag("info", t["paused"], t["paused"], "Ⅱ", sm=True)}' if b["paused"] else ""
        failed = f'<div class="sub2 bad-text">{e(t["checks_failed"].format(n=b["failed24"]))}</div>' if b["failed24"] else ""
        rows.append(
            f'<tr><th scope="row">{e(b["name"])}{paused}</th><td>{state}</td>'
            f'<td class="num">{c["in_progress"]}</td><td class="num">{c["waiting"]}</td>'
            f'<td class="num">{c["needs_you"]}</td><td class="num">{c["planned"]}</td>'
            f'<td class="num">{b["workers"]}</td><td class="num">{len(b["done_today"])} / {b["done7"]}</td>'
            f'<td>{e(t["checks_fmt"].format(ok=b["ran24"], skip=b["skipped24"]))}{failed}</td>'
            f'<td>{_time(clock, b["last"])}</td></tr>')
    head = ["col_bot", "col_state", "#col_inprog", "#col_waiting", "#col_needs", "#col_planned", "#col_helpers",
            "#col_done", "col_checks", "col_last"]
    return _table(head, rows, t, cls="grid")


def render_info(model, t, clock):
    if not model["info"]:
        return _empty(t["none_info"], ok=False)
    return _table(["col_bot", "col_signal", "col_work", "col_why", "col_last"],
                  _signal_rows(model["info"], t, model["thresholds"], clock), t)


def render_how(model, t):
    th = model["thresholds"]
    kinds = list(SIGNALS)
    lis = [t["how_levels"], t["how_headline"]]
    lis += [f'{signal_label(k, t, th)}: {tip_for(k, t, th)}' for k in kinds]
    lis += [t["how_decided"], t["how_paused"], t["how_watching"], t["how_mutual"], t["how_blockers"],
            t["how_runs"], t["how_trend"], t["how_counts"]]
    return f'<details class="how" id="sec-how"><summary>{e(t["sec_how"])}</summary><ul>{"".join(f"<li>{e(x)}</li>" for x in lis)}</ul></details>'


def render_report(model, t, clock):
    def sec(key, title, body, extra=""):
        return f'<section class="sec" id="sec-{key}"><h2>{e(title)}{extra}</h2>{body}</section>'
    act_n = f' <span class="count act">{len(model["act"])}</span>' if model["act"] else ""
    warn_n = f' <span class="count warn">{len(model["warn"])}</span>' if model["warn"] else ""
    return (sec("act", t["sec_act"], render_act(model, t, clock), act_n)
            + sec("warn", t["sec_warn"], render_warn(model, t, clock), warn_n)
            + sec("blockers", t["sec_blockers"], render_blockers(model, t, clock))
            + sec("trend", t["sec_trend"], render_trend(model, t, clock))
            + sec("overview", t["sec_overview"], render_overview(model, t, clock))
            + sec("info", t["sec_info"], render_info(model, t, clock))
            + render_how(model, t))


# ---------------------------------------------------------------- office

def _doing(b, t):
    cur = b.get("current")
    if not cur:
        return ""
    w = cur["title"] if cur["title"] and cur["title"] != cur["ref"] else cur["ref"]
    if cur["paused"]:
        key = "doing_paused"
    elif cur["blocker"] == "idle" and cur["status"] == "in_progress":
        key = "doing_inprog"
    else:
        key = {"working": "doing_working", "you": "doing_you", "idle": "doing_idle"}.get(cur["blocker"], "doing_wait")
    return t[key].format(w=w)


def _desk_card(b, t, clock, th):
    c = b["counts"]
    done = "".join(f'<li>{work_cell(d["ref"], d["title"])} <span class="muted">{e(clock.short(d["at"])[6:])}</span></li>'
                   for d in b["done_today"][:8])
    done = f'<ul class="done">{done}</ul>' if done else f'<p class="muted">{e(t["today_none"])}</p>'
    sig = "".join(f'<li>{signal_tag(s["kind"], t, th, sm=True)} <span>{work_cell(s["ref"], s["title"][:40])}</span></li>'
                  for s in b["signals"] if SIGNALS[s["kind"]] != "info")
    sig = f'<ul class="sig">{sig}</ul>' if sig else ""
    blk = blockers_text(b["blockers"], t, limit=4)
    return (
        f'<div class="card" role="tooltip" id="card-{e(b["id"])}"><b>{e(b["name"])}</b> '
        f'{level_tag(b["level"], t, b["n_act"] or b["n_warn"] or None)}'
        f'<h4>{e(t["today_done"])} ({len(b["done_today"])})</h4>{done}{sig}'
        f'<dl><dt>{e(t["col_inprog"])}</dt><dd>{c["in_progress"]}</dd><dt>{e(t["col_waiting"])}</dt><dd>{c["waiting"]}</dd>'
        f'<dt>{e(t["col_planned"])}</dt><dd>{c["planned"]}</dd><dt>{e(t["col_helpers"])}</dt><dd>{b["workers"]}</dd>'
        f'<dt>{e(t["col_last"])}</dt><dd>{e(clock.ago(b["last"]))}</dd></dl>'
        + (f'<p class="muted">{e(blk)}</p>' if blk else "") + '</div>')


def render_office(model, t, clock):
    th = model["thresholds"]
    bots = sorted(model["bots"], key=lambda b: b["name"].lower())
    desks, loungers = [], []
    for b in bots:
        shirt = shirt_for(b["name"])
        if b["pose"] == "away":
            desks.append(f'<div class="desk empty" aria-hidden="true">{cubicle_svg("away", shirt)}'
                         f'<div class="plate"><span>{e(t["empty_desk"])}</span></div></div>')
            loungers.append(f'<figure class="lounge-seat"><div class="seat">{lounge_figure_svg(shirt)}</div>'
                            f'<figcaption>{e(b["name"])}</figcaption></figure>')
            continue
        flag = tag("act", t["lvl_act"] + f' {b["n_act"]}', t["tip_lvl_act"]) if b["level"] == "act" else ""
        pose_label = t[f"pose_{b['pose']}"]
        doing = _doing(b, t)
        light = "act" if b["level"] == "act" else "warn" if b["level"] == "warn" else "ok"
        desks.append(
            f'<div class="desk pose-{b["pose"]} lv-{b["level"]}" tabindex="0" aria-describedby="card-{e(b["id"])}">'
            f'<div class="flags">{flag}</div>'
            f'{cubicle_svg(b["pose"], shirt, light)}'
            f'<div class="plate"><b>{e(b["name"])}</b><span class="pose">{e(pose_label)}</span>'
            + (f'<span class="doing">{e(doing)}</span>' if doing else "")
            + f'</div>{_desk_card(b, t, clock, th)}</div>')
    lounge = ("".join(loungers) if loungers else f'<p class="empty">{e(t["lounge_empty"])}</p>')
    legend = "".join(f'<li><span class="lg lg-{p}" aria-hidden="true"></span>{e(t["pose_" + p])}</li>'
                     for p in ("typing", "waiting", "thinking", "sleeping", "stuck", "hand_raised", "away"))
    legend += f'<li class="lights"><span class="lt lt-ok"></span><span class="lt lt-warn"></span><span class="lt lt-act"></span>{e(t["light_h"])}</li>'
    return (f'<p class="hint">{e(t["office_hint"])}</p>'
            f'<div class="floor"><div class="desks">{"".join(desks)}</div>'
            f'<section class="lounge" aria-label="{e(t["lounge"])}"><h3>{e(t["lounge"])}</h3>'
            f'<div class="sofa-row">{lounge}</div></section></div>'
            f'<details class="legend" open><summary>{e(t["legend"])}</summary><ul>{legend}</ul></details>')


# ---------------------------------------------------------------- timeline

RUN_RANK = {"failed": 4, "in_flight": 3, "ok": 2, "skipped": 1}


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
    bars = []
    for w in sorted(tl["workers"], key=lambda w: w["start"]):
        if w["end"] < start or w["start"] > end:
            continue
        left = _pct(max(w["start"], start), start, span)
        width = max(0.6, _pct(min(w["end"], end), start, span) - left)
        state = t["worker_live"] if w["live"] else t["worker_done"]
        label = w["label"] or w["title"]
        tip = (f'{b["name"]} · {t["helper"]} {state}\n{clock.short(w["start"])} → '
               f'{t["tl_now"] if w["live"] else clock.short(w["end"])}\n{w["ref"]}'
               + (f' · {label[:80]}' if label and label != w["ref"] else ""))
        cls = "bar live" if w["live"] else "bar"
        bars.append(f'<button type="button" class="{cls}" style="left:{left:.2f}%;width:{width:.2f}%" aria-label="{e(tip)}"></button>')

    bins = {}
    for r in tl["runs"]:
        if start <= r["at"] <= end:
            bins.setdefault((r["at"] - start) // bin_ms, []).append(r)
    runs = []
    for k, rs in sorted(bins.items()):
        worst = max(rs, key=lambda r: RUN_RANK[r["cat"]])["cat"]
        cnt = {c: sum(1 for r in rs if r["cat"] == c) for c in ("ok", "skipped", "in_flight", "failed")}
        head = t["runs_n"].format(n=len(rs)) + " · " + ", ".join(f'{t["run_" + c]} {n}' for c, n in cnt.items() if n)
        lines = [f'{b["name"]} · {clock.short(start + k * bin_ms)}', head]
        for r in [r for r in rs if r["cat"] != "skipped"][:4]:
            lines.append(f'{clock.short(r["at"])} {r["name"][:50]} ({t["run_" + r["cat"]]})'
                         + (f': {r["error"][:80]}' if r["error"] and r["cat"] == "failed" else ""))
        left = _pct(start + k * bin_ms + bin_ms / 2, start, span)
        cls = "run " + {"in_flight": "flight"}.get(worst, worst)
        runs.append(f'<button type="button" class="{cls}" style="left:{left:.2f}%" aria-label="{e(chr(10).join(lines))}"></button>')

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
    items = [("bar live", "lg_worker_live"), ("bar", "lg_worker_done"), ("run ok", "lg_run_ok"),
             ("run flight", "lg_run_in_flight"), ("run failed", "lg_run_failed"), ("run skipped", "lg_run_skipped"),
             ("ev created", "lg_ev_created"), ("ev act", "lg_ev_act"), ("ev closed", "lg_ev_closed")]
    legend = '<ul class="tl-legend">' + "".join(
        f'<li><span class="{cls} sw" aria-hidden="true"></span>{e(t[k])}</li>' for cls, k in items) + "</ul>"
    toggle = (f'<div class="seg" role="group"><button type="button" data-set-range="24h" aria-pressed="true">{e(t["tl_24h"])}</button>'
              f'<button type="button" data-set-range="7d" aria-pressed="false">{e(t["tl_7d"])}</button></div>')
    skipped = (f'<label class="check"><input type="checkbox" id="show-skipped"> {e(t["tl_show_skipped"])}</label>')
    return (f'<div class="tl-head">{toggle}{skipped}</div>{legend}'
            + _timeline_range(model, t, clock, 24, 15 * 60 * 1000, "24h")
            + _timeline_range(model, t, clock, 24 * 7, 2 * HOUR_MS, "7d")
            + f'<p class="hint">{e(t["tl_hint"])}</p>')


# ---------------------------------------------------------------- page

LIVE_STRING_KEYS = ("live_age", "live_sec", "live_min", "live_loading", "live_error", "live_nodata", "live_offline", "live_note")
LIVE_STATE_SLOT = 'data-state=""'


def render_live_bar(t, live):
    """Status line for ``--serve`` mode. The server fills ``data-state`` per request."""
    attrs = "".join(f' data-{k.replace("_", "-")}="{e(t[k])}"' for k in LIVE_STRING_KEYS)
    return (f'<div id="live" class="live" role="status" aria-live="polite" data-poll="{int(live["poll"])}"'
            f' data-ttl="{int(live["ttl"])}" {LIVE_STATE_SLOT}{attrs}>'
            f'<span class="live-dot" aria-hidden="true"></span><span class="live-text">{e(t["live_loading"])}</span>'
            f'<span class="live-note">{e(t["live_note"].format(ttl=int(live["ttl"])))}</span></div>')


LANG_STORE_KEY = "orca-bot-monitor.lang"


def render_lang_switch(lang, t, links, mode="static", fixed=False):
    """The language switch: one link to the other language, labelled in that language.

    ``links`` maps each other language to its page (a file name in static
    mode, ``/?lang=..`` in ``--serve`` mode). The script beside it opens the
    reader's last choice, or the browser language when the config sets none.
    Returns ``(markup, css, script)``; all three are only this switch.
    """
    to = SWITCH_TO[lang]
    if to not in links:
        return "", "", ""
    other = strings(to)
    markup = (f'<nav class="langsw" aria-label="{e(t["lang_switch"])}" data-lang="{e(lang)}" data-mode="{e(mode)}"'
              f' data-fixed="{1 if fixed or lang == PSEUDO else 0}" data-alts="{e(json.dumps(links, sort_keys=True))}">'
              f'<a href="{e(links[to])}" hreflang="{e(other["html_lang"])}" lang="{e(other["html_lang"])}"'
              f' data-lang-to="{e(to)}">{e(other["lang_name"])}</a></nav>')
    css = f'<style id="langsw-css">{_asset("lang.css")}</style>'
    script = f'<script id="langsw-js">{_asset("lang.js").replace("__STORE_KEY__", LANG_STORE_KEY)}</script>'
    return markup, css, script


def render_waiting_page(language, title, live):
    """Shown in ``--serve`` mode until the first Orca read succeeds."""
    t = strings(language)
    title = title or t["default_title"]
    return (
        f'<!DOCTYPE html><html lang="{t["html_lang"]}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="color-scheme" content="light dark"><title>{e(title)}</title>'
        f'<style>{_asset("style.css")}</style></head><body>'
        f'<header class="top"><div class="titles"><h1>{e(title)}</h1>'
        f'<p class="sub">{e(t["source"])}</p></div></header>{render_live_bar(t, live)}'
        f'<div id="tip" role="status" hidden></div><script>{_asset("app.js")}</script></body></html>')


def render_page(model, refresh=0, demo=False, live=None, lang=None, links=None, fixed=False):
    """``live`` (``{"poll": s, "ttl": s}``) switches to ``--serve`` mode: no meta refresh, a live status line.

    ``lang`` defaults to the model's language. ``links`` (language -> URL of
    that language's page) adds the language switch; ``fixed`` means the config
    chose the language, so the browser language is not used.
    """
    lang = lang or model["language"]
    t = strings(lang)
    model = localize(model, t)
    switch, switch_css, switch_js = render_lang_switch(lang, t, links or {}, "live" if live else "static", fixed)
    clock = Clock(model["now"], model.get("timezone"), t)
    title = model["title"] or t["default_title"]
    notes = [t["generated"].format(time=clock.stamp(model["now"])), t["source"]]
    if model["redacted"]:
        notes.append(t["redacted"])
    if demo:
        notes.append(t["demo"])
    meta = f'<meta http-equiv="refresh" content="{int(refresh)}">' if refresh and not live else ""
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
        f'<style>{_asset("style.css")}</style>{switch_css}</head><body>'
        f'<header class="top"><div class="titles">{switch}<h1>{e(title)}</h1>'
        f'<p class="sub">{e(" · ".join(notes))}</p></div>{render_headline(model, t)}</header>'
        f'{render_live_bar(t, live) if live else ""}'
        f'<nav class="tabs" role="tablist">{tab_html}</nav>'
        f'<main>{panels}</main><div id="tip" role="status" hidden></div>'
        f'{switch_js}<script>{_asset("app.js")}</script></body></html>')
