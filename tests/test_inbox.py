"""The default page (PR-2, design option A "inbox"): the answer, the cards, the folded sections.

Presentation only: the rules and signals are tested in test_signals.py and
test_history.py and are not touched here.
"""
import json
import os
import re
import tempfile
import threading
import unittest
import urllib.request

import monitor
from botmonitor import serve
from botmonitor.analyze import analyze
from botmonitor.render import render_page, render_waiting_page
from botmonitor.source import load_demo
from tests.helpers import D, H, NOW, cfg, ev, item, snap, waiting
from tests.test_demo_output import TextCollector, fixture_strings, words
from tests.test_i18n import LIVE, demo_args, visible_text
from tests.test_redact import free_text

LANGS = ("en", "zh-TW")


def page_for(s, c=None, lang="en", redact=False, **kw):
    return render_page(analyze(s, c or cfg(), redact=redact), lang=lang, **kw)


def inbox(page):
    """Only the default view: from <main id="inbox"> to its end."""
    return page[page.index('<main id="inbox">'):page.index("</main>")]


def status_labels(page):
    """Distinct status labels and legend items a reader has to learn on the default view (design §9.1).

    Everything the page shows before any click: the three card kinds, the five team states, the "Spinning" flag on
    a team button, and the name of each spin rule in the spinning section. The bot panels are hidden until opened,
    so they are not counted.
    """
    part = inbox(page).split('<div class="scrim"')[0]
    kinds = {k.split(" · ")[0] for k in re.findall(r'<span class="kind">([^<]*)<time', part)}
    states = set(re.findall(r'<span class="st st-[a-z]+">([^<]*)</span>', part))
    flags = set(re.findall(r'<span class="spinflag"><span aria-hidden="true">🌀</span> ([^<]*)</span>', part))
    rules = {r.split(" · ")[0] for r in re.findall(r'<span class="r">([^<]*)</span>', part)}
    legends = re.findall(r'class="[^"]*legend', part)
    return kinds | states | flags | rules, legends


class AnswerTest(unittest.TestCase):
    def test_zero_items_says_nothing_needs_you_and_shows_no_list(self):
        quiet = snap([item(1, "in_progress", 0.5), item(2, "done", 1, closedAt=NOW - H)])
        for lang, sentence in (("en", "Nothing needs you"), ("zh-TW", "沒有要你處理的事")):
            page = inbox(page_for(quiet, lang=lang))
            self.assertIn(f'<h1 id="answer">{sentence}</h1>', page)
            self.assertIn('class="answer calm"', page)
            self.assertNotIn('class="acts"', page)
            self.assertNotIn("act-card", page)
            self.assertNotIn('id="sec-attention"', page)  # an empty fold is left out, not shown empty

    def test_counts_use_the_right_form(self):
        one = snap([item(1, "needs_you", 3)])
        self.assertIn("1 thing needs you", page_for(one))
        self.assertIn("有 1 件事要你處理", page_for(one, lang="zh-TW"))
        two = snap([item(1, "needs_you", 3), item(2, "needs_you", 5)])
        self.assertIn("2 things need you", page_for(two))

    def test_subline_names_the_oldest_wait(self):
        s = snap([item(1, "needs_you", 3), item(2, "needs_you", 30)])
        self.assertIn("The oldest has waited 30 hours. Start at the top.", page_for(s))
        self.assertIn("最久的已經等了 30 小時，從最上面開始。", page_for(s, lang="zh-TW"))


class CardTest(unittest.TestCase):
    def test_oldest_first_and_first_card_framed(self):
        s = snap([item(1, "needs_you", 3), item(2, "needs_you", 40), item(3, "needs_you", 10)])
        page = inbox(page_for(s))
        order = [page.index(f"task {n} ") for n in (2, 3, 1)]
        self.assertEqual(order, sorted(order))
        self.assertEqual(page.count('class="act-card first"'), 1)
        self.assertLess(page.index('class="act-card first"'), order[0])

    def test_question_is_the_reason_and_button_copies_the_command(self):
        s = snap([item(7, "needs_you", 2, question={"text": "LRU or TTL?"})])
        # No chat to open: a secondary button that says so, and the card says where to look. The note says where to paste.
        cases = (("en", "No chat found: copy view command",
                  "Copied. Paste it into a terminal: it only prints task 7 and cannot answer. "
                  "No chat was found: look for task 7 under Atlas in Orca.",
                  "Could not copy. Paste it into a terminal: it only prints task 7 and cannot answer. "
                  "No chat was found: look for task 7 under Atlas in Orca. Command: orca bot item show 7",
                  "No chat found for this task. In Orca, look for task 7 under Atlas."),
                 ("zh-TW", "找不到對話：複製查看指令",
                  "已複製。貼到終端機：它只會印出工作 7，不能回答。找不到對話：請在 Orca 的 Atlas 底下自己找工作 7。",
                  "無法自動複製。貼到終端機：它只會印出工作 7，不能回答。找不到對話：請在 Orca 的 Atlas 底下自己找工作 7。"
                  "指令：orca bot item show 7",
                  "找不到這個工作的對話。請在 Orca 的 Atlas 底下找工作 7。"))
        for lang, label, copied, failed, where in cases:
            page = inbox(page_for(s, lang=lang))
            self.assertIn('<span class="why">LRU or TTL?</span>', page)
            self.assertIn(f'<span class="where">{where}</span>', page)
            self.assertIn('data-copy="orca bot item show 7"', page)
            self.assertIn(f'data-copied="{copied}"', page)
            self.assertIn(f'data-copy-failed="{failed}"', page)
            self.assertRegex(page, rf'<button type="button" class="go copy sub"[^>]*>{label}</button>')
            self.assertIn('class="copied" role="status"', page)

    def test_bad_numbers_never_crash_and_get_no_command(self):
        from botmonitor.render import item_number
        self.assertEqual([item_number(v) for v in (12, "12", " 9 ")], [12, 12, 9])
        for bad in ("12abc", 1.5, True, False, 0, -3, "", None, "１２", [12]):
            self.assertIsNone(item_number(bad), repr(bad))
        model = analyze(snap([item(7, "needs_you", 2)]), cfg())
        for bad in ("12abc", 1.5, True):
            model["act"][0]["number"] = bad
            page = inbox(render_page(model))
            self.assertNotIn("data-copy=", page, repr(bad))
            self.assertIn('class="go off"', page)

    def test_link_stays_below_the_button_and_the_command_stays_the_action(self):
        links = [{"kind": "pr", "ref": "acme/web#7", "url": "https://example.test/acme/web/pull/7"}]
        page = inbox(page_for(snap([item(7, "needs_you", 2, links=links)])))
        link = '<a class="act-link" href="https://example.test/acme/web/pull/7" target="_blank" rel="noopener noreferrer"'
        self.assertIn(link, page)
        self.assertIn('data-copy="orca bot item show 7"', page)
        self.assertLess(page.index('class="go copy sub"'), page.index(link), "the action is above the secondary link")
        self.assertNotIn('<a class="go"', page)
        plain_url = [{"kind": "url", "url": "https://example.test/doc"}]
        self.assertIn('href="https://example.test/doc"', page_for(snap([item(8, "needs_you", 2, links=plain_url)])))

    def test_links_with_control_characters_or_no_host_are_rejected(self):
        from botmonitor.analyze import Redactor, item_link
        red = Redactor(False)
        for url in ("https://ex\x00ample.test/x", "https://example.test/\x01", "https:///nohost", "http://",
                    "https://exa mple.test", "ftp://example.test/x", "//example.test/x"):
            self.assertIsNone(item_link({"links": [{"kind": "url", "url": url}]}, red), repr(url))
        self.assertEqual(item_link({"links": [{"kind": "url", "url": " https://example.test/a "}]}, red),
                         "https://example.test/a")

    def test_only_web_links_are_used(self):
        bad = [{"kind": "url", "url": "javascript:alert(1)"}, {"kind": "pr", "ref": "acme/web#7"}]
        page = inbox(page_for(snap([item(7, "needs_you", 2, links=bad)])))
        self.assertNotIn("javascript:", page)
        self.assertIn('data-copy="orca bot item show 7"', page)  # an owner/repo#n ref has no host: copy instead

    def test_three_verbs(self):
        page = inbox(render_page(analyze(load_demo(), cfg())))
        for verb in ("Nudge Rigel: copy command", "Unblock: copy command for Lyra", "Copy &quot;open chat&quot; command"):
            self.assertIn(verb, page)
        zh = inbox(render_page(analyze(load_demo(), cfg()), lang="zh-TW"))
        for verb in ("催 Rigel：複製指令", "解除卡住：複製給 Lyra 的指令", "複製「打開對話」指令"):
            self.assertIn(verb, zh)
        self.assertNotIn("解開", zh)
        for word in ("Answer", "回答"):  # no button promises an answer: none of them can make one
            self.assertNotRegex(page + zh, rf'class="go[^"]*"[^>]*>{word}')
        for opens in ("Open chat", "打開對話"):  # a button that only copies never starts with "open"
            self.assertNotRegex(page + zh, rf'<button[^>]*>{opens}')

    def test_reasons_use_plain_words_and_count_forms(self):
        for lang in LANGS:
            page = inbox(render_page(analyze(load_demo(), cfg()), lang=lang))
            for bad in ("(s)", "helper(s)", "error(s)"):
                self.assertNotIn(bad, page)
        page = inbox(render_page(analyze(load_demo(), cfg())))
        self.assertIn("1 helper is working, but there is no update for 8 h", page)
        self.assertIn("Failed 5 times in the last 24 h", page)

    def test_200_char_title_is_clipped(self):
        long_title = "Refactor " + "x" * 191
        self.assertEqual(len(long_title), 200)
        for lang in LANGS:
            page = page_for(snap([item(1, "needs_you", 2, title=long_title)]), lang=lang)
            self.assertNotIn(long_title, inbox(page))
            card = re.search(r'<span class="title">(.*?) <span class="who">', page).group(1)
            self.assertLessEqual(len(card.split(" · ", 1)[1]), 120)
            self.assertTrue(card.endswith("…"))


class FoldTest(unittest.TestCase):
    def test_sections_are_folded(self):
        page = inbox(render_page(analyze(load_demo(), cfg())))
        for key in ("attention", "done"):
            self.assertRegex(page, rf'<details class="fold" id="sec-{key}"><summary>')
        # The team is open: one click from a bot to its history (PR-4).
        self.assertRegex(page, r'<details class="fold" id="sec-team" open><summary>')
        self.assertIn("Keep an eye on (5)", page)
        self.assertIn("Done today (2)", page)

    def test_zero_bots(self):
        empty = {**snap([]), "bots": [], "items": {}}
        for lang, text in (("en", "No bots to show"), ("zh-TW", "沒有可顯示的 bot")):
            page = inbox(page_for(empty, lang=lang))
            self.assertIn('class="answer calm"', page)
            self.assertIn(text, page)

    def test_all_bots_paused(self):
        s = snap([item(1, "planned", 80), waiting(2, 100, "CI")], others={"Vega": [item(3, "in_progress", 1)]})
        for b in s["bots"]:
            b["paused"] = True
        for lang, word in (("en", "paused · "), ("zh-TW", "已暫停 · ")):
            page = inbox(page_for(s, lang=lang))
            self.assertEqual(page.count(word), 2, lang)
            self.assertIn('id="answer"', page)


class RedactTest(unittest.TestCase):
    def test_no_title_note_or_command_in_either_language(self):
        demo = load_demo()
        secret = free_text(demo)
        numbers = {i["number"] for items in demo["items"].values() for i in items}
        for lang in LANGS:
            page = render_page(analyze(demo, cfg(), redact=True), lang=lang, demo=True)
            self.assertEqual([x for x in secret if x in page], [], lang)
            self.assertNotIn("orca bot item show", page)
            self.assertNotIn("data-copy=", inbox(page))
            self.assertNotIn('<a class="go"', page)
            self.assertEqual(inbox(page).count('class="go off"'), 3)
            for n in numbers:
                self.assertNotRegex(page, rf"(?:task|工作) {n}\b")
            self.assertIn("task #" if lang == "en" else "工作 #", inbox(page))

    def test_redacted_model_keeps_no_task_number(self):
        model = analyze(load_demo(), cfg(), redact=True)
        sigs = model["act"] + model["warn"] + model["info"]
        self.assertTrue(sigs)
        self.assertEqual({s.get("number") for s in sigs}, {None})
        self.assertEqual({s.get("link") for s in sigs}, {None})

    def test_wait_note_and_question_never_appear(self):
        q = item(5, "needs_you", 2, question={"text": "SECRET-QUESTION"})
        answered = [ev("e1", "made", 100), ev("e2", "status", 90, to="needs_you", frm="planned"),
                    ev("e3", "commented", 80, actor="owner", text="go", answers="e2"),
                    ev("e4", "status", 80, actor="owner", to="planned", frm="needs_you", cause="answer")]
        s = snap([q, item(6, "planned", 70, title="SECRET-TITLE"),
                  waiting(7, 60, "waiting on Vega for SECRET-NOTE", since_h=60)],
                 events={"u6": answered}, others={"Vega": []})
        for lang in LANGS:
            plain = page_for(s, lang=lang)
            self.assertIn("SECRET-QUESTION", plain)  # the fixture does reach the page when not redacted
            page = page_for(s, lang=lang, redact=True)
            for secret in ("SECRET-QUESTION", "SECRET-TITLE", "SECRET-NOTE"):
                self.assertNotIn(secret, page, (lang, secret))


# Design §9.1: at most DESIGN_BUDGET distinct status labels and legend items on the default page. The owner raised
# the budget from 8 to 12 on 2026-12-21 (the "Spinning" flag and the three spin rule names are labels a reader has
# to learn). Only the owner changes it. The counts below are honest: every label shown by default counts.
DESIGN_BUDGET = 12
HONEST_DEMO_COUNT = 10   # the demo: 3 card kinds + 5 team states + the Spinning flag + 1 spin rule name
HONEST_WORST_CASE = 12   # all three spin rules at once: 3 + 5 + 1 + 3
BASE_VOCABULARY = 8      # nothing spinning: 3 card kinds + 5 team states


class ConceptBudgetTest(unittest.TestCase):
    """Design §9.1, counted honestly: what a reader has to learn on the default page, spin flag and rule names too."""

    def test_the_demo_shows_ten_labels_within_the_design_budget_of_twelve(self):
        for lang in LANGS:
            labels, legends = status_labels(render_page(analyze(load_demo(), cfg()), lang=lang))
            self.assertEqual(legends, [], lang)
            self.assertEqual(len(labels), HONEST_DEMO_COUNT, (lang, sorted(labels)))
            self.assertLessEqual(len(labels), DESIGN_BUDGET, (lang, sorted(labels)))

    def test_the_whole_vocabulary_is_twelve_in_the_worst_case(self):
        # Every label the inbox can show: 3 card kinds + 5 team states + the Spinning flag + 3 spin rule names.
        from botmonitor.i18n import STRINGS
        for lang in LANGS:
            t = STRINGS[lang]
            vocab = {t["sig_needs_you"], t["sig_decided_idle"], t["sig_mutual_wait"],
                     t["st_act"], t["st_warn"], t["st_working"], t["st_waiting"], t["st_idle"],
                     t["spin_flag"], t["spin_rule_s1"], t["spin_rule_s2"], t["spin_rule_s3"]}
            self.assertEqual(len(vocab), HONEST_WORST_CASE, lang)
            self.assertLessEqual(len(vocab), DESIGN_BUDGET, lang)  # the whole vocabulary fits, with no room to spare

    def test_a_page_with_all_three_rules_counts_the_flag_and_every_rule_name(self):
        from botmonitor.i18n import STRINGS
        from tests.test_spin_panel import build, spin_world
        for lang in LANGS:
            t = STRINGS[lang]
            labels, _ = status_labels(build(spin_world(), lang=lang))
            for key in ("spin_flag", "spin_rule_s1", "spin_rule_s2", "spin_rule_s3"):
                self.assertIn(t[key], labels, (lang, key))
            self.assertLessEqual(len(labels), DESIGN_BUDGET, (lang, sorted(labels)))

    def test_nothing_spinning_shows_only_the_base_vocabulary(self):
        quiet = snap([item(1, "needs_you", 3), item(2, "in_progress", 0.5)])
        for lang in LANGS:
            labels, _ = status_labels(page_for(quiet, lang=lang))
            self.assertLessEqual(len(labels), BASE_VOCABULARY, (lang, sorted(labels)))


class ViewsTest(unittest.TestCase):
    def test_history_is_a_footer_link_and_office_is_hidden(self):
        page = render_page(analyze(load_demo(), cfg()))
        foot = page[page.index('<footer class="foot">'):page.index("</footer>")]
        self.assertIn('href="#history"', foot)
        self.assertIn('<section id="history" class="alt"', page)
        self.assertIn('<section id="office" class="alt"', page)
        self.assertNotRegex(page, r'href="[^"]*view=office')
        self.assertNotIn('role="tab"', page)


class HeaderTest(unittest.TestCase):
    def test_static_page_says_how_long_ago_it_was_made(self):
        model = analyze(load_demo(), cfg())
        for lang, word in (("en", "This page was made {ago}"), ("zh-TW", "這個頁面是 {ago}產生的")):
            page = render_page(model, lang=lang)
            self.assertIn(f'<p class="made" data-at="{model["now"]}"', page)
            self.assertIn(f'data-made-ago="{word}"', page)
            self.assertNotIn('class="made"', render_page(model, lang=lang, live=LIVE))  # live mode has its own line

    def test_live_bar_is_only_the_freshness_line(self):
        page = render_page(analyze(load_demo(), cfg()), live=LIVE)
        bar = re.search(r'<div id="live".*?</div>', page, re.S).group(0)
        self.assertNotIn("live-note", bar)
        self.assertNotIn("at most once", page)


class OldViewsPinnedTest(unittest.TestCase):
    """Office and Timeline keep their old render for now. ``tests/golden/{office,timeline}-<lang>.html``
    is the inner HTML of those two tab panels cut out of the PR-1 goldens (commit 6a14431,
    demo data), so any change to the two views shows up here."""

    def test_office_and_timeline_unchanged_since_pr1(self):
        from botmonitor.i18n import localize, strings
        from botmonitor.render import Clock, render_office, render_timeline
        built = monitor.build_model(demo_args())
        here = os.path.dirname(os.path.abspath(__file__))
        for lang in LANGS:
            t = strings(lang)
            model = localize(built["model"], t)
            clock = Clock(model["now"], model.get("timezone"), t)
            page = monitor.render_for(built, lang, demo=True)
            for name, html in (("office", render_office(model, t, clock)), ("timeline", render_timeline(model, t, clock))):
                with open(os.path.join(here, "golden", f"{name}-{lang}.html"), encoding="utf-8") as fh:
                    want = fh.read().replace("\r\n", "\n")
                self.assertEqual(html, want, f"{name} {lang}")
                self.assertIn(f'<div id="panel-{name}">{want}</div>', page)


class LiveSwapPartsTest(unittest.TestCase):
    """app.js swaps these parts in live mode; each must be one element the page really has."""

    def test_parts_match_rendered_ids(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "botmonitor", "assets", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        parts = json.loads(re.search(r"var PARTS = (\[[^\]]*\]);", js).group(1))
        self.assertEqual(parts, ["header.top", "#inbox", "#panel-office", "#panel-timeline"])
        page = render_page(analyze(load_demo(), cfg()), live=LIVE)
        self.assertEqual(page.count('<header class="top">'), 1)
        for sel in parts[1:]:
            self.assertEqual(page.count(f'id="{sel[1:]}"'), 1, sel)
        for fold in ("sec-attention", "sec-done", "sec-team"):  # open folds are restored by these ids
            self.assertEqual(page.count(f'id="{fold}"'), 1, fold)


class PseudoTest(unittest.TestCase):
    def test_pseudo_inbox_has_no_plain_english(self):
        allowed = set()
        for s in fixture_strings(load_demo()):
            allowed |= words(s)
        allowed |= {"English", "README"}
        cases = [snap([]), snap([item(1, "needs_you", 0.2)]), {**snap([]), "bots": [], "items": {}}]
        for s in cases:
            for redact in (False, True):
                text = visible_text(page_for(s, lang="pseudo", redact=redact))
                self.assertEqual(sorted(words(text) - allowed - {"Atlas", "Task"}), [], redact)


class ServeKeepsLastDataTest(unittest.TestCase):
    """An Orca read failure in --serve keeps the last good inbox (existing behaviour, new page)."""

    def test_failed_read_keeps_last_inbox(self):
        state = {"fail": None, "reads": 0}

        def build():
            state["reads"] += 1
            if state["fail"]:
                raise RuntimeError(state["fail"])
            return monitor.build_model(demo_args())

        cache = serve.PageCache(build, ttl=0, render=lambda built, lang: monitor.render_for(built, lang, demo=True, live=LIVE),
                                pick=lambda requested, accept, chosen=None: "en")
        server = serve.make_server(cache, lambda lang: render_waiting_page(lang, None, LIVE), port=0)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def get(path):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as resp:
                return resp.read().decode("utf-8")

        first = get("/en/")
        self.assertIn("3 things need you", first)
        state["fail"] = "orca exited with status 1"
        again = get("/en/")
        self.assertIn("3 things need you", again)
        data = json.loads(get("/en/data?have=1"))
        self.assertEqual(data["error"], "orca exited with status 1")
        self.assertGreaterEqual(state["reads"], 2)


@unittest.skipUnless(os.environ.get("MONITOR_BROWSER_CHECK") == "1",
                     "observe only: set MONITOR_BROWSER_CHECK=1 with Playwright installed")
class FirstScreenBrowserTest(unittest.TestCase):
    """Not part of required CI (stdlib only). Needs ``pip install playwright`` and its Chromium."""

    def test_answer_and_first_button_on_the_first_screen(self):
        from playwright.sync_api import sync_playwright
        built = monitor.build_model(demo_args())
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            browser = p.chromium.launch()
            for lang in ("en", "zh-TW", "pseudo"):
                path = os.path.join(tmp, f"{lang}.html")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(monitor.render_for(built, lang, demo=True))
                for w, h in ((1366, 768), (390, 844)):
                    page = browser.new_page(viewport={"width": w, "height": h})
                    page.goto("file:///" + path.replace("\\", "/"))
                    box = page.evaluate("""() => {
                        const a = document.getElementById('answer').getBoundingClientRect();
                        const b = document.querySelector('.act-card .go').getBoundingClientRect();
                        return {answer: a.bottom, button: b.bottom, width: document.documentElement.scrollWidth};
                    }""")
                    self.assertLessEqual(box["answer"], h, (lang, w))
                    self.assertLessEqual(box["button"], h, (lang, w))
                    self.assertLessEqual(box["width"], w, (lang, w))
                    print(f"\n  {lang} {w}x{h}: answer bottom {box['answer']:.0f}, first button bottom {box['button']:.0f}, "
                          f"scroll width {box['width']}")
                    page.close()
            # The copy button says so on the card.
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, permissions=["clipboard-read", "clipboard-write"])
            page = ctx.new_page()
            base = "file:///" + os.path.join(tmp, "en.html").replace("\\", "/")
            page.goto(base)
            second = page.locator(".act-card:nth-child(2) .go")
            page.click(".act-card.first .go")
            note = page.locator(".act-card.first .copied")
            note.wait_for(state="visible", timeout=3000)
            text = note.inner_text()
            self.assertIn("Paste it into a terminal", text)
            self.assertIn("sends nothing", text)
            note_box, next_box = note.bounding_box(), page.locator(".act-card:nth-child(2)").bounding_box()
            self.assertLessEqual(note_box["y"] + note_box["height"], next_box["y"] + 1, "the note must not cover the next card")
            # Static file: "made ... ago" is filled in by the browser.
            self.assertIn("This page was made", page.locator("p.made").inner_text())
            # History opens from the footer; extra hash parts do not break it; office only from ?view=office.
            page.click('.foot a[href="#history"]')
            page.wait_for_function("document.documentElement.getAttribute('data-view') === 'history'", timeout=3000)
            self.assertTrue(page.locator("#history").is_visible())
            self.assertFalse(page.locator("#inbox").is_visible())
            x_hist = page.locator("#h-history").bounding_box()["x"]
            self.assertAlmostEqual(x_hist, page.locator("p.team").bounding_box()["x"], delta=1)
            page.goto(base + "#history&7d")
            self.assertEqual(page.evaluate("document.documentElement.getAttribute('data-view')"), "history")
            page.goto(base + "?view=office")
            self.assertTrue(page.locator("#office").is_visible())
            self.assertFalse(page.locator("#inbox").is_visible())
            browser.close()

    def test_language_switch_keeps_the_view(self):
        from playwright.sync_api import sync_playwright
        built = monitor.build_model(demo_args())
        names = monitor.static_names("index.html", "en")
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            for lang, name in names.items():
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                    fh.write(monitor.render_for(built, lang, demo=True, names=names))
            base = "file:///" + tmp.replace("\\", "/") + "/"
            browser = p.chromium.launch()
            page = browser.new_page()
            page.goto(base + "index.html?view=office")
            page.click("nav.langsw a")
            page.wait_for_url("**/index.zh-TW.html?view=office")
            self.assertTrue(page.locator("#office").is_visible())
            page.goto(base + "index.zh-TW.html#history")
            page.click("nav.langsw a")
            page.wait_for_url("**/index.html#history")
            self.assertEqual(page.evaluate("document.documentElement.getAttribute('data-view')"), "history")
            # The remembered choice (English) redirects and keeps the view as well.
            page.goto(base + "index.zh-TW.html?view=office#x")
            page.wait_for_url("**/index.html?view=office#x")
            browser.close()

    def test_live_swap_keeps_folds_note_and_focus_and_stale_dims(self):
        from playwright.sync_api import sync_playwright
        demo = load_demo()
        calm = json.loads(json.dumps(demo))
        state = {"snap": demo, "fail": None}

        def build():
            if state["fail"]:
                raise RuntimeError(state["fail"])
            model = analyze(state["snap"], cfg())
            return {"model": model, "refresh": 0, "configured": None}

        live = {"poll": 2, "ttl": 1}
        cache = serve.PageCache(build, ttl=0, render=lambda built, lang: monitor.render_for(built, lang, demo=True, live=live),
                                pick=lambda requested, accept, chosen=None: "en")
        server = serve.make_server(cache, lambda lang: render_waiting_page(lang, None, live), port=0)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                ctx = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
                page = ctx.new_page()
                page.goto(f"http://127.0.0.1:{port}/en/")
                page.click("#sec-done > summary")
                page.click("#sec-team > summary")  # the team is open by default; the reader closes it
                q = 'button[data-copy="orca bot chats open demo-chat-127 --bot Vega --focus"]'  # the question card stays after the next read
                page.focus(q)
                page.keyboard.press("Enter")
                page.locator(".act-card", has=page.locator(q)).locator(".copied").wait_for(state="visible", timeout=3000)
                # Next read: the "Keep an eye on" fold disappears, so position-based restore would open the wrong one.
                for items in calm["items"].values():
                    for i in items:
                        if i["status"] in ("planned", "waiting") or (i["status"] == "in_progress" and i.get("links")):
                            i["status"] = "done"
                calm["runs"] = []
                state["snap"] = calm
                page.wait_for_function("!document.getElementById('sec-attention')", timeout=15000)
                self.assertTrue(page.evaluate("document.getElementById('sec-done').open"))
                self.assertFalse(page.evaluate("document.getElementById('sec-team').open"))
                self.assertTrue(page.locator(".act-card", has=page.locator(q)).locator(".copied").is_visible())
                self.assertEqual(page.evaluate("document.activeElement.getAttribute('data-copy')"), "orca bot chats open demo-chat-127 --bot Vega --focus")
                # The server stops answering: the answer and the cards fade.
                server.shutdown()
                server.server_close()
                page.wait_for_function("document.documentElement.classList.contains('stale')", timeout=15000)
                page.wait_for_timeout(500)  # let the fade finish
                for sel in (".answer", ".acts"):
                    self.assertLess(float(page.evaluate(f"getComputedStyle(document.querySelector('{sel}')).opacity")), 1, sel)
                browser.close()
        finally:
            server.server_close()


if __name__ == "__main__":
    unittest.main()
