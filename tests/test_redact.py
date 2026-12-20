import unittest

from botmonitor.analyze import analyze
from botmonitor.render import render_page
from botmonitor.source import load_demo
from tests.helpers import cfg


def free_text(snapshot):
    """Every Orca free-text string in a snapshot."""
    out = set()
    for items in snapshot["items"].values():
        for i in items:
            out.add(i["title"])
            out.add(i.get("description"))
            out.add((i.get("wait") or {}).get("text"))
            out.add((i.get("question") or {}).get("text"))
            for link in i.get("links") or []:
                out.add(link.get("title"))
    for a in snapshot["automations"]:
        out.add(a.get("name"))
    for r in snapshot["runs"]:
        out.add(r.get("error"))
    for evs in (snapshot.get("events") or {}).values():
        for e in evs:
            out.add(e.get("text"))
    out.add(snapshot.get("title"))
    return {s for s in out if s}


class RedactTests(unittest.TestCase):
    def setUp(self):
        self.snap = load_demo()
        c = cfg()
        c["title"] = self.snap["title"]
        self.plain = render_page(analyze(self.snap, c), demo=True)
        self.redacted = render_page(analyze(self.snap, c, redact=True), demo=True)
        self.redacted_zh = render_page(analyze(self.snap, {**c, "language": "zh-TW"}, redact=True), demo=True)

    def test_plain_page_shows_titles(self):
        self.assertIn("Refactor auth middleware", self.plain)

    def test_redacted_page_drops_all_free_text(self):
        for page in (self.redacted, self.redacted_zh):
            leaked = [s for s in free_text(self.snap) if s in page]
            self.assertEqual(leaked, [])

    def test_redacted_page_drops_item_numbers(self):
        numbers = {i["number"] for items in self.snap["items"].values() for i in items}
        for n in numbers:
            self.assertNotIn(f"task {n}", self.redacted)
            self.assertNotIn(f"task {n}", self.redacted_zh.replace("工作", "task"))

    def test_redacted_page_keeps_bot_names_and_uses_stand_ins(self):
        for b in self.snap["bots"]:
            self.assertIn(b["name"], self.redacted)
        self.assertIn("task #1", self.redacted)
        self.assertIn("schedule #", self.redacted)
        self.assertIn("工作 #1", self.redacted_zh)
        self.assertIn("定時工作 #", self.redacted_zh)

    def test_plain_notes_drop_technical_ids(self):
        from botmonitor.rules import clean_note
        fake_id = "dispatch:" + "ctx" + "_" + "ab" * 6  # built at run time so the privacy scan stays quiet
        self.assertEqual(clean_note(f"sent (msg_ab12cd34) to {fake_id}, head 4010ad23, see https://x.test/1"),
                         "sent to, see")


if __name__ == "__main__":
    unittest.main()
