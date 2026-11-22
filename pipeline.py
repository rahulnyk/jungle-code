"""Akela, the pack leader: red → green → review, looped until the reviewer has no blockers.

    uv run python pipeline.py <repo> "<task>" [--src src] [--tests tests]
        [--test-cmd "python -m pytest -q"] [--model dev_green=claude-sonnet-5-5]
"""
import argparse
import asyncio
import json
import re
import shlex
import subprocess
from dataclasses import replace
from pathlib import Path

import roles

MAX_ROUNDS = 3
WORK = Path(__file__).parent / "work"


class GateError(Exception):
    pass


def git(cwd, *args) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def commit(cwd, msg):
    git(cwd, "-c", "user.name=agent-harness", "-c", "user.email=agent-harness@localhost", "commit", "-qm", msg)


def gate_scope(cwd, allowed: list[str], phase: str) -> list[str]:
    git(cwd, "add", "-A")
    files = git(cwd, "diff", "--cached", "--name-only").splitlines()
    if not files:
        raise GateError(f"{phase}: agent changed nothing")
    bad = [f for f in files if not roles.in_scope(f, allowed)]
    if bad:
        raise GateError(f"{phase}: files outside {allowed}: {bad}")
    return files


def run_tests(cwd, test_cmd: str) -> tuple[bool, str]:
    p = subprocess.run(shlex.split(test_cmd), cwd=cwd, capture_output=True, text=True)
    return p.returncode == 0, (p.stdout + p.stderr)[-4000:]


def make_worktree(repo, task, work_dir) -> tuple[Path, str]:
    slug = re.sub(r"[^a-z0-9]+", "-", task.lower()).strip("-")[:40] or "task"
    branch, wt = f"agent/{slug}", Path(work_dir) / slug
    git(repo, "worktree", "add", "-q", "-b", branch, str(wt))
    return wt, branch


async def build(repo, task, src="src", tests="tests", test_cmd="python -m pytest -q",
                run=roles.run_role, work_dir=WORK) -> dict:
    wt, branch = make_worktree(repo, task, work_dir)
    base = git(wt, "rev-parse", "HEAD")
    cost: dict[str, float] = {}

    async def role(name, prompt, writable=None):
        r = await run(name, prompt, str(wt), writable)
        cost[name] = cost.get(name, 0.0) + r.cost_usd
        return r.output

    def result(status, **extra):
        return {"status": status, "branch": branch, "worktree": str(wt),
                "cost_usd": {k: round(v, 4) for k, v in cost.items()}, **extra}

    # RED: tests only, and they must fail.
    await role("dev_red", f"Task: {task}\nWrite failing tests for this task under {tests}/ only.", [tests])
    test_files = gate_scope(wt, [tests], "red")
    passed, out = run_tests(wt, test_cmd)
    if passed:
        raise GateError("red: the new tests already pass, so they don't test the task")
    commit(wt, f"test: {task}")

    # GREEN + REVIEW loop: source only; tests from the red phase can't be weakened.
    feedback = f"Current test output:\n{out}"
    for rnd in range(1, MAX_ROUNDS + 1):
        await role("dev_green", f"Task: {task}\nMake these tests pass by changing {src}/ only: {test_files}\n\n{feedback}", [src])
        gate_scope(wt, [src], "green")
        passed, out = run_tests(wt, test_cmd)
        if not passed:
            feedback = f"Tests still fail:\n{out}"
            continue
        commit(wt, f"feat: {task} (round {rnd})")
        review = await role("reviewer", f"Task: {task}\nReview this diff:\n\n{git(wt, 'diff', base, 'HEAD')}")
        blockers = [f for f in review["findings"] if f["severity"] != "minor"]
        if not blockers:
            return result("ready", rounds=rnd, review=review)
        feedback = "Fix these review findings:\n" + json.dumps(blockers, indent=2)
    return result("needs_human", rounds=MAX_ROUNDS, last_feedback=feedback)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo")
    ap.add_argument("task")
    ap.add_argument("--src", default="src")
    ap.add_argument("--tests", default="tests")
    ap.add_argument("--test-cmd", default="python -m pytest -q")
    ap.add_argument("--model", action="append", default=[], metavar="ROLE=MODEL", help="override a role's model")
    a = ap.parse_args()
    for spec in a.model:
        name, model = spec.split("=", 1)
        roles.ROLES[name] = replace(roles.ROLES[name], model=model)
    print(json.dumps(asyncio.run(build(a.repo, a.task, a.src, a.tests, a.test_cmd)), indent=2))


if __name__ == "__main__":
    main()
