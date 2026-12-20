import copy

from botmonitor.config import DEFAULTS

H = 3600 * 1000
D = 24 * H
NOW = 1_773_150_000_000  # fixed "now" for every test


def cfg(**thresholds):
    c = copy.deepcopy(DEFAULTS)
    c["thresholds"].update(thresholds)
    return c


def item(n, status, idle_h, links=(), **extra):
    base = {"uid": f"u{n}", "number": n, "title": f"Task {n}", "status": status,
            "createdAt": NOW - int((idle_h + 1) * H), "lastActivityAt": NOW - int(idle_h * H), "links": list(links)}
    base.update(extra)
    return base


def waiting(n, idle_h, text, since_h=None, **extra):
    return item(n, "waiting", idle_h, wait={"text": text, "at": NOW - int((since_h or idle_h) * H)}, **extra)


def worker(state, started_h, settled_h=None):
    return {"kind": "dispatch", "state": state, "title": "worker", "startedAt": NOW - int(started_h * H),
            "settledAt": None if settled_h is None else NOW - int(settled_h * H)}


def schedule_link(active=True):
    return {"kind": "automation", "ref": "a1", "name": "check", "active": active}


def ev(eid, kind, at_h, actor="bot", text="", **data):
    return {"id": eid, "kind": kind, "at": NOW - int(at_h * H), "actor": actor, "why": "",
            "to": data.get("to"), "from": data.get("frm"), "cause": data.get("cause"),
            "answers": data.get("answers"), "text": text}


def snap(items, runs=(), automations=(), events=None, ref_events=None, others=None):
    """One bot "Atlas" (id b1) unless ``others`` maps more bot names to item lists."""
    bots = [{"id": "b1", "name": "Atlas"}]
    all_items = {"b1": list(items)}
    for k, (name, its) in enumerate((others or {}).items()):
        bots.append({"id": f"b{k + 2}", "name": name})
        all_items[f"b{k + 2}"] = list(its)
    return {"now": NOW, "timezone": "UTC", "bots": bots, "items": all_items, "automations": list(automations),
            "runs": list(runs), "events": events or {}, "ref_events": ref_events or {}}
