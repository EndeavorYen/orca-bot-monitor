#!/usr/bin/env python3
"""Fail if tracked files (or commit messages) contain private-looking data.

    python3 scripts/privacy_check.py              # tracked files
    python3 scripts/privacy_check.py --commits    # also every commit message
    python3 scripts/privacy_check.py --staged     # files staged for commit too

Built-in checks: email addresses, home-directory paths, token-shaped strings,
UUIDs, long hex ids and Orca dispatch/message ids. Extra terms come from a
local, git-ignored ``.privacy-denylist`` (one term per line, case-sensitive
substring, ``#`` starts a comment); see ``.privacy-denylist.example``.
Matches are printed masked so the report itself does not leak them.
"""
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Patterns are written so this file does not match itself.
PATTERNS = [
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("home path", re.compile(r"/(?:ho)me/[^\s/]|/(?:Us)ers/[^\s/]|[A-Za-z]:\\(?:Us)ers\\", re.I)),
    ("token", re.compile(
        r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{16,}"
        r"|sk-[A-Za-z0-9_-]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,})")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIV" r"ATE KEY-----")),
    ("uuid", re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)),
    ("hex id", re.compile(r"\b[0-9a-f]{32,}\b", re.I)),
    ("orca id", re.compile(r"\b(?:ctx|msg|task|wf)_[0-9a-f]{10,}\b|orca_session_id:[0-9a-f-]{8,}")),
    # Generic secret: 32+ chars mixing upper, lower and digits, no spaces.
    ("token-like", re.compile(r"(?<![A-Za-z0-9_\-])(?=[A-Za-z0-9_\-]*[A-Z])(?=[A-Za-z0-9_\-]*[a-z])"
                              r"(?=[A-Za-z0-9_\-]*[0-9])[A-Za-z0-9_\-]{32,}(?![A-Za-z0-9_\-])")),
]


def load_denylist(path):
    if not path or not os.path.exists(path):
        return []
    terms = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if line.strip() and not line.lstrip().startswith("#"):
                terms.append(line.strip())
    return terms


def mask(s):
    s = s.strip()
    if len(s) <= 4:
        return s[0] + "*" * (len(s) - 1)
    return s[:2] + "*" * (len(s) - 4) + s[-2:]


def scan_text(text, denylist=()):
    """Return [(line_no, kind, masked_match)] for one text."""
    found = []
    for no, line in enumerate(text.splitlines(), 1):
        for kind, rx in PATTERNS:
            for m in rx.finditer(line):
                found.append((no, kind, mask(m.group(0))))
        for term in denylist:
            if term in line:
                found.append((no, "denylist", mask(term)))
    return found


# Squash merges add a trailer like "Co-authored-by: Name <...>" with a GitHub noreply address.
# Only that exact shape (trailer key, one angle-bracket address, GitHub noreply domain) is
# exempt, and only in the message's last paragraph; see scan_commit_message().
_TRAILER = re.compile(
    r"^(?:Co-authored-by|Signed-off-by):[ \t]+[^<>@]*<([A-Za-z0-9._+-]+@users\.noreply\.github\.com)>[ \t]*$",
    re.I)


def scan_commit_message(text, denylist=()):
    """Like scan_text, but allow GitHub noreply emails in trailer lines only.

    Everything else (a noreply email in the body, a trailer with any other
    address, hex ids, ...) is still reported.
    """
    lines = text.splitlines()
    last_para = len(lines)
    while last_para > 0 and lines[last_para - 1].strip():
        last_para -= 1
    # A trailer block is the final paragraph; the subject line is never a trailer.
    first_trailer = max(last_para, 1)
    found = []
    for no, line in enumerate(lines, 1):
        m = _TRAILER.match(line) if no > first_trailer else None
        if m:
            line = line[:m.start(1)] + "noreply" + line[m.end(1):]
        found.extend((no, kind, what) for _, kind, what in scan_text(line, denylist))
    return found


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout


def tracked_files(staged=False):
    out = _git("ls-files", "-z").split("\0")
    if staged:
        out += _git("diff", "--cached", "--name-only", "-z").split("\0")
    return sorted({p for p in out if p})


def is_binary(data):
    return b"\0" in data[:8192]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Scan tracked files for private data.")
    ap.add_argument("--denylist", default=os.path.join(ROOT, ".privacy-denylist"))
    ap.add_argument("--commits", action="store_true", help="also scan every commit message")
    ap.add_argument("--staged", action="store_true", help="also scan files staged but not yet committed")
    args = ap.parse_args(argv)

    deny = load_denylist(args.denylist)
    problems = 0
    files = tracked_files(args.staged)
    for rel in files:
        path = os.path.join(ROOT, rel)
        for term in deny:
            if term in rel:
                print(f"{rel}: path: denylist: {mask(term)}")
                problems += 1
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as fh:
            data = fh.read()
        if is_binary(data):
            continue
        for no, kind, what in scan_text(data.decode("utf-8", "replace"), deny):
            print(f"{rel}:{no}: {kind}: {what}")
            problems += 1

    commits = 0
    if args.commits:
        try:
            log = _git("log", "--format=%H%x00%B%x1e")
        except subprocess.CalledProcessError:
            log = ""  # no commits yet
        for entry in filter(None, (x.strip() for x in log.split("\x1e"))):
            sha, _, body = entry.partition("\0")
            commits += 1
            for no, kind, what in scan_commit_message(body, deny):
                print(f"commit {sha[:10]} message line {no}: {kind}: {what}")
                problems += 1

    scope = f"{len(files)} files" + (f", {commits} commit messages" if args.commits else "")
    extra = f", {len(deny)} denylist terms" if deny else ", no local denylist"
    if problems:
        print(f"privacy check FAILED: {problems} finding(s) in {scope}{extra}")
        return 1
    print(f"privacy check passed: {scope}{extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
