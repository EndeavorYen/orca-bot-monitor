"""The spend statement page (design manager-view.md §5 option B, §6 M-3).

Everything here is made up: the demo statement (demo/spend.json over demo/snapshot.json) and small
hand-made spend models. No test reads a real log, the Orca CLI or config.local.json.
"""
import json
import os
import re
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

import monitor
from botmonitor import config as config_mod
from botmonitor import serve, statement
from botmonitor.i18n import SPEND_STRINGS, Strings, spend_strings
from botmonitor.source import load_demo
from tests.test_spend import (Commits, busy_scenario, conf, dlink, evt, mksnap, rec, sitem, spend_of)
from tests.test_i18n import demo_args, visible_text

LANGS = ("en", "zh-TW", "pseudo")
UID = re.compile(r"(?:atlas|juno|orion|vega|lyra|nova|rigel|mira)-item-\d+|ctx_\w+|\bi\d\b")


def demo_page(lang="en", period="7d", redact=False, **kw):
    pm = statement.build_demo(load_demo(), redact=redact, title="Demo bot team")
    return statement.render_statement(pm, lang, period=period, demo=True, **kw)


def page_of(snap, model, lang="en", **kw):
    pm = statement.page_model(snap, model, redact=kw.pop("redact", False))
    pending = kw.pop("pending", None)
    if pending:
        pm["pending"] = pending
    return statement.render_statement(pm, lang, **kw)


def period_html(page, key):
    """One period's section of a statement page."""
    return re.split(r'<section class="s-period[^"]*" data-period="' + key + '">', page, maxsplit=1)[1].split('<section class="s-period', 1)[0]


class DemoStatementTest(unittest.TestCase):
    def test_headline_kpis_and_sections_in_order(self):
        for lang, head in (("en", "Spent $154, delivered 34"), ("zh-TW", "花了 $154，交付 34 件")):
            week = period_html(demo_page(lang), "7d")
            self.assertIn(f'>{head}</h1>', week)
            order = [week.index(x) for x in ('class="st-head', 'class="s-kpis"', 'class="s-card s-where"',
                                              'class="s-look-h"', SPEND_STRINGS[lang]["checked_h"], 'class="s-ledger"')]
            self.assertEqual(order, sorted(order), lang)
            # Money is always an estimate with the price table's date.
            self.assertIn("2026-02-15", week)

    def test_both_periods_are_in_the_page_and_the_query_picks_one(self):
        page = demo_page(period="30d")
        self.assertIn('data-period="30d"><head>', page)
        self.assertIn('<a href="?period=30d" data-period-to="30d" aria-current="page">', page)
        self.assertIn('<section class="s-period" data-period="7d">', page)
        self.assertNotIn('class="s-period s-pending"', page)
        self.assertIn("Spent $162, delivered 45", period_html(page, "30d"))
        self.assertEqual(statement.period_of("bogus"), "7d")

    def test_worth_a_look_is_sorted_by_amount_and_one_click_from_evidence(self):
        week = period_html(demo_page(), "7d")
        amounts = [float(x.replace(",", "")) for x in re.findall(r'<span class="s-amt">\$([\d.,]+)</span>', week)]
        self.assertEqual(amounts, sorted(amounts, reverse=True))
        self.assertEqual(len(amounts), 4)                       # the overlap has no amount of its own
        self.assertEqual(week.count('class="s-flag '), 5)
        first = week.split('id="look-7-1"', 1)[1].split("</ul></li>", 1)[0]
        self.assertIn("Busy, no progress", first)
        # The bot's panel in the inbox, and the task: one click each.
        self.assertIn('href="index.html#bot=Atlas"', first)
        self.assertIn('data-copy="orca bot item show 102"', first)
        # The headline names the first entry and links down to it.
        self.assertIn('<p class="st-first"><a href="#look-7-1">Worth a look first: Busy, no progress · Atlas · $24.00 ↓</a>', week)
        # The evidence values themselves are listed.
        for text in ("4 helpers sent since", "No status change since the first helper", "No new PR, URL or file link",
                     "No new commit in its folder", "8.3× the bot"):
            self.assertIn(text, first)
        overlap = week.split('class="s-flag l-overlap"', 1)[1].split("</ul></li>", 1)[0]
        self.assertIn("Juno details", overlap)
        self.assertIn("Vega details", overlap)
        self.assertIn("acme/web-app#212", overlap)

    def test_checked_not_flagged_says_why(self):
        week = period_html(demo_page(), "7d")
        self.assertIn("you set this bot up for research or review, where no PR is normal", week)
        self.assertIn("the task is waiting on your answer", week)

    def test_ledger_has_no_rank_or_score(self):
        page = demo_page()
        ledger = period_html(page, "7d").split('class="s-ledger"', 1)[1]
        self.assertEqual(re.findall(r'<th scope="row">([A-Za-z]+)', ledger),
                         ["Atlas", "Vega", "Orion", "Juno", "Mira", "Rigel", "Nova", "Lyra"])   # by spend
        for word in ("rank", "score", "#1", "best", "worst"):
            self.assertNotIn(word, visible_text(ledger).lower().replace("no scores and no ranks", ""))

    def test_close_note_is_sanitized_and_redact_hides_titles_notes_ids(self):
        plain = demo_page()
        self.assertIn("Done means: Settings load from one file and the old loader is gone", plain)
        self.assertIn("Closing note: Moved the loader, details in run commit", plain)
        for noise in ("example.invalid", "e123456", "9f8e7d6c5b"):
            self.assertNotIn(noise, plain)
        for lang in LANGS:
            page = demo_page(lang, redact=True)
            text = visible_text(page)
            for secret in ("Migrate config loader", "Add rate limit headers", "Settings load", "Moved the loader",
                           "orca bot item show", "acme/web-app#212"):
                self.assertNotIn(secret, page, (lang, secret))
            self.assertEqual(UID.findall(page), [], lang)
            self.assertNotRegex(text, r"(?:task|工作) \d")
        self.assertEqual(UID.findall(plain), [])        # never an item uid or a dispatch id, redacted or not

    def test_pseudo_has_no_plain_english_from_the_table(self):
        page = demo_page("pseudo")
        text = visible_text(page)
        for key in ("look_sub", "checked_h", "ledger_sub", "where_h", "kpi_waiting"):
            self.assertNotIn(SPEND_STRINGS["en"][key], text, key)
        self.assertIn("[", text)


class NegativeTest(unittest.TestCase):
    def test_zero_spend_and_zero_delivery_says_so(self):
        snap = mksnap([], [])
        page = page_of(snap, spend_of(snap, conf(), []))
        self.assertIn(">No spend this period</h1>", page)
        self.assertIn("Nothing delivered", page)
        self.assertIn("No tokens in this period", page)
        zh = page_of(snap, spend_of(snap, conf(), []), "zh-TW")
        self.assertIn(">這段期間沒有花費</h1>", zh)

    def test_everything_unattributed_warns_and_lists_no_ledger(self):
        snap = mksnap([sitem("i1", "in_progress")])
        page = page_of(snap, spend_of(snap, conf(), [rec(2, None, None, 5000), rec(3, None, None, 4000)]))
        week = period_html(page, "7d")
        self.assertIn("Low coverage: only 0% of tokens", week)
        self.assertIn("None of the tokens could be tied to a bot", week)
        self.assertNotIn('class="s-ledger"', week)

    def test_no_price_table_shows_tokens_only(self):
        snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
        model = spend_of(snap, conf(prices=None), [rec(2, "b1", "i1", 1_500_000)])
        page = page_of(snap, model)
        week = period_html(page, "7d")
        self.assertIn(">Used 1.5M tokens, delivered 0</h1>", week)
        self.assertIn("No price table, so this shows tokens, not money", week)
        self.assertNotIn("$", visible_text(week))
        self.assertIn("Where the tokens went", week)

    def test_stale_price_table_warns(self):
        snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
        old = conf(prices={**conf()["prices"], "as_of": "2020-01-01"})
        page = page_of(snap, spend_of(snap, old, [rec(2, "b1", "i1", 1000)]))
        self.assertIn("The price table is more than 90 days old (2020-01-01)", page)

    def test_not_evaluated_never_reads_as_zero_or_clean(self):
        snap = mksnap([sitem("c1", "canceled", 60, 4)])
        model = spend_of(snap, conf(), [rec(10, "b1", "c1", 500)])
        week = period_html(page_of(snap, model), "7d")
        # No spin source: the Spinning KPI says "Not checked", never $0.00.
        kpi = week.split('<div class="s-l">Spinning</div>', 1)[1].split("</div></div>", 1)[0]
        self.assertIn("Not checked", kpi)
        self.assertNotIn("$0", kpi)
        self.assertIn("Not checked this time", week)
        for label, why in (("Spinning", "the spinning rules did not run"), ("Who canceled a task", "who closed a task cannot be read"),
                           ("Overlap with another bot", "there is no list of formal hand-offs between bots"),
                           ("Busy, no progress", "git history cannot be read here")):
            self.assertIn(f"{label}: {why}", week)
        self.assertIn("not checked: who closed a task cannot be read", week)     # its bucket in the legend

    def test_pending_shows_collecting_not_final_numbers(self):
        snap, recs, wins = busy_scenario()
        model = spend_of(snap, conf(), recs, windows=wins, commits=Commits())
        page = page_of(snap, model, pending={"closers": 3, "lookups": 2, "logs": 0, "total": 5})
        week = period_html(page, "7d")
        self.assertIn(">Still collecting: 5 left</h1>", week)
        self.assertIn("Not final", week)
        self.assertIn("Still reading: who closed 3 tasks · 2 helpers&#x27; folders.", week)
        self.assertNotRegex(week, r"<h1[^>]*>Spent")
        self.assertIn('<section class="s-period s-pending" data-period="7d">', page)    # faded below the headline
        # The model's own count reaches the page model.
        pm = statement.page_model(snap, {**model, "closer_events_pending": 4},
                                  {"sources": {"orca_cli": {"pending_lookups": 1}, "claude_logs": {"pending": 2}}})
        self.assertEqual(pm["pending"], {"closers": 4, "lookups": 1, "logs": 2, "total": 7})

    def test_off_and_error(self):
        pm = statement.page_model(mksnap([]), {"status": "off"})
        self.assertIn("Token reading is off", statement.render_statement(pm, "en"))
        pm = statement.page_model(mksnap([]), {"status": "error"})
        self.assertIn("could not be built this time", statement.render_statement(pm, "en"))

    def test_owner_wording_from_config_changes_only_the_label(self):
        wording = {"busy_no_progress": {"zh-TW": "忙但沒進展", "en": "Busy without progress"}, "bogus": {"en": "x"},
                   "overlap": {"en": "{evil}"}}
        t = spend_strings("zh-TW", wording)
        self.assertEqual(t["label_busy_no_progress"], "忙但沒進展")
        self.assertEqual(spend_strings("en", wording)["label_overlap"], "Overlap with another bot")
        page = demo_page("zh-TW", wording=wording)
        self.assertIn("忙但沒進展", page)
        self.assertNotIn("很忙、沒進度", page)
        for word in ("裝忙", "冗員"):
            self.assertNotIn(word, demo_page("zh-TW"))
            self.assertNotIn(word, json.dumps(SPEND_STRINGS, ensure_ascii=False))
        self.assertIsNone(config_mod.DEFAULTS["spend_wording"])


class StringsTest(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        fields = re.compile(r"\{(\w+)")
        base = lambda k: k.rsplit(".", 1)[0] if k.endswith((".one", ".other")) else k
        en, zh = SPEND_STRINGS["en"], SPEND_STRINGS["zh-TW"]
        self.assertEqual({base(k) for k in en}, {base(k) for k in zh})
        for key in en:
            if key in zh:
                self.assertEqual(set(fields.findall(en[key])), set(fields.findall(zh[key])), key)

    def test_no_unused_keys(self):
        used = set()
        read = dict.__getitem__

        def record(table, key):
            used.add(key)
            return read(table, key)

        with mock.patch.object(Strings, "__getitem__", record), mock.patch.object(Strings, "__contains__",
                                                                                   lambda tb, k: used.add(k) or dict.__contains__(tb, k)):
            for lang in ("en", "zh-TW"):
                for redact in (False, True):
                    for period in statement.PERIODS:
                        demo_page(lang, period, redact=redact)
                for snap, model, pending in coverage_models():
                    page_of(snap, model, lang, pending=pending)
                for status in ("off", "error", "waiting"):
                    statement.render_statement({**statement.waiting_model(), "status": status}, lang)
        base = {k.rsplit(".", 1)[0] if k.endswith((".one", ".other")) else k for k in SPEND_STRINGS["en"]}
        used_base = {k.rsplit(".", 1)[0] if k.endswith((".one", ".other")) else k for k in used}
        # Reason texts are looked up by the model's codes; ReasonCodeTest checks those both ways.
        self.assertEqual(sorted(k for k in base - used_base if not k.startswith(("why_", "ne_"))), [])


class ReasonCodeTest(unittest.TestCase):
    """Every reason code the spend model can give has words, and every reason text has a code."""

    def codes(self):
        import inspect
        from botmonitor import spend
        src = inspect.getsource(spend)
        why = set(re.findall(r'_entry\("\w+", "(\w+)"', src)) | set(re.findall(r'why(?:, extra)? = "(\w+)"', src))
        why |= set(re.findall(r'\(\s*"(\w+)",\s*\{"listed_days"', src))
        why |= {"needs_you", "owner_paused", "bot_paused", "watching"}
        ne = set(re.findall(r'"(\w+_(?:unavailable|incomplete|unverifiable|pending|unmatched))"', src))
        return why, ne

    def test_both_ways(self):
        why, ne = self.codes()
        en = SPEND_STRINGS["en"]
        self.assertEqual(sorted(c for c in why if f"why_{c}" not in en), [])
        ne_codes = {c for c in ne if not c.startswith(("closer_unverifiable", "bot_age_unverifiable", "handoff_unverifiable"))
                    or c in ("bot_age_unverifiable",)}
        missing = sorted(c for c in ne_codes if f"ne_{c}" not in en and f"why_{c}" not in en)
        self.assertEqual(missing, [])
        known = {k[4:] for k in en if k.startswith("why_")} - {"unknown", "waiting_on_you_tokens"}
        self.assertEqual(sorted(known - why), [])
        ne_known = {k[3:] for k in en if k.startswith("ne_")} - {"unknown"}
        self.assertEqual(sorted(ne_known - ne), [])


def coverage_models():
    """Hand-made spend models that reach what the demo does not."""
    empty = mksnap([], [])
    yield empty, spend_of(empty, conf(), []), None
    snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
    yield snap, spend_of(snap, conf(prices=None), [rec(2, "b1", "i1", 1_500_000), rec(2, None, None, 10)]), None
    snap = mksnap([sitem("c1", "canceled", 60, 4), sitem("i1", "in_progress")])
    yield snap, spend_of(snap, conf(prices={**conf()["prices"], "as_of": None}), [rec(10, "b1", "c1", 500)]), None
    s, recs, wins = busy_scenario()
    yield s, spend_of(s, conf(), recs, windows=wins, commits=Commits(), spin=[]), {"closers": 1, "lookups": 1, "logs": 1, "total": 3}
    s, recs, wins = busy_scenario()
    yield s, spend_of(s, conf(prices=None), recs, windows=wins, commits=Commits()), {"closers": 0, "lookups": 0, "logs": 1, "total": 1}
    s, recs, wins = busy_scenario()
    yield s, spend_of(s, conf(), recs + [rec(3, "b1", "i2", tokens=[9000, 0, 0, 0, 0], model="unknown-model")],
                      windows=wins, commits=Commits(), spin=[{"bot": "b1", "item": None, "start": 0, "end": None}],
                      spin_gaps=["s3_events_unavailable"], read_days=7, closed_item_days=7, runs_days=7), None
    # Pending owner, a canceled item by the bot, a done item with nothing to check, 30-day labels.
    items = [sitem("i1", "done", 60, 4, doneMeans="Ship it", closeNote="done"), sitem("c1", "canceled", 60, 4),
             sitem("n1", "needs_you", 60), sitem("p1", "planned", 60, snoozedUntil=10**15)]
    events = {"i1": [evt(4, to="done", actor="bot")], "c1": [evt(4, to="canceled", actor="bot")], "n1": [], "p1": []}
    snap = mksnap(items, [sitem("i9", "in_progress", 900)], events=events, created=200)
    snap["items"]["b1"][0]["links"] = [dlink("ctx_q1", 10, 5)]
    recs = [rec(10, "b1", "i1", 500), rec(10, "b1", "c1", 300), rec(10, "b1", "n1", 90000), rec(10, "b1", "p1", 90000),
            rec(10, "b2", "i9", 100), rec(24 * 20, "b2", "i9", 100)]
    from tests.test_spend import window
    # Everything unattributed; an item that is not in the list.
    snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
    yield snap, spend_of(snap, conf(), [rec(2, None, None, 5000), rec(3, "b1", "ghost", 10)]), None
    yield snap, spend_of(snap, conf(), [rec(2, None, None, 5000)]), None
    unread = mksnap([sitem("i1", "in_progress")])               # no events: whether it moved is unknown
    yield unread, spend_of(unread, conf(), [rec(2, "b1", "i1", 500)]), None
    # Nothing checked; both bots idle for 30 days.
    idle = mksnap([], [], created=200)
    yield idle, spend_of(idle, conf(), [], read_days=30), None
    # A research bot that looks busy, reset by the owner; an older PR with a web page; a shared folder.
    s, recs, wins = busy_scenario()
    s["events"]["i1"].append(evt(35, "commented", actor="owner", eid="o1"))
    s["items"]["b1"][0]["links"].append({"kind": "pr", "ref": "o/r#9", "url": "https://example.test/o/r/pull/9",
                                         "pr": {"ref": "o/r#9", "state": "open"}})
    s["events"]["i1"].append({"id": "l1", "kind": "linked", "at": s["now"] - 24 * 9 * 3600 * 1000, "actor": "bot",
                              "links": ["pr:o/r#9"]})
    s["items"]["b2"].append(sitem("i7", "in_progress", 100, links=[dlink("ctx_b9", 30, 29)]))
    wins["ctx_b9"] = window("b2", "i7", 30, 29, "/srv/fx/wt-a")
    yield s, spend_of(s, conf(roles={"Atlas": "research"}), recs, windows=wins, commits=Commits(), handoffs=[]), None
    s, recs, wins = busy_scenario()
    s["events"]["i1"].append(evt(35, "commented", actor="owner", eid="o1"))
    yield s, spend_of(s, conf(), recs, windows=wins, commits=Commits()), None
    # Done with nothing to check and no "done means".
    s = mksnap([sitem("i1", "done", 60, 4, links=[dlink("ctx_q2", 10, 5)])], events={"i1": [evt(4, to="done", actor="bot")]})
    yield s, spend_of(s, conf(), [rec(10, "b1", "i1", 500)], windows={"ctx_q2": window("b1", "i1", 10, 5, "/srv/fx/wt-q")},
                      commits=Commits()), None
    yield snap, spend_of(snap, conf(), recs, windows={"ctx_q1": window("b1", "i1", 10, 5, "/srv/fx/wt-q")},
                         commits=Commits(), handoffs=[], read_days=30), None


class StaticTest(unittest.TestCase):
    def run_main(self, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            boom = mock.Mock(side_effect=AssertionError("demo mode must not call Orca"))
            with mock.patch("botmonitor.source.subprocess.run", boom), mock.patch.object(monitor, "collect", boom), \
                    mock.patch("sys.stdout"):
                code = monitor.main(["--demo", "--out", os.path.join(tmp, "index.html"), *extra])
            self.assertEqual(code, 0)
            out = {}
            for name in sorted(os.listdir(tmp)):
                with open(os.path.join(tmp, name), encoding="utf-8") as fh:
                    out[name] = fh.read()
            return out

    def test_spend_flag_writes_the_statement_in_both_languages(self):
        self.assertEqual(sorted(self.run_main()), ["index.html", "index.zh-TW.html"])
        files = self.run_main("--spend")
        self.assertEqual(sorted(files), ["index.html", "index.zh-TW.html", "spend.html", "spend.zh-TW.html"])
        self.assertIn('<html lang="zh-Hant"', files["spend.zh-TW.html"])
        self.assertIn('href="index.zh-TW.html">← 回收件匣', files["spend.zh-TW.html"])
        self.assertIn('<a href="spend.html" hreflang="en"', files["spend.zh-TW.html"])
        # The inbox links to it beside the Team heading and in the footer, and shows no money.
        for name, href, text in (("index.html", "spend.html", "Spend and output"), ("index.zh-TW.html", "spend.zh-TW.html", "花費與產出")):
            inbox = files[name]
            self.assertIn(f'<div class="teamlink"><a class="spendlink" href="{href}">{text} →</a></div><details class="fold" id="sec-team"', inbox)
            self.assertIn(f'<p><a class="spendfoot" href="{href}">{text} →</a></p></footer>', inbox)
            self.assertNotIn("$", visible_text(inbox.split('<main id="inbox">', 1)[1].split("</main>", 1)[0]))

    def test_demo_inbox_model_keeps_spend_off(self):
        built = monitor.build_model(demo_args())
        self.assertEqual(built["model"]["spend"], {"status": "demo"})


class ServeTest(unittest.TestCase):
    def test_statement_builds_off_the_request_and_never_blocks_the_inbox(self):
        release = threading.Event()
        calls = []

        def slow_build():
            calls.append(1)
            release.wait(10)
            return monitor.build_statement(demo_args())

        def inbox_build():
            return monitor.build_model(demo_args())

        live = {"poll": 10, "ttl": 30}
        cache = serve.PageCache(inbox_build, ttl=60, render=lambda built, lang: monitor.render_for(built, lang, demo=True, live=live),
                                pick=lambda requested, accept, chosen=None: "en")
        spend_cache = serve.BackgroundCache(slow_build, lambda built, lang, period: monitor.render_statement_for(
            built, lang, demo=True, live=live, period=period), ttl=60)
        waiting = lambda lang, error=None: monitor.render_statement_for({"page": statement.waiting_model()}, lang, live=live)
        server = serve.make_server(cache, lambda lang: "waiting", port=0, statement=(spend_cache, waiting))
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

        def get(path):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
                return resp.read().decode("utf-8")
        try:
            first = get("/en/spend")
            self.assertIn("Reading token logs and Orca", first)
            self.assertIn('http-equiv="refresh"', first)
            inbox = get("/en/")                              # answers while the statement is still building
            self.assertIn('<a class="spendlink" href="spend">', inbox)
            self.assertIn("Reading token logs", get("/en/spend?period=30d"))
            self.assertEqual(len(calls), 1)                  # one build at a time
            release.set()
            for _ in range(100):
                if spend_cache.value is not None:
                    break
                threading.Event().wait(0.05)
            page = get("/en/spend?period=30d")
            self.assertIn('data-period="30d"><head>', page)
            self.assertIn("Spent $162, delivered 45", page)
            self.assertIn('href="./#bot=Atlas"', page)
            self.assertIn('<a href="/zh-TW/spend" hreflang="zh-Hant"', page)
            self.assertIn("花了 $154，交付 34 件", get("/zh-TW/spend"))
        finally:
            release.set()
            server.shutdown()
            server.server_close()


@unittest.skipUnless(os.environ.get("MONITOR_BROWSER_CHECK") == "1",
                     "set MONITOR_BROWSER_CHECK=1 to run the headless browser checks (needs Playwright)")
class BrowserTest(unittest.TestCase):
    def test_first_screen_overflow_and_one_click_to_a_bot_panel(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            built = monitor.build_model(demo_args())
            names = monitor.static_names("index.html", "en")
            sb = monitor.build_statement(demo_args())
            files = {}
            for lang in LANGS:
                files[lang] = statement.static_name(lang)
                with open(os.path.join(tmp, files[lang]), "w", encoding="utf-8") as fh:
                    fh.write(monitor.render_statement_for(sb, lang, demo=True, names=names))
            for code, name in names.items():
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                    fh.write(monitor.render_for(built, code, demo=True, names=names))
            base = "file:///" + tmp.replace("\\", "/") + "/"
            browser = p.chromium.launch()
            for w, h in ((1366, 768), (390, 844)):
                page = browser.new_page(viewport={"width": w, "height": h})
                for lang in LANGS:
                    for period in ("7d", "30d"):
                        page.goto(base + files[lang] + f"?period={period}")
                        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w, (lang, w))
                        for sel in (f'.s-period[data-period="{period}"] .st-head h1', f'.s-period[data-period="{period}"] .st-first a'):
                            box = page.locator(sel).bounding_box()
                            self.assertIsNotNone(box, (sel, lang, w))
                            self.assertLessEqual(box["y"] + box["height"], h, (sel, lang, w))
                page.goto(base + "spend.html")
                page.click('#look-7-1 a.linkbtn[href*="#bot="]')
                page.wait_for_url("**/index.html#bot=Atlas")
                page.locator('.botpanel[data-panel-for="Atlas"]').wait_for(state="visible", timeout=3000)
                # The period switch flips without a reload.
                page.goto(base + "spend.html")
                page.click('[data-period-to="30d"]')
                self.assertTrue(page.locator('.s-period[data-period="30d"] .st-head h1').is_visible())
                self.assertFalse(page.locator('.s-period[data-period="7d"] .st-head h1').is_visible())
                page.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
