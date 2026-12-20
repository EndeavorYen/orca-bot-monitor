#!/usr/bin/env python3
"""Local progress monitor for an Orca bot team.

Reads Orca items and automation runs through the Orca CLI (read-only) and
writes one self-contained HTML page with three views: report, office and
timeline.

    python3 monitor.py                      # real data -> out/index.html
    python3 monitor.py --demo               # made-up demo data
    python3 monitor.py --redact             # hide titles and notes for sharing
"""
import argparse
import copy
import json
import os
import sys

from botmonitor.analyze import analyze
from botmonitor.config import DEFAULTS, load_config
from botmonitor.render import render_page
from botmonitor.source import OrcaError, collect, load_demo

HERE = os.path.dirname(os.path.abspath(__file__))


def build(args):
    if args.demo:
        # Demo mode never touches Orca or config.local.json unless --config is given.
        cfg = load_config(args.config) if args.config else copy.deepcopy(DEFAULTS)
        snap = load_demo(args.fixture) if args.fixture else load_demo()
        cfg = {**cfg, "title": snap.get("title") or cfg["title"]}
    else:
        cfg = load_config(args.config)
        snap = collect(cfg)
    if args.lang:
        cfg = {**cfg, "language": args.lang}
    if args.dump_snapshot:
        with open(args.dump_snapshot, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, ensure_ascii=False)
    model = analyze(snap, cfg, redact=args.redact)
    refresh = args.refresh if args.refresh is not None else cfg.get("refresh_seconds", 300)
    return model, render_page(model, refresh=refresh, demo=args.demo)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", help="config file (default: config.local.json if present)")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "index.html"), help="output HTML (default: out/index.html)")
    ap.add_argument("--refresh", type=int, default=None, help="auto-reload seconds, 0 disables (default from config: 300)")
    ap.add_argument("--redact", action="store_true", help="replace item titles, notes and schedule names with neutral labels")
    ap.add_argument("--demo", action="store_true", help="render the made-up fixture in demo/ instead of real data")
    ap.add_argument("--fixture", help=argparse.SUPPRESS)
    ap.add_argument("--lang", choices=["en", "zh-TW"], help="page language (default from config: en)")
    ap.add_argument("--dump-snapshot", metavar="PATH", help="also write the raw snapshot JSON (keep it out of git)")
    args = ap.parse_args(argv)
    try:
        model, page = build(args)
    except (OrcaError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(page)
    os.replace(tmp, args.out)
    tot = model["totals"]
    print(f"{args.out}: {tot['bots']} bots, {tot['act']} for you, {tot['warn']} stuck, {tot['info']} fyi")
    return 0


if __name__ == "__main__":
    sys.exit(main())
