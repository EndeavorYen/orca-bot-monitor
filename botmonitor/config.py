"""Configuration loading.

Lookup order: ``--config PATH`` if given, else ``config.local.json`` next to
``monitor.py`` if it exists, else built-in defaults. ``config.local.json`` is
git-ignored so real bot names never enter the repository.
"""
import copy
import json
import os
import sys

DEFAULTS = {
    # null uses the language default ("Bot team monitor").
    "title": None,
    # "en" or "zh-TW". null: static files are written in English first, and
    # --serve follows the browser (any Chinese -> zh-TW, else en). In --serve
    # ?lang= and the reader's last choice on the page come before this setting.
    "language": None,
    # IANA zone name such as "Europe/Berlin"; null means the machine's local zone.
    "timezone": None,
    # null means "ask `orca bot list`". An entry is a bot name, or an object
    # {"name": "Lyra", "role": "research"}: the owner-declared role. A research
    # (or review) bot is not expected to leave a PR (design manager-view §3.2, D8).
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
        # item (no PR) in 2 x spin_window_hours since its last status change.
        "spin_runs": 3,
        "spin_failures": 3,
        "spin_attempts": 4,
        "spin_window_hours": 24,
        # Spend labels (model only for now; botmonitor/spend.py, design §3.5).
        # "Busy, no progress" needs an open item whose spend in the period is at
        # least busy_cost_multiple x the median spend per item of its bot, or at
        # least busy_cost_amount (in the price currency; null = off), and at
        # least busy_dispatches dispatches since the owner last touched it.
        "busy_cost_multiple": 2,
        "busy_cost_amount": None,
        # When some of a bot's spend in the period has no price, (a) is weighed in
        # tokens instead: busy_cost_multiple x the bot's median tokens per item, or
        # at least busy_tokens tokens on the item.
        "busy_tokens": 10_000_000,
        "busy_dispatches": 3,
        # Below this share of tokens tied to a bot, a period says low_coverage.
        "coverage_min_pct": 80,
    },
    # Other names a bot goes by in wait notes, e.g. {"Juno Writer": ["Juno"]}.
    "bot_aliases": {},
    # People (reviewers and so on) whose names in a wait note mean "waiting on a human".
    "humans": [],
    # Where `bot item show` results are cached between runs (keyed by item and
    # last event id). Relative paths are relative to monitor.py. null disables.
    "event_cache": "out/.event-cache.json",
    # Only for the spend model (collect(spend=True); no page asks for it yet):
    # at most this many `bot item show` calls for closed items per build.
    "closed_events_per_build": 24,
    # Dispatch link states that count as a live worker.
    "live_dispatch_states": ["working", "ready", "running"],
    # Automation run statuses. An unknown status counts as in flight unless
    # it contains fail, error, timeout, abort or crash.
    "ok_run_statuses": ["completed", "dispatched"],
    "in_flight_run_statuses": ["dispatching", "running", "queued", "pending", "starting", "in_progress"],
    "skipped_run_statuses": ["skipped_precheck", "skipped"],
    "failed_run_statuses": ["dispatch_failed", "failed", "error"],
    # Token usage (model only for now; see botmonitor/usage.py). Reads only the
    # usage fields of local agent logs (ids, time, model, token counts, session
    # and cwd), never message text. enabled: false reads nothing at all.
    "usage": {
        "enabled": True,
        # null: ~/.claude/projects (and $CLAUDE_CONFIG_DIR, Orca's Claude
        # profiles); ~/.codex/sessions (and $CODEX_HOME, Orca's Codex home).
        "claude_dirs": None,
        "codex_dirs": None,
        # Periods summed in the model, in days.
        "periods_days": [7, 30],
        # Per-file cache (size + mtime). Relative paths are relative to monitor.py. null: memory only.
        "cache": "out/.usage-cache.json",
        # Stop reading new logs after this many seconds per build; the rest is
        # read on the next build (coverage says so meanwhile).
        "read_budget_seconds": 10,
        # Public `orca orchestration worker-show` calls per build to learn a dispatch's worktree.
        "cli_lookups_per_build": 24,
        # Experimental, opt-in: also read Orca's internal databases (read-only).
        "orca_internal": False,
        # null: Orca's data folder for this OS.
        "orca_data_dir": None,
    },
    # API prices for the cost estimate, per `per_tokens` tokens. null: no cost,
    # only token counts. See config.example.json; fill in real prices yourself.
    "prices": None,
    # The spend statement's label names, if you want your own words (the rules and evidence stay the
    # same): {"busy_no_progress": {"en": "...", "zh-TW": "..."}, ...}. Also done_without_evidence,
    # cost_no_delivery, overlap, no_work. null: the built-in wording (design manager-view §3.5, D7).
    "spend_wording": None,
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


def load_config(path=None, warn=None):
    """Return the merged config. ``path=None`` tries config.local.json.

    ``warn(msg)`` receives warnings (default: print to stderr). A file whose top
    level is not an object is ignored with a warning, like bad thresholds."""
    warn = warn or (lambda msg: print(msg, file=sys.stderr))
    if path is None:
        path = default_config_path()
        if not os.path.exists(path):
            return copy.deepcopy(DEFAULTS)
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        warn(f"warning: the config must be a JSON object (got {type(data).__name__}); using the defaults")
        data = {}
    cfg = _merge(DEFAULTS, data)
    validate_thresholds(cfg, warn)
    return cfg


# Spinning thresholds are counts and hours used as list sizes and windows:
# whole numbers, at least 1.
SPIN_KEYS = ("spin_runs", "spin_failures", "spin_attempts", "spin_window_hours")
# Spend: a count of dispatches, whole and at least 1 like the spinning ones.
WHOLE_KEYS = SPIN_KEYS + ("busy_dispatches",)


def _whole(value):
    """int >= 1 for a number (floats are truncated, below 1 is raised to 1),
    None for anything else (strings, booleans, null)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    try:
        return max(1, int(value))
    except (OverflowError, ValueError):
        return None


def closed_events_per_build(cfg):
    """A whole number of at least 1; bad values give the default."""
    good = _whole(cfg.get("closed_events_per_build"))
    return DEFAULTS["closed_events_per_build"] if good is None else good


def threshold(th, key):
    """A spinning threshold, never invalid: bad values give the default."""
    good = _whole((th or {}).get(key))
    return DEFAULTS["thresholds"][key] if good is None else good


def validate_thresholds(cfg, warn=None):
    """Clamp the spinning thresholds in place; bad values fall back to the
    default with a warning instead of crashing later."""
    warn = warn or (lambda msg: print(msg, file=sys.stderr))
    if not isinstance(cfg.get("thresholds"), dict):
        warn("warning: thresholds must be an object; using the defaults")
        cfg["thresholds"] = copy.deepcopy(DEFAULTS["thresholds"])
    th = cfg["thresholds"]
    for key in WHOLE_KEYS:
        value = th.get(key)
        fixed = threshold(th, key)
        if value != fixed or isinstance(value, bool):
            if _whole(value) is None:
                warn(f"warning: thresholds.{key} must be a whole number >= 1; using {fixed}")
            else:
                warn(f"warning: thresholds.{key} set to {fixed}")
            th[key] = fixed
    return cfg


def bot_entries(cfg):
    """[(name, role)] from the config's ``bots`` (None when it is null: ask Orca).
    An entry is a name or ``{"name", "role"}``; anything else is skipped."""
    raw = cfg.get("bots")
    if raw is None:
        return None
    out = []
    for entry in raw if isinstance(raw, list) else []:
        if isinstance(entry, str):
            out.append((entry, None))
        elif isinstance(entry, dict) and isinstance(entry.get("name"), str):
            role = entry.get("role")
            out.append((entry["name"], role.strip().lower() if isinstance(role, str) and role.strip() else None))
    return out


def bot_roles(cfg):
    """{bot name: role} for the bots the config gives a role."""
    return {name: role for name, role in bot_entries(cfg) or [] if role}


def orca_command(cfg):
    return cfg.get("orca_command") or os.environ.get("ORCA_CLI_COMMAND") or "orca"
