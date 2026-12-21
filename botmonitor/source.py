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
      "link_times_from_events": True,   # linked events keep what they added
      # The next three only from collect(spend=True):
      "older_items": {<bot id>: [<item>]},   # closed ones further back, up to 30
                # days; only the usage and spend models read them, not the page
      "closed_item_days": <how far back items + older_items list closed ones>,
      "closer_events_unread": {"deferred": [<item uid>],   # waiting for a later build
                               "failed": [<item uid>]},    # could not be read
      "automations": [<automation as printed by `automations list --json`>],
      "runs": [<run as printed by `automations runs --json`>],
      "events": {<item uid>: [<compact event>]},   # open Planned / In progress; with
                # spend=True also canceled / done-with-no-link items closed in the last 30 days
      "ref_events": {<event id>: <compact event>}  # owner events other items point at
    }
"""
import json
import os
import subprocess
import sys
import threading
import time

from . import history, rules
from .config import bot_entries, closed_events_per_build, orca_command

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


def _paged(run, args, key, stop=None, max_pages=60, cut_off=None):
    """Rows of every page until ``stop``. ``cut_off`` (a list) gets True when
    ``max_pages`` ended the paging while there was more to read."""
    out, cursor = [], None
    for _ in range(max_pages):
        page = run(*args, "--limit", str(PAGE), *(["--cursor", cursor] if cursor else []))
        rows = page.get(key) or []
        out.extend(rows)
        cursor = page.get("nextCursor")
        if not cursor or not rows or (stop and stop(rows)):
            break
    else:
        if cut_off is not None:
            cut_off.append(True)
    return out


def _items_for(run, bot_name, now, older=None, covered=None):
    """The items the page shows. With ``older`` (a list), paging goes on to
    SPEND_CLOSED_ITEM_DAYS and the rows the page would not have read go there.
    If the page limit ends the paging early, ``covered`` (a list) gets the
    number of whole days the rows do reach back."""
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

    cut_off = []
    recent = _paged(run, ["bot", "item", "list", "--bot", bot_name, "--all"], "items", stop=stop, cut_off=cut_off)
    if cut_off and covered is not None:
        oldest = min((r.get("lastActivityAt") or 0) for r in recent)
        covered.append(max(0, int((now - oldest) // DAY_MS)))
    cut = page_end[0] if page_end else len(recent)
    for item in recent[:cut]:
        items.setdefault(item["uid"], item)
    if older is not None:
        older.extend({i["uid"]: i for i in recent[cut:] if i["uid"] not in items}.values())
    return list(items.values())


def collect(cfg, now=None, log=None, spend=False):
    """Collect a snapshot from the local Orca instance. Never writes to Orca.

    ``spend``: also read what only the spend model uses (closed items back to
    SPEND_CLOSED_ITEM_DAYS and the events of some of them). No page shows spend
    yet, so a page build leaves it off and pays nothing for it."""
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

    items, older, covered, stats = {}, {}, [], {}
    for bot in bots:
        if spend:
            older[bot["id"]] = []
            items[bot["id"]] = _items_for(run, bot["name"], now, older=older[bot["id"]], covered=covered)
        else:
            items[bot["id"]] = _items_for(run, bot["name"], now)

    events, ref_events = _events(run, cfg, items, log, older=older, now=now, stats=stats,
                                 closed_since=now - SPEND_CLOSED_ITEM_DAYS * DAY_MS if spend else None)

    automations = run("automations", "list").get("automations") or []
    horizon = now - 7 * DAY_MS
    runs = _paged(
        run, ["automations", "runs"], "runs",
        stop=lambda rows: min((r.get("scheduledFor") or 0) for r in rows) < horizon,
    )
    runs = [r for r in runs if (r.get("scheduledFor") or r.get("startedAt") or 0) >= horizon]

    snap = {
        "now": now,
        "timezone": cfg.get("timezone"),
        "bots": bots,
        "items": items,
        "automations": automations,
        "runs": runs,
        "events": events,
        "ref_events": ref_events,
        "link_times_from_events": True,
    }
    if spend:
        snap.update(older_items=older, closed_item_days=min([SPEND_CLOSED_ITEM_DAYS, *covered]),
                    closer_events_unread={k: stats.get(k, []) for k in ("deferred", "failed")})
    return snap


def _cache_path(cfg):
    path = cfg.get("event_cache")
    if not path:
        return None
    return path if os.path.isabs(path) else os.path.join(ROOT, path)


# --serve builds the inbox and the statement on two threads of one process, and both read, merge and
# write the event cache: this lock keeps one from losing what the other saved (or reading it half-written).
_CACHE_LOCK = threading.Lock()


def _load_cache(path):
    with _CACHE_LOCK:
        return _read_cache(path)


def _read_cache(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _save_cache(path, cache):
    """Write the whole cache to a temp file of this process and thread, then rename it over the cache.

    Two processes (the Orca plugin runs the inbox and the spend tab side by side) or two threads of one
    (--serve: the inbox and the statement) may save at once: each rename is atomic, so a reader sees one
    whole file or the other, never a mix of two half-written ones. A rename refused because another
    process holds the file (Windows) is tried again briefly; the temp file never stays behind."""
    if not path:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cache, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == REPLACE_TRIES - 1:
                    raise
                time.sleep(0.05 * (attempt + 1))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


REPLACE_TRIES = 5


# Bump when compact_event keeps more: an entry cached before has to be read again.
EVENT_CACHE_VERSION = 2


def all_items(snap, bot_id):
    """One bot's items including the older closed ones (for the usage and spend models)."""
    return [*((snap.get("items") or {}).get(bot_id) or []), *((snap.get("older_items") or {}).get(bot_id) or [])]


def _checkpoint(path, cache, log):
    """Save between fetches, so a build that is killed keeps what it has read. Entries another build
    saved meanwhile are kept."""
    try:
        with _CACHE_LOCK:
            _save_cache(path, {**_read_cache(path), **cache})
    except OSError:
        log("warning: the event cache could not be saved")


def _save_merged(path, start, fresh, keep, log):
    """The last save of a build: what it read or kept (``fresh``), plus what another build saved since
    this one read the cache at ``start``. Never raises: the page does not depend on the cache."""
    try:
        with _CACHE_LOCK:
            out = dict(fresh)
            for key, entry in _read_cache(path).items():
                if key not in out and (entry != start.get(key) or keep(entry)):
                    out[key] = entry
            _save_cache(path, out)
    except OSError:
        log("warning: the event cache could not be saved")


def _closed_at(item):
    return item.get("closedAt") or item.get("lastActivityAt") or item.get("updatedAt") or 0


def _needs_closer(item, since):
    """A closed item whose events matter: who closed it decides "canceled by the bot or a changed
    direction" and "done, nothing to check". Done items with a PR / URL / file link need neither."""
    status = item.get("status")
    if status != "canceled" and not (status == "done" and not history.evidence_links(item)):
        return False
    return _closed_at(item) >= since


def _events(run, cfg, items, log, older=None, closed_since=None, now=None, stats=None):
    """Events for open Planned / In progress items (rule "you decided, the bot
    has not moved", and "the owner paused it"). Each `bot item show` result
    is cached under (item, last event id), so only changed items are asked
    again. Items the descriptions point at ("item 963 e17171") are fetched
    once to check whether that event came from the owner.

    With ``closed_since``, also the items closed since then that are canceled or
    done with nothing to check (``items`` and ``older``), one call each, cached
    the same way: newest closed first, at most ``closed_events_per_build`` calls
    (``stats["deferred"]`` names the ones left for a later build,
    ``stats["failed"]`` the ones that could not be read). Their cache entries are
    kept by builds that do not ask for them.

    An item whose events could not be read gets no entry (unknown), never an
    empty list: "no events" must not be mistaken for "nothing happened"."""
    path = _cache_path(cfg)
    cache = _load_cache(path)
    fresh = {}

    def cached(key, last_event):
        hit = cache.get(key)
        if hit and last_event and hit.get("last") == last_event and hit.get("v") == EVENT_CACHE_VERSION:
            return hit
        return None

    def show(key, number, last_event, closed_at=None):
        mark = {"closed_at": closed_at} if closed_at else {}
        hit = cached(key, last_event)
        if hit:
            fresh[key] = {**hit, **mark}
            return hit["events"]
        try:
            data = run("bot", "item", "show", str(number))
        except OrcaError:
            log("warning: could not read one item's events; skipped")
            return None     # unknown, not "no events": the item gets no entry below
        evs = [rules.compact_event(e) for e in (data.get("events") or [])]
        last = (data.get("item") or {}).get("lastEventId") or last_event
        fresh[key] = {"v": EVENT_CACHE_VERSION, "last": last, "events": evs, **mark}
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

    # Last, so that everything the page needs is read first.
    if closed_since is not None:
        wanted = sorted((i for bot_items in (*items.values(), *(older or {}).values()) for i in bot_items
                         if _needs_closer(i, closed_since)), key=_closed_at, reverse=True)
        budget, deferred, failed = closed_events_per_build(cfg), [], []
        for item in wanted:
            fetch = cached(item["uid"], item.get("lastEventId")) is None
            if fetch and budget <= 0:
                deferred.append(item["uid"])
                continue
            evs = show(item["uid"], item.get("number"), item.get("lastEventId"), closed_at=_closed_at(item))
            if evs is None:
                failed.append(item["uid"])
            else:
                events[item["uid"]] = evs
            if fetch:
                budget -= 1
                _checkpoint(path, fresh, log)
        if stats is not None:
            stats.update(deferred=deferred, failed=failed)

    keep_since = (now or int(time.time() * 1000)) - SPEND_CLOSED_ITEM_DAYS * DAY_MS

    def keep(entry):
        return isinstance(entry, dict) and entry.get("v") == EVENT_CACHE_VERSION and (entry.get("closed_at") or 0) >= keep_since

    for key, entry in cache.items():
        if key not in fresh and keep(entry):
            fresh[key] = entry
    _save_merged(path, cache, fresh, keep, log)
    return events, ref_events


def load_demo(path=DEMO_PATH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
