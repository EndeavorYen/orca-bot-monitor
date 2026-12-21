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
from html import escape as html_escape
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
        for lang, head in (("en", "≈ $154 spent, 34 delivered"), ("zh-TW", "估計花了 $154，交付 34 件")):
            week = period_html(demo_page(lang), "7d")
            self.assertRegex(week, r'<h1 id="st-h-7">' + re.escape(head) + " <small")   # the money itself says "estimate"
            order = [week.index(x) for x in ('class="st-head', 'class="s-kpis"', 'class="s-card s-where"',
                                              'class="s-look-h"', SPEND_STRINGS[lang]["checked_h"], 'class="s-ledger"')]
            self.assertEqual(order, sorted(order), lang)
            # Money is always an estimate with the price table's date.
            self.assertIn("2026-02-15", week)
        # The headline count is the sum of parts that do not overlap ("to check" no longer holds merged).
        week = period_html(demo_page(), "7d")
        self.assertIn("34 delivered = 28 merged + 3 with a PR or link, not merged + 3 said done by a research bot", week)
        self.assertIn("交付 34 件 = 28 件已 merge + 3 件有 PR 或連結、還沒 merge + 3 件研究型 bot 回報完成",
                      period_html(demo_page("zh-TW"), "7d"))
        self.assertNotIn("to check (", week)

    def test_kpis_share_the_headline_numbers(self):
        week = period_html(demo_page(), "7d")
        kpis = visible_text(week.split('class="s-kpis"', 1)[1].split("</div></div></div>", 1)[0])
        # Cost per delivered task is the headline's spend over the headline's count (154.12 / 34), said on the card.
        self.assertIn("$4.53", kpis)
        self.assertIn("The headline's spend ÷ tasks delivered", kpis)
        # Spend worth a look is a key number; "not tied to a bot" moved under the bar.
        self.assertIn("Spend worth a look", kpis)
        self.assertIn("$39.00", kpis)
        self.assertIn("25% of the headline.", kpis)
        self.assertNotIn("Not tied to a bot", kpis)
        where = week.split('class="s-card s-where"', 1)[1].split('class="s-look-h"', 1)[0]
        self.assertIn("Not tied to a bot: $6.24 (4.0%)", visible_text(where))
        self.assertIn('class="s-brace"', where)                    # the three waste parts, bracketed on the bar
        self.assertIn("Worth a look: 25%", visible_text(where))
        self.assertEqual(where.count('class="s-cand"'), 2)         # not moving + spinning (no bot-canceled spend)

    def test_legend_total_matches_the_headline(self):
        week = period_html(demo_page(), "7d")
        legend = week.split('<ul class="s-legend">', 1)[1].split("</ul>", 1)[0]
        parts = [float(x) for x in re.findall(r"<b>\$([\d.]+)", legend)]
        self.assertAlmostEqual(sum(parts), 154.12, places=2)
        self.assertIn("Total $154.12 + 28k tokens unpriced, the same as the headline", visible_text(week))

    def test_both_periods_are_in_the_page_and_the_query_picks_one(self):
        page = demo_page(period="30d")
        self.assertIn('data-period="30d"><head>', page)
        self.assertIn('<a href="?period=30d" data-period-to="30d" aria-current="page">', page)
        self.assertIn('<section class="s-period" data-period="7d">', page)
        self.assertNotIn('class="s-period s-pending"', page)
        self.assertIn("≈ $162 spent, 45 delivered", period_html(page, "30d"))
        self.assertEqual(statement.period_of("bogus"), "7d")

    def test_worth_a_look_is_sorted_by_amount_and_one_click_from_evidence(self):
        week = period_html(demo_page(), "7d")
        flags = week.split('<ol class="s-flags">', 1)[1].split("</ol>", 1)[0]
        amounts = [float(x.replace(",", "")) for x in re.findall(r'<span class="s-amt">\$([\d.,]+)</span>', flags)]
        self.assertEqual(amounts, sorted(amounts, reverse=True))
        self.assertEqual(len(amounts), 4)                       # the overlap has no amount of its own
        self.assertEqual(week.count('class="s-flag '), 5)
        self.assertIn("2 of them come from the 30-day checks.", week)
        first = week.split('id="look-7-1"', 1)[1].split("</ul></li>", 1)[0]
        self.assertIn("Busy, no progress", first)
        # The bot's panel in the inbox, which names this flag and leads back here; and the task: one click each.
        self.assertIn('href="index.html#bot=Atlas&amp;flag=', first)
        self.assertIn("&amp;back=spend.html%3Fperiod%3D7d%23look-7-1", first)
        self.assertIn("flag=The%20spend%20statement%20flagged%20%E2%80%9CBusy%2C%20no%20progress%E2%80%9D%3A%20task%20102%20%C2%B7%20%2424.00", first)
        self.assertIn('data-copy="orca bot item show 102"', first)
        self.assertIn(">Copy the command to open task 102</button>", first)
        # The headline names the first entry (label, bot, amount, first evidence) and links down to it.
        self.assertIn('<div class="st-first"><a href="#look-7-1">Worth a look first: Busy, no progress · Atlas · $24.00 ↓</a>'
                      '<p class="s-first-ev">Spent $24.00 on this task in the period, 8.3× the bot&#x27;s median per task</p></div>', week)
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
        zh = visible_text(period_html(demo_page("zh-TW"), "7d"))
        self.assertIn("看過了，沒有列出來的原因", zh)
        # Full-width separator, one sentence with no second colon, then the amount and the bots' panels.
        row = period_html(demo_page("zh-TW"), "7d").split("<b>Orion、Atlas</b>", 1)[1].split("</li>", 1)[0]
        self.assertIn("：2 件「很忙、沒進度」沒列出，因為只有一個分身還在跑，是長任務，不是重複", row)
        self.assertIn('<span class="s-amt">$18.00</span>', row)
        self.assertIn('href="index.zh-TW.html#bot=Orion"', demo_page("zh-TW", inbox_href="index.zh-TW.html"))
        self.assertEqual(row.count('class="linkbtn"'), 2)

    def test_header_tab_order_follows_the_eye_and_the_footer_has_no_path(self):
        page = demo_page("zh-TW", links={"en": "spend.html"})
        top = page.split('<header class="top st-top">', 1)[1].split("</header>", 1)[0]
        self.assertLess(top.index('class="back"'), top.index('class="s-periods"'))
        self.assertLess(top.index('class="s-periods"'), top.index('hreflang='))
        self.assertNotIn("docs/design", page)
        self.assertNotIn(".st-top .langsw{order", page)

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
        self.assertNotIn("Total $0", visible_text(page))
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

    def test_a_price_table_that_prices_nothing_used_shows_tokens_never_zero(self):
        snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
        model = spend_of(snap, conf(), [rec(2, "b1", "i1", tokens=[1_500_000, 0, 0, 0, 0], model="unknown-model"),
                                        rec(3, None, None, tokens=[2000, 0, 0, 0, 0], model="unknown-model")])
        for lang in ("en", "zh-TW"):
            week = period_html(page_of(snap, model, lang), "7d")
            text = visible_text(week)
            self.assertNotIn("$", text, lang)
            self.assertIn(SPEND_STRINGS[lang]["prices_cover_none"], text)
        self.assertIn(">Used 1.5M tokens, delivered 0</h1>", period_html(page_of(snap, model), "7d"))

    def test_partly_unpriced_says_unpriced_on_every_row_that_holds_it(self):
        s, recs, wins = busy_scenario()
        recs = recs + [rec(3, "b2", None, tokens=[40_000, 0, 0, 0, 0], model="unknown-model")]
        model = spend_of(s, conf(), recs, windows=wins, commits=Commits())
        for lang, word in (("en", "Unpriced (40k tokens)"), ("zh-TW", "未定價（40k token）")):
            week = period_html(page_of(s, model, lang), "7d")
            ledger = week.split('class="s-ledger"', 1)[1]
            self.assertIn(word, ledger, lang)                           # a row with no price says so, not "—"
            self.assertIn(SPEND_STRINGS[lang]["head_unpriced"].format(tokens="40k"), week)
            juno = ledger.split(">Juno<", 1)[1].split("</tr>", 1)[0]
            self.assertIn(word, juno, lang)
            self.assertNotIn("—", juno)
        # Legend rows and the total name the unpriced tokens too.
        week = period_html(page_of(s, model), "7d")
        self.assertIn("<b>Unpriced (40k tokens)</b>", week)
        self.assertIn("+ 40k tokens unpriced, the same as the headline", visible_text(week))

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

    def test_an_empty_list_with_checks_missing_is_not_all_clear(self):
        snap = mksnap([sitem("c1", "canceled", 60, 4)])
        model = spend_of(snap, conf(), [rec(10, "b1", "c1", 500)])
        self.assertEqual(model["periods"]["7d"]["labels"], [])
        model = {**model, "labels_status": {**model["labels_status"], "busy_no_progress": "evaluated"}}   # one check ran
        for lang in ("en", "zh-TW"):
            week = period_html(page_of(snap, model, lang), "7d")
            n = week.count('class="s-ne-tag"')
            self.assertGreater(n, 0)
            head = SPEND_STRINGS[lang]["look_none_unchecked.other"].format(n=n)
            self.assertIn(f'<h2 class="s-look-h">{html_escape(head)}</h2>', week)
            self.assertNotIn(SPEND_STRINGS[lang]["look_none"] + "<", week)
            self.assertNotIn(SPEND_STRINGS[lang]["checked_none"], week)      # "nothing set aside" would read as clean
            # The not-checked list comes right after it.
            self.assertLess(week.index('class="s-look-h"'), week.index('id="not-checked-7"'))
            self.assertNotIn('class="s-flags"', week.split('id="not-checked-7"', 1)[0].split('class="s-look-h"', 1)[1])
        none_ran = {**model, "labels_status": {k: "not_evaluated:git_source_unavailable" for k in statement.STATUS_LABELS}}
        self.assertIn(SPEND_STRINGS["en"]["look_none_all"], page_of(snap, none_ran))
        all_ran = {**model, "labels_status": {k: "evaluated" for k in statement.STATUS_LABELS}}
        self.assertIn(">Nothing worth a look</h2>", page_of(snap, all_ran))

    def test_pending_shows_collecting_not_final_numbers(self):
        snap, recs, wins = busy_scenario()
        model = spend_of(snap, conf(), recs, windows=wins, commits=Commits())
        page = page_of(snap, model, pending={"closers": 3, "lookups": 2, "logs": 0, "total": 5})
        week = period_html(page, "7d")
        # The answer stays in the headline; a tag says the numbers are still filling in (no summed count).
        self.assertRegex(week, r'<h1[^>]*>≈ \$[\d.]+ spent, \d+ delivered')
        self.assertIn('<p class="s-tag" role="status">Numbers still filling in</p>', week)
        self.assertNotIn("5 left", week)
        self.assertIn("Still reading: who closed 3 tasks · 2 helpers&#x27; folders.", week)
        self.assertIn('<section class="s-period s-pending" data-period="7d">', page)
        # Nothing is faded or turned grey: the bar keeps its colours and the text its contrast.
        css = open(os.path.join(os.path.dirname(statement.__file__), "assets", "statement.css"), encoding="utf-8").read()
        pending_rules = [r for r in css.split("}") if ".s-pending" in r]
        self.assertTrue(pending_rules)
        for rule in pending_rules:
            self.assertNotIn("opacity", rule)
            self.assertNotIn("grayscale", rule)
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
                    page = statement.render_statement({**statement.waiting_model(), "status": status}, lang)
                serve.statement_alert(page, lang)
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
    # A price table that prices none of the models used, and one that prices only some.
    snap = mksnap([sitem("i1", "in_progress")], events={"i1": []})
    yield snap, spend_of(snap, conf(), [rec(2, "b1", "i1", tokens=[9000, 0, 0, 0, 0], model="unknown-model")]), None
    s, recs, wins = busy_scenario()
    yield s, spend_of(s, conf(), recs + [rec(3, "b2", None, tokens=[40_000, 0, 0, 0, 0], model="unknown-model")],
                      windows=wins, commits=Commits()), None
    # Every check ran and nothing was found or set aside.
    empty = mksnap([], [])
    m = spend_of(empty, conf(), [])
    m["labels_status"] = {k: "evaluated" for k in statement.STATUS_LABELS}
    for part in [*m["periods"].values(), m["redundancy"]]:
        part["checked_not_flagged"] = []
    yield empty, m, None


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
            self.assertIn("≈ $162 spent, 45 delivered", page)
            self.assertIn('href="./#bot=Atlas&amp;flag=', page)
            self.assertIn("&amp;back=spend%3Fperiod%3D30d%23look-30-1", page)
            self.assertIn('<a href="/zh-TW/spend" hreflang="zh-Hant"', page)
            self.assertIn("估計花了 $154，交付 34 件", get("/zh-TW/spend"))
            self.assertIn('data-period="30d"><head>', get("/spend?period=30d"))   # the redirect keeps the query
            self.assertNotIn("st-warn\" role=\"alert", page)
        finally:
            release.set()
            server.shutdown()
            server.server_close()


def wait_for(ok, seconds=10):
    for _ in range(int(seconds / 0.02)):
        if ok():
            return
        threading.Event().wait(0.02)
    raise AssertionError("timed out")


class BackgroundCacheErrorTest(unittest.TestCase):
    """A failed build or a page that cannot be drawn: the reader is told, the page retries, never a 500."""

    def serve(self, cache):
        waiting = lambda lang, error=None: monitor.render_statement_for(
            {"page": {**statement.waiting_model(), "status": "error" if error else "waiting"}}, lang, live={"poll": 10})
        inbox = serve.PageCache(lambda: monitor.build_model(demo_args()), ttl=60,
                                render=lambda built, lang: monitor.render_for(built, lang, demo=True, live={"poll": 10, "ttl": 30}),
                                pick=lambda requested, accept, chosen=None: "en")
        server = serve.make_server(inbox, lambda lang: "waiting", port=0, statement=(cache, waiting))
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        def get(path):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        return get

    def test_a_failed_build_after_a_good_one_warns_and_retries(self):
        built = monitor.build_statement(demo_args())
        runs = iter([built])

        def build():
            try:
                return next(runs)
            except StopIteration:
                raise RuntimeError("orca went away") from None
        clock = [0.0]
        cache = serve.BackgroundCache(build, lambda b, lang, period: monitor.render_statement_for(b, lang, demo=True, live={"poll": 10},
                                                                                              period=period),
                                      ttl=60, clock=lambda: clock[0])
        get = self.serve(cache)
        get("/en/spend")
        wait_for(lambda: cache.version == 1)
        status, page = get("/en/spend")
        self.assertEqual(status, 200)
        self.assertNotIn('role="alert"', page)
        clock[0] = 120.0                                    # due again; this build fails
        get("/en/spend")
        wait_for(lambda: cache.error is not None and not cache.running)
        status, page = get("/en/spend")
        self.assertEqual(status, 200)
        self.assertIn("≈ $154 spent", page)                 # the last good numbers stay
        self.assertIn('<p class="st-warn" role="alert">The last update failed, so these numbers may be out of date.', page)
        self.assertIn(f'<meta http-equiv="refresh" content="{serve.STATEMENT_RETRY}">', page)

    def test_a_page_that_cannot_be_drawn_is_the_error_page_not_a_500(self):
        def boom(*_a):
            raise ValueError("bad page")
        cache = serve.BackgroundCache(lambda: {"page": statement.waiting_model()}, boom, ttl=60)
        get = self.serve(cache)
        get("/zh-TW/spend")
        wait_for(lambda: cache.value is not None)
        status, page = get("/zh-TW/spend")
        self.assertEqual(status, 200)
        self.assertIn("這次無法產生週報", page)
        self.assertIn(f'content="{serve.STATEMENT_RETRY}"', page)

    def test_error_and_off_pages_retry(self):
        for st in ("error", "off"):
            pm = {**statement.waiting_model(), "status": st}
            page = monitor.render_statement_for({"page": pm}, "en", live={"poll": 10})
            self.assertIn(f'<meta http-equiv="refresh" content="{serve.STATEMENT_RETRY}">', page, st)


class NoteScrubTest(unittest.TestCase):
    def test_notes_lose_emails_paths_keys_file_uris_and_whole_uuids(self):
        # Built from pieces, so the privacy check of the repo does not read the made-up values as real ones.
        uuid = "-".join(("0f1e2d3c", "1111", "2222", "3333", "444455556666"))
        mail = "dev.team+ci" + "@" + "example.test"
        home = "/" + "home" + "/someone/w/x.log"
        note = (f"Done: see {uuid} and mail {mail}; logs in "
                f"C:\\Users\\someone\\work\\log.txt and {home}, also ~/w/y, key sk-AbC123xyz_456789, "
                "file:///D:/w/report.html, \\\\host\\share\\f, then shipped.")
        out = statement._safe_note(note)
        for leak in ("0f1e2d3c", "1111", "4444", "@", "example.test", "Users", "someone", "/home", "~/", "sk-", "AbC123",
                     "file:", "report.html", "host", "share"):
            self.assertNotIn(leak, out, leak)
        self.assertTrue(out.startswith("Done: see"))
        self.assertTrue(out.endswith("then shipped."))
        # What is plain text stays.
        self.assertEqual(statement._safe_note("Settings load from one file"), "Settings load from one file")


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
                        # The first screen: the headline and the first entry's summary with its first evidence.
                        for sel in (f'.s-period[data-period="{period}"] .st-head h1', f'.s-period[data-period="{period}"] .st-first a',
                                    f'.s-period[data-period="{period}"] .st-first .s-first-ev'):
                            box = page.locator(sel).bounding_box()
                            self.assertIsNotNone(box, (sel, lang, w))
                            self.assertLessEqual(box["y"] + box["height"], h, (sel, lang, w))
                page.close()
            # Narrow phones: no horizontal scroll, and every card with a copy button stays inside the page.
            for w in (390, 320):
                page = browser.new_page(viewport={"width": w, "height": 844})
                for lang in LANGS:
                    for period in ("7d", "30d"):
                        page.goto(base + files[lang] + f"?period={period}")
                        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w, (lang, w, period))
                        copies = page.locator(f'.s-period[data-period="{period}"] .s-flag button.copy')
                        self.assertGreater(copies.count(), 0, (lang, period))
                        for i in range(copies.count()):
                            for el in (copies.nth(i), copies.nth(i).locator("xpath=ancestor::li[contains(@class,'s-flag')]")):
                                box = el.bounding_box()
                                self.assertLessEqual(box["x"] + box["width"], w, (lang, w, period, i))
                page.close()
            for w, h in ((1366, 768), (390, 844)):
                page = browser.new_page(viewport={"width": w, "height": h})
                page.goto(base + "spend.html")
                page.click('#look-7-1 a.linkbtn[href*="#bot="]')
                page.wait_for_url("**/index.html#bot=Atlas")
                panel = page.locator('.botpanel[data-panel-for="Atlas"]')
                panel.wait_for(state="visible", timeout=3000)
                # The panel names the flag and says its spin check is a different one.
                note = panel.locator(".bp-from").inner_text()
                self.assertIn("Busy, no progress", note)
                self.assertIn("task 102", note)
                self.assertIn("$24.00", note)
                self.assertIn("failed schedules, not at spend", note)
                # Closing it goes back to the statement, at the entry it came from.
                panel.locator("[data-bp-close]").click()
                page.wait_for_url("**/spend.html?period=7d#look-7-1")
                # A plain #bot= link (from the inbox itself) has no note and stays in the inbox when closed.
                page.goto(base + "index.html#bot=Atlas")
                panel.wait_for(state="visible", timeout=3000)
                self.assertEqual(panel.locator(".bp-from").count(), 0)
                page.keyboard.press("Escape")
                self.assertIn("index.html", page.url)
                # Tab follows the eye: the first stop in the header is "back to the inbox".
                page.goto(base + "spend.html")
                page.keyboard.press("Tab")
                self.assertEqual(page.evaluate("document.activeElement.className"), "back")
                # The period switch flips without a reload.
                page.goto(base + "spend.html")
                page.click('[data-period-to="30d"]')
                self.assertTrue(page.locator('.s-period[data-period="30d"] .st-head h1').is_visible())
                self.assertFalse(page.locator('.s-period[data-period="7d"] .st-head h1').is_visible())
                page.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
