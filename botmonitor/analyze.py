"""Turn a snapshot into the view model: per-bot counts, signals, office pose
and timeline marks.

Every free-text string that comes from Orca (item titles, wait notes, owner
questions, run errors, automation and worker names) passes through
``Redactor``. With ``redact=True`` those strings are replaced by neutral
stand-ins before anything reaches the renderer, so the HTML cannot leak them.
"""
from collections import Counter

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS

OPEN = ("needs_you", "in_progress", "waiting", "planned")

# Signal kinds. "bad" ones point at a bot that stopped making progress on its
# own; "warn" ones are softer. needs_you is not a signal: it is blocked on a
# person, not on the bot.
SIGNALS = {
    "spinning": "bad",
    "stalled_worker": "bad",
    "failed_run": "bad",
    "stale_planned": "warn",
    "long_wait": "warn",
}

# Office poses, most notable first.
POSES = ("stuck", "sleeping", "hand_raised", "typing", "thinking", "coffee", "away")


class Redactor:
    """Replaces Orca free text with stand-ins when enabled."""

    def __init__(self, enabled):
        self.enabled = enabled
        self._items = {}
        self._autos = {}

    def item_ref(self, item):
        if not self.enabled:
            return f"item {item.get('number', '?')}"
        uid = item.get("uid") or id(item)
        if uid not in self._items:
            self._items[uid] = len(self._items) + 1
        return f"item #{self._items[uid]}"

    def item_title(self, item):
        return self.item_ref(item) if self.enabled else (item.get("title") or "")

    def automation_name(self, auto_id, name):
        if not self.enabled:
            return name or ""
        if auto_id not in self._autos:
            self._autos[auto_id] = len(self._autos) + 1
        return f"schedule #{self._autos[auto_id]}"

    def text(self, value):
        """Free text (wait notes, questions, errors, worker titles)."""
        return "" if self.enabled else (value or "")


def _activity(item):
    return item.get("lastActivityAt") or item.get("updatedAt") or item.get("createdAt") or 0


def run_category(status, cfg):
    if status in cfg["ok_run_statuses"]:
        return "ok"
    if status in cfg["skipped_run_statuses"]:
        return "skipped"
    return "failed"


def _clip(text, n):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def analyze(snap, cfg, redact=False):
    now = snap["now"]
    th = cfg["thresholds"]
    live_states = set(cfg["live_dispatch_states"])
    red = Redactor(redact)

    autos = {a.get("id"): a for a in snap.get("automations") or []}
    auto_bot = {aid: ((a.get("bot") or {}).get("botId")) for aid, a in autos.items()}

    bots = []
    for bot in snap["bots"]:
        items = snap["items"].get(bot["id"]) or []
        # Stable redaction numbering: oldest item first.
        items = sorted(items, key=lambda i: (i.get("createdAt") or 0, i.get("number") or 0))
        bots.append(_analyze_bot(bot, items, snap, cfg, th, live_states, red, autos, auto_bot, now))

    flagged = sum(1 for b in bots if b["signals"])
    return {
        "now": now,
        "timezone": snap.get("timezone") or cfg.get("timezone"),
        "title": None if redact else cfg.get("title"),
        "language": cfg.get("language") or "en",
        "redacted": redact,
        "thresholds": th,
        "bots": bots,
        "totals": {
            "bots": len(bots),
            "flagged": flagged,
            "signals": sum(len(b["signals"]) for b in bots),
            "needs_you": sum(len(b["needs_you"]) for b in bots),
            "workers": sum(b["workers"] for b in bots),
        },
    }


def _analyze_bot(bot, items, snap, cfg, th, live_states, red, autos, auto_bot, now):
    open_items = [i for i in items if i.get("status") in OPEN]
    counts = Counter(i["status"] for i in open_items)
    signals, needs_you = [], []
    workers = stalled = spinning = 0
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
        live = [l for l in item.get("links") or [] if l.get("kind") == "dispatch" and l.get("state") in live_states]
        workers += len(live)
        base = {"ref": red.item_ref(item), "title": red.item_title(item), "status": item["status"], "at": act,
                "idle_hours": round(idle_h, 1)}
        status = item["status"]
        if status == "needs_you":
            q = (item.get("question") or {}).get("text") or ""
            needs_you.append({**base, "note": _clip(red.text(q), 140)})
        if status == "in_progress" and not live and idle_h > th["spinning_hours"]:
            spinning += 1
            signals.append({**base, "kind": "spinning", "workers": 0})
        if live and idle_h > th["stalled_worker_hours"]:
            stalled += 1
            signals.append({**base, "kind": "stalled_worker", "workers": len(live)})
        if status == "planned" and idle_h > th["stale_planned_hours"]:
            signals.append({**base, "kind": "stale_planned"})
        if status == "waiting" and idle_h > th["long_wait_hours"]:
            note = (item.get("wait") or {}).get("text") or ""
            signals.append({**base, "kind": "long_wait", "note": _clip(red.text(note), 100)})

    done = [i for i in items if i.get("status") == "done"]
    closed_at = lambda i: i.get("closedAt") or _activity(i)
    done24 = sum(1 for i in done if closed_at(i) >= now - DAY_MS)
    done7 = sum(1 for i in done if closed_at(i) >= now - 7 * DAY_MS)

    runs = [r for r in snap.get("runs") or [] if auto_bot.get(r.get("automationId")) == bot["id"]]
    run_marks = []
    window = now - th["failed_run_window_hours"] * HOUR_MS
    runs24 = ran24 = 0
    failed24 = []
    for r in runs:
        at = r.get("scheduledFor") or r.get("startedAt") or 0
        cat = run_category(r.get("status"), cfg)
        auto = autos.get(r.get("automationId")) or {}
        name = red.automation_name(r.get("automationId"), auto.get("name"))
        run_marks.append({"at": at, "cat": cat, "status": r.get("status") or "", "name": name,
                          "error": _clip(red.text(r.get("error")), 120)})
        if at >= now - DAY_MS:
            runs24 += 1
            ran24 += cat == "ok"
        if at >= window and cat == "failed":
            failed24.append((at, r, name))
    # One signal per schedule: its failure count and the latest failure.
    failed24.sort(key=lambda x: -x[0])
    per_auto = {}
    for at, r, name in failed24:
        per_auto.setdefault(r.get("automationId"), []).append((at, r, name))
    for group in per_auto.values():
        at, r, name = group[0]
        signals.append({"ref": "schedule", "title": name, "status": r.get("status") or "", "at": at, "kind": "failed_run",
                        "note": _clip(red.text(r.get("error")), 120), "count": len(group)})

    last = max([_activity(i) for i in items] + [m["at"] for m in run_marks if m["cat"] == "ok"] + [0])

    if stalled:
        pose = "stuck"
    elif spinning:
        pose = "sleeping"
    elif needs_you:
        pose = "hand_raised"
    elif workers:
        pose = "typing"
    elif not open_items:
        pose = "away"
    elif counts.get("in_progress") or counts.get("planned"):
        pose = "thinking"
    else:
        pose = "coffee"

    signals.sort(key=lambda s: (SIGNALS[s["kind"]] != "bad", s["at"] or 0))
    return {
        "id": bot["id"],
        "name": bot["name"],
        "paused": bool(bot.get("paused")),
        "counts": {k: counts.get(k, 0) for k in OPEN},
        "open": len(open_items),
        "workers": workers,
        "done24": done24,
        "done7": done7,
        "runs24": runs24,
        "ran24": ran24,
        "failed24": len(failed24),
        "last": last,
        "signals": signals,
        "needs_you": needs_you,
        "pose": pose,
        "timeline": {"workers": worker_segments, "runs": run_marks, "events": events},
    }
