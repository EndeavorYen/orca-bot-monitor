import unittest

from botmonitor.analyze import analyze
from botmonitor.source import load_demo
from tests.helpers import H, NOW, cfg, item, snap, worker


def kinds(model, bot=0):
    return sorted(s["kind"] for s in model["bots"][bot]["signals"])


class SignalTests(unittest.TestCase):
    def test_spinning_needs_no_live_worker_and_quiet_time(self):
        self.assertEqual(kinds(analyze(snap([item(1, "in_progress", 2.5)]), cfg())), ["spinning"])
        self.assertEqual(kinds(analyze(snap([item(1, "in_progress", 1.5)]), cfg())), [])
        live = item(1, "in_progress", 2.5, links=[worker("working", 3)])
        self.assertEqual(kinds(analyze(snap([live]), cfg())), [])
        # A finished worker is not a live one.
        done = item(1, "in_progress", 2.5, links=[worker("completed", 4, 3)])
        self.assertEqual(kinds(analyze(snap([done]), cfg())), ["spinning"])

    def test_stalled_worker(self):
        for state in ("working", "ready", "running"):
            m = analyze(snap([item(1, "in_progress", 7, links=[worker(state, 8)])]), cfg())
            self.assertEqual(kinds(m), ["stalled_worker"], state)
            self.assertEqual(m["bots"][0]["workers"], 1)
            self.assertEqual(m["bots"][0]["pose"], "stuck")
        m = analyze(snap([item(1, "in_progress", 5, links=[worker("working", 8)])]), cfg())
        self.assertEqual(kinds(m), [])
        self.assertEqual(m["bots"][0]["pose"], "typing")

    def test_stale_planned_and_long_wait(self):
        m = analyze(snap([item(1, "planned", 49), item(2, "planned", 47),
                          item(3, "waiting", 73, wait={"text": "vendor", "at": NOW - 73 * H}),
                          item(4, "waiting", 71)]), cfg())
        self.assertEqual(kinds(m), ["long_wait", "stale_planned"])

    def test_thresholds_come_from_config(self):
        s = snap([item(1, "in_progress", 1.5), item(2, "planned", 10)])
        self.assertEqual(kinds(analyze(s, cfg(spinning_hours=1, stale_planned_hours=8))), ["spinning", "stale_planned"])

    def test_failed_runs_grouped_per_schedule_within_window(self):
        autos = [{"id": "a1", "name": "Sweep", "bot": {"botId": "b1"}},
                 {"id": "a2", "name": "Other", "bot": {"botId": "someone-else"}}]
        runs = [
            {"automationId": "a1", "scheduledFor": NOW - 1 * H, "status": "dispatch_failed", "error": "boom"},
            {"automationId": "a1", "scheduledFor": NOW - 2 * H, "status": "dispatch_failed", "error": "boom"},
            {"automationId": "a1", "scheduledFor": NOW - 30 * H, "status": "dispatch_failed"},
            {"automationId": "a1", "scheduledFor": NOW - 3 * H, "status": "skipped_precheck"},
            {"automationId": "a1", "scheduledFor": NOW - 4 * H, "status": "completed"},
            {"automationId": "a2", "scheduledFor": NOW - 1 * H, "status": "dispatch_failed"},
        ]
        bot = analyze(snap([], runs, autos), cfg())["bots"][0]
        self.assertEqual([s["kind"] for s in bot["signals"]], ["failed_run"])
        self.assertEqual(bot["signals"][0]["count"], 2)
        self.assertEqual((bot["runs24"], bot["ran24"], bot["failed24"]), (4, 1, 2))

    def test_needs_you_and_idle_are_not_signals(self):
        m = analyze(snap([item(1, "needs_you", 200, question={"text": "pick one"})]), cfg())
        bot = m["bots"][0]
        self.assertEqual(bot["signals"], [])
        self.assertEqual(len(bot["needs_you"]), 1)
        self.assertEqual(bot["pose"], "hand_raised")
        idle = analyze(snap([item(1, "done", 30, closedAt=NOW - 30 * H)]), cfg())["bots"][0]
        self.assertEqual((idle["signals"], idle["open"], idle["pose"]), ([], 0, "away"))
        self.assertEqual((idle["done24"], idle["done7"]), (0, 1))

    def test_waiting_only_is_coffee(self):
        self.assertEqual(analyze(snap([item(1, "waiting", 3)]), cfg())["bots"][0]["pose"], "coffee")

    def test_demo_fixture(self):
        m = analyze(load_demo(), cfg())
        by = {b["name"]: b for b in m["bots"]}
        self.assertEqual(sorted(s["kind"] for s in by["Juno"]["signals"]), ["spinning"])
        self.assertEqual(sorted(s["kind"] for s in by["Orion"]["signals"]), ["failed_run", "stalled_worker"])
        self.assertEqual(sorted(s["kind"] for s in by["Lyra"]["signals"]), ["long_wait"])
        self.assertEqual(sorted(s["kind"] for s in by["Rigel"]["signals"]), ["stale_planned"])
        self.assertEqual(by["Atlas"]["signals"], [])
        self.assertEqual(by["Atlas"]["workers"], 2)
        self.assertEqual(len(by["Vega"]["needs_you"]), 1)
        poses = {n: b["pose"] for n, b in by.items()}
        self.assertEqual(poses, {"Atlas": "typing", "Juno": "sleeping", "Orion": "stuck", "Vega": "hand_raised",
                                 "Lyra": "coffee", "Nova": "away", "Rigel": "thinking", "Mira": "away"})


if __name__ == "__main__":
    unittest.main()
