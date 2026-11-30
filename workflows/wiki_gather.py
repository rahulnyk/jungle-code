#!/usr/bin/env python3
"""wiki-compile's first step: copies each knowledge.md merged since the last batch, across `repos:`, into the batch's
change folder as gathered/<repo>/<change>.md, for the librarian to fold into pages.

    run: python3 "$JUNGLE_WORKFLOW_DIR/wiki_gather.py"

"Since the last batch" needs no state file: every batch keeps what it gathered in its own change folder, merged into
the wiki with it, so a knowledge.md is new if no changes/*/gathered/ in the wiki has it yet. A knowledge.md with no
page delta (no `###` heading: "Nothing new.") is skipped. With nothing to gather it exits 1, and the run stops; the
next `jungle run <batch>` gathers again. Standard library only; `jungle sync` refreshes the clones and lists them.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    sync = subprocess.run(["jungle", "sync"], capture_output=True, text=True)  # a failed refresh: gather from the clone as it is
    taken = {p.relative_to(p.parents[2]) for p in Path("changes").glob("*/gathered/*/*.md")}  # gathered/<repo>/<change>.md
    batch, got = Path(os.environ["JUNGLE_CHANGE_DIR"]), []
    for clone in [Path(line) for line in sync.stdout.splitlines() if line]:  # the wiki's own has no knowledge.md
        for k in sorted(clone.glob("changes/*/knowledge.md")):
            rel = Path("gathered", clone.name, f"{k.parent.name}.md")
            if rel not in taken and re.search(r"^### ", k.read_text(), re.M):
                (batch / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(k, batch / rel)
                got.append(f"{clone.name}/changes/{k.parent.name}/knowledge.md")
    lines = [f"gathered {g}" for g in got] or ["Nothing new has merged since the last batch. Run this batch again later."]
    print(*lines, *filter(None, [sync.stderr.strip()]), sep="\n")  # the first line is the run's stop reason
    return 0 if got else 1


if __name__ == "__main__":
    sys.exit(main())
