#!/usr/bin/env python3
"""Checks each wiki page the step changed: against its type's template (`jungle check <pages> --template
wiki/<type>.md`, where the folder names the type: services/ → service), and for words that mark information as
transient, on the lines the step added. The test command of a wiki step's gate:

    check: jungle gate --only standards --expect pass --test-cmd 'python3 "$JUNGLE_WORKFLOW_DIR/../wiki_pages.py"'

Run inside `jungle gate`, which stages everything first, so `git diff --cached $JUNGLE_BASE` is what the step changed.
Standard library only. It never prompts, never commits, and changes nothing.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

TYPES = ("service", "feature", "decision", "standard", "lesson", "concept")
BASE = os.environ.get("JUNGLE_BASE", "HEAD")
# What makes a line transient: status, plans, references to the change and its tickets, and dates. A page that needs
# one of these words can say it another way. Standards' names, such as UTF-8 or SHA-256, aren't tickets.
WORDS = re.compile(r"\b(?:TODO|TBD|FIXME)\b|\bthis (?:PR|change)\b|\bpull request\b|(?<![\w/&])#\d+\b|\bchanges/[\w.-]+"
                   r"|\b\d{4}-\d{2}-\d{2}\b|\b(?:not yet|for now|currently|temporarily|pending|in progress)\b", re.I)
TICKET = re.compile(r"\b(?!(?:UTF|ISO|SHA|AES|RFC|TLS|HTTP|IEEE|PCI|ECMA)-)[A-Z][A-Z0-9]+-\d+\b")  # PAY-123; case matters


def transient(page: str) -> list[str]:
    """A line of report for each line the step added to the page with a transient marker in it."""
    added = [ln[1:] for ln in subprocess.run(["git", "diff", "--cached", "-U0", BASE, "--", page], capture_output=True,
                                              text=True).stdout.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    return [f'{page}: "{m.group()}" marks this as transient; cut it, or say what stays true: {ln.strip()}' for ln in added
            if (m := WORDS.search(ln) or TICKET.search(ln))]


def main() -> int:
    changed = subprocess.run(["git", "diff", "--cached", "-z", "--no-renames", "--name-only", BASE],
                             capture_output=True, text=True, check=True).stdout.split("\0")
    pages = {}
    for f in changed:
        if f.endswith(".md") and (t := f.split("/")[0].removesuffix("s")) in TYPES and Path(f).is_file() \
                and Path(f).name not in ("index.md", "log.md"):  # OKF's reserved names
            pages.setdefault(t, []).append(f)
    bad = [r.stdout.strip() for t, fs in pages.items()
           if (r := subprocess.run(["jungle", "check", *fs, "--template", f"wiki/{t}.md"], capture_output=True, text=True)).returncode]
    bad += [line for fs in pages.values() for f in fs for line in transient(f)]
    print("\n".join(bad) or f"ok: {sum(map(len, pages.values()))} pages fit their templates, with nothing transient")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
