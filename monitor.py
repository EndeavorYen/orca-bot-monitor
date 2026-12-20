#!/usr/bin/env python3
"""Local progress monitor for an Orca bot team.

Reads Orca items and automation runs through the Orca CLI (read-only) and
writes one self-contained HTML page with three views: report, office and
timeline.

    python3 monitor.py                      # real data -> out/index.html
    python3 monitor.py --demo               # made-up demo data
    python3 monitor.py --redact             # hide titles and notes for sharing
    python3 monitor.py --serve              # live page on http://127.0.0.1:8765/
"""
import argparse
import copy
import json
import os
import sys

from botmonitor.analyze import analyze
from botmonitor.config import DEFAULTS, load_config
from botmonitor import serve as live_server
from botmonitor.render import render_page, render_waiting_page
from botmonitor.source import OrcaError, collect, load_demo

HERE = os.path.dirname(os.path.abspath(__file__))


def build(args, live=None):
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
    return model, render_page(model, refresh=refresh, demo=args.demo, live=live)


def run_server(args):
    """``--serve``: read Orca only while a page is open, at most once per ``--ttl`` seconds."""
    ttl = max(live_server.MIN_TTL, args.ttl)
    live = {"poll": live_server.POLL_SECONDS, "ttl": ttl}

    def build_page():
        return build(args, live=live)[1]

    try:
        cfg = copy.deepcopy(DEFAULTS) if args.demo and not args.config else load_config(args.config)
    except Exception:
        cfg = copy.deepcopy(DEFAULTS)
    waiting = render_waiting_page(args.lang or cfg.get("language") or "en", cfg.get("title"), live)
    return live_server.serve(build_page, waiting, port=args.port, ttl=ttl, open_browser=not args.no_browser)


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
    live = ap.add_argument_group("live mode")
    live.add_argument("--serve", action="store_true",
                      help="serve a page on 127.0.0.1 that updates itself while open, instead of writing --out")
    live.add_argument("--port", type=int, default=live_server.DEFAULT_PORT,
                      help=f"port for --serve (default: {live_server.DEFAULT_PORT}; a free one if taken)")
    live.add_argument("--ttl", type=int, default=live_server.DEFAULT_TTL,
                      help=f"--serve reads Orca at most once per this many seconds (default: {live_server.DEFAULT_TTL},"
                           f" minimum {live_server.MIN_TTL})")
    live.add_argument("--no-browser", action="store_true", help="with --serve, do not open a browser")
    args = ap.parse_args(argv)
    if args.serve:
        return run_server(args)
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
