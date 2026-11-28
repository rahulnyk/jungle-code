"""`jungle check` on the shipped files and on broken ones, and `jungle gate`."""
import subprocess
import sys
import textwrap

import pytest

import jungle
import pipeline
import roles
from test_pipeline import CALC_SRC, CALC_TEST, TEST_CMD, repo  # noqa: F401  (repo is a fixture)


def write(path, text):
    path.write_text(textwrap.dedent(text).lstrip())
    return path


def test_shipped_files_pass(capsys):
    assert jungle.main(["check"]) == 0
    assert "3. review: reviewer  [back to green]" in capsys.readouterr().out


def test_agents_load_as_before():
    r = roles.load_agent("reviewer")
    assert (r.model, r.tools, r.budget_usd, r.max_turns) == ("claude-sonnet-5-5", "read", 1, 30)
    assert r.prompt.startswith("You are a code reviewer.")
    assert roles.load_agent("dev_green").tools == "write"


def test_bad_agent(tmp_path):
    a = write(tmp_path / "helper.md", """
        ---
        name: other
        description: x
        model: claude-haiku-5-5
        tools: wrte
        skills: [no-such-skill]
        ---
        Do it.
        """)
    errs = jungle.check_agent(a)
    assert len(errs) == 3 and "file name" in errs[0] and "tools" in errs[1] and "no-such-skill" in errs[2]
    write(a, "---\nname: helper\nmodle: x\n---\nDo it.\n")
    assert "'modle'" in jungle.check_agent(a)[0]
    write(a, "Just a prompt.\n")
    assert "frontmatter" in jungle.check_agent(a)[0]
    write(a, "---\nname: helper\ndescription: x\nmodel: m\ntools: [read]\n---\nDo it.\n")
    assert jungle.check([a]) is False  # an error line, not a traceback


def test_bad_workflow(tmp_path):
    w = write(tmp_path / "w.yaml", """
        name: w
        steps:
          - {id: prd, agent: ghost, template: nope.md}
          - {id: crit, agent: [reviewer, dev_red], needs: [prd, specs], for_each: plan.md}
          - {id: both, agent: reviewer, run: make}
          - {id: sh, run: make, template: x.md}
          - {id: sub, workflow: nowhere, needs: [prd]}
          - {id: late, human: Read it., needs: [prd], back_to: sub}
          - {id: empty, human: ""}
        """)
    errs = "\n".join(jungle.check_workflow(w)[0])
    for expected in ["no agent 'ghost'",
                     "no template 'nope.md'",
                     "needs 'specs', which isn't a step",
                     "`for_each` goes on a workflow step",
                     "step both: needs exactly one of agent, run, workflow, human",
                     "unknown field(s) for a run step: ['template']",
                     "no workflow 'nowhere'",
                     "back_to must name a step it needs",
                     "step empty: `human` must say what the developer does",
                     "step empty: a human step needs `back_to`"]:
        assert expected in errs, expected


def test_cycle(tmp_path):
    w = write(tmp_path / "w.yaml", """
        name: w
        steps:
          - {id: a, run: x, needs: [b]}
          - {id: b, run: x, needs: [a]}
        """)
    errs, graph = jungle.check_workflow(w)
    assert "cycle" in errs[0] and graph == []


def test_workflow_that_calls_itself(tmp_path, monkeypatch):
    monkeypatch.setattr(jungle, "WORKFLOWS", tmp_path)
    write(tmp_path / "a.yaml", "name: a\nsteps:\n  - {id: s, workflow: b}\n")
    write(tmp_path / "b.yaml", "name: b\nsteps:\n  - {id: s, workflow: a}\n")
    assert "calls itself" in jungle.check_workflow(tmp_path / "a.yaml")[0][0]


def test_graph_numbers_steps_that_run_side_by_side(tmp_path):
    w = write(tmp_path / "w.yaml", """
        name: w
        steps:
          - {id: critique, agent: [reviewer, dev_red], needs: [prd], back_to: prd}
          - {id: prd, agent: dev_red}
          - {id: lint, run: make lint, needs: [prd]}
          - {id: review, human: Answer the open questions., needs: [critique, lint], back_to: prd}
          - {id: build, workflow: tdd, needs: [review], for_each: plan.md}
        """)
    assert jungle.check_workflow(w) == ([], [
        "  1. prd: dev_red",
        "  2. critique: reviewer, dev_red  [back to prd]",
        "  2. lint: run `make lint`",
        "  3. review: human  [back to prd]",
        "  4. build: workflow tdd, for each item in plan.md",
    ])


def test_gate(repo):
    (repo / "tests" / "test_calc.py").write_text(CALC_TEST)
    assert jungle.gate(str(repo), ["tests"], "fail", TEST_CMD) == (True, "ok")
    pipeline.commit(str(repo), "red")
    (repo / "src" / "calc.py").write_text(CALC_SRC)
    ok, report = jungle.gate(str(repo), ["tests"], "fail", TEST_CMD)
    assert not ok and "outside" in report
    ok, report = jungle.gate(str(repo), ["src"], "fail", TEST_CMD)
    assert not ok and "the tests pass" in report
    assert jungle.gate(str(repo), ["src"], "pass", TEST_CMD) == (True, "ok")


def test_design_opens_the_designer_with_its_skill(repo, monkeypatch):
    monkeypatch.setattr(jungle, "ROOT", repo)
    skill = repo / ".claude/skills/jungle-design/SKILL.md"
    seen = []
    monkeypatch.setattr(roles, "interactive", lambda name, prompt, cwd: seen.append((name, prompt, cwd, skill.is_file())) or 0)
    assert jungle.main(["design", "an agent that triages intents"]) == 0
    assert seen == [("designer", "an agent that triages intents", str(repo), True)]
    assert not skill.exists()  # copied for the session only
    assert "/.claude/skills/jungle-design/" in (repo / ".git/info/exclude").read_text()


def test_interactive_resumes_with_the_agents_prompt(monkeypatch):
    cmds = []
    monkeypatch.setattr(roles.subprocess, "run", lambda cmd, cwd: cmds.append(cmd) or subprocess.CompletedProcess(cmd, 0))
    assert roles.interactive("dev_green", "Answer the open questions.", "/w", resume="s1") == 0
    cmd = cmds[0]
    assert cmd[:2] == ["claude", "Answer the open questions."]  # before the variadic --allowed-tools
    assert cmd[cmd.index("--resume") + 1] == "s1" and cmd[cmd.index("--model") + 1] == "claude-opus-5-5"
    assert cmd[cmd.index("--append-system-prompt") + 1] == roles.load_agent("dev_green").prompt
    assert cmd[cmd.index("--allowed-tools") + 1:] == ["Read", "Grep", "Glob", "Edit", "Write", "Skill"]


def test_skills_replace_a_leftover_copy_but_not_the_repos_own(repo):
    own = repo / ".claude/skills/jungle-design"
    own.mkdir(parents=True)
    (own / "SKILL.md").write_text("stale\n")  # left by a killed run: not tracked
    with pipeline.skills(repo, ["jungle-design"]):
        assert (own / "SKILL.md").read_text() != "stale\n"
    assert not own.exists()
    own.mkdir(parents=True)
    (own / "SKILL.md").write_text("the repo's own\n")
    pipeline.git(repo, "add", "-f", ".claude")  # committed by the repo; the exclude line doesn't apply to it
    with pipeline.skills(repo, ["jungle-design"]):
        assert (own / "SKILL.md").read_text() == "the repo's own\n"
    assert own.exists()


def test_gate_red_check_for_a_pieces_acceptance_criteria(repo):
    pipeline.exclude(repo, "/.jungle/out/")  # as the runner does in a change's worktree
    (repo / ".jungle/out").mkdir(parents=True)
    (repo / ".jungle/out/item.md").write_text("### W1: add\n- AC-1: adds\n- AC-2: adds negatives\n")
    one = "def test_ac_1_adds():\n    from calc import add\n    assert add(2, 3) == 5\n"
    (repo / "tests/test_calc.py").write_text(one)
    ok, report = jungle.gate(str(repo), ["tests"], "fail", TEST_CMD)
    assert not ok and report.startswith("No test is named with AC-2.")
    (repo / "tests/test_calc.py").write_text(one + "\ndef test_ac_2_negatives():\n    assert -1 + -1 == -2\n")
    ok, report = jungle.gate(str(repo), ["tests"], "fail", TEST_CMD)
    assert not ok and report.startswith("The tests for AC-2 don't fail.")
    (repo / "tests/test_calc.py").write_text("from calc import add\n\n" + one.replace("    from calc import add\n", "")
                                             + "\ndef test_ac_2_negatives():\n    assert add(-1, -1) == -2\n")
    assert jungle.gate(str(repo), ["tests"], "fail", TEST_CMD) == (True, "ok")  # an import error fails the whole file


def test_gate_reads_the_repos_paths_and_test_command(repo):
    (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\npaths: {{tests: spec}}\n")
    (repo / "pytest.ini").write_text("[pytest]\npythonpath = src\ntestpaths = spec\n")
    pipeline.commit(str(repo), "this repo keeps its tests in spec/")
    (repo / "spec").mkdir()
    (repo / "spec/test_calc.py").write_text(CALC_TEST)
    assert jungle.gate(str(repo), ["tests"], "fail") == (True, "ok")
    pipeline.commit(str(repo), "red")
    ok, report = jungle.gate(str(repo), ["tests"], "fail")
    assert not ok and "nothing changed under ['spec']" in report


def test_run_and_cost_commands(repo, monkeypatch, capsys):
    import test_pipeline
    monkeypatch.chdir(repo)
    run, _ = test_pipeline.fake({"dev_red": [test_pipeline.RED], "dev_green": [test_pipeline.GREEN], "reviewer": [{}]})
    monkeypatch.setattr(roles, "run_role", run)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert jungle.main(["run", "add numbers", "--model", "dev_green=claude-sonnet-5-5"]) == 0
    assert "done: jungle/add-numbers" in capsys.readouterr().out
    assert jungle.main(["cost", "--by", "model"]) == 0
    assert "claude-sonnet-5-5" in capsys.readouterr().out
    assert jungle.main(["run", "x y", "--model", "ghost=m"]) == 1


def test_gate_red_needs_the_new_tests_in_the_failure(repo):
    (repo / "tests/test_calc.py").write_text(CALC_TEST)
    ok, report = jungle.gate(str(repo), ["tests"], "fail", f"{sys.executable} -m no_such_runner")
    assert not ok and "not in the new tests" in report


def test_cost_from_a_subdirectory_and_a_one_word_task(repo):
    import test_pipeline
    run, _ = test_pipeline.fake({"dev_red": [test_pipeline.RED], "dev_green": [test_pipeline.GREEN], "reviewer": [{}]})
    test_pipeline.go(repo, run)
    pipeline.git(repo, "merge", "-q", "--ff-only", "jungle/add-numbers")
    assert pipeline.cost(str(repo / "src")) == [("add-numbers", 3, 1.1)]
    with pytest.raises(SystemExit, match="describe the task in a few words"):
        pipeline.resolve(str(repo), "refactor")


def test_gate_after_a_stop_asks_about_the_developers_files_outside_it(repo, monkeypatch):
    wt = str(repo)
    (repo / "tests/test_calc.py").write_text(CALC_TEST)
    pipeline.commit(wt, "red", bot=False)
    base = pipeline.git(wt, "rev-parse", "HEAD")
    (repo / "src/calc.py").write_text(CALC_SRC)
    pipeline.commit(wt, "green: the last attempt, as the run stopped")
    monkeypatch.setenv("JUNGLE_BASE", base)
    monkeypatch.setenv("JUNGLE_STOP", pipeline.git(wt, "rev-parse", "HEAD"))
    (repo / "docs.md").write_text("committed by the developer\n")
    pipeline.commit(wt, "my docs", bot=False)
    committed = (repo / ".gitignore").read_text()
    (repo / ".gitignore").write_text(committed + "mine\n")  # the developer says no
    (repo / "notes.md").write_text("mine\n")  # the developer says yes
    (repo / 'say "hi".md').write_text("mine\n")  # new, a name git quotes, and the developer says no
    monkeypatch.setattr(pipeline, "ask", lambda q: "notes.md" in q)
    ok, report = jungle.gate(wt, ["src"], "pass", TEST_CMD)
    assert ok and report.startswith(f"ok\n{pipeline.ASIDE} .gitignore, say \"hi\".md. They're in `git stash list`")
    assert (repo / ".gitignore").read_text() == committed and not (repo / 'say "hi".md').exists()  # untested
    assert pipeline.git_paths(wt, "diff", "--cached", "--name-only") == ["notes.md"]  # yes: part of the change, tested
    assert "jungle: your changes to .gitignore, say \"hi\".md, set aside" in pipeline.git(wt, "stash", "list")
    pipeline.commit(wt, "green: the developer's fix", bot=False)
    monkeypatch.delenv("JUNGLE_STOP")  # the agent's next attempt: no one is asked, and the developer's files stay theirs
    assert jungle.gate(wt, ["src"], "pass", TEST_CMD) == (True, "ok")
    (repo / "docs.md").write_text("an agent's edit\n")
    ok, report = jungle.gate(wt, ["src"], "pass", TEST_CMD)
    assert not ok and report == "files outside ['src']: ['docs.md']"
    pipeline.git(wt, "checkout", "-q", "HEAD", "--", "docs.md")
    (repo / ".gitignore").write_text(committed + "the run's\n")  # a step that may change it: tracked and tested
    assert jungle.gate(wt, ["src", ".gitignore"], "pass", TEST_CMD) == (True, "ok")
    pipeline.commit(wt, "a step's change")
    assert pipeline.git(wt, "diff", "stash@{0}^1", "stash@{0}", "--", ".gitignore").endswith("+mine")  # still theirs


def test_gate_takes_no_answer_as_no_and_names_files_literally(repo, monkeypatch):
    wt = str(repo)
    monkeypatch.setenv("JUNGLE_STOP", "1")
    for f in ("a[b].md", "ab.md", "c.md"):
        (repo / f).write_text("mine\n")
    answers = iter([False, True])  # no to a[b].md, yes to ab.md, then Ctrl-C at c.md

    def ask(q):
        if (x := next(answers, None)) is None:
            raise KeyboardInterrupt
        return x
    monkeypatch.setattr(pipeline, "ask", ask)
    assert pipeline.gate_scope(wt, ["src"]) == (["ab.md"], ["a[b].md", "c.md"]) and pipeline.uncommitted(wt) == ["ab.md"]


def test_gate_counts_only_the_stopped_attempts_commits(repo, monkeypatch):
    wt = str(repo)
    base = pipeline.git(wt, "rev-parse", "HEAD")
    (repo / "src/calc.py").write_text(CALC_SRC)
    (repo / "junk.md").write_text("the stopped attempt, outside src\n")
    pipeline.commit(wt, "green: the last attempt, as the run stopped")
    monkeypatch.setenv("JUNGLE_BASE", base)
    monkeypatch.setenv("JUNGLE_HEAD", pipeline.git(wt, "rev-parse", "HEAD"))
    (repo / "w0.md").write_text("another step's, since the stop\n")
    pipeline.commit(wt, "build/W0/red: done")
    with pytest.raises(pipeline.GateError, match=r"files outside \['src'\]: \['junk.md'\]$"):
        pipeline.gate_scope(wt, ["src"])  # the stopped attempt's file counts; the other step's w0.md doesn't
    pipeline.git(wt, "rm", "-q", "junk.md")
    pipeline.commit(wt, "the developer removes it", bot=False)
    assert pipeline.gate_scope(wt, ["src"]) == (["src/calc.py", "w0.md"], [])


def test_gate_that_fails_on_the_first_check_after_a_stop_says_so(repo, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    monkeypatch.setattr(jungle, "gate", lambda *a: 1 / 0)
    assert jungle.main(["gate", "--only", "tests", "--expect", "fail"]) == 1
    monkeypatch.setenv("JUNGLE_STOP", "1")
    assert jungle.main(["gate", "--only", "tests", "--expect", "fail"]) == pipeline.UNSETTLED
