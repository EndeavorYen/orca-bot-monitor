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
    },
    # Dispatch link states that count as a live worker.
    "live_dispatch_states": ["working", "ready", "running"],
    # Automation run statuses. Anything not listed in either set is a failure.
    "ok_run_statuses": ["completed", "dispatched", "running", "queued", "pending"],
    "skipped_run_statuses": ["skipped_precheck", "skipped"],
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
