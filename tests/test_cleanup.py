"""Small fixes that earlier reviews deferred: --serve paths and cookie, file modes, config, history."""
import http.client
import io
import os
import re
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout

import monitor
from botmonitor import config as config_mod
from botmonitor import serve
from botmonitor.analyze import analyze
from botmonitor.i18n import LANG_COOKIE, pick_language
from botmonitor.render import render_waiting_page
from tests.helpers import cfg, item, snap
from tests.test_history import finished, rules_hit
from tests.test_i18n import LIVE, demo_args

HERE = os.path.dirname(os.path.abspath(__file__))


class ServeRoutesTest(unittest.TestCase):
    """Real server on a free port with the demo; Orca is never called."""

    def setUp(self):
        args = demo_args()

        def render(built, lang):
            return monitor.render_for(built, lang, demo=True, live=LIVE)

        def pick(requested, accept, chosen=None):
            return pick_language(requested, None, accept, chosen)

        self.cache = serve.PageCache(lambda: monitor.build_model(args), ttl=30, render=render, pick=pick)
        self.server = serve.make_server(self.cache, lambda lang: render_waiting_page(lang, None, LIVE), port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def raw(self, path, headers=None, host=None):
        """(status, headers, body) for exactly ``path``; nothing is followed or normalised."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest("GET", path, skip_host=True)
            conn.putheader("Host", host or f"127.0.0.1:{self.port}")
            for name, value in (headers or {}).items():
                conn.putheader(name, value)
            conn.endheaders()
            resp = conn.getresponse()
            return resp.status, resp, resp.read().decode("utf-8")
        finally:
            conn.close()

    # -- 1. unknown languages and path variants go to the default page --------

    def test_unknown_language_and_path_variants_redirect_to_the_default_page(self):
        for path in ("/fr/", "/fr", "/zh-TW//", "/en//", "/zh-TW/index.html/", "/zh-TW/nope", "/nope",
                     "/nope/deeper/", "//", "/index.html/", "/pseudo//x"):
            status, resp, _ = self.raw(path, {"Accept-Language": "en-US"})
            self.assertEqual((status, resp.getheader("Location")), (302, "/en/"), path)
            status, resp, _ = self.raw(path, {"Accept-Language": "zh-TW"})
            self.assertEqual((status, resp.getheader("Location")), (302, "/zh-TW/"), path)

    def test_the_redirect_resolves_like_the_root_does(self):
        cookie = {"Cookie": f"{LANG_COOKIE}=zh-TW", "Accept-Language": "en"}
        for path in ("/", "/fr/", "/zh-TW//"):
            self.assertEqual(self.raw(path, cookie)[1].getheader("Location"), "/zh-TW/", path)
        self.assertEqual(self.raw("/fr/?lang=en", cookie)[1].getheader("Location"), "/en/")

    def test_redirect_never_echoes_the_request(self):
        for path in ("//evil.example/x", "//evil.example", "/\\evil.example", "/http://evil.example/",
                     "/en//evil.example", "/zh-TW//evil.example/", "/%2f%2fevil.example", "/fr/?next=//evil.example"):
            status, resp, _ = self.raw(path, {"Accept-Language": "en"})
            if status == 302:
                self.assertRegex(resp.getheader("Location"), r"^/(en|zh-TW)/$", path)
            else:
                self.assertEqual(status, 200, path)

    def test_host_check_comes_before_any_redirect(self):
        for path in ("/", "/fr/", "/zh-TW//", "/zh-TW"):
            status, resp, body = self.raw(path, host="evil.example")
            self.assertEqual((status, resp.getheader("Location"), body), (403, None, "forbidden"), path)

    def test_real_routes_are_not_redirected(self):
        self.assertEqual(self.raw("/healthz")[0], 200)
        self.assertEqual(self.raw("/favicon.ico")[0], 204)
        self.assertEqual(self.raw("/data?have=0")[0], 200)
        self.assertEqual(self.raw("/zh-TW/data?have=0")[0], 200)
        self.assertEqual(self.raw("/en/")[0], 200)
        self.assertEqual(self.raw("/en/index.html")[0], 200)
        self.assertEqual(self.raw("/ZH_tw/data?have=1")[1].getheader("Location"), "/zh-TW/data?have=1")

    # -- the remembered choice is written by the switch's click only ---------

    def test_the_server_never_sets_a_cookie(self):
        for path in ("/zh-TW/", "/en/", "/en/index.html", "/pseudo/", "/zh-TW/data?have=0", "/data",
                     "/?lang=en", "/?lang=zh-TW", "/", "/fr/", "/zh-TW//", "/zh-TW", "/ZH_tw/", "/healthz"):
            for headers in ({"Accept-Language": "zh-TW"}, {"Cookie": f"{LANG_COOKIE}=en"}):
                status, resp, _ = self.raw(path, headers)
                self.assertIn(status, (200, 302), path)
                self.assertEqual(resp.headers.get_all("Set-Cookie"), None, path)

    def test_a_stored_choice_is_only_read(self):
        # The cookie (written by the switch) still outranks config and browser, and an explicit URL still wins the request.
        cookie = {"Cookie": f"{LANG_COOKIE}=zh-TW", "Accept-Language": "en"}
        self.assertEqual(self.raw("/", cookie)[1].getheader("Location"), "/zh-TW/")
        self.assertEqual(self.raw("/en/", cookie)[0], 200)
        self.assertEqual(self.raw("/", cookie)[1].getheader("Location"), "/zh-TW/")  # ... and did not change it


class PlainCacheKeepsItsNotFoundTest(unittest.TestCase):
    def test_a_cache_without_languages_still_answers_404(self):
        cache = serve.PageCache(lambda: "<html>x</html>", ttl=30)
        server = serve.make_server(cache, "<html>wait</html>", port=0)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
        self.addCleanup(conn.close)
        conn.request("GET", "/fr/")
        self.assertEqual(conn.getresponse().status, 404)


# --- 3. static files get normal permissions -----------------------------------

@unittest.skipUnless(os.name == "posix", "POSIX file modes")
class FileModeTest(unittest.TestCase):
    def written_mode(self, umask):
        old = os.umask(umask)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "index.html")
                monitor.write_atomic(path, "page")
                return os.stat(path).st_mode & 0o777
        finally:
            os.umask(old)

    def test_new_files_follow_the_umask(self):
        self.assertEqual(self.written_mode(0o022), 0o644)
        self.assertEqual(self.written_mode(0o002), 0o664)
        self.assertEqual(self.written_mode(0o077), 0o600)

    def test_replaced_file_gets_normal_permissions_too(self):
        old = os.umask(0o022)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "index.html")
                monitor.write_atomic(path, "one")
                os.chmod(path, 0o600)
                monitor.write_atomic(path, "two")
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)
        finally:
            os.umask(old)


class AtomicWriteNameTest(unittest.TestCase):
    def test_content_survives_and_no_temp_is_left_beside_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "index.html")
            monitor.write_atomic(path, "caf\u00e9\nline")
            with open(path, encoding="utf-8", newline="") as fh:
                self.assertEqual(fh.read().replace("\r\n", "\n"), "caf\u00e9\nline")
            self.assertEqual(os.listdir(tmp), ["index.html"])


# --- 4. the language comment in the config ------------------------------------

class ConfigCommentTest(unittest.TestCase):
    def test_language_comment_matches_what_null_does(self):
        with open(config_mod.__file__, encoding="utf-8") as fh:
            src = fh.read().replace("\r\n", "\n")
        comment = re.search(r'((?:    #[^\n]*\n)+)    "language"', src).group(1)
        self.assertNotIn("null follows the browser", comment)  # static files never look at the browser
        self.assertIn("--serve", comment)
        self.assertIn("English", comment)
        self.assertEqual(config_mod.DEFAULTS["language"], None)


# --- 5. thresholds that are not an object --------------------------------------

class BadThresholdsTest(unittest.TestCase):
    def load(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
            err = io.StringIO()
            with redirect_stderr(err):
                loaded = config_mod.load_config(path)
        return loaded, err.getvalue()

    def test_null_and_non_objects_fall_back_to_the_defaults_with_a_warning(self):
        for raw in ("null", "[]", "[1, 2]", '"fast"', "7", "true"):
            loaded, err = self.load('{"thresholds": %s, "refresh_seconds": 60}' % raw)
            self.assertEqual(loaded["thresholds"], config_mod.DEFAULTS["thresholds"], raw)
            self.assertIn("warning: thresholds must be an object", err, raw)
            self.assertEqual(loaded["refresh_seconds"], 60)

    def test_the_defaults_are_a_copy(self):
        loaded, _ = self.load('{"thresholds": null}')
        loaded["thresholds"]["spin_runs"] = 99
        self.assertNotEqual(config_mod.DEFAULTS["thresholds"]["spin_runs"], 99)

    def test_the_fallback_config_analyzes(self):
        loaded, _ = self.load('{"thresholds": null}')
        model = analyze(snap([item(1, "planned", 30)]), loaded)
        self.assertEqual(model["bots"][0]["spin"]["hits"], [])

    def test_validate_thresholds_directly(self):
        warnings = []
        fixed = config_mod.validate_thresholds({"thresholds": None}, warn=warnings.append)
        self.assertEqual(fixed["thresholds"], config_mod.DEFAULTS["thresholds"])
        self.assertEqual(len(warnings), 1)

    def test_objects_still_work_as_before(self):
        warnings = []
        given = {**config_mod.DEFAULTS["thresholds"], "spin_runs": 0, "spinning_hours": 5}
        fixed = config_mod.validate_thresholds({"thresholds": given}, warn=warnings.append)
        self.assertEqual((fixed["thresholds"]["spin_runs"], fixed["thresholds"]["spinning_hours"]), (1, 5))
        self.assertEqual(len(warnings), 1)
        self.assertEqual(config_mod.validate_thresholds({}, warn=warnings.append)["thresholds"]["spin_runs"], 3)


# --- a config file that is not an object --------------------------------------

class ConfigTopLevelTest(unittest.TestCase):
    def test_a_config_that_is_not_an_object_falls_back_to_the_defaults_with_a_warning(self):
        for raw, kind in (("[]", "list"), ("[1]", "list"), ("null", "NoneType"), ('"x"', "str"), ("5", "int"),
                          ("true", "bool")):
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "config.json")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(raw)
                warnings = []
                loaded = config_mod.load_config(path, warn=warnings.append)
            self.assertEqual(loaded, config_mod.DEFAULTS, raw)
            self.assertEqual(warnings, [f"warning: the config must be a JSON object (got {kind}); using the defaults"], raw)

    def test_the_default_warning_goes_to_stderr(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("[]")
            err = io.StringIO()
            with redirect_stderr(err):
                config_mod.load_config(path)
        self.assertIn("must be a JSON object", err.getvalue())

    def test_the_command_line_survives_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("[]")
            out = os.path.join(tmp, "page.html")
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                self.assertEqual(monitor.main(["--demo", "--config", path, "--out", out]), 0)
            self.assertTrue(os.path.exists(out))


class WarnOncePerProcessTest(unittest.TestCase):
    """--serve builds again on every refresh; a config problem is reported once, not on every read."""

    def setUp(self):
        monitor._warned.clear()
        self.addCleanup(monitor._warned.clear)

    def reads(self, body, n=3):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
            args = demo_args(config=path)
            err = io.StringIO()
            with redirect_stderr(err):
                for _ in range(n):
                    monitor.build_model(args)
        return [line for line in err.getvalue().splitlines() if line.startswith("warning")]

    def test_threshold_warnings_are_printed_once(self):
        lines = self.reads('{"thresholds": {"spin_runs": "many"}}')
        self.assertEqual(len([l for l in lines if "spin_runs" in l]), 1)
        self.assertEqual(len(lines), len(set(lines)))

    def test_each_distinct_warning_still_appears(self):
        lines = self.reads('{"thresholds": null, "language": "klingon"}')
        self.assertEqual(sorted(l.split(":")[1].split()[0] for l in lines), ["thresholds", "unknown"])

    def test_top_level_warning_is_printed_once(self):
        self.assertEqual(len(self.reads("[]")), 1)

    def test_a_new_process_warns_again(self):
        self.assertEqual(len(self.reads("[]")), 1)
        monitor._warned.clear()
        self.assertEqual(len(self.reads("[]")), 1)


# --- 6. a pr object with nothing in it is not a PR ------------------------------

class EmptyPrObjectTest(unittest.TestCase):
    NOTHING = {"ref": None, "number": None, "state": None, "url": None}

    def attempts(self, links):
        m = analyze(snap([item(1, "in_progress", 1, links=links)]), cfg())
        return [h for h in m["bots"][0]["spin"]["hits"] if h["rule"] == "S3"]

    def test_all_null_pr_still_counts_as_a_wasted_attempt(self):
        for pr in (self.NOTHING, {}, None):
            links = [{**w, "pr": pr} for w in finished(4)]
            hits = self.attempts(links)
            self.assertEqual([h["attempts"] for h in hits], [4], repr(pr))

    def test_a_pr_with_a_ref_is_not_an_attempt(self):
        real = {**self.NOTHING, "ref": "acme/web#7", "number": 7, "state": "open"}
        links = [{**w, "pr": real} for w in finished(4)]
        self.assertNotIn("S3", rules_hit(analyze(snap([item(1, "in_progress", 1, links=links)]), cfg())))
        mixed = [{**w, "pr": self.NOTHING} for w in finished(3)] + [{**finished(4)[3], "pr": real}]
        self.assertEqual(self.attempts(mixed), [])  # three attempts are below the threshold of four
        by_url = [{**w, "pr": {**self.NOTHING, "url": "https://github.com/acme/web/pull/7"}} for w in finished(4)]
        self.assertEqual(self.attempts(by_url), [])


if __name__ == "__main__":
    unittest.main()
