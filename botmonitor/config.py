"""Configuration loading.

Lookup order: ``--config PATH`` if given, else ``config.local.json`` next to
``monitor.py`` if it exists, else built-in defaults. ``config.local.json`` is
git-ignored so real bot names never enter the repository.
"""
import copy
import json
import os

DEFAULTS = {
    # null uses the language default ("Bot team monitor").
    "title": None,
    "language": "en",
    # IANA zone name such as "Europe/Berlin"; null means the machine's local zone.
    "timezone": None,
    # null means "ask `orca bot list`".
    "bots": None,
    "exclude_bots": [],
    # null means $ORCA_CLI_COMMAND, falling back to "orca".
    "orca_command": None,
    "refresh_seconds": 300,
    "thresholds": {
        "spinning_hours": 2,
        "stalled_worker_hours": 6,
        "stale_planned_hours": 48,
        "long_wait_hours": 72,
        "failed_run_window_hours": 24,
        # Owner answered, then no bot progress for this long -> "needs you".
        "decided_idle_hours": 48,
        # A waits on bot B this long and B has no matching item -> mutual wait.
        "mutual_wait_hours": 24,
        # Idle spinning (model only for now). S1: this many real agent wake-ups
        # in spin_window_hours with no item activity. S2: this many failed runs
        # in a row for one automation. S3: this many finished workers on one
        # item in 2 x spin_window_hours with no status change.
        "spin_runs": 3,
        "spin_failures": 3,
        "spin_attempts": 4,
        "spin_window_hours": 24,
    },
    # Other names a bot goes by in wait notes, e.g. {"Juno Writer": ["Juno"]}.
    "bot_aliases": {},
    # People (reviewers and so on) whose names in a wait note mean "waiting on a human".
    "humans": [],
    # Where `bot item show` results are cached between runs (keyed by item and
    # last event id). Relative paths are relative to monitor.py. null disables.
    "event_cache": "out/.event-cache.json",
    # Dispatch link states that count as a live worker.
    "live_dispatch_states": ["working", "ready", "running"],
    # Automation run statuses. An unknown status counts as in flight unless
    # it contains fail, error, timeout, abort or crash.
    "ok_run_statuses": ["completed", "dispatched"],
    "in_flight_run_statuses": ["dispatching", "running", "queued", "pending", "starting", "in_progress"],
    "skipped_run_statuses": ["skipped_precheck", "skipped"],
    "failed_run_statuses": ["dispatch_failed", "failed", "error"],
}


def _merge(base, extra):
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if key.startswith("_"):
            continue
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def default_config_path():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "config.local.json")


def load_config(path=None):
    """Return the merged config. ``path=None`` tries config.local.json."""
    if path is None:
        path = default_config_path()
        if not os.path.exists(path):
            return copy.deepcopy(DEFAULTS)
    with open(path, encoding="utf-8") as fh:
        return _merge(DEFAULTS, json.load(fh))


def orca_command(cfg):
    return cfg.get("orca_command") or os.environ.get("ORCA_CLI_COMMAND") or "orca"
