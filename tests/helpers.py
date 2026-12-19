import copy

from botmonitor.config import DEFAULTS

H = 3600 * 1000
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


def worker(state, started_h, settled_h=None):
    return {"kind": "dispatch", "state": state, "title": "worker", "startedAt": NOW - int(started_h * H),
            "settledAt": None if settled_h is None else NOW - int(settled_h * H)}


def snap(items, runs=(), automations=()):
    return {"now": NOW, "timezone": "UTC", "bots": [{"id": "b1", "name": "Atlas"}],
            "items": {"b1": list(items)}, "automations": list(automations), "runs": list(runs)}
