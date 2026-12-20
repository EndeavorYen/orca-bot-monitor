"""Shape tests for the synthetic usage fixture (design §2.2, §6 M-0).

demo/usage/shapes.json records what the usage reader assumes about the real
sources. These tests fail when the fixture stops matching those assumptions,
or stops covering an edge case the reader must handle. The same shapes are
checked against a real machine with scripts/usage_shape_check.py.
"""
import collections
import datetime
import os
import re
import sqlite3
import tempfile
import unittest

from scripts.privacy_check import scan_text
from tests.usage_fixture import (CLAUDE_PROJECTS, CODEX_SESSIONS, FIXTURE, NOW, SENTINEL, build_internal_dbs, get,
                                 jsonl_files, load_json, read_jsonl, shapes)

DAY = 24 * 3600 * 1000
KNOWN_MODELS = {"fx-model-large", "fx-model-small", "fx-codex-model"}


def utc_text_ms(text):
    """'YYYY-MM-DD HH:MM:SS' (UTC, no zone) -> epoch ms."""
    dt = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    return int(dt.timestamp() * 1000)


def iso_ms(text):
    dt = datetime.datetime.strptime(text.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z")
    return int(dt.timestamp() * 1000)


def claude_rows():
    """[(path, row)] for every assistant row, plus the broken line count."""
    out, broken = [], 0
    for path in jsonl_files(CLAUDE_PROJECTS):
        rows, bad = read_jsonl(path)
        broken += bad
        out += [(path, r) for r in rows if r.get("type") == "assistant"]
    return out, broken


def codex_rows():
    out = []
    for path in jsonl_files(CODEX_SESSIONS):
        out += [(path, r) for r in read_jsonl(path)[0]]
    return out


class ClaudeShapeTests(unittest.TestCase):
    def setUp(self):
        self.spec = shapes()["claude"]
        self.rows, self.broken = claude_rows()

    def test_every_assistant_row_has_the_fields_the_reader_needs(self):
        self.assertGreater(len(self.rows), 10)
        ts = re.compile(self.spec["timestamp"])
        for path, row in self.rows:
            for field in self.spec["required"]:
                found, value = get(row, field)
                self.assertTrue(found, f"{field} missing in {os.path.basename(path)}")
                if field.startswith("message.usage."):
                    self.assertIsInstance(value, int, field)
            self.assertRegex(row["timestamp"], ts)

    def test_optional_fields_have_known_types(self):
        for _path, row in self.rows:
            usage = row["message"]["usage"]
            split = usage.get("cache_creation")
            if split is not None:
                self.assertEqual(set(split), {"ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"})
                self.assertEqual(sum(split.values()), usage["cache_creation_input_tokens"])
            self.assertIn(usage.get("speed"), (None, "standard", "fast"))

    def test_same_message_spans_several_rows(self):
        keys = collections.Counter((r["message"]["id"], r.get("requestId")) for _p, r in self.rows)
        self.assertEqual(keys[("msg_fxa01", "req_fxa01")], 3)
        # Duplicate rows carry the same usage, so counting a message once is lossless.
        by_key = collections.defaultdict(set)
        for _p, r in self.rows:
            by_key[r["message"]["id"]].add(tuple(sorted((k, v) for k, v in r["message"]["usage"].items()
                                                        if isinstance(v, int))))
        self.assertTrue(all(len(v) == 1 for v in by_key.values()))

    def test_same_message_appears_in_two_files(self):
        files = collections.defaultdict(set)
        for path, r in self.rows:
            files[r["message"]["id"]].add(path)
        self.assertGreaterEqual(len(files["msg_fxa02"]), 2)

    def test_edge_cases_are_present(self):
        self.assertGreaterEqual(self.broken, 1, "a broken JSON line")
        self.assertTrue(any("requestId" not in r for _p, r in self.rows), "a row without requestId")
        models = {r["message"]["model"] for _p, r in self.rows}
        self.assertTrue(models - KNOWN_MODELS - {"<synthetic>"}, "an unknown model")
        self.assertTrue(any(r["message"]["model"] == "<synthetic>" and not any(
            v for v in r["message"]["usage"].values() if isinstance(v, int)) for _p, r in self.rows), "a zero-usage row")
        self.assertTrue(any(r["message"]["usage"].get("speed") == "fast" for _p, r in self.rows), "fast mode")

    def test_subagent_file_layout(self):
        subs = [p for p in jsonl_files(CLAUDE_PROJECTS) if os.path.basename(os.path.dirname(p)) == "subagents"]
        self.assertTrue(subs)
        for path in subs:
            parent = os.path.basename(os.path.dirname(os.path.dirname(path)))
            self.assertTrue(os.path.basename(path).startswith("agent-"))
            self.assertTrue(os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(path))),
                                                        parent + ".jsonl")), "parent session log next to the folder")
            for row in read_jsonl(path)[0]:
                self.assertIs(row["isSidechain"], True)
                self.assertEqual(row["sessionId"], parent)
                self.assertIn("agentId", row)

    def test_clear_starts_a_new_session_file(self):
        records = load_json("orca", "internal.json")["agent-session-domain.db"]["agent_session_records"]["rows"]
        chains = [[h["handle"].get("sessionId") for h in rec["providerHandleChain"] if h["handle"].get("provider") == "claude"]
                  for _sid, rec in records]
        cleared = [c for c in chains if len(c) >= 2]
        self.assertTrue(cleared, "an Orca session whose chain has a second Claude session (after /clear)")
        names = {os.path.splitext(os.path.basename(p))[0] for p in jsonl_files(CLAUDE_PROJECTS)}
        for sid in cleared[0]:
            self.assertIn(sid, names)

    def test_usage_fields_never_hold_message_text(self):
        # Everything the reader needs sits outside the message content.
        fields = self.spec["required"] + self.spec["optional"]
        for _p, row in self.rows:
            for field in fields:
                self.assertNotIn(SENTINEL, str(get(row, field)[1]), field)
            self.assertIn(SENTINEL, str(row["message"]["content"]))


class CodexShapeTests(unittest.TestCase):
    def setUp(self):
        self.spec = shapes()["codex"]
        self.rows = codex_rows()

    def kind(self, row):
        if row.get("type") == "event_msg":
            return (row.get("payload") or {}).get("type")
        return row.get("type")

    def test_rows_have_the_fields_the_reader_needs(self):
        seen = collections.Counter()
        ts = re.compile(self.spec["timestamp"])
        for _path, row in self.rows:
            k = self.kind(row)
            self.assertRegex(row["timestamp"], ts)
            if k in ("session_meta", "turn_context", "token_count"):
                seen[k] += 1
                for field in self.spec[k]["required"]:
                    self.assertTrue(get(row, field)[0], f"{k}: {field}")
        self.assertEqual(set(seen), {"session_meta", "turn_context", "token_count"})

    def test_token_count_totals_and_deltas(self):
        prev, repeats, changes, last_path = None, 0, 0, None
        for path, row in self.rows:
            if self.kind(row) != "token_count":
                continue
            if path != last_path:
                prev, last_path = None, path  # totals restart in each file
            total, last = row["payload"]["info"]["total_token_usage"], row["payload"]["info"]["last_token_usage"]
            self.assertLessEqual(total["cached_input_tokens"], total["input_tokens"])
            self.assertLessEqual(total["reasoning_output_tokens"], total["output_tokens"])
            self.assertEqual(total["total_tokens"], total["input_tokens"] + total["output_tokens"])
            if prev is not None:
                if total == prev:
                    repeats += 1
                else:
                    changes += 1
                    self.assertEqual({k: total[k] - prev[k] for k in total}, last)
            prev = total
        self.assertGreaterEqual(repeats, 1, "a repeated token_count event")
        self.assertGreaterEqual(changes, 2)

    def test_forked_session_repeats_the_parent_rows(self):
        # The first session_meta names the file's own session; a fork then
        # repeats the parent's rows (its session_meta and token_count rows,
        # with their original timestamps), so they must count once.
        by_file = collections.defaultdict(list)
        for path, row in self.rows:
            by_file[path].append(row)
        seen, forks = collections.Counter(), 0
        for path, rows in by_file.items():
            metas = [r["payload"] for r in rows if r.get("type") == "session_meta"]
            self.assertIn(metas[0]["id"], os.path.basename(path))
            if metas[0].get("forked_from_id"):
                forks += 1
                self.assertIn(metas[0]["forked_from_id"], [m["id"] for m in metas[1:]])
            for r in rows:
                if self.kind(r) == "token_count":
                    total = r["payload"]["info"]["total_token_usage"]
                    seen[(r["timestamp"], total["total_tokens"])] += 1
        self.assertEqual(forks, 1)
        self.assertGreaterEqual(max(seen.values()), 2, "a token_count row copied into the fork")

    def test_message_text_is_outside_the_usage_fields(self):
        for _path, row in self.rows:
            k = self.kind(row)
            if k in ("session_meta", "turn_context", "token_count"):
                for field in self.spec[k]["required"]:
                    self.assertNotIn(SENTINEL, str(get(row, field)[1]))


class OrcaShapeTests(unittest.TestCase):
    def setUp(self):
        self.public = load_json("orca", "public.json")
        self.internal = load_json("orca", "internal.json")
        self.spec = shapes()

    def links(self):
        for items in self.public["items"].values():
            for item in items:
                for link in item["links"]:
                    if link["kind"] == "dispatch":
                        yield item, link

    def test_public_dispatch_links(self):
        spec = self.spec["orca_public"]["dispatch_link"]
        links = list(self.links())
        self.assertGreaterEqual(len(links), 6)
        for _item, link in links:
            for field in spec["required"]:
                self.assertIn(field, link)
            self.assertTrue(link["ref"].startswith("ctx_"))
            if link["state"] == "missing":
                self.assertIsNone(link["startedAt"])
                continue
            self.assertIsInstance(link["startedAt"], int)
            self.assertTrue(link["settledAt"] is None or isinstance(link["settledAt"], int))
        self.assertTrue(any(link["settledAt"] is None and link["startedAt"] for _i, link in links), "a dispatch still open")
        self.assertTrue(any(link["state"] == "missing" for _i, link in links), "a dispatch with no window")

    def test_public_worker_rows_and_worktree_ids(self):
        wt = re.compile(self.spec["orca_public"]["worktree_id"])
        text = re.compile(self.spec["orca_public"]["time_text"])
        for field in self.spec["orca_public"]["worker_list_row"]["page_required"]:
            self.assertTrue(get(self.public["worker_list"], field)[0], field)
        self.assertNotIn("nextCursor", self.public["worker_list"], "the cursor is under page, not at the top")
        for row in self.public["worker_list"]["workers"]:
            self.assertIn("dispatchId", row)
            self.assertRegex(row["resource"]["worktreeId"], wt)
        for ctx, shown in self.public["worker_show"].items():
            for field in self.spec["orca_public"]["worker_show"]["required"]:
                self.assertTrue(get(shown, field)[0], field)
            self.assertEqual(shown["dispatch"]["id"], ctx)
            self.assertRegex(shown["dispatch"]["dispatchedAt"], text)
            self.assertRegex(shown["worker"]["worktreeId"], wt)
        known = {r["dispatchId"] for r in self.public["worker_list"]["workers"]} | set(self.public["worker_show"])
        started = {link["ref"] for _i, link in self.links() if link["startedAt"] is not None}
        self.assertEqual(known, started, "every public dispatch that ran has a worktree")

    def test_internal_tables_have_the_reader_columns(self):
        for db, tables in self.spec["orca_internal"].items():
            if not db.endswith((".db", ".sqlite")):
                continue
            for table, cols in tables.items():
                self.assertLessEqual(set(cols), set(self.internal[db][table]["columns"]), f"{db} {table}")

    def test_internal_rows_load_into_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
            build_internal_dbs(tmp)
            for db, tables in self.spec["orca_internal"].items():
                if not db.endswith((".db", ".sqlite")):
                    continue
                con = sqlite3.connect(f"file:{os.path.join(tmp, db)}?mode=ro", uri=True)
                try:
                    for table, cols in tables.items():
                        have = {r[1] for r in con.execute(f"pragma table_info({table})")}
                        self.assertLessEqual(set(cols), have)
                finally:
                    con.close()

    def test_handle_chain_shapes(self):
        spec = self.spec["orca_internal"]["record_json"]
        kinds = set()
        for _sid, rec in self.internal["agent-session-domain.db"]["agent_session_records"]["rows"]:
            for link in rec[spec["chain"]]:
                if all(get(link, f)[0] for f in spec["claude_handle"]):
                    kinds.add("claude")
                elif all(get(link, f)[0] for f in spec["native_handle"]):
                    kinds.add("native")
                else:
                    self.fail("a handle of an unknown shape")
        self.assertEqual(kinds, {"claude", "native"})

    def test_reused_session_spans_several_dispatches(self):
        spec = self.internal["orchestration.db"]["dispatch_contexts"]
        col = spec["columns"].index("assignee_orca_session_id")
        uses = collections.Counter(r[col] for r in spec["rows"])
        self.assertGreaterEqual(max(uses.values()), 3)

    def test_the_three_time_forms_agree(self):
        # Logs: UTC ISO strings; item links: epoch ms; worker-show and the
        # internal tables: 'YYYY-MM-DD HH:MM:SS' in UTC. Same instants.
        spec = self.internal["orchestration.db"]["dispatch_contexts"]
        c = {name: i for i, name in enumerate(spec["columns"])}
        internal = {r[c["id"]]: r for r in spec["rows"]}
        for _item, link in self.links():
            if link["startedAt"] is None:
                self.assertNotIn(link["ref"], internal)
                continue
            row = internal[link["ref"]]
            self.assertEqual(utc_text_ms(row[c["dispatched_at"]]), link["startedAt"])
            if link["settledAt"] is None:
                self.assertIsNone(row[c["completed_at"]])
            else:
                self.assertEqual(utc_text_ms(row[c["completed_at"]]), link["settledAt"])
            shown = self.public["worker_show"].get(link["ref"])
            if shown:
                self.assertEqual(utc_text_ms(shown["dispatch"]["dispatchedAt"]), link["startedAt"])
        first = min(iso_ms(r["timestamp"]) for _p, r in claude_rows()[0])
        self.assertEqual(datetime.datetime.fromtimestamp(first / 1000, datetime.timezone.utc).date(),
                         datetime.date(2031, 3, 4))

    def test_internal_only_dispatch_and_bot_mapping(self):
        public = {link["ref"] for _i, link in self.links()}
        bw = self.internal["bot-work.sqlite"]["bot_work"]
        refs = {r[bw["columns"].index("dispatch_id")] for r in bw["rows"]}
        self.assertTrue(refs - public, "a dispatch only the internal tables know (adds coverage when enabled)")


class FixtureHygieneTests(unittest.TestCase):
    def files(self):
        for folder, _dirs, names in os.walk(FIXTURE):
            for name in names:
                yield os.path.join(folder, name)

    def test_no_private_looking_data(self):
        for path in self.files():
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(scan_text(fh.read()), [], os.path.relpath(path, FIXTURE))

    def test_every_time_is_synthetic(self):
        lo, hi = NOW - DAY, NOW
        for path in self.files():
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            for year in re.findall(r"\b(\d{4})-\d{2}-\d{2}\b", text):
                self.assertEqual(year, "2031", os.path.basename(path))
            for ms in re.findall(r"\b(1\d{12})\b", text):
                self.assertTrue(lo <= int(ms) <= hi + DAY, os.path.basename(path))

    def test_jsonl_files_use_lf(self):
        for path in self.files():
            if path.endswith(".jsonl"):
                with open(path, "rb") as fh:
                    self.assertNotIn(b"\r", fh.read(), os.path.basename(path))


if __name__ == "__main__":
    unittest.main()
