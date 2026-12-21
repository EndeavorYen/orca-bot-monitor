"""``monitor.py --json``: the inbox for other front ends (the Orca plugin spike).

It must say exactly what the page says (same cards, order and words), so a
front end only picks a language and draws; the rules stay in Python.
"""
import io
import json
import re
import unittest
from unittest import mock

import monitor
from botmonitor.analyze import analyze
from botmonitor.render import inbox_view, render_page
from botmonitor.source import OrcaError, load_demo
from tests.helpers import cfg, snap
from tests.test_inbox import inbox
from tests.test_redact import free_text

LANGS = ("en", "zh-TW")


class FakeStdout(io.StringIO):
    def __init__(self):
        super().__init__()
        self.buffer = io.BytesIO()


def run_json(*extra, collect=None):
    out = FakeStdout()
    boom = mock.Mock(side_effect=AssertionError("demo mode must not call Orca"))
    with mock.patch("botmonitor.source.subprocess.run", boom), \
            mock.patch.object(monitor, "collect", collect or boom), mock.patch("sys.stdout", out):
        code = monitor.main(list(extra))
    return code, json.loads(out.buffer.getvalue().decode("utf-8"))


class InboxJson(unittest.TestCase):
    def test_demo_matches_the_page(self):
        code, data = run_json("--demo", "--json")
        self.assertEqual(code, 0)
        self.assertTrue(data["ok"])
        view = data["inbox"]
        self.assertEqual(view["schema"], 1)
        self.assertEqual(view["count"], len(view["cards"]))
        self.assertGreater(view["count"], 0)
        model = analyze(load_demo(), cfg())
        for lang in LANGS:
            page = inbox(render_page(model, lang=lang))
            text = view["text"][lang]
            self.assertEqual(len(text["cards"]), view["count"])
            self.assertIn(f'<h1 id="answer">{text["answer"]}</h1>', page)
            titles = re.findall(r'<span class="title">(.*?) <span class="who">', page)
            self.assertEqual([c["ref"] + (" · " + c["title"] if c["title"] else "") for c in text["cards"]], titles)
            self.assertEqual(page.count('class="act-card'), view["count"])
        self.assertEqual(view["text"]["en"]["answer"], "3 things need you")
        self.assertEqual(view["text"]["zh-TW"]["answer"], "有 3 件事要你處理")
        for c in view["cards"]:
            self.assertIn(c["verb"], ("answer", "nudge", "unblock"))
            self.assertIsInstance(c["since"], int)
            self.assertIn(c["action"], ("copy_chat", "copy_message"))  # the demo has no links
            self.assertRegex(c["command"] or "", r"^orca (bot chats open [A-Za-z0-9-]+ --bot [A-Za-z]+ --focus|orchestration send --to bot:[A-Za-z]+ --item \d+ .* --body <your message>)$")

    def test_sections_match_the_page(self):
        model = analyze(load_demo(), cfg())
        view = inbox_view(model)
        self.assertIsNone(view["spinning"])  # extension point until the page shows spinning bots
        for lang in LANGS:
            page = inbox(render_page(model, lang=lang))
            text = view["text"][lang]
            for key in ("attention", "done"):
                self.assertIn(f'<summary>{text["sections"][key]}</summary>', page)
            self.assertIn(f'<summary>{text["sections"]["team"]}</summary>', page)
            fold = lambda key: page[page.index(f'id="sec-{key}"'):].split("</details>")[0]
            rows = re.findall(r'<li><span class="t"><b>([^<]*)</b> · (.*?)(?:<small>|</span>)', fold("attention"))
            self.assertEqual([(c["bot"], t["ref"] + (" · " + t["title"] if t["title"] else ""))
                              for c, t in zip(view["attention"], text["attention"])], rows)
            done = re.findall(r'<li><span class="t"><b>([^<]*)</b> · (.*?)</span>', fold("done"))
            self.assertEqual([(c["bot"], t["ref"] + (" · " + t["title"] if t["title"] else ""))
                              for c, t in zip(view["done_today"], text["done_today"])], done)
            names = re.findall(r'<span class="nm"><b>([^<]*)</b> <span class="st st-([a-z]+)">([^<]*)</span>', fold("team"))
            self.assertEqual([(b["name"], b["state"], t["state_label"]) for b, t in zip(view["team"], text["team"])], names)
            for key in ("attention", "done_today", "team"):
                self.assertEqual(len(view[key]), len(text[key]), key)
        self.assertEqual((len(view["attention"]), len(view["done_today"]), len(view["team"])), (5, 2, 8))

    def test_nothing_needs_you(self):
        view = inbox_view(analyze(snap([]), cfg()))
        self.assertEqual(view["count"], 0)
        self.assertEqual(view["cards"], [])
        self.assertEqual(view["text"]["en"]["answer"], "Nothing needs you")
        self.assertEqual(view["text"]["zh-TW"]["answer"], "沒有要你處理的事")

    def test_redacted_has_no_link_command_or_free_text(self):
        code, data = run_json("--demo", "--json", "--redact")
        self.assertEqual(code, 0)
        view = data["inbox"]
        self.assertTrue(view["redacted"])
        self.assertEqual({(c["link"], c["command"]) for c in view["cards"]}, {(None, None)})
        blob = json.dumps(view, ensure_ascii=False)
        self.assertEqual([x for x in free_text(load_demo()) if x in blob], [])

    def test_orca_error_is_json_and_exit_2(self):
        code, data = run_json("--json", collect=mock.Mock(side_effect=OrcaError("orca not found")))
        self.assertEqual(code, 2)
        self.assertEqual(data, {"ok": False, "error": "orca not found"})

    def test_any_exception_is_json_and_exit_2(self):
        code, data = run_json("--json", collect=mock.Mock(side_effect=KeyError("items")))
        self.assertEqual(code, 2)
        self.assertEqual(data, {"ok": False, "error": "KeyError: 'items'"})

    def test_json_with_serve_is_refused(self):
        err = io.StringIO()
        with mock.patch("sys.stderr", err), self.assertRaises(SystemExit) as stop:
            monitor.main(["--json", "--serve"])
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("cannot be combined with --serve", err.getvalue())

    def test_writes_no_page(self):
        with mock.patch.object(monitor, "write_atomic") as write:
            run_json("--demo", "--json")
        write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
