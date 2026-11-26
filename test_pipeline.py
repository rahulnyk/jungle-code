"""Offline tests: fake roles stand in for the model, so the gates and loop run for real at no cost."""
import asyncio
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

import pipeline
import roles
from roles import RoleResult, in_scope, path_guard

TEST_CMD = f"{shlex.quote(sys.executable)} -m pytest -q -p no:cacheprovider"
CALC_TEST = "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n"
CALC_SRC = "def add(a, b):\n    return a + b\n"


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / "src").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "pytest.ini").write_text("[pytest]\npythonpath = src\n")
    (r / ".gitignore").write_text("__pycache__/\n")
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"],
                ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"]):
        subprocess.run(["git", *cmd], cwd=r, check=True)
    return r


def fake(script):
    """script[name] = list of actions, one per call: a dict of files to write, or the role's output."""
    calls = []

    async def run(name, prompt, cwd, writable=None, model=None):
        calls.append(name)
        action = script[name].pop(0)
        if name == "reviewer":
            return RoleResult(action, 0.1, "s")
        for rel, text in action.items():
            (Path(cwd) / rel).parent.mkdir(parents=True, exist_ok=True)
            (Path(cwd) / rel).write_text(text)
        return RoleResult("done", 0.5, "s")

    return run, calls


def build(repo, tmp_path, run):
    with patch.object(roles, "run_role", run):
        return asyncio.run(pipeline.build(repo, "add numbers", test_cmd=TEST_CMD, work_dir=tmp_path / "work"))


def test_happy_path(repo, tmp_path):
    run, calls = fake({"dev_red": [{"tests/test_calc.py": CALC_TEST}],
                       "dev_green": [{"src/calc.py": CALC_SRC}],
                       "reviewer": [{"summary": "ok", "findings": [{"severity": "minor", "issue": "nit"}]}]})
    out = build(repo, tmp_path, run)
    assert out["status"] == "ready" and out["rounds"] == 1
    assert calls == ["dev_red", "dev_green", "reviewer"]
    log = pipeline.git(out["worktree"], "log", "--format=%s", "main..HEAD").splitlines()
    assert log == ["feat: add numbers (round 1)", "test: add numbers"]
    assert out["cost_usd"] == {"dev_red": 0.5, "dev_green": 0.5, "reviewer": 0.1}


def test_red_phase_cannot_touch_src(repo, tmp_path):
    run, _ = fake({"dev_red": [{"tests/test_calc.py": CALC_TEST, "src/calc.py": CALC_SRC}]})
    with pytest.raises(pipeline.GateError, match="outside"):
        build(repo, tmp_path, run)


def test_red_tests_must_fail(repo, tmp_path):
    run, _ = fake({"dev_red": [{"tests/test_ok.py": "def test_ok():\n    assert True\n"}]})
    with pytest.raises(pipeline.GateError, match="already pass"):
        build(repo, tmp_path, run)


def test_green_phase_cannot_edit_tests(repo, tmp_path):
    run, _ = fake({"dev_red": [{"tests/test_calc.py": CALC_TEST}],
                   "dev_green": [{"tests/test_calc.py": "def test_add():\n    pass\n"}]})
    with pytest.raises(pipeline.GateError, match="outside"):
        build(repo, tmp_path, run)


def test_review_blocker_triggers_another_round(repo, tmp_path):
    blocker = {"summary": "bug", "findings": [{"severity": "blocker", "issue": "no type check"}]}
    run, calls = fake({"dev_red": [{"tests/test_calc.py": CALC_TEST}],
                       "dev_green": [{"src/calc.py": CALC_SRC}, {"src/calc.py": CALC_SRC + "# checked\n"}],
                       "reviewer": [blocker, {"summary": "ok", "findings": []}]})
    out = build(repo, tmp_path, run)
    assert out["status"] == "ready" and out["rounds"] == 2
    assert calls == ["dev_red", "dev_green", "reviewer", "dev_green", "reviewer"]


def test_gives_up_after_max_rounds(repo, tmp_path):
    broken = {"src/calc.py": "def add(a, b):\n    return 0\n"}
    run, _ = fake({"dev_red": [{"tests/test_calc.py": CALC_TEST}],
                   "dev_green": [dict(broken) for _ in range(pipeline.MAX_ROUNDS)]})
    out = build(repo, tmp_path, run)
    assert out["status"] == "needs_human" and "Tests still fail" in out["last_feedback"]


def test_in_scope():
    assert in_scope("tests/test_a.py", ["tests"]) and in_scope("tests/x/y.py", ["tests/"])
    assert not in_scope("tests_evil/a.py", ["tests"]) and not in_scope("src/a.py", ["tests"])


def test_path_guard(tmp_path):
    guard = path_guard(str(tmp_path), ["tests"])["PreToolUse"][0].hooks[0]

    def decide(path):
        out = asyncio.run(guard({"tool_input": {"file_path": path}, "hook_event_name": "PreToolUse"}, None, None))
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    assert decide(str(tmp_path / "tests" / "t.py")) == "allow"
    assert decide("tests/t.py") == "allow"
    assert decide(str(tmp_path / "src" / "a.py")) == "deny"
    assert decide(str(tmp_path / "tests" / ".." / ".." / "escape.py")) == "deny"


@pytest.mark.skipif(not shutil.which("temporal"), reason="needs the Temporal CLI (brew install temporal)")
def test_temporal_workflow(repo, tmp_path):
    """Same happy path, but through a real local Temporal server, worker and activities."""
    from temporalio.testing import WorkflowEnvironment
    import worker

    run, calls = fake({"dev_red": [{"tests/test_calc.py": CALC_TEST}],
                       "dev_green": [{"src/calc.py": CALC_SRC}],
                       "reviewer": [{"summary": "ok", "findings": []}]})
    args = {"repo": str(repo), "task": "add numbers", "test_cmd": TEST_CMD, "work_dir": str(tmp_path / "work")}

    async def go():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=shutil.which("temporal")) as env:
            async with worker.make_worker(env.client):
                return await worker.submit(args, env.client)

    with patch.object(roles, "run_role", run):
        out = asyncio.run(go())
    assert out["status"] == "ready" and calls == ["dev_red", "dev_green", "reviewer"]
    assert out["cost_usd"] == {"dev_red": 0.5, "dev_green": 0.5, "reviewer": 0.1}
