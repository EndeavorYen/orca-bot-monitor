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
            if k in ("aria-label", "title", "data-tip") and v:
                self.chunks.append(v)

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.chunks.append(data)


class OutsideSpinCollector(TextCollector):
    """Visible text of everything except the places that show spinning idle on purpose: the spinning section, the
    sentence in the answer, the flag on a team button, and the bot panels."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
    SPIN = {"spinnote", "spinflag", "botpanel"}

    def __init__(self):
        super().__init__()
        self.stack, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            if not self.hidden:
                super().handle_starttag(tag, attrs)
            return
        a = dict(attrs)
        spin = a.get("id") == "sec-spin" or bool(self.SPIN & set((a.get("class") or "").split()))
        self.stack.append(spin)
        self.hidden += spin
        if not self.hidden:
            super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.VOID or not self.stack:
            return
        was_hidden = self.hidden
        self.hidden -= self.stack.pop()
        if not was_hidden:
            super().handle_endtag(tag)

    def handle_data(self, data):
        if not self.hidden:
            super().handle_data(data)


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
            with open(local, "w", encoding="utf-8") as fh:
                json.dump(sentinel, fh)
            out = os.path.join(tmp, "page.html")
            boom = mock.Mock(side_effect=AssertionError("demo mode must not call Orca"))
            with mock.patch.object(config_mod, "default_config_path", return_value=local), \
                    mock.patch("botmonitor.source.subprocess.run", boom), \
                    mock.patch.object(monitor, "collect", boom):
                self.assertEqual(monitor.main(["--demo", "--out", out, *extra]), 0)
            with open(out, encoding="utf-8") as fh:
                return fh.read()

    def waiting_fixture(self):
        snap = load_demo()
        for bot_items in snap["items"].values():
            for i in bot_items:
                if i["status"] in ("planned", "in_progress", "needs_you"):
                    i["status"] = "done"
        path = os.path.join(tempfile.mkdtemp(), "fixture.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(snap, fh)
        return path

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
        allowed |= {"task", "schedule", "UTC"}
        for extra in ([], ["--redact"], ["--lang", "zh-TW"]):
            collector = TextCollector()
            collector.feed(self.render(*extra))
            text = "\n".join(collector.chunks)
            unknown = sorted(words(text) - allowed)
            self.assertEqual(unknown, [], f"words not from the fixture or UI strings ({extra})")
            self.assertEqual(scan_text(text), [], f"private-looking data in demo page ({extra})")

    def test_inbox_sections_in_order(self):
        # Answer, cards, then the folded sections and the footer; the old Report
        # sections (For you table, waiting-on bars, Trend, Each bot, FYI, the long
        # explanation) and the tab bar are gone.
        page = self.render("--lang", "zh-TW")
        order = ['id="answer"', 'class="acts"', 'id="sec-attention"', 'id="sec-done"', 'id="sec-team"', 'class="foot"']
        pos = [page.index(k) for k in order]
        self.assertEqual(pos, sorted(pos))
        for gone in ('role="tablist"', 'class="headline"', 'id="sec-act"', 'id="sec-blockers"', 'id="sec-trend"',
                     'id="sec-overview"', 'id="sec-info"', 'id="sec-how"', 'class="stackbar"'):
            self.assertNotIn(gone, page, gone)

    def test_plain_words_in_chinese_page(self):
        page = self.render("--lang", "zh-TW")
        collector = TextCollector()
        collector.feed(page)
        text = "\n".join(collector.chunks)
        for word in ("worker", "dispatch", "precheck", "item", "動靜", "放著沒動", "等太久", "排程失敗"):
            self.assertNotIn(word, text, word)
        for phrase in ("有 3 件事要你處理", "要留意（5）", "今天完成（2）", "團隊", "催 Rigel：複製指令", "解除卡住：複製給 Lyra 的指令", "複製「打開對話」指令", "時間軸"):
            self.assertIn(phrase, text, phrase)
        # "空轉" is the owner's own word for spinning idle. It belongs in the spinning section, the sentence under the
        # answer, the flag on a team button and the bot panels, and nowhere else (not in the cards, the lists, the
        # footer, the header, Office or the timeline).
        self.assertIn("空轉", text)
        outside = OutsideSpinCollector()
        outside.feed(page)
        rest = "\n".join(outside.chunks)
        self.assertNotIn("空轉", rest)
        self.assertIn("要你處理", rest)  # the collector still reads the rest of the page

    def test_cards_list_what_needs_you_oldest_first(self):
        page = self.render()
        cards = page[page.index('class="acts"'):page.index('id="sec-attention"')]
        pos = [cards.index(ref) for ref in ("task 153", "task 154", "task 127")]
        self.assertEqual(pos, sorted(pos))
        self.assertIn("Lyra → Nova", cards)
        self.assertEqual(cards.count('class="act-card'), 3)
        self.assertEqual(cards.count('class="act-card first"'), 1)
        self.assertLess(cards.index('class="act-card first"'), pos[0])

    def test_office_shows_each_bot_once(self):
        page = self.render()
        office = page[page.index('id="panel-office"'):page.index('id="panel-timeline"')]
        for name in ("Nova", "Atlas", "Lyra"):
            seen = office.count(f'class="plate"><b>{name}</b>') + office.count(f"<figcaption>{name}</figcaption>")
            self.assertEqual(seen, 1, name)
        self.assertEqual(office.count("desk pose-hand_raised lv-act"), 3)
        self.assertNotIn("pose-coffee", office)
        self.assertIn("pose-waiting", self.render("--fixture", self.waiting_fixture()))

    def test_timeline_hides_skipped_checks_by_default(self):
        page = self.render()
        self.assertIn('id="show-skipped"', page)
        self.assertNotIn('id="show-skipped" checked', page)

    def test_page_is_self_contained(self):
        page = self.render()
        self.assertNotRegex(page, r"<(?:script|link|img)[^>]+(?:src|href)=")
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        for view in ('id="inbox"', 'id="history"', 'id="office"'):
            self.assertIn(view, page)
        # Office is an easter egg (?view=office): nothing on the page links to it.
        self.assertNotRegex(page, r'href="[^"]*view=office')


if __name__ == "__main__":
    unittest.main()
