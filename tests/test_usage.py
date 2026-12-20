"""Token usage reading, dedupe, attribution, cost and coverage (design §2.3, §3.1, §6 M-1).

Everything runs on a copy of the synthetic fixture in demo/usage/ inside a
temporary folder, with HOME / USERPROFILE / APPDATA pointing there too, so no
test reads a real log, database or the Orca CLI.
"""
import builtins
import contextlib
import copy
import io
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import monitor
from botmonitor import config as config_mod
from botmonitor import serve as serve_mod
from botmonitor import usage
from botmonitor.config import DEFAULTS
from tests.usage_fixture import FIXTURE, NOW, SENTINEL, build_internal_dbs, load_json, shapes

DAY = 24 * 3600 * 1000
PRICES = {
    "as_of": "2031-01-15", "currency": "USD", "per_tokens": 1_000_000,
    "models": {
        "fx-model-large": {"input": 1.0, "output": 10.0, "cache_read": 0.1, "cache_write_5m": 1.25, "cache_write_1h": 2.0,
                           "variants": {"fast": {"input": 6.0, "output": 60.0}}},
        "fx-model-small": {"input": 0.2, "output": 2.0, "cache_read": 0.02, "cache_write_5m": 0.25, "cache_write_1h": 0.4},
        "fx-codex-model": {"input": 0.5, "output": 4.0, "cache_read": 0.05, "cache_write_5m": 0.5},
    },
}
# Expected numbers, worked out by hand from demo/usage/README.md.
TOTAL = 23998
PER_DISPATCH = {"ctx_fxa1": 4299, "ctx_fxb1": 3300, "ctx_fxb2": 3300, "ctx_fxb3": 10010, "ctx_fxc1": 1660, "ctx_fxc2": 340}
PER_BOT = {"b-fx1": 4299, "b-fx2": 16610, "b-fx3": 2000}
PER_ITEM = {"fx-item-1": 4299, "fx-item-2": 3300, "fx-item-3": 13310, "fx-item-4": 2000}
OUTSIDE = 22 + 550 + 440 + 77      # msg_fxa04, msg_fxb04, msg_fxe01 (no public dispatch), msg_fxn01
EPSILON = 440                      # msg_fxe01: only the internal tables know its dispatch
COST = (1574 * 1 + 15890 * 10 + 3000 * 0.1 + 500 * 1.25      # fx-model-large, standard
        + 10 * 6 + 100 * 60                                  # fx-model-large, fast
        + 43 * 0.2 + 430 * 2 + 300 * 0.02 + 100 * 0.4         # fx-model-small
        + 550 * 0.5 + 200 * 4 + 1250 * 0.05) / 1e6           # fx-codex-model
UNKNOWN = 51                       # msg_fxa03, fx-model-mystery


class FakeOrca:
    """The public CLI calls the reader makes, answered from orca/public.json."""

    def __init__(self, public, fail=False):
        self.public, self.fail, self.calls = public, fail, []

    def __call__(self, *args):
        self.calls.append(args)
        if self.fail:
            raise subprocess.SubprocessError("orca is not available")
        if args[:2] == ("orchestration", "worker-list"):
            return copy.deepcopy(self.public["worker_list"])
        if args[:2] == ("orchestration", "worker-show"):
            return copy.deepcopy(self.public["worker_show"].get(args[3]) or {"error": "not found"})
        raise AssertionError(f"unexpected call {args}")


class UsageCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        env = {k: self.tmp for k in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        for env_var in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
            os.environ.pop(env_var, None)
        usage.clear_memory()
        self.addCleanup(usage.clear_memory)
        self.claude = os.path.join(self.tmp, "logs", "claude")
        self.codex = os.path.join(self.tmp, "logs", "codex")
        shutil.copytree(os.path.join(FIXTURE, "claude", "projects"), self.claude)
        shutil.copytree(os.path.join(FIXTURE, "codex", "sessions"), self.codex)
        self.touch_all(NOW)
        self.orca = os.path.join(self.tmp, "orca-data")
        os.makedirs(self.orca)
        self.public = load_json("orca", "public.json")
        self.snap = copy.deepcopy(self.public)

    def touch_all(self, ms):
        for top in (self.claude, self.codex):
            for folder, _d, names in os.walk(top):
                for name in names:
                    os.utime(os.path.join(folder, name), (ms / 1000, ms / 1000))

    def cfg(self, internal=False, prices=PRICES, **extra):
        c = copy.deepcopy(DEFAULTS)
        c["usage"].update(claude_dirs=[self.claude], codex_dirs=[self.codex], orca_internal=internal,
                          orca_data_dir=self.orca, cache=os.path.join(self.tmp, "cache", "usage.json"), **extra)
        c["prices"] = copy.deepcopy(prices)
        return c

    def build(self, cfg=None, now=NOW, run=None, snap=None):
        return usage.build(snap or self.snap, cfg or self.cfg(), now=now, run=run or FakeOrca(self.public))

    def week(self, model):
        return model["periods"]["7d"]


class AttributionTests(UsageCase):
    def test_totals_per_dispatch_item_and_bot(self):
        m = self.build()
        self.assertEqual(m["status"], "ok")
        w = self.week(m)
        self.assertEqual(w["total"]["total_tokens"], TOTAL)
        self.assertEqual({k: v["total_tokens"] for k, v in w["dispatches"].items()}, PER_DISPATCH)
        self.assertEqual({k: v["total_tokens"] for k, v in w["bots"].items()}, PER_BOT)
        self.assertEqual({k: v["total_tokens"] for k, v in w["items"].items()}, PER_ITEM)
        self.assertEqual(w["attributed"]["total_tokens"], sum(PER_BOT.values()))
        self.assertEqual(w["items"]["fx-item-3"]["bot"], "b-fx2")
        self.assertEqual(w["dispatches"]["ctx_fxb3"]["item"], "fx-item-3")
        self.assertEqual(w["dispatches"]["ctx_fxa1"]["by_source"], {"public": 4299, "experimental": 0})

    def test_duplicate_rows_count_once(self):
        m = self.build()
        a1 = self.week(m)["dispatches"]["ctx_fxa1"]
        # msg_fxa01 is 3 rows, msg_fxa02 is 2 rows plus a copy in the subagent file.
        self.assertEqual(a1["messages"], 4)
        self.assertEqual(a1["tokens"], {"input": 19, "output": 380, "cache_read": 3300, "cache_write_5m": 500,
                                        "cache_write_1h": 100})
        # The same log copied under another project folder adds nothing.
        dup = os.path.join(self.claude, "-srv-fx-copy")
        os.makedirs(dup)
        shutil.copy(os.path.join(self.claude, "-srv-fx-wt-beta", "sa000002-0000-4000-8000-000000000002.jsonl"), dup)
        self.touch_all(NOW)
        usage.clear_memory()
        self.assertEqual(self.week(self.build())["total"]["total_tokens"], TOTAL)

    def test_reading_again_from_the_cache_does_not_double(self):
        first = self.build()
        second = self.build()
        usage.clear_memory()  # a new process: the cache comes from disk
        third = self.build()
        for m in (second, third):
            self.assertEqual(m["periods"], first["periods"])
        self.assertEqual(second["sources"]["claude_logs"]["read"], 0)
        self.assertEqual(third["sources"]["claude_logs"]["cached"], 6)

    def test_message_outside_every_window_is_unattributed(self):
        w = self.week(self.build())
        self.assertEqual(w["unattributed"]["total_tokens"], OUTSIDE)
        # msg_fxa04 and msg_fxb04 are in a dispatch's folder but outside its window; msg_fxe01
        # and msg_fxn01 are in folders no public dispatch knows.
        self.assertEqual(w["unattributed"]["reasons"], {"outside_window": 22 + 550, "not_a_dispatch": EPSILON + 77,
                                                        "ambiguous": 0})
        self.assertEqual(w["attributed"]["total_tokens"] + OUTSIDE, TOTAL)
        self.assertEqual(sum(b["total_tokens"] for b in w["bots"].values()), TOTAL - OUTSIDE, "never spread over bots")

    def test_reused_session_is_split_by_windows(self):
        w = self.week(self.build())
        d = w["dispatches"]
        # One Claude session serves three dispatches; /clear starts a second session file in the third.
        self.assertEqual((d["ctx_fxb1"]["total_tokens"], d["ctx_fxb2"]["total_tokens"], d["ctx_fxb3"]["total_tokens"]),
                         (1100 + 2200, 3300, 4400 + 5500 + 110))
        self.assertEqual(d["ctx_fxb3"]["messages"], 3)

    def test_overlapping_windows_are_ambiguous_not_guessed(self):
        snap = copy.deepcopy(self.snap)
        snap["items"]["b-fx3"][0]["links"].append(
            {"kind": "dispatch", "ref": "ctx_fxz1", "state": "completed", "startedAt": 1930384800000, "settledAt": 1930388400000})
        public = copy.deepcopy(self.public)
        public["worker_show"]["ctx_fxz1"] = {"worker": {"worktreeId": "fxrepo01-0000-4000-8000-000000000001::/srv/fx/wt-alpha"}}
        w = self.week(self.build(snap=snap, run=FakeOrca(public)))
        self.assertEqual(w["unattributed"]["reasons"]["ambiguous"], PER_DISPATCH["ctx_fxa1"])
        self.assertNotIn("b-fx1", w["bots"])
        self.assertNotIn("ctx_fxz1", w["dispatches"])

    def test_dispatch_without_a_window_is_counted_not_used(self):
        m = self.build()
        self.assertEqual(m["sources"]["orca_cli"]["no_window"], 1)
        self.assertNotIn("ctx_fxm1", self.week(m)["dispatches"])

    def test_periods(self):
        m = self.build(now=NOW + 8 * DAY)
        self.assertEqual(m["periods"]["7d"]["total"]["total_tokens"], 0)
        self.assertIsNone(m["periods"]["7d"]["coverage"]["pct"])
        self.assertEqual(m["periods"]["30d"]["total"]["total_tokens"], TOTAL)
        self.assertEqual(m["periods"]["30d"]["start"], NOW + 8 * DAY - 30 * DAY)

    def test_codex_repeats_and_fork_copies_count_once(self):
        w = self.week(self.build())
        self.assertEqual(w["dispatches"]["ctx_fxc1"]["messages"], 2)
        self.assertEqual(w["dispatches"]["ctx_fxc2"]["messages"], 2)
        self.assertEqual(w["bots"]["b-fx3"]["tokens"], {"input": 550, "output": 200, "cache_read": 1250,
                                                        "cache_write_5m": 0, "cache_write_1h": 0})

    def test_broken_lines_are_skipped_and_counted(self):
        m = self.build()
        self.assertEqual(m["sources"]["claude_logs"]["broken_lines"], 1)
        self.assertEqual(m["sources"]["codex_logs"]["broken_lines"], 0)


class CostTests(UsageCase):
    def test_cost_is_an_api_price_estimate(self):
        m = self.build()
        self.assertTrue(m["estimate"])
        self.assertEqual(m["basis"], "api_price_estimate")
        self.assertEqual(m["prices"], {"configured": True, "as_of": "2031-01-15", "currency": "USD", "stale": False})
        self.assertAlmostEqual(self.week(m)["total"]["cost"], round(COST, 6), places=6)

    def test_unknown_model_is_unpriced_not_zero(self):
        w = self.week(self.build())
        a1 = w["dispatches"]["ctx_fxa1"]
        self.assertEqual(a1["unpriced_tokens"], UNKNOWN)
        self.assertEqual(a1["unpriced_models"], ["fx-model-mystery"])
        self.assertEqual(a1["priced_tokens"] + a1["unpriced_tokens"], a1["total_tokens"])
        self.assertEqual(w["total"]["unpriced_models"], ["fx-model-mystery"])
        self.assertEqual(w["total"]["priced_tokens"], TOTAL - UNKNOWN)

    def test_missing_price_for_a_used_token_type_is_unpriced(self):
        prices = copy.deepcopy(PRICES)
        del prices["models"]["fx-model-small"]["cache_write_1h"]
        w = self.week(self.build(self.cfg(prices=prices)))
        self.assertIn("fx-model-small", w["total"]["unpriced_models"])  # msg_fxa05 has 1h cache writes
        self.assertEqual(w["total"]["unpriced_tokens"], UNKNOWN + 433)

    def test_no_price_table_means_tokens_only(self):
        m = self.build(self.cfg(prices=None))
        w = self.week(m)
        self.assertFalse(m["prices"]["configured"])
        self.assertEqual(w["total"]["cost"], 0.0)
        self.assertEqual(w["total"]["unpriced_tokens"], TOTAL)

    def test_old_price_table_is_flagged(self):
        prices = dict(PRICES, as_of="2030-06-01")
        self.assertTrue(self.build(self.cfg(prices=prices))["prices"]["stale"])

    def test_fast_mode_uses_the_variant_price(self):
        self.assertEqual(usage.message_cost(PRICES, "fx-model-large", "fast", [10, 100, 0, 0, 0]), 6060 / 1e6)
        self.assertEqual(usage.message_cost(PRICES, "fx-model-large", None, [10, 100, 0, 0, 0]), 1010 / 1e6)
        self.assertIsNone(usage.message_cost(dict(PRICES, per_tokens=0), "fx-model-large", None, [1, 0, 0, 0, 0]))


class InternalSourceTests(UsageCase):
    def test_internal_tables_add_coverage_marked_experimental(self):
        build_internal_dbs(self.orca)
        m = self.build(self.cfg(internal=True))
        w = self.week(m)
        self.assertEqual(m["internal_source"], "ok")
        self.assertEqual(m["sources"]["orca_internal"]["missing"], [])
        self.assertEqual(m["sources"]["orca_internal"]["dispatches_added"], 1)
        self.assertEqual(w["unattributed"]["total_tokens"], OUTSIDE - EPSILON)
        e1 = w["dispatches"]["ctx_fxe1"]
        self.assertEqual((e1["bot"], e1["item"], e1["total_tokens"]), ("b-fx1", "fx-item-0", EPSILON))
        self.assertEqual(e1["by_source"], {"public": 0, "experimental": EPSILON})
        cov = w["coverage"]
        self.assertEqual(cov["pct"], round(100 * (TOTAL - OUTSIDE + EPSILON) / TOTAL, 1))
        self.assertEqual(cov["public_pct"], round(100 * (TOTAL - OUTSIDE) / TOTAL, 1))
        self.assertEqual(cov["experimental_added_pct"], round(100 * EPSILON / TOTAL, 1))

    def test_shared_folder_session_of_another_orca_session_is_not_counted(self):
        # A coordinator's session works in the worker's worktree during the worker's window.
        os.makedirs(os.path.join(self.claude, "-srv-fx-coord"))
        row = {"type": "assistant", "timestamp": "2031-03-04T12:15:00.000Z", "sessionId": "sc000009-0000-4000-8000-000000000009",
               "cwd": "/srv/fx/wt-beta", "requestId": "req_fxk01",
               "message": {"id": "msg_fxk01", "model": "fx-model-large", "content": [SENTINEL],
                           "usage": {"input_tokens": 9, "output_tokens": 90, "cache_read_input_tokens": 0,
                                     "cache_creation_input_tokens": 0}}}
        with open(os.path.join(self.claude, "-srv-fx-coord", "sc000009-0000-4000-8000-000000000009.jsonl"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row) + "\n")
        self.touch_all(NOW)
        # Public only: the folder and the time match, so it counts for ctx_fxb1 (a known limit).
        self.assertEqual(self.week(self.build())["dispatches"]["ctx_fxb1"]["total_tokens"], 3300 + 99)
        build_internal_dbs(self.orca)
        con = sqlite3.connect(os.path.join(self.orca, "agent-session-domain.db"))
        con.execute("INSERT INTO agent_session_records VALUES (?, ?)", ("oa000009-0000-4000-8000-000000000009", json.dumps(
            {"providerHandleChain": [{"handle": {"provider": "claude", "sessionId": "sc000009-0000-4000-8000-000000000009"}}]})))
        con.commit()
        con.close()
        usage.clear_memory()
        w = self.week(self.build(self.cfg(internal=True)))
        self.assertEqual(w["dispatches"]["ctx_fxb1"]["total_tokens"], 3300)
        self.assertEqual(w["unattributed"]["reasons"]["outside_window"], 22 + 550 + 99)

    def test_off_by_default(self):
        build_internal_dbs(self.orca)
        with mock.patch.object(usage.sqlite3, "connect", side_effect=AssertionError("opened a database")):
            m = self.build()
        self.assertEqual(m["internal_source"], "off")
        self.assertEqual(self.week(m)["coverage"]["pct"], round(100 * (TOTAL - OUTSIDE) / TOTAL, 1))

    def check_degraded(self, expect_status, expect_unattributed, expect_missing, **skip):
        build_internal_dbs(self.orca, **skip)
        m = self.build(self.cfg(internal=True))
        w = self.week(m)
        self.assertEqual(m["status"], "ok")
        self.assertEqual(m["internal_source"], expect_status)
        self.assertEqual(w["total"]["total_tokens"], TOTAL)
        self.assertEqual(w["unattributed"]["total_tokens"], expect_unattributed)
        for name in expect_missing:
            self.assertIn(name, m["sources"]["orca_internal"]["missing"])
        # Public numbers never change because of the internal source.
        for ctx, n in PER_DISPATCH.items():
            self.assertEqual(w["dispatches"][ctx]["total_tokens"], n)
        return m

    def test_missing_databases(self):
        m = self.check_degraded("unavailable", OUTSIDE, ["orchestration.db", "bot-work.sqlite", "bot-items.sqlite",
                                                         "agent-session-domain.db"],
                                skip_db=("orchestration.db", "bot-work.sqlite", "bot-items.sqlite", "agent-session-domain.db"))
        self.assertEqual(m["sources"]["orca_internal"]["dispatches_added"], 0)

    def test_missing_table(self):
        # Without the session table the worktree still places msg_fxe01.
        self.check_degraded("partial", OUTSIDE - EPSILON, ["agent-session-domain.db:agent_session_records"],
                            skip_table={("agent-session-domain.db", "agent_session_records")})
        usage.clear_memory()
        shutil.rmtree(self.orca)
        os.makedirs(self.orca)
        # Without bot_work the older dispatch has no bot, so it is not used.
        self.check_degraded("partial", OUTSIDE, ["bot-work.sqlite:bot_work"], skip_table={("bot-work.sqlite", "bot_work")})

    def test_missing_column(self):
        self.check_degraded("partial", OUTSIDE, ["orchestration.db:dispatch_contexts.completed_at"],
                            skip_column={("orchestration.db", "dispatch_contexts", "completed_at")})

    def test_unreadable_database(self):
        build_internal_dbs(self.orca)
        with open(os.path.join(self.orca, "orchestration.db"), "wb") as fh:
            fh.write(b"not a database" * 100)
        m = self.build(self.cfg(internal=True))
        self.assertEqual(m["internal_source"], "partial")
        self.assertEqual(self.week(m)["total"]["total_tokens"], TOTAL)

    def test_bad_record_json_is_skipped(self):
        build_internal_dbs(self.orca)
        con = sqlite3.connect(os.path.join(self.orca, "agent-session-domain.db"))
        con.execute("UPDATE agent_session_records SET record_json = '{not json'")
        con.commit()
        con.close()
        m = self.build(self.cfg(internal=True))
        self.assertEqual(self.week(m)["unattributed"]["total_tokens"], OUTSIDE - EPSILON)

    def test_databases_are_opened_read_only(self):
        build_internal_dbs(self.orca)
        before = {f: os.path.getmtime(os.path.join(self.orca, f)) for f in os.listdir(self.orca)}
        seen = []
        real = sqlite3.connect

        def spy(target, *a, **kw):
            seen.append(target)
            return real(target, *a, **kw)

        with mock.patch.object(usage.sqlite3, "connect", spy):
            self.build(self.cfg(internal=True))
        self.assertTrue(seen)
        self.assertTrue(all(u.endswith("?mode=ro") for u in seen))
        self.assertEqual(sorted(os.listdir(self.orca)), sorted(before))


class PublicCliTests(UsageCase):
    def test_lookups_are_capped_and_resume_next_build(self):
        orca = FakeOrca(self.public)
        cfg = self.cfg(cli_lookups_per_build=1)
        first = self.build(cfg, run=orca)
        self.assertFalse(first["complete"])
        self.assertGreater(first["sources"]["orca_cli"]["pending_lookups"], 0)
        self.assertLess(self.week(first)["attributed"]["total_tokens"], TOTAL - OUTSIDE)
        shows = [c for c in orca.calls if c[1] == "worker-show"]
        self.assertEqual(len(shows), 1)
        for _ in range(3):
            last = self.build(cfg, run=orca)
        self.assertTrue(last["complete"])
        self.assertEqual(self.week(last)["attributed"]["total_tokens"], TOTAL - OUTSIDE)
        calls = len(orca.calls)
        self.build(cfg, run=orca)
        self.assertEqual(len(orca.calls), calls, "known worktrees are not asked again")

    def test_cli_failure_degrades(self):
        m = self.build(run=FakeOrca(self.public, fail=True))
        self.assertEqual(m["status"], "ok")
        self.assertEqual(self.week(m)["attributed"]["total_tokens"], 0)
        self.assertEqual(self.week(m)["unattributed"]["total_tokens"], TOTAL)
        self.assertFalse(m["complete"])


class TimeTests(unittest.TestCase):
    def test_the_three_time_forms_agree(self):
        ms = 1930384800000  # 2031-03-04 10:00 UTC
        self.assertEqual(usage.iso_ms("2031-03-04T10:00:00.000Z"), ms)
        self.assertEqual(usage.iso_ms("2031-03-04T18:00:00+08:00"), ms)
        self.assertEqual(usage.utc_text_ms("2031-03-04 10:00:00"), ms)
        for value in (ms, "2031-03-04T10:00:00Z", "2031-03-04 10:00:00"):
            self.assertEqual(usage.any_ms(value), ms)
        for bad in (None, "", "yesterday", True, {}):
            self.assertIsNone(usage.any_ms(bad))


class PrivacyTests(UsageCase):
    def test_off_reads_nothing(self):
        cfg = self.cfg(internal=True)
        cfg["usage"]["enabled"] = False
        boom = mock.Mock(side_effect=AssertionError("touched a source while turned off"))
        with mock.patch.object(builtins, "open", boom), mock.patch.object(usage.os, "walk", boom), \
                mock.patch.object(usage.os, "stat", boom), mock.patch.object(usage.sqlite3, "connect", boom), \
                mock.patch.object(subprocess, "run", boom):
            m = usage.build(self.snap, cfg, now=NOW, run=boom)
        self.assertEqual(m, {"status": "off"})
        boom.assert_not_called()

    def test_no_message_text_in_any_output(self):
        build_internal_dbs(self.orca)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            m = usage.build_safe(self.snap, self.cfg(internal=True), now=NOW, run=FakeOrca(self.public))
        self.assertEqual(m["status"], "ok")
        with open(os.path.join(self.tmp, "cache", "usage.json"), encoding="utf-8") as fh:
            cache = fh.read()
        for text in (json.dumps(m), cache, err.getvalue()):
            self.assertNotIn(SENTINEL, text)
            self.assertNotIn("ZQX-SENTINEL-MODEL", text)  # the fake "model" key inside a tool call
            self.assertNotIn("999999", text)              # the fake "usage" inside a tool call
            self.assertNotIn("task_fxsentinel", text)     # ids in prompt text are not parsed

    def test_tests_never_see_the_real_home(self):
        dirs = usage.default_dirs({})
        for path in dirs["claude"] + dirs["codex"]:
            self.assertTrue(os.path.abspath(path).startswith(os.path.abspath(self.tmp)), "isolated home")


class CacheTests(UsageCase):
    def test_appended_rows_are_read_incrementally(self):
        path = os.path.join(self.claude, "-srv-fx-notes", "sa000004-0000-4000-8000-000000000004.jsonl")
        self.build()
        row = {"type": "assistant", "timestamp": "2031-03-04T10:16:00.000Z", "sessionId": "sa000004", "cwd": "/srv/fx/notes",
               "requestId": "req_fxn02", "message": {"id": "msg_fxn02", "model": "fx-model-large", "content": [SENTINEL],
                                                     "usage": {"input_tokens": 1, "output_tokens": 2,
                                                               "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}}
        size = os.path.getsize(path)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row) + "\n")
        os.utime(path, (NOW / 1000 + 1, NOW / 1000 + 1))
        with mock.patch.object(usage, "_scan", wraps=usage._scan) as scan:
            m = self.build()
        self.assertEqual(scan.call_count, 1)
        self.assertEqual(scan.call_args[0][3]["offset"], size, "resumed where the last read stopped")
        self.assertEqual(self.week(m)["total"]["total_tokens"], TOTAL + 3)

    def test_rewritten_file_is_read_again(self):
        path = os.path.join(self.claude, "-srv-fx-notes", "sa000004-0000-4000-8000-000000000004.jsonl")
        self.build()
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("")
        os.utime(path, (NOW / 1000 + 1, NOW / 1000 + 1))
        self.assertEqual(self.week(self.build())["total"]["total_tokens"], TOTAL - 77)

    def test_unfinished_last_line_waits(self):
        path = os.path.join(self.claude, "-srv-fx-notes", "sa000004-0000-4000-8000-000000000004.jsonl")
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write('{"type":"assistant","message":{"usage":{"input_tokens":5')
        os.utime(path, (NOW / 1000, NOW / 1000))
        m = self.build()
        self.assertEqual(self.week(m)["total"]["total_tokens"], TOTAL)
        self.assertEqual(m["sources"]["claude_logs"]["broken_lines"], 1, "not counted as broken while it may grow")

    def test_files_last_written_before_the_period_are_not_opened(self):
        self.touch_all(NOW - 40 * DAY)
        with mock.patch.object(usage, "_scan", side_effect=AssertionError("opened an old file")):
            m = self.build()
        self.assertEqual(m["periods"]["30d"]["total"]["total_tokens"], 0)

    def test_read_budget_spreads_a_cold_read_over_builds(self):
        cfg = self.cfg(read_budget_seconds=0)
        first = self.build(cfg)
        self.assertEqual(first["sources"]["claude_logs"]["read"] + first["sources"]["codex_logs"]["read"], 1)
        self.assertFalse(first["complete"])
        for _ in range(10):
            last = self.build(cfg)
        self.assertTrue(last["complete"])
        self.assertEqual(self.week(last)["total"]["total_tokens"], TOTAL)


class PerformanceTests(UsageCase):
    SESSIONS = 2000

    def make_logs(self):
        filler = "x" * 2000
        top = os.path.join(self.claude, "-srv-fx-load")
        os.makedirs(top)
        for s in range(self.SESSIONS):
            sid = f"sl{s:06d}-0000-4000-8000-000000000000"
            lines = []
            for k in range(12):
                ts = f"2031-03-04T{10 + k % 8:02d}:{s % 60:02d}:00.000Z"
                lines.append(json.dumps({"type": "user", "sessionId": sid, "cwd": "/srv/fx/load", "timestamp": ts,
                                         "message": {"role": "user", "content": filler}}))
                lines.append(json.dumps({"type": "assistant", "sessionId": sid, "cwd": "/srv/fx/load", "timestamp": ts,
                                         "requestId": f"req_l{s}_{k}", "message": {
                                             "id": f"msg_l{s}_{k}", "model": "fx-model-large", "content": [{"text": filler}],
                                             "usage": {"input_tokens": 1, "output_tokens": 1, "cache_read_input_tokens": 0,
                                                       "cache_creation_input_tokens": 0}}}))
            with open(os.path.join(top, sid + ".jsonl"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("\n".join(lines) + "\n")
        self.touch_all(NOW)

    def test_thousands_of_sessions_within_the_serve_ttl(self):
        self.make_logs()
        # Default budget. A cold read that does not fit returns in time and
        # finishes on the next builds (how long a cold read takes depends on
        # the disk and on virus scanners; the budget is what keeps --serve in time).
        cfg = self.cfg()
        budget = cfg["usage"]["read_budget_seconds"]
        self.assertLess(budget, serve_mod.DEFAULT_TTL)
        for _ in range(20):
            t = time.monotonic()
            cold = self.build(cfg)
            cold_s = time.monotonic() - t
            self.assertLess(cold_s, serve_mod.DEFAULT_TTL, f"one build took {cold_s:.1f} s")
            if cold["complete"]:
                break
        self.assertTrue(cold["complete"])
        self.assertEqual(cold["sources"]["claude_logs"]["files"], self.SESSIONS + 6)
        self.assertEqual(self.week(cold)["total"]["total_tokens"], TOTAL + self.SESSIONS * 12 * 2)

        opened = []
        real_open = builtins.open

        def spy(file, *a, **kw):
            if str(file).endswith(".jsonl"):
                opened.append(file)
            return real_open(file, *a, **kw)

        for fresh_process in (False, True):
            if fresh_process:
                usage.clear_memory()
            t = time.monotonic()
            with mock.patch.object(builtins, "open", spy):
                warm = self.build(cfg)
            warm_s = time.monotonic() - t
            self.assertEqual(opened, [], "unchanged logs are not opened again")
            self.assertEqual(warm["periods"], cold["periods"])
            self.assertLess(warm_s, min(5, serve_mod.DEFAULT_TTL), f"warm read took {warm_s:.1f} s")


class ShapeContractTests(unittest.TestCase):
    def test_reader_fields_are_in_shapes_json(self):
        spec = shapes()
        claude = set(spec["claude"]["required"]) | set(spec["claude"]["optional"])
        self.assertLessEqual(set(usage.CLAUDE_FIELDS), claude)
        codex = set()
        for part in ("session_meta", "turn_context", "token_count"):
            codex |= set(spec["codex"][part]["required"]) | set(spec["codex"][part].get("optional", []))
        for field in usage.CODEX_FIELDS:
            if field in ("type", "payload.type"):
                continue  # row kinds, see row_kind in shapes.json
            self.assertTrue(any(f == field or f.startswith(field + ".") for f in codex), field)
        for table, (db, cols) in usage.INTERNAL.items():
            self.assertLessEqual(set(cols), set(spec["orca_internal"][db][table]), table)


class MonitorTests(UsageCase):
    def run_monitor(self, cfg, extra=()):
        path = os.path.join(self.tmp, "config.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh)
        out = os.path.join(self.tmp, "out", "page.html")
        orca = FakeOrca(self.public)
        with mock.patch.object(monitor, "collect", return_value=copy.deepcopy(self.snap)), \
                mock.patch("botmonitor.source._runner", return_value=orca), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(monitor.main(["--config", path, "--out", out, *extra]), 0)
        with open(out, encoding="utf-8") as fh:
            return fh.read()

    def test_page_is_byte_identical_with_usage_on_or_off(self):
        on = self.cfg(internal=True)
        build_internal_dbs(self.orca)
        off_cfg = copy.deepcopy(on)
        off_cfg["usage"]["enabled"] = False
        page_on = self.run_monitor(on)
        page_off = self.run_monitor(off_cfg)
        self.assertEqual(page_on, page_off)
        self.assertNotIn(SENTINEL, page_on)

    def test_model_carries_usage_and_demo_reads_nothing(self):
        args = monitor.argparse.Namespace(demo=True, fixture=None, config=None, lang=None, dump_snapshot=None,
                                          redact=False, refresh=None)
        with mock.patch.object(usage, "build", side_effect=AssertionError("demo must not read logs")):
            self.assertEqual(monitor.build_model(args)["model"]["usage"], {"status": "demo"})

    def test_a_reader_crash_does_not_break_the_page(self):
        err = io.StringIO()
        with mock.patch.object(usage, "read_logs", side_effect=RuntimeError("boom")), contextlib.redirect_stderr(err):
            m = usage.build_safe(self.snap, self.cfg(), now=NOW, run=FakeOrca(self.public))
        self.assertEqual(m, {"status": "error", "error": "RuntimeError"})
        self.assertIn("page is unaffected", err.getvalue())


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        self.assertTrue(DEFAULTS["usage"]["enabled"])
        self.assertFalse(DEFAULTS["usage"]["orca_internal"])
        self.assertIsNone(DEFAULTS["prices"])

    def test_example_price_table_is_fictional(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.example.json")
        cfg = config_mod.load_config(path, warn=lambda _m: None)
        prices = cfg["prices"]
        self.assertTrue(prices["as_of"])
        self.assertTrue(prices["models"])
        self.assertTrue(all(name.startswith("example-") for name in prices["models"]), "made-up model names only")
        self.assertIn("FICTIONAL", prices["_comment"])
        self.assertTrue(cfg["usage"]["enabled"])


if __name__ == "__main__":
    unittest.main()
