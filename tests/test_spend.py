"""Spend metrics and labels (design manager-view.md §3, §6 M-2): model only.

Snapshots, events, usage records and prices here are made up. The usage fixture in
demo/usage/ is read only inside a temporary folder with HOME / USERPROFILE / APPDATA
pointing there, so no test reads a real log, database, git repository or the Orca CLI.
"""
import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import monitor
from botmonitor import config as config_mod
from botmonitor import source, spend, usage
from tests.helpers import D, H, NOW, cfg
from tests.test_usage import PRICES as FIXTURE_PRICES, FakeOrca, UsageCase
from tests.usage_fixture import NOW as FIXTURE_NOW, SENTINEL, build_internal_dbs

PRICES = {
    "as_of": "2031-01-15", "currency": "USD", "per_tokens": 1_000_000,
    "models": {"fx-large": {"input": 1.0, "output": 10.0, "cache_read": 0.1, "cache_write_5m": 1.25, "cache_write_1h": 2.0,
                            "variants": {"fast": {"input": 6.0, "output": 60.0}}}},
}
WT_A, WT_B = "/srv/fx/wt-a", "/srv/fx/wt-b"


# ---------------------------------------------------------------- builders

def conf(prices=PRICES, roles=None, **thresholds):
    c = cfg(**thresholds)
    c["prices"] = copy.deepcopy(prices)
    if roles:
        c["bots"] = [{"name": name, "role": role} for name, role in roles.items()]
    return c


def dlink(ref, started_h, settled_h=None, state="completed", pr=None):
    return {"kind": "dispatch", "ref": ref, "state": state, "startedAt": NOW - int(started_h * H),
            "settledAt": None if settled_h is None else NOW - int(settled_h * H), "pr": pr}


def pr_link(ref, state="open"):
    return {"kind": "pr", "ref": ref, "pr": {"ref": ref, "state": state}}


def sitem(uid, status, created_h=100, closed_h=None, links=(), **extra):
    out = {"uid": uid, "number": int(uid.lstrip("it")) if uid.lstrip("it").isdigit() else 0, "title": f"Task {uid}",
           "status": status, "createdAt": NOW - int(created_h * H), "lastActivityAt": NOW - int((closed_h or 1) * H),
           "links": list(links)}
    if closed_h is not None:
        out["closedAt"] = NOW - int(closed_h * H)
    out.update(extra)
    return out


def evt(at_h, kind="status", actor="bot", to=None, frm=None, cause=None, eid="e1"):
    return {"id": eid, "kind": kind, "at": NOW - int(at_h * H), "actor": actor, "why": "", "to": to, "from": frm,
            "cause": cause, "answers": None, "text": ""}


def mksnap(items1=(), items2=(), events=None, runs=(), automations=(), created=None, paused=False):
    bots = [{"id": "b1", "name": "Atlas", "paused": paused}, {"id": "b2", "name": "Juno", "paused": False}]
    for b in bots:
        if created is not None:
            b["createdAt"] = NOW - int(created * D)
    return {"now": NOW, "timezone": "UTC", "bots": bots, "items": {"b1": list(items1), "b2": list(items2)},
            "automations": list(automations), "runs": list(runs), "events": events or {}, "ref_events": {}}


def rec(h_ago, bot, item, out=1000, dispatch=None, model="fx-large", variant=None, tokens=None):
    """One attributed message; bot None makes it unattributed."""
    return {"ts": NOW - int(h_ago * H), "tokens": tokens or [0, out, 0, 0, 0], "model": model, "variant": variant,
            "dispatch": dispatch, "bot": bot, "item": item, "how": "public" if bot else "not_a_dispatch"}


def window(bot, item, start_h, end_h, worktree):
    return {"bot": bot, "item": item, "start": NOW - int(start_h * H),
            "end": None if end_h is None else NOW - int(end_h * H), "worktree": worktree}


class Commits:
    """A fake ``commits(path, since, until)``: counts per worktree path (default 0); records the calls."""

    def __init__(self, counts=None, default=0):
        self.counts, self.default, self.calls = counts or {}, default, []

    def __call__(self, path, since, until):
        self.calls.append((path, since, until))
        return self.counts.get(path, self.default)


def spend_of(snap, config, records, **kw):
    kw.setdefault("closed_item_days", 30)
    kw.setdefault("runs_days", 30)
    return spend.build(snap, config, records, now=NOW, **kw)


def labels(m, period="7d", kind=None):
    pool = m["redundancy"]["labels"] if period == "30d-redundancy" else m["periods"][period]["labels"]
    return [l for l in pool if kind in (None, l["label"])]


def checked(m, period="7d", kind=None):
    pool = m["redundancy"]["checked_not_flagged"] if period == "30d-redundancy" else m["periods"][period]["checked_not_flagged"]
    return [l for l in pool if kind in (None, l["label"])]


def busy_scenario(**kw):
    """Atlas: item A (3 workers in 7 days, large spend, nothing moved) plus two cheap items."""
    a = sitem("i1", "in_progress", 100, links=[dlink("ctx_a1", 30, 29), dlink("ctx_a2", 20, 19), dlink("ctx_a3", 10, 9)])
    b, c = sitem("i2", "in_progress", 100), sitem("i3", "in_progress", 100)
    events = {"i1": [evt(100, "made", eid="m1")], "i2": [], "i3": []}
    events.update(kw.pop("events", {}))
    recs = [rec(29, "b1", "i1", 20000, "ctx_a1"), rec(19, "b1", "i1", 20000, "ctx_a2"), rec(9, "b1", "i1", 20000, "ctx_a3"),
            rec(5, "b1", "i2", 500, "ctx_b1"), rec(4, "b1", "i3", 500, "ctx_c1")]
    wins = {f"ctx_a{k}": window("b1", "i1", 30, 29, WT_A) for k in (1, 2, 3)}
    snap = mksnap([a, b, c], events=events, paused=kw.pop("paused", False))
    return snap, recs, wins


class SpendCase(unittest.TestCase):
    def build(self, snap, records=(), config=None, **kw):
        return spend_of(snap, config or conf(), list(records), **kw)


# ---------------------------------------------------------------- §3.1 cost

class CostTests(SpendCase):
    def test_cost_uses_the_price_table_and_variants(self):
        m = self.build(mksnap([sitem("i1", "in_progress")]), [
            rec(2, "b1", "i1", tokens=[1000, 200, 3000, 0, 0]),
            rec(3, "b1", "i1", tokens=[10, 100, 0, 0, 0], variant="fast")])
        total = m["periods"]["7d"]["total"]
        self.assertAlmostEqual(total["cost"], (1000 * 1 + 200 * 10 + 3000 * 0.1 + 10 * 6 + 100 * 60) / 1e6, places=9)
        self.assertEqual(total["unpriced_tokens"], 0)
        self.assertEqual(m["prices"]["as_of"], "2031-01-15")
        self.assertTrue(m["estimate"])

    def test_unknown_model_or_tier_is_unpriced_not_zero(self):
        m = self.build(mksnap([sitem("i1", "in_progress")]), [
            rec(2, "b1", "i1", tokens=[1000, 0, 0, 0, 0]),
            rec(3, "b1", "i1", tokens=[500, 0, 0, 0, 0], model="not-in-table"),
            rec(4, "b1", "i1", tokens=[70, 0, 0, 0, 0], variant="priority")])  # a tier with no price row
        total = m["periods"]["7d"]["total"]
        self.assertAlmostEqual(total["cost"], 1000 / 1e6, places=9)
        self.assertEqual(total["unpriced_tokens"], 570)
        self.assertEqual(total["unpriced_models"], ["fx-large (priority)", "not-in-table"])
        self.assertEqual(total["total_tokens"], 1570)

    def test_missing_price_table_gives_tokens_only_and_cost_null(self):
        snap = mksnap([sitem("i1", "done", 50, closed_h=3, links=[pr_link("o/r#1")])], [sitem("i2", "in_progress")])
        m = self.build(snap, [rec(2, "b1", "i1", 700), rec(3, "b2", "i2", 300), rec(4, None, None, 50)], conf(prices=None))
        self.assertFalse(m["prices"]["configured"])
        p = m["periods"]["7d"]
        for agg in (p["total"], p["attributed"], p["unattributed"], p["bots"]["b1"]["spend"], p["buckets"]["delivered"]):
            self.assertIsNone(agg["cost"])
        self.assertEqual(p["total"]["total_tokens"], 1050)
        self.assertEqual(p["buckets"]["delivered"]["total_tokens"], 700)
        self.assertEqual(p["buckets"]["delivered"]["share_basis"], "tokens")
        self.assertIsNone(p["bots"]["b1"]["cost_per_delivery"])
        self.assertIsNone(p["waste"]["candidate_cost"])


# ---------------------------------------------------------------- §3.2 / §3.3 delivery and completion

class DeliveryTests(SpendCase):
    def levels(self, items, **kw):
        m = self.build(mksnap(items), [], **kw)
        return m["periods"]["7d"]["delivery"], m

    def test_levels_l1_l2_l3(self):
        items = [sitem("i1", "done", 50, 3),                                            # nothing to check: L1
                 sitem("i2", "done", 50, 3, links=[pr_link("o/r#2", "open")]),          # a PR: L2
                 sitem("i3", "done", 50, 3, links=[pr_link("o/r#3", "merged")]),        # merged: L3
                 sitem("i4", "done", 50, 3, links=[{"kind": "url", "ref": "https://example.invalid/x"}]),
                 sitem("i5", "done", 50, 3, links=[pr_link("o/r#5", None)]),            # no state: L2, not guessed
                 sitem("i6", "done", 50, 3, links=[dlink("ctx_1", 20, 19, pr={"ref": "o/r#6", "state": "merged"})]),
                 sitem("i7", "in_progress", 50)]
        d, m = self.levels(items)
        self.assertEqual((d["L1"], d["L2"], d["L3"], d["delivered"]), (1, 5, 2, 5))
        self.assertEqual({i["uid"]: i["level"] for i in m["periods"]["7d"]["items"]},
                         {"i1": "L1", "i2": "L2", "i3": "L3", "i4": "L2", "i5": "L2", "i6": "L3", "i7": None})
        self.assertEqual(d["pr_state_source"], "orca_last_seen")

    def test_merge_state_comes_from_orca_not_gh(self):
        boom = mock.Mock(side_effect=AssertionError("ran a command"))
        with mock.patch.object(subprocess, "run", boom):
            self.levels([sitem("i3", "done", 50, 3, links=[pr_link("o/r#3", "merged")])])
        boom.assert_not_called()

    def test_activity_is_never_output(self):
        # A huge spend, many dispatches and commits on an item that says "done" with nothing to check.
        links = [dlink(f"ctx_{k}", 40 - k, 39 - k) for k in range(8)]
        snap = mksnap([sitem("i1", "done", 60, 3, links=links)])
        m = self.build(snap, [rec(30, "b1", "i1", 90000)])
        d = m["periods"]["7d"]["delivery"]
        self.assertEqual((d["delivered"], d["L2"]), (0, 0))
        self.assertFalse(d["l0_activity"]["counted_as_output"])
        self.assertEqual(d["l0_activity"]["dispatches"], 8)
        self.assertEqual(m["periods"]["7d"]["bots"]["b1"]["cost_per_delivery"], None)

    def test_completion_and_per_item_gaps_keep_the_original_text(self):
        items = [sitem("i1", "done", 50, 3, links=[pr_link("o/r#1")], doneMeans="Tests pass.", closeNote="Opened the PR."),
                 sitem("i2", "in_progress", 40, doneMeans="Docs updated."),
                 sitem("i3", "canceled", 40, 2, closeNote="Replaced by i4.")]
        m = self.build(mksnap(items), [rec(5, "b1", "i2", 1000)])
        p = m["periods"]["7d"]
        self.assertEqual(p["completion"], {"assigned": 3, "completed": 1, "rate": 0.333, "canceled": 1, "open": 1})
        by = {i["uid"]: i for i in p["items"]}
        self.assertEqual(by["i1"]["done_means"], "Tests pass.")
        self.assertEqual(by["i1"]["close_note"], "Opened the PR.")
        self.assertEqual(by["i1"]["prs"], [{"repo": "o/r", "number": 1, "state": "open"}])
        self.assertEqual(by["i2"]["last_link"], None)
        self.assertEqual(by["i2"]["tokens"], 1000)
        self.assertGreater(by["i2"]["age_ms"], 39 * H)
        # The model never says whether done-means was met.
        self.assertFalse(any("met" in i or "verdict" in i for i in p["items"]))

    def test_redact_hides_free_text_and_pr_names(self):
        items = [sitem("i1", "done", 50, 3, links=[pr_link("o/r#1")], doneMeans="Tests pass.", closeNote="Opened the PR.")]
        m = self.build(mksnap(items), [], redact=True)
        row = m["periods"]["7d"]["items"][0]
        self.assertEqual((row["done_means"], row["close_note"]), (None, None))
        self.assertEqual(row["prs"], [{"repo": None, "number": None, "state": "open"}])

    def test_research_bot_l1_counts_as_delivered(self):
        m = self.build(mksnap([sitem("i1", "done", 50, 3)]), [rec(5, "b1", "i1", 100)], conf(roles={"Atlas": "research"}))
        self.assertEqual(m["periods"]["7d"]["delivery"]["delivered"], 1)
        self.assertEqual(m["periods"]["7d"]["bots"]["b1"]["role"], "research")
        self.assertEqual(m["periods"]["7d"]["buckets"]["delivered"]["total_tokens"], 100)

    def test_zero_spend_and_zero_delivery_never_divide_by_zero(self):
        m = self.build(mksnap([], []), [])
        for key, p in m["periods"].items():
            self.assertIsNone(p["completion"]["rate"], key)
            self.assertIsNone(p["coverage"]["pct"])
            self.assertFalse(p["low_coverage"])
            self.assertIsNone(p["waste"]["candidate_share_pct"])
            self.assertTrue(all(b["share_pct"] is None for b in p["buckets"].values()))
            self.assertTrue(all(b["cost_per_delivery"] is None for b in p["bots"].values()))
            self.assertEqual(p["total"]["cost"], 0.0)
        # Spend but nothing delivered: cost per delivery is None, not infinity.
        m = self.build(mksnap([sitem("i1", "in_progress")]), [rec(2, "b1", "i1", 100)])
        self.assertIsNone(m["periods"]["7d"]["bots"]["b1"]["cost_per_delivery"])
        self.assertEqual(m["periods"]["7d"]["completion"]["rate"], 0.0)


# ---------------------------------------------------------------- §3.4 buckets

class BucketTests(SpendCase):
    def scenario(self):
        items1 = [
            sitem("d1", "done", 60, 4, links=[pr_link("o/r#1", "merged")]),          # delivered
            sitem("l1", "done", 60, 4),                                              # done, nothing to check
            sitem("c1", "canceled", 60, 4),                                          # canceled by the bot
            sitem("c2", "canceled", 60, 4),                                          # canceled by the owner
            sitem("c3", "canceled", 60, 4),                                          # canceler unknown
            sitem("n1", "needs_you", 60),                                            # waiting on the owner
            sitem("p1", "in_progress", 60),                                          # a status event in the period
            sitem("q1", "in_progress", 60)]                                          # nothing moved
        events = {"c1": [evt(4, to="canceled", actor="bot")], "c2": [evt(4, to="canceled", actor="owner")],
                  "p1": [evt(6, to="in_progress", actor="bot")], "q1": [evt(100, "made")]}
        recs = [rec(10, "b1", "d1", 100), rec(10, "b1", "l1", 200), rec(10, "b1", "c1", 300), rec(10, "b1", "c2", 400),
                rec(10, "b1", "c3", 500), rec(10, "b1", "n1", 600), rec(10, "b1", "p1", 700), rec(10, "b1", "q1", 800),
                rec(10, "b1", "ghost", 900), rec(10, None, None, 1000)]
        return mksnap(items1, events=events), recs

    def test_each_message_lands_in_one_bucket(self):
        snap, recs = self.scenario()
        p = self.build(snap, recs)["periods"]["7d"]
        got = {n: b["total_tokens"] for n, b in p["buckets"].items()}
        self.assertEqual(got, {"delivered": 100, "spinning": 0, "canceled_by_bot": 300, "direction_changed": 400,
                               "canceled_unknown": 500, "waiting_on_you": 600, "done_without_evidence": 200,
                               "in_progress_with_progress": 700, "in_progress_no_progress": 800, "progress_unknown": 0,
                               "item_unknown": 900})
        self.assertEqual(p["unattributed"]["total_tokens"], 1000)
        self.assertEqual(p["buckets"]["canceled_by_bot"]["waste"], "candidate")
        self.assertEqual(p["buckets"]["direction_changed"]["waste"], "no")
        self.assertEqual(p["buckets"]["waiting_on_you"]["waste"], "no")
        self.assertEqual(p["buckets"]["canceled_unknown"]["waste"], "unknown")
        # Waste candidates: no progress only. Bot-canceled is not evaluated while who closed c3 is unread
        # (strict default), and spinning is not evaluated without a source.
        self.assertEqual(p["waste"]["candidate_tokens"], 800)
        self.assertEqual(p["waste"]["not_evaluated"], ["spinning", "canceled_by_bot", "direction_changed"])

    def test_buckets_sum_to_attributed_cost_in_every_period(self):
        snap, recs = self.scenario()
        recs += [rec(24 * 12, "b1", "q1", 5000), rec(24 * 20, "b1", "p1", 7000), rec(24 * 25, None, None, 250)]
        m = self.build(snap, recs, periods=[7, 14, 30])
        self.assertEqual(sorted(m["periods"]), ["14d", "30d", "7d"])
        for key, p in m["periods"].items():
            self.assertEqual(sum(b["total_tokens"] for b in p["buckets"].values()), p["attributed"]["total_tokens"], key)
            self.assertAlmostEqual(sum(b["cost"] for b in p["buckets"].values()), p["attributed"]["cost"], places=5, msg=key)
            self.assertEqual(p["attributed"]["total_tokens"] + p["unattributed"]["total_tokens"], p["total"]["total_tokens"])
            self.assertAlmostEqual(p["attributed"]["cost"] + p["unattributed"]["cost"], p["total"]["cost"], places=5)
            # Per bot, the buckets add up to the bot's spend, too.
            for bot in p["bots"].values():
                self.assertAlmostEqual(sum(b["cost"] for b in bot["buckets"].values()), bot["spend"]["cost"], places=5)
        self.assertGreater(m["periods"]["30d"]["attributed"]["total_tokens"], m["periods"]["7d"]["attributed"]["total_tokens"])

    def test_without_a_spin_source_spinning_is_not_evaluated_not_empty_of_spinning(self):
        snap, recs = self.scenario()
        m = self.build(snap, recs)
        self.assertEqual(m["spin_source"], "unavailable")
        row = m["periods"]["7d"]["buckets"]["spinning"]
        self.assertEqual((row["status"], row["reason"], row["total_tokens"]), ("not_evaluated", "spin_source_unavailable", 0))
        self.assertEqual(m["periods"]["7d"]["spin_source"], "unavailable")

    def test_injected_spin_windows_move_messages_into_spinning(self):
        snap, recs = self.scenario()
        spin = [{"bot": "b1", "item": "q1", "start": NOW - 12 * H, "end": NOW - 8 * H, "rule": "S3"},   # the item's own window
                {"bot": "b1", "item": None, "start": NOW - 12 * H, "end": NOW - 9 * H, "rule": "S1"},  # the whole bot
                {"bot": "b2", "item": None, "start": NOW - 12 * H, "end": NOW - 8 * H, "rule": "S1"}]  # another bot
        m = self.build(snap, recs, spin=spin)
        p = m["periods"]["7d"]
        self.assertEqual(m["spin_source"], "provided")
        self.assertEqual(p["buckets"]["spinning"]["status"], "evaluated")
        # Delivered work stays delivered; a bot-wide window takes only no-progress spend (strict default),
        # so only the not-moving message spun.
        self.assertEqual(p["buckets"]["delivered"]["total_tokens"], 100)
        self.assertEqual(p["buckets"]["spinning"]["total_tokens"], 800)
        self.assertEqual(sum(b["total_tokens"] for b in p["buckets"].values()), p["attributed"]["total_tokens"])
        self.assertEqual(p["waste"]["not_evaluated"], ["canceled_by_bot", "direction_changed"])
        self.assertIn("spinning", p["waste"]["candidate_buckets"])

    def test_a_spin_window_ends_where_it_says(self):
        snap = mksnap([sitem("q1", "in_progress", 60)], events={"q1": []})
        spin = [{"bot": "b1", "item": "q1", "start": NOW - 10 * H, "end": NOW - 5 * H}]
        recs = [rec(10, "b1", "q1", 100), rec(7, "b1", "q1", 200), rec(5, "b1", "q1", 400), rec(11, "b1", "q1", 800)]
        p = self.build(snap, recs, spin=spin)["periods"]["7d"]
        self.assertEqual(p["buckets"]["spinning"]["total_tokens"], 100 + 200)   # [start, end)
        self.assertEqual(p["buckets"]["in_progress_no_progress"]["total_tokens"], 400 + 800)

    def test_cost_split_by_bucket_matches_prices(self):
        snap, recs = self.scenario()
        p = self.build(snap, recs)["periods"]["7d"]
        self.assertAlmostEqual(p["buckets"]["waiting_on_you"]["cost"], 600 * 10 / 1e6, places=9)
        self.assertAlmostEqual(p["buckets"]["waiting_on_you"]["share_pct"], 100 * 600 / 4500, places=1)


# ---------------------------------------------------------------- labels: positive tests

class LabelPositiveTests(SpendCase):
    def test_busy_no_progress(self):
        snap, recs, wins = busy_scenario()
        commits = Commits()
        m = self.build(snap, recs, windows=wins, commits=commits)
        [lab] = labels(m, "7d", "busy_no_progress")
        self.assertEqual((lab["bot"], lab["item"]), ("b1", "i1"))
        ev = lab["evidence"]
        self.assertEqual(ev["b"]["dispatches"], 3)
        self.assertEqual((ev["c"]["status_events"], ev["d"]["new_links"], ev["e"]["commits"]), (0, 0, 0))
        self.assertEqual(ev["a"]["basis"], "cost")
        self.assertAlmostEqual(ev["a"]["value"], 0.6, places=6)
        self.assertTrue(all(ev[k]["met"] for k in "abcde"))
        self.assertEqual(checked(m, "7d", "busy_no_progress"), [])
        # git was asked about the worktree, from the first dispatch on
        self.assertEqual({c[0] for c in commits.calls}, {WT_A})
        self.assertEqual(commits.calls[0][1], NOW - 30 * H)
        # A bucket holds the same money: a candidate, "candidate" being all it says.
        self.assertEqual(m["periods"]["7d"]["buckets"]["in_progress_no_progress"]["waste"], "candidate")

    def test_busy_by_an_absolute_amount_when_the_bot_has_one_item(self):
        a = sitem("i1", "in_progress", 100, links=[dlink("ctx_a1", 30, 29), dlink("ctx_a2", 20, 19), dlink("ctx_a3", 10, 9)])
        wins = {f"ctx_a{k}": window("b1", "i1", 30, 29, WT_A) for k in (1, 2, 3)}
        recs = [rec(9, "b1", "i1", 20000, "ctx_a3")]
        snap = mksnap([a], events={"i1": []})
        self.assertEqual(labels(self.build(snap, recs, windows=wins, commits=Commits()), "7d", "busy_no_progress"), [])
        config = conf(busy_cost_amount=0.1)
        self.assertEqual(len(labels(self.build(snap, recs, config, windows=wins, commits=Commits()), "7d", "busy_no_progress")), 1)

    def test_busy_with_a_fully_unpriced_item_is_weighed_in_tokens(self):
        # A price table exists, but item A's model is not on it: its cost is 0, its tokens are not.
        snap, recs, wins = busy_scenario()
        recs = [dict(r, model="unknown-model") if r["item"] == "i1" else r for r in recs]
        m = self.build(snap, recs, windows=wins, commits=Commits())
        [lab] = labels(m, "7d", "busy_no_progress")
        self.assertEqual((lab["bot"], lab["item"]), ("b1", "i1"))
        a = lab["evidence"]["a"]
        self.assertEqual((a["basis"], a["value"], a["median_per_item"]), ("tokens", 60000, 500))
        self.assertEqual(a["amount"], spend.DEFAULTS["thresholds"]["busy_tokens"])
        self.assertEqual(lab["cost"], 0.0)
        self.assertEqual(lab["unpriced_tokens"], 60000)

    def test_busy_with_a_partly_priced_item_is_weighed_in_tokens(self):
        snap, recs, wins = busy_scenario()
        recs = [dict(r, model="unknown-model") if r["dispatch"] == "ctx_a3" else r for r in recs]
        m = self.build(snap, recs, windows=wins, commits=Commits())
        [lab] = labels(m, "7d", "busy_no_progress")
        a = lab["evidence"]["a"]
        self.assertEqual((a["basis"], a["value"]), ("tokens", 60000))
        self.assertAlmostEqual(lab["cost"], 0.4, places=6)
        # Unpriced spend on another item of the bot moves the whole bot to tokens (one median, one unit).
        snap, recs, wins = busy_scenario()
        recs = [dict(r, model="unknown-model") if r["item"] == "i2" else r for r in recs]
        [lab] = labels(self.build(snap, recs, windows=wins, commits=Commits()), "7d", "busy_no_progress")
        self.assertEqual(lab["evidence"]["a"]["basis"], "tokens")
        # Fully priced: still weighed in cost.
        snap, recs, wins = busy_scenario()
        [lab] = labels(self.build(snap, recs, windows=wins, commits=Commits()), "7d", "busy_no_progress")
        self.assertEqual(lab["evidence"]["a"]["basis"], "cost")

    def test_busy_by_a_token_amount_when_the_bot_has_one_unpriced_item(self):
        a = sitem("i1", "in_progress", 100, links=[dlink("ctx_a1", 30, 29), dlink("ctx_a2", 20, 19), dlink("ctx_a3", 10, 9)])
        wins = {f"ctx_a{k}": window("b1", "i1", 30, 29, WT_A) for k in (1, 2, 3)}
        snap = mksnap([a], events={"i1": []})
        small = [rec(9, "b1", "i1", 20000, "ctx_a3", model="unknown-model")]
        self.assertEqual(labels(self.build(snap, small, windows=wins, commits=Commits()), "7d", "busy_no_progress"), [])
        big = [rec(9, "b1", "i1", 12_000_000, "ctx_a3", model="unknown-model")]
        [lab] = labels(self.build(snap, big, windows=wins, commits=Commits()), "7d", "busy_no_progress")
        self.assertEqual(lab["evidence"]["a"]["basis"], "tokens")
        config = conf(busy_tokens=10_000)
        self.assertEqual(len(labels(self.build(snap, small, config, windows=wins, commits=Commits()), "7d", "busy_no_progress")), 1)

    def test_busy_is_never_evaluated_against_a_zero_cost(self):
        """labels_status says "evaluated" only when (a) really weighed the spend: unpriced tokens never
        read as a cost of 0 that cannot reach the median."""
        def variants():
            yield "priced", lambda r: r
            yield "item unpriced", lambda r: dict(r, model="unknown-model") if r["item"] == "i1" else r
            yield "bot unpriced", lambda r: dict(r, model="unknown-model")
            yield "one message unpriced", lambda r: dict(r, model="unknown-model") if r["dispatch"] == "ctx_a1" else r
        for name, change in variants():
            snap, recs, wins = busy_scenario()
            m = self.build(snap, [change(r) for r in recs], windows=wins, commits=Commits())
            self.assertEqual(m["labels_status"]["busy_no_progress"], "evaluated", name)
            [lab] = labels(m, "7d", "busy_no_progress")
            a = lab["evidence"]["a"]
            self.assertGreater(a["value"], 0, name)
            self.assertGreater(a["median_per_item"], 0, name)
            self.assertEqual(a["basis"], "cost" if name == "priced" else "tokens", name)

    def test_done_without_evidence(self):
        d = sitem("i1", "done", 60, 4, links=[dlink("ctx_d1", 30, 29)], doneMeans="Docs published.", closeNote="Done, see chat.")
        snap = mksnap([d], events={"i1": [evt(4, to="done", actor="bot")]})
        m = self.build(snap, [rec(29, "b1", "i1", 1000)], windows={"ctx_d1": window("b1", "i1", 30, 29, WT_A)},
                       commits=Commits())
        [lab] = labels(m, "7d", "done_without_evidence")
        self.assertEqual((lab["item"], lab["closed_by"], lab["commits"]), ("i1", "bot", 0))
        self.assertEqual((lab["done_means"], lab["close_note"]), ("Docs published.", "Done, see chat."))
        self.assertEqual(m["periods"]["7d"]["buckets"]["done_without_evidence"]["total_tokens"], 1000)
        self.assertEqual(self.build(snap, [], windows={"ctx_d1": window("b1", "i1", 30, 29, WT_A)}, commits=Commits(),
                                    redact=True)["periods"]["7d"]["labels"][0]["done_means"], None)

    def test_cost_no_delivery_over_30_days(self):
        snap = mksnap([sitem("i1", "in_progress", 300)], created=200)
        recs = [rec(24 * 20, "b1", "i1", 4000)]
        m = self.build(snap, recs)
        [lab] = labels(m, "30d-redundancy", "cost_no_delivery")
        self.assertEqual((lab["bot"], lab["delivered"], lab["period"]), ("b1", 0, "30d"))
        self.assertAlmostEqual(lab["cost"], 0.04, places=6)
        # a delivered item in the same 30 days clears it
        done = sitem("i2", "done", 300, 24 * 2, links=[pr_link("o/r#2")])
        m = self.build(mksnap([sitem("i1", "in_progress", 300), done], created=200), recs)
        self.assertEqual(labels(m, "30d-redundancy", "cost_no_delivery"), [])

    def test_overlap_by_pr_and_by_worktree(self):
        i1 = sitem("i1", "in_progress", 100, links=[pr_link("o/r#7", "open")])
        i2 = sitem("i2", "in_progress", 100, links=[pr_link("O/R#7", "open")])
        wins = {"ctx_1": window("b1", "i1", 10, 5, WT_B), "ctx_2": window("b2", "i2", 8, 3, WT_B),
                "ctx_3": window("b2", "i2", 4, 2, WT_A), "ctx_4": window("b1", "i1", 2, 1, WT_A)}   # 3 and 4 do not overlap
        m = self.build(mksnap([i1], [i2]), [], windows=wins, handoffs=[])
        [lab] = labels(m, "30d-redundancy", "overlap")
        self.assertEqual(lab["bots"], ["b1", "b2"])
        kinds = sorted(e["kind"] for e in lab["evidence"])
        self.assertEqual(kinds, ["pr", "worktree"])
        pr = next(e for e in lab["evidence"] if e["kind"] == "pr")
        self.assertEqual((pr["pr"]["repo"], pr["pr"]["number"]), ("o/r", 7))
        wt = next(e for e in lab["evidence"] if e["kind"] == "worktree")
        self.assertEqual(wt["dispatches"], ["ctx_1", "ctx_2"])
        self.assertNotIn(WT_B, json.dumps(m))        # a folder is a number in the model, never a path
        red = self.build(mksnap([i1], [i2]), [], windows=wins, handoffs=[], redact=True)
        self.assertIsNone(next(e for e in labels(red, "30d-redundancy", "overlap")[0]["evidence"] if e["kind"] == "pr")["pr"]["repo"])

    def test_two_bots_in_the_same_folder_at_different_times_do_not_overlap(self):
        wins = {"ctx_1": window("b1", "i1", 10, 8, WT_B), "ctx_2": window("b2", "i2", 8, 3, WT_B)}   # back to back
        m = self.build(mksnap([sitem("i1", "in_progress")], [sitem("i2", "in_progress")]), [], windows=wins, handoffs=[])
        self.assertEqual(labels(m, "30d-redundancy", "overlap"), [])

    def test_no_work_for_30_days_costs_nothing(self):
        # Atlas works; Juno has no item, no real wake-up (a skipped run is not one) and no spend.
        auto = {"id": "a2", "name": "Sweep", "enabled": True, "bot": {"botId": "b2"}}
        runs = [{"automationId": "a2", "scheduledFor": NOW - 2 * D, "status": "skipped_precheck"}]
        snap = mksnap([sitem("i1", "in_progress")], [], runs=runs, automations=[auto], created=200)
        m = self.build(snap, [rec(5, "b1", "i1", 100)])
        [lab] = labels(m, "30d-redundancy", "no_work")
        self.assertEqual((lab["bot"], lab["cost"], lab["tokens"]), ("b2", 0.0, 0))
        self.assertEqual(lab["observed_days"], {"items": 30, "runs": 30})
        for p in m["periods"].values():
            juno = p["bots"]["b2"]
            self.assertEqual(juno["spend"]["total_tokens"], 0)
            self.assertTrue(all(b["tokens"] == 0 and b["cost"] == 0 for b in juno["buckets"].values()))
        # a real wake-up (status completed) is work
        runs[0]["status"] = "completed"
        self.assertEqual(labels(self.build(snap, [rec(5, "b1", "i1", 100)]), "30d-redundancy", "no_work"), [])


# ---------------------------------------------------------------- labels: false-positive negatives

class FalsePositiveTests(SpendCase):
    def test_needs_you_item_with_high_spend_is_not_busy_and_its_spend_is_waiting_on_you(self):
        snap, recs, wins = busy_scenario()
        snap["items"]["b1"][0]["status"] = "needs_you"
        m = self.build(snap, recs, windows=wins, commits=Commits())
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        [why] = checked(m, "7d", "busy_no_progress")
        self.assertEqual((why["reason"], why["item"]), ("needs_you", "i1"))
        b = m["periods"]["7d"]["buckets"]
        self.assertEqual(b["waiting_on_you"]["total_tokens"], 60000)
        self.assertEqual(b["in_progress_no_progress"]["total_tokens"], 1000)
        self.assertEqual(m["periods"]["7d"]["waste"]["candidate_tokens"], 1000)    # nothing of i1

    def test_owner_pause_snooze_and_bot_pause_are_not_busy(self):
        for how, reason in (("snooze", "owner_paused"), ("event", "owner_paused"), ("bot", "bot_paused"), ("watch", "watching")):
            snap, recs, wins = busy_scenario(paused=how == "bot")
            item = snap["items"]["b1"][0]
            if how == "snooze":
                item["snoozedUntil"] = NOW + D
            elif how == "event":
                snap["events"]["i1"] = [evt(2, to="planned", frm="in_progress", actor="owner")]
            elif how == "watch":
                item["status"] = "waiting"
                item["links"].append({"kind": "automation", "ref": "a1", "active": True})
            m = self.build(snap, recs, windows=wins, commits=Commits())
            self.assertEqual(labels(m, "7d", "busy_no_progress"), [], how)
            self.assertEqual([c["reason"] for c in checked(m, "7d", "busy_no_progress")], [reason], how)
        # a snooze or a pause is "waiting on you" for the bucket too, but a bot pause alone is not
        snap, recs, wins = busy_scenario()
        snap["items"]["b1"][0]["snoozedUntil"] = NOW + D
        self.assertEqual(self.build(snap, recs)["periods"]["7d"]["buckets"]["waiting_on_you"]["total_tokens"], 60000)

    def test_owner_cancel_is_direction_changed_not_waste(self):
        snap = mksnap([sitem("c1", "canceled", 60, 4), sitem("c2", "canceled", 60, 4)],
                      events={"c1": [evt(4, to="canceled", actor="owner")], "c2": [evt(4, to="canceled", actor="bot")]})
        m = self.build(snap, [rec(10, "b1", "c1", 3000), rec(10, "b1", "c2", 500)])
        p = m["periods"]["7d"]
        self.assertEqual(p["buckets"]["direction_changed"]["total_tokens"], 3000)
        self.assertEqual(p["buckets"]["canceled_by_bot"]["total_tokens"], 500)
        self.assertEqual(p["waste"]["candidate_tokens"], 500)
        self.assertNotIn("direction_changed", p["waste"]["candidate_buckets"])
        # An unknown canceler is not guessed to be the bot.
        m = self.build(mksnap([sitem("c1", "canceled", 60, 4)]), [rec(10, "b1", "c1", 3000)])
        self.assertEqual(m["periods"]["7d"]["waste"]["candidate_tokens"], 0)

    def test_research_bot_finishing_without_a_pr_is_not_flagged(self):
        d = sitem("i1", "done", 60, 4, links=[dlink("ctx_d1", 30, 29)])
        snap = mksnap([d], events={"i1": [evt(4, to="done", actor="bot")]})
        m = self.build(snap, [rec(29, "b1", "i1", 1000)], conf(roles={"Atlas": "research"}),
                       windows={"ctx_d1": window("b1", "i1", 30, 29, WT_A)}, commits=Commits())
        self.assertEqual(labels(m, "7d"), [])
        self.assertEqual([c["reason"] for c in checked(m, "7d", "done_without_evidence")], ["role_research"])
        self.assertEqual(m["periods"]["7d"]["buckets"]["delivered"]["total_tokens"], 1000)
        # the same item for a bot with no role is flagged
        self.assertEqual(len(labels(self.build(snap, [rec(29, "b1", "i1", 1000)],
                                               windows={"ctx_d1": window("b1", "i1", 30, 29, WT_A)}, commits=Commits()),
                                    "7d", "done_without_evidence")), 1)

    def test_research_bot_is_not_asked_for_a_pr_or_a_commit_when_busy(self):
        snap, recs, wins = busy_scenario()
        snap["items"]["b1"][0]["links"].append(pr_link("o/r#9"))        # (d) would fail for a coder
        config = conf(roles={"Atlas": "research"})
        commits = Commits(default=5)                                    # (e) would fail, too
        m = self.build(snap, recs, config, windows=wins, commits=commits)
        [lab] = labels(m, "7d", "busy_no_progress")
        self.assertEqual(lab["evidence"]["d"], {"met": True, "skipped": "role"})
        self.assertEqual(commits.calls, [])
        # the other bot's identical item is not excused
        self.assertEqual(labels(self.build(snap, recs, windows=wins, commits=commits), "7d", "busy_no_progress"), [])

    def test_idle_for_30_days_is_no_work_with_zero_cost_and_never_waste(self):
        m = self.build(mksnap([], [], created=90), [])
        names = sorted(l["bot"] for l in labels(m, "30d-redundancy", "no_work"))
        self.assertEqual(names, ["b1", "b2"])
        self.assertTrue(all(l["cost"] == 0.0 for l in labels(m, "30d-redundancy", "no_work")))
        self.assertEqual(labels(m, "30d-redundancy", "cost_no_delivery"), [])
        for p in m["periods"].values():
            self.assertEqual(p["waste"]["candidate_tokens"], 0)
            self.assertEqual(p["waste"]["candidate_cost"], 0.0)
        # a bot made 5 days ago is not "30 days without work"
        m = self.build(mksnap([], [], created=5), [])
        self.assertEqual(labels(m, "30d-redundancy", "no_work"), [])
        self.assertEqual({c["reason"] for c in checked(m, "30d-redundancy", "no_work")}, {"bot_new"})

    def test_one_new_commit_fails_evidence_e(self):
        snap, recs, wins = busy_scenario()
        m = self.build(snap, recs, windows=wins, commits=Commits({WT_A: 1}))
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        [why] = checked(m, "7d", "busy_no_progress")
        self.assertEqual(why["reason"], "new_commit")
        self.assertEqual((why["evidence"]["e"]["met"], why["evidence"]["e"]["commits"]), (False, 1))
        # git cannot answer: the evidence is not established, so nothing is flagged
        m = self.build(snap, recs, windows=wins, commits=Commits(default=None))
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        self.assertEqual([c["reason"] for c in checked(m, "7d", "busy_no_progress")], ["git_unavailable"])
        m = self.build(snap, recs, windows=wins)            # no git source at all
        self.assertEqual([c["reason"] for c in checked(m, "7d", "busy_no_progress")], ["git_unavailable"])
        self.assertEqual(m["git_source"], "unavailable")

    def test_owner_intervention_then_one_dispatch_is_not_busy(self):
        snap, recs, wins = busy_scenario(events={"i1": [evt(100, "made", eid="m1"),
                                                         evt(15, "commented", actor="owner", eid="o1")]})
        m = self.build(snap, recs, windows=wins, commits=Commits())
        # only the dispatch 10 hours ago came after the owner's comment
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        self.assertEqual(checked(m, "7d", "busy_no_progress"), [])
        # an owner event before the first worker does not hide the repetition
        snap, recs, wins = busy_scenario(events={"i1": [evt(40, "commented", actor="owner", eid="o1")]})
        self.assertEqual(len(labels(self.build(snap, recs, windows=wins, commits=Commits()), "7d", "busy_no_progress")), 1)

    def test_status_event_or_new_link_since_the_first_dispatch_is_progress(self):
        snap, recs, wins = busy_scenario(events={"i1": [evt(15, to="waiting", actor="bot")]})
        m = self.build(snap, recs, windows=wins, commits=Commits())
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        snap, recs, wins = busy_scenario()
        snap["items"]["b1"][0]["links"].append(pr_link("o/r#9"))          # a PR whose time we do not know
        self.assertEqual(labels(self.build(snap, recs, windows=wins, commits=Commits()), "7d", "busy_no_progress"), [])
        # ...and either way the money is not "no progress" when it moved
        snap, recs, wins = busy_scenario(events={"i1": [evt(15, to="waiting", actor="bot")]})
        b = self.build(snap, recs, windows=wins, commits=Commits())["periods"]["7d"]["buckets"]
        self.assertEqual(b["in_progress_with_progress"]["total_tokens"], 60000)

    def test_busy_needs_events_and_a_single_live_worker_is_not_repetition(self):
        snap, recs, wins = busy_scenario()
        del snap["events"]["i1"]
        m = self.build(snap, recs, windows=wins, commits=Commits())
        self.assertEqual([c["reason"] for c in checked(m, "7d", "busy_no_progress")], ["events_unavailable"])
        # one live worker, however long it runs
        snap, recs, wins = busy_scenario()
        snap["items"]["b1"][0]["links"] = [dlink("ctx_a3", 10, None, state="working")]
        m = self.build(snap, recs, windows=wins, commits=Commits())
        self.assertEqual([c["reason"] for c in checked(m, "7d", "busy_no_progress")], ["live_single_dispatch"])

    def test_two_bots_on_one_pr_through_a_formal_handoff_do_not_overlap(self):
        i1 = sitem("i1", "in_progress", 100, links=[pr_link("o/r#7")])
        i2 = sitem("i2", "in_progress", 100, links=[pr_link("o/r#7")])
        snap = mksnap([i1], [i2])
        m = self.build(snap, [], handoffs=[{"bots": ["b2", "b1"]}])
        self.assertEqual(labels(m, "30d-redundancy", "overlap"), [])
        [why] = checked(m, "30d-redundancy", "overlap")
        self.assertEqual((why["reason"], why["bots"]), ("formal_handoff", ["b1", "b2"]))
        self.assertEqual(len(labels(self.build(snap, [], handoffs=[{"bots": ["b1", "b3"]}]), "30d-redundancy", "overlap")), 1)
        # No handoff list: the exclusion cannot be checked, so nothing is flagged.
        m = self.build(snap, [])
        self.assertEqual(labels(m, "30d-redundancy", "overlap"), [])
        self.assertEqual([c["reason"] for c in checked(m, "30d-redundancy", "overlap")], ["handoff_unverifiable"])
        self.assertEqual(m["redundancy"]["handoff_source"], "unavailable")

    def test_coverage_under_80_percent_is_low_coverage(self):
        snap = mksnap([sitem("i1", "in_progress")])
        low = self.build(snap, [rec(2, "b1", "i1", 790), rec(3, None, None, 210)])
        p = low["periods"]["7d"]
        self.assertEqual(p["coverage"]["pct"], 79.0)
        self.assertTrue(p["low_coverage"])
        edge = self.build(snap, [rec(2, "b1", "i1", 800), rec(3, None, None, 200)])["periods"]["7d"]
        self.assertEqual(edge["coverage"]["pct"], 80.0)
        self.assertFalse(edge["low_coverage"])
        strict = self.build(snap, [rec(2, "b1", "i1", 800), rec(3, None, None, 200)], conf(coverage_min_pct=90))
        self.assertTrue(strict["periods"]["7d"]["low_coverage"])

    def test_done_without_evidence_exclusions(self):
        d = sitem("i1", "done", 60, 4, links=[dlink("ctx_d1", 30, 29)])
        wins = {"ctx_d1": window("b1", "i1", 30, 29, WT_A)}

        def run(events, commits):
            return self.build(mksnap([d], events=events), [], windows=wins, commits=commits)["periods"]["7d"]

        p = run({"i1": [evt(4, to="done", actor="owner")]}, Commits())
        self.assertEqual((p["labels"], [c["reason"] for c in p["checked_not_flagged"]]), ([], ["closed_by_owner"]))
        p = run({}, Commits())                                           # closed items have no events: the closer is unknown
        self.assertEqual((p["labels"], [c["reason"] for c in p["checked_not_flagged"]]), ([], ["closer_unverifiable"]))
        p = run({"i1": [evt(4, to="done", actor="bot")]}, Commits({WT_A: 2}))
        self.assertEqual((p["labels"], [c["reason"] for c in p["checked_not_flagged"]]), ([], ["commits_found"]))
        p = run({"i1": [evt(4, to="done", actor="bot")]}, None)
        self.assertEqual((p["labels"], [c["reason"] for c in p["checked_not_flagged"]]), ([], ["git_unavailable"]))

    def test_cost_no_delivery_exclusions(self):
        recs = [rec(24 * 20, "b1", "i1", 4000)]

        def run(items, config=None, created=200, **kw):
            m = self.build(mksnap(items, created=created), recs, config, **kw)
            return labels(m, "30d-redundancy", "cost_no_delivery"), [c["reason"] for c in checked(m, "30d-redundancy", "cost_no_delivery")], m

        working = sitem("i1", "in_progress", 300)
        self.assertEqual(run([working])[:2][0][0]["label"], "cost_no_delivery")
        got, why, m = run([working, sitem("n1", "needs_you", 5)])             # an item waits on the owner
        self.assertEqual((got, why), ([], ["waiting_on_you"]))
        self.assertEqual(checked(m, "30d-redundancy")[0]["waiting_items"], 1)
        self.assertEqual(run([working], conf(roles={"Atlas": "research"}))[:2], ([], ["role_research"]))
        self.assertEqual(run([working], created=10)[:2], ([], ["bot_new"]))
        self.assertEqual(run([working], created=None)[:2], ([], ["bot_age_unverifiable"]))
        # The closed-item list reaches back 15 days: a delivery in days 16-30 would be invisible.
        self.assertEqual(run([working], closed_item_days=source.CLOSED_ITEM_DAYS)[:2], ([], ["delivery_history_incomplete"]))
        self.assertEqual(run([working], read_days=7)[:2], ([], ["spend_history_incomplete"]))

    def test_waiting_on_you_amount_is_shown(self):
        recs = [rec(24 * 20, "b1", "i1", 4000), rec(24 * 10, "b1", "n1", 1000)]
        snap = mksnap([sitem("i1", "in_progress", 300), sitem("n1", "needs_you", 50)], created=200)
        m = self.build(snap, recs)
        [why] = checked(m, "30d-redundancy", "cost_no_delivery")
        self.assertAlmostEqual(why["waiting_on_you_cost"], 0.01, places=6)


# ---------------------------------------------------------------- "cannot tell" is never "clean" (review round 1)

class CannotTellTests(SpendCase):
    def test_a_waiting_item_has_no_events_so_its_spend_is_progress_unknown(self):
        snap = mksnap([sitem("w1", "waiting", 60)])                   # the source reads no events for it
        m = self.build(snap, [rec(5, "b1", "w1", 800)])
        p = m["periods"]["7d"]
        self.assertEqual(p["buckets"]["progress_unknown"]["total_tokens"], 800)
        self.assertEqual(p["buckets"]["progress_unknown"]["waste"], "unknown")
        self.assertEqual(p["buckets"]["in_progress_no_progress"]["total_tokens"], 0)
        self.assertEqual(p["waste"]["candidate_tokens"], 0)
        self.assertEqual((p["waste"]["unknown_tokens"], p["waste"]["unknown_cost"]), (800, 0.008))
        self.assertIn("progress_unknown", p["waste"]["unknown_buckets"])

    def test_a_failed_events_fetch_leaves_the_item_without_events(self):
        item = sitem("i1", "in_progress", 100, links=[dlink("ctx_a1", 30, 29), dlink("ctx_a2", 20, 19), dlink("ctx_a3", 10, 9)])
        calls = []

        def run(*args):
            calls.append(args)
            raise source.OrcaError("could not read")

        logged = []
        events, refs = source._events(run, {"event_cache": None}, {"b1": [item]}, logged.append)
        self.assertEqual((events, refs), ({}, {}))        # not {"i1": []}
        self.assertEqual(len(logged), 1)
        # Through the model: the money is not "no progress", and evidence (c) is not met by missing data.
        snap, recs, wins = busy_scenario()
        snap["events"] = events
        m = self.build(snap, recs, windows=wins, commits=Commits())
        self.assertEqual(labels(m, "7d", "busy_no_progress"), [])
        self.assertEqual({c["reason"] for c in checked(m, "7d", "busy_no_progress")}, {"events_unavailable"})
        self.assertEqual(m["periods"]["7d"]["buckets"]["in_progress_no_progress"]["total_tokens"], 0)
        self.assertEqual(m["periods"]["7d"]["buckets"]["progress_unknown"]["total_tokens"], 61000)
        self.assertEqual(m["periods"]["7d"]["waste"]["candidate_tokens"], 0)

    def test_a_pr_or_url_link_with_no_time_may_be_new(self):
        events = {"i1": [evt(100, "made")]}
        for link in (pr_link("o/r#1", "open"), {"kind": "url", "ref": "https://example.invalid/x"}):
            m = self.build(mksnap([sitem("i1", "in_progress", 60, links=[link])], events=events), [rec(5, "b1", "i1", 700)])
            b = m["periods"]["7d"]["buckets"]
            self.assertEqual((b["progress_unknown"]["total_tokens"], b["in_progress_no_progress"]["total_tokens"]), (700, 0))
        # A link whose time is known and before the period is not new: now it is "no progress".
        old = dlink("ctx_1", 24 * 20, 24 * 20 - 1, pr={"ref": "o/r#1", "state": "open"})
        b = self.build(mksnap([sitem("i1", "in_progress", 600, links=[old])], events=events),
                       [rec(5, "b1", "i1", 700)])["periods"]["7d"]["buckets"]
        self.assertEqual((b["in_progress_no_progress"]["total_tokens"], b["progress_unknown"]["total_tokens"]), (700, 0))
        # ...and one inside the period is progress.
        new = dlink("ctx_1", 20, 19, pr={"ref": "o/r#1", "state": "open"})
        b = self.build(mksnap([sitem("i1", "in_progress", 600, links=[new])], events=events),
                       [rec(5, "b1", "i1", 700)])["periods"]["7d"]["buckets"]
        self.assertEqual(b["in_progress_with_progress"]["total_tokens"], 700)

    def test_no_work_needs_30_days_of_what_it_looks_at(self):
        snap = mksnap([], [], created=200)

        def reasons(**kw):
            m = self.build(snap, [], **kw)
            return labels(m, "30d-redundancy", "no_work"), sorted({c["reason"] for c in checked(m, "30d-redundancy", "no_work")}), m

        # the real defaults: closed tasks 15 days, runs 7 days
        got, why, m = reasons(closed_item_days=None, runs_days=None)
        self.assertEqual((got, why), ([], ["delivery_history_incomplete"]))
        self.assertEqual(m["labels_status"]["no_work"], "not_evaluated:delivery_history_incomplete")
        self.assertEqual(reasons(closed_item_days=30, runs_days=None)[:2], ([], ["runs_history_incomplete"]))
        self.assertEqual(reasons(read_days=7)[:2], ([], ["spend_history_incomplete"]))
        self.assertEqual(len(reasons()[0]), 2)                              # 30 days of everything: both idle
        # an unknown bot age does not justify it
        no_age = self.build(mksnap([], [], created=None), [])
        self.assertEqual(labels(no_age, "30d-redundancy", "no_work"), [])
        self.assertEqual({c["reason"] for c in checked(no_age, "30d-redundancy", "no_work")}, {"bot_age_unverifiable"})

    def test_a_bot_that_spent_only_unpriced_tokens_is_not_idle(self):
        snap = mksnap([], [], created=200)
        m = self.build(snap, [rec(24 * 10, "b2", None, tokens=[5000, 0, 0, 0, 0], model="not-in-table", dispatch="ctx_x")])
        self.assertEqual([l["bot"] for l in labels(m, "30d-redundancy", "no_work")], ["b1"])
        [lab] = labels(m, "30d-redundancy", "cost_no_delivery")        # tokens decide "has spent", not priced cost
        self.assertEqual((lab["bot"], lab["cost"], lab["tokens"], lab["unpriced_tokens"]), ("b2", 0.0, 5000, 5000))

    def test_who_closed_it_is_unknown_so_the_canceled_split_is_not_evaluated(self):
        snap = mksnap([sitem("c1", "canceled", 60, 4), sitem("d1", "done", 60, 4)])
        m = self.build(snap, [rec(10, "b1", "c1", 500), rec(10, "b1", "d1", 100)])
        p = m["periods"]["7d"]
        for name in ("canceled_by_bot", "direction_changed"):
            self.assertEqual((p["buckets"][name]["status"], p["buckets"][name]["reason"]),
                             ("not_evaluated", "closer_events_unavailable"), name)
        self.assertNotIn("canceled_by_bot", p["waste"]["candidate_buckets"])
        self.assertEqual(p["waste"]["not_evaluated"], ["spinning", "canceled_by_bot", "direction_changed"])
        self.assertEqual(p["buckets"]["canceled_unknown"]["total_tokens"], 500)
        self.assertEqual((p["waste"]["unknown_tokens"], p["waste"]["unknown_cost"]), (500, 0.005))
        self.assertEqual(m["labels_status"]["canceled_split"], "not_evaluated:closer_events_unavailable")
        self.assertEqual(m["labels_status"]["done_without_evidence"], "not_evaluated:closer_events_unavailable")
        # with events for a closed item the split is evaluated again
        snap["events"] = {"c1": [evt(4, to="canceled", actor="bot")]}
        m = self.build(snap, [rec(10, "b1", "c1", 500)])
        self.assertEqual(m["periods"]["7d"]["buckets"]["canceled_by_bot"]["status"], "evaluated")
        self.assertEqual(m["labels_status"]["canceled_split"], "evaluated")

    def test_unpriced_tokens_are_on_every_row_that_has_a_cost(self):
        snap = mksnap([sitem("i1", "in_progress", 60)], events={"i1": []})
        recs = [rec(5, "b1", "i1", tokens=[1000, 0, 0, 0, 0]), rec(6, "b1", "i1", tokens=[9000, 0, 0, 0, 0], model="not-in-table")]
        p = self.build(snap, recs)["periods"]["7d"]
        self.assertEqual(p["items"][0]["unpriced_tokens"], 9000)
        self.assertEqual(p["bots"]["b1"]["buckets"]["in_progress_no_progress"]["unpriced_tokens"], 9000)
        self.assertEqual(p["waste"]["candidate_tokens"], 10000)
        self.assertEqual(p["bots"]["b1"]["spend"]["unpriced_tokens"], 9000)
        # labels and checked entries carry it too
        snap, recs, wins = busy_scenario()
        recs[0] = rec(29, "b1", "i1", tokens=[0, 20000, 0, 0, 0], model="not-in-table", dispatch="ctx_a1")
        m = self.build(snap, recs, windows=wins, commits=Commits())
        for lab in m["periods"]["7d"]["labels"] + m["periods"]["7d"]["checked_not_flagged"] + m["redundancy"]["labels"]:
            if "cost" in lab:
                self.assertIn("unpriced_tokens", lab, lab)

    def test_a_snooze_left_on_a_closed_item_means_nothing(self):
        snap = mksnap([sitem("d1", "done", 60, 4, snoozedUntil=NOW + D), sitem("c1", "canceled", 60, 4, snoozedUntil=NOW + D)])
        b = self.build(snap, [rec(10, "b1", "d1", 500), rec(10, "b1", "c1", 300)])["periods"]["7d"]["buckets"]
        self.assertEqual(b["waiting_on_you"]["total_tokens"], 0)
        self.assertEqual(b["done_without_evidence"]["total_tokens"], 500)
        self.assertEqual(b["canceled_unknown"]["total_tokens"], 300)

    def test_delivered_bucket_agrees_with_the_delivery_count(self):
        # Finished 20 days ago with a PR; a message 3 days ago still lands on it.
        snap = mksnap([sitem("d1", "done", 24 * 30, 24 * 20, links=[pr_link("o/r#1", "merged")])])
        m = self.build(snap, [rec(24 * 3, "b1", "d1", 500)])
        week, month = m["periods"]["7d"], m["periods"]["30d"]
        self.assertEqual((week["delivery"]["delivered"], week["buckets"]["delivered"]["total_tokens"]), (0, 0))
        self.assertEqual(week["buckets"]["progress_unknown"]["total_tokens"], 500)
        self.assertEqual((month["delivery"]["delivered"], month["buckets"]["delivered"]["total_tokens"]), (1, 500))
        for p in m["periods"].values():
            self.assertEqual(p["buckets"]["delivered"]["total_tokens"] > 0, p["delivery"]["delivered"] > 0)

    def test_labels_status_names_every_label_and_why_not(self):
        snap, recs, wins = busy_scenario()
        full = self.build(snap, recs, windows=wins, commits=Commits(), spin=[], handoffs=[],
                          closed_item_days=30, runs_days=30)
        # A bot's age is unknown here, so the two 30-day labels that need it cannot be evaluated.
        self.assertEqual(full["labels_status"], {
            "busy_no_progress": "evaluated", "done_without_evidence": "evaluated", "overlap": "evaluated",
            "spinning": "evaluated", "canceled_split": "evaluated",
            "cost_no_delivery": "not_evaluated:bot_age_unverifiable", "no_work": "not_evaluated:bot_age_unverifiable"})
        snap["bots"][0]["createdAt"] = NOW - 90 * D
        self.assertEqual(self.build(snap, recs, windows=wins, commits=Commits(), spin=[], handoffs=[])["labels_status"]["no_work"],
                         "evaluated")
        bare = self.build(snap, recs, closed_item_days=None, runs_days=None)
        self.assertEqual(bare["labels_status"], {
            "busy_no_progress": "not_evaluated:git_source_unavailable",
            "done_without_evidence": "not_evaluated:git_source_unavailable",
            "cost_no_delivery": "not_evaluated:delivery_history_incomplete",
            "overlap": "not_evaluated:handoff_source_unavailable",
            "no_work": "not_evaluated:delivery_history_incomplete",
            "spinning": "not_evaluated:spin_source_unavailable", "canceled_split": "evaluated"})

    def test_a_snapshot_shaped_like_the_real_source_never_reads_unknown_as_clean(self):
        # Events only for open Planned / In progress items, links with no time, no handoff list, the real
        # list lengths (closed tasks 15 days, runs 7 days), no bot age, no spin source.
        loop = sitem("i1", "in_progress", 100, links=[dlink("ctx_a1", 30, 29), dlink("ctx_a2", 20, 19), dlink("ctx_a3", 10, 9),
                                                      pr_link("o/r#7", "open")])
        snap = mksnap([loop, sitem("i3", "in_progress", 100), sitem("w1", "waiting", 100), sitem("d1", "done", 60, 4),
                       sitem("c1", "canceled", 60, 4)],
                      [sitem("i2", "in_progress", 100, links=[pr_link("o/r#7", "open")])],
                      events={"i1": [evt(100, "made")], "i3": [evt(100, "made")], "i2": [evt(100, "made")]})
        recs = [rec(29, "b1", "i1", 20000, "ctx_a1"), rec(19, "b1", "i1", 20000, "ctx_a2"), rec(9, "b1", "i1", 20000, "ctx_a3"),
                rec(8, "b1", "w1", 3000), rec(8, "b1", "d1", 100), rec(8, "b1", "c1", 200), rec(8, "b2", "i2", 900),
                rec(8, "b1", "i3", 50)]
        wins = {f"ctx_a{k}": window("b1", "i1", 30, 29, WT_A) for k in (1, 2, 3)}
        commits = Commits()
        m = spend.build(snap, conf(), recs, wins, now=NOW, commits=commits)
        self.assertEqual(m["labels_status"], {
            "busy_no_progress": "evaluated", "done_without_evidence": "not_evaluated:closer_events_unavailable",
            "cost_no_delivery": "not_evaluated:delivery_history_incomplete",
            "overlap": "not_evaluated:handoff_source_unavailable",
            "no_work": "not_evaluated:delivery_history_incomplete", "spinning": "not_evaluated:spin_source_unavailable",
            "canceled_split": "not_evaluated:closer_events_unavailable"})
        # Nothing was raised for any label that could not be evaluated, and nothing is waste "candidate"
        # just because it could not be told.
        self.assertEqual(m["redundancy"]["labels"], [])
        for key, p in m["periods"].items():
            self.assertEqual([l["label"] for l in p["labels"]], [], key)
        week = m["periods"]["7d"]
        b = week["buckets"]
        self.assertEqual(b["progress_unknown"]["total_tokens"], 60000 + 3000 + 900)  # PR links with no time; waiting has no events
        self.assertEqual(b["in_progress_no_progress"]["total_tokens"], 50)            # i3: events known, nothing moved
        self.assertEqual(b["canceled_unknown"]["total_tokens"], 200)
        self.assertEqual(week["waste"]["candidate_tokens"], 50)
        self.assertEqual(week["waste"]["unknown_tokens"], 60000 + 3000 + 900 + 200)
        reasons = {(c["label"], c["reason"]) for c in m["redundancy"]["checked_not_flagged"]}
        self.assertIn(("overlap", "handoff_unverifiable"), reasons)
        self.assertEqual({c["reason"] for c in week["checked_not_flagged"]}, {"closer_unverifiable", "link_time_unknown"})


# ---------------------------------------------------------------- guardrails

class GuardrailTests(SpendCase):
    def test_no_scores_ranks_or_text_in_the_model(self):
        snap, recs, wins = busy_scenario()
        m = self.build(snap, recs, windows=wins, commits=Commits(), handoffs=[])
        dumped = json.dumps(m)

        def keys(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    yield k
                    yield from keys(v)
            elif isinstance(obj, list):
                for v in obj:
                    yield from keys(v)

        bad = [k for k in keys(m) if any(w in k.lower() for w in ("score", "rank", "grade", "title", "text"))]
        self.assertEqual(bad, [])
        self.assertNotIn("Task i1", dumped)

    def test_the_model_makes_no_calls_of_its_own(self):
        snap, recs, wins = busy_scenario()
        boom = mock.Mock(side_effect=AssertionError("ran a command or opened a file"))
        with mock.patch.object(subprocess, "run", boom), mock.patch("builtins.open", boom):
            self.build(snap, recs, windows=wins)           # no git source: git is never started
        boom.assert_not_called()

    def test_bad_thresholds_fall_back(self):
        snap, recs, wins = busy_scenario()
        m = self.build(snap, recs, conf(busy_cost_multiple="x", busy_dispatches="x", coverage_min_pct=None, busy_cost_amount=True),
                       windows=wins, commits=Commits())
        self.assertEqual(m["thresholds"], {"busy_cost_multiple": 2, "busy_cost_amount": None, "busy_dispatches": 3,
                                           "coverage_min_pct": 80})
        # A count is a whole number of at least 1, like the spinning ones; 0.5 must not empty the dispatch list.
        for bad in (0.5, 0, -2):
            m = self.build(snap, recs, conf(busy_dispatches=bad), windows=wins, commits=Commits())
            self.assertEqual(m["status"], "ok")
            self.assertEqual(m["thresholds"]["busy_dispatches"], 1)
        lone = mksnap([sitem("i9", "in_progress", 100)], events={"i9": []})
        m = self.build(lone, [rec(5, "b1", "i9", 90000)], conf(busy_dispatches=0.5, busy_cost_amount=0.01), commits=Commits())
        self.assertEqual(m["status"], "ok")        # spend and no dispatch link at all: no IndexError

    def test_defaults_are_listed_in_the_config(self):
        th = config_mod.DEFAULTS["thresholds"]
        for key, value in (("busy_cost_multiple", 2), ("busy_cost_amount", None), ("busy_dispatches", 3), ("coverage_min_pct", 80)):
            self.assertEqual(th[key], value)


# ---------------------------------------------------------------- config: bot roles

class RoleConfigTests(unittest.TestCase):
    def test_bots_may_be_names_or_objects_with_a_role(self):
        c = {"bots": ["Atlas", {"name": "Lyra", "role": " Research "}, {"name": "Orion"}, {"role": "x"}, 5]}
        self.assertEqual(config_mod.bot_entries(c), [("Atlas", None), ("Lyra", "research"), ("Orion", None)])
        self.assertEqual(config_mod.bot_roles(c), {"Lyra": "research"})
        self.assertIsNone(config_mod.bot_entries({"bots": None}))

    def test_collect_reads_names_from_both_forms(self):
        listed = {"bots": [{"id": "b1", "name": "Atlas"}, {"id": "b2", "name": "Lyra"}, {"id": "b3", "name": "Orion"}]}

        def run(*args):
            return listed if args[:2] == ("bot", "list") else {}

        c = conf()
        c["bots"] = ["Atlas", {"name": "Lyra", "role": "research"}]
        c["event_cache"] = None
        with mock.patch.object(source, "_runner", return_value=run), mock.patch.object(source, "_items_for", return_value=[]), \
                mock.patch.object(source, "_paged", return_value=[]):
            snap = source.collect(c, now=NOW)
        self.assertEqual([b["name"] for b in snap["bots"]], ["Atlas", "Lyra"])
        c["bots"] = None
        with mock.patch.object(source, "_runner", return_value=run), mock.patch.object(source, "_items_for", return_value=[]), \
                mock.patch.object(source, "_paged", return_value=[]):
            self.assertEqual(len(source.collect(c, now=NOW)["bots"]), 3)


# ---------------------------------------------------------------- git (a real throwaway repository)

@unittest.skipUnless(shutil.which("git"), "git is not installed")
class GitCommitsTests(unittest.TestCase):
    def test_counts_commits_in_a_window_and_says_none_when_it_cannot(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            env = {**os.environ, "HOME": tmp, "USERPROFILE": tmp, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}

            def git(*args, when=None):
                e = dict(env)
                if when:
                    e.update(GIT_AUTHOR_DATE=f"{when} +0000", GIT_COMMITTER_DATE=f"{when} +0000")
                # The identity comes from the environment (no address is written in this file).
                e.update(GIT_AUTHOR_NAME="fx", GIT_COMMITTER_NAME="fx", GIT_AUTHOR_EMAIL="fx" + chr(64) + "fx",
                         GIT_COMMITTER_EMAIL="fx" + chr(64) + "fx")
                subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=repo, env=e, check=True, capture_output=True)

            git("init", "-q")
            for n, stamp in enumerate((1_900_000_000, 1_900_100_000, 1_900_200_000)):
                git("commit", "-q", "--allow-empty", "-m", f"c{n}", when=stamp)
            with mock.patch.dict(os.environ, env):
                self.assertEqual(spend.git_commits(repo, 1_900_050_000_000, 1_900_250_000_000), 2)
                self.assertEqual(spend.git_commits(repo, 1_900_300_000_000, 1_900_400_000_000), 0)
                self.assertIsNone(spend.git_commits(os.path.join(tmp, "missing"), 0, 10**13))
                self.assertIsNone(spend.git_commits(tmp, 0, 10**13))        # a folder that is not a repository
                self.assertIsNone(spend.git_commits(None, 0, 10**13))


# ---------------------------------------------------------------- on the usage fixture

class FixtureTests(UsageCase):
    """The M-1 attribution on demo/usage/, then the spend model on top of it."""

    def setUp(self):
        super().setUp()
        # The fixture's items have no times: give them ones, as `bot item list` would.
        day = FIXTURE_NOW - 24 * H
        for items in self.snap["items"].values():
            for it in items:
                it.setdefault("createdAt", day - D)
                if it["status"] == "done":
                    it["closedAt"] = day + 17 * H
        self.keep = {}

    def spend(self, **kw):
        cfg_ = self.cfg(prices=FIXTURE_PRICES)
        model = usage.build(self.snap, cfg_, now=FIXTURE_NOW, run=FakeOrca(self.public), keep=self.keep)
        return model, spend.from_usage(self.snap, cfg_, self.keep, model, **kw)

    def test_buckets_add_up_to_the_attributed_cost_on_the_fixture(self):
        model, m = self.spend()
        self.assertEqual(m["status"], "ok")
        rows = []
        for key, p in m["periods"].items():
            u = model["periods"][key]
            self.assertEqual(p["total"]["total_tokens"], u["total"]["total_tokens"])
            self.assertEqual(p["attributed"]["total_tokens"], u["attributed"]["total_tokens"])
            self.assertAlmostEqual(p["attributed"]["cost"], u["attributed"]["cost"], places=6)
            self.assertEqual(sum(b["total_tokens"] for b in p["buckets"].values()), u["attributed"]["total_tokens"])
            self.assertAlmostEqual(sum(b["cost"] for b in p["buckets"].values()), u["attributed"]["cost"], places=5)
            self.assertEqual(p["coverage"]["pct"], u["coverage"]["pct"])
            rows.append((key, {n: b["total_tokens"] for n, b in p["buckets"].items() if b["total_tokens"]}))
        self.assertEqual(sorted(m["periods"]), ["30d", "7d"])
        # What the fixture's items say: Atlas and Juno's done items have nothing to check, the rest is still open.
        week = m["periods"]["7d"]["buckets"]
        self.assertEqual(week["done_without_evidence"]["total_tokens"], 4299 + 3300)
        # The fixture's open items come with no events: whether they moved is unknown, not "no progress".
        self.assertEqual(week["in_progress_no_progress"]["total_tokens"], 0)
        self.assertEqual(week["progress_unknown"]["total_tokens"], 13310 + 2000)
        self.assertEqual(rows[0][1], rows[1][1])        # the whole fixture sits inside 7 days
        self.assertEqual(m["periods"]["7d"]["unattributed"]["total_tokens"], 22 + 550 + 440 + 77)

    def test_low_coverage_on_the_fixture_and_a_missing_price_table(self):
        _model, m = self.spend()
        week = m["periods"]["7d"]
        self.assertEqual(week["coverage"]["pct"], round(100.0 * (23998 - 1089) / 23998, 1))
        self.assertFalse(week["low_coverage"])
        cfg_ = self.cfg(prices=None)
        model = usage.build(self.snap, cfg_, now=FIXTURE_NOW, run=FakeOrca(self.public), keep=self.keep)
        bare = spend.from_usage(self.snap, cfg_, self.keep, model)
        self.assertIsNone(bare["periods"]["7d"]["total"]["cost"])
        self.assertEqual(bare["periods"]["7d"]["total"]["total_tokens"], 23998)

    def test_no_message_text_reaches_the_spend_model(self):
        build_internal_dbs(self.orca)
        cfg_ = self.cfg(internal=True, prices=FIXTURE_PRICES)
        model = usage.build(self.snap, cfg_, now=FIXTURE_NOW, run=FakeOrca(self.public), keep=self.keep)
        m = spend.from_usage(self.snap, cfg_, self.keep, model)
        self.assertEqual(m["status"], "ok")
        dumped = json.dumps(m)
        self.assertNotIn(SENTINEL, dumped)
        self.assertNotIn("Fixture task", dumped)
        self.assertFalse(any(k in self.keep for k in ("text", "content")))

    def test_off_when_usage_is_off_or_failed(self):
        cfg_ = self.cfg()
        cfg_["usage"]["enabled"] = False
        model = usage.build(self.snap, cfg_, now=FIXTURE_NOW, run=FakeOrca(self.public), keep=self.keep)
        self.assertEqual(spend.from_usage(self.snap, cfg_, self.keep, model), {"status": "off"})
        self.assertEqual(self.keep, {})
        self.assertEqual(spend.from_usage(self.snap, cfg_, {}, {"status": "error"}), {"status": "error"})
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            out = spend.build_safe(self.snap, cfg_, {"messages": 5}, {"status": "ok", "now": FIXTURE_NOW})
        self.assertEqual(out["status"], "error")
        self.assertIn("warning", err.getvalue())


class MonitorWiringTests(unittest.TestCase):
    def test_demo_mode_carries_spend_off_and_reads_nothing(self):
        args = mock.Mock(demo=True, config=None, fixture=None, dump_snapshot=None, redact=False, lang=None, refresh=None)
        boom = mock.Mock(side_effect=AssertionError("read something"))
        with mock.patch.object(usage, "build", boom), mock.patch.object(spend, "git_commits", boom):
            model = monitor.build_model(args)["model"]
        self.assertEqual(model["spend"], {"status": "demo"})
        self.assertEqual(model["usage"], {"status": "demo"})


if __name__ == "__main__":
    unittest.main()
