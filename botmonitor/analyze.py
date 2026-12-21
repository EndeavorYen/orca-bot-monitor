"""Turn a snapshot into the view model.

The model answers three questions in order: what needs the owner, what is
really stuck, and who each open item is waiting on. Signals have three
levels:

    act   (red)    the owner has to do something
    warn  (yellow) a bot looks stuck; worth a look
    info  (grey)   would have looked bad, but a rule says it is fine

Every free-text string that comes from Orca (item titles, wait notes, owner
questions, run errors, automation and worker names) passes through
``Redactor``. With ``redact=True`` those strings are replaced by neutral
stand-ins before anything reaches the renderer, so the HTML cannot leak them.

The model holds no UI wording: labels such as "task 12" are ``Ref`` values (a
string-table key and a number) that the renderer words in the page language,
so one Orca read can be rendered in every language.
"""
import datetime
import re
from collections import Counter
from urllib.parse import urlsplit

from . import history, rules
from .i18n import Ref

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS

OPEN = ("needs_you", "in_progress", "waiting", "planned")

SIGNALS = {
    "needs_you": "act",
    "decided_idle": "act",
    "mutual_wait": "act",
    "stalled_worker": "warn",
    "failed_run": "warn",
    "spinning": "warn",
    "stale_planned": "warn",
    "long_wait": "warn",
    "watching": "info",
    "paused": "info",
    "run_in_flight": "info",
}
LEVEL_RANK = {"act": 0, "warn": 1, "info": 2}

# Who an open item is waiting on.
BLOCKERS = ("you", "human", "bot", "external", "idle", "working")

POSES = ("hand_raised", "stuck", "sleeping", "typing", "waiting", "thinking", "away")


class Redactor:
    """Replaces Orca free text with stand-ins when enabled."""

    def __init__(self, enabled):
        self.enabled = enabled
        self._items = {}
        self._autos = {}

    def item_ref(self, item):
        if not self.enabled:
            return Ref("item_ref", item.get("number", "?"))
        uid = item.get("uid") or id(item)
        if uid not in self._items:
            self._items[uid] = len(self._items) + 1
        return Ref("item_ref_redacted", self._items[uid])

    def item_title(self, item):
        return self.item_ref(item) if self.enabled else (item.get("title") or "")

    def automation_name(self, auto_id, name):
        if not self.enabled:
            return name or ""
        if auto_id not in self._autos:
            self._autos[auto_id] = len(self._autos) + 1
        return Ref("schedule_ref_redacted", self._autos[auto_id])

    def text(self, value):
        """Free text (wait notes, questions, errors, worker titles)."""
        return "" if self.enabled else (value or "")

    def note(self, value, n=140):
        return "" if self.enabled else _clip(rules.clean_note(value), n)


def _activity(item):
    return item.get("lastActivityAt") or item.get("updatedAt") or item.get("createdAt") or 0


WEB_URL_RE = re.compile(r"https?://[^\s\"'<>\x00-\x1f\x7f]+")


def _web_url(value):
    """``value`` when it is a plain http(s) URL with a host, else None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not WEB_URL_RE.fullmatch(value):
        return None
    try:
        host = urlsplit(value).hostname
    except ValueError:
        return None
    return value if host else None


def _chat_id(item):
    """The id of the chat that owns the item (`bot item list` rows carry ``chat: {id, kind, title}``), else None.
    Only the id is kept: ``orca bot chats open <id>`` takes it, and the card never shows chat titles."""
    chat = item.get("chat")
    chat_id = chat.get("id") if isinstance(chat, dict) else None
    return chat_id if isinstance(chat_id, str) else None


def item_link(item, red):
    """The web page for an item's next step: a PR link's URL first, then a plain
    URL link, then a PR URL Orca put on a helper's link. Only http(s) URLs, so
    the page can link to it safely; None when redacted or when there is none."""
    if red.enabled:
        return None
    found = []
    for link in item.get("links") or []:
        info = link.get("pr") if isinstance(link.get("pr"), dict) else {}
        kind = link.get("kind")
        if kind == "pr":
            rank, values = 0, (info.get("url"), link.get("url"), link.get("ref"), info.get("ref"))
        elif kind == "url":
            rank, values = 1, (link.get("url"), link.get("ref"))
        elif kind == "dispatch" and info:
            rank, values = 2, (info.get("url"), info.get("ref"))
        else:
            continue
        for value in values:
            url = _web_url(value)
            if url:
                found.append((rank, len(found), url))
                break
    return min(found)[2] if found else None


def run_category(status, cfg):
    """ok / skipped / in_flight / failed. Unknown statuses count as in flight
    unless they look like a failure, so a new "still running" status can
    never show up as an error."""
    status = status or ""
    if status in cfg["ok_run_statuses"]:
        return "ok"
    if status in cfg["skipped_run_statuses"]:
        return "skipped"
    if status in cfg["in_flight_run_statuses"]:
        return "in_flight"
    if status in cfg["failed_run_statuses"] or any(w in status for w in ("fail", "error", "timeout", "timed_out", "abort", "crash")):
        return "failed"
    return "in_flight"


def _clip(text, n):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _tz(name):
    if name:
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name)
        except Exception:
            pass
    return datetime.datetime.now().astimezone().tzinfo


def _day_start(now, tz):
    d = datetime.datetime.fromtimestamp(now / 1000, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(d.timestamp() * 1000)


def _bot_names(snap, cfg):
    """alias -> canonical bot name, for every bot on the page plus config aliases."""
    names = {b["name"]: b["name"] for b in snap["bots"]}
    for canon, aliases in (cfg.get("bot_aliases") or {}).items():
        for a in aliases or []:
            names[a] = canon
    for extra in cfg.get("other_bots") or []:
        names.setdefault(extra, extra)
    return names


def _human_re(cfg):
    people = [p for p in cfg.get("humans") or [] if p]
    return [rules.name_re(p) for p in people]


def analyze(snap, cfg, redact=False):
    now = snap["now"]
    th = cfg["thresholds"]
    red = Redactor(redact)
    tz = _tz(snap.get("timezone") or cfg.get("timezone"))
    events = snap.get("events") or {}
    ref_events = snap.get("ref_events") or {}
    names = _bot_names(snap, cfg)
    humans = _human_re(cfg)

    autos = {a.get("id"): a for a in snap.get("automations") or []}
    auto_bot = {aid: ((a.get("bot") or {}).get("botId")) for aid, a in autos.items()}
    ctx = {"now": now, "th": th, "cfg": cfg, "red": red, "events": events, "ref_events": ref_events,
           "names": names, "humans": humans, "autos": autos, "auto_bot": auto_bot,
           "live": set(cfg["live_dispatch_states"]), "today": _day_start(now, tz)}

    # Stable redaction numbering: oldest item first, across all bots.
    all_items = {}
    for bot in snap["bots"]:
        items = snap["items"].get(bot["id"]) or []
        all_items[bot["id"]] = sorted(items, key=lambda i: (i.get("createdAt") or 0, i.get("number") or 0))
    bots = [_analyze_bot(bot, all_items[bot["id"]], snap, ctx) for bot in snap["bots"]]
    # History, direction and spinning (not rendered yet). Runs after every bot
    # is analyzed so the redaction numbering stays exactly as before.
    for b, bot in zip(bots, snap["bots"]):
        b.update(history.bot_extras(bot, all_items[bot["id"]], snap, ctx))

    mutual = _mutual_waits(bots, snap, all_items, ctx)
    for b in bots:
        _finish_bot(b, ctx)

    def flat(level):
        out = []
        for b in bots:
            for s in b["signals"]:
                if SIGNALS[s["kind"]] == level:
                    out.append({**s, "bot": b["name"]})
        out.sort(key=lambda s: (s["at"] or 0))
        return out

    act, warn, info = flat("act"), flat("warn"), flat("info")
    blockers = Counter()
    for b in bots:
        blockers.update({k: v for k, v in b["blockers"].items()})
    open_items = [o for b in bots for o in b["open_items"]]
    waits = sorted((o for o in open_items if o["status"] == "waiting"), key=lambda o: o["wait_since"])
    buckets = {"lt1": 0, "d1_3": 0, "gt3": 0}
    for o in waits:
        d = (now - o["wait_since"]) / DAY_MS
        buckets["lt1" if d < 1 else "d1_3" if d <= 3 else "gt3"] += 1

    trend = _trend(snap, all_items, now, tz)
    working = sum(1 for b in bots if b["mode"] == "working")
    waiting = sum(1 for b in bots if b["mode"] == "waiting")
    idle = sum(1 for b in bots if b["mode"] == "idle")
    return {
        "now": now,
        "timezone": snap.get("timezone") or cfg.get("timezone"),
        "title": None if redact else cfg.get("title"),
        "language": cfg.get("language") or "en",
        "redacted": redact,
        "thresholds": th,
        "bots": bots,
        "act": act,
        "warn": warn,
        "info": info,
        "mutual": mutual,
        "blockers": {k: blockers.get(k, 0) for k in BLOCKERS},
        "blocked_items": sorted(open_items, key=lambda o: (BLOCKERS.index(o["blocker"]), -(now - o["at"]))),
        "wait_buckets": buckets,
        "longest_waits": list(waits[:5]),
        "trend": trend,
        "totals": {
            "bots": len(bots),
            "act": len(act),
            "warn": len(warn),
            "info": len(info),
            "needs_you": sum(1 for s in act if s["kind"] == "needs_you"),
            "workers": sum(b["workers"] for b in bots),
            "working_bots": working,
            "waiting_bots": waiting,
            "idle_bots": idle,
            "open": len(open_items),
        },
    }


def _blocker(item, wait_text, bot_name, ctx):
    """(category, detail) for an open item."""
    status = item["status"]
    if status == "needs_you":
        return "you", ""
    if status == "in_progress":
        live = [l for l in item.get("links") or [] if l.get("kind") == "dispatch" and l.get("state") in ctx["live"]]
        return ("working", "") if live else ("idle", "")
    if status == "planned":
        return "idle", ""
    if rules.person_waited_on(wait_text, ctx["names"]) or any(rx.search(wait_text) for rx in ctx["humans"]):
        return "human", ""
    others = {a: c for a, c in ctx["names"].items() if c != bot_name}
    bots = rules.mentioned(wait_text, others)
    if bots:
        return "bot", bots[0]
    rest = rules.strip_names(wait_text, ctx["names"])
    if rules.HUMAN_RE.search(rest):
        return "human", ""
    return "external", ""


def _analyze_bot(bot, items, snap, ctx):
    now, th, red = ctx["now"], ctx["th"], ctx["red"]
    live_states = ctx["live"]
    open_items = [i for i in items if i.get("status") in OPEN]
    counts = Counter(i["status"] for i in open_items)
    signals, rows = [], []
    workers = 0
    worker_segments, events = [], []

    for item in items:
        ref = red.item_ref(item)
        title = red.item_title(item)
        for link in item.get("links") or []:
            if link.get("kind") != "dispatch" or not link.get("startedAt"):
                continue
            live = link.get("state") in live_states
            end = now if live else (link.get("settledAt") or link.get("startedAt"))
            worker_segments.append({
                "start": link["startedAt"], "end": end, "live": live,
                "state": link.get("state") or "", "ref": ref, "title": title,
                "label": _clip(red.text(link.get("title")), 80),
            })
        for kind, at in (("created", item.get("createdAt")), ("closed", item.get("closedAt")),
                         ("waiting", (item.get("wait") or {}).get("at")), ("activity", item.get("lastActivityAt"))):
            if at:
                events.append({"at": at, "kind": kind, "ref": ref, "title": title, "status": item.get("status")})

    for item in open_items:
        act = _activity(item)
        idle_h = (now - act) / HOUR_MS
        dispatches = [l for l in item.get("links") or [] if l.get("kind") == "dispatch"]
        live = [l for l in dispatches if l.get("state") in live_states]
        workers += len(live)
        status = item["status"]
        wait = item.get("wait") or {}
        wait_text = wait.get("text") or ""
        evs = ctx["events"].get(item.get("uid")) or []
        blocker, blocker_bot = _blocker(item, wait_text, bot["name"], ctx)
        base = {"ref": red.item_ref(item), "title": red.item_title(item), "status": status, "at": act,
                "idle_hours": round(idle_h, 1), "uid": item.get("uid"),
                "number": None if red.enabled else item.get("number"),
                "chat": None if red.enabled else _chat_id(item),
                "bot_id": None if red.enabled else bot.get("id"),
                "link": item_link(item, red)}
        row = {**base, "blocker": blocker, "blocker_bot": blocker_bot, "bot": bot["name"],
               "wait_since": wait.get("at") or act, "note": red.note(wait_text), "live": len(live)}

        if status == "needs_you":
            q = (item.get("question") or {})
            row["note"] = red.note(q.get("gist") or q.get("text") or "", 160)
            signals.append({**base, "kind": "needs_you", "note": row["note"]})

        paused = None
        if status in ("planned", "in_progress") and not live:
            if status == "planned":
                paused = rules.owner_paused(item, evs, now)
            decided_at, how = (None, None) if paused else rules.owner_decision(item, evs, ctx["ref_events"])
            if decided_at:
                progress = [e["at"] for e in evs if rules.is_progress(e) and e["at"] > decided_at]
                since = max(progress + [decided_at])
                quiet_h = (now - since) / HOUR_MS
                if quiet_h > th["decided_idle_hours"]:
                    signals.append({**base, "kind": "decided_idle", "how": how,
                                    "decided_days": round((now - decided_at) / DAY_MS, 1),
                                    "quiet_hours": round(quiet_h, 1)})
                    row["decided"] = True
        if paused:
            row["blocker"] = "external"
            row["paused"] = True
        decided = row.get("decided")

        if status == "in_progress" and not live and idle_h > th["spinning_hours"] and not decided:
            last = sorted(dispatches, key=lambda l: l.get("settledAt") or l.get("startedAt") or 0)
            lost = bool(last) and last[-1].get("state") in ("missing", "failed", "stopped", "lost")
            signals.append({**base, "kind": "spinning", "lost_worker": lost})
        if live and idle_h > th["stalled_worker_hours"]:
            signals.append({**base, "kind": "stalled_worker", "workers": len(live)})
        if status == "planned" and idle_h > th["stale_planned_hours"] and not decided:
            if paused:
                signals.append({**base, "kind": "paused", "how": paused})
            else:
                signals.append({**base, "kind": "stale_planned"})
        if status == "waiting" and idle_h > th["long_wait_hours"]:
            watch = rules.watching(item)
            if watch:
                signals.append({**base, "kind": "watching", "how": watch})
            else:
                signals.append({**base, "kind": "long_wait"})
        row["_wait_text"] = wait_text
        row["_item"] = item
        rows.append(row)

    done = [i for i in items if i.get("status") == "done"]
    closed_at = lambda i: i.get("closedAt") or _activity(i)
    done24 = sum(1 for i in done if closed_at(i) >= now - DAY_MS)
    done7 = sum(1 for i in done if closed_at(i) >= now - 7 * DAY_MS)
    done_prev7 = sum(1 for i in done if now - 14 * DAY_MS <= closed_at(i) < now - 7 * DAY_MS)
    done_today = [{"ref": red.item_ref(i), "title": red.item_title(i), "at": closed_at(i)}
                  for i in sorted(done, key=closed_at, reverse=True) if closed_at(i) >= ctx["today"]]

    runs = [r for r in snap.get("runs") or [] if ctx["auto_bot"].get(r.get("automationId")) == bot["id"]]
    run_marks = []
    window = now - th["failed_run_window_hours"] * HOUR_MS
    run_counts = Counter()
    failed24, flight = [], []
    for r in runs:
        at = r.get("scheduledFor") or r.get("startedAt") or 0
        cat = run_category(r.get("status"), ctx["cfg"])
        auto = ctx["autos"].get(r.get("automationId")) or {}
        name = red.automation_name(r.get("automationId"), auto.get("name"))
        run_marks.append({"at": at, "cat": cat, "status": r.get("status") or "", "name": name,
                          "error": _clip(red.note(r.get("error")), 120)})
        if at >= now - DAY_MS:
            run_counts[cat] += 1
        if at >= window and cat == "failed":
            failed24.append((at, r, name))
        if at >= window and cat == "in_flight":
            flight.append((at, r, name))
    for group_src, kind in ((failed24, "failed_run"), (flight, "run_in_flight")):
        group_src.sort(key=lambda x: -x[0])
        per_auto = {}
        for at, r, name in group_src:
            per_auto.setdefault(r.get("automationId"), []).append((at, r, name))
        for group in per_auto.values():
            at, r, name = group[0]
            signals.append({"ref": name, "title": name, "status": r.get("status") or "", "at": at, "kind": kind,
                            "note": _clip(red.note(r.get("error")), 120), "count": len(group), "schedule": True})

    last = max([_activity(i) for i in items] + [m["at"] for m in run_marks if m["cat"] == "ok"] + [0])
    return {
        "id": bot["id"],
        "name": bot["name"],
        "paused": bool(bot.get("paused")),
        "counts": {k: counts.get(k, 0) for k in OPEN},
        "open": len(open_items),
        "workers": workers,
        "done24": done24,
        "done7": done7,
        "done_prev7": done_prev7,
        "done_today": done_today,
        "runs24": sum(run_counts.values()),
        "ran24": run_counts["ok"],
        "skipped24": run_counts["skipped"],
        "failed24": len(failed24),
        "last": last,
        "signals": signals,
        "open_items": rows,
        "timeline": {"workers": worker_segments, "runs": run_marks, "events": events},
    }


def _correspond(a_row, b_items, names):
    """Does bot B have an open item that matches A's waiting item?"""
    a = a_row["_item"]
    a_text = " ".join([a.get("title") or "", a_row["_wait_text"], a.get("description") or ""])
    a_refs = rules.item_numbers(a_text)
    a_codes = rules.codes((a.get("title") or "") + " " + a_row["_wait_text"])
    for b in b_items:
        b_text = " ".join([b.get("title") or "", (b.get("wait") or {}).get("text") or "", b.get("description") or ""])
        if b.get("number") in a_refs:
            return True
        if a.get("number") in rules.item_numbers(b_text):
            return True
        if any(rules.has_code(b_text, repo, code) for repo, code in a_codes):
            return True
    return False


def _mutual_waits(bots, snap, all_items, ctx):
    """A is Waiting, its wait note names bot B, nothing is set to wake A (no
    enabled schedule linked), and B has no open item that matches: no shared
    item number and no shared MR/issue code in title, wait note or
    description. Only after A has waited longer than ``mutual_wait_hours``,
    so B gets time to pick the work up."""
    now, th = ctx["now"], ctx["th"]
    by_name = {b["name"]: b for b in bots}
    open_by_bot = {b["name"]: [i for i in all_items[b["id"]] if i.get("status") in OPEN] for b in bots}
    pairs = {}
    for a in bots:
        for row in a["open_items"]:
            if row["status"] != "waiting" or row["blocker"] != "bot":
                continue
            # A schedule will wake A again, so A is not stuck waiting.
            if rules.watching(row["_item"]) == "schedule":
                continue
            target = row["blocker_bot"]
            if target not in by_name:
                continue
            if (now - row["wait_since"]) / HOUR_MS <= th["mutual_wait_hours"]:
                continue
            if _correspond(row, open_by_bot[target], ctx["names"]):
                continue
            row["mutual"] = True
            a["signals"].append({"ref": row["ref"], "title": row["title"], "status": "waiting", "at": row["at"],
                                 "note": row["note"],
                                 "idle_hours": row["idle_hours"], "kind": "mutual_wait", "target": target,
                                 "number": row["number"], "link": row["link"], "chat": row.get("chat"),
                                 "bot_id": row.get("bot_id"),
                                 "wait_days": round((now - row["wait_since"]) / DAY_MS, 1)})
            pairs.setdefault((a["name"], target), []).append(
                {"ref": row["ref"], "title": row["title"], "wait_days": round((now - row["wait_since"]) / DAY_MS, 1)})
    return [{"from": k[0], "to": k[1], "items": v} for k, v in sorted(pairs.items())]


def _finish_bot(b, ctx):
    for row in b["open_items"]:
        row.pop("_item", None)
        row.pop("_wait_text", None)
    b["signals"].sort(key=lambda s: (LEVEL_RANK[SIGNALS[s["kind"]]], s["at"] or 0))
    levels = [SIGNALS[s["kind"]] for s in b["signals"]]
    b["level"] = "act" if "act" in levels else "warn" if "warn" in levels else "ok"
    b["n_act"] = levels.count("act")
    b["n_warn"] = levels.count("warn")
    b["blockers"] = Counter(r["blocker"] for r in b["open_items"])
    kinds = {s["kind"] for s in b["signals"]}
    if b["n_act"]:
        pose = "hand_raised"
    elif "stalled_worker" in kinds:
        pose = "stuck"
    elif "spinning" in kinds:
        pose = "sleeping"
    elif b["workers"]:
        pose = "typing"
    elif not b["open_items"]:
        pose = "away"
    elif all(r["status"] == "waiting" for r in b["open_items"]):
        pose = "waiting"
    else:
        pose = "thinking"
    b["pose"] = pose
    if b["workers"]:
        b["mode"] = "working"
    elif b["open_items"]:
        b["mode"] = "waiting"
    else:
        b["mode"] = "idle"
    # What the desk says the bot is on right now.
    # A bot with its hand up shows the task that needs the owner.
    order = {"working": 0, "you": 1, "idle": 2, "bot": 3, "human": 4, "external": 5}
    urgent = lambda r: 0 if (r["status"] == "needs_you" or r.get("decided") or r.get("mutual")) and b["n_act"] else 1
    cur = sorted(b["open_items"], key=lambda r: (urgent(r), order.get(r["blocker"], 9), -r["at"]))
    b["current"] = ({"ref": cur[0]["ref"], "title": cur[0]["title"], "blocker": cur[0]["blocker"],
                     "status": cur[0]["status"], "paused": bool(cur[0].get("paused"))} if cur else None)


def _trend(snap, all_items, now, tz, days=14):
    """Daily created and done counts for the last ``days`` local days, the open
    count at the end of each day, and week-over-week done counts."""
    start_today = _day_start(now, tz)
    starts = []
    d = datetime.datetime.fromtimestamp(start_today / 1000, tz)
    for k in range(days - 1, -1, -1):
        day = (d - datetime.timedelta(days=k))
        day = day.replace(hour=0, minute=0, second=0, microsecond=0)
        starts.append(int(day.timestamp() * 1000))
    ends = starts[1:] + [now]
    items = [i for its in all_items.values() for i in its]
    created = [0] * days
    done = [0] * days
    open_end = [0] * days
    for i in items:
        c = i.get("createdAt") or 0
        closed = i.get("closedAt") if i.get("status") not in OPEN else None
        for k in range(days):
            if starts[k] <= c < ends[k]:
                created[k] += 1
            if i.get("status") == "done" and closed and starts[k] <= closed < ends[k]:
                done[k] += 1
            if c < ends[k] and (closed is None or closed >= ends[k]):
                open_end[k] += 1
    return {"days": starts, "created": created, "done": done, "open": open_end}
