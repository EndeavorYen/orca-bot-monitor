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
      "older_items": {<bot id>: [<item>]},   # closed ones further back, up to 30
                # days; only the usage and spend models read them, not the page
      "closed_item_days": <how far back items + older_items list closed ones>,
      "automations": [<automation as printed by `automations list --json`>],
      "runs": [<run as printed by `automations runs --json`>],
      "events": {<item uid>: [<compact event>]},   # open Planned / In progress, plus items
                # closed in the last 30 days that are canceled or done with no PR / URL / file
      "ref_events": {<event id>: <compact event>}  # owner events other items point at
    }
"""
import json
import os
import subprocess
import sys
import time

from . import history, rules
from .config import bot_entries, orca_command

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS
PAGE = 100  # the CLI caps one page at 100 rows
OPEN_STATUSES = ("needs_you", "in_progress", "waiting", "planned")
# Closed (done and canceled) items the page shows are listed only this far back.
CLOSED_ITEM_DAYS = 15
# The spend and redundancy checks look 30 days back. Those extra closed items are
# kept apart ("older_items") so the page reads exactly what it read before.
SPEND_CLOSED_ITEM_DAYS = 30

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


def _items_for(run, bot_name, now, older=None):
    """The items the page shows. With ``older`` (a list), paging goes on to
    SPEND_CLOSED_ITEM_DAYS and the rows the page would not have read go there."""
    # Open items: always every page, because an old open item may sit far
    # down a "newest change first" list.
    items = {i["uid"]: i for i in _paged(run, ["bot", "item", "list", "--bot", bot_name], "items")}
    # Closed items (done and canceled): only the recent ones are needed
    # (14-day trend and per-bot history).
    horizon = now - CLOSED_ITEM_DAYS * DAY_MS
    far = horizon if older is None else now - SPEND_CLOSED_ITEM_DAYS * DAY_MS
    seen, page_end = [0], []

    def stop(rows):
        seen[0] += len(rows)
        oldest = min((r.get("lastActivityAt") or 0) for r in rows)
        if oldest < horizon and not page_end:
            page_end.append(seen[0])        # where the page's own list ends
        return oldest < far

    recent = _paged(run, ["bot", "item", "list", "--bot", bot_name, "--all"], "items", stop=stop)
    cut = page_end[0] if page_end else len(recent)
    for item in recent[:cut]:
        items.setdefault(item["uid"], item)
    if older is not None:
        older.extend({i["uid"]: i for i in recent[cut:] if i["uid"] not in items}.values())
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

    items, older = {}, {}
    for bot in bots:
        older[bot["id"]] = []
        items[bot["id"]] = _items_for(run, bot["name"], now, older=older[bot["id"]])

    events, ref_events = _events(run, cfg, items, log, older=older,
                                 closed_since=now - SPEND_CLOSED_ITEM_DAYS * DAY_MS)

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
        "older_items": older,
        "closed_item_days": SPEND_CLOSED_ITEM_DAYS,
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


# Bump when compact_event keeps more: an entry cached before has to be read again.
EVENT_CACHE_VERSION = 2


def all_items(snap, bot_id):
    """One bot's items including the older closed ones (for the usage and spend models)."""
    return [*((snap.get("items") or {}).get(bot_id) or []), *((snap.get("older_items") or {}).get(bot_id) or [])]


def _needs_closer(item, since):
    """A closed item whose events matter: who closed it decides "canceled by the bot or a changed
    direction" and "done, nothing to check". Done items with a PR / URL / file link need neither."""
    status = item.get("status")
    if status != "canceled" and not (status == "done" and not history.evidence_links(item)):
        return False
    return (item.get("closedAt") or item.get("lastActivityAt") or item.get("updatedAt") or 0) >= since


def _events(run, cfg, items, log, older=None, closed_since=None):
    """Events for open Planned / In progress items (rule "you decided, the bot
    has not moved", and "the owner paused it"). Each `bot item show` result
    is cached under (item, last event id), so only changed items are asked
    again. Items the descriptions point at ("item 963 e17171") are fetched
    once to check whether that event came from the owner.

    With ``closed_since``, also the items closed since then that are canceled or
    done with nothing to check (``items`` and ``older``), one call each, cached
    the same way.

    An item whose events could not be read gets no entry (unknown), never an
    empty list: "no events" must not be mistaken for "nothing happened"."""
    path = _cache_path(cfg)
    cache = _load_cache(path)
    fresh = {}

    def show(key, number, last_event):
        hit = cache.get(key)
        if hit and last_event and hit.get("last") == last_event and hit.get("v") == EVENT_CACHE_VERSION:
            fresh[key] = hit
            return hit["events"]
        try:
            data = run("bot", "item", "show", str(number))
        except OrcaError:
            log("warning: could not read one item's events; skipped")
            return None     # unknown, not "no events": the item gets no entry below
        evs = [rules.compact_event(e) for e in (data.get("events") or [])]
        last = (data.get("item") or {}).get("lastEventId") or last_event
        fresh[key] = {"v": EVENT_CACHE_VERSION, "last": last, "events": evs}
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
    if closed_since is not None:
        for bot_items in (*items.values(), *(older or {}).values()):
            for item in bot_items:
                if _needs_closer(item, closed_since):
                    evs = show(item["uid"], item.get("number"), item.get("lastEventId"))
                    if evs is not None:
                        events[item["uid"]] = evs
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
