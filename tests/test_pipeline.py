"""Offline tests of the runner: a fake adapter stands in for the model, and everything else runs for real."""
import asyncio
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml

import host
import pipeline
import roles
from roles import RoleResult, in_scope, path_guard

TEST_CMD = f"{shlex.quote(sys.executable)} -m pytest -q -p no:cacheprovider"
CALC_TEST = "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n"
CALC_SRC = "def add(a, b):\n    return a + b\n"
PACK = Path(__file__).parent / "pack"  # a workflow to run: tdd, with dev_red and dev_green
RED = {"files": {"tests/test_calc.py": CALC_TEST}}
GREEN = {"files": {"src/calc.py": CALC_SRC}}
OK = {}


def blocker(issue):
    return {"output": {"status": "done", "summary": "found a bug", "findings": [{"severity": "blocker", "issue": issue}]}}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORKTREES", tmp_path / "worktrees")
    monkeypatch.delenv("JUNGLE_PACK", raising=False)
    monkeypatch.setattr(roles, "missing", lambda: [])  # the machine has the harness and gh, logged in
    r = tmp_path / "repo"
    (r / "src").mkdir(parents=True)
    (r / "tests").mkdir()
    shutil.copytree(PACK, r / ".jungle", ignore=shutil.ignore_patterns("__pycache__"))  # tdd, its own
    (r / "pytest.ini").write_text("[pytest]\npythonpath = src\n")
    (r / ".gitignore").write_text("__pycache__/\n")
    (r / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\n")
    for cmd in (["init", "-q", "-b", "main"], ["config", "user.name", "dev"], ["config", "user.email", "dev@x"],
                ["add", "-A"], ["commit", "-qm", "init"]):
        subprocess.run(["git", *cmd], cwd=r, check=True)
    return r


@pytest.fixture
def workflows(repo):
    """Commit test workflows to the repo's .jungle/workflows/, beside tdd."""
    d = repo / ".jungle/workflows"

    def write(name, steps):
        (d / f"{name}.yaml").write_text(yaml.safe_dump({"name": name, "steps": steps}))
        pipeline.commit(repo, f"workflow {name}", bot=False)
    return write


def upstream(path, files, msg="c"):
    """A git repo at `path` with `files` committed, to clone from; called again, it commits more."""
    for rel, text in files.items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text)
    for cmd in ([] if (path / ".git").exists() else [["init", "-q"]]) + [["add", "-A"], ["-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", msg]]:
        subprocess.run(["git", *cmd], cwd=path, check=True)
    return path


def fake(script):
    """script[agent] = one action per call: files to write, the step output to write (None for none), or an
    exception to raise after writing the files."""
    calls = []

    async def run(name, prompt, cwd, model=None, resume=None):
        calls.append(SimpleNamespace(name=name, prompt=prompt, resume=resume, model=model))
        act = script[name].pop(0)
        for rel, text in act.get("files", {}).items():
            (Path(cwd) / rel).parent.mkdir(parents=True, exist_ok=True)
            (Path(cwd) / rel).write_text(text)
        if "raise" in act:  # the process dies partway through the step
            raise act["raise"]
        out = act.get("output", {"status": "done", "summary": f"{name} did it"})
        if out is not None:
            Path(cwd, re.search(r"Finish by writing (\S+), a JSON object", prompt).group(1)).write_text(json.dumps(out))
        return RoleResult("ok", 0.1 if name == "reviewer" else 0.5, f"s-{name}")

    return run, calls


def go(repo, run, arg="add numbers", **kw):
    if " " in arg:  # a new change
        kw.setdefault("workflow", "tdd")
    with patch.object(roles, "run_role", run):
        return pipeline.run(str(repo), arg, chat=kw.pop("chat", False), **kw)


def log(out):
    return pipeline.git(out["worktree"], "log", "--format=%an: %s", "main..HEAD").splitlines()


def record(out):
    return [json.loads(t) for f in sorted(Path(out["worktree"], pipeline.RUNS, out["change"]).glob("*.jsonl"))
            for t in f.read_text().splitlines()]


def test_happy_path(repo):
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    out = go(repo, run)
    assert out["status"] == "done" and out["change"] == "add-numbers" and out["usd"] == 1.1
    assert [c.name for c in calls] == ["dev_red", "dev_green", "reviewer"]
    assert log(out) == ["agent-harness: add-numbers: remove the change folder", "agent-harness: green: dev_green did it", "agent-harness: red: dev_red did it",
                        "dev: add-numbers: the intent"]  # a review changes no files, so it leaves no commit; the record has it
    red, review = calls[0].prompt, calls[2].prompt
    assert "add numbers" in red and "`jungle gate --only tests --expect fail`" in red and "Finish by writing .jungle/out/red.dev_red.json" in red
    assert "- red (dev_red): dev_red did it" in review and "- green (dev_green): dev_green did it" in review
    lines = [x for x in record(out) if "usd" in x]
    assert [(x["step"], x["round"], x["cause"], x["session"]) for x in lines] == [
        ("red", 1, "first", "s-dev_red"), ("green", 1, "first", "s-dev_green"), ("review", 1, "first", "s-reviewer")]
    assert record(out)[0] == {"run": record(out)[0]["run"], "change": "add-numbers", "workflow": "tdd", "jungle": pipeline.SHA,
                                "pack": None}


def test_each_attempt_shows_its_progress(repo, capsys):
    run, _ = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    go(repo, run)
    err = capsys.readouterr().err.splitlines()  # a line as each starts and ends, so a long run doesn't look hung
    i = err.index("● red · dev_red")  # the timeline: start, end with time and cost, two lines of summary, a gap
    assert err[i + 1].startswith("│ ✓ dev_red · ") and "$0.50" in err[i + 1] and err[i + 2:i + 4] == ["│   dev_red did it", "│"]
    assert i < err.index("● green · dev_green") < err.index("● review · reviewer")


def test_the_header_names_the_pack_that_ran(repo, tmp_path, monkeypatch):
    pack = tmp_path / "pack"
    shutil.copytree(PACK, pack, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setenv("JUNGLE_PACK", str(pack))
    run, _ = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    assert record(go(repo, run))[0]["pack"] is None  # not a git checkout
    for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", "pack"]):
        subprocess.run(["git", *cmd], cwd=pack, check=True)
    head = pipeline.git(pack, "rev-parse", "--short", "HEAD")
    run, _ = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    assert record(go(repo, run, "add more"))[0]["pack"] == head
    (pack / "notes.md").write_text("not committed\n")
    assert pipeline.sha(pack) == head + "-dirty" and pipeline.sha(pack / "agents") == head  # only what's under the path


def test_red_cannot_touch_src(repo):
    bad = {"files": {"tests/test_calc.py": CALC_TEST, "src/calc.py": CALC_SRC}}
    run, calls = fake({"dev_red": [dict(bad) for _ in range(3)]})
    out = go(repo, run)
    assert out["status"] == "stopped" and "red still fails after 3 rounds: files outside ['tests']" in out["reason"]
    assert "This is round 2 of 3." in calls[1].prompt and "outside" in calls[1].prompt and calls[1].resume == "s-dev_red"
    assert "- round 1: done, files outside" in calls[2].prompt


def test_red_tests_must_fail_and_a_rerun_can_fix_it(repo):
    run, calls = fake({"dev_red": [{"files": {"tests/test_ok.py": "def test_ok():\n    assert True\n"}}, RED],
                       "dev_green": [GREEN], "reviewer": [OK]})
    out = go(repo, run)
    assert out["status"] == "done" and "the tests pass, so they don't test the change" in calls[1].prompt
    used = ["claude-sonnet-5-6", "claude-opus-5-6", "claude-sonnet-5-6", "claude-sonnet-5-6"]  # balanced, then up a tier
    assert [c.model for c in calls] == used and [x["model"] for x in record(out) if "usd" in x] == used


def test_green_cannot_edit_tests(repo):
    weak = {"files": {"tests/test_calc.py": "def test_add():\n    pass\n"}}
    run, _ = fake({"dev_red": [RED], "dev_green": [dict(weak) for _ in range(3)]})
    out = go(repo, run)
    assert out["status"] == "stopped" and "green still fails" in out["reason"] and "files in ['tests']" in out["reason"]


def test_review_blocker_sends_green_back(repo):
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN, {"files": {"src/calc.py": CALC_SRC + "# checked\n"}}],
                       "reviewer": [blocker("no type check"), OK]})
    out = go(repo, run)
    assert out["status"] == "done" and out["open"] == []
    assert [c.name for c in calls] == ["dev_red", "dev_green", "reviewer", "dev_green", "reviewer"]
    assert "review sent this back" in calls[3].prompt and "no type check" in calls[3].prompt and calls[3].resume == "s-dev_green"
    assert "You've run before" in calls[4].prompt  # review again, because green ran again


def test_open_findings_travel_forward_after_the_last_round(repo):
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN] * 3, "reviewer": [blocker("still wrong")] * 3})
    out = go(repo, run)
    assert out["status"] == "done" and out["open"] == ["[blocker] still wrong"]
    assert [c.name for c in calls].count("dev_green") == 3


def test_a_stop_then_the_developers_fix(repo):
    broken = {"files": {"src/calc.py": "def add(a, b):\n    return 0\n"}}
    run, calls = fake({"dev_red": [RED], "dev_green": [dict(broken) for _ in range(3)], "reviewer": [OK]})
    out = go(repo, run)
    assert out["status"] == "stopped" and "green still fails after 3 rounds: the tests fail" in out["reason"]
    Path(out["worktree"], "src/calc.py").write_text(CALC_SRC)  # the developer fixes it by hand
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and [c.name for c in calls].count("dev_green") == 3  # the fix passed the check
    assert "dev: the developer's changes" in log(out) and "agent-harness: green: the last attempt, as the run stopped" in log(out)


def test_a_stop_then_a_failing_fix_gets_fresh_rounds(repo):
    broken = {"files": {"src/calc.py": "def add(a, b):\n    return 0\n"}}
    run, calls = fake({"dev_red": [RED], "dev_green": [dict(broken)] * 3 + [GREEN], "reviewer": [OK]})
    go(repo, run)
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and "This is round 1 of 3." in calls[4].prompt and "The run stopped here" in calls[4].prompt


def test_missing_output_is_a_failed_attempt(repo):
    run, calls = fake({"dev_red": [{**RED, "output": None}, RED], "dev_green": [GREEN], "reviewer": [OK]})
    assert go(repo, run)["status"] == "done"
    assert "no readable step output at .jungle/out/red.dev_red.json" in calls[1].prompt


def test_needs_input_stops_the_run(repo):
    run, calls = fake({"dev_red": [{"output": {"status": "needs_input", "summary": "can't reach the staging DB"}}, RED],
                       "dev_green": [GREEN], "reviewer": [OK]})
    out = go(repo, run)
    assert out["status"] == "stopped" and "can't reach the staging DB" in out["reason"]
    assert out["next"] == pipeline.next_steps("stopped", "add-numbers")  # every stop says how to go on
    assert pipeline.resumable(str(repo)) == [("add-numbers", "stopped")]
    again = go(repo, run, "add-numbers")
    assert again["status"] == "done", (again["reason"], [x for x in record(again) if "stop" in x or "step" in x])  # the developer sorted it out
    assert again["next"] == [] and pipeline.resumable(str(repo)) == []


def test_an_interrupted_step_runs_again_and_its_leftovers_are_stashed(repo):
    run, calls = fake({"dev_red": [RED], "dev_green": [{"files": {"src/junk.py": "half\n"}, "raise": KeyboardInterrupt()}, GREEN],
                       "reviewer": [OK]})
    with pytest.raises(KeyboardInterrupt):
        go(repo, run)
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and not Path(out["worktree"], "src/junk.py").exists()
    assert "leftovers of green" in pipeline.git(out["worktree"], "stash", "list")
    assert [x.get("started") for x in record(out) if "started" in x].count("green") == 2


def test_budget_stops_the_run(repo):
    (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\nbudget_usd: {{change: 0.6}}\n")
    pipeline.commit(repo, "budget", bot=False)
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    out = go(repo, run)
    assert out["status"] == "stopped" and "spent $1.00 of its $0.6 budget" in out["reason"] and len(calls) == 2


def test_one_run_per_change(repo):
    with pipeline.lock(str(repo), "x"):
        with pytest.raises(SystemExit, match=f"already running, as process {os.getpid()}"):
            with pipeline.lock(str(repo), "x"):
                pass
    with pipeline.lock(str(repo), "x"):  # released when the first run ended, however it ended
        pass


def test_a_change_keeps_its_workflow(repo, workflows):
    workflows("spec", SPEC)
    run, _ = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    go(repo, run)
    with pytest.raises(SystemExit, match="runs the tdd workflow"):
        go(repo, run, "add-numbers", workflow="spec")
    with pytest.raises(SystemExit, match="no change 'nope'"):
        go(repo, run, "nope")


SPEC = [{"id": "prd", "agent": "dev_green"},
        {"id": "critique", "agent": "reviewer", "needs": ["prd"], "back_to": "prd"},
        {"id": "review", "human": "Read prd.md and answer its open questions.", "needs": ["critique"], "back_to": "prd"}]
PRD = {"files": {"changes/add-numbers/prd.md": "# PRD\n\n## Open questions\n- Q1: ints only? Proposed: yes\n"},
       "output": {"status": "done", "summary": "wrote the PRD", "questions": ["Q1: ints only? Proposed: yes"]}}
FOLDED = {"output": {"status": "done", "summary": "folded in the answers"}}


def test_a_human_session_resumes_the_writer_and_loops_once(repo, workflows):
    workflows("spec", SPEC)
    run, calls = fake({"dev_green": [PRD, FOLDED], "reviewer": [OK, OK]})
    sessions = []

    def chat(name, prompt, cwd, model=None, resume=None, ending=""):
        sessions.append((name, resume, prompt))
        assert ending.startswith("approves this step")  # what the developer is told, in colour, before it opens
        assert model == "claude-opus-5-6"  # the run's, as for a headless attempt
        Path(cwd, "changes/add-numbers/prd.md").write_text("# PRD\n\nInts only, as the developer said.\n")
        return 0

    with patch.object(roles, "interactive", chat):
        out = go(repo, run, workflow="spec", chat=True, models={"*": "deep"})
    assert out["status"] == "done"
    assert [(n, r) for n, r, _ in sessions] == [("dev_green", "s-dev_green")] and "Q1: ints only?" in sessions[0][2]
    assert [c.name for c in calls] == ["dev_green", "reviewer", "dev_green", "reviewer"]
    assert "The developer has reviewed your work" in calls[2].prompt and "Ints only" in calls[2].prompt
    assert calls[2].resume == "s-dev_green" and "dev: review: the developer's review" in log(out)


def test_a_human_step_waits_then_takes_hand_edits(repo, workflows):
    workflows("spec", SPEC)
    run, calls = fake({"dev_green": [PRD, FOLDED], "reviewer": [OK, OK]})
    out = go(repo, run, workflow="spec")
    assert out["status"] == "stopped" and out["reason"] == "review is waiting for the developer"
    assert out["next"] == pipeline.next_steps("waiting", "add-numbers")
    Path(out["worktree"], "changes/add-numbers/prd.md").write_text("# PRD\n\nInts only.\n")
    out = go(repo, run, "add-numbers")  # running again is the approval
    assert out["status"] == "done" and [c.name for c in calls] == ["dev_green", "reviewer", "dev_green", "reviewer"]
    assert "Ints only." in calls[2].prompt


def test_running_again_without_edits_approves(repo, workflows):
    workflows("spec", SPEC)
    run, calls = fake({"dev_green": [PRD], "reviewer": [OK]})
    go(repo, run, workflow="spec")
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and len(calls) == 2 and out["open"] == []  # the developer saw Q1, and approved


def test_a_later_human_step_shows_only_whats_new(repo, workflows):
    workflows("spec", SPEC + [{"id": "final", "human": "Approve it.", "needs": ["review"], "back_to": "prd"}])
    run, _ = fake({"dev_green": [PRD], "reviewer": [OK]})
    go(repo, run, workflow="spec")
    out = go(repo, run, "add-numbers")  # approves review, which showed Q1
    started = [x for x in record(out) if x.get("started") == "final"]
    assert out["reason"] == "final is waiting for the developer" and started[0]["shown"] == []


def test_the_developer_stepping_in_gives_the_writer_fresh_rounds(repo, workflows):
    # The critic uses up prd's rounds before the human step; a send-back after it still reaches prd.
    workflows("spec", SPEC + [{"id": "recheck", "agent": "reviewer", "needs": ["review"], "back_to": "prd"}])
    run, calls = fake({"dev_green": [PRD] * 3 + [FOLDED], "reviewer": [blocker("vague")] * 3 + [blocker("still vague"), OK, OK]})
    go(repo, run, workflow="spec")
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and [c.name for c in calls].count("dev_green") == 4
    assert "recheck sent this back" in [c for c in calls if c.name == "dev_green"][-1].prompt


def test_agents_side_by_side_merge_their_findings(repo, workflows):
    workflows("pair", [{"id": "prd", "agent": "dev_green"},
                       {"id": "critique", "agent": ["reviewer", "dev_red"], "needs": ["prd"], "back_to": "prd"}])
    run, calls = fake({"dev_green": [OK, OK], "reviewer": [OK, OK], "dev_red": [blocker("no error path"), OK]})
    out = go(repo, run, workflow="pair")
    assert out["status"] == "done" and [c.name for c in calls].count("dev_green") == 2
    second = next(c for c in calls[2:] if c.name == "dev_green").prompt
    assert "no error path" in second and '"agent": "dev_red"' in second


def test_the_designers_code_workflow_sends_a_finding_on_the_tests_back_before_any_code(repo, workflows):
    ref = (roles.ENGINE / "skills/jungle-design/reference.md").read_text().split("### Workflows that write code")[1]
    for a, b in (("test_writer", "dev_red"), ("coder", "dev_green")):
        ref = ref.replace(f"agent: {a}", f"agent: {b}")
    workflows("code", yaml.safe_load(ref.split("```yaml\n")[1].split("```")[0])["steps"])
    better = {"files": {"tests/test_calc.py": CALC_TEST + "\ndef test_negative():\n    assert add(-1, -1) == -2\n"}}
    run, calls = fake({"dev_red": [RED, better], "dev_green": [GREEN, GREEN], "reviewer": [blocker("no negative case"), OK, blocker("no docstring"), OK]})
    out = go(repo, run, workflow="code")
    assert out["status"] == "done", out["reason"]
    assert [c.name for c in calls] == ["dev_red", "reviewer", "dev_red", "reviewer", "dev_green", "reviewer", "dev_green", "reviewer"]


PLAN = """# Plan

## Pieces of work

### W1: add
- AC-1: add(2, 3) is 5

### W2: subtract
- AC-2: sub(3, 2) is 1
"""


def test_for_each_runs_pieces_in_file_order(repo, workflows):
    workflows("build", [{"id": "plan", "agent": "dev_green"}, {"id": "build", "workflow": "tdd", "needs": ["plan"], "for_each": "plan.md"}])
    add_test = "def test_ac_1_add():\n    from calc import add\n    assert add(2, 3) == 5\n"
    sub_test = "from calc import sub\n\ndef test_ac_2_sub():\n    assert sub(3, 2) == 1\n"  # fails at collection
    run, calls = fake({
        "dev_green": [{"files": {"changes/add-numbers/plan.md": PLAN}}, GREEN,
                      {"files": {"src/calc.py": CALC_SRC + "\ndef sub(a, b):\n    return a - b\n"}}],
        "dev_red": [{"files": {"tests/test_add.py": add_test}}, {"files": {"tests/test_sub.py": sub_test}}],
        "reviewer": [OK, OK]})
    out = go(repo, run, workflow="build")
    assert out["status"] == "done", out["reason"]
    reds = [c.prompt for c in calls if c.name == "dev_red"]
    assert "Your piece of work is W1" in reds[0] and "Your piece of work is W2" in reds[1]
    assert "- plan (dev_green): dev_green did it" in reds[0]
    assert [x["step"] for x in record(out) if "usd" in x][-3:] == ["build/W2/red", "build/W2/green", "build/W2/review"]


def test_a_finding_goes_back_to_its_piece_of_work_which_is_built_again(repo, workflows):
    workflows("build", [{"id": "plan", "agent": "dev_green"}, {"id": "build", "workflow": "tdd", "needs": ["plan"], "for_each": "plan.md"},
                        {"id": "verify", "agent": "reviewer", "needs": ["build"], "back_to": "build"}])
    sub_test = "from calc import sub\n\ndef test_ac_2_sub():\n    assert sub(3, 2) == 1\n"
    not_met = {"severity": "blocker", "item": "W2", "issue": "AC-2: sub(1, 3) is 2, not -2"}
    run, calls = fake({
        "dev_green": [{"files": {"changes/add-numbers/plan.md": PLAN}}, GREEN,
                      {"files": {"src/calc.py": CALC_SRC + "\ndef sub(a, b):\n    return abs(a - b)\n"}},
                      {"files": {"src/calc.py": CALC_SRC + "\ndef sub(a, b):\n    return a - b\n"}}],
        "dev_red": [{"files": {"tests/test_add.py": "def test_ac_1_add():\n    from calc import add\n    assert add(2, 3) == 5\n"}},
                    {"files": {"tests/test_sub.py": sub_test}},
                    {"files": {"tests/test_sub.py": sub_test + "\ndef test_ac_2_negative():\n    assert sub(1, 3) == -2\n"}}],
        "reviewer": [OK, OK, {"output": {"status": "done", "summary": "AC-2 not met", "findings": [not_met]}}, OK, OK]})
    out = go(repo, run, workflow="build")
    assert out["status"] == "done", out["reason"]
    assert [x["step"] for x in record(out) if "usd" in x][-5:] == ["verify", "build/W2/red", "build/W2/green", "build/W2/review", "verify"]
    assert sum(x.get("step") == "build/W1/red" for x in record(out)) == 1  # the piece with no finding isn't built again
    verify, red = [c.prompt for c in calls if c.name == "reviewer"][2], [c.prompt for c in calls if c.name == "dev_red"][2]
    assert "give each one its piece's ID, such as W2, as `item`" in verify
    assert "Your piece of work is W2" in red and "verify sent this back" in red and "sub(1, 3) is 2, not -2" in red


def test_items(tmp_path):
    p = tmp_path / "plan.md"
    p.write_text(PLAN)
    assert [i for i, _ in pipeline.items(p)] == ["W1", "W2"]
    assert pipeline.items(p)[1][1] == "### W2: subtract\n- AC-2: sub(3, 2) is 1"


def test_cost(repo):
    run, _ = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    go(repo, run)
    assert pipeline.cost(str(repo)) == [("add-numbers", 3, 1.1)]
    assert pipeline.cost(str(repo), by="agent") == [("dev_red", 1, 0.5), ("dev_green", 1, 0.5), ("reviewer", 1, 0.1)]
    assert pipeline.cost(str(repo), by="workflow") == [("tdd", 3, 1.1)]


def test_a_document_is_checked_against_its_template_and_a_critic_gets_a_rubric(repo, workflows):
    (repo / ".jungle/templates").mkdir()
    (repo / ".jungle/templates/spec.md").write_text("# Spec\n\n## Why <!-- 5 words -->\nThe problem.\n\n## Open questions\n")
    (repo / ".jungle/templates/spec_rubric.md").write_text("# Spec rubric\n- Every claim about today's code is checked.\n")
    workflows("spec", [{"id": "spec", "agent": "dev_green", "template": "spec.md"},
                       {"id": "critique", "agent": "critic", "template": "spec_rubric.md", "needs": ["spec"], "back_to": "spec"},
                       {"id": "show", "run": 'echo "$JUNGLE_CHANGE $JUNGLE_STEP"; wc -w < "$JUNGLE_CHANGE_DIR/spec.md"', "needs": ["critique"]}])
    long = "# Spec: add\n\n## Why\none two three four five six\n"
    good = "# Spec: add\n\n## Why\nfewer words\n\n## Open questions\n- none\n"
    run, calls = fake({"dev_green": [{"files": {"changes/add-numbers/spec.md": t}} for t in (long, good)], "critic": [OK]})
    out = go(repo, run, workflow="spec")
    assert out["status"] == "done" and [c.name for c in calls] == ["dev_green", "dev_green", "critic"]
    assert "no `## Open questions` section" in calls[1].prompt and "`Why` has 6 words, over the template's cap of 5" in calls[1].prompt
    assert "Judge the work against this rubric" in calls[2].prompt and "write the result" not in calls[2].prompt
    assert "The team's wiki" not in calls[0].prompt  # there's no pack, so no pages
    assert next(x for x in record(out) if x.get("step") == "show")["output"]["summary"].split() == ["add-numbers", "show", "12"]


def test_the_step_contract(repo, workflows):
    """A step's record reaches later steps in full, in the prompt and in $JUNGLE_IN; a script may write its own to
    $JUNGLE_OUT; $JUNGLE_BASE is always set."""
    count = ('test -n "$JUNGLE_BASE" && grep -q \'"pieces": 2\' "$JUNGLE_IN/spec.json" && '
             'echo \'{"status": "done", "summary": "counted", "data": {"words": 3}}\' > "$JUNGLE_OUT"')
    workflows("contract", [{"id": "spec", "agent": "dev_green"},
                           {"id": "count", "run": count, "needs": ["spec"]},
                           {"id": "review", "agent": "reviewer", "needs": ["spec", "count"]}])
    spec = {"files": {"changes/add-numbers/spec.md": "# Spec\n"},
            "output": {"status": "done", "summary": "wrote it", "questions": ["Q1?"], "data": {"pieces": 2}}}
    run, calls = fake({"dev_green": [spec], "reviewer": [OK]})
    out = go(repo, run, workflow="contract")
    assert out["status"] == "done", out["reason"]
    assert next(x for x in record(out) if x.get("step") == "count")["output"]["data"] == {"words": 3}
    assert "- count (run): counted\n  data: {\"words\": 3}" in calls[1].prompt
    assert '- spec (dev_green): wrote it\n  questions: ["Q1?"]\n  data: {"pieces": 2}' in calls[1].prompt


def test_a_failed_run_step_goes_back_to_its_writer_or_stops(repo, workflows):
    workflows("lint", [{"id": "spec", "agent": "dev_green"},
                       {"id": "lint", "run": "test -f changes/fix-it/ok.md", "needs": ["spec"], "back_to": "spec"}])
    run, calls = fake({"dev_green": [OK, {"files": {"changes/fix-it/ok.md": "ok\n"}}]})
    out = go(repo, run, "fix it", workflow="lint")
    assert out["status"] == "done" and [c.name for c in calls] == ["dev_green", "dev_green"]
    assert "lint sent this back" in calls[1].prompt and "`test -f changes/fix-it/ok.md` failed" in calls[1].prompt
    workflows("strict", [{"id": "spec", "agent": "dev_green"}, {"id": "lint", "run": "false", "needs": ["spec"]}])
    run, calls = fake({"dev_green": [OK]})
    out = go(repo, run, "stop it", workflow="strict")
    assert out["status"] == "stopped" and out["reason"].startswith("lint failed")
    assert len([x for x in record(out) if x.get("step") == "lint"]) == 1  # not run again


def test_lookup_is_repo_then_pack_then_engine(tmp_path, monkeypatch):
    pack, repo = tmp_path / "pack", tmp_path / "repo"
    (pack / "agents").mkdir(parents=True)
    (repo / ".jungle/agents").mkdir(parents=True)
    (pack / "agents/reviewer.md").write_text("the pack's\n")
    monkeypatch.delenv("JUNGLE_PACK", raising=False)
    assert roles.find(repo, "agents", "reviewer.md") == roles.ENGINE / "agents/reviewer.md"
    monkeypatch.setenv("JUNGLE_PACK", str(pack))
    assert roles.find(repo, "agents", "reviewer.md") == pack / "agents/reviewer.md"
    (repo / ".jungle/agents/reviewer.md").write_text("the repo's\n")
    assert roles.find(repo, "agents", "reviewer.md") == repo / ".jungle/agents/reviewer.md"
    every = roles.every(repo, "agents", "*.md")
    assert every["reviewer.md"] == repo / ".jungle/agents/reviewer.md" and every["critic.md"] == roles.ENGINE / "agents/critic.md"


def test_pack_comes_from_config(repo, tmp_path, monkeypatch):
    """`pack:` in the committed .jungle/config.yaml: a path from the repo's root, `.`, or a git URL, cloned once."""
    def use(v):
        (repo / ".jungle/config.yaml").write_text(f"pack: {v}\n")
        pipeline.commit(repo, "pack", bot=False)
        return roles.pack(repo)

    (repo / "packs/ours").mkdir(parents=True)
    assert use("packs/ours") == repo / "packs/ours"
    assert use(".") == repo and roles.layers(repo)[1] == repo  # a pack's own checkout
    (tmp_path / "trying").mkdir()
    monkeypatch.setenv("JUNGLE_PACK", str(tmp_path / "trying"))
    assert roles.pack(repo) == tmp_path / "trying"  # the env var wins over config
    monkeypatch.delenv("JUNGLE_PACK")
    with pytest.raises(SystemExit, match="no folder at"):
        use("nowhere")
    src = tmp_path / "org-pack"
    (src / "agents").mkdir(parents=True)
    (src / "agents/a.md").write_text("a\n")
    for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", "a"]):
        subprocess.run(["git", *cmd], cwd=src, check=True)
    monkeypatch.setattr(roles, "CACHE", tmp_path / "home/.jungle/cache")
    clone = tmp_path / "home/.jungle/cache/org-pack"
    assert use(f"file://{src}") == clone and (clone / "agents/a.md").is_file()
    (src / "agents/b.md").write_text("b\n")
    subprocess.run(["git", "add", "-A"], cwd=src)
    subprocess.run(["git", "-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", "b"], cwd=src)
    assert roles.pack(repo) == clone and not (clone / "agents/b.md").exists()  # refreshed only when asked, as at a run's start
    with pytest.raises(SystemExit, match="can't clone"):
        use(f"file://{tmp_path}/missing.git")


def test_setup_cmd_runs_at_every_start_and_resume_before_any_agent(repo, tmp_path):
    ready, ran = tmp_path / "ready", tmp_path / "ran"
    (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\nsetup_cmd: cat {ready} && echo $JUNGLE_CHANGE >> {ran}\n")
    pipeline.commit(repo, "setup_cmd", bot=False)
    run, calls = fake({"dev_red": [{"output": {"status": "needs_input", "summary": "no access"}}, RED], "dev_green": [GREEN], "reviewer": [OK]})
    out = go(repo, run)
    assert out["status"] == "stopped" and not calls and "setup_cmd failed" in out["reason"] and "No such file" in out["reason"]
    ready.touch()
    assert go(repo, run, "add-numbers")["status"] == "stopped" and len(calls) == 1  # the change kept its workflow
    assert go(repo, run, "add-numbers")["status"] == "done"
    assert ran.read_text() == "add-numbers\n" * 2


def test_only_the_gate_needs_a_test_command(repo, workflows):
    workflows("look", [{"id": "look", "agent": "reviewer", "check": "true"}])
    run, _ = fake({"reviewer": [OK]})
    (repo / ".jungle/config.yaml").write_text("rounds: 2\n")
    pipeline.commit(repo, "no test_cmd", bot=False)
    assert go(repo, run, "look once", workflow="look")["status"] == "done"
    ok, report = __import__("jungle").gate(str(repo), ["tests"], "pass")
    assert not ok and "test_cmd" in report and "jungle init" in report


def test_the_org_repo_is_a_clone_refreshed_at_the_start_of_a_run(repo, workflows, tmp_path, monkeypatch, capsys):
    """`pack:` as a git URL names the org repo: its config is the middle layer, its page folders are the wiki every
    prompt names, and `jungle run` fast-forwards its clone first, or carries on offline."""
    import jungle
    org = upstream(tmp_path / "org", {".jungle/config.yaml": "pack: .\nrounds: 5\nrepos: [x]\n", "services/a.md": "a\n"})
    monkeypatch.setattr(roles, "CACHE", tmp_path / "cache")
    monkeypatch.chdir(repo)
    (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\npack: file://{org}\nrounds: 2\n")
    workflows("look", [{"id": "look", "agent": "reviewer"}])
    cfg = pipeline.config(repo)
    assert (cfg["harness"], cfg["repos"], cfg["rounds"], cfg["pack"]) == ("claude", ["x"], 2, f"file://{org}")  # engine, org, repo
    run, calls = fake({"reviewer": [OK, OK, OK]})
    with patch.object(roles, "run_role", run):
        assert jungle.main(["run", "look once", "--workflow", "look"]) == 0
        assert f"The team's wiki is in {tmp_path}/cache/org." in calls[0].prompt
        upstream(org, {"services/b.md": "b\n"})
        assert jungle.main(["run", "look twice", "--workflow", "look"]) == 0
        assert (tmp_path / "cache/org/services/b.md").is_file()  # fetched and fast-forwarded
        shutil.rmtree(org)
        assert jungle.main(["run", "look offline", "--workflow", "look"]) == 0
    assert "pack: can't fetch" in capsys.readouterr().err


def test_model_tiers():
    cfg = pipeline.config(".")
    assert pipeline.model(cfg, "balanced") == "claude-sonnet-5-6" and pipeline.model(cfg, "balanced", 5) == "claude-opus-5-6"
    assert pipeline.model(cfg, "claude-haiku-5-5", 1) == "claude-haiku-5-5"  # an exact ID stays as it is


def test_one_model_for_a_whole_run(repo, workflows):
    workflows("look", [{"id": "a", "agent": "reviewer", "model": "fast"}, {"id": "b", "agent": "critic", "needs": ["a"]}])

    def used(task, **models):
        run, calls = fake({"reviewer": [OK], "critic": [OK]})
        assert go(repo, run, task, workflow="look", models=models)["status"] == "done"
        return [c.model for c in calls]

    assert used("look one") == ["claude-haiku-5-5", "claude-sonnet-5-6"]  # auto: the step's, then the agent's own
    with (repo / ".jungle/config.yaml").open("a") as f:
        f.write("model: deep\n")
    pipeline.commit(repo, "one model for every agent", bot=False)
    assert used("look two") == ["claude-opus-5-6"] * 2
    assert used("look three", **{"*": "auto"}) == ["claude-haiku-5-5", "claude-sonnet-5-6"]  # --model beats the config
    assert used("look four", **{"*": "claude-x", "critic": "fast"}) == ["claude-x", "claude-haiku-5-5"]


def test_in_scope():
    assert in_scope("tests/test_a.py", ["tests"]) and in_scope("tests/x/y.py", ["tests/"])
    assert not in_scope("tests_evil/a.py", ["tests"]) and not in_scope("src/a.py", ["tests"])


def test_path_guard(tmp_path):
    guard = path_guard(str(tmp_path), [".jungle/out"])["PreToolUse"][0].hooks[0]

    def decide(path):
        out = asyncio.run(guard({"tool_input": {"file_path": path}, "hook_event_name": "PreToolUse"}, None, None))
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    assert decide(str(tmp_path / ".jungle/out/review.reviewer.json")) == "allow"
    assert decide(".jungle/out/r.json") == "allow"
    assert decide(str(tmp_path / "src" / "a.py")) == "deny"
    assert decide(str(tmp_path / ".jungle" / "out" / ".." / ".." / "escape.py")) == "deny"


WEAK = {"files": {"tests/test_calc.py": "def test_add():\n    pass\n"}}


def test_after_a_stop_the_check_sees_the_last_attempt_too(repo):
    run, calls = fake({"dev_red": [RED], "dev_green": [dict(WEAK)] * 3 + [{"files": {**GREEN["files"], "tests/test_calc.py": CALC_TEST}}],
                       "reviewer": [OK]})
    assert go(repo, run)["status"] == "stopped"
    out = go(repo, run, "add-numbers")  # the developer changed nothing: the weakened test still fails the scope
    assert out["status"] == "done" and Path(out["worktree"], "tests/test_calc.py").read_text() == CALC_TEST
    assert "files in ['tests'], which this step may not change" in calls[4].prompt and "Your last attempt is in commit" in calls[4].prompt


def test_after_a_stop_a_fix_the_developer_committed_counts(repo):
    run, calls = fake({"dev_red": [{"files": {"src/calc.py": CALC_SRC}}] * 3, "dev_green": [GREEN], "reviewer": [OK]})
    out = go(repo, run)
    wt = out["worktree"]
    pipeline.git(wt, "rm", "-q", "src/calc.py")
    Path(wt, "tests").mkdir(exist_ok=True)  # git doesn't keep an empty folder
    Path(wt, "tests/test_calc.py").write_text(CALC_TEST)
    pipeline.commit(wt, "my tests", bot=False)
    assert go(repo, run, "add-numbers")["status"] == "done" and [c.name for c in calls].count("dev_red") == 3


def test_after_a_stop_the_developers_changes_outside_the_scope_are_theirs(repo):
    wrong = "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 6\n"
    run, calls = fake({"dev_red": [{"files": {"tests/test_calc.py": wrong}}], "dev_green": [GREEN] * 3, "reviewer": [OK]})
    out = go(repo, run)
    assert "green still fails after 3 rounds: the tests fail" in out["reason"]
    Path(out["worktree"], "tests/test_calc.py").write_text(CALC_TEST)  # the developer fixes red's test, outside green's scope
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and [c.name for c in calls].count("dev_green") == 3
    assert "dev: the developer's changes" in log(out)


def test_a_budget_stop_then_the_developers_fix(repo):
    broken = {"files": {"src/calc.py": "def add(a, b):\n    return 0\n"}}
    (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\nbudget_usd: {{change: 1.4}}\n")
    pipeline.commit(repo, "budget", bot=False)
    run, calls = fake({"dev_red": [RED], "dev_green": [dict(broken)] * 2, "reviewer": [OK]})
    out = go(repo, run)
    assert "budget" in out["reason"]
    wt = out["worktree"]
    Path(wt, "src/calc.py").write_text(CALC_SRC)
    Path(wt, ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\n")  # left uncommitted: it's still theirs
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and [c.name for c in calls].count("dev_green") == 2


def test_a_budget_stop_before_a_step_ran_then_the_developers_fix(repo):
    (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\nbudget_usd: {{change: 0.4}}\n")
    pipeline.commit(repo, "budget", bot=False)
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    out = go(repo, run)
    assert "budget" in out["reason"] and [c.name for c in calls] == ["dev_red"]
    wt = out["worktree"]
    Path(wt, ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\n")
    pipeline.commit(wt, "more budget", bot=False)
    Path(wt, "src").mkdir(exist_ok=True)  # git doesn't keep an empty folder
    Path(wt, "src/calc.py").write_text(CALC_SRC)  # the developer writes green themselves; green still runs once
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and [c.name for c in calls].count("dev_green") == 1
    assert "Your last attempt" not in calls[1].prompt and "Since then the developer has changed" in calls[1].prompt


def test_a_read_agent_that_writes_fails_and_its_files_are_stashed(repo):
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [{"files": {"src/x.py": "x"}}, OK]})
    out = go(repo, run)
    assert out["status"] == "done" and "is read-only but changed files" in calls[3].prompt
    assert "what reviewer wrote at review" in pipeline.git(out["worktree"], "stash", "list")


def test_an_error_result_still_counts_its_cost(repo):
    run, _ = fake({"dev_red": [RED, RED], "dev_green": [GREEN], "reviewer": [OK]})

    async def over_budget_once(name, prompt, cwd, model=None, resume=None):
        r = await run(name, prompt, cwd, model, resume)
        if name == "dev_red" and not resume:
            r.error = "dev_red failed: subtype=error_max_budget_usd"
        return r

    out = go(repo, over_budget_once)
    assert out["status"] == "done" and out["usd"] == 1.6
    first = next(x for x in record(out) if x.get("step") == "red")
    assert first["status"] == "failed" and first["usd"] == 0.5 and first["session"] == "s-dev_red"


def test_a_session_that_fails_to_open_is_not_an_approval(repo, workflows):
    workflows("spec", SPEC)
    run, _ = fake({"dev_green": [PRD], "reviewer": [OK]})
    with patch.object(roles, "interactive", lambda *a, **k: 1):
        out = go(repo, run, workflow="spec", chat=True)
    assert out["status"] == "stopped" and "ended with an error (exit 1)" in out["reason"]


def test_a_human_step_shows_whats_open_inside_a_workflow_step(repo, workflows):
    workflows("wrap", [{"id": "plan", "agent": "dev_green"}, {"id": "build", "workflow": "tdd", "needs": ["plan"]},
                       {"id": "approve", "human": "Check it.", "needs": ["build"], "back_to": "plan"}])
    run, _ = fake({"dev_green": [OK, GREEN] + [GREEN] * 2, "dev_red": [RED], "reviewer": [blocker("no overflow check")] * 3})
    out = go(repo, run, workflow="wrap")
    started = [x for x in record(out) if x.get("started") == "approve"]
    assert out["status"] == "stopped" and started[0]["shown"] == ["[blocker] no overflow check"]


def test_record_files_are_numbered_in_order(repo):
    run, _ = fake({"dev_red": [{"output": {"status": "needs_input", "summary": "no access"}}, RED], "dev_green": [GREEN], "reviewer": [OK]})
    go(repo, run)
    out = go(repo, run, "add-numbers")
    names = sorted(p.name for p in Path(out["worktree"], pipeline.RUNS, "add-numbers").glob("*.jsonl"))
    assert [n[:5] for n in names] == ["0001-", "0002-"]


def test_run_records_ride_beside_the_change_and_continue_on_another_machine(repo, tmp_path, monkeypatch):
    origin, laptop = tmp_path / "origin.git", tmp_path / "laptop"
    subprocess.run(["git", "clone", "-q", "--bare", repo, origin], check=True)
    subprocess.run(["git", "remote", "add", "origin", origin], cwd=repo, check=True)
    run, _ = fake({"dev_red": [{"output": {"status": "needs_input", "summary": "no access"}}]})
    assert go(repo, run)["status"] == "stopped"
    ref = "refs/jungle/runs/add-numbers"
    assert not [f for f in pipeline.git_paths(origin, "ls-tree", "-r", "--name-only", "jungle/add-numbers") if "runs" in f]
    assert len(pipeline.git(origin, "ls-tree", "--name-only", ref).split()) == 1  # pushed at the stop, beside the branch

    subprocess.run(["git", "clone", "-q", origin, laptop], check=True)  # another machine: no worktree, no record
    for kv in (["user.name", "dev"], ["user.email", "dev@x"]):
        subprocess.run(["git", "config", *kv], cwd=laptop, check=True)
    monkeypatch.setattr(pipeline, "WORKTREES", tmp_path / "laptop-worktrees")
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    out = go(laptop, run, "add-numbers")
    assert out["status"] == "done" and "The run stopped here (red needs something" in calls[0].prompt  # restored
    assert len(pipeline.git(origin, "ls-tree", "--name-only", ref).split()) == 2
    assert pipeline.cost(str(repo)) == [("add-numbers", 4, 1.6)]  # fetched; the first run counts once


URL = "https://github.com/o/r/pull/1"


def github(repo, tmp_path, monkeypatch, replies=()):
    """An origin, and a fake `gh` with one PR, open once it's created, whose conversation is `replies`. Returns each
    call: its first two arguments, the whole call, and the branch's last commit on origin at the time."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "clone", "-q", "--bare", repo, origin], check=True)
    subprocess.run(["git", "remote", "add", "origin", origin], cwd=repo, check=True)
    calls = []

    def gh(cwd, *args):
        calls.append((args[:2], args, pipeline.git(origin, "log", "-1", "--format=%s", "jungle/add-numbers")))
        if args[0] == "api":
            return SimpleNamespace(returncode=0, stdout="".join(json.dumps(r) + "\n" for r in replies if "/issues/" in args[2]), stderr="")
        made = any(c[0] == ("pr", "create") for c in calls)
        return SimpleNamespace(returncode=0 if made or args[1] != "view" else 1, stdout=URL if made else "", stderr="")
    monkeypatch.setattr(host, "gh", gh)
    return calls


def test_every_step_is_pushed_and_the_pr_is_a_draft_until_the_end(repo, tmp_path, monkeypatch):
    calls = github(repo, tmp_path, monkeypatch)
    run, _ = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    assert go(repo, run)["pr"] == URL
    create = [c for c in calls if c[0] == ("pr", "create")]
    assert len(create) == 1 and "--draft" in create[0][1] and create[0][2] == "red: dev_red did it"  # from red's push
    assert [c[0] for c in calls[-2:]] == [("pr", "edit"), ("pr", "ready")]


def theirs(origin):
    """Someone else pushes a commit to the change's branch."""
    ref = "refs/heads/jungle/add-numbers"
    base = ref if pipeline.git_ok(origin, "rev-parse", "-q", "--verify", ref) else "main"
    c = pipeline.git(origin, "-c", "user.name=o", "-c", "user.email=o@x", "commit-tree", f"{base}^{{tree}}", "-p", base, "-m", "theirs")
    pipeline.git(origin, "update-ref", ref, c)


def refuse(origin, when):
    """The origin refuses a ref when this shell test passes; $1 is the ref, and $3 its new commit."""
    (origin / "hooks/update").write_text(f"#!/bin/sh\nif {when}; then exit 1; fi\n")
    (origin / "hooks/update").chmod(0o755)


def test_a_rejected_branch_stops_the_run_before_the_next_step(repo, tmp_path, monkeypatch):
    github(repo, tmp_path, monkeypatch)
    origin = tmp_path / "origin.git"
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})

    async def raced(name, *a, **kw):  # two people run the change, and the other pushes first
        theirs(origin)
        return await run(name, *a, **kw)
    out = go(repo, raced)
    assert out["status"] == "stopped" and [c.name for c in calls] == ["dev_red"]
    assert "someone else may have pushed to it" in out["reason"] and out["next"] == pipeline.next_steps("rejected", "add-numbers")
    assert not pipeline.git_ok(origin, "rev-parse", "-q", "--verify", "refs/jungle/runs/add-numbers")  # not without its commits
    with pytest.raises(SystemExit, match="diverged"):
        go(repo, run, "add-numbers")
    pipeline.git(out["worktree"], "pull", "-q", "--no-rebase", "--no-edit", "origin", "jungle/add-numbers")
    assert go(repo, run, "add-numbers")["status"] == "done" and [c.name for c in calls] == ["dev_red", "dev_green", "reviewer"]


@pytest.mark.parametrize("commit, red, reason", [
    ("remove the change folder", RED, "origin rejected jungle/add-numbers"),  # at the end
    ("the last attempt", {**RED, "output": {"status": "needs_input", "summary": "no access"}}, "no access"),  # while stopping
])
def test_a_branch_rejected_at_the_end_or_while_stopping_is_one_ordinary_stop(repo, tmp_path, monkeypatch, capsys, commit, red, reason):
    calls = github(repo, tmp_path, monkeypatch)
    refuse(tmp_path / "origin.git", f'[ "$1" = refs/heads/jungle/add-numbers ] && git log -1 --format=%s "$3" | grep -q "{commit}"')
    run, _ = fake({"dev_red": [red], "dev_green": [GREEN], "reviewer": [OK]})
    out = go(repo, run)
    assert out["status"] == "stopped" and reason in out["reason"] and ("pr", "ready") not in [c[0] for c in calls]
    assert (out["reason"] + capsys.readouterr().out).count("origin rejected jungle/add-numbers") == 1  # said, and only once


def test_a_branch_rejected_at_a_human_step_isnt_taken_for_approval(repo, workflows, tmp_path, monkeypatch):
    workflows("spec", SPEC)
    github(repo, tmp_path, monkeypatch)
    run, _ = fake({"dev_green": [PRD], "reviewer": [OK]})
    shown = pipeline.Runner.shown
    with patch.object(pipeline.Runner, "shown", lambda self: theirs(tmp_path / "origin.git") or shown(self)):
        assert "origin rejected" in go(repo, run, workflow="spec")["reason"]
    assert go(repo, run, "add-numbers")["reason"].endswith("is waiting for the developer")  # brought up to date, it asks


@pytest.mark.parametrize("offline", [True, False])
def test_offline_or_a_host_that_refuses_run_records_is_only_a_warning(repo, tmp_path, monkeypatch, capsys, offline):
    github(repo, tmp_path, monkeypatch)
    monkeypatch.setattr(host, "usable", lambda: False)
    if offline:
        shutil.rmtree(tmp_path / "origin.git")
    else:
        refuse(tmp_path / "origin.git", 'case "$1" in refs/jungle/*) true;; *) false;; esac')
    run, _ = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    assert go(repo, run)["status"] == "done" and "couldn't push" in capsys.readouterr().out


def test_the_last_commit_removes_the_change_folder_and_the_pr_links_to_the_one_before(repo, workflows, tmp_path, monkeypatch):
    calls = github(repo, tmp_path, monkeypatch)
    write = {"id": "write", "agent": "dev_green"}
    workflows("note", [write])
    run, prompts = fake({"dev_green": [{"files": {"changes/add-numbers/notes.md": "Ints only.\n", **GREEN["files"]}}, OK]})
    out = go(repo, run, workflow="note")
    wt, show = out["worktree"], lambda *a: pipeline.git(out["worktree"], "show", *a)
    assert out["status"] == "done" and not Path(wt, "changes/add-numbers").exists() and Path(wt, "src/calc.py").is_file()
    last = show("-s", "--format=%P %s").split(" ", 1)
    assert last[1] == "add-numbers: remove the change folder" and show(f"{last[0]}:changes/add-numbers/notes.md") == "Ints only."
    body = next(c[1][-1] for c in reversed(calls) if c[0] == ("pr", "edit"))
    assert f"https://github.com/o/r/tree/{last[0]}/changes/add-numbers" in body
    assert calls[-1][2] == last[1]  # pushed before the PR is marked ready

    Path(wt, ".jungle/workflows/note.yaml").write_text(yaml.safe_dump({"name": "note", "steps": [write, {**write, "id": "more", "needs": ["write"]}]}))
    assert go(repo, run, "add-numbers")["status"] == "done"  # the workflow has a new step, which gets the documents back
    assert "is:\n\nadd numbers" in prompts[1].prompt and show("HEAD^:changes/add-numbers/notes.md") == "Ints only."
    assert not Path(wt, "changes/add-numbers").exists()


def test_a_change_that_is_only_documents_keeps_them(repo, workflows):
    workflows("spec", [{"id": "write", "agent": "dev_green"}])
    run, _ = fake({"dev_green": [{"files": {"changes/add-numbers/spec.md": "# Spec\n"}}]})
    out = go(repo, run, workflow="spec")  # they're what its PR is for, and a later change may read them from main
    assert out["status"] == "done" and "changes/add-numbers/spec.md" in pipeline.git_paths(out["worktree"], "ls-tree", "-r", "--name-only", "HEAD")


def test_a_waiting_human_step_asks_on_the_pr(repo, workflows, tmp_path, monkeypatch):
    workflows("spec", SPEC)
    calls = github(repo, tmp_path, monkeypatch)
    run, _ = fake({"dev_green": [PRD], "reviewer": [OK]})
    assert go(repo, run, workflow="spec")["status"] == "stopped"
    comment = [c[1] for c in calls if c[0] == ("pr", "comment")]
    assert len(comment) == 1 and "Q1: ints only?" in comment[0][-1]
    assert comment[0][-1].endswith("**Next steps:**\n" + "\n".join(f"- {x}" for x in pipeline.next_steps("waiting", "add-numbers"))
                                   + "\n\n" + host.MARK)


def test_a_waiting_step_quotes_the_writers_document(repo, workflows, tmp_path, monkeypatch):
    (repo / ".jungle/templates").mkdir()
    (repo / ".jungle/templates/prd.md").write_text("# PRD\n\n## Open questions\nEach, with a proposed answer.\n")
    workflows("spec", [{**SPEC[0], "template": "prd.md"}, *SPEC[1:]])
    calls = github(repo, tmp_path, monkeypatch)
    doc = "# PRD\n\n## Open questions\n### Q1: ints only?\nFloats would need rounding rules.\n\nProposed: yes\n"
    run, _ = fake({"dev_green": [{"files": {"changes/add-numbers/prd.md": doc},
                                  "output": {"status": "done", "summary": "wrote it", "questions": ["Q1: ints only?"]}}],
                   "reviewer": [OK]})
    out = go(repo, run, workflow="spec")
    comment = next(c[1][-1] for c in calls if c[0] == ("pr", "comment"))
    assert "### Q1: ints only?\nFloats would need rounding rules.\n\nProposed: yes" in comment and "- Q1: ints only?" not in comment
    assert out["asked"] in comment and out["next"] == pipeline.next_steps("waiting", "add-numbers", "changes/add-numbers/prd.md")


def test_a_human_step_shows_whats_open_in_an_earlier_workflow_and_the_answer_goes_back_to_its_document(repo, workflows):
    (repo / ".jungle/templates").mkdir()
    for name in ("api", "tasks"):
        (repo / f".jungle/templates/{name}.md").write_text(f"# {name}\n\n## Open questions\nEach, with a proposed answer.\n")
        steps = [{"id": "write", "agent": "dev_green", "template": f"{name}.md"}]
        workflows(name, steps + [{"id": "review", "human": "Read it.", "needs": ["write"], "back_to": "write"}] * (name == "tasks"))
    workflows("design", [{"id": "api", "workflow": "api"}, {"id": "tasks", "workflow": "tasks", "needs": ["api"]}])
    wrote = lambda name, q: {"files": {f"changes/add-numbers/{name}.md": f"# {name}\n\n## Open questions\n### {q}\nWhy {name} asks.\n"},  # noqa: E731
                             "output": {"status": "done", "summary": "wrote it", "questions": [q]}}
    api = wrote("api", "Q1: PUT or PATCH?")
    api["output"]["findings"] = [{"severity": "major", "issue": "no paging"}]
    run, calls = fake({"dev_green": [api, wrote("tasks", "Q1: one PR?"), FOLDED]})
    out = go(repo, run, workflow="design")
    assert out["reason"] == "tasks/review is waiting for the developer"
    assert next(x for x in record(out) if x.get("started") == "tasks/review")["shown"] == ["Q1: PUT or PATCH?", "Q1: one PR?", "[major] no paging"]
    assert "Why api asks." in out["asked"] and "Why tasks asks." in out["asked"]  # each quoted from its own document
    assert "- [major] no paging" in out["asked"]
    assert "changes/add-numbers/api.md and changes/add-numbers/tasks.md" in out["next"][0]
    Path(out["worktree"], "changes/add-numbers/answers.md").write_text("Q1, the API: PATCH\n")
    out = go(repo, run, "add-numbers")
    assert out["status"] == "done" and len(calls) == 3 and out["open"] == []  # shown once, so settled
    assert "- changes/add-numbers/api.md: Q1: PUT or PATCH?" in calls[2].prompt and "tasks.md: Q1" not in calls[2].prompt


def test_replies_on_the_pr_reach_the_writer(repo, workflows, tmp_path, monkeypatch):
    workflows("spec", SPEC)
    replies = []
    calls = github(repo, tmp_path, monkeypatch, replies)
    run, agents = fake({"dev_green": [PRD, FOLDED], "reviewer": [OK, OK]})
    go(repo, run, workflow="spec")
    asked = next(c[1][-1] for c in calls if c[0] == ("pr", "comment"))
    replies += [{"who": "dev", "bot": False, "at": "2999-01-01T00:00:00Z", "body": "Q1 - ints only"},
                {"who": "dev", "bot": False, "at": "2999-01-01T00:00:01Z", "body": asked},  # the runner's own comment
                {"who": "ci", "bot": True, "at": "2999-01-01T00:00:02Z", "body": "coverage 90%"},
                {"who": "dev", "bot": False, "at": "2000-01-01T00:00:00Z", "body": "before the question"}]
    out = go(repo, run, "add-numbers")  # no edit to the documents: the reply is the change
    assert out["status"] == "done" and [c.name for c in agents] == ["dev_green", "reviewer", "dev_green", "reviewer"]
    assert "Q1 - ints only" in agents[2].prompt and "coverage" not in agents[2].prompt
    answers = Path(out["worktree"], "changes/add-numbers/answers.md").read_text()
    assert answers.count("\n## dev,") == 1 and "before the question" not in answers


def test_discard_frees_the_id_and_keeps_the_cost(repo, tmp_path):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "clone", "-q", "--bare", repo, origin], check=True)
    subprocess.run(["git", "remote", "add", "origin", origin], cwd=repo, check=True)
    run, _ = fake({"dev_red": [{"output": {"status": "needs_input", "summary": "no access"}}]})
    wt = go(repo, run)["worktree"]
    pipeline.discard(str(repo), "add-numbers")
    assert not Path(wt).exists() and not pipeline.git_ok(repo, "rev-parse", "-q", "--verify", "jungle/add-numbers")
    refs = pipeline.git(origin, "for-each-ref", "--format=%(refname)").split()
    assert "refs/heads/jungle/add-numbers" not in refs and [r for r in refs if r.startswith("refs/jungle/runs/add-numbers.discarded-")]
    assert pipeline.cost(str(repo)) == [("add-numbers", 1, 0.5)]  # what it spent still counts
    run, calls = fake({"dev_red": [RED], "dev_green": [GREEN], "reviewer": [OK]})
    assert go(repo, run)["status"] == "done" and "The run stopped here" not in calls[0].prompt  # a fresh start


def test_a_new_change_starts_from_origins_main_unless_the_checkout_has_commits_of_its_own(repo, tmp_path):
    origin, other = tmp_path / "origin.git", tmp_path / "other"
    subprocess.run(["git", "clone", "-q", "--bare", repo, origin], check=True)
    subprocess.run(["git", "remote", "add", "origin", origin], cwd=repo, check=True)
    subprocess.run(["git", "clone", "-q", origin, other], check=True)
    upstream(other, {"merged.md": "last week\n"})  # merged on origin, not pulled here
    subprocess.run(["git", "push", "-q", "origin", "HEAD"], cwd=other, check=True)
    assert Path(pipeline.worktree(str(repo), "behind", "a task"), "merged.md").is_file()
    (repo / "mine.txt").write_text("unpushed\n")
    pipeline.commit(repo, "mine", bot=False)  # diverged: the developer's commit wins
    wt = pipeline.worktree(str(repo), "diverged", "a task")
    assert Path(wt, "mine.txt").is_file() and not Path(wt, "merged.md").exists()


def test_a_stop_counts_as_over_once_a_step_has_a_result_since(repo):
    r = pipeline.Runner.__new__(pipeline.Runner)
    r.rec = SimpleNamespace(lines=[{"run": "x"}, {"stop": "green"}])
    assert r.stopped() == {"stop": "green"}
    r.rec.lines.append({"step": "green", "agent": "dev_green", "status": "done", "by": "developer"})
    assert r.stopped() is None


SERVICE = """---
type: service
title: Calc
description: Adds numbers.
repo: git@github.com:o/calc.git
owner_team: maths
depends_on: []
---
# Calc

## Purpose
Adds numbers.

## Boundaries
Owns arithmetic.

## Invariants
add() never rounds.
"""


@pytest.fixture
def wiki(repo, tmp_path, monkeypatch):
    """The repo as the org repo, and the product repo in its `repos:`. `jungle sync`, a subprocess, clones under $HOME."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(roles, "CACHE", tmp_path / "home/.jungle/cache")
    product = upstream(tmp_path / "product", {"src/calc.py": CALC_SRC})
    (repo / ".jungle/config.yaml").write_text(f"pack: .\nrepos: [file://{product}]\n")
    pipeline.commit(repo, "the org repo", bot=False)
    return repo, product


def test_wiki_seed_records_where_it_read_the_repo(wiki, tmp_path):
    repo, product = wiki
    run, calls = fake({"librarian": [{"files": {"services/calc.md": SERVICE}}], "critic": [OK]})
    out = go(repo, run, "seed product", workflow="wiki-seed")
    head = pipeline.git(product, "rev-parse", "HEAD")
    assert out["status"] == "done", out["reason"]
    assert Path(out["worktree"], "changes/seed-product/merged.md").read_text() == f"# Seeded at\n\n## product @ {head}\n"
    assert f"{tmp_path}/home/.jungle/cache/product: seeded at {head[:12]}" in calls[0].prompt and "--only services decisions" in calls[0].prompt


def test_wiki_seed_adds_its_repo_to_repos(wiki, tmp_path):
    repo, product = wiki
    other = upstream(tmp_path / "other", {"src/calc.py": CALC_SRC})
    run, _ = fake({"librarian": [{"files": {"services/calc.md": SERVICE}}], "critic": [OK]})
    out = go(repo, run, f"seed file://{other}.", workflow="wiki-seed")
    assert out["status"] == "done", out["reason"]
    assert Path(out["worktree"], ".jungle/config.yaml").read_text() == f"pack: .\nrepos: [file://{product}, file://{other}]\n"
    assert f"## other @ {pipeline.git(other, 'rev-parse', 'HEAD')}" in Path(out["worktree"], f"changes/{out['change']}/merged.md").read_text()


def test_knowledge_takes_in_what_merged_since_the_last_run(wiki):
    repo, product = wiki
    seed = fake({"librarian": [{"files": {"services/calc.md": SERVICE}}], "critic": [OK]})[0]
    assert go(repo, seed, "seed product", workflow="wiki-seed")["status"] == "done"
    pipeline.git(repo, "merge", "-q", "--ff-only", "jungle/seed-product")
    upstream(product, {"src/calc.py": CALC_SRC + "# rounds half to even\n"}, "Merge pull request #1: rounding")
    run, calls = fake({"librarian": [{"files": {"services/calc.md": SERVICE + "Rounds half to even, not yet for refunds.\n"}},
                                     {"files": {"services/calc.md": SERVICE + "Rounds half to even, as the bank does.\n"}},
                                     {"files": {"services/calc.md": SERVICE + "Rounds half to even, as the bank does.\n"}}],
                       "critic": [blocker("services/calc.md: says what the code does, not why"), OK]})
    out = go(repo, run, "week one", workflow="knowledge")
    assert out["status"] == "done", out["reason"]
    assert [c.name for c in calls] == ["librarian", "librarian", "critic", "librarian", "critic"]
    merged = Path(out["worktree"], "changes/week-one/merged.md").read_text()
    assert merged.count("\n- ") == 1 and "Merge pull request #1: rounding" in merged  # only what merged after the seed
    assert "product: 1 merged since" in calls[0].prompt and "--only services features decisions lessons concepts" in calls[0].prompt
    assert '"not yet" marks this as transient' in calls[1].prompt  # the page check, inside the gate
    assert "Judge the work against this rubric:\n\n# Knowledge rubric" in calls[2].prompt and "critique sent this back" in calls[3].prompt
    pipeline.git(repo, "merge", "-q", "--ff-only", "jungle/week-one")
    out = go(repo, run, "week two", workflow="knowledge")
    assert out["status"] == "stopped" and out["reason"].startswith("merged failed: Nothing has merged since the last run.")


def test_knowledge_finds_the_documents_of_what_merged(wiki):
    """Each finished change removed its folder in its last commit, so they're in its branch's history: in main's after a
    merge commit, and behind the PR's own ref on GitHub after a squash."""
    repo, product = wiki
    git = lambda *a: pipeline.git(product, "-c", "user.name=o", "-c", "user.email=o@x", *a)  # noqa: E731
    (repo / "changes/seed").mkdir(parents=True)
    (repo / "changes/seed/merged.md").write_text(f"## product @ {git('rev-parse', 'HEAD')}\n")
    pipeline.commit(repo, "seeded", bot=False)
    main, at = git("branch", "--show-current"), {}
    for change, n in (("round-it", 1), ("sum-it", 2)):
        git("switch", "-qc", f"jungle/{change}")
        upstream(product, {f"changes/{change}/intent.md": "why\n", f"src/{n}.py": ""}, "the change")
        at[change] = git("rev-parse", "HEAD")
        git("rm", "-rq", "changes")
        git("commit", "-qm", f"{change}: remove the change folder")
        git("update-ref", f"refs/pull/{n}/head", "HEAD")
        git("switch", "-q", main)
        if n == 1:
            git("merge", "-q", "--no-ff", "-m", f"Merge pull request #1 from o/jungle/{change}", f"jungle/{change}")
        else:
            git("merge", "-q", "--squash", f"jungle/{change}")
            git("commit", "-qm", f"{change}: sum it (#2)")
        git("branch", "-qD", f"jungle/{change}")
    run, calls = fake({"librarian": [{"files": {"services/calc.md": SERVICE + "Rounds half to even.\n"}}], "critic": [OK]})
    out = go(repo, run, "week one", workflow="knowledge")
    assert out["status"] == "done", out["reason"]
    merged = Path(out["worktree"], "changes/week-one/merged.md").read_text()
    assert all(f"- `git show {sha[:12]}:changes/{change}/`" in merged for change, sha in at.items()), merged


def test_standards_go_through_the_critic_to_the_architect(repo):
    standard = ("---\ntype: standard\ntitle: Integer money\ndescription: Money is never a float.\n---\n# Integer money\n\n"
                "## Rule\nMoney is integer minor units.\n\n## Why\nFloats round.\n\n## How to check\nNo float money fields.\n")
    cited = "Q1: standards/integer-money.md is changed; cited by decisions/refunds.md"
    doc = f"# Standards\n\n## Open questions\n- {cited}. Proposed: leave the page; it still holds.\n"
    run, calls = fake({"librarian": [{"files": {"standards/integer-money.md": standard,
                                                "changes/seed-standards-from-the-org-guide/standards.md": doc},
                                      "output": {"status": "done", "summary": "drafted", "questions": [cited]}}], "critic": [OK]})
    out = go(repo, run, "seed standards from the org guide", workflow="standards")
    assert out["status"] == "stopped" and "review is waiting for the developer" in out["reason"]
    assert "jungle gate --only standards changes" in calls[0].prompt and "No duplicates" in calls[1].prompt
    assert next(x for x in record(out) if x.get("started") == "review")["shown"] == [cited]  # the architect sees the cited pages
    assert "Proposed: leave the page" in out["asked"]  # quoted from the librarian's document, as written there
    assert go(repo, run, "seed-standards-from-the-org-guide")["status"] == "done"
