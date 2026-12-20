"""Helpers for the synthetic usage fixture in demo/usage/ (shared by the usage tests)."""
import json
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "demo", "usage")
CLAUDE_PROJECTS = os.path.join(FIXTURE, "claude", "projects")
CODEX_SESSIONS = os.path.join(FIXTURE, "codex", "sessions")
SENTINEL = "ZQX-SENTINEL-CONTENT"
# Fixed "now" for the fixture: 2031-03-05T00:00:00Z, the end of the fixture day.
NOW = 1_930_435_200_000


def load_json(*parts):
    with open(os.path.join(FIXTURE, *parts), encoding="utf-8") as fh:
        return json.load(fh)


def shapes():
    return load_json("shapes.json")


def jsonl_files(top):
    out = []
    for folder, _dirs, files in os.walk(top):
        out += [os.path.join(folder, f) for f in files if f.endswith(".jsonl")]
    return sorted(out)


def read_jsonl(path):
    """(rows, broken_line_count): rows that parse as JSON objects."""
    rows, broken = [], 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                broken += 1
                continue
            rows.append(row)
    return rows, broken


def get(obj, dotted):
    """(found, value) for a dotted path such as "message.usage.input_tokens"."""
    cur = obj
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def build_internal_dbs(folder, skip_db=(), skip_table=(), skip_column=()):
    """Write orca/internal.json as SQLite files into ``folder``.

    ``skip_db`` names databases to leave out, ``skip_table`` (db, table) pairs
    and ``skip_column`` (db, table, column) triples, to test degraded reading."""
    data = load_json("orca", "internal.json")
    for db, tables in data.items():
        if db.startswith("_") or db in skip_db:
            continue
        con = sqlite3.connect(os.path.join(folder, db))
        try:
            for table, spec in tables.items():
                if (db, table) in skip_table:
                    continue
                keep = [i for i, c in enumerate(spec["columns"]) if (db, table, c) not in skip_column]
                cols = [spec["columns"][i] for i in keep]
                con.execute(f"CREATE TABLE {table} ({', '.join(cols)})")
                for row in spec["rows"]:
                    vals = [json.dumps(row[i]) if isinstance(row[i], (dict, list)) else row[i] for i in keep]
                    con.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(vals))})", vals)
            con.commit()
        finally:
            con.close()
    return folder
