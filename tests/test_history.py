"""Per-bot history, direction and idle spinning (model only)."""
import json
import unittest

from botmonitor.analyze import analyze
from botmonitor.history import parse_pr
from botmonitor.render import render_page
from botmonitor.source import load_demo
from tests.helpers import D, H, NOW, cfg, ev, item, schedule_link, snap, waiting, worker

AUTO = {"id": "a1", "name": "Sweep", "enabled": True, "bot": {"botId": "b1"}}


def run(status, at_h, auto="a1", error=None):
    return {"automationId": auto, "scheduledFor": NOW - int(at_h * H), "status": status, "error": error}


def spin(model, bot=0):
    return model["bots"][bot]["spin"]


def rules_hit(model, bot=0):
    return sorted(h["rule"] for h in spin(model, bot)["hits"])


def finished(n, first_h=40, step_h=5):
    """n finished workers, the first started first_h hours ago."""
    return [worker("completed", first_h - k * step_h, first_h - k * step_h - 1) for k in range(n)]


def closed(n, status, closed_h, created_h, links=(), **extra):
    i = item(n, status, closed_h, links=links, **extra)
    i["createdAt"] = NOW - int(created_h * H)
    i["closedAt"] = NOW - int(closed_h * H)
    return i


def pr_link(ref, state="merged"):
    return {"kind": "pr", "ref": ref, "pr": {"ref": ref, "number": int(ref.rsplit("#", 1)[1]), "state": state}}


# --- S1: real wake-ups, nothing moved ---------------------------------------

class S1Tests(unittest.TestCase):
    def quiet_planned(self):
        return item(1, "planned", 30)

    def test_three_wakeups_without_activity_is_spinning(self):
        runs = [run("completed", h) for h in (2, 8, 14)]
        m = analyze(snap([self.quiet_planned()], runs=runs, automations=[AUTO]), cfg())
        self.assertEqual(rules_hit(m), ["S1"])
        hit = spin(m)["hits"][0]
        self.assertEqual((hit["kind"], hit["wakes"], hit["window_hours"]), ("runs", 3, 24))
        self.assertEqual(hit["automations"], [{"id": "a1", "name": "Sweep", "wakes": 3}])
        self.assertTrue(spin(m)["spinning"])

    def test_two_wakeups_or_recent_activity_is_not(self):
        two = analyze(snap([self.quiet_planned()], runs=[run("completed", 2), run("dispatched", 5)],
                           automations=[AUTO]), cfg())
        self.assertEqual(rules_hit(two), [])
        runs = [run("completed", h) for h in (2, 8, 14)]
        moved = analyze(snap([item(1, "planned", 10)], runs=runs, automations=[AUTO]), cfg())
        self.assertEqual(rules_hit(moved), [])

    def test_threshold_from_config(self):
        runs = [run("completed", 2), run("completed", 8)]
        m = analyze(snap([self.quiet_planned()], runs=runs, automations=[AUTO]), cfg(spin_runs=2))
        self.assertEqual(rules_hit(m), ["S1"])

    def test_waiting_with_enabled_schedule_link_is_not(self):
        w = waiting(1, 30, "vendor reply", links=[schedule_link()])
        runs = [run("completed", h) for h in (2, 8, 14, 20)]
        self.assertEqual(rules_hit(analyze(snap([w], runs=runs, automations=[AUTO]), cfg())), [])

    def test_waiting_with_disabled_schedule_link_still_counts(self):
        w = waiting(1, 30, "vendor reply", links=[schedule_link(active=False)])
        runs = [run("completed", h) for h in (2, 8, 14)]
        self.assertEqual(rules_hit(analyze(snap([w], runs=runs, automations=[AUTO]), cfg())), ["S1"])

    def test_skipped_precheck_runs_are_not_wakeups(self):
        runs = [run("skipped_precheck", k * 24 / 500) for k in range(500)]
        m = analyze(snap([self.quiet_planned()], runs=runs, automations=[AUTO]), cfg())
        self.assertEqual(rules_hit(m), [])
        self.assertFalse(spin(m)["spinning"])

    def test_live_worker_silent_six_hours_stays_attention(self):
        busy = item(1, "in_progress", 7, links=[worker("working", 8)])
        runs = [run("completed", h) for h in (9, 12, 15)]
        busy["lastActivityAt"] = NOW - 30 * H  # nothing at all moved in the window
        m = analyze(snap([busy], runs=runs, automations=[AUTO]), cfg())
        self.assertEqual([s["kind"] for s in m["bots"][0]["signals"] if s["kind"] != "failed_run"],
                         ["stalled_worker"])
        self.assertEqual(rules_hit(m), [])
        self.assertFalse(spin(m)["spinning"])


# --- S2: the same failure again and again ----------------------------------

class S2Tests(unittest.TestCase):
    def test_three_failures_in_a_row_is_spinning(self):
        runs = [run("dispatch_failed", h, error="boom") for h in (1, 9, 17)]
        m = analyze(snap([], runs=runs, automations=[AUTO]), cfg())
        self.assertEqual(rules_hit(m), ["S2"])
        hit = spin(m)["hits"][0]
        self.assertEqual((hit["id"], hit["name"], hit["failures"]), ("a1", "Sweep", 3))
        self.assertEqual(hit["statuses"], ["dispatch_failed"] * 3)
        self.assertEqual(hit["error"], "boom")

    def test_failure_followed_by_success_is_not(self):
        runs = [run("dispatch_failed", h) for h in (9, 17, 25)] + [run("completed", 1)]
        self.assertEqual(rules_hit(analyze(snap([], runs=runs, automations=[AUTO]), cfg())), [])

    def test_skipped_runs_do_not_break_the_streak(self):
        runs = [run("dispatch_failed", h) for h in (3, 9, 17)] + [run("skipped_precheck", h) for h in (1, 5, 12)]
        self.assertEqual(rules_hit(analyze(snap([], runs=runs, automations=[AUTO]), cfg())), ["S2"])

    def test_old_streak_or_disabled_schedule_is_not(self):
        old = [run("dispatch_failed", h) for h in (30, 40, 50)]
        self.assertEqual(rules_hit(analyze(snap([], runs=old, automations=[AUTO]), cfg())), [])
        off = {**AUTO, "enabled": False}
        runs = [run("dispatch_failed", h) for h in (1, 9, 17)]
        self.assertEqual(rules_hit(analyze(snap([], runs=runs, automations=[off]), cfg())), [])


# --- S3: one item, many finished workers ----------------------------------

class S3Tests(unittest.TestCase):
    def test_four_finished_workers_without_status_change_is_spinning(self):
        i = item(1, "in_progress", 1, links=finished(4))
        m = analyze(snap([i], events={"u1": [ev("e1", "comment", 3, text="trying again")]}), cfg())
        self.assertIn("S3", rules_hit(m))
        hit = [h for h in spin(m)["hits"] if h["rule"] == "S3"][0]
        self.assertEqual((hit["ref"], hit["attempts"], hit["window_hours"], hit["reset_by_owner"]),
                         ("task 1", 4, 48, False))

    def test_three_workers_or_a_status_event_is_not(self):
        three = item(1, "in_progress", 1, links=finished(3))
        self.assertNotIn("S3", rules_hit(analyze(snap([three]), cfg())))
        four = item(1, "in_progress", 1, links=finished(4))
        moved = {"u1": [ev("e1", "status", 20, to="in_progress", frm="waiting")]}
        self.assertNotIn("S3", rules_hit(analyze(snap([four], events=moved), cfg())))

    def test_workers_outside_the_window_do_not_count(self):
        i = item(1, "in_progress", 1, links=finished(4, first_h=70, step_h=5))
        self.assertNotIn("S3", rules_hit(analyze(snap([i]), cfg())))

    def test_owner_event_restarts_the_count(self):
        links = finished(4, first_h=40, step_h=5) + [worker("completed", 6, 5)]
        owner = {"u1": [ev("e1", "answer", 10, actor="owner", text="go")]}
        m = analyze(snap([item(1, "in_progress", 1, links=links)], events=owner), cfg())
        self.assertNotIn("S3", rules_hit(m))
        more = links + [worker("completed", k, k - 0.5) for k in (8, 7, 4)]
        m = analyze(snap([item(1, "in_progress", 1, links=more)], events=owner), cfg())
        hit = [h for h in spin(m)["hits"] if h["rule"] == "S3"][0]
        self.assertEqual((hit["attempts"], hit["reset_by_owner"]), (4, True))


# --- exclusions that apply to every rule ------------------------------------

class ExclusionTests(unittest.TestCase):
    runs = [run("completed", h) for h in (2, 8, 14)]

    def test_needs_you_is_not_spinning(self):
        q = item(1, "needs_you", 30, question={"text": "pick"}, links=finished(4))
        m = analyze(snap([q], runs=self.runs, automations=[AUTO]), cfg())
        self.assertEqual(rules_hit(m), [])

    def test_owner_snoozed_or_paused_is_not_spinning(self):
        snoozed = item(1, "in_progress", 30, links=finished(4), snoozedUntil=NOW + D)
        self.assertEqual(rules_hit(analyze(snap([snoozed], runs=self.runs, automations=[AUTO]), cfg())), [])
        parked = item(1, "planned", 30, links=finished(4))
        evs = {"u1": [ev("e1", "status", 50, actor="owner", to="planned", frm="in_progress")]}
        m = analyze(snap([parked], runs=self.runs, automations=[AUTO], events=evs), cfg())
        self.assertEqual(rules_hit(m), [])

    def test_paused_bot_is_not_spinning(self):
        s = snap([item(1, "in_progress", 30, links=finished(4))],
                 runs=self.runs + [run("dispatch_failed", h, auto="a1") for h in (1, 3, 5)], automations=[AUTO])
        s["bots"][0]["paused"] = True
        sp = spin(analyze(s, cfg()))
        self.assertEqual((sp["spinning"], sp["excluded"], sp["hits"]), (False, "bot_paused", []))


# --- history and direction ---------------------------------------------------

class HistoryTests(unittest.TestCase):
    def bot_snapshot(self):
        done = closed(1, "done", 30, 60, links=[pr_link("acme/api#12"), worker("completed", 58, 55)],
                      title="Ship the importer")
        canceled = closed(2, "canceled", 10, 20, title="Try the old parser", closeNote="superseded by the importer")
        old = closed(3, "done", 20 * 24, 21 * 24)
        busy = item(4, "in_progress", 1, title="Port the exporter", doneMeans="exports match the golden files",
                    links=[{"kind": "dispatch", "state": "working", "startedAt": NOW - H, "settledAt": None,
                            "pr": {"ref": "acme/web#7", "state": "draft"}}])
        more = [closed(10 + k, "done", 40 + k, 50 + k, links=[pr_link(f"acme/{'api' if k < 3 else 'docs'}#{k + 20}")])
                for k in range(5)]
        s = snap([done, canceled, old, busy] + more)
        s["bots"][0]["purpose"] = "Keeps the data importer healthy"
        return s

    def test_history_keeps_done_and_canceled_in_window(self):
        h = analyze(self.bot_snapshot(), cfg())["bots"][0]["history"]
        self.assertEqual((h["days"], h["done"], h["canceled"]), (14, 6, 1))
        by_ref = {r["ref"]: r for r in h["items"]}
        self.assertNotIn("task 3", by_ref)
        self.assertEqual(by_ref["task 2"]["outcome"], "canceled")
        self.assertEqual(by_ref["task 2"]["reason"], "superseded by the importer")
        self.assertEqual(by_ref["task 1"]["reason"], None)
        self.assertEqual(by_ref["task 1"]["duration_hours"], 30.0)
        self.assertEqual(by_ref["task 1"]["worker_hours"], 3.0)
        self.assertEqual(by_ref["task 1"]["prs"], [{"repo": "acme/api", "repo_id": 1, "number": 12, "state": "merged"}])
        self.assertEqual(h["items"][0]["ref"], "task 2")  # newest first

    def test_direction_is_facts_only(self):
        d = analyze(self.bot_snapshot(), cfg())["bots"][0]["direction"]
        self.assertEqual(d["purpose"], "Keeps the data importer healthy")
        self.assertEqual(d["in_progress"], [{"ref": "task 4", "title": "Port the exporter",
                                             "done_means": "exports match the golden files"}])
        self.assertEqual(d["recent_pr_items"], 5)
        self.assertEqual([(r["repo"], r["items"]) for r in d["repos"]], [("acme/api", 4), ("acme/docs", 1)])
        self.assertNotIn("score", json.dumps(d))

    def test_parse_pr(self):
        self.assertEqual(parse_pr("acme/api#12"), ("acme/api", 12))
        self.assertEqual(parse_pr("pr:acme/api#12"), ("acme/api", 12))
        self.assertEqual(parse_pr("https://github.com/acme/api/pull/12"), ("acme/api", 12))
        self.assertIsNone(parse_pr("https://example.test/page"))

    def test_redact_drops_free_text_from_the_model(self):
        s = self.bot_snapshot()
        s["automations"] = [AUTO]
        s["runs"] = [run("dispatch_failed", h, error="secret error text") for h in (1, 9, 17)]
        bot = analyze(s, cfg(), redact=True)["bots"][0]
        dumped = json.dumps({k: bot[k] for k in ("history", "direction", "spin")}, ensure_ascii=False)
        for secret in ("Ship the importer", "Try the old parser", "superseded by the importer",
                       "Keeps the data importer healthy", "exports match the golden files", "Port the exporter",
                       "acme", "Sweep", "secret error text", "task 1", "task 2"):
            self.assertNotIn(secret, dumped)
        self.assertEqual(bot["history"]["canceled"], 1)
        self.assertEqual(bot["spin"]["hits"][0]["rule"], "S2")

    def test_redacted_demo_model_has_no_free_text(self):
        from tests.test_redact import free_text
        demo = load_demo()
        model = analyze(demo, cfg(), redact=True)
        dumped = json.dumps([{k: b[k] for k in ("history", "direction", "spin")} for b in model["bots"]],
                            ensure_ascii=False)
        self.assertEqual([t for t in free_text(demo) if t in dumped], [])


# --- the page does not change -------------------------------------------------

class PageUnchangedTests(unittest.TestCase):
    def test_new_model_keys_do_not_change_the_page(self):
        demo = load_demo()
        for lang in ("en", "zh-TW"):
            for redact in (False, True):
                c = {**cfg(), "language": lang, "title": demo["title"]}
                model = analyze(demo, c, redact=redact)
                page = render_page(model, demo=True)
                for b in model["bots"]:
                    for k in ("history", "direction", "spin"):
                        b.pop(k)
                self.assertEqual(page, render_page(model, demo=True), (lang, redact))


if __name__ == "__main__":
    unittest.main()
