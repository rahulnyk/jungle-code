#!/usr/bin/env python3
"""<What this script checks, in one line, for the person reading the workflow.>

    check: python3 "$JUNGLE_WORKFLOW_DIR/<this file's name>"   # on the step it checks; or `run:` for a step of its own

Copy this file beside the workflow that uses it, rename it for what it checks, and fill in problems(). It follows the
script contract in jungle-design's reference.md (*Scripts*): it runs in the change's worktree, reads what the runner
gives it, prints a report and exits 0 to pass. Standard library only, so any python3 runs it. It never prompts, never
commits, and changes nothing outside the worktree.
"""
import os
import sys
from pathlib import Path

CHANGE_DIR = Path(os.environ["JUNGLE_CHANGE_DIR"])  # changes/<id>: intent.md and the documents the steps wrote
STEP = os.environ["JUNGLE_STEP"]                    # the step being checked, such as `spec` or `build/W1/red`
HERE = Path(os.environ["JUNGLE_WORKFLOW_DIR"])      # this workflow's folder, for files shipped beside it
ITEM = Path(".jungle/out/item.md")                  # the piece of work, when a `for_each` runs one; else missing
IN = Path(os.environ["JUNGLE_IN"])                  # the record of each step before it, as <step path>.yaml, in JSON
OUT = Path(os.environ["JUNGLE_OUT"])                # where it may write its own record, to pass on findings or data
BASE = os.environ["JUNGLE_BASE"]                    # the commit before the step: `git diff BASE` is what it changed


def problems() -> list[str]:
    """What's wrong, one line each, written as what the agent must fix. An empty list passes."""
    found = []
    # For example, a spec must name the files it changes:
    #   spec = (CHANGE_DIR / "spec.md").read_text()
    #   if "src/" not in spec:
    #       found.append("spec.md names no file under src/; say which files the change touches")
    # To run the tests or hold a step to its paths, call `jungle gate` rather than doing it here.
    # To pass findings or data on, write a record (JSON is YAML too) as well as exiting:
    #   OUT.write_text(json.dumps({"status": "done", "summary": "...", "data": {"pieces": 3}}))
    return found


def main() -> int:
    found = problems()
    print("\n".join(found) or "ok")  # the report: the agent gets it on its next round (the last 4,000 characters)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
