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
# Only that exact shape is exempt from the email rule: trailer key, a name without "@",
# one angle-bracket address of the form [<numeric id>+]<GitHub username>@users.noreply.github.com
# (username: ASCII alphanumerics and hyphens, 1-39 chars, no leading hyphen), nothing after it,
# in the final paragraph of the message. Every other rule still scans the whole line.
_TRAILER = re.compile(
    r"^(?i:Co-authored-by|Signed-off-by):[ \t]+[^<>@]*"
    r"<(?:[0-9]+\+)?[A-Za-z0-9][A-Za-z0-9-]{0,38}@users\.noreply\.github\.com>[ \t]*$",
    re.A | re.I)
_TRAILER_SHAPE = re.compile(r"^[A-Za-z0-9-]+:[ \t]+\S")


def scan_commit_message(text, denylist=()):
    """Like scan_text, but allow GitHub noreply emails in trailer lines only.

    Everything else (a noreply email in the body, a trailer with any other
    address, hex ids, uuids, tokens, denylist terms, ...) is still reported.
    """
    lines = text.splitlines()
    end = len(lines)
    while end > 0 and not lines[end - 1].strip():
        end -= 1  # trailing blank lines do not count as a paragraph
    start = end
    while start > 0 and lines[start - 1].strip():
        start -= 1
    # The final paragraph is a trailer block only if a blank line precedes it, so
    # start > 0 (a lone paragraph is the subject, never a trailer), and only if every
    # line in it looks like "Key: value" (prose mixed in makes it ordinary body text).
    is_block = start > 0 and all(_TRAILER_SHAPE.match(x) for x in lines[start:end])
    found = []
    for idx, line in enumerate(lines):
        trailer = is_block and start <= idx < end and _TRAILER.match(line)
        for no, kind, what in scan_text(line, denylist):
            if trailer and kind == "email":
                continue  # the pattern guarantees this line's only "@" is the noreply address
            found.append((idx + 1, kind, what))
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
