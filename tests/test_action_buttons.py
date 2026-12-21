"""The buttons on an inbox card say what they do (item 679).

Orca has no command that answers a Needs-you item as the owner, and none that opens an item from a web page or
from a plugin, so a button can only (a) open the PR or page linked to the item, (b) copy a command that opens the
item's chat in Orca, (c) copy a command that messages the bot, with a placeholder the owner must replace, or
(d) copy a command that only shows the item. The monitor never runs a write command itself. These tests keep each
label tied to its behaviour, the monitor read-only, and the two languages in step. Fixtures only: the demo
snapshot and made-up items.
"""
import copy
import html
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from botmonitor import render
from botmonitor.analyze import analyze
from botmonitor.i18n import LANGUAGES, STRINGS, localize, strings
from botmonitor.render import (BOT_NAME_RE, CHAT_ID_RE, MESSAGE_PLACEHOLDER, SUBJECT_NAME_RE, action_text, alt_link,
                               card_action, inbox_view, render_page, verb_button, where_note)
from botmonitor.source import load_demo
from tests.helpers import cfg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINK = "https://example.test/acme/web/pull/7"
KIND_WORD = {"needs_you": "act_view", "decided_idle": "act_nudge", "mutual_wait": "act_unblock"}
CHAT = "demo-chat-127"  # a made-up chat id (the demo's question card has it)
# Keys the buttons use; every one must exist, with the same placeholders, in both languages.
ACTION_KEYS = ("act_view", "act_nudge", "act_unblock", "act_link", "act_open_chat", "act_none", "act_none_tip",
               "act_copy_chat", "act_aria_chat", "act_hint_chat", "act_copy_nudge", "act_aria_nudge", "act_hint_nudge",
               "act_copy_unblock", "act_aria_unblock", "act_hint_unblock", "act_copy_view", "act_aria_view",
               "act_hint_view", "act_where", "act_copy_view_msg", "act_aria_view_msg", "act_hint_view_msg",
               "act_aria_link", "act_hint_link", "verb_hidden", "copied", "copy_failed")
TERMINAL = {"en": "Paste it into a terminal", "zh-TW": "貼到終端機"}


def demo_sig(kind):
    """A copy of the demo's card of this kind (the demo has all three)."""
    model = analyze(load_demo(), cfg())
    return copy.deepcopy(next(s for s in model["act"] if s["kind"] == kind))


def bot_ref(name, bot_id):
    if BOT_NAME_RE.fullmatch(name):
        return name
    return bot_id if isinstance(bot_id, str) and CHAT_ID_RE.fullmatch(bot_id) else None


def expected_type(kind, link, ref, n_ok, chat_ok):
    if kind == "needs_you":
        if ref and chat_ok:
            return "copy_chat"
    elif n_ok and ref:
        return "copy_message"
    if n_ok:
        return "copy_view"
    return "open_link" if link else "none"


def attr(markup, name):
    found = re.search(rf'\b{name}="([^"]*)"', markup)
    return html.unescape(found.group(1)) if found else None


def plain(markup):
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


class LabelMatchesBehaviourTest(unittest.TestCase):
    def check(self, kind, lang, link, bot, bot_id, number, chat):
        t = strings(lang)
        sig = demo_sig(kind)
        sig.update(link=link, bot=bot, bot_id=bot_id, number=number, chat=chat)
        ref = bot_ref(bot, bot_id)
        n_ok = render.item_number(number) is not None
        chat_ok = isinstance(chat, str) and CHAT_ID_RE.fullmatch(chat) is not None
        want = expected_type(kind, link, ref, n_ok, chat_ok)
        where = (kind, lang, link, bot, bot_id, number, chat)
        self.assertEqual(card_action(sig, False)[0], want, where)
        button = verb_button(sig, t, False)
        extra = alt_link(sig, t, False)
        label = plain(button)
        work = sig["ref"]
        if want == "copy_chat":
            self.assertEqual(label, t["act_copy_chat"], where)
            self.assertEqual(attr(button, "data-copy"), f"orca bot chats open {chat} --bot {ref} --focus", where)
            hint = t["act_hint_chat"].format(w=work)
        elif want == "copy_message":
            k = "unblock" if kind == "mutual_wait" else "nudge"
            self.assertEqual(label, t["act_copy_" + k].format(bot=bot), where)  # the recipient is in the label
            cmd = attr(button, "data-copy")
            n = render.item_number(number)
            subject = (f"Status check: task {n}" if k == "nudge" else
                       f"Unblock: task {n} is waiting on {sig['target']}" if SUBJECT_NAME_RE.fullmatch(sig["target"])
                       else f"Unblock: task {n}")
            self.assertEqual(cmd, f'orca orchestration send --to bot:{ref} --item {n} --type question '
                                  f'--subject "{subject}" --body {MESSAGE_PLACEHOLDER}', where)
            hint = t["act_hint_" + k].format(bot=bot, w=work)
            self.assertIn(bot, hint)
        elif want == "copy_view":
            k = "" if kind == "needs_you" else "_msg"  # a nudge or unblock that cannot be addressed says so
            self.assertEqual(label, t["act_copy_view" + k].format(bot=bot), where)
            self.assertEqual(attr(button, "data-copy"), f"orca bot item show {render.item_number(number)}", where)
            hint = t["act_hint_view" + k].format(bot=bot, w=work)
            self.assertIn('class="go copy sub"', button)  # a fallback is drawn as a secondary button
            self.assertEqual(where_note(sig, t, False) != "", kind == "needs_you", where)
            if kind == "needs_you":
                self.assertIn(html.escape(t["act_where"].format(bot=bot, w=work)), where_note(sig, t, False))
        elif want == "open_link":
            self.assertTrue(button.startswith(f'<a class="go" href="{link}"'), button)
            self.assertEqual(label, t["act_link"] + " →", where)
            self.assertNotIn("data-copy", button)
            self.assertEqual(attr(button, "title"), t["act_aria_link"].format(w=work))
            self.assertEqual(extra, "")
            return
        else:
            self.assertIn('class="go off"', button)
            self.assertNotIn("data-copy", button)
            self.assertNotIn("href=", button)
            self.assertEqual(label, t["act_none"], where)
            self.assertEqual(attr(button, "data-tip"), t["act_none_tip"])
            return
        # A command the card copies: the click's note puts the instruction first and does not echo the command;
        # a failed copy shows the command so it can be selected; the tooltip says what is copied.
        self.assertEqual(attr(button, "data-copied"), t["copied"].format(hint=hint), where)
        self.assertNotIn(attr(button, "data-copy"), attr(button, "data-copied"), where)
        self.assertEqual(attr(button, "data-copy-failed"), t["copy_failed"].format(hint=hint, cmd=attr(button, "data-copy")), where)
        self.assertEqual(attr(button, "data-action"), want)
        self.assertIn(TERMINAL[lang], hint, where)                      # says where to paste it
        self.assertEqual(attr(button, "title"), attr(button, "aria-label"))
        if want == "copy_message":
            self.assertIn(MESSAGE_PLACEHOLDER, hint)
            self.assertIn("單引號" if lang == "zh-TW" else "single quotes", hint)  # double quotes would expand $() and backticks
            self.assertIn("故意" if lang == "zh-TW" else "on purpose", hint)       # leaving it errors, on purpose
        # No label starts with "open" or "answer": a click only copies, and nothing here can answer.
        for banned in ("Open", "Answer", "打開", "回答"):
            self.assertFalse(label.startswith(banned), (label, where))
        for banned in ("It opens", "它會在 Orca 打開", "Answer in Orca"):
            self.assertNotIn(banned, attr(button, "title") + hint)
        # A link stays below the button as a plain link; the button comes first in the card.
        if link:
            self.assertEqual(attr(extra, "href"), link)
            self.assertEqual(plain(extra), t["act_link"] + " →")
        else:
            self.assertEqual(extra, "")

    def test_every_kind_link_bot_and_number(self):
        for kind in KIND_WORD:
            for lang in LANGUAGES:
                for link in (None, LINK):
                    for bot, bot_id in (("Rigel", "b1"), ("Not a name", "id-of-a-bot"), ("Not a name", "bad id; rm"),
                                        ("a;b", None), ("-x", "b2")):
                        for number in (7, "12", None, True, 0):
                            for chat in (None, CHAT, "bad id; rm", ""):
                                self.check(kind, lang, link, bot, bot_id, number, chat)

    def test_a_bot_with_a_space_in_its_name_is_addressed_by_id_never_silently_downgraded(self):
        for kind in ("decided_idle", "mutual_wait"):
            sig = {**demo_sig(kind), "bot": "Ops Bot", "bot_id": "demo-bot-id-7"}
            typ, cmd = card_action(sig, False)
            self.assertEqual(typ, "copy_message")
            self.assertIn("--to bot:demo-bot-id-7 ", cmd)
            self.assertIn("Ops Bot", action_text(sig, strings("en"), False)["label"])  # the person still reads the name
            nameless = {**sig, "bot_id": None}  # nothing safe to put in a command: the card says so
            self.assertEqual(card_action(nameless, False)[0], "copy_view")
            self.assertIn("Can't message Ops Bot", action_text(nameless, strings("en"), False)["label"])
        question = {**demo_sig("needs_you"), "bot": "Ops Bot", "bot_id": "demo-bot-id-7"}
        self.assertEqual(card_action(question, False)[1],
                         "orca bot chats open demo-chat-127 --bot demo-bot-id-7 --focus")

    def test_nudge_and_unblock_are_different_messages(self):
        nudge, unblock = (card_action(demo_sig(k), False)[1] for k in ("decided_idle", "mutual_wait"))
        self.assertIn('--subject "Status check: task 153"', nudge)
        self.assertIn('--subject "Unblock: task 154 is waiting on Nova"', unblock)
        self.assertIn("--to bot:Lyra ", unblock)  # the waiting bot, which owns the item
        for lang in LANGUAGES:
            t = strings(lang)
            hint = action_text(demo_sig("mutual_wait"), t, False)["hint"]
            self.assertIn("Lyra", hint)
            self.assertIn("waiting" if lang == "en" else "等", hint)  # why this bot gets the message

    def test_redacted_cards_have_no_action(self):
        for kind in KIND_WORD:
            sig = demo_sig(kind)
            self.assertEqual(card_action(sig, True), ("none", None))
            for lang in LANGUAGES:
                t = strings(lang)
                button = verb_button(sig, t, True)
                self.assertIn('class="go off"', button)
                self.assertNotIn("data-copy", button)
                self.assertNotIn("href", button)
                self.assertEqual(alt_link(sig, t, True), "")
                self.assertEqual(where_note(sig, t, True), "")
                self.assertNotIn("View item", button + t["act_none"])  # no dead label for an action that is not there

    def test_the_demo_page_shows_one_button_per_card_with_these_labels(self):
        model = analyze(load_demo(), cfg())
        for lang in LANGUAGES:
            t = strings(lang)
            page = render_page(model, lang=lang)
            main = page[page.index('<main id="inbox">'):page.index("</main>")]
            labels = [html.unescape(x) for x in re.findall(r'<button type="button" class="go copy"[^>]*>([^<]*)</button>', main)]
            self.assertEqual(labels, [t["act_copy_nudge"].format(bot="Rigel"), t["act_copy_unblock"].format(bot="Lyra"),
                                      t["act_copy_chat"]], lang)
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
        for s in model["act"]:  # no chat id (an older Orca): the question copies the view command, link below it
            s["chat"] = None
        view = inbox_view(model)
        self.assertEqual({c["kind"]: c["action"] for c in view["cards"]}["needs_you"], "copy_view")
        for c in view["cards"]:
            self.assertEqual(c["command"] is None, c["action"] == "open_link")


class CommandsAreHonestTest(unittest.TestCase):
    WRITE_SUBCOMMANDS = ("comment", "set", "done", "cancel", "link", "reassign", "add")

    def commands(self):
        model = analyze(load_demo(), cfg())
        found = {c["command"] for c in inbox_view(model)["cards"] if c["command"]}
        for kind in KIND_WORD:
            for bot, bot_id in (("Rigel", "b1"), ("a.b-c_9", None), ("Two Words", "demo-bot-id-7")):
                found.add(card_action({**demo_sig(kind), "bot": bot, "bot_id": bot_id, "chat": CHAT}, False)[1])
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
                self.assertRegex(tokens[6], CHAT_ID_RE.pattern)  # a name or an id, both plain words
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
            self.assertRegex(tokens[tokens.index("--to") + 1], r"^bot:[0-9A-Za-z][0-9A-Za-z._:-]*$")
            self.assertRegex(tokens[tokens.index("--subject") + 1], r"^(Status check|Unblock): task \d+")
            for banned in ("--body-file", "--text", "--comment", "--ask", "--payload"):
                self.assertNotIn(banned, tokens)
            for word in self.WRITE_SUBCOMMANDS:
                self.assertNotIn(word, tokens[:3])

    def test_the_subject_is_safe_inside_double_quotes_in_every_shell(self):
        for other in ('Nova', 'Ops Bot', '$(id)', '`x`', 'a"b', "a'b", "a;b", "a\\b", "a!b", "a%b%", "", "x" * 80):
            sig = {**demo_sig("mutual_wait"), "target": other}
            subject = shlex.split(card_action(sig, False)[1])[shlex.split(card_action(sig, False)[1]).index("--subject") + 1]
            self.assertRegex(subject, r"^Unblock: task \d+( is waiting on [A-Za-z0-9][A-Za-z0-9._ -]{0,63})?$", repr(other))

    def shells(self):
        """(name, argv prefix, quoting of the control body) for each shell found here; Git Bash first on Windows."""
        found = []
        candidates = [os.environ.get("BOTMON_TEST_BASH"), "C:/Program Files/Git/bin/bash.exe", "C:/Program Files/Git/usr/bin/bash.exe"]
        which = shutil.which("bash")
        if which and "system32" not in which.lower().replace("\\", "/"):  # System32\\bash.exe is WSL, not Git Bash
            candidates.insert(0, which)
        bash = next((c for c in candidates if c and os.path.exists(c)), None)
        if bash:
            found.append(("bash", [bash, "-c"], "'hello there'"))
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if ps:
            found.append(("powershell", [ps, "-NoProfile", "-NonInteractive", "-Command"], "'hello there'"))
        cmd = shutil.which("cmd") if os.name == "nt" else None
        if cmd:
            found.append(("cmd", [cmd, "/c"], '"hello there"'))
        return found

    def test_the_placeholder_is_rejected_by_every_shell_that_is_here(self):
        """With `echo SENT` standing in for orca (the real one is never started), the command as copied must fail to
        parse and print nothing; the same line with the body replaced prints SENT, so the shell really works."""
        messages = [c for c in self.commands() if "orchestration" in c]
        self.assertTrue(messages)
        ran = 0
        for name, argv, quoted in self.shells():
            with self.subTest(shell=name):
                for cmd in messages:
                    probe = cmd.replace("orca ", "echo SENT ", 1)
                    done = subprocess.run([*argv, probe], capture_output=True, text=True, timeout=60)
                    self.assertNotEqual(done.returncode, 0, (name, probe))
                    self.assertNotIn("SENT", done.stdout, (name, probe))
                    control = subprocess.run([*argv, probe.replace(MESSAGE_PLACEHOLDER, quoted)], capture_output=True,
                                             text=True, timeout=60)
                    self.assertEqual(control.returncode, 0, (name, control.stderr))
                    self.assertIn("SENT", control.stdout, name)
                ran += 1
        if not ran:
            self.skipTest("no bash, PowerShell or cmd.exe here")

    def test_bot_names_that_could_change_the_command_are_never_used(self):
        for bad in ("Rigel; rm", "a b", "$(x)", "`x`", "x\ny", "", "-", "é", "a" * 65):
            for bot_id in (None, "bad id; rm", "$(x)"):
                typ = card_action({**demo_sig("decided_idle"), "bot": bad, "bot_id": bot_id}, False)[0]
                self.assertNotEqual(typ, "copy_message", repr((bad, bot_id)))

    def test_a_task_number_is_a_positive_whole_number_in_every_command(self):
        for n in ("12abc", 1.5, True, 0, -3, "", None, "１２", "7; id"):
            for kind in KIND_WORD:
                self.assertEqual(card_action({**demo_sig(kind), "number": n, "link": None, "chat": None}, False),
                                 ("none", None), repr(n))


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

    def test_the_old_wording_is_gone(self):
        for lang in LANGUAGES:
            for key in ("verb_answer", "verb_copy", "verb_copy_label", "verb_open", "act_copy_msg", "act_aria_msg",
                        "act_hint_msg", "act_tip_copy"):
                self.assertNotIn(key, STRINGS[lang])
        texts = {lang: " ".join(STRINGS[lang][k] for k in ACTION_KEYS) for lang in LANGUAGES}
        self.assertNotIn("Answer:", texts["en"])
        self.assertNotIn("回答：", texts["zh-TW"])
        self.assertNotIn("Answer in Orca", texts["en"])  # it was wrong for a nudge or an unblock

    def test_the_placeholder_is_the_same_in_the_hints_and_the_command(self):
        for lang in LANGUAGES:
            for key in ("act_hint_nudge", "act_hint_unblock"):
                self.assertIn(MESSAGE_PLACEHOLDER, STRINGS[lang][key])

    def test_chinese_puts_a_space_between_a_task_number_and_the_chinese_after_it(self):
        # "工作 127的對話" runs the number into the word after it: the ref is "工作 127", so write "{w} 的".
        for table in ("STRINGS", "SPEND_STRINGS"):
            from botmonitor import i18n
            for key, value in getattr(i18n, table)["zh-TW"].items():
                self.assertNotRegex(value, r"\{w\}[\u4e00-\u9fff]", key)
                self.assertNotRegex(value, r"[\u4e00-\u9fff] \{w\}", key)

    def test_the_statement_says_view_not_open_for_the_view_command(self):
        from botmonitor import i18n
        for lang in LANGUAGES:
            for key in ("copy_task", "copy_task_aria", "copied", "copy_failed"):
                value = i18n.SPEND_STRINGS[lang][key]
                self.assertNotRegex(value, r"\bopen\b|打開", (lang, key))


@unittest.skipUnless(os.environ.get("MONITOR_BROWSER_CHECK") == "1",
                     "observe only: set MONITOR_BROWSER_CHECK=1 with Playwright installed")
class ButtonsInTheBrowserTest(unittest.TestCase):
    """What the click copies is what the button says; the note sits inside its card and stays; cards with links still
    fit at 320 px. Not part of required CI."""

    def pages(self, tmp):
        demo = load_demo()
        linked = copy.deepcopy(demo)
        for items in linked["items"].values():
            for it in items:
                if it["number"] in (153, 127):
                    it["links"] = [{"kind": "pr", "ref": "acme/web#1", "url": LINK}]
        for lang in LANGUAGES:
            for name, snap in (("plain", demo), ("linked", linked)):
                path = os.path.join(tmp, f"{name}-{lang}.html")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(render_page(analyze(snap, cfg()), lang=lang, demo=True))
                yield lang, name, "file:///" + path.replace("\\", "/")

    def test_the_clipboard_gets_exactly_the_command_and_the_note_tells_where_to_paste_it(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            browser = p.chromium.launch()
            for lang, name, url in self.pages(tmp):
                for w, h in ((1366, 768), (320, 700)):
                    ctx = browser.new_context(viewport={"width": w, "height": h}, permissions=["clipboard-read", "clipboard-write"])
                    page = ctx.new_page()
                    page.goto(url)
                    where = (lang, name, w)
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w, where)
                    for card in page.locator(".act-card").all():
                        button = card.locator("button.go.copy")
                        cmd = button.get_attribute("data-copy")
                        button.click()
                        note = card.locator(".copied")
                        note.wait_for(state="visible", timeout=3000)
                        self.assertEqual(page.evaluate("navigator.clipboard.readText()"), cmd, where)
                        text = note.inner_text()
                        self.assertNotIn(cmd, text, where)                                   # the command is not echoed
                        self.assertIn(TERMINAL[lang], text, where)                           # where to paste it
                        self.assertTrue(text.startswith("Copied." if lang == "en" else "已複製。"), where)
                        # The note is inside its card, below the button, and covers no other card or title.
                        r = page.evaluate("""el => {
                            const card = el.closest('.act-card'), n = el.getBoundingClientRect(), c = card.getBoundingClientRect(),
                                  b = card.querySelector('.go').getBoundingClientRect();
                            const others = [...document.querySelectorAll('.act-card')].filter(x => x !== card)
                                .some(x => { const o = x.getBoundingClientRect(); return n.top < o.bottom && n.bottom > o.top; });
                            return {inside: n.top >= c.top && n.bottom <= c.bottom + 1, belowButton: n.top >= b.bottom - 1, others: others};
                        }""", note.element_handle())
                        self.assertTrue(r["inside"], where)
                        self.assertTrue(r["belowButton"], where)
                        self.assertFalse(r["others"], where)
                    ctx.close()
            browser.close()

    def test_the_note_stays_at_least_ten_seconds_until_dismissed(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            browser = p.chromium.launch()
            lang, name, url = next(self.pages(tmp))
            ctx = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
            page = ctx.new_page()
            page.goto(url)
            card = page.locator(".act-card.first")
            card.locator(".go").click()
            note = card.locator(".copied")
            note.wait_for(state="visible", timeout=3000)
            page.wait_for_timeout(10500)
            self.assertTrue(note.is_visible())
            page.keyboard.press("Escape")
            self.assertFalse(note.is_visible())
            ctx.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
