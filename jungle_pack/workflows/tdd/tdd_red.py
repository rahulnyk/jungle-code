"""The tdd example's red check: `jungle gate --only tests --expect fail`, then every AC-n of the piece in
.jungle/out/item.md has a test named with it (`test_ac_3_…`, `AC-3 …`) on the change's branch, and each AC that the
step's added lines name has a failing test. The first time, that's every AC. When a later step's finding sends the
piece back, its tests already pass, and red adds a test that fails for the finding: only that AC must fail.

    check: python3 "$JUNGLE_WORKFLOW_DIR/tdd_red.py"

Standard library only, so any python3 runs it. The runner sets $JUNGLE_WORKFLOW_DIR, this file's folder, for every
`run` and `check` of the workflow.
"""
import os
import re
import subprocess
import sys
from pathlib import Path


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout


def main() -> int:
    gate = subprocess.run(["jungle", "gate", "--only", "tests", "--expect", "fail"], capture_output=True, text=True)
    out = (gate.stdout + gate.stderr).strip()  # the failing test run, when the gate passes
    if gate.returncode:
        print(out)
        return 1
    item = Path(".jungle/out/item.md")
    ids = list(dict.fromkeys(re.findall(r"\bAC-(\d+)\b", item.read_text()))) if item.is_file() else []
    # What changed, as the gate saw it (it stages everything): the files on the change's branch, since the commit before
    # the one that added the intent, leaving out the change folder; and the lines this step added, since $JUNGLE_BASE.
    base = os.environ.get("JUNGLE_BASE", "HEAD")
    adds = git("log", "--diff-filter=A", "--format=%H", "--", f"{os.environ.get('JUNGLE_CHANGE_DIR')}/intent.md").split()
    start = f"{adds[-1]}^" if adds and git("rev-parse", "-q", "--verify", f"{adds[-1]}^") else base
    changed = git("diff", "--cached", "-z", "--no-renames", "--name-only", start, "--", ".", ":(exclude)changes").split("\0")  # not plan.md
    tests = {f: Path(f).read_text(errors="ignore") for f in changed if f and Path(f).is_file()}
    added = "\n".join(ln for ln in git("diff", "--cached", "-U0", "--no-renames", base).splitlines() if ln[:1] == "+" and ln[:4] != "+++ ")
    named = lambda n, s: re.search(rf"(?<![a-z])ac[-_ ]?0*{n}(?!\d)", s, re.I)  # noqa: E731  AC-3, ac_3, test_ac_03
    missing = [f"AC-{n}" for n in ids if not any(named(n, t) for t in tests.values())]
    # ponytail: a test fails if the run prints its name, or prints its file bare (`ERROR tests/x.py`, an import error);
    # `path::test` and `path:12:` are other tests, but Java's `path:[12,8]` and `path:12: error:` are compile errors. Exact for pytest, which prints only failures; run each AC on its
    # own if a runner prints passing tests too.
    failing = lambda n: named(n, out) or any(named(n, t) and re.search(re.escape(f) + r"(?!:(?!\[|\d+: error:))", out) for f, t in tests.items())  # noqa: E731
    passing = [f"AC-{n}" for n in ids if f"AC-{n}" not in missing and named(n, added) and not failing(n)]
    if not missing and not passing:
        print("ok")
        return 0
    print(" ".join([*([f"No test is named with {', '.join(missing)}."] if missing else []),
                    *([f"The tests for {', '.join(passing)} don't fail."] if passing else [])]) + f"\n{out}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
