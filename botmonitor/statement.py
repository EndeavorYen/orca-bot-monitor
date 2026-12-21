"""The spend statement: what the team's tokens bought, read top to bottom (design manager-view §5
option B, §6 M-3).

    headline -> four key numbers -> where the money went -> worth a look -> checked, not flagged
    (and what could not be checked) -> each bot

It draws the spend model (``spend.build``) and nothing else: no rule lives here, no text is read
to decide anything, nothing is scored or ranked. Every label comes with the values behind it and a
link one click away (the bot's panel in the inbox, or the task's PR / Orca command).

``page_model`` turns the spend model plus the snapshot into one language-neutral dict (task
numbers and titles, bot names, what is still being read); ``render_statement`` words it in a
language. ``demo_inputs`` builds the made-up demo statement from ``demo/spend.json``.
"""
import copy
import json
import os

from . import spend
from .i18n import SWITCH_TO, spend_strings, strings
from .render import Clock, _asset, _clip_text, e, item_number, render_lang_switch
from .rules import clean_note

PERIODS = ("7d", "30d")
DEFAULT_PERIOD = "7d"
NOTE_MAX = 200
TITLE_MAX = 90
ITEM_COMMAND = "orca bot item show {n}"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO_SPEND = os.path.join(HERE, "demo", "spend.json")

# Bar order and colour of each bucket (design §3.4), then the money nobody can place.
BAR = ("delivered", "in_progress_with_progress", "waiting_on_you", "done_without_evidence", "direction_changed",
       "in_progress_no_progress", "spinning", "canceled_by_bot", "canceled_unknown", "progress_unknown",
       "item_unknown", "unattributed")
WORTH_ORDER = ("busy_no_progress", "done_without_evidence", "cost_no_delivery", "overlap", "no_work")
STATUS_LABELS = ("busy_no_progress", "done_without_evidence", "cost_no_delivery", "overlap", "no_work",
                 "spinning", "canceled_split")


def period_of(value):
    """"7d" or "30d" from a query value; anything else is the default."""
    return value if value in PERIODS else DEFAULT_PERIOD


# ---------------------------------------------------------------- the page model

def _pending(spend_model, usage_model):
    """What is still being read: {"closers", "lookups", "logs", "total"} (all 0 when done)."""
    closers = int((spend_model or {}).get("closer_events_pending") or 0)
    sources = (usage_model or {}).get("sources") or {}
    lookups = int((sources.get("orca_cli") or {}).get("pending_lookups") or 0)
    logs = sum(int((sources.get(k) or {}).get(f) or 0) for k in ("claude_logs", "codex_logs") for f in ("pending", "stale"))
    return {"closers": closers, "lookups": lookups, "logs": logs, "total": closers + lookups + logs}


def _safe_note(text):
    """A free-text note as the page shows notes: links, ids and hashes taken out, clipped."""
    if not isinstance(text, str):
        return None
    return _clip_text(clean_note(text), NOTE_MAX) or None


def page_model(snap, spend_model, usage_model=None, redact=False, title=None):
    """Everything the statement shows, language-neutral. Item uids and dispatch ids never leave this
    function: tasks are keyed by a page-local ``ref`` (their number, or a neutral one when redacted)."""
    from .source import all_items
    bots = {b["id"]: b.get("name") or "" for b in snap.get("bots") or [] if isinstance(b, dict) and b.get("id")}
    items, neutral = {}, 0
    for bid in bots:
        for item in all_items(snap, bid):
            uid = item.get("uid")
            if not uid or uid in items:
                continue
            neutral += 1
            n = item_number(item.get("number"))
            url = None
            if not redact:
                for link in item.get("links") or []:
                    if link.get("kind") == "pr":
                        url = _web_url(link.get("url") or (link.get("pr") or {}).get("url"))
                        if url:
                            break
            items[uid] = {"number": None if redact else n, "neutral": neutral,
                          "title": None if redact else (item.get("title") or None),
                          "pr_url": url}
    return {"status": (spend_model or {}).get("status") or "off", "spend": spend_model or {},
            "pending": _pending(spend_model, usage_model), "bots": bots, "items": items,
            "redacted": bool(redact), "title": title, "now": (spend_model or {}).get("now") or snap.get("now"),
            "timezone": snap.get("timezone")}


def _web_url(value):
    from .analyze import _web_url as web
    return web(value)


# ---------------------------------------------------------------- formatting

def _money(value, currency, exact=True):
    if value is None:
        return ""
    sign = "$" if currency in (None, "USD") else ""
    tail = "" if sign else f" {currency}"
    if not exact and abs(value) >= 100:
        text = f"{value:,.0f}"
    elif abs(value) and abs(value) < 0.01:
        text = f"{value:.3f}"
    else:
        text = f"{value:,.2f}"
    return f"{sign}{text}{tail}"


def _tokens(n, t):
    n = int(n or 0)
    if n >= 1_000_000:
        return t["tokens_m"].format(n=f"{n / 1_000_000:.1f}".rstrip("0").rstrip("."))
    if n >= 10_000:
        return t["tokens_k"].format(n=f"{n / 1000:.0f}")
    return f"{n:,}"


def _count(row):
    """Token count of a row: spend aggregates have ``total_tokens`` (``tokens`` is per type there),
    labels and checked entries have ``tokens``."""
    row = row or {}
    if isinstance(row.get("total_tokens"), int):
        return row["total_tokens"]
    return row.get("tokens") if isinstance(row.get("tokens"), int) else 0


class _Fmt:
    """Money when there is a price table, tokens when there is not."""

    def __init__(self, spend_model, t):
        prices = spend_model.get("prices") or {}
        self.priced = bool(prices.get("configured"))
        self.currency = prices.get("currency")
        self.t = t

    def value(self, row):
        """The number a row is sorted and shared by: cost, or tokens without prices."""
        if not row:
            return 0
        if self.priced:
            return row.get("cost") or 0.0
        return _count(row)

    def amount(self, row, exact=True):
        if self.priced:
            return _money((row or {}).get("cost") or 0.0, self.currency, exact)
        return self.t("spent_tokens", tokens=_tokens(_count(row), self.t))

    def money(self, value, exact=True):
        return _money(value or 0.0, self.currency, exact) if self.priced else _tokens(value, self.t)


def _ref(pm, uid, t_main):
    """"task 161" (or "task #3" when redacted), or "" when the task is unknown."""
    info = pm["items"].get(uid)
    if not info:
        return ""
    if info["number"] is not None:
        return t_main["item_ref"].format(n=info["number"])
    return t_main["item_ref_redacted"].format(n=info["neutral"])


def _work(pm, uid, t_main):
    ref = _ref(pm, uid, t_main)
    info = pm["items"].get(uid) or {}
    if info.get("title") and ref:
        return f'{e(ref)} · {e(_clip_text(info["title"], TITLE_MAX))}'
    return e(ref)


def _why(code, entry, t, fmt):
    key = f"why_{code}"
    if key not in t:
        return t["why_unknown"]
    if code == "waiting_on_you":
        if fmt.priced and entry.get("waiting_on_you_cost") is not None:
            return t[key].format(money=fmt.money(entry["waiting_on_you_cost"]))
        return t["why_waiting_on_you_tokens"]
    if code in ("delivery_history_incomplete", "runs_history_incomplete"):
        return t[key].format(days=entry.get("listed_days", "?"))
    if code == "spend_history_incomplete":
        return t[key].format(days=entry.get("read_days", "?"))
    return t[key]


def _ne(code, t):
    key = f"ne_{code}"
    return t[key] if key in t else t["ne_unknown"]


# ---------------------------------------------------------------- sections

def _headline(pm, p, t, fmt, clock, first=""):
    delivered = p["delivery"]["delivered"]
    total = p["total"]
    spent_any = (total.get("total_tokens") or 0) > 0
    if pm["pending"]["total"]:
        what = (t("head_so_far_money", money=fmt.money(total.get("cost"), exact=False), n=delivered) if fmt.priced
                else t("head_so_far_tokens", tokens=_tokens(total.get("total_tokens"), t), n=delivered))
        head = t("head_collecting", n=pm["pending"]["total"])
        lede = t("head_so_far", what=what)
        cls = "collecting"
    elif not spent_any and not delivered:
        head, lede, cls = t["head_none"], "", "calm"
    elif fmt.priced:
        head, lede, cls = t("head_spent", money=fmt.money(total.get("cost"), exact=False), n=delivered), "", "calm"
    else:
        head, lede, cls = t("head_tokens", tokens=_tokens(total.get("total_tokens"), t), n=delivered), "", "calm"
    prices = pm["spend"].get("prices") or {}
    notes = [t("range", start=clock.day(p["start"]), end=clock.day(p["end"]))]
    if not prices.get("configured"):
        warn = f'<p class="st-note">{e(t["prices_none"])}</p>'
    else:
        notes.append(t("estimate", date=prices["as_of"]) if prices.get("as_of") else t["estimate_no_date"])
        warn = (f'<p class="st-warn" role="note">{e(t("prices_stale", date=prices.get("as_of") or "?"))}</p>'
                if prices.get("stale") else "")
    unpriced = total.get("unpriced_tokens") or 0
    if fmt.priced and unpriced:
        warn += f'<p class="st-note">{e(t("unpriced", tokens=_tokens(unpriced, t)))}</p>'
    lede_html = f'<p class="s-lede">{e(lede)}</p>' if lede else ""
    return (f'<section class="st-head {cls}" aria-labelledby="st-h-{p["days"]}">'
            f'<h1 id="st-h-{p["days"]}">{e(head)}</h1>{lede_html}{first}'
            f'<p class="s-range">{e(" · ".join(notes))}</p>{warn}</section>')


def _collecting(pm, t):
    pend = pm["pending"]
    if not pend["total"]:
        return ""
    parts = [t(k, n=pend[f]) for f, k in (("closers", "collecting_closers"), ("lookups", "collecting_lookups"),
                                           ("logs", "collecting_logs")) if pend[f]]
    return (f'<p class="st-collecting" role="status"><span class="s-dot" aria-hidden="true"></span>'
            f'{e(t("collecting_note", what=" · ".join(parts)))}</p>')


def _bucket_status_text(row, t):
    status = row.get("status")
    if status == "not_evaluated":
        return t("bucket_not_evaluated", why=_ne(row.get("reason"), t))
    if status == "partial":
        return t("bucket_partial", why=_ne(row.get("reason"), t))
    return ""


def _kpis(pm, p, t, fmt):
    d = p["delivery"]
    delivered = d["delivered"]
    att = p["attributed"]
    if delivered and fmt.priced and att.get("cost") is not None:
        per = _money(att["cost"] / delivered, fmt.currency)
    elif delivered and not fmt.priced:
        per = _tokens(att.get("total_tokens", 0) // delivered, t)
    else:
        per = t["kpi_per_delivery_none"]
    per_note = t("kpi_delivered_note", merged=d["L3"], checkable=d["L2"])
    cells = [(t["kpi_per_delivery"] if fmt.priced else t["kpi_per_delivery_tokens"], per, per_note, "")]
    for key, name in (("kpi_spinning", "spinning"), ("kpi_waiting", "waiting_on_you")):
        row = p["buckets"][name]
        if row.get("status") == "not_evaluated":
            cells.append((t[key], t["kpi_not_evaluated"], _ne(row.get("reason"), t), "ne"))
        else:
            note = t("kpi_partial", why=_ne(row.get("reason"), t)) if row.get("status") == "partial" else ""
            cells.append((t[key], fmt.amount(row), note, ""))
    cov = p["coverage"]
    cov_note = t("kpi_coverage", pct=_pct_text(cov["pct"])) if cov.get("pct") is not None else t["kpi_coverage_none"]
    cells.append((t["kpi_unattributed"], fmt.amount(p["unattributed"]), cov_note, "warn" if p["low_coverage"] else ""))
    out = "".join(f'<div class="s-kpi{" s-" + cls if cls else ""}"><div class="s-l">{e(label)}</div>'
                  f'<div class="s-v">{e(value)}</div><div class="s-n">{e(note)}</div></div>'
                  for label, value, note, cls in cells)
    warn = ""
    if p["low_coverage"]:
        warn = (f'<p class="st-warn" role="note">'
                f'{e(t("low_coverage", pct=_pct_text(cov["pct"]), min=_pct_text(cov["min_pct"])))}</p>')
    return f'<div class="s-kpis" role="group" aria-label="{e(t["kpi_aria"])}">{out}</div>{warn}'


def _pct_text(value):
    if value is None:
        return "?"
    return f"{value:.0f}" if float(value).is_integer() or value >= 10 else f"{value:.1f}"


def _where(pm, p, t, fmt):
    rows = []
    total_value = fmt.value(p["total"])
    for name in BAR:
        row = p["unattributed"] if name == "unattributed" else p["buckets"][name]
        value = fmt.value(row)
        status = "evaluated" if name == "unattributed" else row.get("status")
        if not value and status == "evaluated":
            continue
        rows.append((name, row, value, status))
    head = t["where_h"] if fmt.priced else t["where_h_tokens"]
    if not rows:
        return f'<h2>{e(head)}</h2><div class="s-card"><p class="s-none">{e(t["head_none"])}</p></div>'
    segs = "".join(
        f'<span class="s-seg b-{name}" style="width:{100.0 * value / total_value:.2f}%"></span>'
        for name, _row, value, _st in rows if value and total_value)
    bar = (f'<div class="s-bar" role="img" aria-label="{e(t["bar_aria"])}">{segs}</div>' if segs else "")
    lis = []
    for name, row, value, status in rows:
        pct = f"{100.0 * value / total_value:.0f}%" if total_value and value else ""
        extra = _bucket_status_text(row, t) if name != "unattributed" else ""
        amount = fmt.amount(row) if value or status == "evaluated" else ""
        lis.append(f'<li class="{"s-ne" if status == "not_evaluated" else ""}"><span class="s-sw b-{name}" aria-hidden="true"></span>'
                   f'<span class="s-lk">{e(t["b_" + name])}{f"<small>{e(extra)}</small>" if extra else ""}</span>'
                   f'<b>{e(amount)}</b><span class="s-pc">{e(pct)}</span></li>')
    w = p["waste"]
    note = ""
    if fmt.priced and w.get("candidate_cost"):
        note = f'<p class="s-note">{e(t("waste_note", money=fmt.money(w["candidate_cost"]), pct=_pct_text(w.get("candidate_share_pct"))))}</p>'
    elif not fmt.priced and w.get("candidate_tokens"):
        note = f'<p class="s-note">{e(t("waste_note", money=_tokens(w["candidate_tokens"], t), pct=_pct_text(w.get("candidate_share_pct"))))}</p>'
    return f'<h2>{e(head)}</h2><div class="s-card s-where">{bar}<ul class="s-legend">{"".join(lis)}</ul>{note}</div>'


def _label_name(label, t):
    return t[f"label_{label}"]


def _bot_link(pm, bot_id, t, inbox_href):
    name = pm["bots"].get(bot_id) or ""
    if not name:
        return ""
    href = f"{inbox_href}#bot={_quote(name)}"
    return (f'<a class="linkbtn" href="{e(href)}" aria-label="{e(t("open_bot_aria", bot=name))}">'
            f'{e(t("open_bot", bot=name))} →</a>')


def _quote(name):
    from urllib.parse import quote
    return quote(name, safe="")


def _task_action(pm, uid, t, t_main):
    """One click to the task: its PR when there is one, else the Orca command to open it."""
    info = pm["items"].get(uid)
    if not info or pm["redacted"]:
        return ""
    if info.get("pr_url"):
        return (f'<a class="linkbtn" href="{e(info["pr_url"])}" target="_blank" rel="noopener noreferrer">'
                f'{e(t["open_pr"])} →</a>')
    if info["number"] is None:
        return ""
    cmd = ITEM_COMMAND.format(n=info["number"])
    w = _ref(pm, uid, t_main)
    return (f'<button type="button" class="linkbtn copy" data-copy="{e(cmd)}"'
            f' data-copied="{e(t("copied", cmd=cmd, w=w))}" data-copy-failed="{e(t("copy_failed", cmd=cmd, w=w))}"'
            f' aria-label="{e(t("copy_task_aria", w=w))}">{e(t["copy_task"])}</button>')


def _evidence(entry, pm, t, fmt, clock):
    label = entry["label"]
    if label == "busy_no_progress":
        ev = entry.get("evidence") or {}
        a, b, c, d, x = ev.get("a") or {}, ev.get("b") or {}, ev.get("c") or {}, ev.get("d") or {}, ev.get("e") or {}
        median = a.get("median_per_item") or 0
        value = a.get("value") or 0
        # The item's own spend is one of the values the median is taken over, so it is never 0 here.
        lines = [t("ev_cost_multiple", money=fmt.money(value), x=f"{value / median:.1f}" if median else "?")]
        since = clock.day(b["since"]) if b.get("since") else "?"
        lines.append(t("ev_dispatches_reset" if b.get("reset_by_owner") else "ev_dispatches", n=b.get("dispatches", 0), since=since))
        if c.get("met"):
            lines.append(t["ev_no_status"])
        if d.get("skipped") or x.get("skipped"):
            lines.append(t["ev_skipped_role"])
        else:
            if d.get("met"):
                lines.append(t["ev_no_links"])
            if x.get("met"):
                lines.append(t("ev_no_commits", n=x.get("worktrees") or 1))
        return lines
    if label == "done_without_evidence":
        lines = [t["ev_closed_by"], t["ev_no_commit_since"]]
        if pm["redacted"]:
            lines.append(t["ev_notes_hidden"])
        else:
            means, note = _safe_note(entry.get("done_means")), _safe_note(entry.get("close_note"))
            lines.append(t("ev_done_means", text=means) if means else t["ev_no_done_means"])
            if note:
                lines.append(t("ev_close_note", text=note))
        return lines
    if label == "cost_no_delivery":
        return [t("ev_cost_no_delivery", money=fmt.amount(entry))]
    if label == "overlap":
        lines = []
        for ev in entry.get("evidence") or []:
            if ev.get("kind") == "pr":
                pr = ev.get("pr") or {}
                ref = f'{pr["repo"]}#{pr["number"]}' if pr.get("repo") and pr.get("number") is not None and not pm["redacted"] \
                    else t["pr_hidden"]
                lines.append(t("ev_overlap_pr", pr=ref))
            elif ev.get("kind") == "worktree":
                lines.append(t["ev_overlap_worktree"])
        return list(dict.fromkeys(lines))
    if label == "no_work":
        return [t["ev_no_work"], t["ev_idle_free"]]
    return []


def _entries(p, red, fmt):
    """Every label of the period plus the 30-day ones, by amount (largest first). Not a ranking of
    bots: the order only says where the most money sits."""
    entries = [(x, False) for x in p["labels"]] + [(x, True) for x in red["labels"]]
    entries.sort(key=lambda pair: (-fmt.value(pair[0]), WORTH_ORDER.index(pair[0]["label"])))
    return entries


def _who(pm, x):
    bots = x.get("bots") or [x.get("bot")]
    return " ↔ ".join(pm["bots"].get(b) or "" for b in bots if b)


def _first_look(pm, p, entries, t, fmt):
    """The first thing worth a look, inside the headline card: on a phone the list itself is below
    the first screen, so its first entry is named here with a link down to its evidence."""
    if not entries:
        return ""
    x, _ = entries[0]
    parts = [_label_name(x["label"], t), _who(pm, x)]
    if fmt.value(x):
        parts.append(fmt.amount(x))
    return (f'<p class="st-first"><a href="#look-{p["days"]}-1">{e(t("first_look", what=" · ".join(parts)))} ↓</a></p>')


def _worth(pm, p, red, t, t_main, fmt, clock, inbox_href, entries):
    head = t("look_h", n=len(entries)) if entries else t["look_none"]
    lis = []
    for i, (x, is_30d) in enumerate(entries, 1):
        label = x["label"]
        bots = x.get("bots") or [x.get("bot")]
        who = e(_who(pm, x))
        uid = x.get("item")
        work = _work(pm, uid, t_main) if uid else ""
        value = fmt.value(x)
        amount = f' · <span class="s-amt">{e(fmt.amount(x))}</span>' if value else ""
        span = f' · <span class="s-span">{e(t["look_30d"])}</span>' if is_30d else ""
        acts = (_task_action(pm, uid, t, t_main) if uid else "") + "".join(_bot_link(pm, b, t, inbox_href) for b in bots if b)
        ev = "".join(f"<li>{e(line)}</li>" for line in _evidence(x, pm, t, fmt, clock))
        lis.append(f'<li class="s-flag l-{label}" id="look-{p["days"]}-{i}"><div class="s-hd"><span class="s-k">{e(_label_name(label, t))}</span>'
                   f' · <b class="s-who">{who}</b>{amount}{span}</div>'
                   + (f'<div class="s-wk">{work}</div>' if work else "")
                   + f'<div class="s-acts">{acts}<span class="copied" role="status" aria-live="polite" hidden></span></div>'
                   f'<ul class="s-ev">{ev}</ul></li>')
    body = f'<ol class="s-flags">{"".join(lis)}</ol>' if lis else ""
    sub = f'<p class="s-sub2">{e(t["look_sub"])}</p>' if lis else ""
    return f'<h2 class="s-look-h">{e(head)}</h2>{sub}{body}'


def _checked(pm, p, red, t, fmt):
    groups = {}
    for x in p["checked_not_flagged"] + red["checked_not_flagged"]:
        key = (x["label"], x["reason"])
        g = groups.setdefault(key, {"bots": [], "n": 0, "entry": x, "value": 0})
        g["n"] += 1
        g["value"] += fmt.value(x)
        for b in x.get("bots") or [x.get("bot")]:
            name = pm["bots"].get(b)
            if name and name not in g["bots"]:
                g["bots"].append(name)
    rows = []
    for (label, reason), g in sorted(groups.items(), key=lambda kv: (-kv[1]["value"], WORTH_ORDER.index(kv[0][0]), kv[0][1])):
        who = ", ".join(g["bots"])
        count = f' · {e(t("checked_count", n=g["n"]))}' if g["n"] > 1 else ""
        rows.append(f'<li><b>{e(who)}</b>{count} · {e(t("checked_row", label=_label_name(label, t), why=_why(reason, g["entry"], t, fmt)))}</li>')
    body = f'<ul class="s-ex">{"".join(rows)}</ul>' if rows else f'<p class="s-ex s-none">{e(t["checked_none"])}</p>'
    return f'<h2>{e(t["checked_h"])}</h2><p class="s-sub2">{e(t["checked_sub"])}</p>{body}'


def _not_evaluated(pm, t):
    status = pm["spend"].get("labels_status") or {}
    rows = []
    for key in STATUS_LABELS:
        value = status.get(key) or "not_evaluated:unknown"
        if value == "evaluated":
            continue
        kind, _, why = value.partition(":")
        name = t[f"label_{key}"]
        text = _ne(why, t)
        if kind == "partial":
            text = t("kpi_partial", why=text)
        rows.append(f'<li><span class="s-ne-tag">{e(t["kpi_not_evaluated"] if kind != "partial" else name)}</span> '
                    f'{e(t("not_eval_row", label=name, why=text))}</li>')
    if not rows:
        return ""
    return (f'<h2>{e(t["not_eval_h"])}</h2><p class="s-sub2">{e(t["not_eval_sub"])}</p>'
            f'<ul class="s-ne-list">{"".join(rows)}</ul>')


def _ledger(pm, p, t, fmt):
    head = f'<h2>{e(t["ledger_h"])}</h2>'
    if not (p["attributed"].get("total_tokens") or 0) and (p["total"].get("total_tokens") or 0):
        return head + f'<p class="st-warn" role="note">{e(t["all_unattributed"])}</p>'
    bots = sorted(p["bots"].items(), key=lambda kv: (-fmt.value(kv[1]["spend"]), (kv[1].get("name") or "").lower()))
    rows = []
    for _bid, b in bots:
        sp = b["spend"]
        value = fmt.value(sp)
        d, c = b["delivery"], b["completion"]
        split = ""
        if value:
            segs = "".join(f'<span class="s-seg b-{n}" style="width:{100.0 * fmt.value(row) / value:.2f}%"></span>'
                           for n in BAR if n != "unattributed" for row in [b["buckets"].get(n) or {}] if fmt.value(row))
            split = f'<div class="s-bar s-mini" aria-hidden="true">{segs}</div>'
        role = f' <span class="s-role">{e(t["role_research"])}</span>' if b.get("role") in spend.NO_PR_ROLES else ""
        rows.append(
            f'<tr><th scope="row">{e(b.get("name") or "")}{role}</th>'
            f'<td class="s-num" data-l="{e(t["col_spend"])}">{e(fmt.amount(sp) if value else t["no_spend"])}</td>'
            f'<td data-l="{e(t["col_out"])}">{e(t("out_line", merged=d["L3"], checkable=d["L2"], said=d["L1"]))}</td>'
            f'<td data-l="{e(t["col_split"])}">{split}</td>'
            f'<td data-l="{e(t["col_open"])}">{e(t("open_line", open=c["open"], canceled=c["canceled"]))}</td></tr>')
    thead = "".join(f'<th scope="col">{e(t[k])}</th>' for k in ("col_bot", "col_spend", "col_out", "col_split", "col_open"))
    return (head + f'<p class="s-sub2">{e(t["ledger_sub"])}</p>'
            f'<table class="s-ledger"><thead><tr>{thead}</tr></thead><tbody>{"".join(rows)}</tbody></table>')


def _period_section(pm, key, t, t_main, clock, inbox_href):
    sp = pm["spend"]
    p = sp["periods"].get(key)
    if p is None:
        return ""
    fmt = _Fmt(sp, t)
    red = sp.get("redundancy") or {"labels": [], "checked_not_flagged": []}
    entries = _entries(p, red, fmt)
    # Still collecting: everything under the headline is shown faded, so no number reads as final.
    cls = "s-period s-pending" if pm["pending"]["total"] else "s-period"
    return (f'<section class="{cls}" data-period="{e(key)}">'
            + _headline(pm, p, t, fmt, clock, _first_look(pm, p, entries, t, fmt)) + _collecting(pm, t)
            + _kpis(pm, p, t, fmt) + _where(pm, p, t, fmt)
            + _worth(pm, p, red, t, t_main, fmt, clock, inbox_href, entries)
            + _checked(pm, p, red, t, fmt) + _not_evaluated(pm, t) + _ledger(pm, p, t, fmt)
            + '</section>')


# ---------------------------------------------------------------- page

def _period_switch(t, current, periods):
    links = "".join(
        f'<a href="?period={k}" data-period-to="{k}"{" aria-current=\"page\"" if k == current else ""}>{e(t["period_" + k])}</a>'
        for k in PERIODS if k in periods)
    return f'<nav class="s-periods" aria-label="{e(t["period_aria"])}">{links}</nav>'


def _message(text, cls="st-head calm"):
    return f'<section class="{cls}"><h1>{e(text)}</h1></section>'


def render_statement(pm, lang, period=DEFAULT_PERIOD, demo=False, links=None, inbox_href="index.html", live=False,
                     refresh=0, wording=None):
    """The statement page in ``lang``. ``period`` is shown first; the other is in the page too (the
    switch flips between them without a new read). ``links``: language -> this page in that language."""
    t = spend_strings(lang, wording)
    t_main = strings(lang)
    period = period_of(period)
    clock = Clock(pm.get("now") or 0, pm.get("timezone"), t_main)
    status = pm["status"]
    sp = pm["spend"]
    periods = [k for k in PERIODS if k in (sp.get("periods") or {})] if status == "ok" else []
    if periods and period not in periods:
        period = periods[0]
    notes = []
    if pm.get("now"):
        notes.append(t("generated", time=clock.stamp(pm["now"])))
    if pm["redacted"]:
        notes.append(t["redacted"])
    if demo:
        notes.append(t["demo"])
    if status == "ok":
        body = "".join(_period_section(pm, k, t, t_main, clock, inbox_href) for k in periods)
    elif status == "waiting":
        body = _message(t["waiting"], "st-head collecting")
    elif status in ("error",):
        body = _message(t["error"], "st-head warn")
    else:
        body = _message(t["off"], "st-head warn")
    switch, switch_css, switch_js = render_lang_switch(lang, t_main, links or {}, "live" if live else "static")
    title = pm.get("title") or t["page_title"]
    meta = f'<meta http-equiv="refresh" content="{int(refresh)}">' if refresh else ""
    top = (f'<header class="top st-top"><div class="row1">{switch}'
           f'<a class="back" href="{e(inbox_href)}">← {e(t["back"])}</a>'
           + (_period_switch(t, period, periods) if len(periods) > 1 else "")
           + f'</div><p class="team">{e(title)} · {e(t["page_title"])}</p>'
           f'<p class="sub">{e(" · ".join(notes))}</p></header>')
    script = _asset("statement.js")
    return (
        f'<!DOCTYPE html><html lang="{t["html_lang"]}" data-period="{e(period)}"><head><meta charset="utf-8">{meta}'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="color-scheme" content="light dark"><title>{e(t["page_title"])} · {e(title)}</title>'
        f'<style>{_asset("style.css")}{_asset("statement.css")}</style>{switch_css}</head><body class="statement">'
        f'{top}<main id="statement">{body}'
        f'<footer class="foot"><p>{e(t["foot"])}</p></footer></main>'
        f'{switch_js}<script>{script}</script></body></html>')


def waiting_model(title=None):
    return {"status": "waiting", "spend": {}, "pending": {"closers": 0, "lookups": 0, "logs": 0, "total": 0},
            "bots": {}, "items": {}, "redacted": False, "title": title, "now": None, "timezone": None}


# ---------------------------------------------------------------- demo

def _demo_ms(now, hours):
    return int(now - hours * 3600 * 1000)


def demo_inputs(snap, path=DEMO_SPEND, redact=False):
    """(snapshot, config, spend model) for the made-up demo statement: ``demo/spend.json`` laid over
    a copy of the demo snapshot. Reads no log and no Orca; the snapshot passed in is not changed."""
    with open(path, encoding="utf-8") as fh:
        spec = json.load(fh)
    snap = copy.deepcopy(snap)
    now = snap["now"]
    for b in snap["bots"]:
        days = (spec.get("bot_age_days") or {}).get(b["name"])
        if days is not None:
            b["createdAt"] = _demo_ms(now, days * 24)
    by_uid = {i["uid"]: i for items in snap["items"].values() for i in items}
    for uid, over in (spec.get("items") or {}).items():
        item = by_uid[uid]
        if "links" in over:
            item["links"] = [_demo_link(l, now) for l in over["links"]]
        for key in ("doneMeans", "closeNote"):
            if key in over:
                item[key] = over[key]
    events = snap.setdefault("events", {})
    for uid, evs in (spec.get("events") or {}).items():
        events[uid] = [{**ev, "at": _demo_ms(now, ev["h"])} for ev in evs]
        for ev in events[uid]:
            ev.pop("h", None)
    snap["closed_item_days"] = spec.get("closed_item_days", 30)
    snap["link_times_from_events"] = True
    cfg = {"prices": spec["prices"], "thresholds": {}, "bots": [{"name": n, "role": r} for n, r in (spec.get("roles") or {}).items()],
           "live_dispatch_states": ["working", "ready", "running"], "ok_run_statuses": ["completed", "dispatched"],
           "in_flight_run_statuses": ["dispatching", "running", "queued", "pending", "starting", "in_progress"],
           "skipped_run_statuses": ["skipped_precheck", "skipped"], "failed_run_statuses": ["dispatch_failed", "failed", "error"]}
    windows = {ctx: {"bot": w["bot"], "item": w["item"], "start": _demo_ms(now, w["start_h"]),
                     "end": _demo_ms(now, w["end_h"]) if w.get("end_h") is not None else None, "worktree": w.get("worktree")}
               for ctx, w in (spec.get("windows") or {}).items()}
    model_of = spec.get("models") or {}
    records = []
    for row in spec["records"]:
        h, bot, uid, model, tokens = row[0], row[1], row[2], row[3], row[4]
        records.append({"ts": _demo_ms(now, h), "tokens": [int(x) for x in tokens] + [0] * (5 - len(tokens)),
                        "model": model_of.get(model, model), "variant": None, "dispatch": None,
                        "bot": bot, "item": uid, "how": "public" if bot else "not_a_dispatch"})
    commits_at = {path: [_demo_ms(now, h) for h in hs] for path, hs in (spec.get("commits") or {}).items()}

    def commits(path, since, until):
        if path not in commits_at:
            return None
        return sum(1 for t in commits_at[path] if since <= t <= until)

    spin = [{**w, "start": _demo_ms(now, w["start_h"]), "end": _demo_ms(now, w["end_h"]) if w.get("end_h") is not None else None}
            for w in spec.get("spin") or []]
    for w in spin:
        w.pop("start_h", None)
        w.pop("end_h", None)
    model = spend.build(snap, cfg, records, windows, now=now, periods=[7, 30], spin=spin,
                        handoffs=spec.get("handoffs"), commits=commits, read_days=30, closed_item_days=30, runs_days=30,
                        redact=redact)
    return snap, cfg, model


def _demo_link(link, now):
    out = dict(link)
    for key in ("startedAt", "endedAt"):
        if f"{key}_h" in out:
            out[key] = _demo_ms(now, out.pop(f"{key}_h"))
    return out


def build_demo(snap, redact=False, title=None, path=DEMO_SPEND):
    """The demo statement's page model."""
    dsnap, _cfg, model = demo_inputs(snap, path, redact=redact)
    return page_model(dsnap, model, None, redact=redact, title=title)


def statement_links(lang, live):
    """{other language: href} for the switch on a statement page."""
    to = SWITCH_TO[lang]
    return {to: f"/{to}/spend" if live else static_name(to)}


def static_name(lang):
    """The statement's file in static mode: spend.html (English), spend.<lang>.html otherwise. Fixed per
    language, so the inbox links to it the same way whichever language is the default."""
    return "spend.html" if lang == "en" else f"spend.{lang}.html"

