"""scripts/usage_shape_check.py: never prints a path or a value, and keeps going past bad sources."""
import builtins
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from scripts import usage_shape_check as check
from tests.usage_fixture import FIXTURE, build_internal_dbs


class ShapeCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        env = {k: self.tmp for k in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
            os.environ.pop(var, None)
        self.projects = os.path.join(self.tmp, ".claude", "projects")
        shutil.copytree(os.path.join(FIXTURE, "claude", "projects"), self.projects)
        shutil.copytree(os.path.join(FIXTURE, "codex", "sessions"), os.path.join(self.tmp, ".codex", "sessions"))

    def run_check(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = check.main(list(argv))
        return code, out.getvalue()

    def assert_private(self, text):
        self.assertNotIn(self.tmp, text)
        self.assertNotIn(self.tmp.replace("\\", "\\\\"), text)
        self.assertNotIn("sa000001", text)
        self.assertNotIn("ZQX-SENTINEL", text)

    def test_fixture_passes(self):
        code, text = self.run_check()
        self.assertEqual(code, 0, text)
        self.assertIn("all required fields present", text)
        self.assert_private(text)

    def test_unreadable_log_is_counted_by_class_and_the_check_goes_on(self):
        locked = os.path.join(self.projects, "-srv-fx-notes", "sa000004-0000-4000-8000-000000000004.jsonl")
        real_open = builtins.open

        def guarded(file, *a, **kw):
            if os.path.abspath(str(file)) == os.path.abspath(locked):
                raise PermissionError(13, "Permission denied", str(file))
            return real_open(file, *a, **kw)

        with mock.patch.object(builtins, "open", guarded):
            code, text = self.run_check()
        self.assertEqual(code, 2, text)  # a source could not be read
        self.assertIn("unreadable: PermissionError (1)", text)
        self.assertIn("1 source(s) could not be read", text)
        self.assertIn("assistant_rows=", text)  # the other logs were still read
        self.assert_private(text)

    def test_a_failure_anywhere_prints_only_the_class_name(self):
        with mock.patch.object(check, "check_codex", side_effect=OSError(f"boom {self.tmp}")):
            code, text = self.run_check()
        self.assertEqual(code, 2)
        self.assertIn("failed (OSError)", text)
        self.assert_private(text)

    def test_differing_usage_in_rows_of_one_message_is_drift(self):
        path = os.path.join(self.projects, "-srv-fx-notes", "sa000004-0000-4000-8000-000000000004.jsonl")
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh]
        copy = json.loads(json.dumps(rows[1]))
        copy["message"]["usage"]["output_tokens"] += 1
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(copy) + "\n")
        code, text = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("rows of one message carry the same usage (1 rows)", text)

    def test_database_folder_with_uri_special_characters(self):
        folder = os.path.join(self.tmp, "a%20b#c?d" if os.name != "nt" else "a%20b#c")
        os.makedirs(folder)
        build_internal_dbs(folder)
        uri = check.ro_uri(os.path.join(folder, "orchestration.db"))
        self.assertTrue(uri.endswith("?mode=ro"))
        self.assertNotIn("#", uri)
        self.assertIn("%2520", uri)
        out = io.StringIO()
        report = check.Report()
        with open(check.SHAPES, encoding="utf-8") as fh:
            spec = json.load(fh)["orca_internal"]
        with contextlib.redirect_stdout(out):
            check.check_orca_internal(spec, report, folder)
        self.assertEqual(report.drift, 0, out.getvalue())
        self.assertIn("dispatch_contexts_rows=7", out.getvalue())

    def orca_cli(self, worker_list):
        def fake(cmd, *a, **kw):
            args = tuple(cmd[1:])
            if args[:2] == ("bot", "list"):
                result = {"bots": []}
            elif args[:2] == ("orchestration", "worker-list"):
                result = worker_list
            else:
                raise AssertionError(args)
            return mock.Mock(stdout=json.dumps({"result": result}))

        out, report = io.StringIO(), check.Report()
        with open(check.SHAPES, encoding="utf-8") as fh:
            spec = json.load(fh)["orca_public"]
        with mock.patch.object(check.subprocess, "run", fake), contextlib.redirect_stdout(out):
            check.check_orca_cli(spec, report, "orca")
        return report, out.getvalue()

    def test_worker_list_page_is_checked(self):
        with open(os.path.join(FIXTURE, "orca", "public.json"), encoding="utf-8") as fh:
            listed = json.load(fh)["worker_list"]
        report, text = self.orca_cli(listed)
        self.assertEqual(report.drift, 0, text)
        self.assertIn("worker_rows=3", text)
        moved = dict(listed, nextCursor=None)
        del moved["page"]  # the cursor at the top level, as the reader once assumed
        report, text = self.orca_cli(moved)
        self.assertGreater(report.drift, 0)
        self.assertIn("worker list: page.nextCursor", text)


if __name__ == "__main__":
    unittest.main()
