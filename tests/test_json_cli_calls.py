"""``monitor.py --json`` keeps its cost: the plugin's inbox call makes the same Orca CLI calls as
before spend came to ``--json`` (design manager-view §6 M-4). Spend is opt-in (``--json --spend``).

A fake ``orca`` answers every ``subprocess.run`` on a cold cache (no event cache, no usage cache,
no logs). The home folders point at a temp folder, so nothing real is read.
"""
import copy
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import monitor
from botmonitor import usage
from botmonitor.config import DEFAULTS

H = 3600 * 1000
D = 24 * H


class FakeStdout(io.StringIO):
    def __init__(self):
        super().__init__()
        self.buffer = io.BytesIO()


def _item(uid, n, status, age_h, now, links=()):
    return {"uid": uid, "number": n, "title": f"Task {n}", "status": status, "createdAt": now - int((age_h + 2) * H),
            "lastActivityAt": now - int(age_h * H), "lastEventId": f"ev-{uid}", "links": list(links)}


class FakeOrca:
    """``orca ... --json`` for two made-up bots; anything else (git) fails like a missing tool."""

    def __init__(self, now):
        self.now, self.calls = now, []
        n = now
        self.items = {
            "Atlas": [_item("a1", 1, "in_progress", 2, n, links=[{"kind": "dispatch", "ref": "ctx_a1", "state": "working",
                                                                  "startedAt": n - 3 * H, "title": "worker"}]), _item("a2", 2, "needs_you", 30, n),
                      _item("a3", 3, "done", 3 * 24, n), _item("a4", 4, "canceled", 20 * 24, n),
                      _item("a5", 5, "done", 25 * 24, n)],
            "Vega": [_item("v1", 11, "planned", 5, n), _item("v2", 12, "done", 18 * 24, n),
                     _item("v3", 13, "canceled", 27 * 24, n)],
        }

    def __call__(self, cmd, *a, **kw):
        args = list(cmd)
        if args[0] != "orca":
            self.calls.append(tuple(args[:2]))
            raise OSError("not available in the test")
        self.calls.append(tuple(args[1:]))
        return subprocess.CompletedProcess(args, 0, json.dumps(self.answer(args[1:-1])), "")

    def answer(self, args):
        if args[:2] == ["bot", "list"]:
            return {"bots": [{"id": "b-atlas", "name": "Atlas"}, {"id": "b-vega", "name": "Vega"}]}
        if args[:3] == ["bot", "item", "list"]:
            rows = self.items[args[args.index("--bot") + 1]]
            if "--all" not in args:
                rows = [r for r in rows if r["status"] not in ("done", "canceled")]
            return {"items": sorted(rows, key=lambda r: -r["lastActivityAt"]), "nextCursor": None}
        if args[:3] == ["bot", "item", "show"]:
            found = [i for rows in self.items.values() for i in rows if str(i["number"]) == args[3]]
            item = found[0] if found else {}
            return {"item": item, "events": [{"id": item.get("lastEventId"), "kind": "status", "at": item.get("lastActivityAt"),
                                              "actor": {"kind": "bot"}, "data": {"to": item.get("status")}}]}
        if args[:2] == ["automations", "list"]:
            return {"automations": []}
        if args[:2] == ["automations", "runs"]:
            return {"runs": [], "nextCursor": None}
        if args[:2] == ["orchestration", "worker-list"]:
            return {"workers": [], "nextCursor": None}
        return {}


# What ``python monitor.py --json`` called on main (cfebc3d), cold cache, for FakeOrca's world.
MAIN_JSON_CALLS = [
    ("bot", "list", "--json"),
    ("bot", "item", "list", "--bot", "Atlas", "--limit", "100", "--json"),
    ("bot", "item", "list", "--bot", "Atlas", "--all", "--limit", "100", "--json"),
    ("bot", "item", "list", "--bot", "Vega", "--limit", "100", "--json"),
    ("bot", "item", "list", "--bot", "Vega", "--all", "--limit", "100", "--json"),
    ("bot", "item", "show", "1", "--json"),
    ("bot", "item", "show", "11", "--json"),
    ("automations", "list", "--json"),
    ("automations", "runs", "--limit", "100", "--json"),
    ("orchestration", "worker-list", "--full", "--limit", "100", "--json"),
    ("orchestration", "worker-show", "--dispatch", "ctx_a1", "--full", "--json"),
]


class JsonCliCalls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        env = {k: self.tmp for k in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME", "LOCALAPPDATA")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "ORCA_CLI_COMMAND"):
            os.environ.pop(var, None)
        usage.clear_memory()
        self.addCleanup(usage.clear_memory)
        c = copy.deepcopy(DEFAULTS)
        c["orca_command"] = "orca"   # not the ORCA_CLI_COMMAND of the machine running the tests
        c["event_cache"] = os.path.join(self.tmp, "cache", "events.json")
        c["usage"].update(claude_dirs=[os.path.join(self.tmp, "claude")], codex_dirs=[os.path.join(self.tmp, "codex")],
                          cache=os.path.join(self.tmp, "cache", "usage.json"), orca_data_dir=os.path.join(self.tmp, "orca"))
        self.config = os.path.join(self.tmp, "config.json")
        with open(self.config, "w", encoding="utf-8") as fh:
            json.dump(c, fh)

    def run_json(self, *extra):
        now = 1_773_150_000_000
        fake = FakeOrca(now)
        out = FakeStdout()
        with mock.patch("subprocess.run", fake), mock.patch("time.time", return_value=now / 1000), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            code = monitor.main(["--json", "--config", self.config, *extra])
        return code, json.loads(out.buffer.getvalue().decode("utf-8")), fake.calls

    def test_plain_json_makes_the_same_calls_as_main(self):
        code, data, calls = self.run_json()
        self.assertEqual(code, 0, data)
        self.assertEqual([c for c in calls if c[0] != "git"], MAIN_JSON_CALLS)
        self.assertNotIn("spend", data)

    def test_plain_json_runs_only_read_commands(self):
        """The inbox buttons only copy commands; the monitor itself never writes to Orca (item 679)."""
        code, data, calls = self.run_json()
        self.assertEqual(code, 0, data)
        reads = {("bot", "list"), ("bot", "item", "list"), ("bot", "item", "show"), ("automations", "list"),
                 ("automations", "runs"), ("orchestration", "worker-list"), ("orchestration", "worker-show")}
        orca = [c for c in calls if c[0] != "git"]
        self.assertEqual(len(orca), len(MAIN_JSON_CALLS))  # the buttons added no call
        for call in orca:
            self.assertTrue(any(call[:len(r)] == r for r in reads), call)
        self.assertFalse([c for c in calls if {"send", "comment", "set", "done", "cancel", "link", "reassign", "add"} & set(c[:3])])

    def test_spend_is_opt_in_and_reads_what_only_spend_needs(self):
        code, data, calls = self.run_json("--spend")
        self.assertEqual(code, 0, data)
        self.assertIn("spend", data)
        self.assertEqual(data["spend"]["schema"], 1)
        orca = [c for c in calls if c[0] != "git"]
        # One read, not an inbox read plus a statement read: `bot list` once.
        self.assertEqual(orca.count(("bot", "list", "--json")), 1)
        # The 30-day look back reads the events of closed tasks the inbox never asks for.
        extra = [c for c in orca if c not in MAIN_JSON_CALLS]
        self.assertTrue(extra, orca)
        self.assertTrue(all(c[:3] == ("bot", "item", "show") for c in extra), extra)
