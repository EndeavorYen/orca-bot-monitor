"""Text and event rules used by the analysis.

Every rule tries a structured field first (event actor, link state, status
change cause) and only falls back to text matching when no structured field
answers the question. The text patterns cover Chinese and English.
"""
import re

# --- owner decisions -------------------------------------------------------

OWNER_WORDS = r"(?:擁有者|老闆|owner)"
DECIDE_WORDS = r"(?:拍板|決定|同意|核准|全照|照建議|答覆|decided|approved|agreed|answered|signed off)"
PAUSE_WORDS = (
    r"(?:暫停|延後|擱置|先不|先放|晚點再|之後再|再評估|再決定|"
    r"等.{0,30}(?:結束|完成|之後|以後|後)再|"
    r"on hold|paused?|pausing|defer(?:red)?|postpone[sd]?|put off|later)"
)
OWNER_RE = re.compile(OWNER_WORDS, re.I)
DECIDE_RE = re.compile(DECIDE_WORDS, re.I)
PAUSE_RE = re.compile(PAUSE_WORDS, re.I)
# "item 963 e17171": a pointer to an event on another item.
REF_EVENT_RE = re.compile(r"(?:item|task|工作)\s*#?(\d+)\D{0,8}?\b(e\d+)\b", re.I)

# --- waiting ---------------------------------------------------------------

WATCH_RE = re.compile(
    r"(?:每\s*\d+\s*(?:分|分鐘|小時|天)|每(?:小時|天|日|週|周|月)|長期|持續|監看|監控|告警|警報|巡檢|"
    r"every\s+\d+|hourly|daily|weekly|monitor|watch(?:ing)?|alert|recurring|ongoing)", re.I)
HUMAN_RE = re.compile(
    r"(?:審|核准|簽核|人類|人工|review|approv|sign[- ]off|@[A-Za-z]|\b[A-Z]{2,}\.[A-Z]{2,}\b)")

# A person named right after a wait verb: "等 ALICE 確認", "waiting for @bob".
PERSON_AFTER_WAIT_RE = re.compile(r"(?:等|待|waiting (?:for|on)|wait for)\s*(@?[A-Z][A-Z.]{2,}|@\w+)")
NOT_PEOPLE = {"API", "SSO", "DNS", "VPN", "SQL", "HTTP", "HTTPS", "JSON", "GPU", "CPU", "DEV", "MAIN", "CICD", "UAT", "QA"}


def person_waited_on(text, names):
    """A person (not a bot, not an acronym) named right after a wait verb."""
    for m in PERSON_AFTER_WAIT_RE.finditer(text or ""):
        word = m.group(1).lstrip("@").rstrip(".")
        start = m.start(1)
        if any(name_re(a).match(text, start) or text[start:].lower().startswith(a.lower()) for a in names):
            continue
        if word.upper() in NOT_PEOPLE:
            continue
        return word
    return None


# --- item references -------------------------------------------------------

ITEM_NUM_RE = re.compile(r"(?:item|task|工作)\s*#?(\d+)", re.I)
# MR / issue / PR codes such as "!12" or "#34", optionally after a repo name.
CODE_RE = re.compile(r"(?:([A-Za-z][\w.-]*[A-Za-z0-9])\s+)?([!#]\d+)(?!\d)")

# --- technical noise removed from notes ------------------------------------

NOISE_RES = [
    re.compile(r"https?://\S+"),
    re.compile(r"\b(?:dispatch|ctx|msg|run|auto)[:_][\w-]+", re.I),
    re.compile(r"\be\d{4,}\b"),
    re.compile(r"\bhead\s+[0-9a-f]{6,}\b", re.I),
    re.compile(r"\b[0-9a-f]{7,}\b"),
    re.compile(r"\b[0-9a-f]{8}-[0-9a-f-]{27,}\b"),
    re.compile(r"\bprecheck\b", re.I),
    re.compile(r"[`*]"),
]


def clean_note(text):
    """Drop urls, ids, hashes and markup from a bot's free-text note."""
    text = text or ""
    for rx in NOISE_RES:
        text = rx.sub("", text)
    text = re.sub(r"[（(]\s*[，,、;；:\s]*[)）]", "", text)
    text = re.sub(r"\s+([，。,.;；、])", r"\1", text)
    text = re.sub(r"([，,、;；])(\s*[，,、;；])+", r"\1", text)
    return " ".join(text.split())


def name_re(name):
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", re.I)


def mentioned(text, names):
    """Names (with aliases) that appear in text. ``names`` maps alias -> canonical name."""
    found = []
    for alias, canon in names.items():
        if canon not in found and name_re(alias).search(text or ""):
            found.append(canon)
    return found


def strip_names(text, names):
    for alias in names:
        text = name_re(alias).sub(" ", text or "")
    return text


def codes(text):
    """MR/issue codes in text as {(repo or None, code)}."""
    return {((m.group(1) or "").lower() or None, m.group(2)) for m in CODE_RE.finditer(text or "")}


def has_code(text, repo, code):
    text = text or ""
    if not re.search(re.escape(code) + r"(?!\d)", text):
        return False
    return repo is None or repo in text.lower()


def item_numbers(text):
    return {int(n) for n in ITEM_NUM_RE.findall(text or "")}


# --- events ----------------------------------------------------------------

# Link kinds that give the owner something to check (design manager-view §3.2).
EVIDENCE_KINDS = ("pr", "url", "file")


def compact_event(ev):
    """Keep only what the rules need from one `bot item show` event."""
    actor = ev.get("actor") or {}
    data = ev.get("data") or {}
    text = data.get("text") or data.get("note") or data.get("description") or ""
    out = {
        "id": ev.get("id"), "kind": ev.get("kind"), "at": ev.get("at") or 0,
        "actor": actor.get("kind") or "", "why": actor.get("why") or "",
        "to": data.get("to"), "from": data.get("from"), "cause": data.get("cause"),
        "answers": data.get("answers"), "text": text,
    }
    # `linked` (and `made`) events list what they added as "kind:ref" strings. PR, URL and
    # file links carry no time of their own, so this is the only place to learn it.
    added = data.get("links")
    links = [s for s in added if isinstance(s, str) and s.partition(":")[0] in EVIDENCE_KINDS] \
        if isinstance(added, list) else []
    if links:
        out["links"] = links
    return out


def is_owner(ev):
    return ev.get("actor") == "owner"


def is_progress(ev):
    """A bot (or its worker) did something. Owner input and Orca reminders do not count."""
    return ev.get("actor") not in ("owner", "orca", "") and ev.get("kind") != "made"


def owner_decision(item, events, ref_events):
    """When the owner last decided something for this item, and how we know.

    1. An event on this item whose actor is the owner (an answer, or the
       status change that ends Needs you with cause "answer").
    2. The item text points at an owner event on another item ("item 963
       e17171") and that event's actor is the owner.
    3. Text fallback: the item description says the owner decided
       (owner word + decision word, Chinese or English). The decision time is
       then the item's creation time.
    Returns (epoch ms, method) or (None, None).
    """
    owner_ats = [e["at"] for e in events if is_owner(e)]
    if owner_ats:
        return max(owner_ats), "event"
    texts = [item.get("title") or "", item.get("description") or ""]
    texts += [e.get("text") or "" for e in events if e.get("kind") == "made"]
    for text in texts:
        for m in REF_EVENT_RE.finditer(text):
            ref = (ref_events or {}).get(m.group(2))
            if ref and ref.get("actor") == "owner":
                return ref.get("at") or item.get("createdAt"), "ref"
    for text in texts[1:]:
        if OWNER_RE.search(text) and DECIDE_RE.search(text) and not PAUSE_RE.search(text):
            return item.get("createdAt"), "text"
    return None, None


def last_text_event(events):
    for ev in sorted(events, key=lambda e: e["at"], reverse=True):
        if ev.get("text") and ev.get("actor") != "orca":
            return ev
    return None


def owner_paused(item, events, now):
    """Is this item parked on purpose by the owner?

    Structured: snoozedUntil is in the future, or the latest status change
    was made by the owner and moved the item back to Planned (not the
    change that answering a Needs you question makes).
    Text fallback: the latest event that carries text (comment, status note
    or the creation description) names the owner and a pause or defer word.
    With no events, the item description is used instead.
    """
    if (item.get("snoozedUntil") or 0) > now:
        return "snooze"
    statuses = sorted((e for e in events if e.get("kind") == "status"), key=lambda e: e["at"])
    last = statuses[-1] if statuses else None
    if last and is_owner(last) and last.get("to") == "planned" and last.get("cause") != "answer" \
            and last.get("from") != "needs_you":
        return "event"
    ev = last_text_event(events)
    text = ev["text"] if ev else (item.get("description") or "")
    if PAUSE_RE.search(text) and (OWNER_RE.search(text) or (ev and is_owner(ev))):
        return "text"
    return None


def watching(item):
    """Waiting on purpose for a long time: linked to an enabled schedule, or the
    wait note describes ongoing monitoring."""
    for link in item.get("links") or []:
        if link.get("kind") == "automation" and link.get("active"):
            return "schedule"
    if WATCH_RE.search((item.get("wait") or {}).get("text") or ""):
        return "text"
    return None
