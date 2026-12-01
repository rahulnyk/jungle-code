#!/usr/bin/env python3
"""Checks each wiki page the step changed against its type's template: `jungle check <pages> --template wiki/<type>.md`,
where the folder names the type (services/ → service). The test command of a wiki step's gate:

    check: jungle gate --only standards --expect pass --test-cmd 'python3 "$JUNGLE_WORKFLOW_DIR/wiki_pages.py"'

Run inside `jungle gate`, which stages everything first, so `git diff --cached $JUNGLE_BASE` is what the step changed.
Standard library only. It never prompts, never commits, and changes nothing.
"""
import os
import subprocess
import sys
from pathlib import Path

TYPES = ("service", "feature", "decision", "standard", "lesson", "concept")


def main() -> int:
    changed = subprocess.run(["git", "diff", "--cached", "-z", "--no-renames", "--name-only", os.environ.get("JUNGLE_BASE", "HEAD")],
                             capture_output=True, text=True, check=True).stdout.split("\0")
    pages = {}
    for f in changed:
        if f.endswith(".md") and (t := f.split("/")[0].removesuffix("s")) in TYPES and Path(f).is_file() \
                and Path(f).name not in ("index.md", "log.md"):  # OKF's reserved names
            pages.setdefault(t, []).append(f)
    bad = [r.stdout.strip() for t, fs in pages.items()
           if (r := subprocess.run(["jungle", "check", *fs, "--template", f"wiki/{t}.md"], capture_output=True, text=True)).returncode]
    print("\n".join(bad) or f"ok: {sum(map(len, pages.values()))} pages fit their templates")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
