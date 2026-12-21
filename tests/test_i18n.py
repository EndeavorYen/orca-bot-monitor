"""i18n: language-neutral model, string tables, pseudo language, language switch, --serve per language.

PR-2 replaced the page layout on purpose, so the PR-1 differential test (the
page byte-for-byte equal to a committed origin/main golden, plus the switch)
no longer applies and the goldens are gone. What it protected is kept without
goldens: the switch is the only difference between a page with and without
links, and one model renders every language without being changed.
"""
import copy
import io
import json
import os
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import monitor
from botmonitor import config as config_mod
from botmonitor import i18n, serve
from botmonitor.analyze import analyze
from botmonitor.i18n import (LANGUAGES, STRINGS, Ref, Strings, browser_language, known_language, localize,
                             pick_language, strings)
from botmonitor.render import render_page, render_waiting_page
from botmonitor.source import load_demo
from tests.helpers import H, NOW, cfg, ev, item, snap, waiting, worker
from tests.test_demo_output import TextCollector, fixture_strings, words
from tests.test_redact import free_text

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = {"poll": 10, "ttl": 30}
SWITCH_PARTS = re.compile(r'<nav class="langsw".*?</nav>|<style id="langsw-css">.*?</style>'
                          r'|<script id="langsw-js">.*?</script>', re.S)


def demo_args(**kw):
    opts = dict(demo=True, config=None, fixture=None, lang=None, dump_snapshot=None, redact=False, refresh=None)
    opts.update(kw)
    return monitor.argparse.Namespace(**opts)


def run_static(*extra):
    """``monitor.py --demo --out <tmp>/out/page.html ...`` with Orca and config.local.json blocked: {file: html}."""
    with tempfile.TemporaryDirectory() as tmp:
        local = os.path.join(tmp, "config.local.json")
        with open(local, "w", encoding="utf-8") as fh:
            json.dump({"language": "zh-TW", "title": "SentinelTitle"}, fh)
        out_dir = os.path.join(tmp, "out")
        boom = mock.Mock(side_effect=AssertionError("demo mode must not call Orca"))
        with mock.patch.object(config_mod, "default_config_path", return_value=local), \
                mock.patch("botmonitor.source.subprocess.run", boom), mock.patch.object(monitor, "collect", boom), \
                mock.patch("sys.stdout"):
            code = monitor.main(["--demo", "--out", os.path.join(out_dir, "page.html"), *extra])
        assert code == 0, code
        pages = {}
        for name in sorted(os.listdir(out_dir)):
            with open(os.path.join(out_dir, name), encoding="utf-8") as fh:
                pages[name] = fh.read()
        return pages


def html_lang(page):
    return re.search(r'<html lang="([^"]+)"', page).group(1)


def visible_text(page):
    collector = TextCollector()
    collector.feed(page)
    return "\n".join(collector.chunks)


class SwitchOnlyTest(unittest.TestCase):
    """The language switch adds itself and nothing else; one model renders both languages."""

    def test_static_pages_differ_from_plain_render_only_by_the_switch(self):
        built = monitor.build_model(demo_args())
        for default in ("en", "zh-TW"):
            pages = run_static("--lang", default)
            other = "zh-TW" if default == "en" else "en"
            self.assertEqual(sorted(pages), sorted(["page.html", f"page.{other}.html"]))
            for name, lang in (("page.html", default), (f"page.{other}.html", other)):
                page = pages[name]
                self.assertEqual(len(SWITCH_PARTS.findall(page)), 3, name)
                self.assertEqual(SWITCH_PARTS.sub("", page), monitor.render_for(built, lang, demo=True), f"{default}: {name}")

    def test_switch_links_the_other_file_labelled_in_its_language(self):
        pages = run_static("--lang", "en")
        en, zh = pages["page.html"], pages["page.zh-TW.html"]
        self.assertRegex(en, r'<a href="page\.zh-TW\.html" hreflang="zh-Hant" lang="zh-Hant" data-lang-to="zh-TW">中文</a>')
        self.assertRegex(zh, r'<a href="page\.html" hreflang="en" lang="en" data-lang-to="en">English</a>')
        pages = run_static("--lang", "zh-TW")
        self.assertIn('href="page.en.html"', pages["page.html"])
        self.assertIn('href="page.html"', pages["page.en.html"])

    def test_render_for_without_links_has_no_switch(self):
        built = monitor.build_model(demo_args())
        for lang in LANGUAGES:
            plain = monitor.render_for(built, lang, demo=True)
            self.assertEqual(SWITCH_PARTS.findall(plain), [])
            page = monitor.render_for(built, lang, demo=True, names=monitor.static_names("index.html", lang))
            self.assertEqual(SWITCH_PARTS.sub("", page), plain)

    def test_one_model_renders_both_languages(self):
        built = monitor.build_model(demo_args(lang="zh-TW"))
        before = json.dumps(built["model"], sort_keys=True, default=str)
        en = monitor.render_for(built, "en", demo=True)
        zh = monitor.render_for(built, "zh-TW", demo=True)
        self.assertEqual(json.dumps(built["model"], sort_keys=True, default=str), before, "rendering changed the model")
        self.assertEqual(en, monitor.render_for(monitor.build_model(demo_args(lang="en")), "en", demo=True))
        self.assertIn("3 things need you", en)
        self.assertIn("有 3 件事要你處理", zh)


class StringTableTest(unittest.TestCase):
    def test_same_keys_in_every_language(self):
        self.assertEqual(set(STRINGS["en"]) - set(STRINGS["zh-TW"]), set())
        self.assertEqual(set(STRINGS["zh-TW"]) - set(STRINGS["en"]), set())
        for lang, table in STRINGS.items():
            for key, value in table.items():
                self.assertIsInstance(value, str, f"{lang}: {key}")

    def test_count_forms_have_other(self):
        for lang, table in STRINGS.items():
            for key in table:
                if key.endswith(".one"):
                    self.assertIn(key[:-4] + ".other", table, f"{lang}: {key}")

    def test_placeholders_match_between_languages(self):
        fields = re.compile(r"\{(\w+)")
        for key, value in STRINGS["en"].items():
            self.assertEqual(set(fields.findall(value)), set(fields.findall(STRINGS["zh-TW"][key])), key)

    def test_no_unused_keys(self):
        used = set()
        read = dict.__getitem__

        def record(table, key):
            used.add(key)
            return read(table, key)

        with mock.patch.object(Strings, "__getitem__", record):
            for lang in LANGUAGES:
                for redact in (False, True):
                    built = monitor.build_model(demo_args(redact=redact, lang=lang))
                    for live in (None, LIVE):
                        names = monitor.static_names("index.html", lang)
                        monitor.render_for(built, lang, demo=True, live=live, names=names)
                render_waiting_page(lang, None, LIVE)
                for s, c in coverage_snapshots():
                    render_page(analyze(s, c), lang=lang)
        self.assertEqual(sorted(set(STRINGS["en"]) - used), [])


def coverage_snapshots():
    """Small snapshots that reach the branches the demo does not (empty page, lost helper, ...)."""
    yield snap([]), cfg()
    one = item(1, "needs_you", 0.2, links=[{"kind": "pr", "ref": "acme/web#7", "url": "https://example.test/acme/web/pull/7"}])
    yield snap([one]), cfg()                                                    # 1 thing, minutes old, has a link
    yield {**snap([]), "bots": [], "items": {}}, cfg()                          # no bots at all
    two_helpers = item(30, "in_progress", 10, links=[worker("running", 12), worker("running", 11)])
    once = [{"automationId": "a1", "scheduledFor": NOW - H, "status": "failed"}]
    yield snap([two_helpers], runs=once, automations=[{"id": "a1", "name": "Sweep", "bot": {"botId": "b1"}}]), cfg()
    answered = [ev("e1", "made", 20), ev("e2", "status", 15, to="needs_you", frm="planned"),
                ev("e3", "commented", 10, actor="owner", text="Option B", answers="e2"),
                ev("e4", "status", 10, actor="owner", to="planned", frm="needs_you", cause="answer")]
    items = [item(n, "needs_you", 1) for n in range(1, 8)]                      # > 6 for the headline, same time
    items += [item(20, "planned", 10),                                          # decided, quiet for hours
              item(21, "in_progress", 3, links=[worker("missing", 4, 3.5)]),    # last helper vanished
              waiting(22, 100, "Disk alert, checked every 30 minutes")]         # watched, said in text
    s = snap(items, events={"u20": answered})
    s["bots"][0]["paused"] = True
    yield s, cfg(decided_idle_hours=2)
    odd = copy.deepcopy(s)                                                      # a bot with no name or id a command can use
    odd["bots"][0].update(name="Odd Name", id="odd id")
    odd["items"]["odd id"] = odd["items"].pop("b1")
    yield odd, cfg(decided_idle_hours=2)
    from tests.test_spin_panel import spin_snapshots  # spinning section and bot panels (PR-4)
    yield from spin_snapshots()


class CountFormTest(unittest.TestCase):
    def test_t_picks_one_or_other(self):
        en = Strings({"thing.one": "{n} thing", "thing.other": "{n} things", "plain": "{n} x {who}"}, "en")
        self.assertEqual(en("thing", n=1), "1 thing")
        self.assertEqual(en("thing", n=0), "0 things")
        self.assertEqual(en("thing", n=2), "2 things")
        self.assertEqual(en("plain", n=3, who="me"), "3 x me")
        zh = Strings({"thing.other": "{n} 件"}, "zh-TW")
        self.assertEqual(zh("thing", n=1), "1 件")
        self.assertEqual(zh("thing", n=5), "5 件")

    def test_missing_key_raises(self):
        t = strings("zh-TW")
        with self.assertRaises(KeyError):
            t["no_such_key"]
        with self.assertRaises(KeyError):
            t("no_such_key", n=2)

    def test_missing_key_in_a_language_fails_the_render(self):
        # No silent fallback to English: a key missing from zh-TW breaks the zh-TW page only.
        model = analyze(load_demo(), cfg())
        with mock.patch.dict(STRINGS["zh-TW"]):
            del STRINGS["zh-TW"]["sec_team"]
            with self.assertRaises(KeyError):
                render_page(model, lang="zh-TW")
            self.assertIn("<html", render_page(model, lang="en"))

    def test_unknown_language_raises_in_strings(self):
        with self.assertRaises(ValueError):
            strings("xx")


class RefTest(unittest.TestCase):
    def test_model_has_no_page_language(self):
        model = analyze(load_demo(), {**cfg(), "language": "zh-TW"})
        refs = [s["ref"] for s in model["act"] + model["warn"] if not s.get("schedule")]  # schedules keep their name
        self.assertTrue(refs and all(isinstance(r, Ref) for r in refs))
        self.assertNotIn("工作", json.dumps(model, ensure_ascii=False, default=str))
        zh = localize(model, strings("zh-TW"))
        self.assertTrue(all(s["ref"].startswith("工作 ") for s in zh["act"] + zh["warn"] if not s.get("schedule")))
        self.assertIs(type(zh["act"][0]["ref"]), str)


class PseudoTest(unittest.TestCase):
    def test_pseudo_is_longer_bracketed_and_keeps_placeholders(self):
        t = strings("pseudo")
        for key, value in STRINGS["en"].items():
            if key in i18n._NOT_PROSE:
                continue
            p = t[key]
            self.assertTrue(p.startswith("[") and p.endswith("]"), key)
            self.assertGreaterEqual(len(p), len(value) * 1.3, key)
            self.assertEqual(re.findall(r"\{[^}]*\}", p), re.findall(r"\{[^}]*\}", value), key)
            self.assertEqual(re.findall(r"[A-Za-z]{3,}", re.sub(r"\{[^}]*\}", "", p)), [], key)

    def test_pseudo_page_has_no_plain_english(self):
        allowed = set()
        for s in fixture_strings(load_demo()):
            allowed |= words(s)
        allowed |= words(STRINGS["en"]["lang_name"])  # the switch names the other language on purpose
        for redact in (False, True):
            built = monitor.build_model(demo_args(redact=redact))
            for live in (None, LIVE):
                page = monitor.render_for(built, "pseudo", demo=True, live=live)
                unknown = sorted(words(visible_text(page)) - allowed)
                self.assertEqual(unknown, [], f"hard-coded English (redact={redact}, live={bool(live)})")
        page = render_waiting_page("pseudo", None, LIVE)
        self.assertEqual(sorted(words(visible_text(page)) - allowed), [])

    def test_cli_accepts_pseudo(self):
        pages = run_static("--lang", "pseudo")
        self.assertEqual(sorted(pages), ["page.en.html", "page.html"])
        self.assertIn("[", visible_text(pages["page.html"]))
        self.assertIn('href="page.en.html"', pages["page.html"])


class LanguageChoiceTest(unittest.TestCase):
    def test_order_param_then_config_then_browser(self):
        self.assertEqual(pick_language("zh-TW", "en", "en-US"), "zh-TW")
        self.assertEqual(pick_language("ZH-tw", None, None), "zh-TW")
        self.assertEqual(pick_language("pseudo", "en", None), "pseudo")
        self.assertEqual(pick_language(None, "zh-TW", "en-US"), "zh-TW")
        self.assertEqual(pick_language(None, None, "zh-HK,en;q=0.8"), "zh-TW")
        self.assertEqual(pick_language(None, None, "fr-FR,zh;q=0.9"), "en")
        self.assertEqual(pick_language(None, None, "en;q=0.5,zh-CN;q=0.9"), "zh-TW")
        self.assertEqual(pick_language(None, None, None), "en")

    def test_unknown_values_fall_back(self):
        self.assertEqual(pick_language("xx", None, "zh-TW"), "zh-TW")
        self.assertEqual(pick_language("xx", "en", "zh-TW"), "en")
        self.assertEqual(pick_language("", "klingon", None), "en")
        self.assertIsNone(known_language("xx"))
        self.assertIsNone(known_language("pseudo", pseudo=False))
        self.assertEqual(browser_language("garbage;q=x"), "en")

    def test_cli_rejects_unknown_language(self):
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            monitor.main(["--demo", "--lang", "xx"])

    def test_default_language_is_null_and_static_writes_english_first(self):
        self.assertIsNone(config_mod.DEFAULTS["language"])
        with open(os.path.join(os.path.dirname(HERE), "config.example.json"), encoding="utf-8") as fh:
            self.assertIsNone(json.load(fh)["language"])
        pages = run_static()  # demo ignores config.local.json: no configured language
        self.assertEqual(html_lang(pages["page.html"]), "en")
        self.assertEqual(html_lang(pages["page.zh-TW.html"]), "zh-Hant")


class ConfigLanguageTest(unittest.TestCase):
    """A config ``language`` in another spelling works; an unknown one warns and falls back, never crashes."""

    def run_with(self, value):
        with tempfile.TemporaryDirectory() as tmp:
            conf = os.path.join(tmp, "config.json")
            with open(conf, "w", encoding="utf-8") as fh:
                json.dump({"language": value}, fh)
            out = os.path.join(tmp, "out", "page.html")
            err = io.StringIO()
            monitor._warned.clear()
            with mock.patch("sys.stdout"), mock.patch("sys.stderr", err):
                code = monitor.main(["--demo", "--config", conf, "--out", out])
            files = sorted(os.listdir(os.path.dirname(out)))
            with open(out, encoding="utf-8") as fh:
                return code, html_lang(fh.read()), files, err.getvalue()

    def test_spellings_are_normalized(self):
        for value, lang, files in (("zh", "zh-Hant", ["page.en.html", "page.html"]),
                                   ("zh_TW", "zh-Hant", ["page.en.html", "page.html"]),
                                   ("zh-tw", "zh-Hant", ["page.en.html", "page.html"]),
                                   ("ZH-TW", "zh-Hant", ["page.en.html", "page.html"]),
                                   ("EN", "en", ["page.html", "page.zh-TW.html"]),
                                   (" en ", "en", ["page.html", "page.zh-TW.html"])):
            code, got, names, err = self.run_with(value)
            self.assertEqual((code, got, names, err), (0, lang, files, ""), value)

    def test_unknown_falls_back_with_one_warning(self):
        for value in ("fr", "klingon", "pseudo", 123, ["en"], ""):
            code, got, names, err = self.run_with(value)
            self.assertEqual((code, got, names), (0, "en", ["page.html", "page.zh-TW.html"]), value)
            if value == "":
                self.assertEqual(err, "")
            else:
                self.assertEqual(len(err.strip().splitlines()), 1, value)
                self.assertIn("warning: unknown language", err)

    def test_config_language_helper(self):
        self.assertEqual(i18n.config_language("zh_tw"), ("zh-TW", None))
        self.assertEqual(i18n.config_language(None), (None, None))
        code, warning = i18n.config_language("fr")
        self.assertIsNone(code)
        self.assertIn("'fr'", warning)


class HeaderJoinTest(unittest.TestCase):
    def test_header_pieces_join_cleanly(self):
        for redact in (False, True):
            built = monitor.build_model(demo_args(redact=redact))
            for lang in ("en", "zh-TW"):  # pseudo pads with "·" on purpose
                for live in (None, LIVE):
                    text = visible_text(monitor.render_for(built, lang, demo=True, live=live))
                    for bad in ("。 ·", "· ·"):
                        self.assertNotIn(bad, text, (lang, redact, bool(live)))
                sub = re.search(r'<p class="sub">([^<]*)</p>', monitor.render_for(built, lang, demo=True)).group(1)
                self.assertFalse(re.search(r"[。.]\s*(?:·|$)", sub), sub)
                self.assertEqual(len(sub.split(" · ")), 4 if redact else 3, sub)


class AtomicWriteTest(unittest.TestCase):
    def test_replaces_whole_file_and_leaves_no_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "index.html")
            monitor.write_atomic(path, "old")
            monitor.write_atomic(path, "new")
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "new")
            self.assertEqual(os.listdir(tmp), ["index.html"])

    def test_failed_write_keeps_the_old_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "index.html")
            monitor.write_atomic(path, "old")
            with mock.patch("os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
                monitor.write_atomic(path, "new")
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "old")
            self.assertEqual(os.listdir(tmp), ["index.html"])


class SwitchCssTest(unittest.TestCase):
    def test_touch_target_at_least_44px(self):
        with open(os.path.join(os.path.dirname(HERE), "botmonitor", "assets", "lang.css"), encoding="utf-8") as fh:
            css = fh.read()
        self.assertRegex(css, r"\.langsw a\{[^}]*min-height:44px")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ServeLanguageTest(unittest.TestCase):
    """Real server on a free port with the demo; Orca is never called."""

    def start(self, args=None, configured=None, build=None):
        args = args or demo_args()
        self.reads = 0

        def counted():
            self.reads += 1
            return build() if build else monitor.build_model(args)

        def render(built, lang):
            return monitor.render_for(built, lang, demo=True, live=LIVE)

        def pick(requested, accept, chosen=None):
            return pick_language(requested, configured, accept, chosen)

        self.cache = serve.PageCache(counted, ttl=30, render=render, pick=pick)
        self.server = serve.make_server(self.cache, lambda lang: render_waiting_page(lang, None, LIVE), port=0)
        self.port = self.server.server_address[1]
        th = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path, accept=None, follow=True, cookie=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        if accept:
            req.add_header("Accept-Language", accept)
        if cookie:
            req.add_header("Cookie", cookie)
        opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(req, timeout=10) as resp:
                return resp.status, resp.geturl(), resp.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            return err.code, err.headers.get("Location"), ""

    def test_switching_language_does_not_read_orca_again(self):
        self.start()
        _, _, en = self.get("/", accept="en-US")
        self.assertEqual(html_lang(en), "en")
        status, url, zh = self.get("/?lang=zh-TW")
        self.assertEqual((status, url.endswith("/zh-TW/")), (200, True))
        self.assertEqual(html_lang(zh), "zh-Hant")
        self.assertIn('data-lang-to="en">English</a>', zh)
        self.assertIn('href="/en/"', zh)
        data = json.loads(self.get("/zh-TW/data?have=0")[2])
        self.assertEqual(html_lang(data["html"]), "zh-Hant")
        data = json.loads(self.get("/en/data?have=0")[2])
        self.assertEqual(html_lang(data["html"]), "en")
        _, _, pseudo = self.get("/?lang=pseudo")
        self.assertIn("[", visible_text(pseudo))
        self.get("/?lang=en")
        self.assertEqual(self.reads, 1)
        self.assertEqual(self.cache.reads, 1)

    def test_lang_param_redirects_into_the_path(self):
        self.start()
        self.assertEqual(self.get("/?lang=zh-TW", follow=False)[:2], (302, "/zh-TW/"))
        self.assertEqual(self.get("/?lang=ZH-tw", follow=False)[:2], (302, "/zh-TW/"))

    def test_unknown_lang_falls_back_to_default(self):
        self.start(args=demo_args(lang="zh-TW"), configured="zh-TW")
        status, _, page = self.get("/?lang=xx")
        self.assertEqual(status, 200)
        self.assertEqual(html_lang(page), "zh-Hant")
        status, _, body = self.get("/data?lang=xx&have=0")
        self.assertEqual((status, html_lang(json.loads(body)["html"])), (200, "zh-Hant"))
        self.assertEqual(self.get("/xx/", follow=False)[:2], (302, "/zh-TW/"))

    def test_default_is_config_then_browser(self):
        self.start()
        self.assertEqual(html_lang(self.get("/", accept="zh-TW,zh;q=0.9")[2]), "zh-Hant")
        self.assertEqual(html_lang(self.get("/", accept="de-DE")[2]), "en")
        self.start(args=demo_args(lang="en"), configured="en")
        self.assertEqual(html_lang(self.get("/", accept="zh-TW")[2]), "en")

    def test_every_language_has_the_same_url_shape(self):
        self.start()
        self.assertEqual(self.get("/", accept="en-US", follow=False)[:2], (302, "/en/"))
        self.assertEqual(self.get("/", accept="zh-TW", follow=False)[:2], (302, "/zh-TW/"))
        self.assertEqual(self.get("/index.html", accept="en", follow=False)[:2], (302, "/en/"))
        self.assertEqual(self.get("/zh-TW", follow=False)[:2], (302, "/zh-TW/"))
        self.assertEqual(self.get("/en", follow=False)[:2], (302, "/en/"))
        self.assertEqual(self.get("/zh_tw/data?have=1", follow=False)[:2], (302, "/zh-TW/data?have=1"))
        status, url, page = self.get("/zh-TW")
        self.assertEqual((status, url.endswith("/zh-TW/"), html_lang(page)), (200, True, "zh-Hant"))
        en = self.get("/en/")[2]
        self.assertIn('href="/zh-TW/"', en)
        self.assertEqual(self.reads, 1)

    def test_last_choice_cookie_beats_config_and_browser_but_not_lang_param(self):
        self.start(args=demo_args(lang="en"), configured="en")
        cookie = "orca_bot_monitor_lang=zh-TW"
        self.assertEqual(self.get("/", accept="en", cookie=cookie, follow=False)[:2], (302, "/zh-TW/"))
        self.assertEqual(self.get("/?lang=en", cookie=cookie, follow=False)[:2], (302, "/en/"))
        for junk in ("orca_bot_monitor_lang=xx", "orca_bot_monitor_lang=pseudo", 'bad"cookie;;=', ""):
            self.assertEqual(self.get("/", accept="zh-TW", cookie=junk, follow=False)[:2], (302, "/en/"), junk)

    def test_live_switch_sets_the_cookie(self):
        self.start()
        page = self.get("/en/")[2]
        self.assertIn("orca_bot_monitor_lang", page)
        self.assertIn('data-mode="live"', page)

    def test_redacted_switch_en_to_zh_leaks_nothing(self):
        demo = load_demo()
        secret = free_text(demo)
        numbers = {i["number"] for items in demo["items"].values() for i in items}
        self.start(args=demo_args(redact=True))
        pages = [self.get("/", accept="en")[2], self.get("/?lang=zh-TW")[2],
                 json.loads(self.get("/zh-TW/data?have=0")[2])["html"], self.get("/?lang=pseudo")[2]]
        self.assertEqual(self.reads, 1)
        self.assertEqual([html_lang(p) for p in pages[:3]], ["en", "zh-Hant", "zh-Hant"])
        for page in pages:
            self.assertEqual([s for s in secret if s in page], [])
            for n in numbers:
                self.assertNotRegex(page, rf"(?:task|工作) {n}\b")
        self.assertIn("task #1", pages[0])
        self.assertIn("工作 #1", pages[1])

    def test_waiting_page_in_the_asked_language(self):
        def fail():
            raise RuntimeError("orca not found")

        self.start(build=fail)
        status, _, page = self.get("/?lang=zh-TW")
        self.assertEqual((status, html_lang(page)), (200, "zh-Hant"))
        self.assertIn("orca not found", page)


@unittest.skipUnless(os.environ.get("MONITOR_BROWSER_CHECK") == "1",
                     "observe only: set MONITOR_BROWSER_CHECK=1 with Playwright installed")
class BrowserObserveTest(unittest.TestCase):
    """Not part of required CI (the project is stdlib only). Needs ``pip install playwright``."""

    def test_no_horizontal_overflow_at_390px_and_last_choice_is_followed(self):
        from playwright.sync_api import sync_playwright
        built = monitor.build_model(demo_args())
        names = monitor.static_names("index.html", "en")
        with tempfile.TemporaryDirectory() as tmp:
            files = {"en": "index.html", "zh-TW": "index.zh-TW.html", "pseudo": "pseudo.html"}
            for lang, name in files.items():
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                    fh.write(monitor.render_for(built, lang, demo=True, names=names))

            def url(name, query=""):
                return "file:///" + os.path.join(tmp, name).replace("\\", "/") + query

            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 390, "height": 844}, locale="en-US")
                for lang, name in files.items():
                    for view in ("", "#history", "?view=office"):
                        page.goto(url(name, f"?lang={lang}" if not view else (f"?lang={lang}&view=office" if view.startswith("?") else f"?lang={lang}{view}")))
                        width = page.evaluate("document.documentElement.scrollWidth")
                        self.assertLessEqual(width, 390, f"{lang} {view or 'inbox'}")
                page.goto(url("index.html"))
                page.click("nav.langsw a")
                page.wait_for_url("**/index.zh-TW.html")
                page.goto(url("index.html"))  # the reader's own last click is followed
                page.wait_for_url("**/index.zh-TW.html")
                self.assertEqual(page.evaluate("document.documentElement.lang"), "zh-Hant")
                page.goto(url("index.zh-TW.html", "?lang=en"))  # ?lang= wins over the last choice
                page.wait_for_url("**/index.html?lang=en")
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                for odd in ("constructor", "__proto__", "%", "toString"):  # never an error, last choice still applies
                    page.goto(url("index.html", f"?lang={odd}"))
                    page.wait_for_url("**/index.zh-TW.html")
                    self.assertEqual(errors, [], odd)
                height = page.evaluate("document.querySelector('nav.langsw a').getBoundingClientRect().height")
                self.assertGreaterEqual(height, 44)
                # Static files never follow the browser language: each file shows its own language.
                zh_browser = browser.new_page(locale="zh-TW")
                zh_browser.goto(url("index.html"))
                zh_browser.wait_for_timeout(500)
                self.assertTrue(zh_browser.url.endswith("/index.html"), zh_browser.url)
                en_browser = browser.new_page(locale="en-US")
                en_browser.goto(url("index.zh-TW.html"))
                en_browser.wait_for_timeout(500)
                self.assertTrue(en_browser.url.endswith("/index.zh-TW.html"), en_browser.url)
                browser.close()


if __name__ == "__main__":
    unittest.main()
