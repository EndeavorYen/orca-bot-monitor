#!/usr/bin/env python3
"""Screenshot each view of a rendered page with headless Chrome/Chromium.

    python3 scripts/screenshots.py out/index.html --out-dir out/shots
    python3 scripts/screenshots.py out/demo.html --out-dir docs --width 1280

Set $CHROME to the browser binary if it is not on PATH. Views: the inbox (the
page itself), history (#history) and office (?view=office). Use --mobile for
a 390 px wide phone layout.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile

NAMES = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "chrome-headless-shell"]


def find_chrome():
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for name in NAMES:
        path = shutil.which(name)
        if path:
            return path
    # Playwright's browser cache, if present.
    cache = os.path.expanduser("~/.cache/ms-playwright")
    hits = sorted(glob.glob(os.path.join(cache, "chromium-*", "chrome-linux*", "chrome")))
    return hits[-1] if hits else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("page")
    ap.add_argument("--out-dir", default="out/shots")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=0, help="0 picks a height per view")
    ap.add_argument("--mobile", action="store_true", help="390 px wide, 2x scale")
    ap.add_argument("--prefix", default="")
    ap.add_argument("--dark", action="store_true", help="force the dark color scheme")
    ap.add_argument("--views", default="inbox,history,office")
    args = ap.parse_args()

    chrome = find_chrome()
    if not chrome:
        sys.exit("No Chrome/Chromium found; set $CHROME.")
    os.makedirs(args.out_dir, exist_ok=True)
    url = "file://" + os.path.abspath(args.page)
    width = 390 if args.mobile else args.width
    default_h = {"inbox": 900, "office": 1100, "history": 820}
    if args.mobile:
        default_h = {"inbox": 1300, "office": 1700, "history": 1100}
    suffix = {"inbox": "", "history": "#history", "office": "?view=office"}
    for view in args.views.split(","):
        height = args.height or default_h.get(view, 1000)
        out = os.path.join(args.out_dir, f"{args.prefix}{view}{'-mobile' if args.mobile else ''}{'-dark' if args.dark else ''}.png")
        with tempfile.TemporaryDirectory() as profile:
            cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                   f"--user-data-dir={profile}", f"--window-size={width},{height}",
                   f"--screenshot={os.path.abspath(out)}", "--virtual-time-budget=1500", "--force-prefers-reduced-motion"]
            if args.mobile:
                cmd.append("--force-device-scale-factor=2")
            if args.dark:
                cmd.append("--force-dark-mode")
                cmd.append("--blink-settings=preferredColorScheme=0")
            cmd.append(url + suffix.get(view, ""))
            subprocess.run(cmd, check=True, capture_output=True, timeout=120)
        print(out)


if __name__ == "__main__":
    main()
