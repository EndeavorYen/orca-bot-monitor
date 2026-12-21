"""The four inputs that make the spend labels evaluable on real data (M-2b): spin windows from the
view model, events for closed items, the 30-day closed horizon, and link times from ``linked`` events.

Each is tested present and missing. The fake CLI answers in the shape `bot item list` / `bot item
show` print; everything is made up and nothing reads a real home folder, log or CLI.
"""
import json
import os
import tempfile
import unittest
from unittest import mock

from botmonitor import rules, source, spend, usage
from botmonitor.analyze import analyze
from tests.helpers import D, H, NOW
from tests.test_spend import (WT_A, Commits, SpendCase, busy_scenario, checked, conf, dlink, evt, labels, mksnap,
                              pr_link, rec, sitem, window)

SPLIT = ("canceled_by_bot", "direction_changed")


def raw(at_h, kind="status", actor="bot", eid="e1", **data):
    """One event as `bot item show` prints it."""
    return {"id": eid, "kind": kind, "at": NOW - int(at_h * H), "actor": {"kind": actor}, "data": data}


class FakeCli:
    """`bot list` / `bot item list` (paged, newest change first) / `bot item show` / automations."""

    def __init__(self, items, events=None, runs=(), automations=(), page=100, fail_show=()):
        self.items, self.events, self.runs, self.automations = items, events or {}, list(runs), list(automations)
        self.page, self.fail_show, self.calls = page, set(fail_show), []

    def __call__(self, *args):
        self.calls.append(args)
        if args[:2] == ("bot", "list"):
            return {"bots": [{"id": "b1", "name": "Atlas"}]}
        if args[:3] == ("bot", "item", "list"):
            rows = sorted((i for i in self.items if "--all" in args or i["status"] not in ("done", "canceled")),
                          key=lambda i: -i["lastActivityAt"])
            at = int(args[args.index("--cursor") + 1]) if "--cursor" in args else 0
            end = at + self.page
            return {"items": rows[at:end], "nextCursor": str(end) if end < len(rows) else None}
        if args[:3] == ("bot", "item", "show"):
            number = int(args[3])
            if number in self.fail_show:
                raise source.OrcaError("could not read")
            return {"events": self.events.get(number, [])}
        if args[:2] == ("automations", "list"):
            return {"automations": self.automations}
        if args[:2] == ("automations", "runs"):
            return {"runs": self.runs}
        raise AssertionError(f"unexpected call {args}")

    def shown(self):
        return sorted(int(a[3]) for a in self.calls if a[:3] == ("bot", "item", "show"))

    def pages(self):
        return sum(1 for a in self.calls if a[:3] == ("bot", "item", "list") and "--all" in a)


def collect(cli, config=None, cache=None):
    c = config or conf()
    c["event_cache"] = cache
    with mock.patch.object(source, "_runner", return_value=cli):
        return source.collect(c, now=NOW, log=lambda msg: None)


def closed(uid, status, closed_days, links=(), **extra):
    return sitem(uid, status, 24 * closed_days + 50, 24 * closed_days, links=links, lastEventId=f"e-{uid}", **extra)


# ---------------------------------------------------------------- spin windows

def s3_item(uid="i1"):
    return sitem(uid, "in_progress", 100, links=[dlink(f"ctx_{k}", h, h - 0.5) for k, h in enumerate((40, 30, 20, 10))])


class SpinWindowTests(SpendCase):
    def spend_with_spin(self, snap, records, **kw):
        view = analyze(snap, conf())
        return self.build(snap, records, spin=spend.spin_windows(view, snap), **kw), view

    def test_s3_marks_the_items_spend_from_the_first_attempt(self):
        snap = mksnap([s3_item()], events={"i1": [evt(100, "made")]})
        m, _ = self.spend_with_spin(snap, [rec(45, "b1", "i1", 100), rec(39, "b1", "i1", 700), rec(2, "b1", "i1", 50)])
        b = m["periods"]["7d"]["buckets"]
        self.assertEqual(m["spin_source"], "provided")
        self.assertEqual(m["labels_status"]["spinning"], "evaluated")
        self.assertEqual((b["spinning"]["status"], b["spinning"]["total_tokens"]), ("evaluated", 750))
        self.assertEqual(sum(x["total_tokens"] for x in b.values()), 850)

    def test_s1_and_s2_are_bot_wide_windows(self):
        auto = {"id": "a1", "name": "Sweep", "enabled": True, "bot": {"botId": "b1"}}
        ok = [{"automationId": "a1", "status": "completed", "scheduledFor": NOW - h * H} for h in (3, 2, 1)]
        idle = sitem("i1", "in_progress", 100, lastActivityAt=NOW - 60 * H)
        snap = mksnap([idle], events={"i1": []}, runs=ok, automations=[auto])
        self.assertEqual(spend.spin_windows(analyze(snap, conf()), snap),
                         [{"bot": "b1", "item": None, "start": NOW - 24 * H, "end": None}])
        failed = [{"automationId": "a1", "status": "failed", "scheduledFor": NOW - h * H} for h in (30, 20, 10)]
        snap = mksnap([idle], events={"i1": []}, runs=failed, automations=[auto])
        self.assertEqual(spend.spin_windows(analyze(snap, conf()), snap),
                         [{"bot": "b1", "item": None, "start": NOW - 30 * H, "end": NOW - 10 * H}])

    def test_s3_is_left_out_when_the_items_events_could_not_be_read(self):
        # A status change may have restarted the count: the money is not called spinning.
        snap = mksnap([s3_item()], events={})
        view = analyze(snap, conf())
        self.assertEqual([h["rule"] for h in view["bots"][0]["spin"]["hits"]], ["S3"])
        self.assertEqual(spend.spin_windows(view, snap), [])

    def test_no_spin_model_is_not_evaluated_never_no_spinning(self):
        snap = mksnap([s3_item()], events={"i1": []})
        for view in (None, {}, {"bots": [{"id": "b1"}]}):
            self.assertIsNone(spend.spin_windows(view, snap), view)
        m = self.build(snap, [rec(2, "b1", "i1", 50)], spin=spend.spin_windows(None, snap))
        self.assertEqual(m["labels_status"]["spinning"], "not_evaluated:spin_source_unavailable")
        self.assertEqual(m["periods"]["7d"]["buckets"]["spinning"]["status"], "not_evaluated")

    def test_the_monitor_hands_the_view_models_spin_to_spend(self):
        import monitor
        snap = mksnap([s3_item()], events={"i1": []})
        got = {}
        args = mock.Mock(demo=False, redact=False, lang=None, refresh=None, dump_snapshot=None)
        with mock.patch.object(monitor, "load_inputs", return_value=(conf(), snap)), \
                mock.patch.object(usage, "build_safe", return_value={"status": "off"}), \
                mock.patch.object(spend, "build_safe", side_effect=lambda *a, **kw: got.update(kw)):
            monitor.build_model(args)
        self.assertEqual(got["spin"], [{"bot": "b1", "item": "i1", "start": NOW - 40 * H, "end": None}])


# ---------------------------------------------------------------- events for closed items

class ClosedEventTests(SpendCase):
    def items(self):
        return [closed("i1", "canceled", 2), closed("i2", "canceled", 20), closed("i3", "done", 2),
                closed("i4", "done", 20),
                closed("i5", "done", 2, links=[pr_link("o/r#5")]),                       # L2: nobody needs its closer
                closed("i6", "done", 2, links=[{"kind": "url", "ref": "https://example.invalid/x"}]),
                closed("i7", "done", 2, links=[dlink("ctx_7", 60, 59, pr={"ref": "o/r#7"})]),
                closed("i8", "canceled", 40),                                            # outside 30 days
                closed("i9", "done", 2, links=[{"kind": "file", "ref": "out.txt"}])]

    def events(self):
        return {1: [raw(48, **{"from": "planned", "to": "canceled"})],
                2: [raw(480, actor="owner", **{"from": "planned", "to": "canceled"})],
                3: [raw(48, **{"from": "in_progress", "to": "done"})],
                4: [raw(480, **{"from": "in_progress", "to": "done"})]}

    def test_only_canceled_and_done_without_a_link_are_asked(self):
        cli = FakeCli(self.items(), self.events())
        snap = collect(cli)
        self.assertEqual(cli.shown(), [1, 2, 3, 4])
        self.assertEqual(sorted(snap["events"]), ["i1", "i2", "i3", "i4"])

    def test_with_them_the_canceled_split_and_done_without_evidence_are_evaluated(self):
        cli = FakeCli(self.items(), self.events())
        snap = collect(cli)
        recs = [rec(50, "b1", "i1", 500), rec(24 * 20, "b1", "i2", 300), rec(50, "b1", "i3", 100, "ctx_3")]
        m = self.build(snap, recs, windows={}, commits=Commits())
        self.assertEqual(m["labels_status"]["canceled_split"], "evaluated")
        self.assertEqual(m["labels_status"]["done_without_evidence"], "evaluated")
        month = m["periods"]["30d"]["buckets"]
        self.assertEqual((month["canceled_by_bot"]["total_tokens"], month["direction_changed"]["total_tokens"]), (500, 300))
        self.assertEqual(month["canceled_unknown"]["total_tokens"], 0)
        for key, p in m["periods"].items():
            self.assertEqual(sum(b["total_tokens"] for b in p["buckets"].values()), p["attributed"]["total_tokens"], key)
            self.assertAlmostEqual(sum(b["cost"] for b in p["buckets"].values()), p["attributed"]["cost"], places=5)

    def test_without_them_both_fall_back(self):
        cli = FakeCli(self.items(), self.events(), fail_show=(1, 2, 3, 4))
        snap = collect(cli)
        self.assertEqual(snap["events"], {})
        m = self.build(snap, [rec(50, "b1", "i1", 500)], commits=Commits())
        self.assertEqual(m["labels_status"]["canceled_split"], "not_evaluated:closer_events_unavailable")
        self.assertEqual(m["labels_status"]["done_without_evidence"], "not_evaluated:closer_events_unavailable")
        for name in SPLIT:
            self.assertEqual(m["periods"]["7d"]["buckets"][name]["status"], "not_evaluated")

    def test_nothing_that_needs_a_closer_is_not_a_missing_source(self):
        m = self.build(mksnap([closed("i5", "done", 2, links=[pr_link("o/r#5")])]), [], commits=Commits())
        self.assertEqual(m["labels_status"]["done_without_evidence"], "evaluated")

    def test_the_cache_keeps_unchanged_items_and_drops_entries_from_before_this_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "events.json")
            first = FakeCli(self.items(), self.events())
            collect(first, cache=path)
            again = FakeCli(self.items(), self.events())
            snap = collect(again, cache=path)
            self.assertEqual(again.shown(), [])
            self.assertEqual(sorted(snap["events"]), ["i1", "i2", "i3", "i4"])
            with open(path, encoding="utf-8") as fh:
                cache = json.load(fh)
            for entry in cache.values():
                del entry["v"]          # as written before compact events kept links
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(cache, fh)
            old = FakeCli(self.items(), self.events())
            collect(old, cache=path)
            self.assertEqual(old.shown(), [1, 2, 3, 4])


# ---------------------------------------------------------------- the 30-day closed horizon

class HorizonTests(SpendCase):
    def items(self):
        return [sitem("i1", "in_progress", 500), closed("i2", "done", 3), closed("i3", "done", 10),
                closed("i4", "done", 17, links=[dlink("ctx_4", 24 * 18, 24 * 17)]), closed("i5", "done", 25),
                closed("i6", "done", 35), closed("i7", "done", 45), closed("i8", "done", 55)]

    def test_the_page_reads_what_it_read_before_and_the_rest_is_kept_apart(self):
        for page in (1, 2, 100):
            before = FakeCli(self.items(), page=page)
            shown = source._items_for(before, "Atlas", NOW)
            older = []
            after = FakeCli(self.items(), page=page)
            self.assertEqual(source._items_for(after, "Atlas", NOW, older=older), shown, page)
            self.assertEqual({i["uid"] for i in shown} & {i["uid"] for i in older}, set())
            got = {i["uid"] for i in shown} | {i["uid"] for i in older}
            self.assertTrue(got >= {"i1", "i2", "i3", "i4", "i5"}, (page, got))
        # One row per page: the page stops at the first item past 15 days, spend at the first past 30.
        older = []
        cli = FakeCli(self.items(), page=1)
        shown = source._items_for(cli, "Atlas", NOW, older=older)
        self.assertEqual([i["uid"] for i in older], ["i5", "i6"])
        self.assertNotIn("i5", [i["uid"] for i in shown])
        self.assertEqual(cli.pages(), 6)

    def test_the_spend_checks_see_30_days_and_the_view_does_not_change(self):
        snap = collect(FakeCli(self.items(), page=1))
        self.assertEqual(snap["closed_item_days"], 30)
        self.assertNotIn("i5", [i["uid"] for i in snap["items"]["b1"]])
        without = {k: v for k, v in snap.items() if k not in ("older_items", "closed_item_days")}
        self.assertEqual(analyze(snap, conf()), analyze(without, conf()))
        m = spend.build(snap, conf(), [], now=NOW)
        self.assertIn("i5", [i["uid"] for i in m["periods"]["30d"]["items"]])
        self.assertTrue(m["redundancy"]["delivery_history_complete"])
        self.assertNotIn("delivery_history_incomplete", m["labels_status"]["no_work"])
        self.assertIn("ctx_4", usage.public_dispatches(snap)[0])
        # Without the longer horizon the 30-day checks fall back.
        m = spend.build(without, conf(), [], now=NOW)
        self.assertFalse(m["redundancy"]["delivery_history_complete"])
        self.assertEqual(m["labels_status"]["no_work"], "not_evaluated:delivery_history_incomplete")
        self.assertEqual(m["labels_status"]["cost_no_delivery"], "not_evaluated:delivery_history_incomplete")


# ---------------------------------------------------------------- link times

PR = {"kind": "pr", "ref": "o/r#9", "pr": {"ref": "o/r#9", "state": "open"}}
URL = {"kind": "url", "ref": "https://example.invalid/x"}


class LinkTimeTests(SpendCase):
    def test_compact_event_keeps_the_evidence_links(self):
        ev = rules.compact_event(raw(1, "linked", links=["pr:o/r#9", "url:https://example.invalid/x", "file:a.txt",
                                                         "dispatch:ctx_1", "automation:a1", 7]))
        self.assertEqual(ev["links"], ["pr:o/r#9", "url:https://example.invalid/x", "file:a.txt"])
        for data in ({}, {"links": None}, {"links": "pr:o/r#9"}, {"links": ["dispatch:ctx_1"]}):
            self.assertNotIn("links", rules.compact_event(raw(1, "linked", **data)))

    def scenario(self, link, linked_h=None):
        snap, recs, wins = busy_scenario()
        snap["items"]["b1"][0]["links"].append(link)
        if linked_h is not None:
            added = rules.compact_event(raw(linked_h, "linked", links=[f"{link['kind']}:{link['ref']}"]))
            snap["events"]["i1"].append(added)
        m = self.build(snap, recs, windows=wins, commits=Commits())
        return m, m["periods"]["7d"]

    def test_a_link_added_before_the_workers_lets_busy_be_judged(self):
        for link in (PR, URL):
            m, week = self.scenario(link, linked_h=24 * 9)
            self.assertEqual(m["labels_status"]["busy_no_progress"], "evaluated")
            [lab] = labels(m, "7d", "busy_no_progress")
            self.assertEqual(lab["evidence"]["d"], {"met": True, "new_links": 0})
            self.assertEqual(week["buckets"]["in_progress_no_progress"]["total_tokens"], 60000 + 1000)

    def test_a_link_added_after_the_first_worker_is_progress(self):
        m, week = self.scenario(PR, linked_h=5)
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        self.assertEqual(week["buckets"]["in_progress_with_progress"]["total_tokens"], 60000)

    def test_a_link_no_event_added_stays_unknown(self):
        m, week = self.scenario(PR)
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        self.assertEqual(week["buckets"]["progress_unknown"]["total_tokens"], 60000)

    def test_without_events_busy_falls_back(self):
        snap, recs, wins = busy_scenario()
        snap["events"] = {}
        m = self.build(snap, recs, windows=wins, commits=Commits())
        self.assertEqual(m["labels_status"]["busy_no_progress"], "not_evaluated:events_unavailable")
        self.assertEqual({c["reason"] for c in checked(m, "7d", "busy_no_progress")}, {"events_unavailable"})


if __name__ == "__main__":
    unittest.main()
