"""The buttons on an inbox card say what they do (item 679).

Orca has no command that answers a Needs-you item as the owner, and none that opens an item from a web page or
from a plugin, so a button can only (a) open the PR or page linked to the item, (b) copy a command that shows the
item, or (c) copy a command that messages the bot, with a placeholder the owner must replace. The monitor never
runs a write command itself. These tests keep each label tied to its behaviour, the monitor read-only, and the
two languages in step. Fixtures only: the demo snapshot and made-up items.
"""
import copy
import html
import json
import os
import re
import shlex
import subprocess
import tempfile
import unittest
from unittest import mock

from botmonitor import render
from botmonitor.analyze import analyze
from botmonitor.i18n import LANGUAGES, STRINGS, localize, strings
from botmonitor.render import (BOT_NAME_RE, CHAT_ID_RE, MESSAGE_PLACEHOLDER, action_text, alt_link, card_action, inbox_view,
                               render_page, verb_button)
from botmonitor.source import load_demo
from tests.helpers import cfg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINK = "https://example.test/acme/web/pull/7"
WORD = {"needs_you": "act_view", "decided_idle": "act_nudge", "mutual_wait": "act_unblock"}
CHAT = "demo-chat-127"  # a made-up chat id (the demo's question card has it)
# Keys the buttons use; every one must exist, with the same placeholders, in both languages.
ACTION_KEYS = ("act_view", "act_nudge", "act_unblock", "act_link", "act_open_chat", "act_copy_chat", "act_aria_chat",
               "act_hint_chat", "act_copy_view", "act_copy_msg", "act_aria_link",
               "act_aria_view", "act_aria_msg", "act_hint_link", "act_hint_view", "act_hint_msg", "verb_hidden",
               "copied", "copy_failed")


def demo_sig(kind):
    """A copy of the demo's card of this kind (the demo has all three)."""
    model = analyze(load_demo(), cfg())
    return copy.deepcopy(next(s for s in model["act"] if s["kind"] == kind))


def expected_type(kind, link, bot_ok, n_ok, chat_ok):
    if kind == "needs_you" and chat_ok and bot_ok:
        return "copy_chat"
    if kind != "needs_you" and n_ok and bot_ok:
        return "copy_message"
    if link:
        return "open_link"
    return "copy_view" if n_ok else "none"


def attr(markup, name):
    found = re.search(rf'\b{name}="([^"]*)"', markup)
    return html.unescape(found.group(1)) if found else None


class LabelMatchesBehaviourTest(unittest.TestCase):
    def check(self, kind, lang, link, bot, number, chat=None):
        t = strings(lang)
        sig = demo_sig(kind)
        sig.update(link=link, bot=bot, number=number, chat=chat)
        bot_ok = bool(BOT_NAME_RE.fullmatch(bot))
        n_ok = render.item_number(number) is not None
        chat_ok = isinstance(chat, str) and CHAT_ID_RE.fullmatch(chat) is not None
        want = expected_type(kind, link, bot_ok, n_ok, chat_ok)
        where = (kind, lang, link, bot, number, chat)
        self.assertEqual(card_action(sig, False)[0], want, where)
        button = verb_button(sig, t, False)
        extra = alt_link(sig, t, False)
        text = re.sub(r"<[^>]+>", "", button)
        work = sig["ref"]
        if want == "copy_chat":
            self.assertEqual(text, t["act_copy_chat"], where)
            self.assertEqual(attr(button, "data-copy"), f"orca bot chats open {chat} --bot {bot} --focus", where)
            self.assertEqual(attr(button, "data-action"), "copy_chat")
            self.assertIn(t["act_hint_chat"].format(w=work), attr(button, "data-copied"), where)
            self.assertIn(attr(button, "data-copy"), attr(button, "data-copied"), where)
            self.assertEqual(attr(extra, "href"), link) if link else self.assertEqual(extra, "")
        elif want == "copy_view":
            self.assertEqual(text, t["act_copy_view"], where)
            self.assertEqual(attr(button, "data-copy"), f"orca bot item show {render.item_number(number)}", where)
            self.assertEqual(attr(button, "data-action"), "copy_view")
            self.assertIn(t["act_hint_view"].format(w=work), attr(button, "data-copied"), where)
            self.assertEqual(extra, "")
        elif want == "copy_message":
            verb = t[WORD[kind]]
            self.assertEqual(text, t["act_copy_msg"].format(verb=verb), where)
            cmd = attr(button, "data-copy")
            self.assertEqual(cmd, f'orca orchestration send --to bot:{bot} --item {number} --type question '
                                  f'--subject "About task {number}" --body {MESSAGE_PLACEHOLDER}', where)
            self.assertEqual(attr(button, "data-action"), "copy_message")
            self.assertIn(cmd, attr(button, "data-copied"), where)  # the toast names exactly what was copied
            self.assertIn(t["act_hint_msg"].format(bot=bot, w=work), attr(button, "data-copied"), where)
            self.assertIn(cmd, attr(button, "data-copy-failed"), where)
            if link:  # the link stays, as a plain link that says it opens a page
                self.assertEqual(attr(extra, "href"), link)
                self.assertEqual(re.sub(r"<[^>]+>", "", extra), t["act_link"] + " →")
            else:
                self.assertEqual(extra, "")
        elif want == "open_link":
            self.assertTrue(button.startswith(f'<a class="go" href="{link}"'), button)
            self.assertEqual(text, t["act_link"] + " →", where)
            self.assertNotIn("data-copy", button)
            self.assertEqual(attr(button, "title"), t["act_hint_link"].format(w=work))
            self.assertEqual(extra, "")
        else:
            self.assertIn('class="go off"', button)
            self.assertNotIn("data-copy", button)
            self.assertNotIn("href=", button)
        # No label promises an answer: nothing here can make one.
        for banned in ("Answer", "回答"):
            self.assertNotIn(banned, text, where)

    def test_every_kind_link_bot_and_number(self):
        for kind in WORD:
            for lang in LANGUAGES:
                for link in (None, LINK):
                    for bot in ("Rigel", "Not a name", "-x", "a;b"):
                        for number in (7, "12", None, True, 0):
                            for chat in (None, CHAT, "bad id; rm", ""):
                                self.check(kind, lang, link, bot, number, chat)

    def test_redacted_cards_have_no_action(self):
        for kind in WORD:
            sig = demo_sig(kind)
            self.assertEqual(card_action(sig, True), ("none", None))
            for lang in LANGUAGES:
                t = strings(lang)
                button = verb_button(sig, t, True)
                self.assertIn('class="go off"', button)
                self.assertNotIn("data-copy", button)
                self.assertNotIn("href", button)
                self.assertEqual(alt_link(sig, t, True), "")

    def test_the_demo_page_shows_one_button_per_card_with_these_labels(self):
        model = analyze(load_demo(), cfg())
        for lang in LANGUAGES:
            t = strings(lang)
            page = render_page(model, lang=lang)
            main = page[page.index('<main id="inbox">'):page.index("</main>")]
            labels = re.findall(r'<button type="button" class="go copy"[^>]*>([^<]*)</button>', main)
            self.assertEqual(labels, [t["act_copy_msg"].format(verb=t["act_nudge"]),
                                      t["act_copy_msg"].format(verb=t["act_unblock"]), t["act_copy_chat"]], lang)
            self.assertEqual(main.count('class="go'), 3)

    def test_json_action_matches_the_command(self):
        model = analyze(load_demo(), cfg())
        view = inbox_view(model)
        for i, (card, sig) in enumerate(zip(view["cards"], render.action_items(model))):
            self.assertEqual((card["action"], card["command"]), card_action(sig, False))
            for lang in LANGUAGES:
                text = view["text"][lang]["cards"][i]
                local = render.action_items(localize(model, strings(lang)))[i]
                a = action_text(local, strings(lang), False)
                self.assertEqual((text["verb"], text["action_label"], text["action_hint"]), (a["word"], a["label"], a["hint"]))
        self.assertEqual([c["action"] for c in view["cards"]], ["copy_message", "copy_message", "copy_chat"])

    def test_json_with_a_link_keeps_the_command_and_adds_the_link(self):
        model = analyze(load_demo(), cfg())
        for s in model["act"]:
            s["link"] = LINK
        view = inbox_view(model)
        self.assertEqual({c["kind"]: (c["action"], c["link"]) for c in view["cards"]},
                         {"decided_idle": ("copy_message", LINK), "mutual_wait": ("copy_message", LINK),
                          "needs_you": ("copy_chat", LINK)})
        for s in model["act"]:  # no chat id (an older Orca) or a bad one: the question opens its link
            s["chat"] = None
        view = inbox_view(model)
        self.assertEqual({c["kind"]: c["action"] for c in view["cards"]}["needs_you"], "open_link")
        for c in view["cards"]:
            self.assertEqual(c["command"] is None, c["action"] == "open_link")


class CommandsAreHonestTest(unittest.TestCase):
    WRITE_SUBCOMMANDS = ("comment", "set", "done", "cancel", "link", "reassign", "add")

    def commands(self):
        model = analyze(load_demo(), cfg())
        found = {c["command"] for c in inbox_view(model)["cards"] if c["command"]}
        for kind in WORD:
            for bot in ("Rigel", "a.b-c_9"):
                found.add(card_action({**demo_sig(kind), "bot": bot, "chat": CHAT}, False)[1])
        found.add(card_action({**demo_sig("needs_you"), "chat": None, "link": None}, False)[1])  # the view fallback
        return sorted(found)

    def test_only_three_commands_exist_and_none_carries_an_answer(self):
        commands = self.commands()
        kinds = {" ".join(c.split()[:3]).replace("orca orchestration send", "orca orchestration") for c in commands}
        self.assertEqual(kinds, {"orca bot item", "orca bot chats", "orca orchestration"})
        for cmd in commands:
            tokens = shlex.split(cmd, posix=True)
            if tokens[:4] == ["orca", "bot", "item", "show"]:
                self.assertEqual(len(tokens), 5, cmd)
                self.assertTrue(tokens[4].isdigit(), cmd)
                continue
            if tokens[:4] == ["orca", "bot", "chats", "open"]:  # Orca's own UI opens a chat: no text, no write
                self.assertEqual(len(tokens), 8, cmd)
                self.assertRegex(tokens[4], CHAT_ID_RE.pattern)
                self.assertEqual(tokens[5], "--bot")
                self.assertRegex(tokens[6], BOT_NAME_RE.pattern)
                self.assertEqual(tokens[7], "--focus")
                continue
            self.assertEqual(tokens[:3], ["orca", "orchestration", "send"], cmd)
            # The body is the placeholder, unquoted: the shell refuses it, so running the command as copied sends nothing.
            self.assertTrue(cmd.endswith(" --body " + MESSAGE_PLACEHOLDER), cmd)
            self.assertEqual(tokens[-2:], ["<your", "message>"])
            self.assertNotIn(MESSAGE_PLACEHOLDER, " ".join(tokens[:-2]))
            flags = [t for t in tokens if t.startswith("--")]
            self.assertEqual(flags, ["--to", "--item", "--type", "--subject", "--body"], cmd)
            self.assertEqual(tokens[tokens.index("--type") + 1], "question")
            for banned in ("--body-file", "--text", "--comment", "--ask", "--payload"):
                self.assertNotIn(banned, tokens)
            for word in self.WRITE_SUBCOMMANDS:
                self.assertNotIn(word, tokens[:3])

    def test_the_placeholder_is_a_shell_syntax_error(self):
        bash = os.environ.get("BOTMON_TEST_BASH") or "C:/Program Files/Git/bin/bash.exe"
        if not os.path.exists(bash):
            self.skipTest("no POSIX shell here")
        for cmd in self.commands():
            if "orchestration" not in cmd:
                continue
            # `echo` stands in for orca: with the placeholder unreplaced the shell must fail before running anything.
            probe = cmd.replace("orca ", "echo SENT ", 1)
            done = subprocess.run([bash, "-c", probe], capture_output=True, text=True, timeout=30)
            self.assertNotEqual(done.returncode, 0, probe)
            self.assertNotIn("SENT", done.stdout)

    def test_bot_names_that_could_change_the_command_are_never_used(self):
        for bad in ("Rigel; rm", "a b", "$(x)", "`x`", "x\ny", "", "-", "é", "a" * 65):
            self.assertNotEqual(card_action({**demo_sig("decided_idle"), "bot": bad}, False)[0], "copy_message", repr(bad))

    def test_a_task_number_is_a_positive_whole_number_in_every_command(self):
        for n in ("12abc", 1.5, True, 0, -3, "", None, "１２", "7; id"):
            for kind in WORD:
                self.assertEqual(card_action({**demo_sig(kind), "number": n, "link": None, "chat": None}, False), ("none", None), repr(n))


class MonitorStaysReadOnlyTest(unittest.TestCase):
    def test_rendering_and_json_start_no_process(self):
        boom = mock.Mock(side_effect=AssertionError("a button must not run anything"))
        with mock.patch("subprocess.run", boom), mock.patch("subprocess.Popen", boom), mock.patch("os.system", boom):
            model = analyze(load_demo(), cfg())
            for lang in LANGUAGES:
                render_page(model, lang=lang)
            inbox_view(model)
            inbox_view(analyze(load_demo(), cfg(), redact=True))
        boom.assert_not_called()

    def test_the_orca_runner_only_reads(self):
        with open(os.path.join(ROOT, "botmonitor", "source.py"), encoding="utf-8") as fh:
            src = fh.read()
        # source.py is the only place the monitor starts `orca`; no write subcommand is spelled in it
        # ("done" is a status word there, so it is left out; test_json_cli_calls checks the calls at run time).
        for write in ("send", "comment", "set", "cancel", "link", "reassign", "add", "reply", "create", "rm"):
            self.assertNotIn(f'"{write}"', src, write)
        self.assertIn('"show"', src)  # the scan sees the file it should

    def test_the_plugin_has_no_write_access_to_orca(self):
        plugin = os.path.join(ROOT, "plugin")
        with open(os.path.join(plugin, "orca-plugin.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest["capabilities"], [{"kind": "settings:own"}])
        pattern = re.compile(r"terminal\.(sendText|create|close)|agent\.(launch|resume)|commands\.run|workspace\.(open|create|rename)"
                             r"|editor\.open|automation\.(create|update|delete)|clipboard|\.sendText\(")
        for name in os.listdir(os.path.join(plugin, "src")):
            if name.endswith((".ts", ".tsx")) and ".test." not in name and not name.endswith(".d.ts"):
                with open(os.path.join(plugin, "src", name), encoding="utf-8") as fh:
                    self.assertIsNone(pattern.search(fh.read()), name)


class TranslationsAgreeTest(unittest.TestCase):
    def test_every_button_string_exists_in_both_languages_with_the_same_placeholders(self):
        fields = re.compile(r"\{(\w+)")
        for key in ACTION_KEYS:
            for lang in LANGUAGES:
                self.assertIn(key, STRINGS[lang], (lang, key))
            self.assertEqual(set(fields.findall(STRINGS["en"][key])), set(fields.findall(STRINGS["zh-TW"][key])), key)
        self.assertEqual(set(STRINGS["en"]), set(STRINGS["zh-TW"]))

    def test_the_old_answer_wording_is_gone(self):
        for lang in LANGUAGES:
            for key in ("verb_answer", "verb_copy", "verb_copy_label", "verb_open"):
                self.assertNotIn(key, STRINGS[lang])
        self.assertNotIn("Answer:", " ".join(STRINGS["en"][k] for k in ACTION_KEYS))
        self.assertNotIn("回答：", " ".join(STRINGS["zh-TW"][k] for k in ACTION_KEYS))

    def test_the_placeholder_is_the_same_in_the_hint_and_the_command(self):
        for lang in LANGUAGES:
            self.assertIn(MESSAGE_PLACEHOLDER, STRINGS[lang]["act_hint_msg"])


@unittest.skipUnless(os.environ.get("MONITOR_BROWSER_CHECK") == "1",
                     "observe only: set MONITOR_BROWSER_CHECK=1 with Playwright installed")
class ButtonsInTheBrowserTest(unittest.TestCase):
    """What the click copies is what the button says; cards with links still fit at 320 px. Not part of required CI."""

    def test_the_clipboard_gets_exactly_the_command_and_the_note_names_it(self):
        from playwright.sync_api import sync_playwright
        demo = load_demo()
        linked = copy.deepcopy(demo)
        for items in linked["items"].values():
            for it in items:
                if it["number"] in (153, 127):
                    it["links"] = [{"kind": "pr", "ref": "acme/web#1", "url": LINK}]
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            browser = p.chromium.launch()
            for lang in LANGUAGES:
                for name, snap in (("plain", demo), ("linked", linked)):
                    path = os.path.join(tmp, f"{name}-{lang}.html")
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(render_page(analyze(snap, cfg()), lang=lang, demo=True))
                    for w, h in ((1366, 768), (320, 700)):
                        ctx = browser.new_context(viewport={"width": w, "height": h}, permissions=["clipboard-read", "clipboard-write"])
                        page = ctx.new_page()
                        page.goto("file:///" + path.replace("\\", "/"))
                        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w, (lang, name, w))
                        for card in page.locator(".act-card").all():
                            button = card.locator("button.go.copy")
                            if not button.count():
                                continue  # the card opens its link instead
                            cmd = button.get_attribute("data-copy")
                            button.click()
                            card.locator(".copied").wait_for(state="visible", timeout=3000)
                            self.assertEqual(page.evaluate("navigator.clipboard.readText()"), cmd, (lang, name, w))
                            self.assertIn(cmd, card.locator(".copied").inner_text(), (lang, name, w))
                            page.keyboard.press("Escape")
                        ctx.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
