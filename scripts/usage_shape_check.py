#!/usr/bin/env python3
"""Check this machine's usage sources against demo/usage/shapes.json (read-only).

    python3 scripts/usage_shape_check.py                  # newest 50 Claude and Codex logs
    python3 scripts/usage_shape_check.py --files 200      # look at more logs
    python3 scripts/usage_shape_check.py --orca-cli       # also the public Orca CLI output
    python3 scripts/usage_shape_check.py --orca-internal  # also Orca's internal databases (opened read-only)

Prints only field names and counts: never a value, a path, an id or any
message text. Exit 1 when a required field is missing somewhere (the reader's
assumptions have drifted), else 0.
"""
import argparse
import collections
import glob
import json
import os
import re
import sqlite3
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHAPES = os.path.join(ROOT, "demo", "usage", "shapes.json")


def get(obj, dotted):
    cur = obj
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def orca_data_dir():
    if sys.platform == "win32":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "orca")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/orca")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "orca")


def claude_dirs():
    dirs = [os.path.expanduser("~/.claude/projects")]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        dirs.append(os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects"))
    dirs += glob.glob(os.path.join(orca_data_dir(), "claude-profiles", "*", "home", "projects"))
    return dirs


def codex_dirs():
    dirs = [os.path.expanduser("~/.codex/sessions")]
    if os.environ.get("CODEX_HOME"):
        dirs.append(os.path.join(os.environ["CODEX_HOME"], "sessions"))
    # Orca runs Codex workers with their own home.
    dirs += glob.glob(os.path.join(orca_data_dir(), "codex-runtime-home", "*", "sessions"))
    return dirs


def newest_jsonl(dirs, limit):
    seen, files = set(), []
    for top in dirs:
        for folder, _d, names in os.walk(top):
            for name in names:
                if name.endswith(".jsonl"):
                    path = os.path.join(folder, name)
                    real = os.path.realpath(path)
                    if real not in seen:
                        seen.add(real)
                        files.append(path)
    files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return files[:limit]


def rows(path):
    with open(path, "rb") as fh:
        for line in fh:
            try:
                yield json.loads(line)
            except ValueError:
                yield None


class Report:
    def __init__(self):
        self.drift = 0

    def section(self, name, counts, missing_required, missing_optional=None):
        print(f"[{name}] " + ", ".join(f"{k}={v}" for k, v in counts.items()))
        for field, n in sorted(missing_required.items()):
            print(f"  DRIFT required field missing: {field} ({n} rows)")
            self.drift += 1
        for field, n in sorted((missing_optional or {}).items()):
            print(f"  note: optional field missing: {field} ({n} rows)")


def check_claude(spec, files, report):
    counts = collections.Counter(files=len(files))
    miss, miss_opt = collections.Counter(), collections.Counter()
    ts = re.compile(spec["timestamp"])
    keys = collections.Counter()
    for path in files:
        if os.path.basename(os.path.dirname(path)) == "subagents":
            counts["subagent_files"] += 1
            parent = os.path.basename(os.path.dirname(os.path.dirname(path)))
        else:
            parent = None
        for row in rows(path):
            if row is None:
                counts["broken_lines"] += 1
                continue
            if row.get("type") != "assistant":
                continue
            counts["assistant_rows"] += 1
            for field in spec["required"]:
                if not get(row, field)[0]:
                    miss[field] += 1
            for field in spec["optional"]:
                if not get(row, field)[0]:
                    miss_opt[field] += 1
            if not ts.match(str(row.get("timestamp"))):
                miss["timestamp (format)"] += 1
            keys[(get(row, "message.id")[1], row.get("requestId"))] += 1
            if parent is not None:
                counts["subagent_rows"] += 1
                if row.get("sessionId") != parent:
                    miss["subagent sessionId == parent folder"] += 1
    counts["distinct_messages"] = len(keys)
    counts["rows_per_message_max"] = max(keys.values(), default=0)
    report.section("claude", counts, miss, miss_opt)


def check_codex(spec, files, report):
    counts = collections.Counter(files=len(files))
    miss = collections.Counter()
    for path in files:
        prev = None
        for row in rows(path):
            if row is None:
                counts["broken_lines"] += 1
                continue
            kind = row.get("type")
            if kind == "event_msg":
                kind = (row.get("payload") or {}).get("type")
            if kind not in ("session_meta", "turn_context", "token_count"):
                continue
            counts[kind] += 1
            for field in spec[kind]["required"]:
                if not get(row, field)[0]:
                    miss[f"{kind}: {field}"] += 1
            if kind == "token_count":
                info = (row.get("payload") or {}).get("info") or {}
                total, last = info.get("total_token_usage"), info.get("last_token_usage")
                if not isinstance(total, dict) or not isinstance(last, dict):
                    continue
                if prev is not None and total == prev:
                    counts["token_count_repeats"] += 1
                elif prev is not None and {k: total.get(k, 0) - prev.get(k, 0) for k in last} != last:
                    miss["token_count: total change == last_token_usage"] += 1
                prev = total
    report.section("codex", counts, miss)


def check_orca_cli(spec, report, command):
    def run(*args):
        out = subprocess.run([command, *args, "--json"], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=120).stdout
        data = json.loads(out)
        return data.get("result", data) if isinstance(data, dict) else data

    counts, miss = collections.Counter(), collections.Counter()
    for bot in (run("bot", "list").get("bots") or [])[:3]:
        for item in run("bot", "item", "list", "--bot", bot.get("name"), "--all", "--limit", "50").get("items") or []:
            for link in item.get("links") or []:
                if link.get("kind") != "dispatch":
                    continue
                counts["dispatch_links"] += 1
                for field in spec["dispatch_link"]["required"]:
                    if field not in link:
                        miss[f"dispatch link: {field}"] += 1
                if link.get("startedAt") is None and link.get("state") == "missing":
                    counts["dispatch_links_missing_state"] += 1
                elif not isinstance(link.get("startedAt"), int):
                    miss["dispatch link: startedAt is epoch ms (or null when state is missing)"] += 1
    wt = re.compile(spec["worktree_id"])
    for row in run("orchestration", "worker-list", "--full", "--limit", "20").get("workers") or []:
        counts["worker_rows"] += 1
        found, value = get(row, "resource.worktreeId")
        if found and value and not wt.match(value):
            miss["worker row: worktreeId shape"] += 1
        counts["worker_rows_with_worktree"] += bool(found and value)
    report.section("orca cli", counts, miss)


def check_orca_internal(spec, report, folder):
    counts, miss = collections.Counter(), collections.Counter()
    for db, tables in spec.items():
        if not db.endswith((".db", ".sqlite")):
            continue
        path = os.path.join(folder, db)
        if not os.path.exists(path):
            miss[f"{db} (file)"] += 1
            continue
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            for table, cols in tables.items():
                have = {r[1] for r in con.execute(f"pragma table_info({table})")}
                if not have:
                    miss[f"{db} {table} (table)"] += 1
                    continue
                counts[f"{table}_rows"] = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for col in cols:
                    if col not in have:
                        miss[f"{db} {table}.{col}"] += 1
            if db == "orchestration.db":
                text = re.compile(spec["time_text"])
                for (value,) in con.execute("SELECT dispatched_at FROM dispatch_contexts LIMIT 200"):
                    if value is not None and not text.match(value):
                        miss["dispatch_contexts.dispatched_at format"] += 1
            if db == "agent-session-domain.db":
                rec = spec["record_json"]
                for (raw,) in con.execute("SELECT record_json FROM agent_session_records LIMIT 200"):
                    try:
                        chain = json.loads(raw).get(rec["chain"]) or []
                    except (ValueError, AttributeError):
                        miss["record_json (not JSON)"] += 1
                        continue
                    for link in chain:
                        if all(get(link, f)[0] for f in rec["claude_handle"]):
                            counts["claude_handles"] += 1
                        elif all(get(link, f)[0] for f in rec["native_handle"]):
                            counts["native_handles"] += 1
                        else:
                            counts["other_handles"] += 1
        finally:
            con.close()
    report.section("orca internal", counts, miss)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--files", type=int, default=50, help="newest logs to read per agent (default 50)")
    ap.add_argument("--orca-cli", action="store_true", help="also check the public Orca CLI output")
    ap.add_argument("--orca-internal", action="store_true", help="also check Orca's internal databases (read-only)")
    ap.add_argument("--orca-command", default=os.environ.get("ORCA_CLI_COMMAND") or "orca")
    args = ap.parse_args(argv)
    with open(SHAPES, encoding="utf-8") as fh:
        spec = json.load(fh)
    report = Report()
    check_claude(spec["claude"], newest_jsonl(claude_dirs(), args.files), report)
    check_codex(spec["codex"], newest_jsonl(codex_dirs(), args.files), report)
    if args.orca_cli:
        check_orca_cli(spec["orca_public"], report, args.orca_command)
    if args.orca_internal:
        check_orca_internal(spec["orca_internal"], report, orca_data_dir())
    print("shape check: " + ("DRIFT in %d field(s)" % report.drift if report.drift else "all required fields present"))
    return 1 if report.drift else 0


if __name__ == "__main__":
    sys.exit(main())
