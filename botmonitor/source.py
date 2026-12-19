"""Read-only data collection from the Orca CLI, plus the demo fixture loader.

Both paths produce the same "snapshot" dict, so the analysis code never knows
whether the data is real:

    {
      "now": <epoch ms>,
      "timezone": <IANA name or null>,
      "bots": [{"id", "name", "paused"}],
      "items": {<bot id>: [<item as printed by `bot item list --json`>]},
      "automations": [<automation as printed by `automations list --json`>],
      "runs": [<run as printed by `automations runs --json`>]
    }
"""
import json
import os
import subprocess
import sys
import time

from .config import orca_command

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS
PAGE = 100  # the CLI caps one page at 100 rows
OPEN_STATUSES = ("needs_you", "in_progress", "waiting", "planned")

DEMO_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo", "snapshot.json")


class OrcaError(RuntimeError):
    pass


def _runner(cmd):
    def run(*args):
        proc = subprocess.run([cmd, *args, "--json"], capture_output=True, text=True, timeout=180)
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
    # Closed items: only the recent ones are needed (7-day completion count).
    horizon = now - 8 * DAY_MS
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
    wanted = cfg.get("bots") or [b.get("name") for b in listed]
    excluded = set(cfg.get("exclude_bots") or [])
    bots = []
    for name in wanted:
        if name in excluded:
            continue
        info = by_name.get(name)
        if info is None:
            log(f"warning: a configured bot is not in `bot list`; skipped")
            continue
        bots.append({"id": info.get("id"), "name": name, "paused": bool(info.get("paused"))})

    items = {}
    for bot in bots:
        items[bot["id"]] = _items_for(run, bot["name"], now)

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
    }


def load_demo(path=DEMO_PATH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
