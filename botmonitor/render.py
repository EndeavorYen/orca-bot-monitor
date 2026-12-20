"""Render the view model as one self-contained HTML page (no external files).

All wording happens here: the view model is language-neutral, so the same
model renders in any language (``render_page(model, lang=...)``).
"""
import datetime
import html
import json
import os

from .analyze import BLOCKERS, DAY_MS, HOUR_MS, SIGNALS
from .i18n import LANG_COOKIE, SWITCH_TO, localize, strings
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
    """One-line reason for an act or warn signal (the page shows no info signals)."""
    k = sig["kind"]
    h = sig.get("idle_hours", 0)
    if k == "needs_you":
        return t["why_needs_you"]
    if k == "decided_idle":
        return t["why_decided_idle"].format(d=sig["decided_days"], q=_span(sig["quiet_hours"], t))
    if k == "mutual_wait":
        return t["why_mutual_wait"].format(b=sig["target"], d=sig["wait_days"])
    if k == "stalled_worker":
        return t("why_stalled_worker", n=sig.get("workers", 0), h=f"{h:.0f}")
    if k == "spinning":
        return t["why_spinning_lost" if sig.get("lost_worker") else "why_spinning"].format(h=f"{h:.0f}")
    if k == "stale_planned":
        return t["why_stale_planned"].format(d=f"{h / 24:.1f}")
    if k == "long_wait":
        return t["why_long_wait"].format(d=f"{h / 24:.1f}")
    return t("why_failed_run", n=sig.get("count", 1), h=th["failed_run_window_hours"])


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


def _bot_order(bots):
    rank = {"act": 0, "warn": 1, "ok": 2}
    return sorted(bots, key=lambda b: (rank[b["level"]], -b["n_act"], -b["n_warn"], -b["open"], b["name"].lower()))


def blockers_text(blockers, t, limit=3):
    parts = [(k, n) for k, n in sorted(blockers.items(), key=lambda kv: (-kv[1], BLOCKERS.index(kv[0]))) if n]
    return "・".join(t[f"blks_{k}"].format(n=n) for k, n in parts[:limit])


# ---------------------------------------------------------------- inbox (the default page)
#
# One question first: does anything need me? The answer is one large sentence,
# then one card per thing, oldest wait first, each with one verb. Everything
# else is folded away below.

VERB = {"needs_you": "answer", "decided_idle": "nudge", "mutual_wait": "unblock"}
TITLE_MAX = 120
REASON_MAX = 200
ITEM_COMMAND = "orca bot item show {n}"


def _clip_text(text, n):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _work(ref, title):
    """"task 12 · title", or just the ref when the title adds nothing (always the case when redacted)."""
    if not title or title == ref:
        return e(ref)
    return f'{e(ref)} · {e(_clip_text(title, TITLE_MAX))}'


def wait_start(sig, now):
    """When the wait the card is about started: the decision for a nudge, the wait note for bots waiting on each other."""
    if sig["kind"] == "decided_idle":
        return now - sig["quiet_hours"] * HOUR_MS
    if sig["kind"] == "mutual_wait":
        return now - sig["wait_days"] * DAY_MS
    return sig["at"] or now


def action_items(model):
    """Things that need the owner, oldest wait first."""
    now = model["now"]
    return sorted(model["act"], key=lambda s: (wait_start(s, now), s["bot"].lower(), str(s["ref"])))


def _wait_span(ms, t):
    h = max(0.0, ms / HOUR_MS)
    if h < 1:
        return t["min_fmt"].format(n=max(1, round(h * 60)))
    return _span(h, t) if h >= 48 else t["h_fmt"].format(n=f"{h:.0f}" if h >= 10 else f"{h:.1f}")


def card_reason(sig, t, th, redacted):
    """One line. The owner's question when there is one; otherwise the structured why (never a wait note)."""
    if sig["kind"] == "needs_you" and sig.get("note") and not redacted:
        return _clip_text(sig["note"], REASON_MAX)
    return signal_why(sig, t, th)


def item_number(value):
    """A task number fit for the copy command: a positive whole number (int or digits), else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        n = int(value.strip())
        return n if n > 0 else None
    return None


def verb_button(sig, t, redacted):
    """One button per card. A link opens it; otherwise the button says it copies a command, and does."""
    verb = t["verb_" + VERB[sig["kind"]]]
    work = sig["ref"]
    if redacted:
        return f'<span class="go off" tabindex="0" data-tip="{e(t["verb_hidden"])}">{e(verb)}</span>'
    if sig.get("link"):
        return (f'<a class="go" href="{e(sig["link"])}" target="_blank" rel="noopener noreferrer"'
                f' aria-label="{e(t["verb_open"].format(verb=verb, w=work))}">{e(verb)} →</a>')
    n = item_number(sig.get("number"))
    if n is None:
        return f'<span class="go off">{e(verb)}</span>'
    cmd = ITEM_COMMAND.format(n=n)
    return (f'<button type="button" class="go copy" data-copy="{e(cmd)}"'
            f' data-copied="{e(t["copied"].format(cmd=cmd, w=work))}"'
            f' data-copy-failed="{e(t["copy_failed"].format(cmd=cmd, w=work))}"'
            f' aria-label="{e(t["verb_copy"].format(verb=verb, w=work))}">{e(t["verb_copy_label"].format(verb=verb))}</button>')


def render_answer(model, t, cards):
    tot = model["totals"]
    done = sum(len(b["done_today"]) for b in model["bots"])
    if cards:
        oldest = wait_start(cards[0], model["now"])
        sub = t["answer_sub_act"].format(age=_wait_span(model["now"] - oldest, t), warn=tot["warn"], done=done)
        return (f'<section class="answer act" aria-labelledby="answer"><h1 id="answer">{e(t("answer_act", n=len(cards)))}</h1>'
                f'<p>{e(sub)}</p></section>')
    return (f'<section class="answer calm" aria-labelledby="answer"><h1 id="answer">{e(t["answer_none"])}</h1>'
            f'<p>{e(t["answer_sub_calm"].format(warn=tot["warn"], done=done))}</p></section>')


def render_cards(model, t, clock, cards):
    if not cards:
        return ""
    th, red = model["thresholds"], model["redacted"]
    lis = []
    for i, s in enumerate(cards):
        who = e(s["bot"]) + (f' → {e(s["target"])}' if s.get("target") else "")
        since = wait_start(s, model["now"])
        lis.append(
            f'<li class="act-card{" first" if i == 0 else ""}"><div class="body">'
            f'<span class="kind">{e(signal_label(s["kind"], t, th))} · '
            f'<time title="{e(clock.stamp(since))}">{e(clock.ago(since))}</time></span>'
            f'<span class="title">{_work(s["ref"], s["title"])} <span class="who">· {who}</span></span>'
            f'<span class="why">{e(card_reason(s, t, th, red))}</span></div>'
            f'{verb_button(s, t, red)}<span class="copied" role="status" aria-live="polite" hidden></span></li>')
    return f'<ol class="acts" aria-label="{e(t["acts_aria"])}">{"".join(lis)}</ol>'


def _fold(key, title, body, open_=False):
    return (f'<details class="fold" id="sec-{key}"{" open" if open_ else ""}><summary>{e(title)}</summary>'
            f'{body}</details>')


def render_attention(model, t, clock):
    sigs = model["warn"]
    if not sigs:
        return ""
    th = model["thresholds"]
    rows = "".join(
        f'<li><span class="t"><b>{e(s["bot"])}</b> · {_work(s["ref"], s["title"])}'
        f'<small>{e(signal_why(s, t, th))}</small></span><span class="m">{_time(clock, s["at"])}</span></li>'
        for s in sigs)
    return _fold("attention", t("sec_attention", n=len(sigs)), f'<ul class="rows">{rows}</ul>')


def render_done(model, t, clock):
    done = sorted(((b["name"], d) for b in model["bots"] for d in b["done_today"]), key=lambda x: -x[1]["at"])
    if not done:
        return ""
    rows = "".join(
        f'<li><span class="t"><b>{e(name)}</b> · {_work(d["ref"], d["title"])}</span>'
        f'<span class="m">{_time(clock, d["at"])}</span></li>' for name, d in done)
    return _fold("done", t("sec_done", n=len(done)), f'<ul class="rows">{rows}</ul>')


def team_state(b):
    if b["level"] in ("act", "warn"):
        return b["level"]
    return b["mode"]


def render_team(model, t, clock):
    bots = _bot_order(model["bots"])
    if not bots:
        return _fold("team", t["sec_team"], f'<p class="none">{e(t["team_empty"])}</p>', open_=True)
    lis = []
    for b in bots:
        st = team_state(b)
        doing = _doing(b, t) or t["team_none"]
        paused = f'{e(t["paused"])} · ' if b["paused"] else ""
        lis.append(
            f'<li class="bot"><b>{e(b["name"])}</b> <span class="st st-{st}">{e(t["st_" + st])}</span>'
            f'<span class="bnow">{paused}{e(_clip_text(doing, TITLE_MAX))}</span>'
            f'<span class="m">{e(t["team_counts"].format(n=b["open"], done=len(b["done_today"])))} · '
            f'{_time(clock, b["last"])}</span></li>')
    return _fold("team", t["sec_team"], f'<ul class="bots">{"".join(lis)}</ul>')


def render_inbox(model, t, clock):
    cards = action_items(model)
    return (render_answer(model, t, cards) + render_cards(model, t, clock, cards)
            + render_attention(model, t, clock) + render_done(model, t, clock) + render_team(model, t, clock)
            + f'<footer class="foot"><p>{e(t["footer_how"])}</p>'
              f'<p><a href="#history" data-view-to="history">{e(t["footer_history"])}</a></p></footer>')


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

LIVE_STRING_KEYS = ("live_age", "live_sec", "live_min", "live_loading", "live_error", "live_nodata", "live_offline")
LIVE_STATE_SLOT = 'data-state=""'


def render_live_bar(t, live):
    """Status line for ``--serve`` mode. The server fills ``data-state`` per request."""
    attrs = "".join(f' data-{k.replace("_", "-")}="{e(t[k])}"' for k in LIVE_STRING_KEYS)
    return (f'<div id="live" class="live" role="status" aria-live="polite" data-poll="{int(live["poll"])}"'
            f' data-ttl="{int(live["ttl"])}" {LIVE_STATE_SLOT}{attrs}>'
            f'<span class="live-dot" aria-hidden="true"></span><span class="live-text">{e(t["live_loading"])}</span></div>')


LANG_STORE_KEY = "orca-bot-monitor.lang"


def render_lang_switch(lang, t, links, mode="static"):
    """The language switch: one link to the other language, labelled in that language.

    ``links`` maps each other language to its page (a file name in static
    mode, ``/<lang>/`` in ``--serve`` mode). The script beside it remembers a
    click; a static file then opens the reader's last choice (and never
    guesses from the browser language).
    Returns ``(markup, css, script)``; all three are only this switch.
    """
    to = SWITCH_TO[lang]
    if to not in links:
        return "", "", ""
    other = strings(to)
    markup = (f'<nav class="langsw" aria-label="{e(t["lang_switch"])}" data-lang="{e(lang)}" data-mode="{e(mode)}"'
              f' data-alts="{e(json.dumps(links, sort_keys=True))}">'
              f'<a href="{e(links[to])}" hreflang="{e(other["html_lang"])}" lang="{e(other["html_lang"])}"'
              f' data-lang-to="{e(to)}">{e(other["lang_name"])}</a></nav>')
    css = f'<style id="langsw-css">{_asset("lang.css")}</style>'
    script = f'<script id="langsw-js">{_asset("lang.js").replace("__STORE_KEY__", LANG_STORE_KEY).replace("__COOKIE__", LANG_COOKIE)}</script>'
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


def render_made_ago(model, t):
    """Static files: "made 3 h ago", filled in by the browser from the time the page was made."""
    fmts = "".join(f' data-{k.replace("_", "-")}="{e(t[k])}"' for k in ("ago_min", "ago_h", "ago_d", "made_ago"))
    return f'<p class="made" data-at="{int(model["now"])}"{fmts} hidden></p>'


def render_page(model, refresh=0, demo=False, live=None, lang=None, links=None):
    """``live`` (``{"poll": s, "ttl": s}``) switches to ``--serve`` mode: no meta refresh, a live status line.

    ``lang`` defaults to the model's language. ``links`` (language -> URL of
    that language's page) adds the language switch.
    """
    lang = lang or model["language"]
    t = strings(lang)
    model = localize(model, t)
    switch, switch_css, switch_js = render_lang_switch(lang, t, links or {}, "live" if live else "static")
    clock = Clock(model["now"], model.get("timezone"), t)
    title = model["title"] or t["default_title"]
    notes = [t["generated"].format(time=clock.stamp(model["now"])), t["source"]]
    if model["redacted"]:
        notes.append(t["redacted"])
    if demo:
        notes.append(t["demo"])
    meta = f'<meta http-equiv="refresh" content="{int(refresh)}">' if refresh and not live else ""
    # Office (?view=office, an easter egg) and History (the footer link) keep
    # their old render for now; neither is in the navigation.
    back = f'<p class="back"><a href="#" data-view-to="inbox">← {e(t["view_back"])}</a></p>'
    office_back = f'<p class="back"><a href="?" data-view-to="inbox">← {e(t["view_back"])}</a></p>'
    alt = (f'<section id="office" class="alt" aria-labelledby="h-office">{office_back}'
           f'<h2 id="h-office">{e(t["tab_office"])}</h2><div id="panel-office">{render_office(model, t, clock)}</div></section>'
           f'<section id="history" class="alt" aria-labelledby="h-history">{back}'
           f'<h2 id="h-history">{e(t["footer_history"])}</h2><div id="panel-timeline">{render_timeline(model, t, clock)}</div></section>')
    return (
        f'<!DOCTYPE html><html lang="{t["html_lang"]}"><head><meta charset="utf-8">{meta}'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="color-scheme" content="light dark"><title>{e(title)}</title>'
        f'<style>{_asset("style.css")}</style>{switch_css}</head><body>'
        f'<header class="top"><div class="titles">{switch}<p class="team">{e(title)}</p>'
        f'<p class="sub">{e(" · ".join(notes))}</p>{"" if live else render_made_ago(model, t)}</div></header>'
        f'{render_live_bar(t, live) if live else ""}'
        f'<main id="inbox">{render_inbox(model, t, clock)}</main>{alt}<div id="tip" role="status" hidden></div>'
        f'{switch_js}<script>{_asset("app.js")}</script></body></html>')
