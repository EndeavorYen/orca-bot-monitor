import unittest

from botmonitor.analyze import SIGNALS, analyze, run_category
from botmonitor.source import load_demo
from tests.helpers import D, H, NOW, cfg, ev, item, schedule_link, snap, waiting, worker


def kinds(model, bot=0):
    return sorted(s["kind"] for s in model["bots"][bot]["signals"])


def levels(model):
    return {lvl: sorted(s["kind"] for s in model[lvl]) for lvl in ("act", "warn", "info")}


class LevelTests(unittest.TestCase):
    def test_three_levels(self):
        self.assertEqual({k for k, v in SIGNALS.items() if v == "act"}, {"needs_you", "decided_idle", "mutual_wait"})
        self.assertEqual({k for k, v in SIGNALS.items() if v == "info"}, {"watching", "paused", "run_in_flight"})

    def test_headline_counts(self):
        m = analyze(snap([item(1, "needs_you", 1, question={"text": "pick"}), item(2, "in_progress", 5),
                          item(3, "in_progress", 1, links=[worker("working", 1)])],
                         others={"Juno": [waiting(9, 1, "vendor")], "Nova": []}), cfg())
        tot = m["totals"]
        self.assertEqual((tot["act"], tot["warn"]), (1, 1))
        self.assertEqual((tot["working_bots"], tot["waiting_bots"], tot["idle_bots"]), (1, 1, 1))


class StuckSignalTests(unittest.TestCase):
    def test_spinning_needs_no_live_worker_and_quiet_time(self):
        self.assertEqual(kinds(analyze(snap([item(1, "in_progress", 2.5)]), cfg())), ["spinning"])
        self.assertEqual(kinds(analyze(snap([item(1, "in_progress", 1.5)]), cfg())), [])
        live = item(1, "in_progress", 2.5, links=[worker("working", 3)])
        self.assertEqual(kinds(analyze(snap([live]), cfg())), [])
        done = item(1, "in_progress", 2.5, links=[worker("completed", 4, 3)])
        self.assertEqual(kinds(analyze(snap([done]), cfg())), ["spinning"])

    def test_spinning_says_when_last_helper_vanished(self):
        lost = item(1, "in_progress", 3, links=[worker("missing", 4, 3.5)])
        sig = analyze(snap([lost]), cfg())["bots"][0]["signals"][0]
        self.assertTrue(sig["lost_worker"])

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
                          waiting(3, 73, "vendor"), waiting(4, 71, "vendor")]), cfg())
        self.assertEqual(kinds(m), ["long_wait", "stale_planned"])
        self.assertEqual(levels(m)["warn"], ["long_wait", "stale_planned"])

    def test_thresholds_come_from_config(self):
        s = snap([item(1, "in_progress", 1.5), item(2, "planned", 10)])
        self.assertEqual(kinds(analyze(s, cfg(spinning_hours=1, stale_planned_hours=8))), ["spinning", "stale_planned"])


class RunTests(unittest.TestCase):
    def test_run_categories(self):
        c = cfg()
        self.assertEqual(run_category("completed", c), "ok")
        self.assertEqual(run_category("skipped_precheck", c), "skipped")
        for status in ("dispatching", "running", "queued", "pending", "some_new_state"):
            self.assertEqual(run_category(status, c), "in_flight", status)
        for status in ("dispatch_failed", "error", "timed_out"):
            self.assertEqual(run_category(status, c), "failed", status)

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
        self.assertEqual((bot["runs24"], bot["ran24"], bot["skipped24"], bot["failed24"]), (4, 1, 1, 2))

    def test_dispatching_run_is_info_not_failure(self):
        autos = [{"id": "a1", "name": "Sweep", "bot": {"botId": "b1"}}]
        runs = [{"automationId": "a1", "scheduledFor": NOW - 0.2 * H, "status": "dispatching"}]
        m = analyze(snap([], runs, autos), cfg())
        self.assertEqual(levels(m), {"act": [], "warn": [], "info": ["run_in_flight"]})
        self.assertEqual(m["bots"][0]["failed24"], 0)


class FalseAlarmTests(unittest.TestCase):
    def test_waiting_with_enabled_schedule_is_info(self):
        m = analyze(snap([waiting(1, 100, "vendor", links=[schedule_link()])]), cfg())
        self.assertEqual(levels(m)["info"], ["watching"])
        self.assertEqual(levels(m)["warn"], [])
        # A disabled schedule does not count.
        m = analyze(snap([waiting(1, 100, "vendor", links=[schedule_link(active=False)])]), cfg())
        self.assertEqual(levels(m)["warn"], ["long_wait"])

    def test_waiting_described_as_monitoring_is_info(self):
        for text in ("Disk alert, checked every 30 minutes", "磁碟告警，每 30 分檢查", "長期監看用量"):
            m = analyze(snap([waiting(1, 100, text)]), cfg())
            self.assertEqual(levels(m)["info"], ["watching"], text)

    def test_planned_paused_by_owner_text_is_info(self):
        for text in ("Owner decided to pause this until spring.", "擁有者決定暫停，等 Round 3 結束後再評估。",
                     "依擁有者決定延後"):
            evs = {"u1": [ev("e1", "made", 100), ev("e2", "commented", 60, text=text)]}
            m = analyze(snap([item(1, "planned", 60)], events=evs), cfg())
            self.assertEqual(levels(m)["info"], ["paused"], text)
            self.assertEqual(levels(m)["warn"], [])

    def test_pause_word_needs_the_owner(self):
        evs = {"u1": [ev("e2", "commented", 60, text="paused the build while CI is down")]}
        m = analyze(snap([item(1, "planned", 60)], events=evs), cfg())
        self.assertEqual(levels(m)["warn"], ["stale_planned"])

    def test_planned_paused_by_owner_event_or_snooze(self):
        evs = {"u1": [ev("e2", "status", 60, actor="owner", to="planned", frm="in_progress")]}
        m = analyze(snap([item(1, "planned", 60)], events=evs), cfg())
        self.assertEqual(levels(m)["info"], ["paused"])
        m = analyze(snap([item(1, "planned", 60, snoozedUntil=NOW + D)]), cfg())
        self.assertEqual(levels(m)["info"], ["paused"])

    def test_pause_falls_back_to_description_without_events(self):
        m = analyze(snap([item(1, "planned", 60, description="Owner paused this on purpose.")]), cfg())
        self.assertEqual(levels(m)["info"], ["paused"])


class DecidedIdleTests(unittest.TestCase):
    def answered(self, answer_h):
        return [ev("e1", "made", answer_h + 10), ev("e2", "status", answer_h + 5, to="needs_you", frm="planned"),
                ev("e3", "commented", answer_h, actor="owner", text="Option B", answers="e2"),
                ev("e4", "status", answer_h, actor="owner", to="planned", frm="needs_you", cause="answer")]

    def test_owner_answer_then_no_progress(self):
        m = analyze(snap([item(1, "planned", 50)], events={"u1": self.answered(50)}), cfg())
        self.assertEqual(levels(m)["act"], ["decided_idle"])
        self.assertEqual(levels(m)["warn"], [])  # not also "planned, not started"
        sig = m["act"][0]
        self.assertEqual(sig["how"], "event")
        self.assertEqual(m["bots"][0]["pose"], "hand_raised")

    def test_under_threshold_or_with_progress_is_fine(self):
        m = analyze(snap([item(1, "planned", 40)], events={"u1": self.answered(40)}), cfg())
        self.assertEqual(levels(m)["act"], [])
        evs = self.answered(80) + [ev("e5", "commented", 10, text="started")]
        m = analyze(snap([item(1, "in_progress", 1)], events={"u1": evs}), cfg())
        self.assertEqual(levels(m)["act"], [])

    def test_orca_reminders_are_not_progress(self):
        evs = self.answered(80) + [ev("e5", "commented", 10, actor="orca", text="Waited 3 days")]
        m = analyze(snap([item(1, "planned", 10)], events={"u1": evs}), cfg())
        self.assertEqual(levels(m)["act"], ["decided_idle"])

    def test_live_helper_means_moving(self):
        m = analyze(snap([item(1, "in_progress", 50, links=[worker("working", 1)])],
                         events={"u1": self.answered(50)}), cfg())
        self.assertNotIn("decided_idle", kinds(m))

    def test_pointer_to_owner_event_on_another_item(self):
        it = item(1, "planned", 200, description="Owner item 963 e17171: go with the proposal.")
        refs = {"e17171": ev("e17171", "commented", 210, actor="owner", text="yes")}
        m = analyze(snap([it], events={"u1": [ev("e1", "made", 200)]}, ref_events=refs), cfg())
        self.assertEqual(levels(m)["act"], ["decided_idle"])
        self.assertEqual(m["act"][0]["how"], "ref")
        # The same pointer to a bot event is not a decision.
        refs = {"e17171": ev("e17171", "commented", 210, actor="bot", text="yes")}
        it["description"] = "See item 963 e17171."
        m = analyze(snap([it], events={"u1": [ev("e1", "made", 200)]}, ref_events=refs), cfg())
        self.assertEqual(levels(m)["act"], [])

    def test_text_fallback_owner_decided(self):
        for text in ("The owner approved option A.", "擁有者 12/10 拍板：照建議做。"):
            it = item(1, "planned", 100, description=text)
            m = analyze(snap([it]), cfg())
            self.assertEqual(levels(m)["act"], ["decided_idle"], text)
            self.assertEqual(m["act"][0]["how"], "text")

    def test_waiting_items_are_not_checked(self):
        evs = {"u1": self.answered(80)}
        m = analyze(snap([waiting(1, 10, "vendor")], events=evs), cfg())
        self.assertEqual(levels(m)["act"], [])


class BlockerTests(unittest.TestCase):
    def blocker(self, it, others=None):
        m = analyze(snap([it], others=others or {"Juno": [], "Orion": []}), cfg())
        row = m["bots"][0]["open_items"][0]
        return row["blocker"], row["blocker_bot"]

    def test_categories(self):
        self.assertEqual(self.blocker(item(1, "needs_you", 1)), ("you", ""))
        self.assertEqual(self.blocker(item(1, "in_progress", 1, links=[worker("working", 1)])), ("working", ""))
        self.assertEqual(self.blocker(item(1, "in_progress", 1)), ("idle", ""))
        self.assertEqual(self.blocker(item(1, "planned", 1)), ("idle", ""))
        self.assertEqual(self.blocker(waiting(1, 1, "waiting for Juno to finish")), ("bot", "Juno"))
        self.assertEqual(self.blocker(waiting(1, 1, "等 Orion 回覆")), ("bot", "Orion"))
        self.assertEqual(self.blocker(waiting(1, 1, "sent for review, waiting for approval")), ("human", ""))
        self.assertEqual(self.blocker(waiting(1, 1, "等審查者核准")), ("human", ""))
        self.assertEqual(self.blocker(waiting(1, 1, "waiting for CI and the deploy window")), ("external", ""))

    def test_person_named_after_wait_verb_beats_bot_mention(self):
        self.assertEqual(self.blocker(waiting(1, 1, "已回覆 Juno，等 DANA 確認")), ("human", ""))
        self.assertEqual(self.blocker(waiting(1, 1, "pinged Juno, waiting for @dana")), ("human", ""))

    def test_own_name_is_not_another_bot(self):
        self.assertEqual(self.blocker(waiting(1, 1, "Atlas will check the vendor later")), ("external", ""))

    def test_aliases_and_people_from_config(self):
        c = cfg()
        c["bot_aliases"] = {"Juno": ["JN"]}
        c["humans"] = ["Robin"]
        m = analyze(snap([waiting(1, 1, "waiting on JN"), waiting(2, 1, "Robin has it")], others={"Juno": []}), c)
        rows = {r["number"]: r["blocker"] for r in m["bots"][0]["open_items"]}
        self.assertEqual(rows, {1: "bot", 2: "human"})

    def test_paused_planned_counts_as_external(self):
        it = item(1, "planned", 60, description="Owner paused this.")
        self.assertEqual(self.blocker(it)[0], "external")

    def test_state_column_and_totals(self):
        m = analyze(snap([waiting(k, 1, "waiting for review") for k in range(1, 4)] + [item(9, "planned", 1)]), cfg())
        self.assertEqual(m["bots"][0]["blockers"]["human"], 3)
        self.assertEqual(m["blockers"]["human"], 3)
        self.assertEqual(m["blockers"]["idle"], 1)


class MutualWaitTests(unittest.TestCase):
    def test_a_waits_on_b_who_has_nothing(self):
        a = waiting(1, 30, "Handed web !42 to Juno for the edit; waiting for Juno.", title="Edit web !42")
        m = analyze(snap([a], others={"Juno": [item(7, "in_progress", 1, title="Other work")]}), cfg())
        self.assertEqual(levels(m)["act"], ["mutual_wait"])
        self.assertEqual(m["mutual"], [{"from": "Atlas", "to": "Juno",
                                        "items": [{"ref": "task 1", "title": "Edit web !42", "wait_days": 1.2}]}])

    def test_b_has_matching_code_or_number(self):
        a = waiting(1, 30, "Waiting for Juno to review web !42", title="Edit web !42")
        for b in (item(7, "in_progress", 1, title="Review web !42"),          # same code
                  item(7, "planned", 1, title="Follow-up", description="From Atlas item 1"),  # points at A
                  item(42, "planned", 1, title="unrelated")):                  # wrong: "!42" is not item 42
            m = analyze(snap([a], others={"Juno": [b]}), cfg())
            want = [] if b["number"] != 42 else ["mutual_wait"]
            self.assertEqual(levels(m)["act"], want, b["title"])
        a2 = waiting(1, 30, "Waiting for Juno (item 7)")
        m = analyze(snap([a2], others={"Juno": [item(7, "planned", 1)]}), cfg())
        self.assertEqual(levels(m)["act"], [])

    def test_code_needs_digit_boundary(self):
        a = waiting(1, 30, "Waiting for Juno to review !5")
        m = analyze(snap([a], others={"Juno": [item(7, "planned", 1, title="Review !51")]}), cfg())
        self.assertEqual(levels(m)["act"], ["mutual_wait"])

    def test_not_before_threshold_or_with_schedule(self):
        a = waiting(1, 10, "Waiting for Juno")
        self.assertEqual(levels(analyze(snap([a], others={"Juno": []}), cfg()))["act"], [])
        a = waiting(1, 30, "Waiting for Juno", links=[schedule_link()])
        self.assertEqual(levels(analyze(snap([a], others={"Juno": []}), cfg()))["act"], [])


class WaitAndTrendTests(unittest.TestCase):
    def test_wait_buckets_and_longest(self):
        its = [waiting(k, 1, "vendor", since_h=h) for k, h in enumerate([2, 20, 30, 50, 80, 100, 200], start=1)]
        m = analyze(snap(its), cfg())
        self.assertEqual(m["wait_buckets"], {"lt1": 2, "d1_3": 2, "gt3": 3})
        self.assertEqual([o["number"] for o in m["longest_waits"]], [7, 6, 5, 4, 3])

    def test_trend_and_weeks(self):
        its = [item(1, "done", 1, createdAt=NOW - 2 * H, closedAt=NOW - 1 * H),
               item(2, "done", 1, createdAt=NOW - 3 * D, closedAt=NOW - 2 * D),
               item(3, "done", 1, createdAt=NOW - 9 * D, closedAt=NOW - 8 * D),
               item(4, "cancelled", 1, createdAt=NOW - 3 * D, closedAt=NOW - 2 * D),
               item(5, "planned", 1, createdAt=NOW - 1 * D)]
        m = analyze(snap(its), cfg())
        tr = m["trend"]
        self.assertEqual(len(tr["days"]), 14)
        self.assertEqual(sum(tr["created"]), 5)
        self.assertEqual(sum(tr["done"]), 3)  # cancelled is not done
        self.assertEqual(tr["open"][-1], 1)
        bot = m["bots"][0]
        self.assertEqual((bot["done7"], bot["done_prev7"]), (2, 1))
        self.assertEqual([d["ref"] for d in bot["done_today"]], ["task 1"])


class PoseTests(unittest.TestCase):
    def test_needs_you_raises_hand_idle_goes_to_lounge(self):
        m = analyze(snap([item(1, "needs_you", 200, question={"text": "pick one"})]), cfg())
        bot = m["bots"][0]
        self.assertEqual([s["kind"] for s in bot["signals"]], ["needs_you"])
        self.assertEqual((bot["pose"], bot["level"]), ("hand_raised", "act"))
        idle = analyze(snap([item(1, "done", 30, closedAt=NOW - 30 * H)]), cfg())["bots"][0]
        self.assertEqual((idle["signals"], idle["open"], idle["pose"], idle["mode"]), ([], 0, "away", "idle"))

    def test_waiting_only_waits_for_a_reply(self):
        bot = analyze(snap([waiting(1, 3, "vendor")]), cfg())["bots"][0]
        self.assertEqual((bot["pose"], bot["level"], bot["mode"]), ("waiting", "ok", "waiting"))

    def test_yellow_signal_does_not_raise_hand(self):
        bot = analyze(snap([item(1, "in_progress", 5)]), cfg())["bots"][0]
        self.assertEqual((bot["pose"], bot["level"]), ("sleeping", "warn"))

    def test_desk_shows_the_task_that_needs_the_owner(self):
        bot = analyze(snap([item(1, "in_progress", 1, links=[worker("working", 1)]),
                            item(2, "needs_you", 3, question={"text": "?"})]), cfg())["bots"][0]
        self.assertEqual(bot["current"]["ref"], "task 2")


class DemoFixtureTests(unittest.TestCase):
    def test_every_case_appears(self):
        m = analyze(load_demo(), cfg())
        by = {b["name"]: b for b in m["bots"]}
        self.assertEqual(levels(m)["act"], ["decided_idle", "mutual_wait", "needs_you"])
        self.assertEqual(levels(m)["warn"], ["failed_run", "long_wait", "spinning", "stale_planned", "stalled_worker"])
        self.assertEqual(levels(m)["info"], ["paused", "run_in_flight", "watching"])
        self.assertEqual(m["mutual"][0]["from"], "Lyra")
        self.assertEqual(m["mutual"][0]["to"], "Nova")
        for k in ("you", "human", "bot", "external", "idle", "working"):
            self.assertGreater(m["blockers"][k], 0, k)
        poses = {n: b["pose"] for n, b in by.items()}
        self.assertEqual(poses, {"Atlas": "typing", "Juno": "sleeping", "Orion": "stuck", "Vega": "hand_raised",
                                 "Lyra": "hand_raised", "Nova": "away", "Rigel": "hand_raised", "Mira": "thinking"})
        self.assertTrue(any(b["done_today"] for b in m["bots"]))
        self.assertGreater(sum(b["done_prev7"] for b in m["bots"]), 0)


if __name__ == "__main__":
    unittest.main()
