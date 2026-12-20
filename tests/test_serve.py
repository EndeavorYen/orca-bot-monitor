import html
import json
import re
import threading
import time
import unittest
import urllib.error
import urllib.request

import monitor
from botmonitor import serve
from botmonitor.render import render_waiting_page

LIVE = {"poll": 10, "ttl": 30}


class FakeClock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class Builder:
    """Counts reads; fails while ``fail`` is set."""

    def __init__(self):
        self.calls = 0
        self.fail = None

    def __call__(self):
        self.calls += 1
        if self.fail:
            raise RuntimeError(self.fail)
        return f"<html>page {self.calls}</html>"


class PageCacheTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.build = Builder()
        self.cache = serve.PageCache(self.build, ttl=30, clock=self.clock)

    def test_reuses_one_read_within_ttl(self):
        for _ in range(30):
            state = self.cache.get()
            self.clock.t += 0.9
        self.assertEqual(self.build.calls, 1)
        self.assertEqual(state["version"], 1)
        self.assertEqual(state["fetched_at"], 1_000_000)

    def test_reads_again_after_ttl(self):
        self.cache.get()
        self.clock.t += 29.9
        self.cache.get()
        self.assertEqual(self.build.calls, 1)
        self.clock.t += 0.1
        state = self.cache.get()
        self.assertEqual(self.build.calls, 2)
        self.assertEqual(state["version"], 2)
        self.assertEqual(self.cache.page, "<html>page 2</html>")
        self.assertEqual(state["fetched_at"], 1_030_000)

    def test_failure_keeps_last_good_page_and_reports_error(self):
        self.cache.get()
        self.build.fail = "orca exited with status 1"
        self.clock.t += 31
        state = self.cache.get()
        self.assertEqual(self.cache.page, "<html>page 1</html>")
        self.assertEqual(state["version"], 1)
        self.assertEqual(state["fetched_at"], 1_000_000)
        self.assertEqual(state["error"], "orca exited with status 1")
        self.assertEqual(state["error_at"], 1_031_000)

    def test_failed_reads_are_rate_limited_too(self):
        self.build.fail = "boom"
        for _ in range(20):
            self.cache.get()
            self.clock.t += 1
        self.assertEqual(self.build.calls, 1)
        self.assertIsNone(self.cache.page)
        self.clock.t += 10
        self.cache.get()
        self.assertEqual(self.build.calls, 2)

    def test_recovery_clears_error(self):
        self.build.fail = "boom"
        self.cache.get()
        self.build.fail = None
        self.clock.t += 30
        state = self.cache.get()
        self.assertIsNone(state["error"])
        self.assertEqual(self.cache.page, "<html>page 2</html>")

    def test_concurrent_requests_share_one_read(self):
        calls = []

        def slow():
            calls.append(1)
            time.sleep(0.2)
            return "<html>ok</html>"

        cache = serve.PageCache(slow, ttl=30)
        threads = [threading.Thread(target=cache.get) for _ in range(12)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual(cache.page, "<html>ok</html>")


def demo_args(**kw):
    opts = dict(demo=True, config=None, fixture=None, lang=None, dump_snapshot=None, redact=False, refresh=None)
    opts.update(kw)
    return monitor.argparse.Namespace(**opts)


class ServerTest(unittest.TestCase):
    """Real HTTP server on a free port with the demo page; Orca is never called."""

    def start(self, build, ttl=30):
        self.cache = serve.PageCache(build, ttl=ttl)
        waiting = render_waiting_page("en", None, LIVE)
        self.server = serve.make_server(self.cache, waiting, port=0)
        self.port = self.server.server_address[1]
        th = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path, host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        if host:
            req.add_header("Host", host)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.headers, resp.read().decode("utf-8")

    def test_binds_loopback_only(self):
        self.start(Builder())
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_page_and_data_use_one_cache(self):
        reads = []

        def build():
            reads.append(1)
            return monitor.build(demo_args(), live=LIVE)[1]

        self.start(build)
        status, headers, page = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers["Cache-Control"])
        self.assertNotIn('http-equiv="refresh"', page)
        for panel in ("inbox", "panel-office", "panel-timeline"):  # the parts live mode swaps in
            self.assertIn(f'id="{panel}"', page)
        state = json.loads(html.unescape(re.search(r'id="live"[^>]*data-state="([^"]*)"', page).group(1)))
        self.assertEqual(state["version"], 1)
        self.assertIsNone(state["error"])
        self.assertLessEqual(abs(state["now"] - state["fetched_at"]), 5000)

        _, _, body = self.get("/data?have=0")
        data = json.loads(body)
        self.assertIn('id="panel-office"', data["html"])
        _, _, body = self.get("/data?have=1")
        self.assertNotIn("html", json.loads(body))  # nothing new: no page sent
        for _ in range(5):  # several tabs polling
            self.get("/data?have=1")
        self.assertEqual(len(reads), 1)

    def test_failed_read_serves_last_page_with_error(self):
        build = Builder()
        self.start(build, ttl=0)
        self.get("/")
        build.fail = "cannot reach orca"
        _, _, page = self.get("/")
        self.assertIn("page 1", page)
        _, _, body = self.get("/data?have=1")
        data = json.loads(body)
        self.assertEqual(data["error"], "cannot reach orca")
        self.assertEqual(data["version"], 1)

    def test_waiting_page_until_first_success(self):
        build = Builder()
        build.fail = "orca not found"
        self.start(build, ttl=0)
        status, _, page = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn('id="live"', page)
        self.assertIn("orca not found", html.unescape(page))
        data = json.loads(self.get("/data")[2])
        self.assertNotIn("html", data)
        build.fail = None
        data = json.loads(self.get("/data")[2])
        self.assertIn("html", data)

    def test_rejects_other_host_headers(self):
        self.start(Builder())
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/", host="evil.example:%d" % self.port)
        self.assertEqual(ctx.exception.code, 403)
        self.assertEqual(self.get("/", host=f"localhost:{self.port}")[0], 200)

    def test_taken_port_raises(self):
        self.start(Builder())
        with self.assertRaises(OSError):
            serve.make_server(self.cache, "", port=self.port)


class StaticModeTest(unittest.TestCase):
    def test_static_page_keeps_meta_refresh_and_has_no_live_bar(self):
        _, page = monitor.build(demo_args())
        self.assertIn('http-equiv="refresh" content="300"', page)
        self.assertNotIn('id="live"', page)

    def test_live_page_strings_in_both_languages(self):
        # Only the freshness line; the engineering note about read limits was dropped (PR-2 review).
        for lang, word, gone in (("en", "Reading Orca…", "Orca is read at most once"), ("zh-TW", "正在讀取 Orca…", "Orca 最多每")):
            _, page = monitor.build(demo_args(lang=lang), live=LIVE)
            self.assertIn(word, page)
            self.assertNotIn(gone, page)
            self.assertIn('data-state=""', page)


if __name__ == "__main__":
    unittest.main()
