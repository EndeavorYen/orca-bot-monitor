"""Per-bot history, direction and idle-spinning (data only; not rendered yet).

``bot_extras`` adds three keys to each bot in the view model:

    history    closed items of the last ``HISTORY_DAYS`` days: done or
               canceled, PR refs, cancel reason, how long it took
    direction  facts only: the bot's purpose, its in-progress items with
               their "done means", and which repos its recent PRs landed in.
               No score: the reader compares them.
    spin       S1-S3 hits, each with the evidence that triggered it

Spinning means the bot keeps using resources (wakes an agent, sends workers,
retries) while nothing moves. Waiting is never spinning. The rules and the
cases that never count (design §3.4.3):

    S1 runs      >= spin_runs real agent wake-ups (run status in
                 ok_run_statuses) for the bot in the last spin_window_hours,
                 and no item of the bot had activity in that time.
    S2 failures  the last spin_failures finished runs of one enabled
                 automation all failed, the newest one within
                 spin_window_hours.
    S3 attempts  one open Planned / In progress item has >= spin_attempts
                 finished dispatch links started in the last
                 2 x spin_window_hours, and no status event in that time.
                 An owner event on the item restarts the count (like the
                 OpenHands StuckDetector ``mark_resumed``).

    Never spinning: a paused bot (all rules); for S1 and S3 an item that is
    Needs you, Waiting with a watch (enabled schedule link or a monitoring
    wait note), or parked by the owner (snooze, pause). skipped runs are not
    wake-ups. A live worker that has been quiet stays a "stalled worker"
    signal and is not S1.

Free text (titles, cancel reasons, purpose, done-means, repo names) is
dropped when the page is redacted. Item and schedule stand-ins come from the
same ``Redactor`` the rest of the model uses; ``bot_extras`` runs after every
bot is analyzed, so it never changes their numbering.
"""
import re
from collections import Counter

from . import rules

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS

HISTORY_DAYS = 14
CLOSED = ("done", "canceled")
# How many of the newest closed items with a PR the repo concentration uses.
RECENT_PR_ITEMS = 5

PR_REF_RE = re.compile(r"^\s*(?:pr:)?([\w.-]+/[\w.-]+)#(\d+)\s*$", re.I)
PR_URL_RE = re.compile(r"https?://[^/\s]+/([\w.-]+/[\w.-]+)/(?:pull|merge_requests|-/merge_requests)/(\d+)", re.I)


def parse_pr(ref):
    """("owner/repo", number) from "owner/repo#12", "pr:owner/repo#12" or a PR URL, else None."""
    ref = ref or ""
    m = PR_REF_RE.match(ref) or PR_URL_RE.search(ref)
    return (m.group(1), int(m.group(2))) if m else None


def item_prs(item):
    """PRs linked to an item: ``pr`` links, plus PRs Orca attached to a dispatch
    link. One entry per PR, with the state Orca last saw (no network call)."""
    out = {}
    for link in item.get("links") or []:
        info = link.get("pr") if isinstance(link.get("pr"), dict) else {}
        if link.get("kind") == "pr":
            raw = info.get("ref") or link.get("ref") or info.get("url")
        elif link.get("kind") == "dispatch" and info:
            raw = info.get("ref") or info.get("url")
        else:
            continue
        parsed = parse_pr(raw)
        if not parsed:
            continue
        key = (parsed[0].lower(), parsed[1])
        if key not in out or (link.get("kind") == "pr" and info.get("state")):
            out[key] = {"repo": parsed[0], "number": parsed[1], "state": info.get("state")}
    return list(out.values())


def _activity(item):
    return item.get("lastActivityAt") or item.get("updatedAt") or item.get("createdAt") or 0


def _worker_hours(item, live):
    ms = 0
    for link in item.get("links") or []:
        if link.get("kind") == "dispatch" and link.get("startedAt") and link.get("settledAt") \
                and link.get("state") not in live:
            ms += max(0, link["settledAt"] - link["startedAt"])
    return round(ms / HOUR_MS, 1)


class _Repos:
    """Repo names, or numbered stand-ins when redacted."""

    def __init__(self, redact):
        self.redact = redact
        self.ids = {}

    def key(self, repo):
        k = repo.lower()
        if k not in self.ids:
            self.ids[k] = len(self.ids) + 1
        return self.ids[k]

    def pr(self, pr):
        return {"repo": None if self.redact else pr["repo"], "repo_id": self.key(pr["repo"]),
                "number": None if self.redact else pr["number"], "state": pr["state"]}


def _history(items, ctx, repos):
    now, red = ctx["now"], ctx["red"]
    since = now - HISTORY_DAYS * DAY_MS
    rows = []
    for item in items:
        if item.get("status") not in CLOSED:
            continue
        closed = item.get("closedAt") or _activity(item)
        if closed < since:
            continue
        created = item.get("createdAt")
        canceled = item["status"] == "canceled"
        rows.append({
            "ref": red.item_ref(item),
            "title": red.item_title(item),
            "outcome": item["status"],
            "created_at": created,
            "closed_at": closed,
            "duration_hours": round((closed - created) / HOUR_MS, 1) if created else None,
            "worker_hours": _worker_hours(item, ctx["live"]),
            "prs": [repos.pr(p) for p in item_prs(item)],
            "_prs": item_prs(item),
            # Orca keeps the cancel reason (and an optional done note) in closeNote.
            "reason": None if red.enabled or not canceled else (item.get("closeNote") or None),
        })
    rows.sort(key=lambda r: -r["closed_at"])
    outcomes = Counter(r["outcome"] for r in rows)
    return rows, {"days": HISTORY_DAYS, "done": outcomes["done"], "canceled": outcomes["canceled"],
                  "with_pr": sum(1 for r in rows if r["prs"])}


def _direction(bot, items, rows, ctx, repos):
    red = ctx["red"]
    working = [i for i in items if i.get("status") == "in_progress"]
    working.sort(key=lambda i: -_activity(i))
    recent = [r for r in rows if r["_prs"]][:RECENT_PR_ITEMS]
    per_repo = Counter()
    for r in recent:
        for repo in {p["repo"].lower(): p["repo"] for p in r["_prs"]}.values():
            per_repo[repo] += 1
    return {
        "purpose": None if red.enabled else (bot.get("purpose") or None),
        "in_progress": [{"ref": red.item_ref(i), "title": red.item_title(i),
                         "done_means": None if red.enabled else (i.get("doneMeans") or None)} for i in working],
        "recent_pr_items": len(recent),
        "repos": [{"repo": None if repos.redact else repo, "repo_id": repos.key(repo), "items": n}
                  for repo, n in sorted(per_repo.items(), key=lambda kv: (-kv[1], kv[0].lower()))],
    }


def _excluded(item, events, now):
    """Why an open item can never count as spinning, or None."""
    status = item.get("status")
    if status == "needs_you":
        return "needs_you"
    if status == "waiting" and rules.watching(item):
        return "watching"
    if rules.owner_paused(item, events, now):
        return "owner_paused"
    return None


def _spin(bot, items, snap, ctx):
    now, th, cfg, red = ctx["now"], ctx["th"], ctx["cfg"], ctx["red"]
    from .analyze import run_category  # analyze imports this module

    if bot.get("paused"):
        return {"spinning": False, "excluded": "bot_paused", "hits": []}
    window_ms = th["spin_window_hours"] * HOUR_MS
    since = now - window_ms
    open_items = [i for i in items if i.get("status") in ("needs_you", "in_progress", "waiting", "planned")]
    events = {i.get("uid"): ctx["events"].get(i.get("uid")) or [] for i in open_items}
    excluded = {i.get("uid"): _excluded(i, events[i.get("uid")], now) for i in open_items}
    hits = []

    runs = [r for r in snap.get("runs") or [] if ctx["auto_bot"].get(r.get("automationId")) == bot["id"]]
    at = lambda r: r.get("scheduledFor") or r.get("startedAt") or 0

    def auto_ref(aid):
        return {"id": aid, "name": red.automation_name(aid, (ctx["autos"].get(aid) or {}).get("name"))}

    # S1: real wake-ups, nothing moved.
    watched = set()
    blocked = None
    for i in open_items:
        why = excluded[i.get("uid")]
        if why == "watching":
            linked = [l.get("ref") for l in i.get("links") or [] if l.get("kind") == "automation" and l.get("active")]
            if linked:
                watched.update(linked)
            else:
                blocked = blocked or "watching"  # a watch note does not say which schedule
        elif why:
            blocked = blocked or why
    live = any(l.get("kind") == "dispatch" and l.get("state") in ctx["live"]
               for i in open_items for l in i.get("links") or [])
    if live:
        blocked = blocked or "live_worker"
    wakes = [r for r in runs if at(r) >= since and run_category(r.get("status"), cfg) == "ok"
             and r.get("automationId") not in watched]
    moved = max([_activity(i) for i in items] + [0])
    if not blocked and len(wakes) >= th["spin_runs"] and moved < since:
        per_auto = Counter(r.get("automationId") for r in wakes)
        hits.append({"rule": "S1", "kind": "runs", "wakes": len(wakes), "window_hours": th["spin_window_hours"],
                     "since": since, "last_activity": moved or None,
                     "automations": [{**auto_ref(aid), "wakes": n} for aid, n in per_auto.most_common()]})

    # S2: the same automation fails again and again.
    by_auto = {}
    for r in sorted(runs, key=at):
        if run_category(r.get("status"), cfg) in ("ok", "failed"):
            by_auto.setdefault(r.get("automationId"), []).append(r)
    n = th["spin_failures"]
    for aid, finished in by_auto.items():
        if (ctx["autos"].get(aid) or {}).get("enabled") is False:
            continue
        last = finished[-n:]
        if len(last) < n or at(last[-1]) < since:
            continue
        if all(run_category(r.get("status"), cfg) == "failed" for r in last):
            hits.append({"rule": "S2", "kind": "failures", **auto_ref(aid), "failures": n,
                         "statuses": [r.get("status") or "" for r in last],
                         "first_at": at(last[0]), "last_at": at(last[-1]),
                         "error": red.note(last[-1].get("error"), 120)})

    # S3: one item, many finished workers, no status change.
    for i in open_items:
        if i.get("status") not in ("planned", "in_progress") or excluded[i.get("uid")]:
            continue
        evs = events[i.get("uid")]
        start = now - 2 * window_ms
        owner = [e["at"] for e in evs if rules.is_owner(e)]
        reset = max(owner) if owner and max(owner) > start else None
        start = reset or start
        tries = [l for l in i.get("links") or [] if l.get("kind") == "dispatch" and l.get("state") not in ctx["live"]
                 and (l.get("startedAt") or 0) >= start]
        status_moved = any(e.get("kind") == "status" and e["at"] >= start for e in evs)
        if len(tries) >= th["spin_attempts"] and not status_moved:
            tries.sort(key=lambda l: l.get("startedAt") or 0)
            hits.append({"rule": "S3", "kind": "attempts", "ref": red.item_ref(i), "title": red.item_title(i),
                         "attempts": len(tries), "window_hours": 2 * th["spin_window_hours"], "since": start,
                         "reset_by_owner": reset is not None,
                         "states": [l.get("state") or "" for l in tries],
                         "first_at": tries[0].get("startedAt"), "last_at": tries[-1].get("startedAt")})

    return {"spinning": bool(hits), "excluded": None, "hits": hits}


def bot_extras(bot, items, snap, ctx):
    """{"history", "direction", "spin"} for one bot (``bot`` is the snapshot bot)."""
    repos = _Repos(ctx["red"].enabled)
    rows, totals = _history(items, ctx, repos)
    direction = _direction(bot, items, rows, ctx, repos)
    for r in rows:
        r.pop("_prs")
    return {"history": {**totals, "items": rows}, "direction": direction, "spin": _spin(bot, items, snap, ctx)}
