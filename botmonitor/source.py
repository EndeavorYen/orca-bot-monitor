"""Read-only data collection from the Orca CLI, plus the demo fixture loader.

Both paths produce the same "snapshot" dict, so the analysis code never knows
whether the data is real:

    {
      "now": <epoch ms>,
      "timezone": <IANA name or null>,
      "bots": [{"id", "name", "paused", "purpose"}],
      "items": {<bot id>: [<item as printed by `bot item list --json`>]},
                # open items, plus done and canceled ones closed in the last
                # 15 days; each keeps its links (dispatch, pr, automation, url),
                # doneMeans and closeNote (the cancel reason)
      "automations": [<automation as printed by `automations list --json`>],
      "runs": [<run as printed by `automations runs --json`>],
      "events": {<item uid>: [<compact event>]},   # open Planned / In progress only
      "ref_events": {<event id>: <compact event>}  # owner events other items point at
    }
"""
import json
import os
import subprocess
import sys
import time

from . import rules
from .config import bot_entries, orca_command

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS
PAGE = 100  # the CLI caps one page at 100 rows
OPEN_STATUSES = ("needs_you", "in_progress", "waiting", "planned")
# Closed (done and canceled) items are listed only this far back. The usage
# reader uses it to say which periods the public data cannot fully cover.
CLOSED_ITEM_DAYS = 15

DEMO_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo", "snapshot.json")


class OrcaError(RuntimeError):
    pass


def _runner(cmd):
    def run(*args):
        proc = subprocess.run([cmd, *args, "--json"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180)
        try:
            data = json.loads(proc.stdout)
        except ValueError:
            raise OrcaError(f"`{' '.join(args[:3])}` did not print JSON (exit {proc.returncode})")
        if isinstance(data, dict) and "result" in data:
            return data["result"] or {}
        return data
    return run


def _paged(run, args, key, stop=None, max_pages=60):
    out, cursor = [], None
    for _ in range(max_pages):
        page = run(*args, "--limit", str(PAGE), *(["--cursor", cursor] if cursor else []))
        rows = page.get(key) or []
        out.extend(rows)
        cursor = page.get("nextCursor")
        if not cursor or not rows or (stop and stop(rows)):
            break
    return out


def _items_for(run, bot_name, now):
    # Open items: always every page, because an old open item may sit far
    # down a "newest change first" list.
    items = {i["uid"]: i for i in _paged(run, ["bot", "item", "list", "--bot", bot_name], "items")}
    # Closed items (done and canceled): only the recent ones are needed
    # (14-day trend and per-bot history).
    horizon = now - CLOSED_ITEM_DAYS * DAY_MS
    recent = _paged(
        run, ["bot", "item", "list", "--bot", bot_name, "--all"], "items",
        stop=lambda rows: min((r.get("lastActivityAt") or 0) for r in rows) < horizon,
    )
    for item in recent:
        items.setdefault(item["uid"], item)
    return list(items.values())


def collect(cfg, now=None, log=None):
    """Collect a snapshot from the local Orca instance. Never writes to Orca."""
    now = now or int(time.time() * 1000)
    log = log or (lambda msg: print(msg, file=sys.stderr))
    run = _runner(orca_command(cfg))

    listed = run("bot", "list").get("bots") or []
    by_name = {b.get("name"): b for b in listed}
    configured = bot_entries(cfg)
    wanted = [name for name, _role in configured] if configured else [b.get("name") for b in listed]
    excluded = set(cfg.get("exclude_bots") or [])
    bots = []
    for name in wanted:
        if name in excluded:
            continue
        info = by_name.get(name)
        if info is None:
            log(f"warning: a configured bot is not in `bot list`; skipped")
            continue
        bots.append({"id": info.get("id"), "name": name, "paused": bool(info.get("paused")),
                     # `bot list` calls what a bot is for "specialty".
                     "purpose": info.get("specialty")})

    items = {}
    for bot in bots:
        items[bot["id"]] = _items_for(run, bot["name"], now)

    events, ref_events = _events(run, cfg, items, log)

    automations = run("automations", "list").get("automations") or []
    horizon = now - 7 * DAY_MS
    runs = _paged(
        run, ["automations", "runs"], "runs",
        stop=lambda rows: min((r.get("scheduledFor") or 0) for r in rows) < horizon,
    )
    runs = [r for r in runs if (r.get("scheduledFor") or r.get("startedAt") or 0) >= horizon]

    return {
        "now": now,
        "timezone": cfg.get("timezone"),
        "bots": bots,
        "items": items,
        "automations": automations,
        "runs": runs,
        "events": events,
        "ref_events": ref_events,
    }


def _cache_path(cfg):
    path = cfg.get("event_cache")
    if not path:
        return None
    return path if os.path.isabs(path) else os.path.join(ROOT, path)


def _load_cache(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _save_cache(path, cache):
    if not path:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, ensure_ascii=False)
    os.replace(tmp, path)


def _events(run, cfg, items, log):
    """Events for open Planned / In progress items (rule "you decided, the bot
    has not moved", and "the owner paused it"). Each `bot item show` result
    is cached under (item, last event id), so only changed items are asked
    again. Items the descriptions point at ("item 963 e17171") are fetched
    once to check whether that event came from the owner.

    An item whose events could not be read gets no entry (unknown), never an
    empty list: "no events" must not be mistaken for "nothing happened"."""
    path = _cache_path(cfg)
    cache = _load_cache(path)
    fresh = {}

    def show(key, number, last_event):
        hit = cache.get(key)
        if hit and last_event and hit.get("last") == last_event:
            fresh[key] = hit
            return hit["events"]
        try:
            data = run("bot", "item", "show", str(number))
        except OrcaError:
            log("warning: could not read one item's events; skipped")
            return None     # unknown, not "no events": the item gets no entry below
        evs = [rules.compact_event(e) for e in (data.get("events") or [])]
        last = (data.get("item") or {}).get("lastEventId") or last_event
        fresh[key] = {"last": last, "events": evs}
        return evs

    events, wanted_refs = {}, {}
    for bot_items in items.values():
        for item in bot_items:
            if item.get("status") not in ("planned", "in_progress"):
                continue
            evs = show(item["uid"], item.get("number"), item.get("lastEventId"))
            if evs is None:
                continue
            events[item["uid"]] = evs
            texts = [item.get("title") or "", item.get("description") or ""] + [e["text"] for e in evs if e["kind"] == "made"]
            for text in texts:
                for m in rules.REF_EVENT_RE.finditer(text):
                    wanted_refs[m.group(2)] = int(m.group(1))
    ref_events = {}
    for event_id, number in wanted_refs.items():
        key = f"#{number}"
        evs = show(key, number, (cache.get(key) or {}).get("last"))
        for e in evs or []:
            if e["id"] == event_id:
                ref_events[event_id] = e
    _save_cache(path, fresh)
    return events, ref_events


def load_demo(path=DEMO_PATH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
