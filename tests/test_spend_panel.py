"""M-4: the "spend and output" section of the inbox's bot panel, and the ``spend`` block of
``monitor.py --json --spend`` (design manager-view §5 option C's panel, §6 M-4).

Both draw the spend statement's page model (M-3) and decide nothing again. The inbox reads no spend:
without the statement in the same run the panel only links to it; with ``--spend`` the numbers wait
in the page's spend data and go in when a panel opens.
"""
import json
import os
import re
import tempfile
import unittest
from unittest import mock

import monitor
from botmonitor import statement
from botmonitor.i18n import LANGUAGES, SPEND_PANEL_STRINGS, Strings, panel_strings
from botmonitor.source import load_demo
from tests.test_i18n import demo_args, visible_text
from tests.test_inbox_json import run_json
from tests.test_spend import Commits, busy_scenario, conf, mksnap, rec, sitem, spend_of

LANGS = ("en", "zh-TW", "pseudo")
DATA = re.compile(r'<script type="application/json" id="bp-spend-data">(.*?)</script>', re.S)
MONEY = re.compile(r"[$€£¥]|\bUSD\b|NT\$|元")


def run_static(*extra):
    """``monitor.py --demo --out <tmp>/index.html ...`` with Orca blocked: {file name: html}."""
    with tempfile.TemporaryDirectory() as tmp:
        boom = mock.Mock(side_effect=AssertionError("demo mode must not call Orca"))
        out = os.path.join(tmp, "index.html")
        with mock.patch("botmonitor.source.subprocess.run", boom), mock.patch.object(monitor, "collect", boom), \
                mock.patch("sys.stdout"):
            assert monitor.main(["--demo", "--out", out, *extra]) == 0
        files = {}
        for name in os.listdir(tmp):
            with open(os.path.join(tmp, name), encoding="utf-8") as fh:
                files[name] = fh.read()
        return files


def panel_of(page, bot):
    return page.split(f'data-panel-for="{bot}"', 1)[1].split('<section class="botpanel"', 1)[0]


def spend_data(page):
    m = DATA.search(page)
    return json.loads(m.group(1)) if m else None


def pm_of(snap, model, pending=None, redact=False):
    pm = statement.page_model(snap, model, redact=redact)
    if pending:
        pm["pending"] = pending
    return pm


def plain(html):
    return re.sub(r"<[^>]+>", " ", html)


class PanelWithoutSpendTest(unittest.TestCase):
    """The default inbox (spend off): the section is there, with no number, only the way to the statement."""

    def test_every_panel_links_to_the_statement_and_shows_no_number(self):
        files, statements = run_static(), run_static("--spend")
        for name, href, heading in (("index.html", "spend.html", "Spend and output (7 days)"),
                                    ("index.zh-TW.html", "spend.zh-TW.html", "花費與產出（7 天）")):
            page = files[name]
            statement_page = statements[href]
            self.assertIsNone(spend_data(page), name)
            self.assertNotIn("panel_spend.js", page)
            for bot in ("Atlas", "Mira", "Nova"):
                section = panel_of(page, bot).split('<section class="bp-spend"', 1)[1]
                self.assertIn(heading, section)
                # The link lands on this bot's row of the statement, not on its top.
                link = f"{href}?period=7d#bot-7-{bot}"
                self.assertIn(f'<a class="linkbtn" href="{link}">', section)
                self.assertIn(f'<tr id="bot-7-{bot}">', statement_page, (name, bot))
                self.assertIn(bot, plain(section.split("</h3>", 1)[1]))
                body = section.split("</h3>", 1)[1].split("</section>", 1)[0]
                self.assertNotRegex(plain(body), r"\d")
                self.assertIsNone(MONEY.search(plain(body)), (name, bot))

    def test_live_inbox_links_to_the_served_statement(self):
        built = monitor.build_model(demo_args())
        page = monitor.render_for(built, "en", demo=True, live={"poll": 10, "ttl": 30})
        self.assertIn('<p class="bp-spend-more"><a class="linkbtn" href="spend?period=7d#bot-7-Atlas">', page)
        self.assertIsNone(spend_data(page))


class PanelWithSpendTest(unittest.TestCase):
    """``--spend``: the statement is built in the same run and each panel gets its bot's numbers."""

    @classmethod
    def setUpClass(cls):
        cls.files = run_static("--spend")

    def test_inbox_text_carries_no_money_until_a_panel_opens(self):
        for name in ("index.html", "index.zh-TW.html"):
            page = self.files[name]
            self.assertIsNone(MONEY.search(visible_text(page)), name)
            data = spend_data(page)
            self.assertEqual(len(data), 8, name)
            self.assertIn('data-spend-slot="bp-0"></div>', page)

    def test_section_has_spend_delivery_and_each_flag_links_to_its_card(self):
        page = self.files["index.html"]
        names = {m.group(1): m.group(2) for m in re.finditer(r'id="(bp-\d+)" data-panel-for="([^"]+)"', page)}
        data = {names[k]: v for k, v in spend_data(page).items()}
        atlas = data["Atlas"]
        self.assertIn("<b>$43.56</b><small>An estimate at API prices, not a bill</small>", atlas)
        self.assertIn("<dd>8 merged · 1 with a PR or link</dd>", atlas)
        self.assertIn("<b>Busy, no progress</b><span> · task 102 · Add rate limit headers · $24.00</span>", atlas)
        statement_page = self.files["spend.html"]
        for bot, html in data.items():
            for href in re.findall(r'class="bp-card" href="([^"]+)"', html):
                self.assertTrue(href.startswith("spend.html?period=7d#look-7-"), href)
                self.assertIn(f'id="{href.split("#", 1)[1]}"', statement_page, (bot, href))
        # Two flags for Mira, none for Nova; the full statement is always one click away.
        self.assertEqual(data["Mira"].count('class="bp-card"'), 2)
        self.assertIn("<dt>Worth a look (2)</dt>", data["Mira"])
        self.assertIn("<dt>Worth a look</dt>", data["Nova"])
        self.assertIn("Nothing worth a look for this bot", data["Nova"])
        for html in data.values():
            self.assertIn('<a class="linkbtn" href="spend.html">Full spend statement →</a>', html)

    def test_chinese_panel_links_the_chinese_statement(self):
        data = spend_data(self.files["index.zh-TW.html"])
        joined = "".join(data.values())
        self.assertIn("以 API 價格估算，不是帳單", joined)
        self.assertIn('href="spend.zh-TW.html?period=7d#look-7-1"', joined)
        self.assertIn("$15.96 + 28k token 未定價", joined)            # Juno: unpriced named, not dropped

    def test_redacted_panel_has_no_title(self):
        files = run_static("--spend", "--redact")
        joined = "".join(spend_data(files["index.html"]).values())
        self.assertNotIn("Add rate limit headers", joined)
        self.assertIn("task #", joined)


class PanelStatesTest(unittest.TestCase):
    def section(self, pm, bot="Atlas", lang="en"):
        return statement.panel_spend(pm, bot, lang, "spend.html")

    def test_error_waiting_and_off_show_the_state_and_no_number(self):
        for status, word in (("error", "could not be built"), ("waiting", "still being read"), ("off", "Token reading is off")):
            pm = {**statement.waiting_model(), "status": status}
            html = self.section(pm)
            self.assertIn('class="bp-spend-state" role="status"', html)
            self.assertIn(word, html)
            self.assertNotRegex(plain(html), r"\d|\$")

    def test_pending_says_the_numbers_are_not_final(self):
        s, recs, wins = busy_scenario()
        pm = pm_of(s, spend_of(s, conf(), recs, windows=wins, commits=Commits()),
                   pending={"closers": 1, "lookups": 0, "logs": 0, "total": 1})
        html = self.section(pm, s["bots"][0]["name"])
        self.assertTrue(html.startswith('<p class="bp-spend-tag" role="status">Numbers still filling in</p>'), html)

    def test_unpriced_spend_is_never_zero_money(self):
        snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
        model = spend_of(snap, conf(), [rec(2, "b1", "i1", 40_000, model="unknown-model")])
        for lang in LANGS:
            html = self.section(pm_of(snap, model), snap["bots"][0]["name"], lang)
            self.assertNotRegex(html, r"\$0(?:\.0+)?\b", lang)
            self.assertIn("40k" if lang != "pseudo" else "40", html, lang)
        # With some of it priced, the bot's line names the unpriced part.
        s, recs, wins = busy_scenario()
        recs = recs + [rec(3, "b2", None, tokens=[40_000, 0, 0, 0, 0], model="unknown-model")]
        pm = pm_of(s, spend_of(s, conf(), recs, windows=wins, commits=Commits()))
        name = {b["id"]: b["name"] for b in s["bots"]}["b2"]
        self.assertIn("Unpriced (40k tokens)", self.section(pm, name))
        self.assertIn("未定價（40k token）", self.section(pm, name, "zh-TW"))

    def test_no_price_table_shows_tokens(self):
        snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
        pm = pm_of(snap, spend_of(snap, conf(prices=None), [rec(2, "b1", "i1", 1_500_000)]))
        html = self.section(pm, snap["bots"][0]["name"])
        self.assertIn("No price table: tokens, not money", html)
        self.assertNotIn("$", html)

    def test_checks_that_did_not_run_are_said_not_evaluated(self):
        s, recs, wins = busy_scenario()
        model = spend_of(s, conf(), recs, windows=wins, commits=Commits(), spin=None, read_days=7,
                         closed_item_days=7, runs_days=7)
        html = self.section(pm_of(s, model), s["bots"][0]["name"])
        self.assertIn('<p class="bp-ne-h">Not checked this time</p>', html)
        self.assertIn('<span class="tag muted">Not checked</span>', html)

    def test_markup_in_a_bot_name_is_escaped(self):
        snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
        snap["bots"][0]["name"] = "<b>x</b>"
        pm = pm_of(snap, spend_of(snap, conf(), [rec(2, "b1", "i1", 500)]))
        self.assertNotIn("<b>x</b>", self.section(pm, "<b>x</b>"))


class JsonSpendTest(unittest.TestCase):
    def test_plain_json_has_no_spend_block(self):
        code, data = run_json("--demo", "--json")
        self.assertEqual(code, 0)
        self.assertNotIn("spend", data)

    def test_demo_spend_block_is_the_first_three_sections(self):
        code, data = run_json("--demo", "--json", "--spend")
        self.assertEqual(code, 0)
        self.assertEqual(data["inbox"]["count"], 3)
        sp = data["spend"]
        self.assertEqual((sp["schema"], sp["status"], sp["period"], sp["days"], sp["priced"]), (1, "ok", "7d", 7, True))
        self.assertEqual(sp["pending"]["total"], 0)
        self.assertEqual([k["key"] for k in sp["kpis"]], list(statement.KPI_KEYS))
        self.assertEqual(sorted(sp["text"]), sorted(LANGUAGES))
        en, zh = sp["text"]["en"], sp["text"]["zh-TW"]
        self.assertEqual(en["headline"], "≈ $154 spent, 34 delivered")
        self.assertEqual(zh["headline"], "估計花了 $154，交付 34 件")
        self.assertEqual(en["unpriced"], "+ 28k tokens unpriced")
        for t in (en, zh):
            self.assertEqual(len(t["kpis"]), 4)
            self.assertEqual(len(t["worth"]), len(sp["worth"]))
        self.assertEqual(en["worth_head"], "5 things worth a look")
        first = en["worth"][0]
        self.assertEqual((first["label"], first["who"], first["amount"], first["work"]),
                         ("Busy, no progress", "Atlas", "$24.00", "task 102 · Add rate limit headers"))
        # Anchors are the statement's own card ids.
        page = statement.render_statement(statement.build_demo(load_demo()), "en", demo=True)
        for row in sp["worth"]:
            self.assertIn(f'id="{row["anchor"]}"', page)
        self.assertNotIn("<", json.dumps(sp["text"]))       # plain text, no markup

    def test_redacted_block_has_no_title_or_note(self):
        _code, data = run_json("--demo", "--json", "--spend", "--redact")
        text = json.dumps(data["spend"], ensure_ascii=False)
        for secret in ("Add rate limit headers", "Settings load from one file", "acme/"):
            self.assertNotIn(secret, text)

    def test_states_carry_no_numbers(self):
        for status in ("error", "waiting", "off"):
            sp = statement.json_view({**statement.waiting_model(), "status": status})
            self.assertEqual(sp["status"], status)
            self.assertEqual((sp["kpis"], sp["worth"]), ([], []))
            for t in sp["text"].values():
                self.assertTrue(t["state"])
                self.assertEqual((t["headline"], t["kpis"], t["worth"]), ("", [], []))

    def test_pending_is_named(self):
        s, recs, wins = busy_scenario()
        pm = pm_of(s, spend_of(s, conf(), recs, windows=wins, commits=Commits()),
                   pending={"closers": 0, "lookups": 0, "logs": 2, "total": 2})
        sp = statement.json_view(pm)
        self.assertEqual(sp["pending"]["total"], 2)
        self.assertIn("not final", sp["text"]["en"]["collecting"])
        self.assertIn("還不是最終的", sp["text"]["zh-TW"]["collecting"])

    def test_unpriced_only_is_not_zero(self):
        snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
        sp = statement.json_view(pm_of(snap, spend_of(snap, conf(), [rec(2, "b1", "i1", 40_000, model="unknown-model")])))
        self.assertNotRegex(json.dumps(sp), r"\$0(?:\.0+)?\b")


class PanelStringsTest(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        en, zh = SPEND_PANEL_STRINGS["en"], SPEND_PANEL_STRINGS["zh-TW"]
        self.assertEqual(set(en), set(zh))
        fields = re.compile(r"\{(\w+)")
        for key in en:
            self.assertEqual(set(fields.findall(en[key])), set(fields.findall(zh[key])), key)

    def test_pseudo_has_every_key_bracketed(self):
        t = panel_strings("pseudo")
        for key in SPEND_PANEL_STRINGS["en"]:
            self.assertTrue(t[key].startswith("["), key)

    def test_no_unused_keys(self):
        used = set()
        read = dict.__getitem__

        def record(table, key):
            used.add(key)
            return read(table, key)

        s, recs, wins = busy_scenario()
        priced = pm_of(s, spend_of(s, conf(), recs, windows=wins, commits=Commits(), spin=None))
        snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
        tokens = pm_of(snap, spend_of(snap, conf(prices=None), [rec(2, "b1", "i1", 500)]))
        uncovered = pm_of(snap, spend_of(snap, conf(), [rec(2, "b1", "i1", 500, model="unknown-model")]))
        demo = statement.build_demo(load_demo())
        with mock.patch.object(Strings, "__getitem__", record):
            for lang in LANGUAGES:
                for pm in (priced, tokens, uncovered, demo, statement.waiting_model()):
                    for bot in list(pm["bots"].values()) + ["nobody"]:
                        statement.panel_spend(pm, bot, lang, "spend.html")
                    statement.json_view(pm)
        self.assertEqual(sorted(set(SPEND_PANEL_STRINGS["en"]) - used), [])


@unittest.skipUnless(os.environ.get("MONITOR_BROWSER_CHECK") == "1",
                     "set MONITOR_BROWSER_CHECK=1 to run the headless browser checks (needs Playwright)")
class PanelBrowserTest(unittest.TestCase):
    def test_section_fills_on_open_and_never_overflows_at_390_or_320(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            built = monitor.build_model(demo_args())
            sb = monitor.build_statement(demo_args())
            names = {"en": "index.html", "zh-TW": "index.zh-TW.html", "pseudo": "index.pseudo.html"}
            for lang, name in names.items():
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                    fh.write(monitor.render_for(built, lang, demo=True, names=names, spend=sb))
            base = "file:///" + tmp.replace("\\", "/") + "/"
            browser = p.chromium.launch()
            for w in (390, 320):
                page = browser.new_page(viewport={"width": w, "height": 844})
                for lang, name in names.items():
                    for bot in ("Atlas", "Juno", "Mira"):
                        page.goto(base + name + "#bot=" + bot)
                        panel = page.locator(f'.botpanel[data-panel-for="{bot}"]')
                        self.assertTrue(panel.is_visible(), (lang, bot))
                        body = panel.locator(".bp-spend-body")
                        self.assertEqual(body.get_attribute("data-filled"), "1", (lang, bot, w))
                        body.scroll_into_view_if_needed()
                        over = page.evaluate("""() => {
                            const p = document.querySelector('.botpanel:not([hidden])');
                            const r = p.getBoundingClientRect(); const bad = [];
                            for (const n of p.querySelectorAll('.bp-spend *')) {
                              const b = n.getBoundingClientRect();
                              if (b.width && (b.right > r.right + 0.5 || b.left < r.left - 0.5)) bad.push(n.className || n.tagName);
                            }
                            return {bad, sw: p.scrollWidth, cw: p.clientWidth, doc: document.documentElement.scrollWidth};
                        }""")
                        self.assertEqual(over["bad"], [], (lang, bot, w))
                        self.assertLessEqual(over["sw"], over["cw"], (lang, bot, w))
                        # Not the page's own scrollWidth: at 320 px the pseudo inbox cards behind the panel
                        # are wider than the screen already on main (not part of the panel).
                page.close()
            browser.close()
