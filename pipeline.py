"""Akela, the pack leader: red → green → review, looped until the reviewer has no blockers.

    uv run --env-file .env python pipeline.py <repo> "<task>" [--src src] [--tests tests]
        [--test-cmd "python -m pytest -q"] [--model dev_green=claude-sonnet-5-5]
"""
import argparse
import asyncio
import json
import re
import shlex
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import roles

MAX_ROUNDS = 3
WORK = Path(__file__).parent / "work"
SKILLS = Path(__file__).parent / "skills"


class GateError(Exception):
    pass


def git(cwd, *args) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def exclude(cwd, pattern: str) -> None:
    """Keeps `pattern` out of git in this checkout and its worktrees, through .git/info/exclude."""
    path = Path(cwd, git(cwd, "rev-parse", "--git-path", "info/exclude"))
    lines = path.read_text().splitlines() if path.exists() else []
    if pattern not in lines:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([*lines, pattern, ""]))


@contextmanager
def skills(cwd, names: list[str]):
    """Copies an agent's skills into the harness's skills folder in `cwd` for one step, kept out of git."""
    copied = []
    try:
        for name in names:
            dst = Path(cwd, roles.SKILLS_DIR, name)
            if git(cwd, "ls-files", "--", dst.relative_to(cwd).as_posix()):
                continue  # the repo's own skill of that name wins
            if not (SKILLS / name).is_dir():  # ponytail: pinned skills from skills.lock come with Phase 1 item 4
                raise FileNotFoundError(f"skill {name!r} isn't in skills/")
            exclude(cwd, f"/{roles.SKILLS_DIR}/{name}/")
            shutil.rmtree(dst, ignore_errors=True)  # a copy left by a run that was killed
            copied.append(dst)
            shutil.copytree(SKILLS / name, dst)
        yield
    finally:
        for d in copied:
            shutil.rmtree(d, ignore_errors=True)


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


def start(repo: str, task: str, work_dir: str) -> tuple[str, str, str]:
    """New branch and worktree for the task. Returns (worktree, branch, base commit)."""
    slug = (re.sub(r"[^a-z0-9]+", "-", task.lower()).strip("-")[:40].strip("-") or "task") + time.strftime("-%m%d-%H%M%S")
    branch, wt = f"agent/{slug}", Path(work_dir) / slug
    git(repo, "worktree", "add", "-q", "-b", branch, str(wt))
    return str(wt), branch, git(wt, "rev-parse", "HEAD")


def check(wt: str, allowed: list[str], phase: str, test_cmd: str) -> tuple[list[str], bool, str]:
    """Scope gate, then the test suite. Returns (changed files, tests passed, test output)."""
    return gate_scope(wt, allowed, phase), *run_tests(wt, test_cmd)


def commit(wt: str, msg: str) -> None:
    git(wt, "-c", "user.name=agent-harness", "-c", "user.email=agent-harness@localhost", "commit", "-qm", msg)


async def build(repo, task, src="src", tests="tests", test_cmd="python -m pytest -q",
                models: dict | None = None, work_dir=WORK) -> dict:
    wt, branch, base = start(str(repo), task, str(work_dir))
    models = models or {}
    cost: dict[str, float] = {}

    async def role(name, prompt, writable=None):
        r = await roles.run_role(name, prompt, wt, writable, models.get(name))
        cost[name] = cost.get(name, 0.0) + r.cost_usd
        return r.output

    def result(status, **extra):
        return {"status": status, "branch": branch, "worktree": wt,
                "cost_usd": {k: round(v, 4) for k, v in cost.items()}, **extra}

    # RED: tests only, and they must fail.
    await role("dev_red", f"Task: {task}\nWrite failing tests for this task under {tests}/ only.", [tests])
    test_files, passed, out = check(wt, [tests], "red", test_cmd)
    if passed:
        raise GateError("red: the new tests already pass, so they don't test the task")
    commit(wt, f"test: {task}")

    # GREEN + REVIEW loop: source only; tests from the red phase can't be weakened.
    feedback = f"Current test output:\n{out}"
    for rnd in range(1, MAX_ROUNDS + 1):
        await role("dev_green", f"Task: {task}\nMake these tests pass by changing {src}/ only: {test_files}\n\n{feedback}", [src])
        _, passed, out = check(wt, [src], "green", test_cmd)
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
    models = dict(spec.split("=", 1) for spec in a.model)
    if unknown := set(models) - {p.stem for p in roles.AGENTS.glob("*.md")}:
        ap.error(f"unknown role(s): {sorted(unknown)}")
    out = asyncio.run(build(str(Path(a.repo).resolve()), a.task, a.src, a.tests, a.test_cmd, models))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
