"""PR-4: the spinning section on the main page and the per-bot panel (presentation only).

The rules that decide what is spinning are tested in test_history.py, the
signals in test_signals.py. Here: what the page says about them, in both
languages, and how the panel behaves in a real browser (observe only, needs
``MONITOR_BROWSER_CHECK=1`` and Playwright).
"""
import copy
import datetime
import html
import json
import os
import re
import tempfile
import threading
import unittest

import monitor
from botmonitor import serve
from botmonitor.analyze import analyze
from botmonitor.i18n import Ref, strings
from botmonitor.render import human_span, render_page, render_waiting_page
from botmonitor.source import load_demo
from tests.helpers import H, NOW, cfg, ev, item, snap, worker
from tests.test_demo_output import fixture_strings, words
from tests.test_i18n import LIVE, visible_text
from tests.test_inbox import inbox, page_for
from tests.test_redact import free_text

LANGS = ("en", "zh-TW")
AUTOS = [{"id": "a1", "name": "Sweep", "enabled": True, "bot": {"botId": "b1"}},
         {"id": "a2", "name": "Digest", "enabled": True, "bot": {"botId": "b2"}},
         {"id": "a3", "name": "Ping", "enabled": True, "bot": {"botId": "b9"}}]


def run(status, at_h, auto, error=None):
    return {"automationId": auto, "scheduledFor": NOW - int(at_h * H), "status": status, "error": error}


def finished(n, first_h=40, step_h=5):
    return [worker("completed", first_h - k * step_h, first_h - k * step_h - 1) for k in range(n)]


def closed(n, status, closed_h, created_h, links=(), **extra):
    i = item(n, status, closed_h, links=links, **extra)
    i["createdAt"] = NOW - int(created_h * H)
    i["closedAt"] = NOW - int(closed_h * H)
    return i


def pr_link(ref, state="merged"):
    return {"kind": "pr", "ref": ref, "pr": {"ref": ref, "state": state}}


def many_done(first, count, repo):
    return [closed(first + k, "done", 20 + k, 40 + k, links=[pr_link(f"acme/{repo}#{first + k}", "merged")],
                   title=f"Finished {first + k}") for k in range(count)]


def spin_world():
    """Every kind of bot the panel and the spinning section have to show.

    Atlas S1 + S2 (one schedule), Vega S1 with no task at all, Juno S3, Rigel S3
    that restarted at a status change, Mira S3 that restarted at an owner reply,
    Lyra quiet for 100 h (nothing spinning), Nova 31 closed tasks, Kai 33. Zed (one wake-up) and Pip (one
    finished helper) only spin when the thresholds are 1.
    """
    atlas = [item(1, "planned", 30, title="Quiet plan", doneMeans="Plan is signed off")]
    runs = ([run("completed", h, "a1") for h in (14, 20, 22)]
            + [run("dispatch_failed", h, "a1", error="Agent did not respond") for h in (1, 3, 5)]
            + [run("completed", h, "a2") for h in (2, 8, 14)] + [run("completed", 3, "a3")])
    juno = [item(10, "in_progress", 1, links=finished(4), title="Port the exporter", doneMeans="Exports match golden files")]
    rigel = [item(20, "in_progress", 1, links=finished(4), title="Slow query")]
    mira = [item(30, "in_progress", 1, links=finished(4, first_h=40) + [worker("completed", 6, 5)], title="Docs sweep")]
    lyra = [item(90, "planned", 100, title="Old idea")]
    nova = many_done(200, 28, "api") + [closed(300, "canceled", 5, 9, title="Try the old parser",
                                              closeNote="superseded by the importer")]
    nova.append(closed(301, "done", 6, 10, title="Odd state", links=[pr_link("acme/web#9", "weird")]))
    nova.append(closed(302, "done", 7, 11, title="Closed PR", links=[pr_link("acme/web#10", "closed")]))
    kai = many_done(400, 33, "docs")
    zed = []   # one wake-up only: spinning just when the threshold is 1
    pip = [item(40, "in_progress", 1, links=[worker("completed", 10, 9)], title="One try")]
    events = {"u20": [ev("e1", "status", 45, to="in_progress", frm="planned")],
              "u30": [ev("e2", "commented", 42, actor="owner", text="go")]}
    s = snap(atlas, runs=runs, automations=AUTOS, events=events,
             others={"Vega": [], "Juno": juno, "Rigel": rigel, "Mira": mira, "Lyra": lyra, "Nova": nova, "Kai": kai,
                     "Zed": zed, "Pip": pip})
    for b in s["bots"]:
        b["purpose"] = {"Atlas": "Owns the plan", "Vega": "Sends the digest", "Juno": "Keeps the exporter fast",
                        "Rigel": "Fixes slow queries", "Mira": "Maintains the docs"}.get(b["name"])
    return s


def spin_snapshots():
    """For the "no unused string" check: worlds that reach every spinning / panel wording."""
    yield spin_world(), cfg()
    yield spin_world(), cfg(spin_runs=1, spin_failures=1, spin_attempts=1)  # the singular forms
    one_open = snap([item(1, "needs_you", 3, question={"text": "pick"})])
    one_open["bots"][0]["paused"] = True
    yield one_open, cfg()


def panel_html(page, name):
    """The hidden panel of one bot."""
    chunks = page.split('<section class="botpanel"')[1:]
    for chunk in chunks:
        if f'data-panel-for="{name}"' in chunk.split(">", 1)[0]:
            return chunk.split('<section class="botpanel"')[0].split('<div class="scrim"')[0]
    raise AssertionError(f"no panel for {name}")


def answer_html(page):
    return page[page.index('<section class="answer'):page.index("</section>", page.index('<section class="answer'))]


def spin_html(page):
    a = page.index('id="sec-spin"')
    return page[a:page.index("</details>", a)]


def build(s, c=None, lang="en", redact=False, **kw):
    return render_page(analyze(s, c or cfg(), redact=redact), lang=lang, **kw)


class SpinSectionTest(unittest.TestCase):
    def test_nothing_spinning_means_no_section_and_no_sentence(self):
        quiet = snap([item(1, "needs_you", 3), item(2, "in_progress", 0.5)])
        for lang in LANGS:
            page = page_for(quiet, lang=lang)
            self.assertNotIn('id="sec-spin"', page)
            self.assertNotIn('class="spinnote"', page)
            self.assertNotIn("🌀", inbox(page).split('<div class="scrim"')[0])  # nothing outside the (hidden) panels
            text = visible_text(answer_html(page))
            self.assertNotIn("spinning", text.lower() if lang == "en" else text)
            self.assertNotIn("空轉", text)

    def test_demo_row_is_plain_words_with_a_button(self):
        page = render_page(analyze(load_demo(), cfg()))
        spin = spin_html(page)
        self.assertRegex(page, r'</ol><details class="fold spin" id="sec-spin" open>')  # right under the cards, open
        self.assertIn("Spinning idle (1)", spin)
        self.assertIn("The same failure keeps repeating", spin)
        self.assertIn("<b>Orion</b> · Nightly export check", spin)
        self.assertIn("Failed 3 times in a row, the latest 4 hours ago.", spin)
        self.assertIn("Evidence: the last 3 runs all failed, latest error: Agent did not respond before the timeout", spin)
        self.assertIn('data-bot="Orion"', spin)
        self.assertIn("History · direction →", spin)
        text = visible_text(spin)
        for code in ("S1", "S2", "S3", "dispatch_failed"):
            self.assertNotIn(code, text)
        self.assertLess(page.index('id="sec-spin"'), page.index('id="sec-attention"'))

    def test_demo_row_in_chinese(self):
        page = render_page(analyze(load_demo(), cfg()), lang="zh-TW")
        spin = spin_html(page)
        for text in ("空轉（1）", "同樣的失敗一再重複", "連續失敗 3 次，最近一次在 4 小時前。", "歷史・方向 →", "依據：最近 3 次執行全部失敗"):
            self.assertIn(text, spin)

    def test_answer_subline_counts_bots_with_count_forms(self):
        demo = render_page(analyze(load_demo(), cfg()))
        self.assertIn('<span aria-hidden="true">🌀</span> 1 bot spinning</span>', answer_html(demo))
        self.assertIn("有 1 個 bot 在空轉", answer_html(render_page(analyze(load_demo(), cfg()), lang="zh-TW")))
        world = build(spin_world())
        # Atlas has two rules but is one bot: 5 bots, 6 rows.
        self.assertIn("5 bots spinning", answer_html(world))
        self.assertIn("Spinning idle (6)", spin_html(world))
        self.assertIn("有 5 個 bot 在空轉", answer_html(build(spin_world(), lang="zh-TW")))

    def test_calm_page_still_says_it_when_a_bot_spins(self):
        page = build(spin_world())
        self.assertIn('class="answer calm"', page)
        self.assertIn("5 bots spinning", answer_html(page))

    def test_each_rule_names_what_it_spins_on(self):
        spin = html.unescape(spin_html(build(spin_world())))
        self.assertIn("The schedule keeps waking it, but nothing changes", spin)
        self.assertIn("Helpers keep retrying with no progress", spin)
        self.assertIn("<b>Atlas</b> · Sweep", spin)
        self.assertIn("<b>Vega</b> · Digest", spin)
        self.assertIn("<b>Juno</b> · task 10 · Port the exporter", spin)
        self.assertIn("Woke a helper 3 times in the last 24 hours, and none of Vega's tasks changed.", spin)
        self.assertIn("4 helpers tried this in the last 2 days and none left a PR. The task status never changed.", spin)
        self.assertIn("Counting started when you last replied.", spin)
        self.assertIn("Counting started at the last status change.", spin)
        self.assertIn("no change recorded on its tasks", spin)
        self.assertIn("last change on its tasks 30 hours ago", spin)
        for bot in ("Atlas", "Vega", "Juno", "Rigel", "Mira"):
            self.assertIn(f'data-bot="{bot}"', spin)
        self.assertEqual(spin.count('class="linkbtn"'), 6)

    def test_singular_forms(self):
        spin = spin_html(build(spin_world(), cfg(spin_runs=1, spin_failures=1, spin_attempts=1)))
        self.assertIn("The last run failed 1 hour ago.", spin)
        self.assertIn("Woke a helper 1 time in the last 24 hours", spin)
        self.assertIn("1 wake-up in the last 24 hours", spin)
        self.assertIn("1 helper tried this", spin)
        self.assertIn("the last run failed", spin)

    def test_oldest_first(self):
        spin = spin_html(build(spin_world()))
        starts = re.findall(r'data-spin="(S\d:\w+)"', spin)
        # S3 tries began 40 h ago, the S1 window 24 h ago, the S2 streak 5 h ago.
        self.assertEqual(starts, ["S3:Juno", "S3:Mira", "S3:Rigel", "S1:Atlas", "S1:Vega", "S2:Atlas"])

    def test_section_can_be_folded_and_is_one_element(self):
        page = render_page(analyze(load_demo(), cfg()), live=LIVE)
        self.assertEqual(page.count('id="sec-spin"'), 1)
        self.assertRegex(page, r'<details class="fold spin" id="sec-spin" open><summary>')


class TeamTest(unittest.TestCase):
    def test_every_bot_is_a_button_with_status_in_words(self):
        page = render_page(analyze(load_demo(), cfg()))
        team = page[page.index('id="sec-team"'):page.index("</details>", page.index('id="sec-team"'))]
        self.assertIn('id="sec-team" open>', page[page.index('id="sec-team"'):][:30])
        names = re.findall(r'<button type="button" class="bot" data-bot="([^"]+)"', team)
        self.assertEqual(sorted(names), sorted(b["name"] for b in load_demo()["bots"]))
        self.assertIn('<span class="st st-act">Needs you</span>', team)
        self.assertIn("Working on: Speed up nightly export", team)
        self.assertEqual(team.count("History · direction →"), 8)
        self.assertEqual(team.count("spinflag"), 1)
        self.assertRegex(team, r'data-bot="Orion"[^>]*>.*?spinflag')

    def test_team_in_chinese(self):
        team = render_page(analyze(load_demo(), cfg()), lang="zh-TW")
        team = team[team.index('id="sec-team"'):]
        self.assertIn("要你處理", team)
        self.assertIn("🌀</span> 空轉中", team)
        self.assertIn("歷史・方向 →", team)


class HumanSpanTest(unittest.TestCase):
    CASES = [(0.01, "1 min", "1 分鐘"), (0.2, "12 min", "12 分鐘"), (1, "1 hour", "1 小時"), (1.4, "1 hour", "1 小時"),
             (40, "40 hours", "40 小時"), (47.6, "48 hours", "48 小時"), (48, "2 days", "2 天"),
             (6 * 24, "6 days", "6 天"), (59 * 24, "59 days", "59 天"), (60 * 24, "2 months", "2 個月"),
             (285.1 * 24, "9 months", "9 個月"), (729 * 24, "24 months", "24 個月"), (730 * 24, "2 years", "2 年"),
             (-5, "1 min", "1 分鐘")]

    def test_rounded_to_one_unit_in_both_languages(self):
        for hours, en, zh in self.CASES:
            self.assertEqual(human_span(hours, strings("en")), en, hours)
            self.assertEqual(human_span(hours, strings("zh-TW")), zh, hours)

    def test_285_days_reads_as_months_on_the_page(self):
        s = snap([item(1, "planned", 285.1 * 24, title="Ancient"), item(2, "needs_you", 3)])
        for lang, ago, why in (("en", "9 months ago", "Planned 9 months ago and not started"),
                               ("zh-TW", "9 個月前", "排了 9 個月還沒開始")):
            page = inbox(page_for(s, lang=lang))
            self.assertIn(ago, page)
            self.assertIn(why, page)
            self.assertNotRegex(page, r"\d+\.\d+ (?:days|d\b|h\b|hours|天|小時)")

    def test_no_decimal_durations_anywhere_in_the_inbox(self):
        for s in (load_demo(), spin_world()):
            for lang in LANGS:
                page = inbox(render_page(analyze(s, cfg()), lang=lang))
                self.assertNotRegex(page, r"\d+\.\d+ (?:days|d\b|h\b|hours|天|小時)", lang)


class PanelContentTest(unittest.TestCase):
    def demo_page(self, lang="en"):
        return render_page(analyze(load_demo(), cfg()), lang=lang)

    def test_one_hidden_dialog_per_bot(self):
        page = self.demo_page()
        panels = re.findall(r'<section class="botpanel" id="(bp-\d+)" data-panel-for="(\w+)" role="dialog" aria-modal="true" '
                            r'aria-labelledby="bp-\d+-h" tabindex="-1" hidden>', page)
        self.assertEqual(sorted(n for _, n in panels), sorted(b["name"] for b in load_demo()["bots"]))
        self.assertEqual(len({i for i, _ in panels}), 8)
        for pid, _ in panels:
            self.assertEqual(page.count(f'id="{pid}-h"'), 1)

    def test_orion_panel_en(self):
        orion = panel_html(self.demo_page(), "Orion")
        for text in ("Spin check", "The same failure keeps repeating", "Direction", "Keeps the data pipeline fast and healthy",
                     "task 120 · Speed up nightly export", "Nightly export finishes in under 20 minutes three nights in a row",
                     "Its last 4 finished tasks with a PR touched: acme/data-pipeline (3), acme/docs-site (1).",
                     "Last 14 days", "7 done, 1 canceled",
                     "PR acme/data-pipeline#88 · merged (as last seen by Orca)",
                     "PR acme/data-pipeline#80 · open (as last seen by Orca)",
                     "Canceled", "task 172 · Move export to the new cluster", "Reason: Owner: not this quarter",
                     "took 7 hours"):
            self.assertIn(text, orion)

    def test_orion_panel_zh(self):
        orion = panel_html(self.demo_page("zh-TW"), "Orion")
        for text in ("空轉檢查", "方向", "最近 14 天", "完成 7、取消 1", "取消", "原因：Owner: not this quarter",
                     "PR acme/data-pipeline#88 · 已合併（Orca 最後看到的狀態）", "花了 7 小時",
                     "最近完成且有 PR 的 4 件工作，動到：acme/data-pipeline (3)、acme/docs-site (1)。"):
            self.assertIn(text, orion)

    def test_not_spinning_says_why(self):
        demo = self.demo_page()
        self.assertIn("Not spinning: it is waiting on your answer.", panel_html(demo, "Vega"))
        self.assertIn("Not spinning: a helper is working on it right now.", panel_html(demo, "Atlas"))
        self.assertIn("Not spinning: it is waiting and a scheduled check is watching, you paused some of its work.",
                      panel_html(demo, "Mira"))
        self.assertIn("Not spinning: no rule matches.", panel_html(demo, "Nova"))
        zh = self.demo_page("zh-TW")
        self.assertIn("沒有空轉：它在等你回答。", panel_html(zh, "Vega"))
        self.assertIn("沒有空轉：沒有符合任何一條規則。", panel_html(zh, "Nova"))
        paused = snap([item(1, "needs_you", 3)])
        paused["bots"][0]["paused"] = True
        self.assertIn("Not spinning: the bot is paused.", panel_html(page_for(paused), "Atlas"))
        self.assertIn("沒有空轉：這個 bot 已暫停。", panel_html(page_for(paused, lang="zh-TW"), "Atlas"))

    def test_bot_without_history_says_so(self):
        s = snap([item(1, "in_progress", 1)])
        for lang, text in (("en", "No tasks finished or canceled in the last 14 days."),
                           ("zh-TW", "最近 14 天沒有完成或取消的工作。")):
            panel = panel_html(page_for(s, lang=lang), "Atlas")
            self.assertIn(text, panel)
            self.assertNotIn('class="rows hist"', panel)
        empty = panel_html(page_for(snap([])), "Atlas")
        self.assertIn("No tasks finished or canceled", empty)
        self.assertIn("Nothing in progress", empty)

    def test_missing_purpose_and_done_means_are_said_not_blank(self):
        panel = panel_html(page_for(snap([item(1, "in_progress", 1)])), "Atlas")
        self.assertEqual(panel.count("Not set in Orca"), 2)  # purpose and done means
        self.assertIn("No finished task with a PR yet, so there is no repo pattern.", panel)

    def test_long_history_is_cut_and_says_how_much(self):
        page = build(spin_world())
        self.assertIn("+1 older task not shown", panel_html(page, "Nova"))   # 31 rows, 30 shown
        self.assertIn("+3 older tasks not shown", panel_html(page, "Kai"))
        self.assertEqual(panel_html(page, "Kai").count('<span class="oc '), 30)
        zh = build(spin_world(), lang="zh-TW")
        self.assertIn("另有 3 件更早的沒有列出", panel_html(zh, "Kai"))

    def test_pr_state_is_labelled_and_unknown_states_pass_through(self):
        nova = panel_html(build(spin_world()), "Nova")
        self.assertIn("PR acme/web#10 · closed (as last seen by Orca)", nova)
        self.assertIn("PR acme/web#9 · weird (as last seen by Orca)", nova)

    def test_markup_in_names_is_escaped(self):
        s = snap([item(1, "in_progress", 1, title='<img src=x onerror=alert(1)> "quoted"')],
                 others={'Evil"><script>x</script>': []})
        page = page_for(s)
        self.assertNotIn("<script>x", page)
        self.assertNotIn("<img src=x", page)
        self.assertIn('data-bot="Evil&quot;&gt;&lt;script&gt;x&lt;/script&gt;"', page)
        self.assertIn('data-panel-for="Evil&quot;&gt;&lt;script&gt;x&lt;/script&gt;"', page)


class RedactPanelTest(unittest.TestCase):
    SECRETS = ("Owns the plan", "Plan is signed off", "Exports match golden files", "Port the exporter", "Quiet plan",
               "superseded by the importer", "Try the old parser", "Agent did not respond", "acme/", "Finished 2",
               "Sweep", "Digest", "Slow query", "Docs sweep")

    def test_spin_world_leaks_nothing_in_any_language(self):
        s = spin_world()
        for lang in LANGS + ("pseudo",):
            plain = build(s, lang=lang)
            self.assertIn("Port the exporter", plain)  # the fixture does reach an unredacted page
            page = build(s, lang=lang, redact=True)
            self.assertEqual([x for x in self.SECRETS if x in page], [], lang)

    def test_demo_panels_leak_nothing(self):
        demo = load_demo()
        secret = set(free_text(demo))
        for bot in demo["bots"]:
            secret.add(bot.get("purpose"))
        for items in demo["items"].values():
            for i in items:
                secret.update((i.get("doneMeans"), i.get("closeNote")))
                for link in i.get("links") or []:
                    secret.add(link.get("ref"))
                    secret.add(((link.get("pr") or {}).get("ref")))
        secret = {x for x in secret if x}
        self.assertIn("Keeps the data pipeline fast and healthy", secret)
        for lang in LANGS:
            page = render_page(analyze(demo, cfg(), redact=True), lang=lang, demo=True)
            self.assertEqual([x for x in sorted(secret) if x in page], [], lang)
            self.assertNotRegex(page, r"acme/|data-pipeline|docs-site|web-app")
            orion = panel_html(page, "Orion")
            self.assertIn("Hidden on a redacted page" if lang == "en" else "遮蔽模式不顯示", orion)
            self.assertIn("PR (hidden)" if lang == "en" else "PR （已隱藏）", orion)
            self.assertIn("repo #1" if lang == "en" else "repo #1", orion)

    def test_redacted_rows_name_only_stand_ins(self):
        spin = spin_html(build(spin_world(), redact=True))
        self.assertIn("task #", spin)
        self.assertIn("schedule #", spin)
        self.assertNotIn("Evidence: the last 3 runs all failed, latest error", spin)


class WholeNumbersTest(unittest.TestCase):
    def test_whitespace_in_a_task_number_is_trimmed(self):
        self.assertEqual(Ref("item_ref", " 12 "), "task 12")
        self.assertEqual(Ref("item_ref", "\t7\n").text(strings("zh-TW")), "工作 7")
        i = item(7, "needs_you", 3, question={"text": "pick"})
        i["number"] = " 7 "
        page = inbox(page_for(snap([i])))
        self.assertIn("task 7 · Task 7", page)
        self.assertNotIn("task  7", page)
        self.assertIn('data-copy="orca bot item show 7"', page)


class SameLinkTest(unittest.TestCase):
    def test_two_cards_for_one_pr_have_their_own_keys(self):
        link = [{"kind": "pr", "ref": "acme/web#7", "url": "https://example.test/acme/web/pull/7"}]
        s = snap([item(7, "needs_you", 5, links=link, question={"text": "a?"}),
                  item(8, "needs_you", 9, links=link, question={"text": "b?"})])
        page = inbox(page_for(s))
        keys = re.findall(r'<li class="act-card[^"]*" data-card="([^"]+)"', page)
        self.assertEqual(len(keys), 2)
        self.assertEqual(len(set(keys)), 2)
        self.assertEqual(page.count('href="https://example.test/acme/web/pull/7"'), 2)


class PseudoPanelTest(unittest.TestCase):
    def test_no_plain_english_with_spinning_and_panels(self):
        s = spin_world()
        allowed = set()
        for text in fixture_strings(s):
            allowed |= words(text)
        for text in fixture_strings(load_demo()):
            allowed |= words(text)
        allowed |= {"English", "README", "Atlas", "Vega", "Juno", "Rigel", "Mira", "Lyra", "Nova", "Kai", "Task", "task",
                    "acme", "api", "docs", "web", "weird", "merged", "closed", "open"}
        for redact in (False, True):
            for snapshot in (s, load_demo()):
                text = visible_text(build(snapshot, lang="pseudo", redact=redact))
                self.assertEqual(sorted(words(text) - allowed), [], redact)


# ---------------------------------------------------------------- the browser

def _static_pages(tmp, snapshots):
    """{name: file URL} for each (name, snapshot, lang)."""
    out = {}
    for name, s, lang in snapshots:
        path = os.path.join(tmp, name + ".html")
        model = analyze(s, cfg())
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(render_page(model, lang=lang, demo=True))
        out[name] = "file:///" + path.replace("\\", "/")
    return out


@unittest.skipUnless(os.environ.get("MONITOR_BROWSER_CHECK") == "1",
                     "observe only: set MONITOR_BROWSER_CHECK=1 with Playwright installed")
class SpinPanelBrowserTest(unittest.TestCase):
    """Not part of required CI (stdlib only). Needs ``pip install playwright`` and its Chromium."""

    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        demo = load_demo()
        cls.urls = _static_pages(cls.tmp.name, [("en", demo, "en"), ("zh", demo, "zh-TW"), ("pseudo", demo, "pseudo"),
                                                ("world", spin_world(), "en"), ("world-pseudo", spin_world(), "pseudo")])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def page(self, name, w=1366, h=768, hash_=""):
        pg = self.browser.new_page(viewport={"width": w, "height": h})
        self.addCleanup(pg.close)
        errors = []
        pg.on("pageerror", lambda exc: errors.append(str(exc)))
        pg.errors = errors
        pg.goto(self.urls[name] + hash_)
        return pg

    # --- first screen

    def test_spin_sentence_answer_and_first_button_on_the_first_screen(self):
        for name in ("en", "zh", "pseudo", "world"):
            for w, h in ((1366, 768), (390, 844)):
                pg = self.page(name, w, h)
                box = pg.evaluate("""() => {
                    const r = s => document.querySelector(s).getBoundingClientRect();
                    const go = document.querySelector('.act-card .go');
                    return {note: r('.spinnote').bottom, noteTop: r('.spinnote').top, answer: r('#answer').bottom,
                            button: go ? go.getBoundingClientRect().bottom : 0, width: document.documentElement.scrollWidth};
                }""")
                self.assertLessEqual(box["note"], h, (name, w))
                self.assertGreaterEqual(box["noteTop"], 0)
                self.assertLessEqual(box["answer"], h, (name, w))
                self.assertLessEqual(box["button"], h, (name, w))
                self.assertLessEqual(box["width"], w, (name, w))
                print(f"\n  {name} {w}x{h}: spin sentence bottom {box['note']:.0f}, answer {box['answer']:.0f}, "
                      f"first button {box['button']:.0f}")

    # --- one click

    def test_one_click_from_every_team_button_to_the_history(self):
        pg = self.page("en")
        names = pg.evaluate("Array.from(document.querySelectorAll('#sec-team button[data-bot]')).map(b => b.dataset.bot)")
        self.assertEqual(len(names), 8)
        for name in names:
            pg.click(f'#sec-team button[data-bot="{name}"]')
            panel = pg.locator(".botpanel:not([hidden])")
            self.assertEqual(panel.count(), 1, name)
            self.assertTrue(panel.is_visible(), name)
            self.assertEqual(panel.get_attribute("data-panel-for"), name)
            self.assertEqual(panel.locator("h3").filter(has_text="Last 14 days").count(), 1, name)
            pg.keyboard.press("Escape")
            self.assertEqual(pg.locator(".botpanel:not([hidden])").count(), 0, name)
            self.assertEqual(pg.evaluate("document.activeElement.dataset.bot"), name)
            self.assertTrue(pg.evaluate("!!document.activeElement.closest('#sec-team')"))
        self.assertEqual(pg.errors, [])

    def test_chinese_heading_and_spin_row_opener(self):
        pg = self.page("zh")
        pg.click('#sec-spin button[data-bot="Orion"]')
        self.assertEqual(pg.locator(".botpanel:not([hidden]) h3").filter(has_text="最近 14 天").count(), 1)
        pg.keyboard.press("Escape")
        self.assertTrue(pg.evaluate("!!document.activeElement.closest('#sec-spin') && document.activeElement.dataset.bot === 'Orion'"))

    def test_close_button_and_scrim_close_and_return_focus(self):
        pg = self.page("en")
        pg.click('#sec-team button[data-bot="Vega"]')
        self.assertEqual(pg.evaluate("document.activeElement.hasAttribute('data-bp-close')"), True)  # focus moved in
        pg.click(".botpanel:not([hidden]) [data-bp-close]")
        self.assertEqual(pg.locator(".botpanel:not([hidden])").count(), 0)
        self.assertEqual(pg.evaluate("document.activeElement.dataset.bot"), "Vega")
        pg.click('#sec-team button[data-bot="Vega"]')
        pg.mouse.click(30, 400)  # the dimmed page
        self.assertEqual(pg.locator(".botpanel:not([hidden])").count(), 0)
        self.assertEqual(pg.evaluate("document.activeElement.dataset.bot"), "Vega")

    def test_tab_stays_inside_the_open_panel(self):
        pg = self.page("en")
        pg.click('#sec-team button[data-bot="Orion"]')
        self.assertTrue(pg.evaluate("document.querySelector('#answer').closest('section').inert"))  # the page behind is out of reach
        for _ in range(6):
            pg.keyboard.press("Tab")
            self.assertTrue(pg.evaluate("!!document.activeElement.closest('.botpanel:not([hidden])')"))
        pg.keyboard.press("Shift+Tab")
        self.assertTrue(pg.evaluate("!!document.activeElement.closest('.botpanel:not([hidden])')"))
        pg.keyboard.press("Escape")
        self.assertFalse(pg.evaluate("document.querySelector('#answer').closest('section').inert"))

    def test_panel_sits_on_the_right_on_desktop_and_at_the_bottom_on_a_phone(self):
        pg = self.page("en", 1366, 768, "#bot=Orion")
        box = pg.locator(".botpanel:not([hidden])").bounding_box()
        self.assertAlmostEqual(box["x"] + box["width"], 1366, delta=1)
        self.assertLessEqual(box["width"], 460)
        self.assertAlmostEqual(box["height"], 768, delta=1)
        pg = self.page("en", 390, 844, "#bot=Orion")
        box = pg.locator(".botpanel:not([hidden])").bounding_box()
        self.assertAlmostEqual(box["y"] + box["height"], 844, delta=1)
        self.assertAlmostEqual(box["width"], 390, delta=1)
        self.assertLessEqual(box["height"], 844 * 0.88 + 1)
        for name in ("en", "zh", "pseudo", "world", "world-pseudo"):
            pg = self.page(name, 390, 844, "#bot=Orion" if name != "world" and name != "world-pseudo" else "#bot=Atlas")
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390, name)
            self.assertLessEqual(pg.evaluate("(() => { const p = document.querySelector('.botpanel:not([hidden])');"
                                             " return p.scrollWidth - p.clientWidth; })()"), 0, name)

    # --- the link into a panel

    def test_hash_opens_a_bot_and_bad_names_do_nothing(self):
        pg = self.page("en", hash_="#bot=Orion")
        self.assertEqual(pg.locator(".botpanel:not([hidden])").get_attribute("data-panel-for"), "Orion")
        pg.keyboard.press("Escape")
        self.assertEqual(pg.evaluate("location.hash"), "")
        pg.click('#sec-team button[data-bot="Lyra"]')
        self.assertEqual(pg.evaluate("location.hash"), "#bot=Lyra")
        for bad in ("#bot=nonexistent", "#bot=", "#bot=%E0%A4%A", "#bot=%00", "#bot=__proto__", "#bot=constructor"):
            pg = self.page("en", hash_=bad)
            self.assertEqual(pg.locator(".botpanel:not([hidden])").count(), 0, bad)
            self.assertEqual(pg.errors, [], bad)
            pg.keyboard.press("Escape")
            self.assertEqual(pg.errors, [], bad)
        pg = self.page("en", hash_="#bot=orion")  # the case does not matter
        self.assertEqual(pg.locator(".botpanel:not([hidden])").get_attribute("data-panel-for"), "Orion")

    # --- the notes after a copy

    def test_copied_note_never_covers_its_card_or_pushes_the_next_one(self):
        clip = dict(permissions=["clipboard-read", "clipboard-write"])
        for w, h in ((1366, 768), (390, 844)):
            ctx = self.browser.new_context(viewport={"width": w, "height": h}, **clip)
            self.addCleanup(ctx.close)
            pg = ctx.new_page()
            pg.goto(self.urls["en"])
            for n in (1, 2, 3):  # also with the card near the bottom edge
                card = pg.locator(f".act-card:nth-child({n})")
                pg.evaluate("""n => { const c = document.querySelector(`.act-card:nth-child(${n})`);
                    window.scrollTo(0, window.scrollY + c.getBoundingClientRect().bottom - innerHeight + 24); }""", n)
                pg.wait_for_timeout(100)
                nxt = pg.locator(f".act-card:nth-child({n + 1})")
                before = nxt.bounding_box()["y"] if nxt.count() else None
                card.locator(".go").click()
                note = card.locator(".copied")
                note.wait_for(state="visible", timeout=3000)
                r = pg.evaluate("""n => { const c = document.querySelector(`.act-card:nth-child(${n})`);
                    const note = c.querySelector('.copied').getBoundingClientRect(), box = c.getBoundingClientRect();
                    const b = c.querySelector('.go').getBoundingClientRect();
                    const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
                    return {overlap: note.top < box.bottom && note.bottom > box.top, onButton: !!hit.closest('.go'),
                            inView: note.top >= 0 && note.bottom <= innerHeight};
                }""", n)
                self.assertFalse(r["overlap"], (w, n))
                self.assertTrue(r["onButton"], (w, n))
                self.assertTrue(r["inView"], (w, n))
                if before is not None:
                    self.assertEqual(nxt.bounding_box()["y"], before, (w, n))

    def test_failure_note_can_be_selected_and_does_not_block_a_retry(self):
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844})
        self.addCleanup(ctx.close)
        ctx.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: {writeText: () => Promise.reject(new Error('no'))}});"
                            "document.execCommand = () => false;")
        pg = ctx.new_page()
        pg.goto(self.urls["en"])
        card = pg.locator(".act-card.first")
        note = card.locator(".copied")
        card.locator(".go").click()
        note.wait_for(state="visible", timeout=3000)
        self.assertIn("bad", note.get_attribute("class"))
        self.assertIn("orca bot item show 153", note.inner_text())
        for _ in range(2):  # clicking the note, even selecting its text, keeps it
            note.click()
            note.click(click_count=3)
            self.assertTrue(note.is_visible())
        self.assertIn("orca bot item show 153", pg.evaluate("String(window.getSelection())"))
        # the button still answers: nothing sits over it, and a second try shows the note again
        self.assertTrue(pg.evaluate("""() => { const b = document.querySelector('.act-card.first .go').getBoundingClientRect();
            return !!document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2).closest('.go'); }"""))
        card.locator(".go").click()
        self.assertTrue(note.is_visible())
        pg.keyboard.press("Escape")
        self.assertFalse(note.is_visible())

    # --- the "made ... ago" line

    def test_made_line_warns_when_the_page_is_old_and_matches_the_server_rounding(self):
        for lang, name in (("en", "en"), ("zh-TW", "zh")):
            t = strings(lang)
            pg = self.page(name)
            self.assertIn("old", pg.locator("p.made").get_attribute("class").split())
            self.assertTrue(pg.locator("p.made").is_visible())
            self.assertIn("9 months ago" if lang == "en" else "9 個月前", pg.locator("p.made").inner_text())
            now = load_demo()["now"]
            clock_pg = self.browser.new_page()
            self.addCleanup(clock_pg.close)
            at = lambda ms: datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(milliseconds=ms)
            clock_pg.clock.install(time=at(now))
            for hours in (0.01, 0.2, 0.9, 1, 1.4, 23.9, 24, 47.4, 47.6, 48, 100, 59 * 24, 60 * 24, 285.1 * 24, 729 * 24,
                          730 * 24, 1000 * 24):
                clock_pg.clock.set_fixed_time(at(round(now + hours * 3600 * 1000)))
                clock_pg.goto(self.urls[name])
                want_ago = t["ago_fmt"].format(span=human_span(hours, t))
                key = "made_old" if hours >= 24 else "made_ago"
                self.assertEqual(clock_pg.locator("p.made").inner_text(), t[key].format(ago=want_ago), (lang, hours))
                self.assertEqual("old" in clock_pg.locator("p.made").get_attribute("class").split(), hours >= 24, hours)

    # --- live mode

    def serve_world(self, state, live=None):
        live = live or {"poll": 2, "ttl": 1}

        def build_model():
            if state.get("fail"):
                raise RuntimeError(state["fail"])
            return {"model": analyze(state["snap"], cfg()), "refresh": 0, "configured": None}

        cache = serve.PageCache(build_model, ttl=0,
                                render=lambda built, lang: monitor.render_for(built, lang, demo=True, live=live),
                                pick=lambda requested, accept, chosen=None: "en")
        server = serve.make_server(cache, lambda lang: render_waiting_page(lang, None, live), port=0)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def test_live_swap_keeps_the_open_panel_its_data_and_the_focus(self):
        demo = load_demo()
        calm = json.loads(json.dumps(demo))
        state = {"snap": demo}
        port = self.serve_world(state)
        pg = self.browser.new_page()
        self.addCleanup(pg.close)
        pg.goto(f"http://127.0.0.1:{port}/en/")
        pg.click('#sec-team button[data-bot="Orion"]')
        self.assertIn("The same failure keeps repeating", pg.locator(".botpanel:not([hidden])").inner_text())
        pg.evaluate("document.querySelector('.botpanel:not([hidden])').scrollTop = 40")
        pg.evaluate("document.querySelector('.act-card').dataset.probe = '1'")  # gone after a swap
        calm["runs"] = []
        for items in calm["items"].values():
            for i in items:
                if i["status"] in ("planned", "waiting"):
                    i["status"] = "done"
        state["snap"] = calm
        pg.wait_for_function("!document.querySelector('.act-card').dataset.probe", timeout=15000)
        panel = pg.locator(".botpanel:not([hidden])")
        self.assertEqual(panel.count(), 1)
        self.assertEqual(panel.get_attribute("data-panel-for"), "Orion")
        self.assertTrue(pg.locator("[data-scrim]").is_visible())
        self.assertTrue(pg.evaluate("document.activeElement.hasAttribute('data-bp-close')"))
        self.assertGreater(pg.evaluate("document.querySelector('.botpanel:not([hidden])').scrollTop"), 0)
        self.assertIn("Not spinning", panel.inner_text())  # the new data
        self.assertNotIn("The same failure keeps repeating", panel.inner_text())
        pg.keyboard.press("Escape")  # and the opener is found again in the new page
        self.assertEqual(pg.locator(".botpanel:not([hidden])").count(), 0)
        self.assertEqual(pg.evaluate("document.activeElement.dataset.bot"), "Orion")

    def test_live_swap_keeps_the_folds_the_reader_set_and_the_focused_card(self):
        link = [{"kind": "pr", "ref": "acme/web#7", "url": "https://example.test/acme/web/pull/7"}]
        base = snap([item(7, "needs_you", 5, links=link, question={"text": "a?"}),
                     item(8, "needs_you", 9, links=link, question={"text": "b?"}), item(9, "in_progress", 0.5)])
        state = {"snap": base}
        port = self.serve_world(state)
        pg = self.browser.new_page()
        self.addCleanup(pg.close)
        pg.goto(f"http://127.0.0.1:{port}/en/")
        pg.click("#sec-team > summary")  # the reader closes a fold that is open by default
        second = pg.locator(".act-card:nth-child(2) a.go")  # task 7 is the newest: second
        second.focus()
        key = pg.evaluate("document.activeElement.closest('.act-card').dataset.card")
        pg.evaluate("document.querySelector('.act-card').dataset.probe = '1'")
        changed = copy.deepcopy(base)
        changed["items"]["b1"].append(item(10, "done", 0.2, closedAt=NOW - int(0.2 * H)))
        state["snap"] = changed
        pg.wait_for_function("!document.querySelector('.act-card').dataset.probe", timeout=15000)
        self.assertEqual(pg.evaluate("document.activeElement.closest('.act-card').dataset.card"), key)
        self.assertFalse(pg.evaluate("document.getElementById('sec-team').open"))  # still closed
        self.assertEqual(pg.evaluate("document.querySelectorAll('.act-card').length"), 2)


if __name__ == "__main__":
    unittest.main()
