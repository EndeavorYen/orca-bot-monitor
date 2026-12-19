import html.parser
import json
import os
import re
import tempfile
import unittest
from unittest import mock

import monitor
from botmonitor import config as config_mod
from botmonitor.i18n import STRINGS
from botmonitor.source import load_demo
from scripts.privacy_check import scan_text


class TextCollector(html.parser.HTMLParser):
    """Visible text plus aria-label/title attributes; skips <style>/<script>."""

    def __init__(self):
        super().__init__()
        self.chunks, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self._skip += 1
        for k, v in attrs:
            if k in ("aria-label", "title") and v:
                self.chunks.append(v)

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.chunks.append(data)


def words(text):
    return set(re.findall(r"[A-Za-z]{3,}", text))


def fixture_strings(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from fixture_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from fixture_strings(v)
    elif isinstance(obj, str):
        yield obj


class DemoOutputTests(unittest.TestCase):
    def render(self, *extra):
        sentinel = {"bots": ["SentinelBotName"], "title": "SentinelTitle"}
        with tempfile.TemporaryDirectory() as tmp:
            local = os.path.join(tmp, "config.local.json")
            with open(local, "w") as fh:
                json.dump(sentinel, fh)
            out = os.path.join(tmp, "page.html")
            boom = mock.Mock(side_effect=AssertionError("demo mode must not call Orca"))
            with mock.patch.object(config_mod, "default_config_path", return_value=local), \
                    mock.patch("botmonitor.source.subprocess.run", boom), \
                    mock.patch.object(monitor, "collect", boom):
                self.assertEqual(monitor.main(["--demo", "--out", out, *extra]), 0)
            with open(out, encoding="utf-8") as fh:
                return fh.read()

    def test_demo_ignores_local_config_and_orca(self):
        page = self.render()
        self.assertNotIn("Sentinel", page)

    def test_demo_text_comes_only_from_fixture_and_ui_strings(self):
        allowed = set()
        for s in fixture_strings(load_demo()):
            allowed |= words(s)
        for table in STRINGS.values():
            for s in table.values():
                allowed |= words(s)
        allowed |= {"worker", "item", "schedule", "UTC"}
        for extra in ([], ["--redact"], ["--lang", "zh-TW"]):
            collector = TextCollector()
            collector.feed(self.render(*extra))
            text = "\n".join(collector.chunks)
            unknown = sorted(words(text) - allowed)
            self.assertEqual(unknown, [], f"words not from the fixture or UI strings ({extra})")
            self.assertEqual(scan_text(text), [], f"private-looking data in demo page ({extra})")

    def test_page_is_self_contained(self):
        page = self.render()
        self.assertNotRegex(page, r"<(?:script|link|img)[^>]+(?:src|href)=")
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        for view in ("panel-report", "panel-office", "panel-timeline"):
            self.assertIn(view, page)


if __name__ == "__main__":
    unittest.main()
