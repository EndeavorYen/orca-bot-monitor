"""Spend metrics and labels: what the team's tokens bought. Model only; no page shows it yet.

Design: docs/design/manager-view.md §3 (definitions), §6 M-2 and §7 (D1-D8). Built from

    the usage attribution   (``usage.build(..., keep=...)``: each message tied to a dispatch, item, bot)
    the snapshot            (items, links, events, runs; PR state is what Orca last saw, no ``gh``)
    the config              (``prices`` with ``as_of``; ``thresholds``; ``bots`` with ``role``)

and three small optional inputs the snapshot cannot give:

    spin       the S1-S3 idle-spinning windows (``spin_windows`` takes them from the view model's
               ``history`` rules). They are the hits of now, not a record of past spinning.
               Without it the model says ``spin_source: unavailable`` and the spinning bucket is
               "not evaluated": never "no spinning".
    handoffs   formal bot-to-bot handoffs (``bot_requests`` and the like).
    commits    ``commits(worktree_path, since_ms, until_ms) -> int | None`` (``git_commits`` reads git).

Rules this module keeps (design §3 principles):

* No LLM, no keyword or text matching, no message text. Every test below reads a structured
  field (status, event kind and actor, link kind, link state, PR state, time, number).
* Activity (tokens, dispatches, commits, lines) is never output. L0 is reported, not counted.
* No scores, no ranks. Labels are "worth a look" with their evidence; each has exclusions, and
  an exclusion that applies is recorded as ``checked_not_flagged`` with a reason code.
* A label is raised only when every piece of its evidence holds. An exclusion whose data is not
  available (no events for a closed item, no git, no handoff list, unknown bot age) is not
  "assumed absent": the label is not raised and the entry says ``..._unverifiable`` / ``..._unavailable``.
* A price missing for a model leaves its tokens out of the totals ("unpriced"), never counted as 0.
  No price table at all: tokens only, cost ``None``.
"""
import os
import statistics
import subprocess
import sys
import time

from . import history, usage
from .config import DEFAULTS, bot_roles, threshold

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS
REDUNDANCY_DAYS = 30            # "cost, no delivery", overlap and "no work" always look this far (D2)
RUNS_LISTED_DAYS = 7            # source.collect lists automation runs this far back
NO_PR_ROLES = ("research", "review")   # owner-declared (config ``bots``); their L1 "done" counts as delivered (D8)
GIT_TIMEOUT = 10
GIT_LOG_LIMIT = 500

# Buckets in the order a message is tried (design §3.4), with whether the money is waste.
# "candidate": a waste candidate; "review": the owner should check; "no": not waste;
# "unknown": the model cannot tell and does not guess.
BUCKETS = (
    ("delivered", "no"),
    ("spinning", "candidate"),
    ("canceled_by_bot", "candidate"),
    ("direction_changed", "no"),
    ("canceled_unknown", "unknown"),
    ("waiting_on_you", "no"),
    ("done_without_evidence", "review"),
    ("in_progress_with_progress", "no"),
    ("in_progress_no_progress", "candidate"),
    # Whether the item moved cannot be told (no events for it, or a PR / URL link with no time), or
    # the item was delivered before the period: never "no progress", never a waste candidate.
    ("progress_unknown", "unknown"),
    ("item_unknown", "unknown"),    # tied to a bot's dispatch, but the item is not in the snapshot
)
WASTE_KIND = dict(BUCKETS)
CLOSER_BUCKETS = ("canceled_by_bot", "direction_changed")   # need to know who closed the item

LABELS = ("busy_no_progress", "done_without_evidence", "cost_no_delivery", "overlap", "no_work")


# ---------------------------------------------------------------- inputs

def off(reason="off"):
    """The model when there is nothing to build from (usage is off, demo mode)."""
    return {"status": reason}


def git_commits(path, since_ms, until_ms):
    """Commits on a worktree's HEAD with a commit time in [since_ms, until_ms]; None when git or the
    folder cannot answer. Read-only: ``git log`` takes no locks and runs no hooks."""
    if not isinstance(path, str) or not os.path.isdir(path):
        return None
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        proc = subprocess.run(["git", "-C", path, "log", "-n", str(GIT_LOG_LIMIT), "--format=%ct", "HEAD"],
                              capture_output=True, text=True, timeout=GIT_TIMEOUT, env=env, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    stamps = [int(x) * 1000 for x in proc.stdout.split() if x.isdigit()]
    return sum(1 for t in stamps if since_ms <= t <= until_ms)


def spin_windows(view, snap):
    """The S1 and S3 hits of the view model (``history``) as ``build(spin=...)`` windows, or None
    when the view has no spin model.

    S1 is about the bot (item None): from the start of its window to now. ``build`` lets any bot-wide
    window take only what would otherwise be "in progress, no progress" (the ``no_progress_only``
    mark is kept for readers; it is the only behaviour now). S3 is about one item, from
    its first counted attempt to now; it is left out when that item's events could not be read,
    because a status change may have restarted the count. S2 is not here: it says a schedule keeps
    failing, and no spend can be tied to that schedule's runs."""
    bots = view.get("bots") if isinstance(view, dict) else None
    if not isinstance(bots, list) or not all(isinstance(b, dict) and isinstance(b.get("spin"), dict) for b in bots):
        return None
    known = snap.get("events") or {}
    out = []
    for b in bots:
        for hit in b["spin"].get("hits") or []:
            rule = hit.get("rule")
            if rule == "S1":
                item, start, end = None, hit.get("since"), None
            elif rule == "S3" and hit.get("uid") in known:
                item, start, end = hit["uid"], hit.get("first_at"), None
            else:
                continue
            window = {"bot": b.get("id"), "item": item, "start": start, "end": end}
            if rule == "S1":
                window["no_progress_only"] = True
            out.append(window)
    return out


def spin_gaps(view, snap):
    """Why ``spin_windows`` of the same view does not cover everything (empty when it does)."""
    if spin_windows(view, snap) is None:
        return []
    known, gaps = snap.get("events") or {}, set()
    for b in view["bots"]:
        if b["spin"].get("s1_excluded") == "watching":
            gaps.add("s1_watch_unmatched")      # a watch that cannot be tied to its runs: S1 not judged
        if any(h.get("rule") == "S3" and h.get("uid") not in known for h in b["spin"].get("hits") or []):
            gaps.add("s3_events_unavailable")
    return sorted(gaps)


def records_from_usage(keep):
    """({records}, {dispatch windows}) from the dict ``usage.build(keep=...)`` filled.

    A record is one deduplicated message: time, token counts, model, and the dispatch / bot / item
    it was attributed to (all None when it was not). No text is ever in it."""
    messages, assigned, dispatches = keep.get("messages") or {}, keep.get("assigned") or {}, keep.get("dispatches") or {}
    records = []
    for key, msg in messages.items():
        ctx, how = assigned.get(key, (None, "not_a_dispatch"))
        d = dispatches.get(ctx) if ctx else None
        records.append({"ts": msg["ts"], "tokens": list(msg["tokens"]), "model": msg.get("model"),
                        "variant": msg.get("variant"), "dispatch": ctx if d else None,
                        "bot": d["bot"] if d else None, "item": d["item"] if d else None,
                        "how": how if d else "unattributed"})
    windows = {ctx: {"bot": d["bot"], "item": d["item"], "start": d["start"], "end": d["end"],
                     "worktree": d.get("worktree")} for ctx, d in dispatches.items()}
    return records, windows


# ---------------------------------------------------------------- small helpers

def _num(th, key):
    """A numeric threshold; a bad value gives the default. ``busy_cost_amount`` may stay null (off)."""
    default = DEFAULTS["thresholds"][key]
    value = (th or {}).get(key)
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value <= 0:
        return default
    return value


def _pct(part, whole):
    return round(100.0 * part / whole, 1) if whole else None


def _link_time(link, evs):
    """When a link was added or started (ms), or None. PR, URL and file links carry no time: it is
    that of the newest ``linked`` / ``made`` event that added them."""
    if link.get("kind") == "dispatch":
        return usage.any_ms(link.get("startedAt"))
    own = usage.any_ms(link.get("createdAt") or link.get("addedAt"))
    if own is not None:
        return own
    added = f"{link.get('kind')}:{link.get('ref')}"
    times = [e.get("at") for e in evs or [] if added in (e.get("links") or ()) and e.get("at")]
    return max(times) if times else None


class _Agg:
    """Token and cost sums. Unpriced tokens stay out of ``cost`` and are listed, never counted as 0."""

    def __init__(self):
        self.tokens = dict.fromkeys(usage.TOKEN_TYPES, 0)
        self.messages = self.priced = self.unpriced = 0
        self.cost = 0.0
        self.models = set()

    def add(self, rec):
        n = sum(rec["tokens"])
        for name, v in zip(usage.TOKEN_TYPES, rec["tokens"]):
            self.tokens[name] += v
        self.messages += 1
        if rec["cost"] is None:
            self.unpriced += n
            self.models.add((rec["model"] or "unknown") + (f" ({rec['variant']})" if rec.get("variant") else ""))
        else:
            self.cost += rec["cost"]
            self.priced += n

    @property
    def total(self):
        return sum(self.tokens.values())

    def out(self, priced):
        """``priced``: whether a price table exists. Without one, cost is None (tokens only)."""
        return {"tokens": dict(self.tokens), "total_tokens": self.total, "messages": self.messages,
                "cost": round(self.cost, 6) if priced else None,
                "unpriced_tokens": self.unpriced if priced else 0,
                "unpriced_models": sorted(self.models) if priced else []}


def _events_of(events, uid):
    """The item's compact events, or None when the snapshot has none for it (``source._events`` says
    which items are fetched)."""
    evs = events.get(uid)
    return sorted(evs, key=lambda e: e.get("at") or 0) if isinstance(evs, list) else None


def _closer(evs, status):
    """Actor kind of the newest status event that moved the item to ``status``; None when unknown."""
    if evs is None:
        return None
    moves = [e for e in evs if e.get("kind") == "status" and e.get("to") == status]
    return (moves[-1].get("actor") or None) if moves else None


# ---------------------------------------------------------------- per-item facts

def _facts(item, bot_id, role, evs, now):
    """Structured facts about one item (design §3.2, §3.4). Nothing here reads free text."""
    status = item.get("status")
    prs = history.item_prs(item)
    links = history.evidence_links(item)
    level = None
    if status == "done":
        level = "L3" if any(p.get("state") == "merged" for p in prs) else "L2" if links else "L1"
    no_pr_role = role in NO_PR_ROLES
    waiting = None
    if status == "needs_you":
        waiting = "needs_you"
    elif status in ("done", "canceled"):
        waiting = None      # a snooze left on a closed item means nothing
    elif (item.get("snoozedUntil") or 0) > now:
        waiting = "owner_paused"
    elif evs:
        last = [e for e in evs if e.get("kind") == "status"][-1:]
        if last and last[0].get("actor") == "owner" and last[0].get("to") == "planned" \
                and last[0].get("cause") != "answer" and last[0].get("from") != "needs_you":
            waiting = "owner_paused"
    return {
        "uid": item.get("uid"), "number": item.get("number"), "bot": bot_id, "status": status, "item": item,
        "level": level, "prs": prs, "role": role, "events": evs,
        "delivered": level in ("L2", "L3") or (level == "L1" and no_pr_role),
        "waiting_on_you": waiting,
        "watching": any(l.get("kind") == "automation" and l.get("active") for l in item.get("links") or []),
        "closer": _closer(evs, status) if status in ("done", "canceled") else None,
        "closed_at": item.get("closedAt") or item.get("lastActivityAt") or item.get("updatedAt") or 0,
    }


def _in_scope(f, start, end):
    """Assigned in the period: open now, or closed inside it (design §3.3)."""
    item = f["item"]
    if (item.get("createdAt") or 0) > end:
        return False
    if f["status"] in ("done", "canceled"):
        return start <= f["closed_at"] <= end
    return True


def _progress(f, start, end):
    """Did an open item move in the period? True: a status event by the bot or its worker, or a
    PR / URL / file link with a known time inside it. False: its events are known and nothing moved,
    and every such link has a time outside it. None: cannot tell (no events for the item, or a link
    with no time: it may be new). Owner events do not count as progress."""
    evs = f["events"]
    if any(e.get("kind") == "status" and e.get("actor") not in ("owner", "orca", "") and start <= (e.get("at") or 0) <= end
           for e in evs or []):
        return True
    times = [_link_time(l, evs) for l in history.evidence_links(f["item"])]
    if any(t is not None and start <= t <= end for t in times):
        return True
    if evs is None or any(t is None for t in times):
        return None
    return False


# ---------------------------------------------------------------- the model

class _Ctx:
    pass


def _spinning(c, rec, item, narrow=False):
    """In a window of this bot for ``item`` (None: bot-wide). ``narrow``: the ``no_progress_only`` ones."""
    for w in c.spin or ():
        # A bot-wide window (item None) only ever takes "no progress" spend: it says the bot's items
        # did not move, not what each message bought. Only ``narrow`` asks for those.
        if w.get("bot") == rec["bot"] and w.get("item") == item and (item is None) == narrow \
                and (w.get("start") or 0) <= rec["ts"] < (w.get("end") or c.now + 1):
            return True
    return False


def _bucket(c, rec, start, end, moved):
    name = _item_bucket(c, rec, start, end, moved)
    # An S1 window says the bot's items did not move, not what each message bought: it only takes
    # what is already "no progress", and never a watched wait ("waiting" is not spinning).
    if name == "in_progress_no_progress" and _spinning(c, rec, None, narrow=True):
        f = c.facts[rec["item"]]
        if not (f["status"] == "waiting" and f["watching"]):
            return "spinning"
    return name


def _item_bucket(c, rec, start, end, moved):
    f = c.facts.get(rec["item"])
    # The item's own window (a bot-wide one only ever takes "no progress", see _bucket).
    of_item = rec["item"] is not None and _spinning(c, rec, rec["item"])
    if f is None:
        # Nothing says it was delivered, so a spin window can still claim it.
        return "spinning" if of_item else "item_unknown"
    status = f["status"]
    if status == "done" and f["delivered"] and start <= f["closed_at"] <= end:
        return "delivered"          # completed inside the period, like the delivery count
    if of_item:
        return "spinning"
    if status == "canceled":
        return {"owner": "direction_changed", "bot": "canceled_by_bot"}.get(f["closer"], "canceled_unknown")
    if f["waiting_on_you"]:
        return "waiting_on_you"
    if status == "done":
        # Delivered before the period and still spending: nothing here says why.
        return "progress_unknown" if f["delivered"] else "done_without_evidence"
    if f["uid"] not in moved:
        moved[f["uid"]] = _progress(f, start, end)
    seen = moved[f["uid"]]
    return "progress_unknown" if seen is None else "in_progress_with_progress" if seen else "in_progress_no_progress"


def _entry(label, reason, **extra):
    return {"label": label, "reason": reason, **extra}


def _item_commits(c, f, since, until):
    """(commits, worktrees) over the worktrees of the item's dispatches; commits is None when any
    of them cannot be read (or none is known), because then "no commit" is not established."""
    ctxs = [l.get("ref") for l in f["item"].get("links") or [] if l.get("kind") == "dispatch"]
    paths = {c.windows[r]["worktree"] for r in ctxs if r in c.windows and c.windows[r].get("worktree")}
    if c.commits is None or not paths or any(r not in c.windows or not c.windows[r].get("worktree") for r in ctxs):
        return None, len(paths)
    total = 0
    for p in sorted(paths):
        n = c.commits(p, since, until)
        if n is None:
            return None, len(paths)
        total += n
    return total, len(paths)


def _busy(c, f, spend, median, start, end, days, bot, on_tokens=False):
    """§3.5. Returns (label | None, checked entry | None) for one open item with spend in the period.

    ``on_tokens``: (a) is weighed in tokens, because some of the bot's spend in the period (this
    item's included) has no price; ``median`` is then the bot's median tokens per item. Comparing
    cost would read unpriced spend as 0 and never flag it while the label says "evaluated"."""
    th, uid = c.th, f["uid"]
    on_tokens = on_tokens or not c.priced
    value = spend["total_tokens"] if on_tokens else spend["cost"]
    if not c.priced:
        amount = None
    else:
        amount = _num(th, "busy_tokens") if on_tokens else _num(th, "busy_cost_amount")
    multiple = _num(th, "busy_cost_multiple")
    a_met = value > 0 and (value >= multiple * median or (amount is not None and value >= amount))
    if not a_met:
        return None, None
    base = {"bot": f["bot"], "item": uid, "period": f"{days}d", "cost": spend["cost"], "tokens": spend["total_tokens"],
            "unpriced_tokens": spend["unpriced_tokens"]}
    why = None
    if f["status"] == "needs_you":
        why = "needs_you"
    elif f["waiting_on_you"]:
        why = "owner_paused"
    elif bot.get("paused"):
        why = "bot_paused"
    elif f["status"] == "waiting" and f["watching"]:
        why = "watching"
    if why:
        return None, _entry("busy_no_progress", why, **base)

    evs = f["events"]
    owner_at = max([e.get("at") or 0 for e in evs or [] if e.get("actor") == "owner"] + [0])
    sent = sorted(((usage.any_ms(l.get("startedAt")), l) for l in f["item"].get("links") or []
                   if l.get("kind") == "dispatch" and usage.any_ms(l.get("startedAt")) is not None),
                  key=lambda p: p[0])
    counted = [(t, l) for t, l in sent if start <= t <= end and t > owner_at]
    need = threshold(th, "busy_dispatches")
    ev_b = {"met": len(counted) >= need, "dispatches": len(counted), "needed": need,
            "since": max(start, owner_at), "reset_by_owner": owner_at > start}
    if len(counted) == 1 and counted[0][1].get("state") in c.live:
        # One worker, still running: a long task, not a repetition.
        return None, _entry("busy_no_progress", "live_single_dispatch", **base)
    if not ev_b["met"]:
        return None, None
    if evs is None:
        return None, _entry("busy_no_progress", "events_unavailable", **base)
    first = counted[0][0]
    ev_a = {"met": True, "value": value if on_tokens else round(value, 6), "basis": "tokens" if on_tokens else "cost",
            "median_per_item": median if on_tokens else round(median, 6), "multiple": multiple, "amount": amount}
    moved = [e for e in evs if e.get("kind") == "status" and (e.get("at") or 0) >= first]
    ev_c = {"met": not moved, "status_events": len(moved), "since": first}
    times = [_link_time(l, evs) for l in history.evidence_links(f["item"])]
    fresh = [t for t in times if t is None or t >= first]
    ev_d = {"met": not fresh, "new_links": len(fresh)}
    # Nothing known to be new, but a link no event dates: (d) cannot be judged either way.
    undated = c.link_times and bool(fresh) and all(t is None for t in fresh)
    if undated:
        ev_d = {"met": None, "new_links": 0, "unknown_links": len(fresh)}
    evidence = {"a": ev_a, "b": ev_b, "c": ev_c, "d": ev_d, "e": None}
    if f["role"] in NO_PR_ROLES:
        # A research bot is not expected to leave a PR or a commit: (d) and (e) are not looked at.
        evidence["d"] = {"met": True, "skipped": "role"}
        evidence["e"] = {"met": True, "skipped": "role"}
    elif ev_c["met"] and undated:
        return None, _entry("busy_no_progress", "link_time_unknown", evidence=evidence, **base)
    elif ev_c["met"] and ev_d["met"]:
        n, trees = _item_commits(c, f, first, c.now)
        evidence["e"] = {"met": n == 0 if n is not None else None, "commits": n, "worktrees": trees, "since": first}
        if n is None:
            return None, _entry("busy_no_progress", "git_unavailable", evidence=evidence, **base)
        if n > 0:
            return None, _entry("busy_no_progress", "new_commit", evidence=evidence, **base)
    if not (ev_c["met"] and evidence["d"]["met"] and (evidence["e"] or {}).get("met")):
        return None, None
    return {"label": "busy_no_progress", "evidence": evidence, **base}, None


def _done_without_evidence(c, f, spend, days, redact):
    """§3.6: done with nothing to check (L1), no commit on its worktrees, closed by the bot."""
    item, base = f["item"], {"bot": f["bot"], "item": f["uid"], "period": f"{days}d",
                             "cost": spend["cost"] if spend else 0.0 if c.priced else None,
                             "tokens": spend["total_tokens"] if spend else 0,
                             "unpriced_tokens": spend["unpriced_tokens"] if spend else 0}
    if f["role"] in NO_PR_ROLES:
        return None, _entry("done_without_evidence", "role_research", **base)
    if f["closer"] == "owner":
        return None, _entry("done_without_evidence", "closed_by_owner", **base)
    if f["closer"] is None:
        return None, _entry("done_without_evidence", "closer_unverifiable", **base)
    starts = [t for t in (usage.any_ms(l.get("startedAt")) for l in item.get("links") or [] if l.get("kind") == "dispatch") if t]
    since = min(starts) if starts else (item.get("createdAt") or 0)
    n, trees = _item_commits(c, f, since, c.now)
    if n is None:
        return None, _entry("done_without_evidence", "git_unavailable", **base)
    if n > 0:
        return None, _entry("done_without_evidence", "commits_found", commits=n, **base)
    return {"label": "done_without_evidence", "closed_by": f["closer"], "commits": n, "worktrees": trees,
            # Side by side, for the owner to compare; the model never judges whether it was met.
            "done_means": None if redact else item.get("doneMeans"),
            "close_note": None if redact else item.get("closeNote"), **base}, None


def _period(c, days):
    start, end = c.now - days * DAY_MS, c.now
    recs = [r for r in c.records if start <= r["ts"] <= end]
    total, attributed, unattributed = _Agg(), _Agg(), _Agg()
    by_bucket = {name: _Agg() for name, _ in BUCKETS}
    per_bot = {b["id"]: {"spend": _Agg(), "buckets": {name: _Agg() for name, _ in BUCKETS}} for b in c.bots}
    per_item, moved = {}, {}
    for r in recs:
        total.add(r)
        if r["bot"] is None:
            unattributed.add(r)
            continue
        attributed.add(r)
        name = _bucket(c, r, start, end, moved)
        by_bucket[name].add(r)
        if r["bot"] in per_bot:
            per_bot[r["bot"]]["spend"].add(r)
            per_bot[r["bot"]]["buckets"][name].add(r)
        if r["item"]:
            per_item.setdefault(r["item"], _Agg()).add(r)

    priced = c.priced
    att_value = attributed.cost if priced else attributed.total
    buckets = {}
    for name, waste in BUCKETS:
        agg = by_bucket[name]
        value = agg.cost if priced else agg.total
        row = {**agg.out(priced), "waste": waste, "status": "evaluated",
               "share_pct": _pct(value, att_value), "share_basis": "cost" if priced else "tokens"}
        if name == "spinning":
            if c.spin is None:
                row["status"] = "not_evaluated"
                row["reason"] = "spin_source_unavailable"
            else:
                row["coverage"] = "current_hits_only"   # a spin that ended earlier is not counted
                if c.spin_gaps:
                    row["status"] = "partial"
                    row["reason"] = c.spin_gaps[0]
                    row["reasons"] = list(c.spin_gaps)
        why, missing = c.canceled_gap
        if name in CLOSER_BUCKETS and why:
            # Nobody can say who closed the item without its events: 0 here is not "checked, clean".
            row["status"] = "not_evaluated"
            row["reason"] = why
            if why == "closer_events_pending":
                row["pending_items"] = missing
        buckets[name] = row
    candidate = [n for n, w in BUCKETS if w == "candidate" and buckets[n]["status"] != "not_evaluated"]
    unknown = [n for n, w in BUCKETS if w == "unknown"]
    waste = {"candidate_buckets": candidate,
             "candidate_tokens": sum(buckets[n]["total_tokens"] for n in candidate),
             "candidate_cost": round(sum(by_bucket[n].cost for n in candidate), 6) if priced else None,
             "candidate_share_pct": _pct(sum((by_bucket[n].cost if priced else by_bucket[n].total) for n in candidate), att_value),
             # Money the model cannot place (who canceled, whether the item moved, which item): not waste, not clean.
             "unknown_buckets": unknown,
             "unknown_tokens": sum(buckets[n]["total_tokens"] for n in unknown),
             "unknown_cost": round(sum(by_bucket[n].cost for n in unknown), 6) if priced else None,
             "unknown_unpriced_tokens": sum(by_bucket[n].unpriced for n in unknown) if priced else 0,
             "unknown_share_pct": _pct(sum((by_bucket[n].cost if priced else by_bucket[n].total) for n in unknown), att_value),
             "not_evaluated": [n for n, _w in BUCKETS if buckets[n]["status"] == "not_evaluated"]}

    # Delivery levels and completion (§3.2, §3.3), by item.
    scope = [f for f in c.facts.values() if _in_scope(f, start, end)]
    done = [f for f in scope if f["status"] == "done"]

    def levels(fs):
        d = [f for f in fs if f["status"] == "done"]
        return {"L1": sum(1 for f in d if f["level"] == "L1"),
                "L2": sum(1 for f in d if f["level"] in ("L2", "L3")),
                "L3": sum(1 for f in d if f["level"] == "L3"),
                "delivered": sum(1 for f in d if f["delivered"]),
                "l1_counted_as_delivered": sum(1 for f in d if f["level"] == "L1" and f["delivered"])}

    def completion(fs):
        n = len(fs)
        got = sum(1 for f in fs if f["status"] == "done" and f["delivered"])
        return {"assigned": n, "completed": got, "rate": round(got / n, 3) if n else None,
                "canceled": sum(1 for f in fs if f["status"] == "canceled"),
                "open": sum(1 for f in fs if f["status"] not in ("done", "canceled"))}

    dispatches = sum(1 for f in c.facts.values() for l in f["item"].get("links") or []
                     if l.get("kind") == "dispatch" and start <= (usage.any_ms(l.get("startedAt")) or -1) <= end)
    delivery = {**levels(scope), "l0_activity": {"messages": total.messages, "tokens": total.total, "dispatches": dispatches,
                                                 "counted_as_output": False},
                "pr_state_source": "orca_last_seen"}
    items_gap = []
    for f in sorted(scope, key=lambda f: (f["item"].get("createdAt") or 0, f["number"] or 0)):
        item = f["item"]
        last = (item.get("links") or [None])[-1]
        status_at = [e.get("at") or 0 for e in f["events"] or [] if e.get("kind") == "status"]
        sp = per_item.get(f["uid"])
        items_gap.append({
            "uid": f["uid"], "number": f["number"], "bot": f["bot"], "status": f["status"], "level": f["level"],
            "delivered": f["delivered"], "age_ms": max(0, c.now - (item.get("createdAt") or c.now)),
            "last_status_event_ago_ms": (c.now - max(status_at)) if status_at else None,
            "last_link": {"kind": last.get("kind"), "state": last.get("state")} if last else None,
            "cost": round(sp.cost, 6) if sp and c.priced else None if not c.priced else 0.0,
            "tokens": sp.total if sp else 0,
            "unpriced_tokens": sp.unpriced if sp and c.priced else 0,
            # Original text side by side with the deliverables; whether it was met is the owner's call.
            "done_means": None if c.redact else item.get("doneMeans"),
            "close_note": None if c.redact else item.get("closeNote"),
            "prs": [{"repo": None if c.redact else p["repo"], "number": None if c.redact else p["number"],
                     "state": p.get("state")} for p in f["prs"]]})

    # Labels for this period.
    labels, checked = [], []
    spend_of = {uid: a.out(priced) for uid, a in per_item.items()}
    by_bot_items, by_bot_tokens = {}, {}
    # Bots with unpriced spend in the period: "busy" weighs them in tokens (see _busy).
    unpriced_bots = {bid for bid, row in per_bot.items() if priced and row["spend"].unpriced}
    for uid, a in per_item.items():
        f = c.facts.get(uid)
        if f is not None:
            by_bot_items.setdefault(f["bot"], []).append(a.cost if priced else a.total)
            by_bot_tokens.setdefault(f["bot"], []).append(a.total)
            if priced and a.unpriced:
                unpriced_bots.add(f["bot"])
    bots_by_id = {b["id"]: b for b in c.bots}
    for uid, sp in spend_of.items():
        f = c.facts[uid] if uid in c.facts else None
        if f is None or f["status"] in ("done", "canceled") or sp["total_tokens"] == 0:
            continue
        on_tokens = f["bot"] in unpriced_bots
        values = (by_bot_tokens if on_tokens else by_bot_items).get(f["bot"]) or [0]
        label, entry = _busy(c, f, sp, statistics.median(values), start, end, days, bots_by_id.get(f["bot"]) or {},
                             on_tokens=on_tokens)
        if label:
            labels.append(label)
        if entry:
            checked.append(entry)
    for f in done:
        if f["level"] == "L1" and start <= f["closed_at"] <= end:
            label, entry = _done_without_evidence(c, f, spend_of.get(f["uid"]), days, c.redact)
            if label:
                labels.append(label)
            if entry:
                checked.append(entry)

    cov_total, cov_att = total.total, attributed.total
    coverage = {"total_tokens": cov_total, "attributed_tokens": cov_att, "pct": _pct(cov_att, cov_total),
                "min_pct": _num(c.th, "coverage_min_pct")}
    out_bots = {}
    for b in c.bots:
        fs = [f for f in scope if f["bot"] == b["id"]]
        row = per_bot[b["id"]]
        spend = row["spend"].out(priced)
        deliv = levels(fs)
        out_bots[b["id"]] = {
            "name": b.get("name"), "role": c.roles.get(b.get("name")), "spend": spend,
            "buckets": {n: {"tokens": a.total, "cost": round(a.cost, 6) if priced else None,
                            "unpriced_tokens": a.unpriced if priced else 0}
                        for n, a in row["buckets"].items()},
            "delivery": deliv, "completion": completion(fs),
            # None, not zero or infinity, when nothing was delivered (or there is no price table).
            "cost_per_delivery": round(spend["cost"] / deliv["delivered"], 6)
            if priced and deliv["delivered"] else None}
    return {
        "days": days, "start": start, "end": end, "spin_source": c.spin_source,
        "total": total.out(priced), "attributed": attributed.out(priced),
        "unattributed": unattributed.out(priced),
        "coverage": coverage, "low_coverage": coverage["pct"] is not None and coverage["pct"] < coverage["min_pct"],
        "buckets": buckets, "waste": waste, "delivery": delivery,
        "completion": completion(scope), "items": items_gap, "bots": out_bots,
        "labels": labels, "checked_not_flagged": checked,
    }


# ---------------------------------------------------------------- 30-day checks

def _redundancy(c):
    """§3.7: "cost, no delivery", overlap and "no work", always over 30 days (D2)."""
    days = REDUNDANCY_DAYS
    start, end = c.now - days * DAY_MS, c.now
    labels, checked = [], []
    spend_ok = c.read_days >= days
    delivery_ok = c.closed_item_days >= days
    runs_ok = c.runs_days >= days
    recs = [r for r in c.records if start <= r["ts"] <= end and r["bot"] is not None]
    per_bot = {}
    for r in recs:
        per_bot.setdefault(r["bot"], _Agg()).add(r)
    scope = [f for f in c.facts.values() if _in_scope(f, start, end)]
    touched_by_bot = {}
    for f in c.facts.values():
        item = f["item"]
        if f["status"] not in ("done", "canceled") or f["closed_at"] >= start or (item.get("lastActivityAt") or 0) >= start:
            touched_by_bot.setdefault(f["bot"], []).append(f)
    now_ms = c.now

    def bot_age(b):
        made = usage.any_ms(b.get("createdAt"))
        return None if made is None else (now_ms - made) / DAY_MS

    from .analyze import run_category  # analyze imports history; keep the import lazy like history does
    auto_bot = {a.get("id"): (a.get("bot") or {}).get("botId") for a in c.snap.get("automations") or []}
    for b in c.bots:
        bid, role = b["id"], c.roles.get(b.get("name"))
        agg = per_bot.get(bid)
        spent = bool(agg and agg.total > 0)      # by tokens: an unpriced model still spent them
        base = {"bot": bid, "period": f"{days}d", "cost": round(agg.cost, 6) if agg and c.priced else 0.0 if c.priced else None,
                "tokens": agg.total if agg else 0, "unpriced_tokens": agg.unpriced if agg and c.priced else 0}
        age = bot_age(b)

        # cost, no delivery
        got = [f for f in scope if f["bot"] == bid and f["status"] == "done" and f["delivered"]]
        if spent and not got:
            spent_on = {r["item"] for r in recs if r["bot"] == bid}
            waiting = [f for f in c.facts.values() if f["bot"] == bid and f["waiting_on_you"]
                       and ((f["item"].get("createdAt") or 0) >= start or (f["item"].get("lastActivityAt") or 0) >= start
                            or f["uid"] in spent_on)]
            why = None
            extra = {}
            if role in NO_PR_ROLES:
                why = "role_research"
            elif age is None:
                why = "bot_age_unverifiable"
            elif age < days:
                why = "bot_new"
            elif waiting:
                why = "waiting_on_you"
                held_items = {f["uid"] for f in waiting}
                held = [r for r in recs if r["bot"] == bid and r["item"] in held_items]
                extra = {"waiting_items": len(waiting),
                         "waiting_on_you_cost": round(sum(r["cost"] or 0.0 for r in held), 6) if c.priced else None,
                         "waiting_on_you_unpriced_tokens": sum(sum(r["tokens"]) for r in held if r["cost"] is None) if c.priced else 0}
            elif not delivery_ok:
                why = "delivery_history_incomplete"
                extra = {"listed_days": c.closed_item_days}
            elif not spend_ok:
                why = "spend_history_incomplete"
                extra = {"read_days": c.read_days}
            if why:
                checked.append(_entry("cost_no_delivery", why, **base, **extra))
            else:
                labels.append({"label": "cost_no_delivery", "delivered": 0, **base})

        # no work: nothing touched, no real wake-up, nothing spent. Like "cost, no delivery" it needs
        # 30 days of what it looks at: the closed-item list, the run list and the logs.
        woke = [r for r in c.snap.get("runs") or [] if auto_bot.get(r.get("automationId")) == bid
                and (r.get("scheduledFor") or r.get("startedAt") or 0) >= start
                and run_category(r.get("status"), c.cfg) == "ok"]
        if not touched_by_bot.get(bid) and not woke and not spent:
            why, extra = None, {}
            if not delivery_ok:
                why, extra = "delivery_history_incomplete", {"listed_days": c.closed_item_days}
            elif not runs_ok:
                why, extra = "runs_history_incomplete", {"listed_days": c.runs_days}
            elif not spend_ok:
                why, extra = "spend_history_incomplete", {"read_days": c.read_days}
            elif age is None:
                why = "bot_age_unverifiable"
            elif age < days:
                why = "bot_new"
            if why:
                checked.append(_entry("no_work", why, **base, **extra))
            else:
                # Idle seats cost nothing: no waste, cost 0.
                labels.append({"label": "no_work", "paused": bool(b.get("paused")),
                               "observed_days": {"items": c.closed_item_days, "runs": c.runs_days}, **base})

    # overlap
    touched = [f for fs in touched_by_bot.values() for f in fs]
    pairs = {}

    def add(a, b2, kind, row):
        key = tuple(sorted((a, b2)))
        pairs.setdefault(key, []).append({"kind": kind, **row})

    by_pr = {}
    for f in touched:
        for p in f["prs"]:
            by_pr.setdefault((p["repo"].lower(), p["number"]), {}).setdefault(f["bot"], []).append((f["uid"], p))
    for key, owners in sorted(by_pr.items()):
        bots = sorted(owners)
        for i, a in enumerate(bots):
            for b2 in bots[i + 1:]:
                p = owners[a][0][1]
                add(a, b2, "pr", {"pr": {"repo": None if c.redact else p["repo"], "number": None if c.redact else p["number"],
                                         "state": p.get("state")},
                                  "items": {a: [u for u, _ in owners[a]], b2: [u for u, _ in owners[b2]]}})
    wt_ids = {}
    spans = [(ctx, w) for ctx, w in c.windows.items() if w.get("worktree") and w.get("bot")
             and (w.get("end") or c.now) >= start]
    for i, (c1, w1) in enumerate(spans):
        for c2, w2 in spans[i + 1:]:
            if w1["bot"] == w2["bot"] or w1["worktree"] != w2["worktree"]:
                continue
            if w1["start"] < (w2["end"] or c.now + 1) and w2["start"] < (w1["end"] or c.now + 1):
                n = wt_ids.setdefault(w1["worktree"], len(wt_ids) + 1)
                add(w1["bot"], w2["bot"], "worktree", {"worktree_id": n, "dispatches": sorted((c1, c2))})
    for (a, b2), evidence in sorted(pairs.items()):
        base = {"bots": [a, b2], "period": f"{days}d", "evidence": evidence}
        if c.handoffs is None:
            checked.append(_entry("overlap", "handoff_unverifiable", **base))
        elif frozenset((a, b2)) in c.handoffs:
            checked.append(_entry("overlap", "formal_handoff", **base))
        else:
            labels.append({"label": "overlap", **base})
    return {"days": days, "start": start, "end": end, "spend_history_complete": spend_ok,
            "delivery_history_complete": delivery_ok, "runs_history_complete": runs_ok, "handoff_source": "provided" if c.handoffs is not None else "unavailable",
            "labels": labels, "checked_not_flagged": checked}


def _labels_status(c):
    """{name: "evaluated" | "not_evaluated:<reason>"} for the five labels, the spinning bucket and the
    canceled split, so nothing that could not be checked reads as "checked, clean"."""
    def verdict(*reasons):
        why = next((r for ok, r in reasons if not ok), None)
        return "evaluated" if why is None else f"not_evaluated:{why}"

    open_items = [f for f in c.facts.values() if f["status"] in ("planned", "in_progress")]
    git = (c.commits is not None, "git_source_unavailable")
    ages = any(usage.any_ms(b.get("createdAt")) is not None for b in c.bots)
    days = REDUNDANCY_DAYS
    history = [(c.closed_item_days >= days, "delivery_history_incomplete"), (c.read_days >= days, "spend_history_incomplete")]
    return {
        "busy_no_progress": verdict(git, (not open_items or any(f["events"] is not None for f in open_items),
                                          "events_unavailable")),
        "done_without_evidence": verdict((not c.done_gap[0], c.done_gap[0]), git),
        "cost_no_delivery": verdict(*history, (ages, "bot_age_unverifiable")),
        "overlap": verdict((c.handoffs is not None, "handoff_source_unavailable")),
        "no_work": verdict(history[0], (c.runs_days >= days, "runs_history_incomplete"), history[1],
                           (ages, "bot_age_unverifiable")),
        "spinning": f"partial:{c.spin_gaps[0]}" if c.spin is not None and c.spin_gaps
        else verdict((c.spin is not None, "spin_source_unavailable")),
        "canceled_split": verdict((not c.canceled_gap[0], c.canceled_gap[0])),
    }


def _closer_gap(facts, unread):
    """(reason | None, items still to read) for closed items whose closer matters. ``unread`` is the
    snapshot's ``closer_events_unread``. Some left to a later build, or some read and others not:
    pending, never "evaluated" on part of the data. Events for none of them: the source is not there."""
    missing = {f["uid"] for f in facts if f["events"] is None}
    if not missing:
        return None, 0
    deferred = missing & set((unread or {}).get("deferred") or ())
    pending = deferred | (missing & set((unread or {}).get("failed") or ()))
    if deferred or len(missing) < len(facts):
        # Some read and others not: pending, never "evaluated" on part of the data, whether or not
        # the snapshot lists what is still unread.
        return "closer_events_pending", len(pending or missing)
    return ("closer_events_unavailable", 0) if len(missing) == len(facts) else (None, 0)


def build(snap, cfg, records, windows=None, now=None, periods=None, spin=None, handoffs=None, commits=None,
          read_days=REDUNDANCY_DAYS, closed_item_days=None, runs_days=None, usage_complete=None, redact=False,
          spin_gaps=()):
    """The spend model for one snapshot. ``records`` come from ``records_from_usage``.

    ``spin``: list of {"bot", "item" (or None: bot-wide, takes only "no progress"), "start", "end"} windows, or None when no source
    exists (``spin_source: unavailable``). ``spin_gaps``: what those windows leave out
    (``spin_gaps``); the spinning status then says ``partial``. ``handoffs``: list of {"bots": [id, id]}, or None.
    ``commits``: ``commits(path, since_ms, until_ms)``, or None. ``read_days``: how far back the logs
    were read. ``closed_item_days`` / ``runs_days``: how far back closed items and automation runs are
    listed (default: what the snapshot says, else what the page lists)."""
    from .source import CLOSED_ITEM_DAYS, all_items   # source imports history; keep spend free of the CLI
    if closed_item_days is None:
        closed_item_days = snap.get("closed_item_days") or CLOSED_ITEM_DAYS
    c = _Ctx()
    c.snap, c.cfg, c.now = snap, cfg, int(now or snap.get("now") or time.time() * 1000)
    c.th = cfg.get("thresholds") or {}
    c.redact, c.read_days, c.closed_item_days = bool(redact), read_days, closed_item_days
    c.runs_days = RUNS_LISTED_DAYS if runs_days is None else runs_days
    c.live = set(cfg.get("live_dispatch_states") or ())
    c.windows, c.commits = windows or {}, commits
    c.spin = [w for w in spin if isinstance(w, dict)] if isinstance(spin, list) else None
    c.spin_source = "provided" if c.spin is not None else "unavailable"
    c.spin_gaps = list(spin_gaps or ())
    c.handoffs = {frozenset(h["bots"]) for h in handoffs if isinstance(h, dict) and len(h.get("bots") or ()) == 2} \
        if isinstance(handoffs, list) else None
    prices = cfg.get("prices")
    pinfo = usage.prices_info(prices, c.now)
    c.priced = pinfo["configured"]
    c.bots = [b for b in snap.get("bots") or [] if isinstance(b, dict) and b.get("id")]
    c.roles = bot_roles(cfg)
    events = snap.get("events") or {}
    c.facts = {}
    for b in c.bots:
        for item in all_items(snap, b["id"]):
            if item.get("uid"):
                c.facts[item["uid"]] = _facts(item, b["id"], c.roles.get(b.get("name")), _events_of(events, item["uid"]), c.now)
    # Who closed an item is known only from its events. It matters for canceled items and for done
    # ones with nothing to check, closed in the last 30 days (the ones the source reads).
    recent = [f for f in c.facts.values() if f["closed_at"] >= c.now - REDUNDANCY_DAYS * DAY_MS]
    unread = snap.get("closer_events_unread")
    c.canceled_gap = _closer_gap([f for f in recent if f["status"] == "canceled"], unread)
    c.done_gap = _closer_gap([f for f in recent if f["level"] == "L1" and f["role"] not in NO_PR_ROLES], unread)
    c.link_times = True      # a PR / URL / file link no event dates is "unknown", never "not new"
    c.records = []
    for r in records:
        cost = usage.message_cost(prices, r.get("model"), r.get("variant"), r["tokens"]) if c.priced else None
        c.records.append({**r, "cost": cost})
    days_list = sorted({int(d) for d in (periods or [7, 30])})
    out = {
        "status": "ok", "estimate": True, "basis": "api_price_estimate", "now": c.now, "prices": pinfo,
        "spin_source": c.spin_source, "git_source": "provided" if commits is not None else "unavailable",
        "usage_complete": usage_complete, "labels_status": _labels_status(c),
        "closer_events_pending": sum(n for why, n in (c.canceled_gap, c.done_gap) if why == "closer_events_pending"),
        "thresholds": {**{k: _num(c.th, k) for k in ("busy_cost_multiple", "busy_cost_amount", "coverage_min_pct")},
                       "busy_dispatches": threshold(c.th, "busy_dispatches")},
        "periods": {f"{d}d": _period(c, d) for d in days_list},
        "redundancy": _redundancy(c),
    }
    return out


def from_usage(snap, cfg, keep, usage_model, **kw):
    """``build`` from what ``usage.build(..., keep=keep)`` produced. Off when usage is off or failed."""
    if not isinstance(usage_model, dict) or usage_model.get("status") != "ok":
        return off((usage_model or {}).get("status") or "off")
    records, windows = records_from_usage(keep)
    days = usage._periods(cfg.get("usage") or {})
    return build(snap, cfg, records, windows, now=usage_model.get("now"), periods=days, read_days=max(days),
                 usage_complete=usage_model.get("complete"), **kw)


def build_safe(snap, cfg, keep, usage_model, log=None, **kw):
    """``from_usage``, but a failure gives ``{"status": "error"}`` with a warning instead of breaking the page."""
    log = log or (lambda msg: print(msg, file=sys.stderr))
    try:
        return from_usage(snap, cfg, keep, usage_model, **kw)
    except Exception as exc:  # the page must render even if the spend model fails
        log(f"warning: the spend model could not be built ({type(exc).__name__}); the page is unaffected")
        return {"status": "error", "error": type(exc).__name__}
