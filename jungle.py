"""The jungle CLI.

    jungle run <id | "task"> [--workflow w] [--chat]        # start or continue a change, from its repo
    jungle discard <id>                                     # close its PR, delete its branch and worktree
    jungle cost [<id>] [--by agent|model|step|workflow]     # what changes cost, from their run records
    jungle check [file ...]                  # no files: every agent and workflow this repo can use
    jungle check <workflow.yaml> --mermaid   # writes its diagram.md, a Mermaid flowchart of its steps
    jungle check <doc> --template t          # a document's sections and word caps, from its template
    jungle gate --only tests --expect fail   # a step's `check`: what changed, and the tests
    jungle gate --except tests --expect pass # anything but tests/; .gitignore keeps .env, .venv/ and the like out
    jungle design "<what you want>"          # opens the designer in your harness, in the repo you're in
    jungle sync                              # refreshes the clones of the org repo and repos:, and prints where they are
    jungle init [<org repo URL>]             # sets up the org repo, in an empty folder; or onboards the repo you're in
    jungle                                   # in a terminal: a menu of the commands above, picked with the arrow keys

`check` validates agent files (agents/*.md) and workflows (workflows/<name>/workflow.yaml, or workflows/<name>.yaml),
prints each workflow's step graph, and holds a folder workflow's diagram.md to it; `--mermaid` writes the diagram.
Names are looked up in the repo's .jungle/, then the pack, then jungle-code. The formats are in skills/jungle-design/reference.md.
"""
import asyncio
import argparse
import json
import os
import re
import sys
from graphlib import CycleError, TopologicalSorter
from importlib import metadata
from pathlib import Path

import yaml
from simple_term_menu import TerminalMenu

import pipeline
import roles

ROOT = Path(__file__).parent
STEP_TYPES = ("agent", "run", "workflow", "human")
FIELDS = {"id", *STEP_TYPES, "needs", "check", "back_to", "for_each"}
AGENT_FIELDS = {"template", "skills", "model"}  # what an agent step's agent is given


def missing_skills(where: str, skills, repo) -> list[str]:
    if not isinstance(skills, list):
        return [f"{where}: `skills` must be a list"]
    return [f"{where}: skill {s!r} isn't in any skills/, or pinned in config's `skills:`" for s in skills
            if not roles.find(repo, "skills", f"{s}/SKILL.md") and not roles.pinned(repo, s)]


def check_pins(repo) -> list[str]:
    """Every skill pinned in config's `skills:` says where it comes from, at which commit, under which licence."""
    errs = []
    for name, pin in (pipeline.config(repo).get("skills") or {}).items():
        pin = pin if isinstance(pin, dict) else {}
        if lacks := [k for k in roles.PIN if not str(pin.get(k) or "").strip()]:
            errs.append(f"config: skill {name!r} is pinned without {', '.join(lacks)}")
    return errs


def shown(p: Path) -> str:
    """A path as a person reads it: relative under here, absolute elsewhere, such as jungle-code's own files."""
    r = os.path.relpath(p)
    return str(p.resolve()) if r.startswith("..") else r


def check_agent(path: Path, repo=".") -> list[str]:
    try:
        a = roles.read_agent(path)
    except (OSError, ValueError, TypeError, yaml.YAMLError) as e:
        return [str(e)]
    errs = []
    if a.name != path.stem:
        errs.append(f"name {a.name!r} doesn't match the file name")
    if a.tools not in list(roles.TOOLS):
        errs.append(f"tools must be one of {sorted(roles.TOOLS)}, not {a.tools!r}")
    if not a.prompt:
        errs.append("the prompt is empty")
    return errs + missing_skills("skills", a.skills, repo)


def text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def needs(step: dict) -> list[str]:
    """The step's `needs`, or [] if it isn't a list of step IDs."""
    n = step.get("needs", [])
    return n if isinstance(n, list) and all(isinstance(x, str) for x in n) else []


def agent_names(step: dict) -> list:
    a = step["agent"]
    return a if isinstance(a, list) else [a]


def calls(path: Path) -> set[str]:
    """The workflows that a workflow file's steps call."""
    try:
        wf = yaml.safe_load(path.read_text())
        return {s["workflow"] for s in wf["steps"] if isinstance(s, dict) and isinstance(s.get("workflow"), str)}
    except (OSError, yaml.YAMLError, TypeError, KeyError):
        return set()


def calls_itself(path: Path, repo) -> bool:
    seen, todo = set(), calls(path)
    while todo:
        name = todo.pop()
        if name == roles.workflow_name(path):
            return True
        if name not in seen:
            seen.add(name)
            todo |= calls(p) if (p := roles.workflow(repo, name)) else set()
    return False


def check_step(s: dict, where: str, repo) -> list[str]:
    types = [t for t in STEP_TYPES if t in s]
    if len(types) != 1:
        return [f"{where}: needs exactly one of {', '.join(STEP_TYPES)}"]
    t = types[0]
    errs = []
    if unknown := set(s) - FIELDS - (AGENT_FIELDS if t == "agent" else set()):
        errs.append(f"{where}: unknown field(s) for a{'n' if t == 'agent' else ''} {t} step: {sorted(unknown)}")
    if t == "agent":
        names = agent_names(s)
        if not names or not all(text(n) for n in names):
            return errs + [f"{where}: `agent` must name an agent, or list agents to run side by side"]
        for n in names:
            path = roles.find(repo, "agents", f"{n}.md")
            if not path:
                errs.append(f"{where}: no agent {n!r} in any agents/")
            elif check_agent(path, repo):
                errs.append(f"{where}: agent {n!r} has errors; run jungle check {shown(path)}")
        if "template" in s and not (t_path := roles.find(repo, "templates", str(s["template"]))):
            errs.append(f"{where}: no template {s['template']!r} in any templates/")
        elif "template" in s and not re.search(r"^#+\s+Open questions\b", t_path.read_text(), re.M) and any(
                (p := roles.find(repo, "agents", f"{n}.md")) and not check_agent(p, repo) and roles.load_agent(n, repo).tools != "read"
                for n in names):  # a critic's template is its rubric
            errs.append(f"{where}: template {s['template']!r} has no `Open questions` heading, where the writer's questions "
                        "go for the developer to read")
        errs += missing_skills(where, s.get("skills", []), repo)
    elif t == "workflow" and not (text(s[t]) and roles.workflow(repo, s[t])):
        errs.append(f"{where}: no workflow {s[t]!r} in any workflows/")
    elif t in ("run", "human") and not text(s[t]):
        errs.append(f"{where}: `{t}` must say {'the command to run' if t == 'run' else 'what the developer does'}")
    if "for_each" in s and t != "workflow":
        errs.append(f"{where}: `for_each` goes on a workflow step; for one agent per item, call a one-step workflow")
    if t == "workflow" and {"check", "back_to"} & set(s):
        errs.append(f"{where}: a workflow step takes no `check` or `back_to`; loops go inside the workflow it calls")
    if t == "human" and "back_to" not in s:
        errs.append(f"{where}: a human step needs `back_to`, the writer whose session it resumes")
    errs += [f"{where}: `{f}` must be text" for f in ("check", "back_to", "for_each") if f in s and not text(s[f])]
    if not needs(s) and s.get("needs") not in (None, []):
        errs.append(f"{where}: `needs` must be a list of step IDs")
    return errs


def describe(s: dict) -> str:
    t = next(t for t in STEP_TYPES if t in s)
    line = {"agent": lambda: ", ".join(agent_names(s)), "run": lambda: f"run `{s['run']}`",
            "workflow": lambda: f"workflow {s['workflow']}", "human": lambda: "human"}[t]()
    if "for_each" in s:
        line += f", for each item in {s['for_each']}"
    tags = (["check"] if "check" in s else []) + ([f"back to {s['back_to']}"] if "back_to" in s else [])
    return f"{s['id']}: {line}" + (f"  [{'; '.join(tags)}]" if tags else "")


SHAPES = {"agent": '["{}"]', "run": '[/"{}"/]', "workflow": '[["{}"]]', "human": '(["{}"])'}


def diagram(wf: dict) -> str:
    """A folder workflow's diagram.md, generated from its workflow.yaml: the steps as a Mermaid flowchart, top down,
    with `needs` as arrows and `back_to` as dotted ones."""
    node = {s["id"]: "s_" + re.sub(r"\W", "_", s["id"]) for s in wf["steps"]}
    lines = []
    for s in wf["steps"]:
        t = next(t for t in STEP_TYPES if t in s)
        what = ", ".join(agent_names(s)) if t == "agent" else f"workflow {s[t]}" if t == "workflow" else t
        what += (f", for each item in {s['for_each']}" if "for_each" in s else "") + (" · check" if "check" in s else "")
        label = f"{s['id']}<br>{what}".replace('"', "#quot;")
        lines.append(f"    {node[s['id']]}{SHAPES[t].format(label)}")
    lines += [f"    {node[n]} --> {node[s['id']]}" for s in wf["steps"] for n in needs(s)]
    lines += [f"    {node[s['id']]} -.->|back to| {node[s['back_to']]}" for s in wf["steps"] if "back_to" in s]
    return (f"# {wf['name']}\n\n{wf.get('description') or ''}\n\n<!-- Generated from workflow.yaml by `jungle check "
            "<workflow.yaml> --mermaid`; `jungle check` fails when it doesn't match. -->\n\n```mermaid\nflowchart TD\n"
            + "\n".join(lines) + "\n```\n")


def check_diagram(path: Path, write: bool) -> list[str]:
    """A folder workflow's diagram.md must be what its workflow.yaml generates; `write` writes it first."""
    if path.name != "workflow.yaml":
        return ["only a folder workflow, workflows/<name>/workflow.yaml, has a diagram"] if write else []
    want, d = diagram(yaml.safe_load(path.read_text())), path.parent / "diagram.md"
    if write:
        d.write_text(want)
    return [] if d.is_file() and d.read_text() == want else [f"{d.name} doesn't match it; run jungle check {path} --mermaid"]


def check_workflow(path: Path, repo=".") -> tuple[list[str], list[str]]:
    """Returns (errors, the step graph as lines). Steps with the same number can run side by side."""
    try:
        wf = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError) as e:
        return [str(e)], []
    if not isinstance(wf, dict) or not isinstance(wf.get("steps"), list) or not wf["steps"]:
        return ["a workflow needs a name and a list of steps"], []
    errs = []
    if wf.get("name") != roles.workflow_name(path):
        errs.append(f"name {wf.get('name')!r} doesn't match its folder's or file's name")
    if unknown := set(wf) - {"name", "description", "steps"}:
        errs.append(f"unknown field(s): {sorted(unknown)}")
    steps = {}
    for i, s in enumerate(wf["steps"], 1):
        if not isinstance(s, dict) or not text(s.get("id")):
            errs.append(f"step {i} has no id")
        elif s["id"] in steps:
            errs.append(f"step {s['id']}: another step has this id")
        else:
            steps[s["id"]] = s
            errs += check_step(s, f"step {s['id']}", repo)
    errs += [f"step {sid}: needs {n!r}, which isn't a step" for sid, s in steps.items() for n in needs(s) if n not in steps]
    deps = {sid: {n for n in needs(s) if n in steps} for sid, s in steps.items()}
    ts = TopologicalSorter(deps)
    try:
        ts.prepare()
    except CycleError as e:
        return errs + [f"steps wait on each other in a cycle: {' → '.join(e.args[1])}"], []
    for sid, s in steps.items():
        if text(s.get("back_to")) and s["back_to"] not in pipeline.ancestors(sid, deps):
            errs.append(f"step {sid}: back_to must name a step it needs, directly or further back, not {s['back_to']!r}")
        elif text(s.get("back_to")) and not text(steps[s["back_to"]].get("agent")) and ("human" in s or "workflow" not in steps[s["back_to"]]):
            errs.append(f"step {sid}: back_to must name a step with one agent, whose session can be resumed"
                        + ("" if "human" in s else ", or a workflow step, whose pieces of work it sends findings back to"))
    if calls_itself(path, repo):
        errs.append("the workflow calls itself, through its own steps or another workflow's")
    if errs:
        return errs, []
    graph, level = [], 1
    while ts.is_active():
        ready = sorted(ts.get_ready())
        graph += [f"  {level}. {describe(steps[sid])}" for sid in ready]
        ts.done(*ready)
        level += 1
    graph += [f"  note: at {sid}, {s['back_to']}'s questions are only a list on the PR, answered there, because {s['back_to']} "
              "fills in no template" for sid, s in steps.items() if "human" in s and "template" not in steps[s["back_to"]]]
    return errs, graph


def gate(cwd: str, only: list[str] | None, expect: str, test_cmd: str | None = None, exclude: list[str] = ()) -> tuple[bool, str]:
    """A step's check: what changed is all under `only` (None: anywhere) and none of it under `exclude`, and the tests
    pass or fail as expected, by the command's exit code alone. Folder names and the test command come from the repo's
    config (`paths`, `test_cmd`). Passing, the report is the test run."""
    paths = pipeline.config(cwd, "HEAD")["paths"]
    only, exclude = [paths.get(d, d) for d in only] if only else None, [paths.get(d, d) for d in exclude]
    try:
        files = pipeline.gate_scope(cwd, only, exclude)
    except pipeline.GateError as e:
        return False, str(e)
    if not (cmd := test_cmd or pipeline.config(cwd, "HEAD").get("test_cmd")):
        return False, ("no test_cmd, the command that runs the tests, in the repo's committed .jungle/config.yaml or the org's: "
                       "`jungle init <org repo URL>` finds it, or set it there yourself")
    return tests(cwd, only or ["the repo"], expect, files, cmd)


def tests(cwd: str, only: list[str], expect: str, files: list[str], test_cmd: str) -> tuple[bool, str]:
    if expect == "fail" and not files:
        return False, f"nothing changed under {only}, so there are no new tests"
    rc, out = pipeline.sh(test_cmd, cwd)
    passed = not rc
    if passed != (expect == "pass"):
        return False, ("the tests pass, so they don't test the change" if passed else "the tests fail") + f":\n{out[-3000:]}"  # the runner keeps a report's last 4,000 characters
    return True, out


def visible(repo) -> list[Path]:
    """Every agent and workflow the repo can use."""
    return [*roles.every(repo, "agents", "*.md").values(), *roles.workflows(repo).values()]


def check(files: list[Path], mermaid: bool = False) -> bool:
    """Prints a line per problem, or `ok` and any step graph. Returns True if every file passed. `mermaid` writes each
    folder workflow's diagram.md."""
    ok = True
    for f in files:
        try:
            if f.suffix == ".md":
                errs, graph = check_agent(f), []
            elif f.suffix in (".yaml", ".yml"):
                errs, graph = check_workflow(f)
                errs = errs or check_diagram(f, mermaid)
            else:
                errs, graph = ["can't check this kind of file; give an agent (.md) or a workflow (.yaml)"], []
        except TypeError as e:  # a list or mapping where a name belongs, e.g. `tools: [read]`
            errs, graph = [f"a field has the wrong type: {e}"], []
        for e in errs:
            print(f"{f}: {e}")
        if not errs:
            print(f"{f}: ok", *graph, sep="\n")
        ok = ok and not errs
    return ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jungle", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"jungle-code {pipeline.VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="validate agent and workflow files")
    c.add_argument("files", nargs="*", type=Path, help="default: every agent and workflow this repo can use")
    c.add_argument("--template", help="check the files as documents against this template")
    c.add_argument("--mermaid", action="store_true", help="write each folder workflow's diagram.md from its workflow.yaml")
    g = sub.add_parser("gate", help="check what a step changed, and whether the tests pass or fail")
    g.add_argument("--only", nargs="+", metavar="DIR", help="the only directories the step may change")
    g.add_argument("--except", nargs="+", default=[], dest="exclude", metavar="DIR",
                   help="directories the step may not change, such as tests; git already ignores what .gitignore names")
    g.add_argument("--expect", choices=["pass", "fail"], required=True, help="how the test suite should end")
    g.add_argument("--test-cmd", help="default: test_cmd in the repo's .jungle/config.yaml, or the org's")
    r = sub.add_parser("run", help="start or continue a change, in the git repo you're in")
    r.add_argument("change", help="a change ID, or a task in quotes, which starts a change named after it")
    r.add_argument("--workflow", help="the workflow for a new change; in a terminal, it's asked for")
    r.add_argument("--chat", action="store_true", help="at a human step, go through it with the writer in your terminal, "
                   "instead of answering in the documents")
    r.add_argument("--model", action="append", default=[], metavar="MODEL",
                   help="a tier or model ID for the whole run, or AGENT=MODEL for one agent; `auto`: each agent's own")
    x = sub.add_parser("discard", help="close a change's PR and delete its branch and worktree, keeping its run record")
    x.add_argument("change", help="the change ID")
    k = sub.add_parser("cost", help="what changes cost, from the run records in the repo you're in")
    k.add_argument("change", nargs="?", help="one change only")
    k.add_argument("--by", choices=["change", "agent", "model", "step", "workflow"], default="change")
    d = sub.add_parser("design", help="open the designer to write an agent, workflow or template, reusing what exists")
    d.add_argument("request", help="what you want, in a sentence or two")
    i = sub.add_parser("init", help="set up the org repo, in an empty folder; or onboard the repo you're in")
    i.add_argument("url", nargs="?", help="the org repo's git URL, to onboard the repo you're in; without it, set up the org repo")
    sub.add_parser("sync", help="refresh the clones of the org repo and of repos: in ~/.jungle/cache/, and print where they are")
    if not (sys.argv[1:] if argv is None else argv) and sys.stdin.isatty() and sys.stdout.isatty():
        picked = menu({x.dest: x.help for x in sub._choices_actions})
        return picked if isinstance(picked, int) else main(picked)
    a = ap.parse_args(argv)
    pipeline.leave_venv()
    if a.cmd == "design":
        return design(a.request)
    if a.cmd == "init":
        return init(a.url)
    if a.cmd == "sync":
        return sync(".")
    if a.cmd == "run":
        return run(a)
    if a.cmd == "discard":
        print(*pipeline.discard(".", a.change), sep="\n")
        return 0
    if a.cmd == "cost":
        rows = pipeline.cost(".", a.change, a.by)
        print(*(f"{k:<40} {n:>5} runs  ${u:>8.2f}" for k, n, u in rows), f"{'total':<40} {sum(r[1] for r in rows):>5} runs  "
              f"${sum(r[2] for r in rows):>8.2f}", sep="\n")
        return 0
    if a.cmd == "gate":
        if not a.only and not a.exclude:
            ap.error("gate needs --only, --except or both")
        ok, report = gate(".", a.only, a.expect, a.test_cmd, a.exclude)
        print(report)
        return 0 if ok else 1
    if a.template:
        if not (t := roles.find(".", "templates", a.template) or (Path(a.template) if Path(a.template).is_file() else None)):
            print(f"no template {a.template!r} in any templates/")
            return 1
        errs = [f"{f}: {e}" for f in a.files for e in pipeline.doc_errors(f, t)]
        print(*errs or ["ok"], sep="\n")
        return 1 if errs else 0
    if a.mermaid and not a.files:
        ap.error("--mermaid needs the workflow.yaml files to draw")
    if a.files:
        return 0 if check(a.files, a.mermaid) else 1
    for e in (pins := check_pins(".")):
        print(e)
    return 0 if check([Path(shown(p)) for p in visible(".")]) and not pins else 1


def choose(prompt: str, options: dict[str, str]) -> str:
    """One of `options` ({label: help}), picked with the arrow keys. Esc or Ctrl-C raises KeyboardInterrupt."""
    w = max(map(len, options)) + 3
    i = TerminalMenu([f"{k:<{w}}{v}".rstrip() for k, v in options.items()], title=prompt).show()
    if i is None:
        raise KeyboardInterrupt
    return list(options)[i]


def typed(prompt: str) -> str:
    return input(f"{prompt}: ").strip()


def pick_workflow() -> str:
    return choose("which workflow?", {n: (yaml.safe_load(p.read_text()).get("description") or "").strip().split("\n")[0]
                                      for n, p in roles.workflows(pipeline.git(".", "rev-parse", "--show-toplevel")).items()})


def menu(helps: dict[str, str]) -> list[str] | int:
    """`jungle` alone, in a terminal: what developers do most, and `more` for the rest. Returns the command line the
    choices add up to, for `main` to run, or an exit code: 130 on Esc or Ctrl-C, 1 if the machine isn't set up for a
    run. Empty input goes back to the top."""
    top = {"run a workflow": helps["run"], "resume a run": "continue a change that stopped or is waiting for you",
           "costs": helps["cost"], "more": "check, design, discard, init and sync"}
    try:
        while True:
            pick = choose("jungle", top)
            if pick == "more":
                pick = choose("jungle: more", {k: helps[k] for k in ("check", "design", "discard", "init", "sync")} | {"back": ""})
            if pick in ("costs", "check", "sync"):
                return [{"costs": "cost"}.get(pick, pick)]
            if pick == "init":
                return ["init", *filter(None, [typed("the org repo's URL (empty: set up the org repo, in this empty folder)")])]
            if pick in ("discard", "design") and (x := typed("the change id" if pick == "discard" else "what you want")):
                return [pick, x]
            if pick in ("run a workflow", "resume a run") and not ready():
                return 1
            if pick == "run a workflow":
                wf = pick_workflow()
                if task := typed("the task, in a few words"):
                    return ["run", task, "--workflow", wf]
            if pick == "resume a run":
                runs = {f"{c}  ({k})": (c, k) for c, k in pipeline.resumable(".")}
                if not runs:
                    print("nothing to resume")
                r = choose("resume which run?", dict.fromkeys([*runs, "enter a run's id", "back"], ""))
                c, kind = runs.get(r, (None, None))
                if kind == "waiting":
                    how = choose(f"{c} is waiting for you", {"I've answered in the documents": f"jungle run {c}",
                                                             "go through it with the writer": f"jungle run {c} --chat"})
                    return ["run", c, *(["--chat"] if how.startswith("go") else [])]
                if c:
                    return ["run", c]
                if r == "enter a run's id" and (x := typed("the run's id, here or on GitHub")):
                    return ["run", x]
    except (KeyboardInterrupt, EOFError):
        return 130


def sync(cwd: str) -> int:
    """Clones or fast-forwards the org repo and each of `repos:`, and prints each one's folder, one a line, for scripts to
    read. Clones each pinned skill's repo at its commit, if it isn't cloned yet. A refresh that fails, as offline, is a warning; a clone that doesn't exist yet is an error."""
    repo = pipeline.git(cwd, "rev-parse", "--show-toplevel")
    if pack := roles.pack(repo, fresh=True):
        print(pack)
    ok = True
    for name in pipeline.config(repo).get("skills") or {}:  # pinned skills, cloned once at their commit; nothing printed
        try:
            roles.skill(repo, name)
        except ValueError as e:
            print(e, file=sys.stderr)
            ok = False
    for v in pipeline.config(repo).get("repos") or []:
        if err := roles.refresh(v, repo, roles.CACHE):
            print(err, file=sys.stderr)
        if (p := roles.where(v, repo, roles.CACHE)).is_dir():
            print(p)
        else:
            ok = False
    return 0 if ok else 1


def init(url: str | None) -> int:
    """The designer, following a procedure in its skill's setup.md: with the org repo's URL, it onboards the repo you're
    in; without one, it sets up the org repo in the folder you're in, which becomes its checkout."""
    if not url and not pipeline.git_ok(".", "rev-parse", "--git-dir"):
        pipeline.git(".", "init", "-q", "-b", "main")
    engine = f"This engine is jungle-code {pipeline.VERSION}."
    return design(f"Onboard the repo you're in onto the org repo {url}, following the repo procedure in the jungle-design "
                  f"skill's setup.md. {engine}" if url else
                  "Set up the org repo in the folder you're in, following the org procedure in the jungle-design skill's "
                  f"setup.md. {engine}", layer=False)


def design(request: str, layer: bool = True) -> int:
    """The designer, in the repo you're in: interactive in a terminal, headless without one. `layer` tells it which
    layer to write to; `jungle init`'s procedures say for themselves."""
    repo = pipeline.git(".", "rev-parse", "--show-toplevel")
    role = roles.load_agent("designer", repo)
    m = pipeline.model(pipeline.config(repo), role.model)
    prompt = f"{request}\n\n{where(repo)}" if layer else request
    with pipeline.skills(repo, role.skills):
        if sys.stdin.isatty() and sys.stdout.isatty():
            return roles.interactive("designer", prompt, repo, m)
        r = asyncio.run(roles.run_role("designer", prompt, repo, m))
    print(r.error or r.text, f"spent: ${r.cost_usd:.2f}", sep="\n")
    return 1 if r.error else 0


def where(repo) -> str:
    """Which layer the designer writes to: the pack, when the repo is the pack or holds it, or else the repo's own
    .jungle/."""
    here, pack = Path(repo).resolve(), roles.pack(repo)
    layer, target, cfg = (("the pack", pack.resolve(), pack.resolve() / ".jungle/config.yaml") if pack and pack.resolve().is_relative_to(here) else
                          ("this repo's own layer", here / ".jungle", here / ".jungle/config.yaml"))
    return (f"You're writing to {layer}: put every file under {os.path.relpath(target, here)}/, in its agents/, "
            f"workflows/, templates/, skills/ and evals/ folders, and pin a skill from another repo under `skills:` in "
            f"{os.path.relpath(cfg, here)}. Write nowhere else.")


def older(v: str, than: str) -> bool:
    """Whether version `v` comes before `than`, such as 0.9.1 before 0.10."""
    def nums(x):
        return [int(n) for n in re.findall(r"\d+", x)]
    return nums(v) < nums(than)


def reinstall(need: str) -> str:
    """The command that gets jungle-code `need`, from how this one was installed (PEP 610's direct_url.json). An
    install from a tag is pinned to it, so `uv tool upgrade` would keep the old one."""
    src = json.loads(metadata.distribution("jungle-code").read_text("direct_url.json") or "{}")
    if "vcs_info" in src:
        return f"uv tool install --force git+{src['url']}@v{need}"
    if src.get("dir_info", {}).get("editable"):
        path = src["url"].removeprefix("file://")
        return f"git -C {path} pull && uv tool install -e {path} --force"
    return "uv tool upgrade jungle-code"


def ready() -> bool:
    """Whether this machine has what a run needs; if not, it prints the fixes."""
    if fix := roles.missing():
        print(*fix, "Fix these, then run again.", sep="\n")
    return not fix


def run(a) -> int:
    if not ready():
        return 1
    repo = pipeline.git(".", "rev-parse", "--show-toplevel")
    roles.pack(repo, fresh=True)  # the org's latest agents, workflows and wiki, before anything reads them
    if older(pipeline.VERSION, need := str(pipeline.config(repo).get("engine") or 0)):
        print(f"The org repo needs jungle-code {need} or later, and this is {pipeline.VERSION}: run `{reinstall(need)}`. "
              "Carrying on.", file=sys.stderr)
    agents = {Path(n).stem for n in roles.every(repo, "agents", "*.md")}
    models = dict(m.split("=", 1) if "=" in m else ("*", m) for m in a.model)  # "*": every agent
    if bad := [m for m in a.model if m in agents] + sorted(set(models) - agents - {"*"}):
        print(f"--model takes AGENT=MODEL for an agent this repo can use, or a tier or model ID for the whole run: {bad}")
        return 1
    if errs := [f"{shown(p)}: {e}" for p in roles.workflows(repo).values() for e in check_workflow(p, repo)[0]]:
        print(*errs, "Fix these with `jungle check` first.", sep="\n")
        return 1
    if a.chat and not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("--chat needs a terminal; without it, answer in the documents and run again")
        return 1
    if not a.workflow and pipeline.resolve(repo, a.change)[1] and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            a.workflow = pick_workflow()
        except KeyboardInterrupt:
            return 130
    out = pipeline.run(".", a.change, a.workflow, a.chat, models)
    print(f"{out['status']}: {out['reason'] or out['branch']}", f"worktree: {out['worktree']}", f"spent: ${out['usd']:.2f}",
          *([f"PR: {out['pr']}"] if out.get("pr") else []),
          *(["", out["asked"].replace("**", "")] if out.get("asked") else ["still open:", *(f"- {x}" for x in out["open"])] if out["open"] else []),
          *(["", "Next steps:", *(f"- {x}" for x in out["next"])] if out["next"] else []), sep="\n")
    return 0 if out["status"] == "done" else 2


if __name__ == "__main__":
    sys.exit(main())
