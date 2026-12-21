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


def collect(cli, config=None, cache=None, spend_on=True):
    c = config or conf()
    c["event_cache"] = cache
    with mock.patch.object(source, "_runner", return_value=cli):
        return source.collect(c, now=NOW, log=lambda msg: None, spend=spend_on)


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

    AUTO = {"id": "a1", "name": "Sweep", "enabled": True, "bot": {"botId": "b1"}}

    def others(self):
        """Spend that says something other than "no progress", plus one item (i1) that does not."""
        watched = sitem("w1", "waiting", 100, lastActivityAt=NOW - 60 * H,
                        links=[{"kind": "automation", "ref": "a1", "active": True}])
        items = [sitem("i1", "in_progress", 100, lastActivityAt=NOW - 60 * H),
                 sitem("i2", "in_progress", 100, lastActivityAt=NOW - 30 * H),      # moved, before the S1 window
                 watched, sitem("n1", "needs_you", 100, lastActivityAt=NOW - 60 * H),
                 closed("c1", "canceled", 3), closed("d1", "done", 3)]
        events = {"i1": [evt(100, "made")], "i2": [evt(30)], "w1": [evt(100, "made")],
                  "c1": [evt(72, to="canceled", actor="owner")]}
        spent = {"i1": 100, "i2": 13000, "w1": 7000, "n1": 20000, "c1": 5000, "d1": 300}
        return items, events, [rec(5, "b1", uid, n) for uid, n in spent.items()]

    def buckets(self, snap, records):
        m, view = self.spend_with_spin(snap, records)
        got = {n: b["total_tokens"] for n, b in m["periods"]["7d"]["buckets"].items() if b["total_tokens"]}
        return got, [h["rule"] for h in view["bots"][0]["spin"]["hits"]], view

    def test_an_s1_window_takes_only_what_is_already_no_progress(self):
        items, events, recs = self.others()
        items = [i for i in items if i["uid"] != "n1"]                # a needs_you item keeps S1 quiet
        recs = [r for r in recs if r["item"] != "n1"]
        other = {"id": "a2", "name": "Tick", "enabled": True, "bot": {"botId": "b1"}}
        ok = [{"automationId": "a2", "status": "completed", "scheduledFor": NOW - h * H} for h in (3, 2, 1)]
        snap = mksnap(items, events=events, runs=ok, automations=[self.AUTO, other])
        got, hits, view = self.buckets(snap, recs)
        self.assertEqual(hits, ["S1"])
        self.assertEqual(spend.spin_windows(view, snap),
                         [{"bot": "b1", "item": None, "start": NOW - 24 * H, "end": None, "no_progress_only": True}])
        self.assertEqual(got, {"spinning": 100, "in_progress_with_progress": 13000, "direction_changed": 5000,
                               "done_without_evidence": 300, "in_progress_no_progress": 7000})   # the watched wait

    def test_a_needs_you_item_stays_out_under_a_bot_wide_window(self):
        items, events, recs = self.others()
        wide = [{"bot": "b1", "item": None, "start": NOW - 24 * H, "end": None, "no_progress_only": True}]
        b = self.build(mksnap(items, events=events), recs, spin=wide)["periods"]["7d"]["buckets"]
        self.assertEqual((b["waiting_on_you"]["total_tokens"], b["spinning"]["total_tokens"]), (20000, 100))

    def test_s2_is_not_used_to_slice_spend(self):
        items, events, recs = self.others()
        failed = [{"automationId": "a1", "status": "failed", "scheduledFor": NOW - h * H} for h in (140, 72, 1)]
        snap = mksnap(items, events=events, runs=failed, automations=[self.AUTO])
        got, hits, view = self.buckets(snap, recs)
        self.assertEqual(hits, ["S2"])
        self.assertEqual(spend.spin_windows(view, snap), [])
        self.assertNotIn("spinning", got)
        self.assertEqual((got["waiting_on_you"], got["direction_changed"], got["in_progress_with_progress"]),
                         (20000, 5000, 13000))

    def test_what_the_windows_leave_out_makes_the_status_partial(self):
        snap = mksnap([s3_item()], events={})
        self.assertEqual(spend.spin_gaps(analyze(snap, conf()), snap), ["s3_events_unavailable"])
        watch = sitem("w1", "waiting", 100, links=[{"kind": "automation", "ref": "gone", "active": True}])
        snap = mksnap([watch], events={})
        self.assertEqual(spend.spin_gaps(analyze(snap, conf()), snap), ["s1_watch_unmatched"])
        m = self.build(snap, [rec(5, "b1", "w1", 10)], spin=[], spin_gaps=["s1_watch_unmatched"])
        row = m["periods"]["7d"]["buckets"]["spinning"]
        self.assertEqual((row["status"], row["reason"], row["coverage"]),
                         ("partial", "s1_watch_unmatched", "current_hits_only"))
        self.assertEqual(m["labels_status"]["spinning"], "partial:s1_watch_unmatched")
        self.assertIn("spinning", m["periods"]["7d"]["waste"]["candidate_buckets"])
        full = self.build(snap, [], spin=[])
        self.assertEqual(full["labels_status"]["spinning"], "evaluated")
        self.assertEqual(full["periods"]["7d"]["buckets"]["spinning"]["coverage"], "current_hits_only")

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


# ---------------------------------------------------------------- what a build pays

class CostOfABuildTests(SpendCase):
    def items(self):
        return [sitem("i1", "in_progress", 100, lastEventId="e-i1"), sitem("i9", "waiting", 100),
                closed("i2", "canceled", 2), closed("i3", "done", 4), closed("i4", "canceled", 6),
                closed("i5", "done", 8), closed("i6", "done", 20)]

    def test_a_cold_json_build_reads_only_what_the_page_reads(self):
        import monitor
        cli = FakeCli(self.items(), page=2)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"event_cache": os.path.join(tmp, "events.json"), "usage": {"enabled": False}}, fh)
            out = mock.Mock(buffer=mock.Mock())
            with mock.patch.object(source, "_runner", return_value=cli), mock.patch("sys.stdout", out), \
                    mock.patch.object(source.time, "time", return_value=NOW / 1000):
                self.assertEqual(monitor.main(["--json", "--config", path]), 0)
        # The calls main makes: one open list, the closed list up to 15 days, the open item's events.
        closed_list = ["bot", "item", "list", "--bot", "Atlas", "--all", "--limit", "100"]
        open_list = ["bot", "item", "list", "--bot", "Atlas", "--limit", "100"]
        got = [list(a) for a in cli.calls if a[:2] != ("automations", "runs")]
        self.assertEqual(got, [["bot", "list"], open_list, closed_list, closed_list + ["--cursor", "2"],
                               closed_list + ["--cursor", "4"], closed_list + ["--cursor", "6"],
                               ["bot", "item", "show", "1"], ["automations", "list"]])
        self.assertEqual(len(cli.calls), len(got) + 1)

    def test_spend_off_gives_the_snapshot_main_gave(self):
        cli = FakeCli(self.items())
        snap = collect(cli, spend_on=False)
        self.assertEqual(cli.shown(), [1])
        for key in ("older_items", "closed_item_days", "closer_events_unread"):
            self.assertNotIn(key, snap)

    def test_the_cap_reads_the_newest_first_and_reports_the_rest_as_pending(self):
        c = conf()
        c["closed_events_per_build"] = 2
        done = {n: [raw(48, **{"from": "planned", "to": "canceled" if n in (2, 4) else "done"})] for n in range(2, 7)}
        recs = [rec(50, "b1", "i2", 500), rec(50, "b1", "i4", 300)]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "events.json")
            seen = []
            for build in range(3):
                cli = FakeCli(self.items(), done)
                snap = collect(cli, config=c, cache=path)
                seen.append([n for n in cli.shown() if n != 1])
                m = self.build(snap, recs, commits=Commits())
                status = (m["labels_status"]["canceled_split"], m["labels_status"]["done_without_evidence"])
                if build == 0:
                    self.assertEqual(snap["closer_events_unread"], {"deferred": ["i4", "i5", "i6"], "failed": []})
                    self.assertNotIn("i4", snap["events"])      # not read yet: no key, never an empty list
                    self.assertEqual(status, ("not_evaluated:closer_events_pending",) * 2)
                    self.assertEqual(m["closer_events_pending"], 3)
                    row = m["periods"]["7d"]["buckets"]["canceled_by_bot"]
                    self.assertEqual((row["status"], row["reason"], row["pending_items"]),
                                     ("not_evaluated", "closer_events_pending", 1))
            self.assertEqual(seen, [[2, 3], [4, 5], [6]])
            self.assertEqual(status, ("evaluated", "evaluated"))
            self.assertEqual(m["closer_events_pending"], 0)
            # A page build in between asks for none of them and drops none of them.
            collect(FakeCli(self.items()), config=c, cache=path, spend_on=False)
            again = FakeCli(self.items(), done)
            collect(again, config=c, cache=path)
            self.assertEqual(again.shown(), [])

    def test_one_failed_read_is_pending_not_evaluated(self):
        snap = collect(FakeCli(self.items(), fail_show=(4,)))
        m = self.build(snap, [], commits=Commits())
        self.assertEqual(m["labels_status"]["canceled_split"], "not_evaluated:closer_events_pending")
        self.assertEqual(m["labels_status"]["done_without_evidence"], "evaluated")
        self.assertEqual(m["closer_events_pending"], 1)

    def test_a_killed_build_keeps_what_it_read(self):
        class Killed(BaseException):
            pass

        cli = FakeCli(self.items())

        def run(*args):
            if args[:4] == ("bot", "item", "show", "4"):
                raise Killed()
            return cli(*args)

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "events.json")
            with self.assertRaises(Killed):
                collect(run, cache=path)
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(sorted(json.load(fh)), ["i1", "i2", "i3"])
            self.assertEqual(os.listdir(tmp), ["events.json"])

    def test_the_page_limit_is_not_reported_as_30_days(self):
        rows = [sitem(f"i{n}", "done", 2000, n * 12, links=[pr_link("o/r#1")]) for n in range(1, 101)]
        snap = collect(FakeCli(rows, page=1))       # 60 pages of one row, half a day apart: day 30 is row 60
        self.assertEqual(snap["closed_item_days"], 30)
        rows = [sitem(f"i{n}", "done", 2000, n * 2.4, links=[pr_link("o/r#1")]) for n in range(1, 101)]
        snap = collect(FakeCli(rows, page=1))       # 60 rows reach back 6 days only
        self.assertEqual(snap["closed_item_days"], 6)
        self.assertFalse(spend.build(snap, conf(), [], now=NOW)["redundancy"]["delivery_history_complete"])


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

    def test_a_link_no_event_added_stays_unknown_and_says_so(self):
        m, week = self.scenario(PR)
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        self.assertEqual(week["buckets"]["progress_unknown"]["total_tokens"], 60000)
        self.assertEqual([c["reason"] for c in checked(m, "7d", "busy_no_progress")], ["link_time_unknown"])  # strict by default
        # What the collector's snapshot says: its events date links, and none dates this one.
        snap, recs, wins = busy_scenario()
        snap["link_times_from_events"] = True
        snap["items"]["b1"][0]["links"].append(PR)
        m = self.build(snap, recs, windows=wins, commits=Commits())
        [why] = checked(m, "7d", "busy_no_progress")
        self.assertEqual(why["reason"], "link_time_unknown")
        self.assertEqual(why["evidence"]["d"], {"met": None, "new_links": 0, "unknown_links": 1})
        self.assertTrue(collect(FakeCli([]))["link_times_from_events"])

    def test_without_events_busy_falls_back(self):
        snap, recs, wins = busy_scenario()
        snap["events"] = {}
        m = self.build(snap, recs, windows=wins, commits=Commits())
        self.assertEqual(m["labels_status"]["busy_no_progress"], "not_evaluated:events_unavailable")
        self.assertEqual({c["reason"] for c in checked(m, "7d", "busy_no_progress")}, {"events_unavailable"})


class CacheWriteTests(unittest.TestCase):
    """The event cache is written to a temp file and renamed: concurrent writers never leave a mixed file."""

    def test_concurrent_saves_leave_one_whole_cache_and_no_temp_file(self):
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cache", "events.json")
            caches = [{f"i{n}": {"events": ["x" * 2000] * 50, "writer": n}} for n in range(6)]
            seen, stop = [], threading.Event()

            def read():
                while not stop.is_set():
                    if os.path.exists(path):
                        seen.append(source._read_cache(path))

            def write(cache):
                for _ in range(5):
                    source._save_cache(path, cache)

            reader = threading.Thread(target=read)
            reader.start()
            writers = [threading.Thread(target=write, args=(c,)) for c in caches]
            for w in writers:
                w.start()
            for w in writers:
                w.join()
            stop.set()
            reader.join()
            with open(path, encoding="utf-8") as fh:
                self.assertIn(json.load(fh), caches)
            self.assertTrue(all(s in caches for s in seen if s))
            self.assertEqual(os.listdir(os.path.dirname(path)), ["events.json"])

    def test_a_refused_rename_leaves_no_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "events.json")
            with mock.patch.object(source.os, "replace", side_effect=PermissionError), \
                    mock.patch.object(source.time, "sleep"):
                with self.assertRaises(PermissionError):
                    source._save_cache(path, {"a": 1})
            self.assertEqual(os.listdir(tmp), [])


if __name__ == "__main__":
    unittest.main()
