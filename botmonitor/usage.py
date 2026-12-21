"""Token usage: read agent session logs, attribute each message to an Orca
dispatch by time, and price it. Data only; no page shows it yet.

Design: docs/design/manager-view.md §2.3 (attribution), §3.1 (cost), §6 M-1
and §7 (D1 API-price estimate, D3 local logs, D4 privacy, D5 public first).

Privacy (D4). From a Claude Code log row only ``message.id``, ``requestId``,
``timestamp``, ``message.model``, ``message.usage`` (numbers, tier, speed),
``sessionId`` and ``cwd`` are kept; from a Codex log only the session id,
``cwd``, the model and the ``token_count`` totals. Message text is never kept,
cached or output. ``usage.enabled: false`` turns the whole reader off: no log,
database or CLI is touched.

Attribution chain (public first, D5):

    bot --item links--> dispatch (ctx_...) with [startedAt, settledAt]   (`bot item list`)
    dispatch --worker-list / worker-show--> worktree path                (public CLI)
    log message: timestamp inside the window and cwd inside the worktree -> that dispatch

Opt-in and experimental (``usage.orca_internal: true``): Orca's internal
databases add the dispatch's Orca session and that session's agent session ids
(``providerHandleChain``; a ``/clear`` adds a link), dispatches the public
items no longer list, and worktrees. A missing database, table or column only
lowers coverage. Anything that matches no window, or more than one, is
"unattributed" and never spread across bots.
"""
import calendar
import datetime
import glob
import hashlib
import json
import os
import pathlib
import re
import secrets
import sqlite3
import subprocess
import sys
import time

from .config import orca_command

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAY_MS = 24 * 3600 * 1000
TOKEN_TYPES = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")
CACHE_VERSION = 2
CHUNK = 8 << 20
HEAD_BYTES = 4096          # a rewritten log is told apart from a grown one by a hash of its start
PRICES_STALE_DAYS = 90
RECHECK_MS = 10 * 60 * 1000  # ask `worker-show` again about an unfinished dispatch after this long
WORKER_LIST_PAGES = 20
DB_TIMEOUT = 0.2           # seconds to wait on a locked internal database before giving up on it
# Paths compare case-insensitively only where the file system does.
CASE_INSENSITIVE = sys.platform == "win32"

# The log fields the reader takes (checked against demo/usage/shapes.json by the tests).
CLAUDE_FIELDS = ("type", "timestamp", "sessionId", "cwd", "requestId", "message.id", "message.model",
                 "message.usage.input_tokens", "message.usage.output_tokens",
                 "message.usage.cache_read_input_tokens", "message.usage.cache_creation_input_tokens",
                 "message.usage.cache_creation.ephemeral_5m_input_tokens",
                 "message.usage.cache_creation.ephemeral_1h_input_tokens",
                 "message.usage.service_tier", "message.usage.speed")
CODEX_FIELDS = ("timestamp", "type", "payload.type", "payload.id", "payload.cwd", "payload.model",
                "payload.info.total_token_usage", "payload.info.last_token_usage")

# Internal tables and the columns read from each (experimental, read-only).
INTERNAL = {
    "dispatch_contexts": ("orchestration.db", ("id", "dispatched_at", "completed_at", "assignee_orca_session_id")),
    "worker_dispatches": ("orchestration.db", ("dispatch_id", "worktree_id")),
    "bot_work": ("bot-work.sqlite", ("bot_id", "dispatch_id")),
    "item_links": ("bot-items.sqlite", ("item_uid", "kind", "ref")),
    "agent_session_records": ("agent-session-domain.db", ("session_id", "record_json")),
}
# Columns read when present; a missing one is a schema change, not a lost table.
INTERNAL_OPTIONAL = {"bot_work": ("closed_at",)}

_MEMORY = {}  # cache key -> cache dict; --serve keeps it between builds


# ---------------------------------------------------------------- time

def iso_ms(text):
    """UTC ISO string ("2031-03-04T10:00:00.000Z", or with an offset) -> epoch ms; None if unreadable."""
    if not isinstance(text, str):
        return None
    s = text.strip()
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return int(dt.timestamp() * 1000)


def utc_text_ms(text):
    """Orca's 'YYYY-MM-DD HH:MM:SS' (UTC when it has no zone; an offset such as
    '+08:00' or 'Z' is honoured) -> epoch ms; None if unreadable."""
    if not isinstance(text, str):
        return None
    ms = iso_ms(text)
    if ms is not None:
        return ms
    try:
        t = time.strptime(text.strip()[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return calendar.timegm(t) * 1000


def any_ms(value):
    """Epoch ms (a number below 10^11 is taken as seconds), UTC ISO text or Orca's UTC text -> epoch ms."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if value != value:
            return None
        return int(value * 1000) if abs(value) < 1e11 else int(value)
    if isinstance(value, str):
        return utc_text_ms(value)
    return None


# ---------------------------------------------------------------- places

def orca_data_dir(cfg_value=None):
    if cfg_value:
        return os.path.expanduser(cfg_value)
    if sys.platform == "win32":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "orca")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/orca")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "orca")


def default_dirs(ucfg):
    """{"claude": [...], "codex": [...]}: configured folders, else the usual places."""
    orca = orca_data_dir(ucfg.get("orca_data_dir"))
    claude = ucfg.get("claude_dirs")
    if claude is None:
        claude = [os.path.join(os.path.expanduser("~"), ".claude", "projects")]
        if os.environ.get("CLAUDE_CONFIG_DIR"):
            claude.append(os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects"))
        claude += glob.glob(os.path.join(orca, "claude-profiles", "*", "home", "projects"))
    codex = ucfg.get("codex_dirs")
    if codex is None:
        codex = [os.path.join(os.path.expanduser("~"), ".codex", "sessions")]
        if os.environ.get("CODEX_HOME"):
            codex.append(os.path.join(os.environ["CODEX_HOME"], "sessions"))
        # Orca runs Codex workers with their own home.
        codex += glob.glob(os.path.join(orca, "codex-runtime-home", "*", "sessions"))
    return {"claude": [os.path.expanduser(d) for d in claude], "codex": [os.path.expanduser(d) for d in codex]}


def _discover(dirs):
    """[(path, kind, stat)] for every *.jsonl under the folders, each real file once."""
    seen, out = set(), []
    for kind, tops in dirs.items():
        for top in tops:
            if not os.path.isdir(top):
                continue
            for folder, _subdirs, names in os.walk(top):
                for name in names:
                    if not name.endswith(".jsonl"):
                        continue
                    path = os.path.join(folder, name)
                    try:
                        real = os.path.realpath(path)
                        st = os.stat(path)
                    except OSError:
                        continue
                    if real in seen:
                        continue
                    seen.add(real)
                    out.append((path, kind, st))
    return out


def norm_path(path):
    """Forward slashes, no trailing slash; lowercased only where paths are case-insensitive (Windows)."""
    if not isinstance(path, str) or not path:
        return None
    path = path.replace("\\", "/").rstrip("/") or "/"
    return path.lower() if CASE_INSENSITIVE else path


def worktree_path(worktree_id):
    """Orca worktree id '<repo id>::<path>' -> normalized path."""
    if isinstance(worktree_id, str) and "::" in worktree_id:
        return norm_path(worktree_id.split("::", 1)[1])
    return None


# ---------------------------------------------------------------- log parsing

def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0


def _claude_row(line, path, index):
    """One Claude Code log line -> compact row, or None (not an assistant message with usage)."""
    try:
        obj = json.loads(line)
    except ValueError:
        return "broken"
    if not isinstance(obj, dict) or obj.get("type") != "assistant":
        return None
    msg = obj.get("message")
    usage = msg.get("usage") if isinstance(msg, dict) else None
    if not isinstance(usage, dict):
        return None
    ts = iso_ms(obj.get("timestamp"))
    if ts is None:
        return "broken"
    created = _int(usage.get("cache_creation_input_tokens"))
    split = usage.get("cache_creation")
    if isinstance(split, dict):
        w5, w1 = _int(split.get("ephemeral_5m_input_tokens")), _int(split.get("ephemeral_1h_input_tokens"))
        w5 += max(0, created - w5 - w1)
    else:
        w5, w1 = created, 0
    toks = [_int(usage.get("input_tokens")), _int(usage.get("output_tokens")),
            _int(usage.get("cache_read_input_tokens")), w5, w1]
    if not any(toks):
        return None
    mid, req = msg.get("id"), obj.get("requestId")
    key = f"c|{mid}|{req if isinstance(req, str) else ''}" if isinstance(mid, str) and mid else f"f|{path}|{index}"
    # Fast mode or a non-standard service tier may cost differently: the price table must
    # name it (``variants``), or the message is unpriced.
    variant = next((v for v in (usage.get("speed"), usage.get("service_tier"))
                    if isinstance(v, str) and v and v != "standard"), None)
    sid, cwd = obj.get("sessionId"), obj.get("cwd")
    model = msg.get("model") if isinstance(msg.get("model"), str) else None
    return [key, ts, model, variant, *toks, sid if isinstance(sid, str) else None, cwd if isinstance(cwd, str) else None]


def _codex_row(line, state):
    """One Codex log line -> compact row or None; updates ``state`` (session, cwd, model, last total)."""
    if b'"token_count"' not in line and b'"session_meta"' not in line and b'"turn_context"' not in line:
        return None
    try:
        obj = json.loads(line)
    except ValueError:
        return "broken"
    if not isinstance(obj, dict):
        return None
    payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
    kind = obj.get("type")
    if kind == "session_meta":
        # The first session_meta names this file's session; a fork repeats its parent's later.
        if state.get("session") is None and isinstance(payload.get("id"), str):
            state["session"] = payload["id"]
            state["cwd"] = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
        return None
    if kind == "turn_context":
        if isinstance(payload.get("model"), str):
            state["model"] = payload["model"]
        if isinstance(payload.get("cwd"), str):
            state["cwd"] = payload["cwd"]
        return None
    if kind != "event_msg" or payload.get("type") != "token_count":
        return None
    info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
    total, last = info.get("total_token_usage"), info.get("last_token_usage")
    if not isinstance(total, dict):
        return None
    prev = state.get("prev")
    if prev == total:
        return None  # the same total written again: no new usage
    state["prev"] = total
    if not isinstance(last, dict):
        last = {k: _int(total.get(k)) - _int((prev or {}).get(k)) for k in total}
    ts = iso_ms(obj.get("timestamp"))
    if ts is None:
        return "broken"
    cached, written = _int(last.get("cached_input_tokens")), _int(last.get("cache_write_input_tokens"))
    # input_tokens includes the cached part (verified); cache writes are assumed to be part of it too.
    toks = [max(0, _int(last.get("input_tokens")) - cached - written), _int(last.get("output_tokens")), cached, written, 0]
    if not any(toks):
        return None
    # A fork repeats the parent's rows with their original time and totals: same key, counted once.
    key = f"x|{obj.get('timestamp')}|{_int(total.get('total_tokens'))}|{_int(total.get('input_tokens'))}"
    return [key, ts, state.get("model"), None, *toks, state.get("session"), state.get("cwd")]


def _head_hash(fh, size):
    fh.seek(0)
    return hashlib.sha256(fh.read(min(size, HEAD_BYTES))).hexdigest()[:16]


def _scan(path, kind, st, entry):
    """Read a log from where the cached entry stopped (or from the start). Returns the new entry.

    A log that shrank, or whose first bytes changed (rewritten, not appended), is read again from the start."""
    with open(path, "rb") as fh:
        head = _head_hash(fh, min(st.st_size, (entry or {}).get("head_size") or HEAD_BYTES))
        return _scan_open(fh, path, kind, st, entry, head)


def _scan_open(fh, path, kind, st, entry, head):
    if (entry and st.st_size >= entry["size"] and entry.get("kind") == kind
            and entry.get("head") == head and entry.get("head_size", 0) <= st.st_size):
        start, rows, state, broken = entry["offset"], list(entry["rows"]), dict(entry.get("state") or {}), entry.get("broken", 0)
        index = entry.get("lines", 0)
    else:
        start, rows, state, broken, index = 0, [], {}, 0, 0
    offset = start
    fh.seek(start)
    tail = b""
    while True:
        chunk = fh.read(CHUNK)
        data = tail + chunk
        if not chunk:
            # A last line without a newline counts only if it is complete JSON.
            lines = [data] if data.strip() else []
            tail = b""
        else:
            cut = data.rfind(b"\n")
            if cut == -1:
                tail = data
                continue
            lines, tail = data[:cut].split(b"\n"), data[cut + 1:]
        for raw in lines:
            consumed = len(raw) + (1 if chunk else 0)
            line = raw.rstrip(b"\r")
            if not chunk:
                try:
                    json.loads(line)
                except ValueError:
                    break  # still being written; read it next time
            offset += consumed
            index += 1
            if not line.strip():
                continue
            if kind == "claude":
                if b'"assistant"' not in line or b'"usage"' not in line:
                    continue  # cheap skip: user, tool and system rows never carry usage
                row = _claude_row(line, path, index)
            else:
                row = _codex_row(line, state)
            if row == "broken":
                broken += 1
            elif row:
                rows.append(row)
        if not chunk:
            break
    head_size = min(st.st_size, HEAD_BYTES)
    if not entry or entry.get("head") != head or start == 0:
        head = _head_hash(fh, head_size)
    else:
        head_size = entry.get("head_size", head_size)
    return {"kind": kind, "mtime_ns": st.st_mtime_ns, "size": st.st_size, "offset": offset, "lines": index,
            "rows": rows, "state": state, "broken": broken, "head": head, "head_size": head_size}


# ---------------------------------------------------------------- cache

def _cache_path(ucfg):
    path = ucfg.get("cache")
    if not path:
        return None
    return path if os.path.isabs(path) else os.path.join(ROOT, path)


def _load_cache(path, key):
    cache = _MEMORY.get(key)
    if cache is None and path and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                cache = json.load(fh)
        except (OSError, ValueError):
            cache = None
    if not isinstance(cache, dict) or cache.get("version") != CACHE_VERSION:
        cache = {"version": CACHE_VERSION, "files": {}, "workers": {}}
    # A damaged part is rebuilt instead of failing every build.
    for part in ("files", "workers"):
        if not isinstance(cache.get(part), dict):
            cache[part] = {}
    _MEMORY[key] = cache
    return cache


def _entry_ok(entry, kind):
    """Whether a cached log entry has the shape this version writes (else the log is read again)."""
    try:
        return (isinstance(entry, dict) and entry.get("kind") == kind
                and all(isinstance(entry.get(k), int) and not isinstance(entry.get(k), bool)
                        for k in ("mtime_ns", "size", "offset", "lines", "broken", "head_size"))
                and isinstance(entry.get("head"), str) and isinstance(entry.get("state"), dict)
                and isinstance(entry.get("rows"), list)
                and all(isinstance(r, list) and len(r) == 11 and isinstance(r[0], str) and isinstance(r[1], int)
                        and all(isinstance(n, int) for n in r[4:9]) for r in entry["rows"]))
    except Exception:  # noqa: BLE001 - any oddity means "read it again"
        return False


def _save_cache(path, cache):
    if not path:
        return
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".{secrets.token_hex(6)}.tmp")
    try:
        # Only the user may read it: it holds session ids and folder paths.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(cache, separators=(",", ":")))  # one C-encoded string: much faster than json.dump
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)


def clear_memory():
    _MEMORY.clear()


# ---------------------------------------------------------------- reading logs

def read_logs(ucfg, now, horizon, cache, deadline):
    """Unique messages since ``horizon``: {key: {"ts", "model", "variant", "tokens", "sessions", "cwds"}}."""
    stats = {k: {"kind": "public", "files": 0, "read": 0, "cached": 0, "pending": 0, "stale": 0, "broken_lines": 0,
                 "unreadable": 0} for k in ("claude", "codex")}
    files = _discover(default_dirs(ucfg))
    files.sort(key=lambda f: f[2].st_mtime_ns, reverse=True)
    old = cache["files"]
    fresh = {}
    read_any = False
    for path, kind, st in files:
        if st.st_mtime_ns // 1_000_000 < horizon:
            continue  # last written before the period: nothing in it can count
        s = stats[kind]
        s["files"] += 1
        entry = old.get(path)
        if entry is not None and not _entry_ok(entry, kind):
            entry = None  # damaged cache entry: read the log again
            cache["changed"] = True
        if entry and entry["mtime_ns"] == st.st_mtime_ns and entry["size"] == st.st_size:
            s["cached"] += 1
        elif read_any and time.monotonic() > deadline:
            # Out of time this build: keep the older reading if there is one, finish next build.
            if entry:
                s["stale"] += 1
            else:
                s["pending"] += 1
                continue
        else:
            try:
                entry = _scan(path, kind, st, entry)
            except OSError:
                s["unreadable"] += 1  # locked, vanished or no permission: counted, tried again next build
                continue
            s["read"] += 1
            read_any = True
        s["broken_lines"] += entry.get("broken", 0)
        fresh[path] = entry
    if fresh.keys() != old.keys() or any(fresh[p] is not old.get(p) for p in fresh):
        cache["changed"] = True
    cache["files"] = fresh

    messages = {}
    for entry in fresh.values():
        for row in entry["rows"]:
            key, ts, model, variant = row[0], row[1], row[2], row[3]
            if ts < horizon or ts > now:
                continue
            toks, sid, cwd = row[4:9], row[9], row[10]
            msg = messages.get(key)
            if msg is None:
                msg = messages[key] = {"ts": ts, "model": model, "variant": variant, "tokens": list(toks),
                                       "sessions": set(), "cwds": set()}
            else:
                # Rows of one message carry the same usage; keep the largest in case one was cut short.
                msg["tokens"] = [max(a, b) for a, b in zip(msg["tokens"], toks)]
            if sid:
                msg["sessions"].add(sid)
            if cwd:
                msg["cwds"].add(cwd)
    return messages, stats


# ---------------------------------------------------------------- Orca side

def public_dispatches(snap):
    """Dispatches the public `bot item list` output links to items: {ctx: {...}}, plus a count with no window."""
    from .source import all_items
    out, no_window = {}, 0
    for bot_id in (snap.get("items") or {}):
        for item in all_items(snap, bot_id):
            for link in item.get("links") or []:
                if link.get("kind") != "dispatch" or not isinstance(link.get("ref"), str):
                    continue
                start = any_ms(link.get("startedAt"))
                if start is None:
                    no_window += 1
                    continue
                end = any_ms(link.get("settledAt"))
                out[link["ref"]] = {"bot": bot_id, "item": item.get("uid"), "start": start, "end": end,
                                    "link_start": start, "link_end": end, "state": link.get("state"),
                                    "public": True, "worktree": None, "worktree_public": False, "sessions": set()}
    return out, no_window


def _call(run, *args):
    try:
        return run(*args)
    except Exception:  # OrcaError, a missing CLI, a timeout: the lookup simply did not happen
        return None


def _worker_list(run):
    """{dispatch id: worktree id} from every page of `worker-list --full` (a cheap first pass)."""
    out, cursor = {}, None
    for _ in range(WORKER_LIST_PAGES):
        args = ["orchestration", "worker-list", "--full", "--limit", "100"] + (["--cursor", cursor] if cursor else [])
        page = _call(run, *args)
        if not isinstance(page, dict):
            break
        for row in page.get("workers") or []:
            if isinstance(row, dict) and isinstance(row.get("dispatchId"), str):
                res = row.get("resource") if isinstance(row.get("resource"), dict) else {}
                if isinstance(res.get("worktreeId"), str):
                    out[row["dispatchId"]] = res["worktreeId"]
        paging = page.get("page") if isinstance(page.get("page"), dict) else {}
        cursor = paging.get("nextCursor")
        if not isinstance(cursor, str) or not cursor:
            break
    return out


def _settled(info):
    """A worker-show answer that will not change: the dispatch completed and its worktree is known."""
    return isinstance(info, dict) and info.get("asked") is not None and info.get("completed_at") is not None \
        and bool(info.get("worktree"))


def lookup_workers(dispatches, cache, run, limit, horizon, now, live_states=()):
    """Ask the public CLI about each dispatch: its worktree, and `worker-show`'s own window
    (``dispatchedAt``, ``completedAt``). Answers are cached by dispatch id; an unfinished or
    incomplete answer is asked again after RECHECK_MS, never kept for good. A stopped or failed
    link (neither live nor completed) will not get a better answer, so it is asked once."""
    known = cache.setdefault("workers", {})
    for ctx, info in list(known.items()):
        if not isinstance(info, dict):
            del known[ctx]  # damaged or from an older version
    relevant = sorted((c for c, d in dispatches.items() if (d["end"] or now) >= horizon),
                      key=lambda c: -dispatches[c]["start"])

    def final(ctx):
        info = known.get(ctx)
        if _settled(info):
            return True
        state = dispatches[ctx].get("state")
        asked = isinstance(info, dict) and info.get("asked") is not None
        return asked and state is not None and state not in live_states and state != "completed"

    wanted = [c for c in relevant
              if not final(c) and now - ((known.get(c) or {}).get("asked") or 0) >= RECHECK_MS]
    stats = {"kind": "public", "dispatches": len(dispatches), "lookups": 0, "pending_lookups": 0}
    if wanted and run is not None:
        if any(not (known.get(c) or {}).get("worktree") for c in wanted):
            for ctx, wt in _worker_list(run).items():
                known.setdefault(ctx, {})["worktree"] = wt
            stats["lookups"] += 1
        # Never-asked dispatches first (newest first), then rechecks.
        wanted.sort(key=lambda c: (known.get(c, {}).get("asked") is not None, -dispatches[c]["start"]))
        for ctx in wanted:
            if stats["lookups"] > limit:
                stats["pending_lookups"] += 1
                continue
            shown = _call(run, "orchestration", "worker-show", "--dispatch", ctx, "--full")
            stats["lookups"] += 1
            if not isinstance(shown, dict):
                stats["pending_lookups"] += 1  # the CLI failed: ask again next build
                continue
            worker = shown.get("worker") if isinstance(shown.get("worker"), dict) else {}
            disp = shown.get("dispatch") if isinstance(shown.get("dispatch"), dict) else {}
            info = known.setdefault(ctx, {})
            info["worktree"] = worker.get("worktreeId") if isinstance(worker.get("worktreeId"), str) \
                else info.get("worktree")
            info["dispatched_at"] = any_ms(disp.get("dispatchedAt"))
            info["completed_at"] = any_ms(disp.get("completedAt"))
            info["asked"] = now
    elif wanted:
        stats["pending_lookups"] = sum(1 for c in wanted if c not in known)
    stats["windows_from_worker_show"] = 0
    for ctx, d in dispatches.items():
        info = known.get(ctx) or {}
        path = worktree_path(info.get("worktree"))
        if path:
            d["worktree"], d["worktree_public"] = path, True
        if apply_window(d, info.get("dispatched_at"), info.get("completed_at")):
            stats["windows_from_worker_show"] += 1
    stats["worktrees_known"] = sum(1 for d in dispatches.values() if d["worktree"])
    return stats


def apply_window(d, dispatched_at, completed_at):
    """Widen a dispatch's window with `worker-show`'s times (design review, plan B):
    start = min(link startedAt, dispatchedAt), end = max(settledAt, completedAt).
    The link's startedAt is often later than the dispatch really began. Returns True if it changed."""
    before = (d["start"], d["end"])
    if isinstance(dispatched_at, int):
        d["start"] = min(d["link_start"], dispatched_at)
    ends = [e for e in (d["link_end"], completed_at) if isinstance(e, int)]
    d["end"] = max(ends) if ends else None
    return (d["start"], d["end"]) != before


def close_windows(dispatches, live_states):
    """A dispatch with no end time is "still open" only while its link says it is live. A stopped
    or failed one without an end gets an empty window (counted), instead of running until now."""
    no_end = 0
    for d in dispatches.values():
        if d["end"] is None and d.get("state") is not None and d.get("state") not in live_states:
            d["end"] = d["start"]
            no_end += 1
    return no_end


def _ro_connect(path):
    """Read-only SQLite connection; the URI escapes % # ? and spaces in the path."""
    uri = pathlib.Path(os.path.abspath(path)).as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=DB_TIMEOUT)


def _select(con, table, cols):
    if table == "agent_session_records":
        # Only the handle chain: the record also holds conversation names and the last turn.
        try:
            return con.execute("SELECT session_id, CASE WHEN json_valid(record_json) THEN "
                               "json_extract(record_json, '$.providerHandleChain') ELSE record_json END "
                               "FROM agent_session_records").fetchall()
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc) or "busy" in str(exc):
                raise
            # No JSON functions in this SQLite: read the column and pick the chain in Python.
    return con.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()


def read_internal(folder):
    """Rows from Orca's internal databases (read-only). Each table is optional.

    Returns ({table: [row tuples]}, missing, absent) where ``missing`` names every
    database, table or column that could not be read and ``absent`` every optional
    column (INTERNAL_OPTIONAL) that is not there; its value reads as None. A locked
    or unreadable database is given up on at once (one short wait), not once per table."""
    tables, missing, absent = {}, [], []
    by_db = {}
    for table, (db, cols) in INTERNAL.items():
        by_db.setdefault(db, []).append((table, cols))
    for db, wanted in by_db.items():
        path = os.path.join(folder, db)
        if not os.path.isfile(path):
            missing.append(db)
            continue
        try:
            con = _ro_connect(path)
        except sqlite3.Error:
            missing.append(db)
            continue
        try:
            for table, cols in wanted:
                have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
                if not have:
                    missing.append(f"{db}:{table}")
                    continue
                gone = [c for c in cols if c not in have]
                if gone:
                    missing += [f"{db}:{table}.{c}" for c in gone]
                    continue
                extra = INTERNAL_OPTIONAL.get(table, ())
                absent += [f"{db}:{table}.{c}" for c in extra if c not in have]
                tables[table] = _select(con, table, tuple(cols) + tuple(c if c in have else "NULL" for c in extra))
        except sqlite3.Error:
            # Locked, corrupt or not a database: drop what this file gave and move on.
            for table, _cols in wanted:
                tables.pop(table, None)
            missing.append(db)
        finally:
            con.close()
    return tables, sorted(set(missing)), sorted(set(absent))


def _chain(raw):
    """The providerHandleChain list from a record (or from the chain itself), or None if the shape is unknown."""
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("utf-8", "replace")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return None
    if isinstance(raw, dict):
        raw = raw.get("providerHandleChain")
    return raw if isinstance(raw, list) else None


def merge_internal(dispatches, tables, horizon, absent=()):
    """Add what the internal tables know: Orca session -> agent sessions, worktrees, older dispatches.

    Returns (dispatches added, every agent session id Orca knows an owner for, schema problems,
    start times of added dispatches without a reliable end). A table whose rows no longer have the
    expected JSON or time shape, or an optional column that is gone (``absent``), is a schema
    problem: its data is not used and the public path stands alone.

    A dispatch only the internal tables know has no worker-show answer, so its window ends at the
    later of ``dispatch_contexts.completed_at`` and ``bot_work.closed_at`` (plan B for this path):
    workers often go on after completed_at. Without closed_at its end is not reliable."""
    problems = list(absent)
    agent_sessions = {}
    records = tables.get("agent_session_records", [])
    for session_id, raw in records:
        ids = set()
        for link in _chain(raw) or []:
            handle = link.get("handle") if isinstance(link, dict) else None
            if isinstance(handle, dict):
                for k in ("sessionId", "nativeId"):
                    if isinstance(handle.get(k), str):
                        ids.add(handle[k])
        if ids:
            agent_sessions[session_id] = ids
    if records and not agent_sessions:
        problems.append("agent-session-domain.db:agent_session_records.record_json.providerHandleChain")
    contexts = tables.get("dispatch_contexts", [])
    if contexts and not any(any_ms(start) is not None for _c, start, _e, _o in contexts):
        problems.append("orchestration.db:dispatch_contexts.dispatched_at")
        contexts = []
    work = tables.get("bot_work", [])
    bot_of = {ctx: bot for bot, ctx, _closed in work}
    closed_of = {ctx: any_ms(closed) for _bot, ctx, closed in work if closed is not None}
    if closed_of and not any(v is not None for v in closed_of.values()):
        problems.append("bot-work.sqlite:bot_work.closed_at")
        closed_of = {}
    item_of = {ref: uid for uid, kind, ref in tables.get("item_links", []) if kind == "dispatch"}
    worktree_of = {ctx: worktree_path(wt) for ctx, wt in tables.get("worker_dispatches", [])}
    if tables.get("worker_dispatches") and not any(worktree_of.values()):
        problems.append("orchestration.db:worker_dispatches.worktree_id")
        worktree_of = {}
    added, unreliable = 0, []
    for ctx, start, end, orca_session in contexts:
        start, end = any_ms(start), any_ms(end)
        d = dispatches.get(ctx)
        if d is None:
            bot = bot_of.get(ctx)
            closed = closed_of.get(ctx)
            ends = [e for e in (end, closed) if e is not None]
            end = max(ends) if ends else None
            if start is None or bot is None or (end is not None and end < horizon):
                continue
            if closed is None:
                unreliable.append(start)
            d = dispatches[ctx] = {"bot": bot, "item": item_of.get(ctx), "start": start, "end": end,
                                   # No live state is known: without an end it is closed, not open forever.
                                   "link_start": start, "link_end": end, "state": "internal", "public": False,
                                   "worktree": None, "worktree_public": False, "sessions": set()}
            added += 1
        d["sessions"] |= agent_sessions.get(orca_session, set())
    for ctx, path in worktree_of.items():
        d = dispatches.get(ctx)
        if d is not None and path and not d["worktree"]:
            d["worktree"] = path
    owned = set().union(*agent_sessions.values()) if agent_sessions else set()
    return added, owned, problems, unreliable


# ---------------------------------------------------------------- attribution and cost

def _ancestors(path):
    out = [path]
    while "/" in path.strip("/"):
        path = path.rsplit("/", 1)[0]
        out.append(path or "/")
    return out


def attribute(messages, dispatches, now, owned=frozenset()):
    """Each message -> (dispatch id, "public" / "experimental"), or (None, reason) with reason
    "outside_window" (its session or folder belongs to dispatches, but its time is in none of
    their windows), "not_a_dispatch" (no dispatch knows its session or folder, e.g. your own
    chats) or "ambiguous" (it falls in more than one window and nothing tells them apart).

    Windows are half-open, [start, end): a message exactly on the boundary of two adjacent
    windows belongs to the later one. An open window (still running) ends at ``now``, inclusive.

    Overlapping windows are told apart by session where one is known: first by the internal
    session chain, then by sessions whose other messages fell into exactly one of the candidates.

    ``owned`` (internal source only): agent sessions Orca knows the owner of. A message from
    such a session is not given to a dispatch for running in its folder when that dispatch's
    own sessions are known and are other ones (a coordinator working in the worker's worktree)."""
    by_session, by_worktree = {}, {}
    for ctx, d in dispatches.items():
        for s in d["sessions"]:
            by_session.setdefault(s, []).append(ctx)
        if d["worktree"]:
            by_worktree.setdefault(d["worktree"], []).append(ctx)
    folder_hits = {}

    def in_folder(cwd):
        n = norm_path(cwd)
        if n not in folder_hits:
            folder_hits[n] = [c for p in (_ancestors(n) if n else []) for c in by_worktree.get(p, ())]
        return folder_hits[n]

    def inside(ctx, ts):
        d = dispatches[ctx]
        if d["end"] is None:
            return d["start"] <= ts <= now
        return d["start"] <= ts < d["end"]

    def source(ctx, by_w):
        d = dispatches[ctx]
        return "public" if ctx in by_w and d["public"] and d["worktree_public"] else "experimental"

    out, undecided = {}, {}
    for key, msg in messages.items():
        ts = msg["ts"]
        known_s = [c for s in msg["sessions"] for c in by_session.get(s, ())]
        known_w = [c for cwd in msg["cwds"] for c in in_folder(cwd)]
        by_s = {c for c in known_s if inside(c, ts)}
        by_w = {c for c in known_w if inside(c, ts)}
        if not by_s and by_w and owned and msg["sessions"] & owned:
            # Drop folder matches whose dispatch has known sessions that are not this one:
            # another Orca session's work in a shared folder. Unknown sessions keep the folder rule.
            by_w = {c for c in by_w if not dispatches[c]["sessions"] or msg["sessions"] & dispatches[c]["sessions"]}
        if len(by_s) > 1 and len(by_s & by_w) == 1:
            by_s = by_s & by_w
        if len(by_s) == 1:
            ctx = next(iter(by_s))
            out[key] = (ctx, source(ctx, by_w))
        elif len(by_s) > 1:
            out[key], undecided[key] = (None, "ambiguous"), (by_s, by_w)
        elif len(by_w) == 1:
            ctx = next(iter(by_w))
            out[key] = (ctx, source(ctx, by_w))
        elif len(by_w) > 1:
            out[key], undecided[key] = (None, "ambiguous"), (by_w, by_w)
        else:
            out[key] = (None, "outside_window" if known_s or known_w else "not_a_dispatch")
    if undecided:
        # A session's other, unambiguous messages say which dispatch it works for.
        works_for = {}
        for key, (ctx, _how) in out.items():
            if ctx is not None:
                for sid in messages[key]["sessions"]:
                    works_for.setdefault(sid, set()).add(ctx)
        for key, (cands, by_w) in undecided.items():
            mine = set()
            for sid in messages[key]["sessions"]:
                mine |= works_for.get(sid, set())
            pick = cands & mine
            if len(pick) == 1:
                ctx = next(iter(pick))
                out[key] = (ctx, source(ctx, by_w))
    return out


def price_entry(prices, model, variant):
    """The price row for a model (a ``variants`` row for fast mode or a tier overrides it), or None."""
    models = (prices or {}).get("models") if isinstance(prices, dict) else None
    entry = models.get(model) if isinstance(models, dict) and isinstance(model, str) else None
    if not isinstance(entry, dict):
        return None
    if variant:
        # Fast mode or a non-standard tier needs its own row: guessing the base price would hide the gap.
        variants = entry.get("variants")
        if not isinstance(variants, dict) or not isinstance(variants.get(variant), dict):
            return None
        entry = {**entry, **variants[variant]}
    return entry


def message_cost(prices, model, variant, tokens):
    """API-price estimate for one message, or None when the model or a token type has no price."""
    entry = price_entry(prices, model, variant)
    if entry is None:
        return None
    per = prices.get("per_tokens", 1_000_000)
    if isinstance(per, bool) or not isinstance(per, (int, float)) or per <= 0:
        return None
    total = 0.0
    for name, n in zip(TOKEN_TYPES, tokens):
        if not n:
            continue
        rate = entry.get(name)
        if isinstance(rate, bool) or not isinstance(rate, (int, float)):
            return None
        total += n * rate / per
    return total


def _blank():
    return {"tokens": dict.fromkeys(TOKEN_TYPES, 0), "total_tokens": 0, "messages": 0, "cost": 0.0,
            "priced_tokens": 0, "unpriced_tokens": 0, "unpriced_messages": 0, "unpriced_models": [],
            "by_source": {"public": 0, "experimental": 0}}


def _add(agg, msg, cost, source=None):
    n = sum(msg["tokens"])
    for name, v in zip(TOKEN_TYPES, msg["tokens"]):
        agg["tokens"][name] += v
    agg["total_tokens"] += n
    agg["messages"] += 1
    if cost is None:
        agg["unpriced_tokens"] += n
        agg["unpriced_messages"] += 1
        name = (msg["model"] or "unknown") + (f" ({msg['variant']})" if msg.get("variant") else "")
        if name not in agg["unpriced_models"]:
            agg["unpriced_models"].append(name)
    else:
        agg["cost"] += cost
        agg["priced_tokens"] += n
    if source in agg["by_source"]:
        agg["by_source"][source] += n


def _finish(agg):
    agg["cost"] = round(agg["cost"], 6)
    agg["unpriced_models"].sort()
    return agg


def _pct(part, whole):
    return round(100.0 * part / whole, 1) if whole else None


def summarize(messages, assigned, dispatches, prices, start, end, days, gaps=()):
    total, attributed, unattributed = _blank(), _blank(), _blank()
    reasons = {"outside_window": 0, "not_a_dispatch": 0, "ambiguous": 0}
    bots, items, per_dispatch = {}, {}, {}
    for key, msg in messages.items():
        if not (start <= msg["ts"] <= end):
            continue
        cost = message_cost(prices, msg["model"], msg["variant"], msg["tokens"])
        ctx, how = assigned[key]
        _add(total, msg, cost)
        if ctx is None:
            _add(unattributed, msg, cost)
            reasons[how] += sum(msg["tokens"])
            continue
        d = dispatches[ctx]
        _add(attributed, msg, cost, how)
        if ctx not in per_dispatch:
            per_dispatch[ctx] = {**_blank(), "bot": d["bot"], "item": d["item"], "start": d["start"], "end": d["end"]}
        _add(per_dispatch[ctx], msg, cost, how)
        _add(bots.setdefault(d["bot"], _blank()), msg, cost, how)
        if d["item"]:
            if d["item"] not in items:
                items[d["item"]] = {**_blank(), "bot": d["bot"]}
            _add(items[d["item"]], msg, cost, how)
    for group in (bots, items, per_dispatch):
        for agg in group.values():
            _finish(agg)
    unattributed = {**_finish(unattributed), "reasons": reasons}
    att = attributed["total_tokens"]
    return {
        "days": days, "start": start, "end": end,
        # Why this period's coverage is structurally short (see build); empty when none is known.
        "gaps": list(gaps), "complete": not gaps,
        "total": _finish(total), "attributed": _finish(attributed), "unattributed": unattributed,
        "coverage": {"total_tokens": total["total_tokens"], "attributed_tokens": att,
                     "pct": _pct(att, total["total_tokens"]),
                     "public_pct": _pct(attributed["by_source"]["public"], total["total_tokens"]),
                     "experimental_added_pct": _pct(attributed["by_source"]["experimental"], total["total_tokens"])},
        "bots": bots, "items": items, "dispatches": per_dispatch,
    }


def prices_info(prices, now):
    if not isinstance(prices, dict) or not isinstance(prices.get("models"), dict):
        return {"configured": False, "as_of": None, "currency": None, "stale": False}
    as_of = prices.get("as_of")
    at = utc_text_ms(f"{as_of} 00:00:00") if isinstance(as_of, str) else None
    return {"configured": True, "as_of": as_of if isinstance(as_of, str) else None,
            "currency": prices.get("currency") if isinstance(prices.get("currency"), str) else None,
            "stale": at is None or now - at > PRICES_STALE_DAYS * DAY_MS}


# ---------------------------------------------------------------- entry points

def off(reason="off"):
    """The model when nothing is read (turned off in config, or demo mode)."""
    return {"status": reason}


def _periods(ucfg):
    days = ucfg.get("periods_days")
    good = sorted({int(d) for d in days if isinstance(d, (int, float)) and not isinstance(d, bool) and d >= 1}) \
        if isinstance(days, list) else []
    return good or [7, 30]


def _number(value, default, low=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return default
    return max(low, value)


def _enabled(cfg):
    """The kill switch fails closed: only ``"usage": {"enabled": true}`` reads anything.

    Returns (on, problem): ``problem`` names a setting that was not understood (read as off)."""
    ucfg = cfg.get("usage")
    if not isinstance(ucfg, dict):
        return False, "usage must be an object"
    value = ucfg.get("enabled")
    if value is True:
        return True, None
    if value is False:
        return False, None
    return False, "usage.enabled must be true or false"


GAP_OLD_DISPATCHES = "older_dispatches_not_listed"
GAP_NO_END = "internal_dispatch_without_end"
GAP_NOTES = {GAP_OLD_DISPATCHES: "the public Orca CLI lists closed tasks only for the last {days} days, "
                                 "so older dispatches (and their tokens) cannot be tied to a bot",
             GAP_NO_END: "some dispatches known only to Orca's internal tables have no closing time, "
                         "so work after their completion cannot be tied to them"}


def build(snap, cfg, now=None, run=None, keep=None):
    """The usage model for one snapshot. Never writes to Orca; reads logs and Orca read-only.

    ``keep``: a dict that receives the per-message attribution (``messages``, ``assigned``,
    ``dispatches``), which the spend model needs. It is never part of the returned model."""
    on, problem = _enabled(cfg)
    if not on:
        return dict(off(), setting_error=problem) if problem else off()
    ucfg = cfg["usage"]
    now = int(now or snap.get("now") or time.time() * 1000)
    periods = _periods(ucfg)
    horizon = now - max(periods) * DAY_MS
    cache_file = _cache_path(ucfg)
    cache = _load_cache(cache_file, cache_file or "memory")
    deadline = time.monotonic() + _number(ucfg.get("read_budget_seconds"), 10)
    messages, log_stats = read_logs(ucfg, now, horizon, cache, deadline)

    dispatches, no_window = public_dispatches(snap)
    if run is None:
        from .source import _runner
        run = _runner(orca_command(cfg))
    known_before = json.dumps(cache.get("workers"), sort_keys=True)
    live_states = set(cfg.get("live_dispatch_states") or ())
    cli = lookup_workers(dispatches, cache, run, int(_number(ucfg.get("cli_lookups_per_build"), 24)), horizon, now,
                         live_states)
    if json.dumps(cache.get("workers"), sort_keys=True) != known_before:
        cache["changed"] = True
    cli["no_window"] = no_window

    internal = {"kind": "experimental", "status": "off", "missing": [], "schema_changed": [], "dispatches_added": 0,
                "added_without_end": 0}
    owned, unreliable = frozenset(), []
    if ucfg.get("orca_internal") is True:
        tables, missing, absent = read_internal(orca_data_dir(ucfg.get("orca_data_dir")))
        added, owned, problems, unreliable = merge_internal(dispatches, tables, horizon, absent)
        internal.update(missing=missing, schema_changed=problems, dispatches_added=added,
                        added_without_end=len(unreliable))
        internal["status"] = ("unavailable" if not tables else "schema_changed" if problems
                              else "partial" if missing else "ok")
    cli["closed_without_end"] = close_windows(dispatches, live_states)
    if cache.pop("changed", False) or (cache_file and not os.path.exists(cache_file)):
        _save_cache(cache_file, cache)

    assigned = attribute(messages, dispatches, now, owned)
    if keep is not None:
        keep.update(messages=messages, assigned=assigned, dispatches=dispatches)
    prices = cfg.get("prices")
    # The task list the snapshot holds reaches back only so far (CLOSED_ITEM_DAYS, or further when
    # the collector paged older closed tasks); a longer period has dispatches nobody lists unless
    # the internal dispatch table was read.
    from .source import CLOSED_ITEM_DAYS
    listed_days = snap.get("closed_item_days") or CLOSED_ITEM_DAYS
    internal_dispatches = internal["status"] in ("ok", "partial") and "dispatch_contexts" in tables \
        and "bot_work" in tables if ucfg.get("orca_internal") is True else False

    def gaps(days):
        out = []
        if days > listed_days and not internal_dispatches:
            out.append({"code": GAP_OLD_DISPATCHES, "note": GAP_NOTES[GAP_OLD_DISPATCHES].format(days=listed_days),
                        "listed_since": now - listed_days * DAY_MS})
        no_end = sum(1 for start in unreliable if start >= now - days * DAY_MS)
        if internal_dispatches and no_end:
            out.append({"code": GAP_NO_END, "note": GAP_NOTES[GAP_NO_END], "dispatches": no_end})
        return out

    out = {
        "status": "ok",
        "estimate": True,
        "basis": "api_price_estimate",
        "now": now,
        "prices": prices_info(prices, now),
        "periods": {f"{d}d": summarize(messages, assigned, dispatches, prices, now - d * DAY_MS, now, d, gaps(d))
                    for d in periods},
        "sources": {"claude_logs": log_stats["claude"], "codex_logs": log_stats["codex"],
                    "orca_cli": cli, "orca_internal": internal},
        "internal_source": internal["status"],
    }
    out["reading_complete"] = not any(log_stats[k][f] for k in ("claude", "codex")
                                      for f in ("pending", "stale", "unreadable")) and not cli["pending_lookups"]
    # Complete only when everything was read and no period has a known structural gap.
    out["complete"] = out["reading_complete"] and all(p["complete"] for p in out["periods"].values())
    return out


def build_safe(snap, cfg, log=None, **kw):
    """``build``, but a failure gives ``{"status": "error"}`` with a warning instead of breaking the page."""
    log = log or (lambda msg: print(msg, file=sys.stderr))
    try:
        return build(snap, cfg, **kw)
    except Exception as exc:  # the page must render even if usage reading fails
        log(f"warning: token usage could not be read ({type(exc).__name__}); the page is unaffected")
        return {"status": "error", "error": type(exc).__name__}
