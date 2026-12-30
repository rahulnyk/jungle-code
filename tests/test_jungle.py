"""`jungle check` on the shipped files and on broken ones, and `jungle gate`."""
import shlex
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

import jungle
import pipeline
import roles
from unittest.mock import patch

from test_pipeline import CALC_SRC, CALC_TEST, OK, SERVICE, TEST_CMD, fake, repo, upstream, workflows  # noqa: F401  (fixtures)


def write(path, text):
    path.write_text(textwrap.dedent(text).lstrip())
    return path


def test_version(capsys):
    with pytest.raises(SystemExit):
        jungle.main(["--version"])
    assert capsys.readouterr().out == f"jungle-code {pipeline.VERSION}\n"


def test_shipped_files_pass(capsys):
    assert jungle.main(["check"]) == 0
    assert "3. review: reviewer  [back to green]" in capsys.readouterr().out


def test_agents_load_as_before():
    r = roles.load_agent("reviewer")
    assert (r.model, r.tools, r.budget_usd, r.max_turns) == ("balanced", "read", 1, 30)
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


def test_check_a_document_against_its_template(tmp_path, capsys):
    t = write(tmp_path / "plan.md", """
        # Plan <!-- 15 words -->
        ## Pieces of work
        One heading per piece.
        ```yaml
        # a comment in a code block, not a heading
        ```
        ## Open questions <!-- 3 words -->
        """)
    d = write(tmp_path / "doc.md", "# Plan: refunds\n## Pieces of work\n### W1: a\n## Open questions\none two three four\n")
    assert jungle.main(["check", str(d), "--template", str(t)]) == 1
    assert capsys.readouterr().out == f"{d}: `Open questions` has 4 words, over the template's cap of 3\n"
    write(d, "# Plan: refunds\n## Pieces of work\n### W1: a <!-- a comment isn't counted -->\nmore words here, and still more\n## Open questions\nnone\n")
    assert jungle.main(["check", str(d), "--template", str(t)]) == 1
    assert "it has 16 words, over the template's cap of 15" in capsys.readouterr().out
    write(d, "# Plan\n## Open questions\nnone\n")
    assert jungle.main(["check", str(d), "--template", str(t)]) == 1
    assert "it has no `## Pieces of work` section" in capsys.readouterr().out


def test_check_a_wiki_page_against_its_template(tmp_path, capsys):
    """A page's frontmatter has a value for each key its template's frontmatter has; the frontmatter isn't counted
    as words or read for headings."""
    page = write(tmp_path / "payments.md", """
        ---
        type: service
        title: Payments
        description: Takes card payments.
        repo: git@github.com:o/payments.git
        owner_team:
        ---
        # Payments
        ## Purpose
        Takes card payments.
        ## Boundaries
        Owns charges; calls the [ledger](/services/ledger.md).
        ## Invariants
        A charge is captured once.
        """)
    assert jungle.main(["check", str(page), "--template", "wiki/service.md"]) == 1
    assert capsys.readouterr().out == f"{page}: its frontmatter has no `owner_team`\n{page}: its frontmatter has no `depends_on`\n"
    page.write_text(page.read_text().replace("owner_team:\n", "owner_team: payments\ndepends_on: [/services/ledger.md]\n"))
    assert jungle.main(["check", str(page), "--template", "wiki/service.md"]) == 0
    page.write_text(page.read_text() + "\n## Open questions\nIs it?\n")  # only the template's sections
    assert jungle.main(["check", str(page), "--template", "wiki/service.md"]) == 1
    assert capsys.readouterr().out.endswith("its `## Open questions` section isn't in its template; a page has only its template's sections\n")


def test_cycle(tmp_path):
    w = write(tmp_path / "w.yaml", """
        name: w
        steps:
          - {id: a, run: x, needs: [b]}
          - {id: b, run: x, needs: [a]}
        """)
    errs, graph = jungle.check_workflow(w)
    assert "cycle" in errs[0] and graph == []


def test_workflow_that_calls_itself(tmp_path):
    d = tmp_path / ".jungle/workflows"
    d.mkdir(parents=True)
    write(d / "a.yaml", "name: a\nsteps:\n  - {id: s, workflow: b}\n")
    write(d / "b.yaml", "name: b\nsteps:\n  - {id: s, workflow: a}\n")
    assert "calls itself" in jungle.check_workflow(d / "a.yaml", tmp_path)[0][0]


def test_check_looks_names_up_in_the_repo_first(tmp_path, capsys, monkeypatch):
    (tmp_path / ".jungle/agents").mkdir(parents=True)
    (tmp_path / ".jungle/workflows").mkdir()
    write(tmp_path / ".jungle/agents/writer.md", "---\nname: writer\ndescription: x\nmodel: deep\ntools: write\n---\nWrite it.\n")
    write(tmp_path / ".jungle/workflows/spec.yaml", "name: spec\nsteps:\n  - {id: w, agent: writer}\n  - {id: r, agent: reviewer, needs: [w]}\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("JUNGLE_PACK", raising=False)
    assert jungle.main(["check"]) == 0
    out = capsys.readouterr().out
    assert ".jungle/workflows/spec.yaml: ok" in out and f"{jungle.ROOT}/jungle_pack/workflows/tdd/workflow.yaml: ok" in out


def test_a_workflow_folder_holds_its_diagram_and_has_no_twin_file(tmp_path, capsys, monkeypatch):
    d = tmp_path / ".jungle/workflows/spec"
    d.mkdir(parents=True)
    w = write(d / "workflow.yaml", "name: spec\nsteps:\n  - {id: w, agent: dev_green}\n  - {id: r, agent: reviewer, needs: [w], back_to: w}\n"
                                   "  - {id: lint, run: make lint, needs: [w]}\n  - {id: ok, human: Read it., needs: [r, lint], back_to: w}\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("JUNGLE_PACK", raising=False)
    assert roles.workflow(tmp_path, "spec") == w and roles.workflows(tmp_path)["spec"] == w
    assert jungle.main(["check", str(w)]) == 1 and "diagram.md doesn't match it" in capsys.readouterr().out
    assert jungle.main(["check", str(w), "--mermaid"]) == 0
    assert '    s_lint[/"lint<br>run"/]\n    s_ok(["ok<br>human"])\n    s_w --> s_r\n' in (d / "diagram.md").read_text()
    assert "    s_r -.->|back to| s_w\n" in (d / "diagram.md").read_text()
    w.write_text(w.read_text().replace(", back_to: w", ""))
    assert jungle.main(["check", str(w)]) == 1  # the YAML moved on, so the diagram can't drift
    write(tmp_path / ".jungle/workflows/spec.yaml", "name: spec\nsteps:\n  - {id: w, agent: dev_green}\n")
    with pytest.raises(SystemExit, match="delete one"):
        roles.workflow(tmp_path, "spec")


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
        "  note: at review, prd's questions are only a list on the PR, answered there, because prd fills in no template",
    ])


def test_a_writers_template_needs_open_questions(tmp_path):
    (tmp_path / ".jungle/templates").mkdir(parents=True)
    write(tmp_path / ".jungle/templates/prd.md", "# PRD\n\n## Problem\nWhat's wrong.\n")
    write(tmp_path / ".jungle/templates/rubric.md", "# Rubric\n- Every claim is checked.\n")
    w = write(tmp_path / "w.yaml", """
        name: w
        steps:
          - {id: prd, agent: dev_green, template: prd.md}
          - {id: critique, agent: critic, template: rubric.md, needs: [prd], back_to: prd}
        """)
    errs = jungle.check_workflow(w, tmp_path)[0]
    assert errs == ["step prd: template 'prd.md' has no `Open questions` heading, where the writer's questions go for the developer to read"]
    (tmp_path / ".jungle/templates/prd.md").write_text("# PRD\n\n## Problem\nWhat's wrong.\n\n## Open questions\nEach, with a proposed answer.\n")
    assert jungle.check_workflow(w, tmp_path)[0] == []


def test_gate(repo):
    (repo / "tests" / "test_calc.py").write_text(CALC_TEST)
    assert jungle.gate(str(repo), ["tests"], "fail", TEST_CMD)[0]
    pipeline.commit(str(repo), "red")
    (repo / "src" / "calc.py").write_text(CALC_SRC)
    ok, report = jungle.gate(str(repo), ["tests"], "fail", TEST_CMD)
    assert not ok and "outside" in report
    ok, report = jungle.gate(str(repo), ["src"], "fail", TEST_CMD)
    assert not ok and "the tests pass" in report
    assert jungle.gate(str(repo), ["src"], "pass", TEST_CMD)[0]


def test_design_opens_the_designer_in_the_repo_with_its_skill(repo, monkeypatch):
    monkeypatch.chdir(repo / "src")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    skill = repo / ".claude/skills/jungle-design/SKILL.md"
    seen = []
    monkeypatch.setattr(roles, "interactive", lambda name, prompt, cwd, m: seen.append((name, prompt, cwd, m, skill.is_file())) or 0)
    assert jungle.main(["design", "an agent that triages intents"]) == 0
    assert seen == [("designer", f"an agent that triages intents\n\n{jungle.where(repo)}", str(repo), "claude-opus-5-5", True)]
    assert "this repo's own layer: put every file under .jungle/" in jungle.where(repo)
    monkeypatch.setenv("JUNGLE_PACK", "jungle_pack")  # jungle-code's own config names the org repo
    assert "the pack: put every file under jungle_pack/" in jungle.where(jungle.ROOT)  # jungle-code holds the example pack
    monkeypatch.delenv("JUNGLE_PACK")
    (repo / ".jungle/config.yaml").write_text("pack: .\n")
    pipeline.commit(repo, "the repo is the pack", bot=False)
    assert "the pack: put every file under ./" in jungle.where(repo)  # a pack's own checkout
    assert not skill.exists()  # copied for the session only
    assert "/.claude/skills/jungle-design/" in (repo / ".git/info/exclude").read_text()


def test_init_opens_the_designer_on_a_setup_procedure(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    seen = []
    monkeypatch.setattr(roles, "interactive", lambda name, prompt, cwd, m: seen.append((name, prompt, cwd)) or 0)
    monkeypatch.chdir(repo)
    assert jungle.main(["init", "git@github.com:org/jungle.git"]) == 0
    assert seen[0][1].startswith("Onboard the repo you're in onto the org repo git@github.com:org/jungle.git, following "
                                 "the repo procedure in the jungle-design skill's setup.md.") and "You're writing to" not in seen[0][1]
    (tmp_path / "org").mkdir()
    monkeypatch.chdir(tmp_path / "org")
    assert jungle.main(["init"]) == 0  # the org: the empty folder becomes the org repo's checkout
    assert seen[1][0] == "designer" and "following the org procedure" in seen[1][1] and str(roles.ENGINE / "jungle_pack") in seen[1][1]
    assert Path(seen[1][2]).resolve() == (tmp_path / "org").resolve() and (tmp_path / "org/.git").is_dir()


def test_interactive_resumes_with_the_agents_prompt(monkeypatch, capsys):
    cmds = []
    monkeypatch.setenv("JUNGLE_PACK", str(roles.ENGINE / "jungle_pack"))  # so finding the agent runs no git
    monkeypatch.setattr(roles.subprocess, "run", lambda cmd, cwd: cmds.append(cmd) or subprocess.CompletedProcess(cmd, 0))
    assert roles.interactive("dev_green", "Answer the open questions.", "/w", "claude-opus-5-5", resume="s1") == 0
    cmd = cmds[0]
    assert cmd[:2] == ["claude", "Answer the open questions."]  # before the variadic --allowed-tools
    assert cmd[cmd.index("--resume") + 1] == "s1" and "--fork-session" in cmd and cmd[cmd.index("--model") + 1] == "claude-opus-5-5"
    assert cmd[cmd.index("--append-system-prompt") + 1] == roles.load_agent("dev_green").prompt
    assert cmd[cmd.index("--allowed-tools") + 1:] == ["Read", "Grep", "Glob", "Edit", "Write", "Skill"]
    err = capsys.readouterr().err  # the lines around the session, so the developer knows how and why to end it
    assert "Opening Claude Code as dev_green. Type /exit" in err and "brings you back" in err and "Claude Code closed" in err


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


def test_a_pinned_skill_comes_from_its_repo_at_its_commit(repo, tmp_path, monkeypatch, capsys):
    up = upstream(tmp_path / "superpowers", {"skills/plans/SKILL.md": "v1\n", "LICENSE": "MIT\n"})
    v1 = pipeline.git(up, "rev-parse", "HEAD")
    upstream(up, {"skills/plans/SKILL.md": "v2\n"})
    monkeypatch.setattr(roles, "CACHE", tmp_path / "cache")
    cfg = repo / ".jungle/config.yaml"
    cfg.write_text(cfg.read_text() + f"skills:\n  plans: {{repo: 'file://{up}', path: skills/plans, commit: {v1}}}\n")
    monkeypatch.chdir(repo)
    assert jungle.missing_skills("step x", ["plans"], repo) == []
    assert jungle.main(["check"]) == 1 and "config: skill 'plans' is pinned without license" in capsys.readouterr().out
    cfg.write_text(cfg.read_text().replace(f"{v1}}}", f"{v1}, license: MIT}}"))
    assert jungle.main(["check"]) == 0 and capsys.readouterr()
    assert jungle.main(["sync"]) == 0 and capsys.readouterr().out == ""  # cloned, and nothing printed for scripts to misread
    shutil.rmtree(up)  # offline: the clone is used as it is
    with pipeline.skills(repo, ["plans"]):
        assert (repo / ".claude/skills/plans/SKILL.md").read_text() == "v1\n"
    assert not (repo / ".claude/skills/plans/.git").exists()


def test_tdd_red_check_for_a_pieces_acceptance_criteria(repo):
    red = 'python3 "$JUNGLE_WORKFLOW_DIR/tdd_red.py"'
    home = {"JUNGLE_WORKFLOW_DIR": str(jungle.ROOT / "jungle_pack/workflows/tdd"), "JUNGLE_CHANGE_DIR": "changes/c"}
    (repo / "changes/c").mkdir(parents=True)
    (repo / "changes/c/intent.md").write_text("add numbers\n")
    pipeline.commit(repo, "c: the intent", bot=False)
    pipeline.exclude(repo, "/.jungle/out/")  # as the runner does in a change's worktree
    (repo / ".jungle/out").mkdir(parents=True)
    (repo / ".jungle/out/item.md").write_text("### W1: add\n- AC-1: adds\n- AC-2: adds negatives\n")
    one = "def test_ac_1_adds():\n    from calc import add\n    assert add(2, 3) == 5\n"
    (repo / "tests/test_calc.py").write_text(one)
    rc, report = pipeline.sh(red, repo, home)
    assert rc and report.startswith("No test is named with AC-2.")
    (repo / "tests/test_calc.py").write_text(one + "\ndef test_ac_2_negatives():\n    assert -1 + -1 == -2\n")
    rc, report = pipeline.sh(red, repo, home)
    assert rc and report.startswith("The tests for AC-2 don't fail.")
    (repo / "tests/test_calc.py").write_text("from calc import add\n\n" + one.replace("    from calc import add\n", "")
                                             + "\ndef test_ac_2_negatives():\n    assert add(-1, -1) == -2\n")
    assert pipeline.sh(red, repo, home) == (0, "ok")  # an import error fails the whole file
    (repo / "src/calc.py").write_text(CALC_SRC)
    rc, report = pipeline.sh(red, repo, home)
    assert rc and "outside" in report  # the gate's own report
    pipeline.commit(repo, "red, then green")
    # A finding sends the piece back: its tests pass, and red adds one, elsewhere, that fails for the finding.
    (repo / "tests/test_big.py").write_text("from calc import add\n\ndef test_ac_2_big():\n    assert add(10**20, 1) == 1\n")
    assert pipeline.sh(red, repo, home) == (0, "ok")


def test_gate_reads_the_repos_paths_and_test_command(repo):
    (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\npaths: {{tests: spec}}\n")
    (repo / "pytest.ini").write_text("[pytest]\npythonpath = src\ntestpaths = spec\n")
    pipeline.commit(str(repo), "this repo keeps its tests in spec/")
    (repo / "spec").mkdir()
    (repo / "spec/test_calc.py").write_text(CALC_TEST)
    assert jungle.gate(str(repo), ["tests"], "fail")[0]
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


def test_a_waiting_run_ends_with_next_steps_and_the_menu_resumes_it(repo, workflows, monkeypatch, capsys):
    import test_pipeline
    workflows("spec", test_pipeline.SPEC)
    monkeypatch.chdir(repo)
    run, _ = test_pipeline.fake({"dev_green": [test_pipeline.PRD], "reviewer": [{}]})
    monkeypatch.setattr(roles, "run_role", run)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert jungle.main(["run", "add numbers", "--workflow", "spec"]) == 2
    out = capsys.readouterr().out
    assert out.startswith("stopped: review is waiting for the developer\n") and out.index("Open questions and findings:\n- Q1: ints only?") < out.index("Next steps:")
    assert out.endswith("Next steps:\n" + "".join(f"- {x}\n" for x in pipeline.next_steps("waiting", "add-numbers")))
    with pytest.raises(SystemExit) as e:  # no terminal, no menu
        jungle.main([])
    assert e.value.code == 2
    picks, words = iter(["more", "design", "resume a run", "add-numbers  (waiting)", "go through it with the writer",
                         "run a workflow", "spec"]), iter(["", "add more"])
    menus = []
    monkeypatch.setattr(jungle, "choose", lambda prompt, options: menus.append(options) or next(picks))
    monkeypatch.setattr(jungle, "typed", lambda prompt: next(words))
    helps = dict.fromkeys(["run", "cost", "design", "check", "discard", "init", "sync"], "")
    assert jungle.menu(helps) == ["run", "add-numbers", "--chat"]  # the empty design request went back to the top
    assert jungle.menu(helps) == ["run", "add more", "--workflow", "spec"]
    assert list(menus[0]) == ["run a workflow", "resume a run", "costs", "more"] and "design" in menus[1]
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(jungle, "choose", lambda prompt, options: (_ for _ in ()).throw(KeyboardInterrupt))  # Esc
    assert jungle.main([]) == 130


def test_gate_red_needs_the_new_tests_in_the_failure(repo):
    (repo / "tests/test_calc.py").write_text(CALC_TEST)
    ok, report = jungle.gate(str(repo), ["tests"], "fail", f"{sys.executable} -m no_such_runner")
    assert not ok and "not in the new tests" in report


def test_red_takes_a_java_failure_that_names_the_class_or_a_compile_error(repo):
    f = "tests/ReceiptServiceTest.java"
    (repo / f).write_text('class ReceiptServiceTest {\n  @DisplayName("AC-1 rounds") @Test void rounds() {}\n}\n')
    maven = lambda line: f"echo {shlex.quote(line)}; exit 1"  # noqa: E731
    failure = maven("[ERROR]   ReceiptServiceTest.rounds:42 expected: <1> but was: <2>")
    assert jungle.gate(str(repo), ["tests"], "fail", failure)[0]
    other = maven("[ERROR]   OldReceiptServiceTest.rounds:42 expected: <1> but was: <2>")  # another class
    assert "not in the new tests" in jungle.gate(str(repo), ["tests"], "fail", other)[1]
    # tdd's AC check: a class that doesn't exist yet fails the whole file, as a Python import error does
    pipeline.exclude(repo, "/.jungle/out/")
    (repo / ".jungle/out").mkdir(parents=True)
    (repo / ".jungle/out/item.md").write_text("### W1: receipts\n- AC-1: rounds\n")
    home = jungle.ROOT / "jungle_pack/workflows/tdd"
    for line in (f"[ERROR] /w/{f}:[2,8] cannot find symbol", f"/w/{f}:2: error: cannot find symbol"):  # Maven, Gradle
        (repo / ".jungle/config.yaml").write_text(yaml.safe_dump({"test_cmd": maven(line)}))
        pipeline.commit(repo, "config", ".jungle/config.yaml")
        assert pipeline.sh(f"python3 {home}/tdd_red.py", repo) == (0, "ok"), line


def test_cost_from_a_subdirectory_and_a_one_word_task(repo):
    import test_pipeline
    run, _ = test_pipeline.fake({"dev_red": [test_pipeline.RED], "dev_green": [test_pipeline.GREEN], "reviewer": [{}]})
    test_pipeline.go(repo, run)
    pipeline.git(repo, "merge", "-q", "--ff-only", "jungle/add-numbers")
    assert pipeline.cost(str(repo / "src")) == [("add-numbers", 3, 1.1)]
    with pytest.raises(SystemExit, match="describe the task in a few words"):
        pipeline.resolve(str(repo), "refactor")


def test_gate_holds_only_the_agents_changes_to_its_scope(repo):
    wt = str(repo)
    (repo / "src/calc.py").write_text(CALC_SRC)
    (repo / "tests/test_calc.py").write_text(CALC_TEST)
    (repo / 'say "hi".md').write_text("the developer's\n")  # a name git quotes
    pipeline.commit(wt, "my changes", bot=False)
    assert jungle.gate(wt, ["src"], "pass", TEST_CMD)[0]
    (repo / "a[b].md").write_text("an agent's edit\n")
    ok, report = jungle.gate(wt, ["src"], "pass", TEST_CMD)
    assert not ok and report == "files outside ['src']: ['a[b].md']"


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
    assert pipeline.gate_scope(wt, ["src"]) == ["src/calc.py", "w0.md"]


def test_the_script_template_passes_as_it_is(repo):
    env = {"JUNGLE_CHANGE_DIR": "changes/x", "JUNGLE_STEP": "spec", "JUNGLE_WORKFLOW_DIR": str(repo),
           "JUNGLE_IN": ".jungle/out/", "JUNGLE_OUT": ".jungle/out/spec.run.json", "JUNGLE_BASE": "HEAD"}
    assert pipeline.sh(f'python3 "{jungle.ROOT}/skills/jungle-design/script_template.py"', repo, env) == (0, "ok")


def test_sync_clones_the_org_repo_and_repos_then_fast_forwards(repo, tmp_path, monkeypatch, capsys):
    org, product = upstream(tmp_path / "org", {".jungle/config.yaml": f"repos: [file://{tmp_path}/product, file://{tmp_path}/gone]\n"}), \
        upstream(tmp_path / "product", {"x.py": "x\n"})
    monkeypatch.setattr(roles, "CACHE", tmp_path / "cache")
    monkeypatch.chdir(repo)
    (repo / ".jungle/config.yaml").write_text(f"pack: file://{org}\n")
    pipeline.commit(repo, "the org repo", bot=False)
    assert jungle.main(["sync"]) == 1  # one repo can't be cloned
    out = capsys.readouterr()
    assert out.out.split() == [str(tmp_path / "cache/org"), str(tmp_path / "cache/product")] and "can't clone" in out.err
    upstream(product, {"y.py": "y\n"})
    upstream(org, {".jungle/config.yaml": f"repos: [file://{product}]\n"})  # repos: comes from the org config
    assert jungle.main(["sync"]) == 0 and (tmp_path / "cache/product/y.py").is_file()


def test_gate_except_holds_a_step_out_of_some_folders_only(repo):
    (repo / "tests/test_calc.py").write_text(CALC_TEST)
    pipeline.commit(str(repo), "red")
    (repo / "src/calc.py").write_text(CALC_SRC)
    (repo / "README.md").write_text("add(a, b) adds.\n")
    assert jungle.gate(str(repo), None, "pass", TEST_CMD, ["tests"])[0]  # the code and the README
    (repo / "tests/test_calc.py").write_text(CALC_TEST + "\n")
    assert jungle.gate(str(repo), None, "pass", TEST_CMD, ["tests"]) == (
        False, "files in ['tests'], which this step may not change: ['tests/test_calc.py']")
    with pytest.raises(SystemExit):
        jungle.main(["gate", "--expect", "pass"])  # --only, --except or both


def test_a_wiki_step_may_not_add_transient_lines(repo):
    """wiki_pages.py, a wiki step's test command, fails on a transient marker in a line the step added, not in one
    the page had already."""
    pages = f'python3 "{jungle.ROOT}/workflows/wiki_pages.py"'
    page = repo / "services/calc.md"
    page.parent.mkdir()
    page.write_text(SERVICE.replace("add() never rounds.", "add() never rounds, for now (PAY-12)."))
    ok, report = jungle.gate(str(repo), ["services"], "pass", pages)
    assert not ok and '\nservices/calc.md: "for now" marks this as transient' in report
    page.write_text(SERVICE.replace("Adds numbers.\n\n", "Adds numbers. It's currently the only service.\n\n"))
    pipeline.commit(str(repo), "a page from before the check")
    page.write_text(page.read_text().replace("Owns arithmetic.", "Owns arithmetic, and nothing else."))
    assert jungle.gate(str(repo), ["services"], "pass", pages) == (True, "ok: 1 pages fit their templates, with nothing transient")


def test_the_engine_installs_as_a_tool_with_its_files(tmp_path):
    """A wheel, installed in a venv of its own, finds its agents, workflows, templates, skills and example pack. uv's
    cache supplies the dependencies, so it runs offline once `uv sync` has run."""
    uv = ["uv", "--offline", "-q"]
    if subprocess.run([*uv, "build", "--wheel", "-o", str(tmp_path), str(jungle.ROOT)]).returncode:
        pytest.skip("can't build offline: hatchling isn't in uv's cache yet")
    subprocess.run([*uv, "venv", str(tmp_path / "venv")], check=True)
    subprocess.run([*uv, "export", "--frozen", "--no-dev", "--no-emit-project", "--no-hashes", "--project",
                           str(jungle.ROOT), "-o", str(tmp_path / "pins.txt")], check=True)  # uv.lock's versions
    subprocess.run([*uv, "pip", "install", "--python", str(tmp_path / "venv"), "-c", str(tmp_path / "pins.txt"),
                    str(next(tmp_path.glob("*.whl")))], check=True)
    r = subprocess.run([str(tmp_path / "venv/bin/jungle"), "check"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "wiki-seed/workflow.yaml: ok" in r.stdout and "3. review: reviewer  [back to green]" in r.stdout


def test_run_stops_with_the_commands_that_fix_what_the_machine_lacks(tmp_path, monkeypatch, capsys):
    (tmp_path / "claude").write_text("#!/bin/sh\nexit 1\n")  # installed, not logged in; and no gh
    (tmp_path / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert roles.missing() == ["claude isn't logged in: claude auth login, or set ANTHROPIC_API_KEY",
                               "gh isn't installed: brew install gh, or see https://cli.github.com"]
    assert jungle.main(["run", "anything"]) == 1 and "Fix these, then run again." in capsys.readouterr().out


def test_an_older_engine_than_the_org_repo_needs_warns_and_carries_on(repo, workflows, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\nengine: 0.10\n")  # YAML reads 0.10 as 0.1
    workflows("look", [{"id": "look", "agent": "reviewer"}])
    assert jungle.older("0.9.1", "0.10.0") and not jungle.older(pipeline.VERSION, "0.1")
    run, _ = fake({"reviewer": [OK, OK]})
    with patch.object(roles, "run_role", run):
        assert jungle.main(["run", "look once", "--workflow", "look"]) == 0
        assert "upgrade" not in capsys.readouterr().err
        (repo / ".jungle/config.yaml").write_text(f"test_cmd: {TEST_CMD}\nengine: '99.0'\n")
        assert jungle.main(["run", "look again", "--workflow", "look"]) == 0
    assert f"needs jungle-code 99.0 or later, and this is {pipeline.VERSION}: run `{jungle.reinstall('99.0')}`" in capsys.readouterr().err


def test_reinstall_names_the_tag_a_git_install_needs():
    url = '{"url": "ssh://git@github.com/o/jungle-code.git", "vcs_info": {"vcs": "git", "requested_revision": "v0.6.0"}}'
    with patch.object(jungle.metadata, "distribution", return_value=type("D", (), {"read_text": lambda s, n: url})()):
        assert jungle.reinstall("0.7.0") == "uv tool install --force git+ssh://git@github.com/o/jungle-code.git@v0.7.0"
