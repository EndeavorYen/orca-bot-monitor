"""Render the view model as one self-contained HTML page (no external files).

All wording happens here: the view model is language-neutral, so the same
model renders in any language (``render_page(model, lang=...)``).
"""
import datetime
import html
import json
import math
import os
import re

from .analyze import BLOCKERS, DAY_MS, HOUR_MS, SIGNALS
from .i18n import LANG_COOKIE, LANGUAGES, SWITCH_TO, localize, strings
from .office import cubicle_svg, lounge_figure_svg, shirt_for

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

LEVEL_ICON = {"act": "!", "warn": "⚠", "info": "i", "ok": "✓"}
SIGNAL_ICON = {"needs_you": "?", "decided_idle": "✋", "mutual_wait": "⇄", "stalled_worker": "↻", "failed_run": "✕",
               "spinning": "Zz", "stale_planned": "◌", "long_wait": "◷", "watching": "◉", "paused": "Ⅱ",
               "run_in_flight": "…"}
BLOCKER_ICON = {"you": "!", "human": "☺", "bot": "⇄", "external": "◷", "idle": "◌", "working": "▶"}

e = html.escape


def _asset(name):
    with open(os.path.join(ASSETS, name), encoding="utf-8") as fh:
        return fh.read()


class Clock:
    def __init__(self, now_ms, tz_name, t):
        self.now = now_ms
        self.t = t
        self.tz = None
        if tz_name:
            try:
                from zoneinfo import ZoneInfo
                self.tz = ZoneInfo(tz_name)
            except Exception:
                self.tz = None

    def dt(self, ms):
        if self.tz is not None:
            return datetime.datetime.fromtimestamp(ms / 1000, self.tz)
        return datetime.datetime.fromtimestamp(ms / 1000).astimezone()

    def stamp(self, ms):
        return self.dt(ms).strftime("%Y-%m-%d %H:%M")

    def short(self, ms):
        return self.dt(ms).strftime("%m-%d %H:%M")

    def day(self, ms):
        return self.dt(ms).strftime("%m-%d")

    def ago(self, ms):
        """The old precise form ("285.1 days ago"). Only Office and History still use it."""
        if not ms:
            return self.t["never"]
        h = (self.now - ms) / HOUR_MS
        if h < 1:
            return self.t["ago_min"].format(n=max(0, round(h * 60)))
        if h < 48:
            return self.t["ago_h"].format(n=f"{h:.1f}")
        return self.t["ago_d"].format(n=f"{h / 24:.1f}")

    def rel(self, ms):
        """"6 days ago", "9 months ago": rounded to one unit."""
        if not ms:
            return self.t["never"]
        return self.t["ago_fmt"].format(span=human_span((self.now - ms) / HOUR_MS, self.t))


def _round(x):
    """Round half up, so the page script (Math.floor(x + 0.5)) agrees."""
    return int(math.floor(x + 0.5))


def human_span(hours, t):
    """How long, rounded to one unit: "5 min", "40 hours", "6 days", "9 months", "2 years".

    assets/app.js repeats this for the "made ... ago" line; keep the two the same.
    """
    h = max(0.0, float(hours))
    # The unit is picked from the rounded number, so 59.5 minutes reads "1 hour", not "60 min".
    if h < 1:
        n = max(1, _round(h * 60))
        if n < 60:
            return t("span_min", n=n)
    if h < 48:
        n = _round(h)
        if n < 48:
            return t("span_hour", n=n)
    d = h / 24
    n = _round(d)
    if n < 60:
        return t("span_day", n=n)
    n = _round(d / 30.4375)
    if n < 24:
        return t("span_month", n=n)
    return t("span_year", n=_round(d / 365.25))


def tip_for(kind, t, th):
    h = {"decided_idle": th["decided_idle_hours"], "mutual_wait": th["mutual_wait_hours"],
         "stalled_worker": th["stalled_worker_hours"], "failed_run": th["failed_run_window_hours"],
         "spinning": th["spinning_hours"], "stale_planned": th["stale_planned_hours"],
         "long_wait": th["long_wait_hours"]}.get(kind, 0)
    return t[f"tip_{kind}"].format(h=h)


def signal_label(kind, t, th):
    return t[f"sig_{kind}"].format(d=round(th["long_wait_hours"] / 24))


def signal_why(sig, t, th):
    """One-line reason for an act or warn signal (the page shows no info signals)."""
    k = sig["kind"]
    h = sig.get("idle_hours", 0)
    if k == "needs_you":
        return t["why_needs_you"]
    if k == "decided_idle":
        return t["why_decided_idle"].format(decided=human_span(sig["decided_days"] * 24, t),
                                            quiet=human_span(sig["quiet_hours"], t))
    if k == "mutual_wait":
        return t["why_mutual_wait"].format(b=sig["target"], span=human_span(sig["wait_days"] * 24, t))
    if k == "stalled_worker":
        return t("why_stalled_worker", n=sig.get("workers", 0), span=human_span(h, t))
    if k == "spinning":
        return t["why_spinning_lost" if sig.get("lost_worker") else "why_spinning"].format(span=human_span(h, t))
    if k == "stale_planned":
        return t["why_stale_planned"].format(span=human_span(h, t))
    if k == "long_wait":
        return t["why_long_wait"].format(span=human_span(h, t))
    return t("why_failed_run", n=sig.get("count", 1), h=th["failed_run_window_hours"])


def tag(level, label, tip, icon=None, sm=False):
    """A colored label with an icon; its explanation shows on hover, focus or tap."""
    icon = LEVEL_ICON.get(level, "") if icon is None else icon
    cls = f"tag {level}{' sm' if sm else ''}"
    return (f'<span class="{cls}" tabindex="0" data-tip="{e(tip)}">'
            f'<span class="ic" aria-hidden="true">{e(icon)}</span>{e(label)}</span>')


def signal_tag(kind, t, th, sm=False):
    return tag(SIGNALS[kind], signal_label(kind, t, th), tip_for(kind, t, th), SIGNAL_ICON[kind], sm)


def level_tag(level, t, n=None):
    label = t[f"lvl_{level}"] + (f" {n}" if n else "")
    return tag(level, label, t[f"tip_lvl_{level}"])


def work_cell(ref, title):
    if not title or title == ref:
        return e(ref)
    return f'{e(ref)} · {e(title[:90])}'


def _time(clock, at):
    return f'<time title="{e(clock.stamp(at)) if at else ""}">{e(clock.rel(at))}</time>'


def _bot_order(bots):
    rank = {"act": 0, "warn": 1, "ok": 2}
    return sorted(bots, key=lambda b: (rank[b["level"]], -b["n_act"], -b["n_warn"], -b["open"], b["name"].lower()))


def blockers_text(blockers, t, limit=3):
    parts = [(k, n) for k, n in sorted(blockers.items(), key=lambda kv: (-kv[1], BLOCKERS.index(kv[0]))) if n]
    return "・".join(t[f"blks_{k}"].format(n=n) for k, n in parts[:limit])


# ---------------------------------------------------------------- inbox (the default page)
#
# One question first: does anything need me? The answer is one large sentence,
# then one card per thing, oldest wait first, each with one verb. Everything
# else is folded away below.

VERB = {"needs_you": "answer", "decided_idle": "nudge", "mutual_wait": "unblock"}
TITLE_MAX = 120
REASON_MAX = 200

# What a card's one button does. The monitor never writes to Orca: a button opens a web page, or copies a
# command the owner runs (or edits first). Orca has no command that answers a Needs-you item as the owner
# (`bot item comment` speaks as the bot; the answer is made on the item in Orca), so "answer" is only a view.
#   open_link     opens the PR / page linked to the item
#   copy_chat     copies `orca bot chats open <chat id> --bot NAME --focus`: Orca's own UI opens the chat that owns
#                 the item, where the owner writes the answer; the command itself answers nothing
#   copy_view     copies `orca bot item show N`: it only shows the item
#   copy_message  copies `orca orchestration send --to bot:NAME --item N ...` with a placeholder body the owner
#                 must replace; the unquoted `<your message>` is a shell error, so running it as is sends nothing.
#                 A nudge asks the bot that owns the item for a status check; an unblock goes to the waiting bot
#                 (the one that owns the item) and its subject names what the task waits on
#   none          nothing to open or copy (redacted page, no usable task number)
# NAME is the bot's name when it is a plain word, else its id (`bot:<id>` and `--bot <id>` take both), else the card
# says it cannot build the command: it never quietly becomes another action.
VIEW_COMMAND = "orca bot item show {n}"
CHAT_COMMAND = "orca bot chats open {chat} --bot {bot} --focus"
CHAT_ID_RE = re.compile(r"[0-9A-Za-z][0-9A-Za-z._:-]{0,127}")
MESSAGE_PLACEHOLDER = "<your message>"
MESSAGE_COMMAND = ('orca orchestration send --to bot:{bot} --item {n} --type question --subject "{subject}" --body '
                   + MESSAGE_PLACEHOLDER)
NUDGE_SUBJECT = "Status check: task {n}"
UNBLOCK_SUBJECT = "Unblock: task {n} is waiting on {other}"
UNBLOCK_SUBJECT_PLAIN = "Unblock: task {n}"
BOT_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SUBJECT_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,63}")  # safe inside double quotes in every shell
ACTION_WORD = {"needs_you": "act_view", "decided_idle": "act_nudge", "mutual_wait": "act_unblock"}


def _clip_text(text, n):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _work(ref, title):
    """"task 12 · title", or just the ref when the title adds nothing (always the case when redacted)."""
    if not title or title == ref:
        return e(ref)
    return f'{e(ref)} · {e(_clip_text(title, TITLE_MAX))}'


def wait_start(sig, now):
    """When the wait the card is about started: the decision for a nudge, the wait note for bots waiting on each other."""
    if sig["kind"] == "decided_idle":
        return now - sig["quiet_hours"] * HOUR_MS
    if sig["kind"] == "mutual_wait":
        return now - sig["wait_days"] * DAY_MS
    return sig["at"] or now


def action_items(model):
    """Things that need the owner, oldest wait first."""
    now = model["now"]
    return sorted(model["act"], key=lambda s: (wait_start(s, now), s["bot"].lower(), str(s["ref"])))


def _wait_span(ms, t):
    return human_span(ms / HOUR_MS, t)


def card_reason(sig, t, th, redacted):
    """One line. The owner's question when there is one; otherwise the structured why (never a wait note)."""
    if sig["kind"] == "needs_you" and sig.get("note") and not redacted:
        return _clip_text(sig["note"], REASON_MAX)
    return signal_why(sig, t, th)


def item_number(value):
    """A task number fit for the copy command: a positive whole number (int or digits), else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        n = int(value.strip())
        return n if n > 0 else None
    return None


def bot_ref(sig):
    """What names the bot in a command: its name when that is a plain word, else its id; None when neither is."""
    name, bot_id = sig.get("bot"), sig.get("bot_id")
    if isinstance(name, str) and BOT_NAME_RE.fullmatch(name):
        return name
    if isinstance(bot_id, str) and CHAT_ID_RE.fullmatch(bot_id):
        return bot_id
    return None


def message_subject(sig, n):
    if sig["kind"] == "decided_idle":
        return NUDGE_SUBJECT.format(n=n)
    other = sig.get("target")
    if isinstance(other, str) and SUBJECT_NAME_RE.fullmatch(other):
        return UNBLOCK_SUBJECT.format(n=n, other=other)
    return UNBLOCK_SUBJECT_PLAIN.format(n=n)


def card_action(sig, redacted):
    """What the card's one button does, in no language: ``(type, command)``, type as described above.

    A nudge or an unblock is a message to the bot that owns the item; a question is answered in the chat that
    owns it. Those cards copy that command first and keep their link as a second, plain link. Without what the
    command needs (a task number, a chat id, a name or id for the bot) the card copies the view command, as a
    secondary button whose words say why; with no task number either it opens its link, if it has one."""
    if redacted:
        return "none", None
    n = item_number(sig.get("number"))
    bot = bot_ref(sig)
    chat = sig.get("chat")
    if sig["kind"] == "needs_you":
        if bot and isinstance(chat, str) and CHAT_ID_RE.fullmatch(chat):
            return "copy_chat", CHAT_COMMAND.format(chat=chat, bot=bot)
    elif n is not None and bot:
        return "copy_message", MESSAGE_COMMAND.format(bot=bot, n=n, subject=message_subject(sig, n))
    if n is not None:
        return "copy_view", VIEW_COMMAND.format(n=n)
    if sig.get("link"):
        return "open_link", None
    return "none", None


def action_text(sig, t, redacted):
    """The words for ``card_action``: the short ``word`` and full ``label`` of the button, its ``aria`` name (also its
    tooltip: what is copied) and the ``hint``, what to do with it (the note after the click). ``sub`` marks a button
    that is not the real action (no chat, no way to message): it is drawn as a secondary button."""
    typ, cmd = card_action(sig, redacted)
    kind = sig["kind"]
    w, bot = sig["ref"], sig["bot"]
    out = {"type": typ, "command": cmd, "sub": False}
    if typ == "open_link":
        out.update(word=t["act_link"], label=t["act_link"] + " →", aria=t["act_aria_link"].format(w=w),
                   hint=t["act_hint_link"].format(w=w))
    elif typ == "copy_chat":
        out.update(word=t["act_open_chat"], label=t["act_copy_chat"], aria=t["act_aria_chat"].format(w=w),
                   hint=t["act_hint_chat"].format(w=w))
    elif typ == "copy_message":
        k = "unblock" if kind == "mutual_wait" else "nudge"
        out.update(word=t["act_" + k], label=t["act_copy_" + k].format(bot=bot), aria=t["act_aria_" + k].format(bot=bot, w=w),
                   hint=t["act_hint_" + k].format(bot=bot, w=w))
    elif typ == "copy_view":
        sfx = "" if kind == "needs_you" else "_msg"
        out.update(word=t["act_view"], label=t["act_copy_view" + sfx].format(bot=bot), sub=True,
                   aria=t["act_aria_view" + sfx].format(bot=bot, w=w), hint=t["act_hint_view" + sfx].format(bot=bot, w=w))
    else:
        out.update(word=t["act_none"], label=t["act_none"], aria=t["act_none_tip"], hint="")
    out["tip"] = out["aria"]
    return out


def verb_button(sig, t, redacted):
    """One button per card. It opens a link or copies a command, and its label and tooltip say which."""
    a = action_text(sig, t, redacted)
    if redacted:
        return f'<span class="go off" tabindex="0" data-tip="{e(t["verb_hidden"])}">{e(a["word"])}</span>'
    if a["type"] == "open_link":
        return (f'<a class="go" href="{e(sig["link"])}" target="_blank" rel="noopener noreferrer"'
                f' aria-label="{e(a["aria"])}" title="{e(a["tip"])}">{e(a["label"])}</a>')
    if a["type"] == "none":
        return f'<span class="go off" tabindex="0" data-tip="{e(a["tip"])}">{e(a["label"])}</span>'
    cmd = a["command"]
    return (f'<button type="button" class="go copy{" sub" if a["sub"] else ""}" data-copy="{e(cmd)}" data-action="{a["type"]}"'
            f' data-copied="{e(t["copied"].format(hint=a["hint"]))}"'
            f' data-copy-failed="{e(t["copy_failed"].format(cmd=cmd, hint=a["hint"]))}"'
            f' aria-label="{e(a["aria"])}" title="{e(a["tip"])}">{e(a["label"])}</button>')


def where_note(sig, t, redacted):
    """A question with no chat to open says where to find the work in Orca (HTML for the card's body)."""
    if redacted or sig["kind"] != "needs_you" or card_action(sig, redacted)[0] != "copy_view":
        return ""
    return f'<span class="where">{e(t["act_where"].format(bot=sig["bot"], w=sig["ref"]))}</span>'


def alt_link(sig, t, redacted):
    """A card that copies a command keeps its PR or page link as one plain link, below the button."""
    if redacted or not sig.get("link") or card_action(sig, redacted)[0] == "open_link":
        return ""
    w = sig["ref"]
    return (f'<a class="act-link" href="{e(sig["link"])}" target="_blank" rel="noopener noreferrer"'
            f' aria-label="{e(t["act_aria_link"].format(w=w))}" title="{e(t["act_hint_link"].format(w=w))}">'
            f'{e(t["act_link"])} →</a>')


def spinning_bots(model):
    return [b for b in model["bots"] if (b.get("spin") or {}).get("spinning")]


def render_answer(model, t, cards):
    tot = model["totals"]
    done = sum(len(b["done_today"]) for b in model["bots"])
    spin = spinning_bots(model)
    note = (f' <span class="spinnote"><span aria-hidden="true">🌀</span> {e(t("answer_spin", n=len(spin)))}</span>'
            if spin else "")
    if cards:
        oldest = wait_start(cards[0], model["now"])
        sub = t["answer_sub_act"].format(age=_wait_span(model["now"] - oldest, t), warn=tot["warn"], done=done)
        return (f'<section class="answer act" aria-labelledby="answer"><h1 id="answer">{e(t("answer_act", n=len(cards)))}</h1>'
                f'<p>{e(sub)}{note}</p></section>')
    return (f'<section class="answer calm" aria-labelledby="answer"><h1 id="answer">{e(t["answer_none"])}</h1>'
            f'<p>{e(t["answer_sub_calm"].format(warn=tot["warn"], done=done))}{note}</p></section>')


def render_cards(model, t, clock, cards):
    if not cards:
        return ""
    th, red = model["thresholds"], model["redacted"]
    lis = []
    for i, s in enumerate(cards):
        who = e(s["bot"]) + (f' → {e(s["target"])}' if s.get("target") else "")
        since = wait_start(s, model["now"])
        # data-card names the card, so a live refresh puts focus and the note back on this card
        # even when two cards link to the same page.
        key = f'{s["kind"]}:{s["bot"]}:{s["ref"]}'
        lis.append(
            f'<li class="act-card{" first" if i == 0 else ""}" data-card="{e(key)}"><div class="body">'
            f'<span class="kind">{e(signal_label(s["kind"], t, th))} · '
            f'<time title="{e(clock.stamp(since))}">{e(clock.rel(since))}</time></span>'
            f'<span class="title">{_work(s["ref"], s["title"])} <span class="who">· {who}</span></span>'
            f'<span class="why">{e(card_reason(s, t, th, red))}</span>{where_note(s, t, red)}</div>'
            f'{verb_button(s, t, red)}{alt_link(s, t, red)}'
            f'<span class="copied" role="status" aria-live="polite" hidden></span></li>')
    return f'<ol class="acts" aria-label="{e(t["acts_aria"])}">{"".join(lis)}</ol>'


# ---------------------------------------------------------------- spinning idle

def _spin_started(hit):
    """When the spinning began: the window start for S1, the first failure or try for S2 and S3."""
    return hit.get("since") if hit["rule"] == "S1" else (hit.get("first_at") or hit.get("last_at"))


def _spin_what(hit, t):
    """What the bot is spinning on (HTML): the schedule(s) for S1 and S2, the task for S3."""
    if hit["rule"] == "S1":
        names = [n["name"] for n in hit.get("automations") or [] if n.get("name")]
        return e(t["list_sep"].join(names))
    if hit["rule"] == "S2":
        return e(hit.get("name") or "")
    return _work(hit["ref"], hit["title"])


def spin_detail(hit, bot, t, clock):
    """One plain sentence for a spin hit."""
    now_h = lambda ms: (clock.now - ms) / HOUR_MS
    if hit["rule"] == "S1":
        return t("spin_s1_detail", n=hit["wakes"], span=human_span(hit["window_hours"], t), bot=bot)
    if hit["rule"] == "S2":
        return t("spin_s2_detail", n=hit["failures"], ago=clock.rel(hit["last_at"]))
    text = t("spin_s3_detail", n=hit["attempts"], span=human_span(now_h(hit["since"]), t))
    if hit.get("restart") == "owner":
        text += " " + t["spin_s3_owner"]
    elif hit.get("restart") == "status":
        text += " " + t["spin_s3_status"]
    return text


def spin_evidence(hit, t, clock):
    """The facts behind a spin hit, as one line (no raw status codes)."""
    if hit["rule"] == "S1":
        last = hit.get("last_activity")
        parts = [t("spin_ev_s1", n=hit["wakes"], span=human_span(hit["window_hours"], t)),
                 t["spin_ev_s1_last"].format(ago=clock.rel(last)) if last else t["spin_ev_s1_none"]]
    elif hit["rule"] == "S2":
        parts = [t("spin_ev_s2", n=hit["failures"])]
        if hit.get("error"):
            parts.append(t["spin_ev_error"].format(error=hit["error"]))
    else:
        parts = [t("spin_ev_s3", n=hit["attempts"], span=human_span((clock.now - hit["since"]) / HOUR_MS, t))]
    return t["spin_evidence"].format(text=t["list_sep"].join(parts))


def _spin_hits(model):
    rows = [(b["name"], h) for b in model["bots"] for h in (b.get("spin") or {}).get("hits") or []]
    rows.sort(key=lambda r: (_spin_started(r[1]) or 0, r[0].lower(), r[1]["rule"]))
    return rows


def _more_button(name, t, cls="linkbtn"):
    label = t["spin_more"]
    return (f'<button type="button" class="{cls}" data-bot="{e(name)}" aria-haspopup="dialog"'
            f' aria-label="{e(t["more_aria"].format(label=label, bot=name))}">{e(label)} →</button>')


def render_spin(model, t, clock):
    """Only when a bot is spinning; open by default, right under the action cards."""
    rows = _spin_hits(model)
    if not rows:
        return ""
    lis = []
    for name, hit in rows:
        rule = t["spin_rule_" + hit["rule"].lower()]
        age = human_span((model["now"] - (_spin_started(hit) or model["now"])) / HOUR_MS, t)
        what = _spin_what(hit, t)
        lis.append(
            f'<li class="spin-row" data-spin="{e(hit["rule"])}:{e(name)}">'
            f'<span class="r">{e(rule)} · {e(t["spin_for"].format(span=age))}</span>'
            f'<span class="what"><b>{e(name)}</b>{" · " + what if what else ""}</span>'
            f'{_more_button(name, t)}'
            f'<span class="d">{e(spin_detail(hit, name, t, clock))}</span>'
            f'<span class="e">{e(spin_evidence(hit, t, clock))}</span></li>')
    return (f'<details class="fold spin" id="sec-spin" open><summary><span class="swirl" aria-hidden="true">🌀</span>'
            f'{e(t("sec_spin", n=len(rows)))}</summary>'
            f'<p class="spin-intro">{e(t["spin_intro"])}</p><ul class="spin-rows">{"".join(lis)}</ul></details>')


PANEL_ROWS = 30
SPIN_WHY_ORDER = ("bot_paused", "needs_you", "watching", "owner_paused", "live_worker")


def not_spinning_text(spin, t):
    """"Not spinning: it is waiting on your answer." from the model's exclusion reasons."""
    spin = spin or {}
    why = {spin.get("excluded"), spin.get("s1_excluded")} | {x.get("reason") for x in spin.get("item_exclusions") or []}
    why = [k for k in SPIN_WHY_ORDER if k in why]
    if not why:
        return t["spin_ok_plain"]
    return t["spin_ok_why"].format(why=t["list_sep"].join(t["spin_why_" + k] for k in why))


def _repo_name(r, t):
    return t["repo_ref_redacted"].format(n=r["repo_id"]) if r.get("repo") is None else r["repo"]


PR_STATES = ("open", "merged", "closed", "draft")


def _pr_state(pr, t, red):
    """The PR's state in words, or "". A redacted page shows only the four known states: any other string is
    Orca free text and stays off the page."""
    state = pr.get("state")
    if not state or not isinstance(state, str):
        return ""
    low = state.strip().lower()
    if low in PR_STATES:
        return t["pr_state_" + low]
    return "" if red else _clip_text(state, 24)


def _pr_text(pr, t, red):
    ref = t["pr_hidden"] if pr.get("repo") is None or pr.get("number") is None else f'{pr["repo"]}#{pr["number"]}'
    text = t["hist_pr"].format(ref=ref)
    state = _pr_state(pr, t, red)
    return t["hist_pr_state"].format(pr=text, state=state) if state else text


def _panel_spin(b, model, t, clock):
    spin = b.get("spin") or {}
    hits = spin.get("hits") or []
    if not hits:
        return f'<p class="spinbox ok"><span aria-hidden="true">✓</span> {e(not_spinning_text(spin, t))}</p>'
    out = []
    for hit in hits:
        out.append(f'<div class="spinbox"><b>{e(t["spin_rule_" + hit["rule"].lower()])}</b>'
                   f'<span class="d">{e(spin_detail(hit, b["name"], t, clock))}</span>'
                   f'<small>{e(spin_evidence(hit, t, clock))}</small></div>')
    return "".join(out)


def _panel_direction(b, model, t):
    d = b.get("direction") or {}
    red = model["redacted"]
    unset = t["dir_hidden"] if red else t["dir_unset"]
    work = d.get("in_progress") or []
    rows = [f'<dt>{e(t["dir_purpose"])}</dt><dd>{e(d.get("purpose") or unset)}</dd>']
    if work:
        now_items = "".join(f'<li>{_work(w["ref"], w["title"])}</li>' for w in work[:5])
        done_items = "".join(
            f'<li>{(e(w["ref"]) + ": ") if len(work) > 1 else ""}{e(w.get("done_means") or unset)}</li>' for w in work[:5])
        rows.append(f'<dt>{e(t["dir_now"])}</dt><dd><ul>{now_items}</ul></dd>')
        rows.append(f'<dt>{e(t["dir_done_means"])}</dt><dd><ul>{done_items}</ul></dd>')
    else:
        rows.append(f'<dt>{e(t["dir_now"])}</dt><dd>{e(t["dir_none_now"])}</dd>')
    repos = d.get("repos") or []
    if repos:
        listing = t["list_sep"].join(f'{_repo_name(r, t)} ({r["items"]})' for r in repos)
        line = t("dir_repos", n=d.get("recent_pr_items", 0), list=listing)
    else:
        line = t["dir_repos_none"]
    return f'<dl>{"".join(rows)}</dl><p class="repos">{e(line)}</p>'


def _panel_history(b, model, t, clock):
    h = b.get("history") or {}
    rows = h.get("items") or []
    if not rows:
        return f'<p class="empty">{e(t["hist_empty"].format(days=h.get("days", 14)))}</p>'
    lis = []
    red = model["redacted"]
    states = False
    for r in rows[:PANEL_ROWS]:
        done = r["outcome"] == "done"
        prs = r.get("prs") or []
        states = states or any(_pr_state(p, t, red) for p in prs)
        extra = "".join(f'<small>{e(_pr_text(p, t, red))}</small>' for p in prs)
        if r.get("reason"):
            extra += f'<small>{e(t["hist_reason"].format(text=r["reason"]))}</small>'
        if r.get("duration_hours") is not None:
            extra += f'<small>{e(t["hist_took"].format(span=human_span(r["duration_hours"], t)))}</small>'
        lis.append(
            f'<li><span class="oc {"ok" if done else "cx"}">{e(t["out_done" if done else "out_canceled"])}</span>'
            f'<span class="t">{_work(r["ref"], r["title"])}{extra}</span>'
            f'<span class="m">{_time(clock, r["closed_at"])}</span></li>')
    more = len(rows) - PANEL_ROWS
    tail = f'<p class="hint">{e(t("hist_more", n=more))}</p>' if more > 0 else ""
    # "as last seen by Orca" once for the whole list, not on every row
    note = f'<p class="hint">{e(t["hist_pr_note"])}</p>' if states else ""
    return f'<ul class="rows hist">{"".join(lis)}</ul>{note}{tail}'


def spend_bot_href(spend_href, name, days=7):
    """This bot's row in the statement's ledger (``statement.bot_anchor``)."""
    from urllib.parse import quote
    return f"{spend_href}?period={days}d#bot-{days}-{quote(name, safe='')}"


def _panel_spend(pid, name, t, spend, spend_href):
    """Spend and output, 7 days. Without the spend statement in this run (the inbox never reads spend),
    only the way there. With it (``monitor.py --spend``) an empty slot: the numbers wait in the page's
    spend data (``render_spend_data``) and go in when the panel opens, so the inbox itself carries no money."""
    if not spend:
        return (f'<p class="bp-spend-off">{e(t["panel_spend_off"].format(bot=name))}</p><p class="bp-spend-more">'
                f'<a class="linkbtn" href="{e(spend_bot_href(spend_href, name))}">{e(t["panel_spend_bot"].format(bot=name))} →</a></p>')
    return f'<div class="bp-spend-body" data-spend-slot="{pid}"></div>'


def render_spend_data(model, t, spend, spend_href):
    """Each panel's spend section (``statement.panel_spend``) as JSON, plus the script that puts one in
    when its panel opens. Nothing at all without the statement."""
    if not spend:
        return ""
    from .statement import panel_spend
    data = {f"bp-{i}": panel_spend(spend["page"], b["name"], t.lang, spend_href, spend.get("wording"))
            for i, b in enumerate(_bot_order(model["bots"]))}
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (f'<script type="application/json" id="bp-spend-data">{text}</script>'
            f'<script>{_asset("panel_spend.js")}</script>')


def render_panel(i, b, model, t, clock, spend=None, spend_href="spend.html"):
    """One bot's panel: spin check, direction, last 14 days, spend and output. Hidden until a button opens it."""
    pid = f"bp-{i}"
    st = team_state(b)
    doing = _doing(b, t) or t["team_none"]
    paused = f'<span class="tag muted">{e(t["paused"])}</span> ' if b["paused"] else ""
    h = b.get("history") or {}
    summary = t["hist_sum"].format(done=h.get("done", 0), canceled=h.get("canceled", 0))
    return (
        f'<section class="botpanel" id="{pid}" data-panel-for="{e(b["name"])}" role="dialog" aria-modal="true"'
        f' aria-labelledby="{pid}-h" tabindex="-1" hidden>'
        f'<div class="bp-head"><h2 id="{pid}-h">{e(b["name"])}</h2>'
        f'<button type="button" class="bp-close" data-bp-close>{e(t["panel_close"])} ✕</button></div>'
        f'<p class="bp-stale" role="status">{e(t["panel_stale"])}</p>'
        f'<p class="bp-state"><span class="st st-{st}">{e(t["st_" + st])}</span> <span aria-hidden="true">·</span> {paused}{e(_clip_text(doing, TITLE_MAX))}</p>'
        # Spend first after the state: "what did it cost, what did it deliver" without scrolling.
        f'<section class="bp-spend" aria-labelledby="{pid}-m"><h3 id="{pid}-m"><span aria-hidden="true">💰</span> '
        f'{e(t["panel_spend_h"].format(days=7))}</h3>{_panel_spend(pid, b["name"], t, spend, spend_href)}</section>'
        f'<section aria-labelledby="{pid}-s"><h3 id="{pid}-s"><span aria-hidden="true">🌀</span> {e(t["panel_spin_h"])}</h3>'
        f'{_panel_spin(b, model, t, clock)}</section>'
        f'<section aria-labelledby="{pid}-d"><h3 id="{pid}-d"><span aria-hidden="true">🧭</span> {e(t["panel_dir_h"])}</h3>'
        f'{_panel_direction(b, model, t)}</section>'
        f'<section aria-labelledby="{pid}-l"><h3 id="{pid}-l"><span aria-hidden="true">📜</span> '
        f'{e(t["panel_hist_h"].format(days=h.get("days", 14)))} <span class="sum">· {e(summary)}</span></h3>'
        f'{_panel_history(b, model, t, clock)}</section></section>')


def render_panels(model, t, clock, spend=None, spend_href="spend.html"):
    bots = _bot_order(model["bots"])
    return ('<div class="scrim" data-scrim hidden></div>'
            + "".join(render_panel(i, b, model, t, clock, spend, spend_href) for i, b in enumerate(bots))
            + render_spend_data(model, t, spend, spend_href))


INBOX_SCHEMA = 1


def _inbox_text(model, t, clock, cards):
    """The answer and the cards as plain text in ``t``'s language: the same words the HTML page shows."""
    tot, th, red = model["totals"], model["thresholds"], model["redacted"]
    done = sum(len(b["done_today"]) for b in model["bots"])
    if cards:
        oldest = wait_start(cards[0], model["now"])
        answer = t("answer_act", n=len(cards))
        sub = t["answer_sub_act"].format(age=_wait_span(model["now"] - oldest, t), warn=tot["warn"], done=done)
    else:
        answer = t["answer_none"]
        sub = t["answer_sub_calm"].format(warn=tot["warn"], done=done)
    out = []
    for s in cards:
        act = action_text(s, t, red)
        title = s["title"] if s["title"] and s["title"] != s["ref"] else ""
        out.append({
            "kind_label": signal_label(s["kind"], t, th),
            "ago": clock.ago(wait_start(s, model["now"])),
            "ref": s["ref"],
            "title": _clip_text(title, TITLE_MAX),
            "reason": card_reason(s, t, th, red),
            "verb": act["word"],
            "action_label": act["label"],
            "action_hint": act["hint"],
        })
    return {"answer": answer, "sub": sub, "cards": out, **_sections_text(model, t, clock)}


def _title_or_empty(item):
    return _clip_text(item["title"], TITLE_MAX) if item["title"] and item["title"] != item["ref"] else ""


def _done_rows(model):
    """Done today across bots, newest first (the page's order)."""
    return sorted(((b["name"], d) for b in model["bots"] for d in b["done_today"]), key=lambda x: -x[1]["at"])


def _sections_text(model, t, clock):
    """The folded sections under the cards, as the page words them: keep an eye on, done today, team."""
    th = model["thresholds"]
    done = _done_rows(model)
    team = []
    for b in _bot_order(model["bots"]):
        team.append({
            "state_label": t["st_" + team_state(b)],
            "doing": _clip_text(_doing(b, t) or t["team_none"], TITLE_MAX),
            "paused_label": t["paused"] if b["paused"] else "",
            "counts": t["team_counts"].format(n=b["open"], done=len(b["done_today"])),
            "ago": clock.ago(b["last"]),
        })
    return {
        "sections": {
            "attention": t("sec_attention", n=len(model["warn"])),
            "done": t("sec_done", n=len(done)),
            "team": t["sec_team"],
            "team_empty": t["team_empty"],
        },
        "attention": [{"kind_label": signal_label(s["kind"], t, th), "ref": s["ref"], "title": _title_or_empty(s),
                       "reason": signal_why(s, t, th), "ago": clock.ago(s["at"])} for s in model["warn"]],
        "done_today": [{"ref": d["ref"], "title": _title_or_empty(d), "ago": clock.ago(d["at"])} for _, d in done],
        "team": team,
    }


def inbox_view(model):
    """Machine-readable inbox for other front ends (the Orca plugin): ``monitor.py --json``.

    The rules stay here: this is the same lists, order and wording as the
    page's answer, cards and folded sections, given in every language, so a
    front end only picks a language and draws. Each neutral list (``cards``,
    ``attention``, ``done_today``, ``team``) lines up index for index with the
    list of the same name under ``text[lang]``. Redacted models carry no link
    and no command.

    New fields are added without changing ``schema``; a front end must treat a
    missing list as "this monitor does not have it". ``spinning`` is the
    extension point for the spinning section (PR-4): ``None`` until the monitor
    shows it, then a list in the same neutral/text shape. ``spend`` (M-4) will
    be another optional block.
    """
    cards = action_items(model)
    red = model["redacted"]
    neutral = []
    for s in cards:
        action, command = card_action(s, red)
        neutral.append({
            "kind": s["kind"],
            "verb": VERB[s["kind"]],
            "bot": s["bot"],
            "target": s.get("target"),
            "since": int(wait_start(s, model["now"])),
            "link": None if red else s.get("link"),
            "action": action,
            "command": command,
        })
    text = {}
    for lang in LANGUAGES:
        t = strings(lang)
        local = localize(model, t)
        text[lang] = _inbox_text(local, t, Clock(model["now"], model.get("timezone"), t), action_items(local))
    return {
        "schema": INBOX_SCHEMA,
        "now": model["now"],
        "count": len(cards),
        "watch": model["totals"]["warn"],
        "redacted": red,
        "cards": neutral,
        "attention": [{"kind": s["kind"], "bot": s["bot"], "at": int(s["at"]) if s["at"] else None} for s in model["warn"]],
        "done_today": [{"bot": name, "at": int(d["at"])} for name, d in _done_rows(model)],
        "team": [{"name": b["name"], "state": team_state(b), "paused": bool(b["paused"]), "open": b["open"],
                  "done_today": len(b["done_today"]), "last": int(b["last"]) if b["last"] else None} for b in _bot_order(model["bots"])],
        "spinning": None,
        "text": text,
    }


def _fold(key, title, body, open_=False):
    return (f'<details class="fold" id="sec-{key}"{" open" if open_ else ""}><summary>{e(title)}</summary>'
            f'{body}</details>')


def spend_static_name(lang):
    """The spend statement's file in static mode (``monitor.py --spend``): spend.html for English,
    spend.<lang>.html otherwise. Fixed per language, so every inbox file links to it the same way."""
    return "spend.html" if lang == "en" else f"spend.{lang}.html"


def spend_link(t, href, cls):
    """The one way from the inbox to the spend statement. No number and no money on the inbox itself."""
    return f'<a class="{cls}" href="{e(href)}">{e(t["spend_link"])} →</a>'


def render_attention(model, t, clock):
    sigs = model["warn"]
    if not sigs:
        return ""
    th = model["thresholds"]
    rows = "".join(
        f'<li><span class="t"><b>{e(s["bot"])}</b> · {_work(s["ref"], s["title"])}'
        f'<small>{e(signal_why(s, t, th))}</small></span><span class="m">{_time(clock, s["at"])}</span></li>'
        for s in sigs)
    return _fold("attention", t("sec_attention", n=len(sigs)), f'<ul class="rows">{rows}</ul>')


def render_done(model, t, clock):
    done = sorted(((b["name"], d) for b in model["bots"] for d in b["done_today"]), key=lambda x: -x[1]["at"])
    if not done:
        return ""
    rows = "".join(
        f'<li><span class="t"><b>{e(name)}</b> · {_work(d["ref"], d["title"])}</span>'
        f'<span class="m">{_time(clock, d["at"])}</span></li>' for name, d in done)
    return _fold("done", t("sec_done", n=len(done)), f'<ul class="rows">{rows}</ul>')


def team_state(b):
    if b["level"] in ("act", "warn"):
        return b["level"]
    return b["mode"]


def render_team(model, t, clock, spend_href="spend.html"):
    bots = _bot_order(model["bots"])
    # Beside the Team heading (laid over the right end of its row), outside the fold so it shows when closed.
    link = f'<div class="teamlink">{spend_link(t, spend_href, "spendlink")}</div>'
    if not bots:
        return link + _fold("team", t["sec_team"], f'<p class="none">{e(t["team_empty"])}</p>', open_=True)
    lis = []
    for b in bots:
        st = team_state(b)
        doing = _doing(b, t) or t["team_none"]
        paused = f'{e(t["paused"])} · ' if b["paused"] else ""
        flag = (f' <span class="spinflag"><span aria-hidden="true">🌀</span> {e(t["spin_flag"])}</span>'
                if (b.get("spin") or {}).get("spinning") else "")
        lis.append(
            f'<li><button type="button" class="bot" data-bot="{e(b["name"])}" aria-haspopup="dialog">'
            f'<span class="nm"><b>{e(b["name"])}</b> <span class="st st-{st}">{e(t["st_" + st])}</span>{flag}</span>'
            f'<span class="bnow">{paused}{e(_clip_text(doing, TITLE_MAX))}</span>'
            f'<span class="m">{e(t["team_counts"].format(n=b["open"], done=len(b["done_today"])))} · '
            f'{_time(clock, b["last"])}</span>'
            f'<span class="more">{e(t["spin_more"])} →</span></button></li>')
    return link + _fold("team", t["sec_team"], f'<ul class="bots">{"".join(lis)}</ul>', open_=True)


def render_inbox(model, t, clock, spend_href="spend.html", spend=None):
    cards = action_items(model)
    return (render_answer(model, t, cards) + render_cards(model, t, clock, cards) + render_spin(model, t, clock)
            + render_attention(model, t, clock) + render_done(model, t, clock) + render_team(model, t, clock, spend_href)
            + f'<footer class="foot"><p>{e(t["footer_how"])}</p>'
              f'<p><a href="#history" data-view-to="history">{e(t["footer_history"])}</a></p>'
              f'<p>{spend_link(t, spend_href, "spendfoot")}</p></footer>'
            + render_panels(model, t, clock, spend, spend_href))


# ---------------------------------------------------------------- office

def _doing(b, t):
    cur = b.get("current")
    if not cur:
        return ""
    w = cur["title"] if cur["title"] and cur["title"] != cur["ref"] else cur["ref"]
    if cur["paused"]:
        key = "doing_paused"
    elif cur["blocker"] == "idle" and cur["status"] == "in_progress":
        key = "doing_inprog"
    else:
        key = {"working": "doing_working", "you": "doing_you", "idle": "doing_idle"}.get(cur["blocker"], "doing_wait")
    return t[key].format(w=w)


def _desk_card(b, t, clock, th):
    c = b["counts"]
    done = "".join(f'<li>{work_cell(d["ref"], d["title"])} <span class="muted">{e(clock.short(d["at"])[6:])}</span></li>'
                   for d in b["done_today"][:8])
    done = f'<ul class="done">{done}</ul>' if done else f'<p class="muted">{e(t["today_none"])}</p>'
    sig = "".join(f'<li>{signal_tag(s["kind"], t, th, sm=True)} <span>{work_cell(s["ref"], s["title"][:40])}</span></li>'
                  for s in b["signals"] if SIGNALS[s["kind"]] != "info")
    sig = f'<ul class="sig">{sig}</ul>' if sig else ""
    blk = blockers_text(b["blockers"], t, limit=4)
    return (
        f'<div class="card" role="tooltip" id="card-{e(b["id"])}"><b>{e(b["name"])}</b> '
        f'{level_tag(b["level"], t, b["n_act"] or b["n_warn"] or None)}'
        f'<h4>{e(t["today_done"])} ({len(b["done_today"])})</h4>{done}{sig}'
        f'<dl><dt>{e(t["col_inprog"])}</dt><dd>{c["in_progress"]}</dd><dt>{e(t["col_waiting"])}</dt><dd>{c["waiting"]}</dd>'
        f'<dt>{e(t["col_planned"])}</dt><dd>{c["planned"]}</dd><dt>{e(t["col_helpers"])}</dt><dd>{b["workers"]}</dd>'
        f'<dt>{e(t["col_last"])}</dt><dd>{e(clock.ago(b["last"]))}</dd></dl>'
        + (f'<p class="muted">{e(blk)}</p>' if blk else "") + '</div>')


def render_office(model, t, clock):
    th = model["thresholds"]
    bots = sorted(model["bots"], key=lambda b: b["name"].lower())
    desks, loungers = [], []
    for b in bots:
        shirt = shirt_for(b["name"])
        if b["pose"] == "away":
            desks.append(f'<div class="desk empty" aria-hidden="true">{cubicle_svg("away", shirt)}'
                         f'<div class="plate"><span>{e(t["empty_desk"])}</span></div></div>')
            loungers.append(f'<figure class="lounge-seat"><div class="seat">{lounge_figure_svg(shirt)}</div>'
                            f'<figcaption>{e(b["name"])}</figcaption></figure>')
            continue
        flag = tag("act", t["lvl_act"] + f' {b["n_act"]}', t["tip_lvl_act"]) if b["level"] == "act" else ""
        pose_label = t[f"pose_{b['pose']}"]
        doing = _doing(b, t)
        light = "act" if b["level"] == "act" else "warn" if b["level"] == "warn" else "ok"
        desks.append(
            f'<div class="desk pose-{b["pose"]} lv-{b["level"]}" tabindex="0" aria-describedby="card-{e(b["id"])}">'
            f'<div class="flags">{flag}</div>'
            f'{cubicle_svg(b["pose"], shirt, light)}'
            f'<div class="plate"><b>{e(b["name"])}</b><span class="pose">{e(pose_label)}</span>'
            + (f'<span class="doing">{e(doing)}</span>' if doing else "")
            + f'</div>{_desk_card(b, t, clock, th)}</div>')
    lounge = ("".join(loungers) if loungers else f'<p class="empty">{e(t["lounge_empty"])}</p>')
    legend = "".join(f'<li><span class="lg lg-{p}" aria-hidden="true"></span>{e(t["pose_" + p])}</li>'
                     for p in ("typing", "waiting", "thinking", "sleeping", "stuck", "hand_raised", "away"))
    legend += f'<li class="lights"><span class="lt lt-ok"></span><span class="lt lt-warn"></span><span class="lt lt-act"></span>{e(t["light_h"])}</li>'
    return (f'<p class="hint">{e(t["office_hint"])}</p>'
            f'<div class="floor"><div class="desks">{"".join(desks)}</div>'
            f'<section class="lounge" aria-label="{e(t["lounge"])}"><h3>{e(t["lounge"])}</h3>'
            f'<div class="sofa-row">{lounge}</div></section></div>'
            f'<details class="legend" open><summary>{e(t["legend"])}</summary><ul>{legend}</ul></details>')


# ---------------------------------------------------------------- timeline

RUN_RANK = {"failed": 4, "in_flight": 3, "ok": 2, "skipped": 1}


def _pct(at, start, span):
    return max(0.0, min(100.0, (at - start) / span * 100))


def _ticks(clock, start, end, days):
    out = []
    first = clock.dt(start).replace(minute=0, second=0, microsecond=0)
    if days:
        cur = first.replace(hour=0) + datetime.timedelta(days=1)
        step = datetime.timedelta(days=1)
        fmt = "%m-%d"
    else:
        cur = first + datetime.timedelta(hours=(3 - first.hour % 3) or 3)
        step = datetime.timedelta(hours=3)
        fmt = "%H:%M"
    while cur.timestamp() * 1000 < end:
        out.append((int(cur.timestamp() * 1000), cur.strftime(fmt)))
        cur += step
    return out


def _lane(b, t, clock, start, end, bin_ms):
    span = end - start
    tl = b["timeline"]
    bars = []
    for w in sorted(tl["workers"], key=lambda w: w["start"]):
        if w["end"] < start or w["start"] > end:
            continue
        left = _pct(max(w["start"], start), start, span)
        width = max(0.6, _pct(min(w["end"], end), start, span) - left)
        state = t["worker_live"] if w["live"] else t["worker_done"]
        label = w["label"] or w["title"]
        tip = (f'{b["name"]} · {t["helper"]} {state}\n{clock.short(w["start"])} → '
               f'{t["tl_now"] if w["live"] else clock.short(w["end"])}\n{w["ref"]}'
               + (f' · {label[:80]}' if label and label != w["ref"] else ""))
        cls = "bar live" if w["live"] else "bar"
        bars.append(f'<button type="button" class="{cls}" style="left:{left:.2f}%;width:{width:.2f}%" aria-label="{e(tip)}"></button>')

    bins = {}
    for r in tl["runs"]:
        if start <= r["at"] <= end:
            bins.setdefault((r["at"] - start) // bin_ms, []).append(r)
    runs = []
    for k, rs in sorted(bins.items()):
        worst = max(rs, key=lambda r: RUN_RANK[r["cat"]])["cat"]
        cnt = {c: sum(1 for r in rs if r["cat"] == c) for c in ("ok", "skipped", "in_flight", "failed")}
        head = t["runs_n"].format(n=len(rs)) + " · " + ", ".join(f'{t["run_" + c]} {n}' for c, n in cnt.items() if n)
        lines = [f'{b["name"]} · {clock.short(start + k * bin_ms)}', head]
        for r in [r for r in rs if r["cat"] != "skipped"][:4]:
            lines.append(f'{clock.short(r["at"])} {r["name"][:50]} ({t["run_" + r["cat"]]})'
                         + (f': {r["error"][:80]}' if r["error"] and r["cat"] == "failed" else ""))
        left = _pct(start + k * bin_ms + bin_ms / 2, start, span)
        cls = "run " + {"in_flight": "flight"}.get(worst, worst)
        runs.append(f'<button type="button" class="{cls}" style="left:{left:.2f}%" aria-label="{e(chr(10).join(lines))}"></button>')

    ebins = {}
    for ev in tl["events"]:
        if start <= ev["at"] <= end:
            ebins.setdefault((ev["at"] - start) // bin_ms, []).append(ev)
    evs = []
    for k, es in sorted(ebins.items()):
        es.sort(key=lambda x: x["at"])
        kinds = {x["kind"] for x in es}
        cls = "closed" if "closed" in kinds else ("created" if "created" in kinds else "act")
        lines = [f'{b["name"]} · ' + t["events_n"].format(n=len(es))]
        for x in es[:5]:
            title = x["ref"] if x["title"] == x["ref"] else f'{x["ref"]} · {x["title"][:60]}'
            lines.append(f'{clock.short(x["at"])} {t["ev_" + x["kind"]]}: {title}')
        if len(es) > 5:
            lines.append(t["more"].format(n=len(es) - 5))
        left = _pct(start + k * bin_ms + bin_ms / 2, start, span)
        evs.append(f'<button type="button" class="ev {cls}" style="left:{left:.2f}%" aria-label="{e(chr(10).join(lines))}"></button>')

    return (f'<div class="lane"><div class="lane-name">{e(b["name"])}</div><div class="track">'
            f'<div class="row r-w" data-row="{e(t["tl_workers"])}">{"".join(bars)}</div>'
            f'<div class="row r-r" data-row="{e(t["tl_runs"])}">{"".join(runs)}</div>'
            f'<div class="row r-e" data-row="{e(t["tl_items"])}">{"".join(evs)}</div>'
            f'</div></div>')


def _timeline_range(model, t, clock, hours, bin_ms, key):
    end = model["now"]
    start = end - hours * HOUR_MS
    ticks = _ticks(clock, start, end, days=hours > 48)
    grid = "".join(
        f'<span class="tick{" odd" if n % 2 else ""}" style="left:{p:.2f}%">{"" if p > 94 else f"<i>{e(lbl)}</i>"}</span>'
        for n, (at, lbl) in enumerate(ticks) for p in [_pct(at, start, end - start)])
    lanes = "".join(_lane(b, t, clock, start, end, bin_ms) for b in sorted(model["bots"], key=lambda b: b["name"].lower()))
    return (f'<div class="tl" data-range="{key}"><div class="lane axis"><div class="lane-name"></div>'
            f'<div class="track">{grid}<span class="now-label">{e(t["tl_now"])}</span></div></div>'
            f'<div class="lanes"><div class="gridlines">{grid}<span class="now"></span></div>{lanes}</div></div>')


def render_timeline(model, t, clock):
    items = [("bar live", "lg_worker_live"), ("bar", "lg_worker_done"), ("run ok", "lg_run_ok"),
             ("run flight", "lg_run_in_flight"), ("run failed", "lg_run_failed"), ("run skipped", "lg_run_skipped"),
             ("ev created", "lg_ev_created"), ("ev act", "lg_ev_act"), ("ev closed", "lg_ev_closed")]
    legend = '<ul class="tl-legend">' + "".join(
        f'<li><span class="{cls} sw" aria-hidden="true"></span>{e(t[k])}</li>' for cls, k in items) + "</ul>"
    toggle = (f'<div class="seg" role="group"><button type="button" data-set-range="24h" aria-pressed="true">{e(t["tl_24h"])}</button>'
              f'<button type="button" data-set-range="7d" aria-pressed="false">{e(t["tl_7d"])}</button></div>')
    skipped = (f'<label class="check"><input type="checkbox" id="show-skipped"> {e(t["tl_show_skipped"])}</label>')
    return (f'<div class="tl-head">{toggle}{skipped}</div>{legend}'
            + _timeline_range(model, t, clock, 24, 15 * 60 * 1000, "24h")
            + _timeline_range(model, t, clock, 24 * 7, 2 * HOUR_MS, "7d")
            + f'<p class="hint">{e(t["tl_hint"])}</p>')


# ---------------------------------------------------------------- page

LIVE_STRING_KEYS = ("live_age", "live_sec", "live_min", "live_loading", "live_error", "live_nodata", "live_offline")
LIVE_STATE_SLOT = 'data-state=""'


def render_live_bar(t, live):
    """Status line for ``--serve`` mode. The server fills ``data-state`` per request."""
    attrs = "".join(f' data-{k.replace("_", "-")}="{e(t[k])}"' for k in LIVE_STRING_KEYS)
    return (f'<div id="live" class="live" role="status" aria-live="polite" data-poll="{int(live["poll"])}"'
            f' data-ttl="{int(live["ttl"])}" {LIVE_STATE_SLOT}{attrs}>'
            f'<span class="live-dot" aria-hidden="true"></span><span class="live-text">{e(t["live_loading"])}</span></div>')


LANG_STORE_KEY = "orca-bot-monitor.lang"


def render_lang_switch(lang, t, links, mode="static"):
    """The language switch: one link to the other language, labelled in that language.

    ``links`` maps each other language to its page (a file name in static
    mode, ``/<lang>/`` in ``--serve`` mode). The script beside it remembers a
    click; a static file then opens the reader's last choice (and never
    guesses from the browser language).
    Returns ``(markup, css, script)``; all three are only this switch.
    """
    to = SWITCH_TO[lang]
    if to not in links:
        return "", "", ""
    other = strings(to)
    markup = (f'<nav class="langsw" aria-label="{e(t["lang_switch"])}" data-lang="{e(lang)}" data-mode="{e(mode)}"'
              f' data-alts="{e(json.dumps(links, sort_keys=True))}">'
              f'<a href="{e(links[to])}" hreflang="{e(other["html_lang"])}" lang="{e(other["html_lang"])}"'
              f' data-lang-to="{e(to)}">{e(other["lang_name"])}</a></nav>')
    css = f'<style id="langsw-css">{_asset("lang.css")}</style>'
    script = f'<script id="langsw-js">{_asset("lang.js").replace("__STORE_KEY__", LANG_STORE_KEY).replace("__COOKIE__", LANG_COOKIE)}</script>'
    return markup, css, script


def render_waiting_page(language, title, live):
    """Shown in ``--serve`` mode until the first Orca read succeeds."""
    t = strings(language)
    title = title or t["default_title"]
    return (
        f'<!DOCTYPE html><html lang="{t["html_lang"]}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="color-scheme" content="light dark"><title>{e(title)}</title>'
        f'<style>{_asset("style.css")}</style></head><body>'
        f'<header class="top"><div class="titles"><h1>{e(title)}</h1>'
        f'<p class="sub">{e(t["source"])}</p></div></header>{render_live_bar(t, live)}'
        f'<div id="tip" role="status" hidden></div><script>{_asset("app.js")}</script></body></html>')


def render_made_ago(model, t):
    """Static files: "made 3 days ago", filled in by the browser from the time the page was made.
    The line turns into a warning once the page is a day old."""
    spans = {k: [t[f"span_{k}.one"], t[f"span_{k}.other"]] for k in ("min", "hour", "day", "month", "year")}
    fmts = "".join(f' data-{k.replace("_", "-")}="{e(t[k])}"' for k in ("ago_fmt", "made_ago", "made_old"))
    return (f'<p class="made" data-at="{int(model["now"])}" data-spans="{e(json.dumps(spans, ensure_ascii=False))}"'
            f'{fmts} hidden></p>')


def render_page(model, refresh=0, demo=False, live=None, lang=None, links=None, spend=None):
    """``live`` (``{"poll": s, "ttl": s}``) switches to ``--serve`` mode: no meta refresh, a live status line.

    ``spend`` ({"page": statement page model, "wording": ...}): the spend statement built in the same
    run (``monitor.py --spend``); the bot panels then show its numbers. None: they link to it.

    ``lang`` defaults to the model's language. ``links`` (language -> URL of
    that language's page) adds the language switch.
    """
    lang = lang or model["language"]
    t = strings(lang)
    model = localize(model, t)
    spend_href = "spend" if live else spend_static_name(lang)
    switch, switch_css, switch_js = render_lang_switch(lang, t, links or {}, "live" if live else "static")
    clock = Clock(model["now"], model.get("timezone"), t)
    title = model["title"] or t["default_title"]
    notes = [t["generated"].format(time=clock.stamp(model["now"])), t["source"]]
    if model["redacted"]:
        notes.append(t["redacted"])
    if demo:
        notes.append(t["demo"])
    meta = f'<meta http-equiv="refresh" content="{int(refresh)}">' if refresh and not live else ""
    # Office (?view=office, an easter egg) and History (the footer link) keep
    # their old render for now; neither is in the navigation.
    back = f'<p class="back"><a href="#" data-view-to="inbox">← {e(t["view_back"])}</a></p>'
    office_back = f'<p class="back"><a href="?" data-view-to="inbox">← {e(t["view_back"])}</a></p>'
    alt = (f'<section id="office" class="alt" aria-labelledby="h-office">{office_back}'
           f'<h2 id="h-office">{e(t["tab_office"])}</h2><div id="panel-office">{render_office(model, t, clock)}</div></section>'
           f'<section id="history" class="alt" aria-labelledby="h-history">{back}'
           f'<h2 id="h-history">{e(t["footer_history"])}</h2><div id="panel-timeline">{render_timeline(model, t, clock)}</div></section>')
    return (
        f'<!DOCTYPE html><html lang="{t["html_lang"]}"><head><meta charset="utf-8">{meta}'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="color-scheme" content="light dark"><title>{e(title)}</title>'
        f'<style>{_asset("style.css")}</style>{switch_css}</head><body>'
        f'<header class="top"><div class="titles">{switch}<p class="team">{e(title)}</p>'
        f'<p class="sub">{e(" · ".join(notes))}</p>{"" if live else render_made_ago(model, t)}</div></header>'
        f'{render_live_bar(t, live) if live else ""}'
        f'<main id="inbox">{render_inbox(model, t, clock, spend_href, spend)}</main>{alt}<div id="tip" role="status" hidden></div>'
        f'{switch_js}<script>{_asset("app.js")}</script></body></html>')
