#!/usr/bin/env python3
"""Local progress monitor for an Orca bot team.

Reads Orca items and automation runs through the Orca CLI (read-only) and
writes one self-contained HTML page (an inbox of what needs you, with the
timeline behind a History link), in English and Chinese (out/index.html in the default language plus
out/index.<other>.html, linked by the switch at the top of the page).

    python3 monitor.py                      # real data -> out/index.html
    python3 monitor.py --demo               # made-up demo data
    python3 monitor.py --redact             # hide titles and notes for sharing
    python3 monitor.py --serve              # live page on http://127.0.0.1:8765/
    python3 monitor.py --spend              # also write the spend statement (spend.html)
    python3 monitor.py --json               # the inbox as JSON (the Orca plugin reads this)
    python3 monitor.py --json --spend       # ... plus the statement's headline, key numbers, worth a look
"""
import argparse
import copy
import json
import os
import secrets
import sys

from botmonitor.analyze import analyze
from botmonitor.config import DEFAULTS, load_config
from botmonitor.i18n import DEFAULT_LANGUAGE, LANGUAGES, PSEUDO, SWITCH_TO, config_language, pick_language
from botmonitor import serve as live_server
from botmonitor import spend, statement, usage
from botmonitor.render import inbox_view, render_page, render_waiting_page
from botmonitor.source import OrcaError, collect, load_demo

HERE = os.path.dirname(os.path.abspath(__file__))
_warned = set()


def warn_once(msg):
    """Print a config warning once per process: --serve builds again on every refresh."""
    if msg not in _warned:
        _warned.add(msg)
        print(msg, file=sys.stderr)


def configured_language(args, cfg):
    """--lang, else the config's ``language`` read leniently ("zh_TW" -> "zh-TW"); unknown -> None with a warning."""
    if args.lang:
        return args.lang
    code, warning = config_language(cfg.get("language"))
    if warning:
        warn_once(warning)
    return code


def load_inputs(args):
    """(config, snapshot). Demo mode never touches Orca or config.local.json unless --config is given."""
    if args.demo:
        cfg = load_config(args.config, warn=warn_once) if args.config else copy.deepcopy(DEFAULTS)
        snap = load_demo(args.fixture) if args.fixture else load_demo()
        cfg = {**cfg, "title": snap.get("title") or cfg["title"]}
    else:
        cfg = load_config(args.config, warn=warn_once)
        snap = collect(cfg)
    return {**cfg, "language": configured_language(args, cfg)}, snap


def build_model(args):
    """Read once and analyze. The result renders in any language (see ``render_for``)."""
    cfg, snap = load_inputs(args)
    if args.dump_snapshot:
        with open(args.dump_snapshot, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, ensure_ascii=False)
    model = analyze(snap, cfg, redact=args.redact)
    # Token usage and cost (data only, no page shows it yet). Demo mode never reads real logs.
    # Spend metrics and labels are built from the same read (also data only). No page shows them yet.
    if args.demo:
        model["usage"], model["spend"] = usage.off("demo"), spend.off("demo")
    else:
        keep = {}
        model["usage"] = usage.build_safe(snap, cfg, log=warn_once, keep=keep)
        model["spend"] = spend.build_safe(snap, cfg, keep, model["usage"], log=warn_once,
                                          commits=spend.git_commits, redact=args.redact,
                                          spin=spend.spin_windows(model, snap),
                                          spin_gaps=spend.spin_gaps(model, snap))
    refresh = args.refresh if args.refresh is not None else cfg.get("refresh_seconds", 300)
    return {"model": model, "refresh": refresh, "configured": cfg.get("language")}


def build_statement(args):
    """The spend statement's page model. Only this view reads what spend needs (``collect(spend=True)``):
    the inbox, the static inbox and ``--json`` keep spend off. Demo mode reads no log and no Orca."""
    if args.demo:
        cfg = load_config(args.config, warn=warn_once) if args.config else copy.deepcopy(DEFAULTS)
        snap = load_demo(args.fixture) if args.fixture else load_demo()
        pm = statement.build_demo(snap, redact=args.redact, title=snap.get("title") or cfg.get("title"))
        view = None
    else:
        cfg = load_config(args.config, warn=warn_once)
        snap = collect(cfg, spend=True)
        view = analyze(snap, cfg, redact=args.redact)
        keep = {}
        usage_model = usage.build_safe(snap, cfg, log=warn_once, keep=keep)
        model = spend.build_safe(snap, cfg, keep, usage_model, log=warn_once, commits=spend.git_commits,
                                 redact=args.redact, spin=spend.spin_windows(view, snap),
                                 spin_gaps=spend.spin_gaps(view, snap))
        pm = statement.page_model(snap, model, usage_model, redact=args.redact, title=cfg.get("title"))
    return {"page": pm, "configured": configured_language(args, cfg), "wording": cfg.get("spend_wording"), "view": view}


STATEMENT_REFRESH = 15   # --serve: while the statement is still collecting, the page asks again this often


def render_statement_for(built, lang, demo=False, live=None, names=None, period=None):
    """The statement page in ``lang``. ``names`` (static mode): the inbox file of each language."""
    pm = built["page"]
    if live:
        if pm["pending"]["total"] or pm["status"] == "waiting":
            refresh = STATEMENT_REFRESH
        elif pm["status"] in ("error", "off"):
            refresh = live_server.STATEMENT_RETRY   # an error or an "off" page tries again by itself
        else:
            refresh = 0
        inbox = "./"
    else:
        inbox, refresh = (names or {}).get(lang) or "index.html", 0
    return statement.render_statement(pm, lang, period=period, demo=demo, links=statement.statement_links(lang, bool(live)),
                                      inbox_href=inbox, live=bool(live), refresh=refresh, wording=built.get("wording"))


def static_names(out, lang):
    """File name of each language's page: ``out`` for ``lang``, ``<stem>.<other>.html`` for the other one."""
    stem, ext = os.path.splitext(os.path.basename(out))
    other = SWITCH_TO[lang]
    return {lang: os.path.basename(out), other: f"{stem}.{other}{ext or '.html'}"}


def render_for(built, lang, demo=False, live=None, names=None, spend=None):
    """One page of a ``build_model`` result. ``names`` (static mode) or ``live`` decides the switch links.
    ``spend``: a ``build_statement`` result from the same run; the bot panels then show its numbers."""
    if live:
        links = {code: f"/{code}/" for code in LANGUAGES if code != lang}
    else:
        links = {code: name for code, name in (names or {}).items() if code != lang}
    return render_page(built["model"], refresh=built["refresh"], demo=demo, live=live, lang=lang, links=links,
                       spend=spend)


def default_language(built):
    return built["configured"] or DEFAULT_LANGUAGE


def build(args, live=None):
    """(model, page) in the default language."""
    built = build_model(args)
    lang = default_language(built)
    names = static_names(getattr(args, "out", None) or "index.html", lang)
    return built["model"], render_for(built, lang, demo=args.demo, live=live, names=names)


def static_pages(args, spend=None):
    """(model, [(path, page), ...]): the default language at ``--out``, the other language beside it.
    ``spend``: the statement built in the same run (``--spend``), for the bot panels."""
    built = build_model(args)
    lang = default_language(built)
    names = static_names(args.out, lang)
    folder = os.path.dirname(os.path.abspath(args.out))
    pages = [(args.out if code == lang else os.path.join(folder, name),
              render_for(built, code, demo=args.demo, names=names, spend=spend))
             for code, name in names.items()]
    return built["model"], pages


def statement_pages(args, built=None):
    """[(path, page)]: the statement beside ``--out``, one file per language the inbox is written in."""
    built = built or build_statement(args)
    lang = built["configured"] or DEFAULT_LANGUAGE
    names = static_names(args.out, lang)
    folder = os.path.dirname(os.path.abspath(args.out))
    return [(os.path.join(folder, statement.static_name(code)), render_statement_for(built, code, demo=args.demo, names=names))
            for code in names]


def run_server(args):
    """``--serve``: read Orca only while a page is open, at most once per ``--ttl`` seconds.

    The cache keeps the analyzed model, not HTML: each language is rendered
    from the same read, so switching language never reads Orca again.
    """
    ttl = max(live_server.MIN_TTL, args.ttl)
    live = {"poll": live_server.POLL_SECONDS, "ttl": ttl}

    try:
        cfg = copy.deepcopy(DEFAULTS) if args.demo and not args.config else load_config(args.config, warn=warn_once)
    except Exception:
        cfg = copy.deepcopy(DEFAULTS)
    configured = configured_language(args, cfg)

    def pick(requested, accept_language, chosen=None):
        return pick_language(requested, configured, accept_language, chosen)

    def waiting(lang):
        return render_waiting_page(lang, cfg.get("title"), live)

    def spend_waiting(lang, error=None):
        pm = statement.waiting_model(cfg.get("title"))
        if error:
            pm["status"] = "error"
        return render_statement_for({"page": pm, "wording": cfg.get("spend_wording")}, lang, live=live)

    # The statement builds on its own thread (it reads more than the inbox): the inbox never waits for it.
    statement_view = {"build": lambda: build_statement(args), "waiting": spend_waiting,
                      "render": lambda built, lang, period: render_statement_for(built, lang, demo=args.demo, live=live,
                                                                                 period=period)}
    return live_server.serve(lambda: build_model(args), waiting, port=args.port, ttl=ttl,
                             open_browser=not args.no_browser,
                             render=lambda built, lang: render_for(built, lang, demo=args.demo, live=live), pick=pick,
                             statement=statement_view)


def json_payload(args):
    """``--json``: {"ok", "inbox"}. With ``--spend`` (opt-in) also "spend", the statement's first three
    sections (``statement.json_view``); the inbox then comes from the statement's read (one read, not
    two). Without ``--spend`` nothing spend-only is read: the same Orca calls as before M-4."""
    if not args.spend:
        return {"ok": True, "inbox": inbox_view(build_model(args)["model"])}
    built = build_statement(args)
    view = built["view"] if built["view"] is not None else build_model(args)["model"]
    return {"ok": True, "inbox": inbox_view(view), "spend": statement.json_view(built["page"], built.get("wording"))}


def print_json(args):
    """``--json``: the inbox as JSON on stdout (UTF-8, whatever the console code page). Errors stay JSON too."""
    out = getattr(sys.stdout, "buffer", None)
    try:
        payload = json_payload(args)
        code = 0
    except (OrcaError, FileNotFoundError) as exc:
        payload, code = {"ok": False, "error": str(exc)}, 2
    except Exception as exc:  # anything else still answers in JSON, so a front end never parses a traceback
        payload, code = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 2
    text = json.dumps(payload, ensure_ascii=False)
    if out is not None:
        out.write(text.encode("utf-8") + b"\n")
        out.flush()
    else:
        print(text)
    return code


def write_atomic(path, text):
    """Write to a temp file in the same folder, then rename: a reader sees the old page or the new one."""
    folder = os.path.dirname(os.path.abspath(path))
    # Not mkstemp: it creates the file 0600. A plain open() respects the umask like any other file.
    tmp = os.path.join(folder, f".{secrets.token_hex(8)}.tmp")
    try:
        with open(tmp, "x", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", help="config file (default: config.local.json if present)")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "index.html"), help="output HTML (default: out/index.html)")
    ap.add_argument("--refresh", type=int, default=None, help="auto-reload seconds, 0 disables (default from config: 300)")
    ap.add_argument("--redact", action="store_true", help="replace item titles, notes and schedule names with neutral labels")
    ap.add_argument("--demo", action="store_true", help="render the made-up fixture in demo/ instead of real data")
    ap.add_argument("--fixture", help=argparse.SUPPRESS)
    ap.add_argument("--lang", choices=[*LANGUAGES, PSEUDO],
                    help="default page language (default from config; else en, and the browser's in --serve)")
    ap.add_argument("--dump-snapshot", metavar="PATH", help="also write the raw snapshot JSON (keep it out of git)")
    ap.add_argument("--spend", action="store_true",
                    help="also write the spend statement (spend.html, spend.zh-TW.html) beside --out; "
                         "it reads more than the inbox (closed tasks for 30 days, token logs). "
                         "With --json: add the statement's headline, key numbers and worth-a-look as \"spend\"")
    ap.add_argument("--json", action="store_true",
                    help="print the inbox (answer and cards, every language) as JSON on stdout; write no page")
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
    if args.json and args.serve:
        ap.error("--json prints once and exits; it cannot be combined with --serve")
    if args.serve:
        return run_server(args)
    if args.json:
        return print_json(args)
    # --spend: the statement is built first, so the inbox's bot panels can show its numbers too.
    spend_built, spend_error = None, None
    if args.spend:
        try:
            spend_built = build_statement(args)
        except (OrcaError, FileNotFoundError) as exc:
            spend_error = exc
    try:
        model, pages = static_pages(args, spend=spend_built)
    except (OrcaError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    for path, page in pages:
        write_atomic(path, page)
    if args.spend:
        try:
            if spend_error is not None:
                raise spend_error
            for path, page in statement_pages(args, spend_built):
                write_atomic(path, page)
                print(f"{path}: spend statement")
        except (OrcaError, FileNotFoundError) as exc:
            print(f"error: the spend statement: {exc}", file=sys.stderr)
            return 2
    tot = model["totals"]
    print(f"{args.out}: {tot['bots']} bots, {tot['act']} for you, {tot['warn']} stuck, {tot['info']} fyi")
    for path, _ in pages[1:]:
        print(f"{path}: other language")
    return 0


if __name__ == "__main__":
    sys.exit(main())
