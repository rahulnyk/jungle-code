"""Akela, the pack leader: runs a workflow (workflows/*.yaml) on a change, one step at a time.

    jungle run <id | "task"> [--workflow w] [--chat] [--model [agent=]model]

The run record, .jungle/runs/<id>/*.jsonl, is the state: every start rebuilds from it what's done. It stays out of the
change; at each checkpoint it's pushed to the side ref refs/jungle/runs/<id>, so a run can stop for a day and continue
on any machine. The rules are in ARCHITECTURE.md §4 and §13.
"""
import asyncio
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
from collections import namedtuple
from contextlib import contextmanager, suppress
from graphlib import TopologicalSorter
from importlib import metadata
from pathlib import Path

import yaml

import host
import roles

ROOT = roles.ENGINE
TIERS = ("fast", "balanced", "deep")  # an agent's `model` is one of these, or an exact model ID
WORKTREES = Path.home() / ".jungle" / "worktrees"
OUT = roles.OUT
RUNS = ".jungle/runs"  # a change's run record, in .jungle/runs/<id>/, out of git
RUNS_REF = "refs/jungle/runs/"  # where checkpoints push it: a side ref per change, outside refs/heads/ and refs/tags/
STATUSES = ("done", "failed", "needs_input")
BLOCKING = ("blocker", "major")
FRESH = ("first", "need", "human", "developer")  # a rerun for one of these starts the step's round count again
BOT_NAME = "agent-harness"
BOT = ["-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_NAME}@localhost"]
OUTPUT = """Don't stop to ask anyone anything. Put each question for the developer, with your proposed answer, in the \
*Open questions* section of the template you fill in, or in your step output if you have no template, and carry on: \
the developer answers them together later. Stop only if you can't \
go on at all, for example without access to a system you need, and then say so with `status: needs_input`.

Finish by writing {out}, a JSON object with these keys:

- "status": "done", "failed" or "needs_input"
- "summary": what you did, in a few lines
- "files": every file you wrote or changed
- "findings": for a review, a list of {{"severity": "blocker", "major" or "minor", "file": ..., "issue": ..., "fix": ...}}
- "questions": every question still open, one per item. With a template, copy each one's first line as written in its \
*Open questions*: the developer is shown that section itself. Without one, give the whole question and your proposed \
answer, because this is all the developer sees
- "data": an object with anything later steps should have"""

# A workflow's steps, as the step being looked at sees them. `sent` maps the steps outside the workflow whose back_to
# is the workflow step running it to the piece of work they may send back to this step, or None for all of it.
Scope = namedtuple("Scope", "steps prefix item inputs given home sent", defaults=[{}])


class GateError(Exception):
    pass


class Stop(Exception):
    """The run can't go on without the developer. `path` is the step it stopped at, which then starts afresh. `kind` is
    `waiting` at a human step, `rejected` when origin rejected the branch, else `stopped`: it picks the next steps the
    developer is shown. A waiting step also carries what it asks (`asked`), as on the PR, and the document its questions
    are in (`doc`), if they're in one."""

    def __init__(self, reason: str, path: str | None = None, kind: str = "stopped", asked: str = "", doc: str | None = None):
        super().__init__(reason)
        self.path, self.kind, self.asked, self.doc = path, kind, asked, doc


def next_steps(kind: str, change: str, doc: str | None = None) -> list[str]:
    """What the developer does after a stop, one short line each, for the terminal and the PR comment alike. At a
    human step, `doc` is the document the open questions are in; without one, they're answered on the PR."""
    if kind == "waiting":
        return [f"Answer the open questions in {doc} (in the worktree or on the PR's branch), or in replies on the PR" if doc
                else "Answer the open questions in replies on the PR, or change the files in the worktree or on the PR's branch",
                f"Run `jungle run {change}` to approve and carry on",
                f"Run `jungle run {change} --chat` to go through them with the writer"]
    fix = "Fix it in the worktree, or change the budget or workflow"
    if kind == "rejected":
        fix = f"Unless someone else is running this change, merge what they pushed: `git pull --no-rebase origin jungle/{change}` in the worktree"
    return [fix, f"Run `jungle run {change}` to carry on"]


def section(text: str, title: str = "Open questions") -> str:
    """A Markdown section's text, as written, without its heading: up to the next heading of its level or higher."""
    lines = text.splitlines()
    i = next((i for i, x in enumerate(lines) if re.match(rf"#+\s+{title}\b", x)), None)
    if i is None:
        return ""
    level = len(lines[i]) - len(lines[i].lstrip("#"))
    end = next((j for j in range(i + 1, len(lines)) if re.match(rf"#{{1,{level}}}\s", lines[j])), len(lines))
    return "\n".join(lines[i + 1:end]).strip()


def utc() -> str:
    """Now, as the host writes times: 2026-12-10T13:15:53Z."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def git(cwd, *args) -> str:
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=cwd, capture_output=True, text=True,
                          check=True).stdout.strip()


def git_paths(cwd, cmd: str, *args) -> list[str]:
    """The file names a git listing prints, exactly as they are, however git would quote them."""
    out = subprocess.run(["git", cmd, "-z", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout
    return [n for n in out.split("\0") if n]


def uncommitted(cwd) -> list[str]:
    """Every file changed since HEAD, staged or not, new ones included."""
    return git_paths(cwd, "diff", "--name-only", "--no-renames", "HEAD") + git_paths(cwd, "ls-files", "-o", "--exclude-standard")


def git_ok(cwd, *args) -> bool:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True).returncode == 0


def sha(path) -> str | None:
    """The short SHA of the checkout `path` is in, with -dirty if anything under `path` isn't committed; None outside git."""
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=path, capture_output=True, text=True)
    return None if r.returncode else r.stdout.strip() + ("-dirty" if git(path, "status", "--porcelain", "--", ".") else "")


VERSION = metadata.version("jungle-code")
SHA = sha(ROOT) or VERSION  # installed as a tool, the release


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
        for name in dict.fromkeys(names):
            dst = Path(cwd, roles.SKILLS_DIR, name)
            if git(cwd, "ls-files", "--", dst.relative_to(cwd).as_posix()):
                continue  # the repo's own skill of that name wins
            try:
                src = roles.skill(cwd, name)
            except ValueError as e:
                raise Stop(str(e)) from None  # e.g. offline, before the pin's first clone
            if not src:
                raise FileNotFoundError(f"skill {name!r} isn't in .jungle/skills/, the pack's skills/ or jungle-code's, or pinned in config")
            exclude(cwd, f"/{roles.SKILLS_DIR}/{name}/")
            shutil.rmtree(dst, ignore_errors=True)  # a copy left by a run that was killed
            copied.append(dst)
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git"))
        yield
    finally:
        for d in copied:
            shutil.rmtree(d, ignore_errors=True)


def gate_scope(cwd, allowed: list[str] | None, denied: list[str] = ()) -> list[str]:
    """The files the step changed since $JUNGLE_BASE, or HEAD. Outside `allowed` (None: anywhere) or inside `denied`,
    only an agent's change counts against it: a file that's uncommitted, which is the attempt's own change, or one the
    stopped attempt ($JUNGLE_BASE..$JUNGLE_HEAD) changed and no one has committed to since. What the developer commits
    is theirs."""
    base, head = os.environ.get("JUNGLE_BASE", "HEAD"), os.environ.get("JUNGLE_HEAD", "HEAD")
    stopped = git_paths(cwd, "diff", "--no-renames", "--name-only", base, head)
    agents = lambda f: f in stopped and git(cwd, "--literal-pathspecs", "log", "-1", "--format=%an", f"{base}..HEAD", "--", f) == BOT_NAME  # noqa: E731
    dirty = uncommitted(cwd)
    git(cwd, "add", "-A")
    files = git_paths(cwd, "diff", "--cached", "--no-renames", "--name-only", base)
    if allowed is not None and (bad := [f for f in files if not roles.in_scope(f, allowed) and (f in dirty or agents(f))]):
        raise GateError(f"files outside {allowed}: {bad}")
    if bad := [f for f in files if roles.in_scope(f, denied) and (f in dirty or agents(f))]:
        raise GateError(f"files in {list(denied)}, which this step may not change: {bad}")
    return files


def commit(cwd, msg: str, *paths: str, bot: bool = True) -> None:
    """Commits everything, or only `paths`, as agent-harness, or as the developer with bot=False. No-op if unchanged."""
    only = ["--", *paths] if paths else []
    git(cwd, "add", "-A", *only)
    if git(cwd, "diff", "--cached", "--name-only", *only):
        git(cwd, *(BOT if bot else []), "commit", "-qm", msg, *only)


def documents(repo, change: str) -> str:
    """The last commit with the change's folder, once the end of its run has removed it; "" if nothing has."""
    return git(repo, "log", "-1", "--format=%P", "--diff-filter=D", "--", f"changes/{change}/intent.md")


def own(repo, rev: str | None = None) -> dict:
    """A repo's own .jungle/config.yaml, as it is on disk or at commit `rev`; {} if it has none."""
    if rev:
        r = subprocess.run(["git", "show", f"{rev}:.jungle/config.yaml"], cwd=repo, capture_output=True, text=True)
        text = r.stdout if r.returncode == 0 else ""
    else:
        p = Path(repo, ".jungle", "config.yaml")
        text = p.read_text() if p.is_file() else ""
    return yaml.safe_load(text) or {}


def config(repo, rev: str | None = None) -> dict:
    """Three layers, each over the one before: jungle.yaml, the org config (the pack's .jungle/config.yaml), and the
    repo's own, on disk or at commit `rev`. In the org repo the last two are the same file. Maps merge one level deep."""
    cfg = yaml.safe_load((ROOT / "jungle.yaml").read_text())
    pack = roles.pack(repo)
    for layer in (own(pack) if pack else {}, own(repo, rev)):
        for k, v in layer.items():
            cfg[k] = {**cfg[k], **v} if isinstance(v, dict) and isinstance(cfg.get(k), dict) else v
    return cfg


COMMENT = re.compile(r"<!--.*?-->", re.S)


def words(text: str) -> int:
    """Words in Markdown, leaving out comments and marks such as `#` and `-`."""
    return sum(1 for w in COMMENT.sub("", text).split() if re.search(r"\w", w))


def sections(text: str) -> list[tuple[int, str, int | None, int]]:
    """(level, title, cap, words) for each Markdown heading outside code fences. `cap` is a heading comment such as
    `## Summary <!-- 100 words -->`; `words` counts everything under the heading, its subsections included."""
    lines, heads, fence = text.splitlines(), [], False
    for i, line in enumerate(lines):
        fence ^= line.lstrip().startswith("```")
        if not fence and (m := re.match(r"(#{1,6})\s+(.*)", line)):
            cap = re.search(r"<!--\s*(\d+)\s+words?\s*-->", m.group(2))
            heads.append((i, len(m.group(1)), COMMENT.sub("", m.group(2)).strip(), int(cap.group(1)) if cap else None))
    return [(lvl, title, cap, words("\n".join(lines[i + 1:next((k for k, n, _, _ in heads[j + 1:] if n <= lvl), len(lines))])))
            for j, (i, lvl, title, cap) in enumerate(heads)]


def doc_errors(doc: Path, template: Path) -> list[str]:
    """What keeps a document from fitting its template. Every heading in the template below its `#` title must be in
    the document at the same level, and a heading's word cap holds for what's under it; on the title, for the whole
    document. A template's frontmatter, as a wiki page's, names keys the document's frontmatter must give a value, and
    makes its sections the only ones: a page adds no heading at the levels its template uses."""
    if not doc.is_file():
        return [f"there's no {doc.name}"]
    keys, body = roles.frontmatter(template.read_text())
    head, text = roles.frontmatter(doc.read_text())
    errs = []
    if keys is not None:
        try:
            front = yaml.safe_load(head or "")
        except yaml.YAMLError as e:
            front, errs = None, [f"its frontmatter isn't YAML: {str(e).splitlines()[0]}"]
        front = front if isinstance(front, dict) else {}
        errs += [f"its frontmatter has no `{k}`" for k in yaml.safe_load(keys) or {} if front.get(k) is None]
    have = {(lvl, t.lower()): w for lvl, t, _, w in sections(text)}
    for lvl, title, cap, _ in sections(body):
        n = words(text) if lvl == 1 else have.get((lvl, title.lower()))
        if n is None:
            errs.append(f"it has no `{'#' * lvl} {title}` section")
        elif cap and n > cap:
            errs.append(f"{'it' if lvl == 1 else f'`{title}`'} has {n} words, over the template's cap of {cap}")
    if keys is not None:
        want = {(lvl, t.lower()) for lvl, t, _, _ in sections(body) if lvl > 1}
        errs += [f"its `{'#' * lvl} {t}` section isn't in its template; a page has only its template's sections"
                 for lvl, t, _, _ in sections(text) if lvl in {n for n, _ in want} and (lvl, t.lower()) not in want]
    return errs


def leave_venv() -> None:
    """Takes this process, and so every agent and command it starts, out of any virtualenv: jungle's own, and one
    activated in the main checkout, whose Python could run that checkout's code instead of the worktree's."""
    mine = Path(sys.executable).parent  # still on PATH, last, so `jungle gate` is found
    out = {str(mine), str(Path(os.environ.pop("VIRTUAL_ENV", mine), "bin"))}
    os.environ["PATH"] = os.pathsep.join([p for p in os.environ.get("PATH", "").split(os.pathsep) if p not in out] + [str(mine)])
    found, ours = shutil.which("jungle"), mine / "jungle"
    if found and ours.exists() and Path(found).resolve() != ours.resolve():  # another install comes first, as from a checkout
        link = Path(sys.prefix, "jungle-only", "jungle")  # a folder without our Python
        link.parent.mkdir(exist_ok=True)
        with suppress(FileExistsError):
            link.symlink_to(ours)
        os.environ["PATH"] = f"{link.parent}{os.pathsep}{os.environ['PATH']}"


def sh(cmd: str, cwd, env: dict | None = None) -> tuple[int, str]:
    """Runs one of the target repo's commands: `setup_cmd`, a `run` step, a `check`, tests. The runner's `env` has the
    JUNGLE_* variables of the script contract (jungle-design's reference.md, *Scripts*)."""
    p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, env=os.environ | (env or {}))
    return p.returncode, (p.stdout + p.stderr)[-4000:].strip()


def order(deps: dict) -> list:
    """Topological order of {node: [nodes it waits on]}, keeping file order among nodes that are ready together."""
    ts, keys, out = TopologicalSorter({k: [d for d in v if d in deps] for k, v in deps.items()}), list(deps), []
    ts.prepare()
    while ts.is_active():
        ready = sorted(ts.get_ready(), key=keys.index)
        out += ready
        ts.done(*ready)
    return out


def ancestors(sid: str, deps: dict) -> set[str]:
    """Every step that `sid` waits on, directly or further back. `deps` maps a step to the steps it needs."""
    seen, todo = set(), set(deps[sid])
    while todo:
        if (n := todo.pop()) not in seen:
            seen.add(n)
            todo |= set(deps[n])
    return seen


ITEM = re.compile(r"^(#+)[ \t]+([A-Z]+\d+)\b.*$", re.M)


def items(path: Path) -> list[tuple[str, str]]:
    """The pieces of work in a for_each file, in file order: (id, text). A piece is a heading that starts with its
    ID, such as `### W2: refunds`, and runs to the next heading of its level."""
    if not path.is_file():
        raise Stop(f"{path.name} isn't in the change folder, so there's nothing to run for each item")
    text = path.read_text()
    heads = list(ITEM.finditer(text))
    return [(m.group(2), text[m.start():next((n.start() for n in heads[i + 1:] if len(n.group(1)) <= len(m.group(1))), len(text))].strip())
            for i, m in enumerate(heads)]


def load_workflow(name: str, repo) -> tuple[dict, Path]:
    """The workflow, and the folder it's in, where its scripts are."""
    if not (p := roles.workflow(repo, name)):
        raise SystemExit(f"no workflow {name!r} in .jungle/workflows/, the pack's workflows/ or jungle-code's; "
                         "a repo's own must be committed")
    return yaml.safe_load(p.read_text()), p.parent


def which(repo) -> str:
    return (f"say which workflow with --workflow: {', '.join(roles.workflows(repo))}. "
            "`jungle design` writes one for how your team builds a change")


def model(cfg: dict, m: str, up: int = 0) -> str:
    """The model ID for `m`: a tier, moved `up` tiers (as far as the top one), or an exact ID, which stays as it is."""
    if m not in TIERS:
        return m
    return cfg["tiers"][cfg["harness"]][TIERS[min(TIERS.index(m) + up, len(TIERS) - 1)]]


def needs(s: dict) -> list[str]:
    return s.get("needs", [])


def names(s: dict) -> list[str]:
    """Who runs a step, as the record names them: its agents, or `run` or `human`."""
    if "agent" in s:
        return s["agent"] if isinstance(s["agent"], list) else [s["agent"]]
    return ["run" if "run" in s else "human"]


def output(status: str, summary: str, **fields) -> dict:
    return {"status": status, "summary": summary, "files": [], "findings": [], "questions": [], "data": {}, **fields}


def read_output(path: Path) -> dict:
    """The step output an agent wrote, with every field filled in, or a failed output saying what's wrong with it."""
    try:
        o = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        return output("failed", f"no readable step output at {OUT}/{path.name}: {e}")
    if not isinstance(o, dict) or o.get("status") not in STATUSES:
        return output("failed", f"{OUT}/{path.name} must have `status: done`, `failed` or `needs_input`")
    lst = lambda k: o[k] if isinstance(o.get(k), list) else []  # noqa: E731
    return output(o["status"], str(o.get("summary") or "").strip(), files=[str(f) for f in lst("files")],
                  findings=[f for f in lst("findings") if isinstance(f, dict)], questions=[str(q) for q in lst("questions")],
                  data=o["data"] if isinstance(o.get("data"), dict) else {})


def ok(line: dict) -> bool:
    return line["status"] == "done" and (line.get("check") or {}).get("ok", True)


def why(line: dict) -> str:
    return (line.get("check") or {}).get("report") or line["output"]["summary"]


def blockers(o: dict) -> list[dict]:
    return [f for f in o["findings"] if f.get("severity") in BLOCKING]


def said(f: dict) -> str:
    """A finding, in one line."""
    return f"[{f.get('severity')}] " + ": ".join(x for x in (f.get("file"), f.get("issue")) if x)


def first_line(text: str) -> str:
    return (text.strip().splitlines() or [""])[0][:72]


class Record:
    """The run record: every .jungle/runs/<id>/*.jsonl, in name order. Each run appends to a file of its own, made with
    a header line when it writes its first line and numbered, so the order never depends on a clock. Lines are facts;
    what runs next is worked out from them."""

    def __init__(self, wt, change: str, workflow: str | None):
        self.wt, self.dir, self.change, self.file = wt, Path(wt, RUNS, change), change, None
        self.restore()
        self.lines = [json.loads(t) for f in sorted(self.dir.glob("*.jsonl")) for t in f.read_text().splitlines() if t.strip()]
        self.workflow = next((x["workflow"] for x in self.lines if "run" in x), None) or workflow
        if not self.workflow:
            raise SystemExit(which(wt))
        if workflow and workflow != self.workflow:
            raise SystemExit(f"change {change} runs the {self.workflow} workflow; start a new change for {workflow}")

    def add(self, **line) -> dict:
        if self.file is None:
            run = f"{len(list(self.dir.glob('*.jsonl'))) + 1:04d}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
            self.dir.mkdir(parents=True, exist_ok=True)
            self.file = self.dir / f"{run}.jsonl"
            self._write({"run": run, "change": self.change, "workflow": self.workflow, "jungle": SHA,
                         "pack": sha(p) if (p := roles.pack(self.wt)) else None})
        self._write(line)
        return line

    def restore(self) -> None:
        """Brings in the run files of the last checkpoint that this checkout lacks, or has less of, as when the change
        continues on another machine. A run file is only ever appended to, so the longer copy is the newer."""
        ref = RUNS_REF + self.change
        if not git_ok(self.wt, "rev-parse", "-q", "--verify", ref):
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        for name in git(self.wt, "ls-tree", "--name-only", ref).splitlines():
            text, f = git(self.wt, "show", f"{ref}:{name}") + "\n", self.dir / name
            if not f.exists() or len(text) > f.stat().st_size:
                f.write_text(text)

    def checkpoint(self) -> None:
        """Commits the run files on no branch, on top of the last checkpoint, as the side ref refs/jungle/runs/<id>."""
        files = sorted(self.dir.glob("*.jsonl"))
        if not files:
            return
        mktree = "".join(f"100644 blob {git(self.wt, 'hash-object', '-w', str(f))}\t{f.name}\n" for f in files)
        tree = subprocess.run(["git", "mktree"], input=mktree, cwd=self.wt, capture_output=True, text=True, check=True).stdout.strip()
        ref = RUNS_REF + self.change
        parent = git(self.wt, "rev-parse", "-q", "--verify", ref) if git_ok(self.wt, "rev-parse", "-q", "--verify", ref) else None
        if parent and git(self.wt, "rev-parse", f"{parent}^{{tree}}") == tree:
            return
        c = git(self.wt, *BOT, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", f"{self.change}: run records")
        git(self.wt, "update-ref", ref, c)

    def _write(self, line: dict) -> None:
        with self.file.open("a") as f:
            f.write(json.dumps(line) + "\n")
        self.lines.append(line)

    def last(self, path: str, agent: str | None = None) -> tuple[int, dict | None]:
        """The latest result of a step, or of one of its agents, and its place in the record."""
        return next(((i, x) for i, x in reversed(list(enumerate(self.lines)))
                     if x.get("step") == path and agent in (None, x["agent"])), (-1, None))

    def stop_for(self, path: str) -> dict | None:
        """The stop at this step that the developer is stepping in for: no result has passed since it."""
        for x in reversed(self.lines):
            if x.get("step") == path and ok(x):
                return None
            if x.get("stop") == path:
                return x
        return None

    def rounds(self, path: str, agent: str) -> int:
        """How many times the step has run since it last started afresh: one count for its check and its back_to."""
        return len(self.counted(path, agent))

    def counted(self, path: str, agent: str) -> list[dict]:
        """The results that make up the step's round count, oldest first. The developer stepping in, at a stop or at
        any human step, starts it afresh, even when they changed nothing: what they say next must reach the step."""
        out = []
        for x in reversed(self.lines):
            if x.get("stop") == path or (x.get("agent") == "human" and "step" in x):
                break
            if x.get("step") == path and x["agent"] == agent:
                out.insert(0, x)
                if x.get("cause") in FRESH:
                    break
        return out

    def session(self, path: str, agent: str) -> str | None:
        return next((x["session"] for x in reversed(self.lines)
                     if x.get("step") == path and x["agent"] == agent and x.get("session")), None)

    def dangling(self) -> dict:
        """{(step, agent): its `started` line} for every attempt with no result after it. For an agent, it was
        interrupted; for a human step, the developer hasn't finished with it."""
        open_ = {}
        for x in self.lines:
            if "started" in x:
                open_[(x["started"], x["agent"])] = x
            elif "step" in x:
                open_.pop((x["step"], x["agent"]), None)
        return open_

    def outputs(self, path: str = "") -> list[tuple[str, str, dict]]:
        """(step, agent, output) for the latest result of each agent of the step at `path` and of every step inside
        it, as when it's a workflow step. No path means every step."""
        latest = {(x["step"], x["agent"]): x["output"] for x in self.lines
                  if "step" in x and (not path or x["step"] == path or x["step"].startswith(path + "/"))}
        return [(s, a, o) for (s, a), o in latest.items()]

    def spent(self) -> float:
        return sum(x.get("usd") or 0 for x in self.lines if "step" in x)


class Runner:
    def __init__(self, wt: str, change: str, workflow: str | None, chat: bool, models: dict):
        self.wt, self.change, self.branch = wt, change, f"jungle/{change}"
        self.rec = Record(wt, change, workflow)
        self.wf, self.home = load_workflow(self.rec.workflow, wt)
        self.chat, self.models = chat, models  # --model, by agent; "*" is every agent

    async def go(self) -> dict:
        self.tidy()
        self.cfg = config(self.wt, "HEAD")  # the committed settings: an uncommitted change isn't the run's
        self.rounds, self.budget = self.cfg["rounds"], self.cfg["budget_usd"]["change"]
        if cmd := self.cfg.get("setup_cmd"):  # what a worktree lacks: git put only committed files in it
            progress(f"{paint('●', '1')} {paint('setup', '1')} · {cmd}")
            rc, tail = sh(cmd, self.wt, {"JUNGLE_CHANGE": self.change})
            if rc:
                return self.stop(Stop(f"setup_cmd failed, so no agent ran: `{cmd}`\n{tail}"))
        while True:
            self.passed = {}  # {path: step}: the steps before the next one, in every workflow, as walk() passes them
            try:
                action = self.walk(self.wf, self.home)[1]
                if action is None:
                    return self.finish()
                await (self.human if action[0] == "human" else self.attempt)(*action[1:])
            except Stop as e:
                return self.stop(e)

    def model(self, agent: str, s: dict, up: int = 0) -> str:
        """The model ID `agent` runs on at step `s`, first match wins: --model for it, --model for the run, the config's
        `model`, the step's, the agent's own. `auto` leaves it to the last two."""
        m = self.models.get(agent) or self.models.get("*") or self.cfg["model"]
        return model(self.cfg, m if m != "auto" else s.get("model") or roles.load_agent(agent, self.wt).model, up)

    # What to do next, worked out from the record alone.

    def walk(self, wf: dict, home: Path, prefix="", item=None, inputs=-1, given=(), sent={}) -> tuple[int, tuple | None]:
        """(the place in the record where the workflow was last done, None), or (-1, the next thing to do). Steps sent
        back to the workflow step that runs this one land on its first steps, those that need nothing."""
        steps = {s["id"]: s for s in wf["steps"]}
        stamps = {}
        for sid in order({k: needs(s) for k, s in steps.items()}):
            s, path = steps[sid], prefix + sid
            scope = Scope(steps, prefix, item, max([inputs, *(stamps[n] for n in needs(s))]),
                          [prefix + n for n in needs(s)] or list(given), home, {} if needs(s) else sent)
            stamp, action = self.workflow_step(s, path, scope) if "workflow" in s else (self.rec.last(path)[0], self.leaf(s, path, scope))
            if action:
                return -1, action
            stamps[sid] = stamp
            if "workflow" not in s:
                self.passed[path] = s
        return max(stamps.values(), default=inputs), None

    def workflow_step(self, s: dict, path: str, scope: Scope) -> tuple[int, tuple | None]:
        """Runs the workflow a step calls, inline, or once per item of its for_each file, in file order. A later step
        with back_to here sends each piece only the findings that name it as their `item`."""
        (child, home), stamps = load_workflow(s["workflow"], self.wt), {}
        pieces = items(Path(self.wt, "changes", self.change, s["for_each"])) if "for_each" in s else [(None, None)]
        senders = [scope.prefix + d["id"] for d in scope.steps.values() if d.get("back_to") == s["id"]]
        for iid, text in pieces:
            stamp, action = self.walk(child, home, f"{path}/{iid}/" if iid else f"{path}/", (iid, text) if iid else scope.item,
                                      scope.inputs, scope.given, dict.fromkeys(senders, iid))
            if action:
                return -1, action
            stamps[iid] = stamp
        return max(stamps.values(), default=scope.inputs), None

    def leaf(self, s: dict, path: str, scope: Scope) -> tuple | None:
        """None if the step is done, else ("agent" or "human", ...) to run it."""
        if "human" in s:
            seq, last = self.rec.last(path, "human")
            started = self.rec.dangling().get((path, "human"))
            return None if last and seq > scope.inputs and not started else ("human", s, path, scope, last, started)
        todo = {}
        for a in names(s):
            seq, last = self.rec.last(path, a)
            if last is None:
                todo[a] = "developer" if self.rec.stop_for(path) else "first"  # e.g. a budget stop before it ran
            elif seq < scope.inputs:
                todo[a] = "need"
            elif not ok(last) and self.rec.stop_for(path) and not self.rec.counted(path, a):
                todo[a] = "developer"  # the run stopped here, and running it again means the developer has stepped in
            elif last["status"] == "needs_input":
                raise Stop(f"{path} needs something it can't get itself: {last['output']['summary']}", path)
            elif not ok(last) and a == "run":  # running it again won't change its result; a back_to has had its rounds
                raise Stop(f"{path} failed: {first_line(why(last))}", path)
            elif not ok(last):
                if self.rec.rounds(path, a) >= self.rounds:
                    raise Stop(f"{path} still fails after {self.rounds} rounds: {first_line(why(last))}", path)
                todo[a] = "check"
        if todo:
            return ("agent", s, path, scope, todo)
        # Sent back: a later step with back_to here, or to the workflow step running this one, has a newer result,
        # with the developer's changes or blockers.
        mine = self.rec.last(path)[0]
        senders = [(p, x) for p in [scope.prefix + d["id"] for d in scope.steps.values() if d.get("back_to") == s["id"]] + list(scope.sent)
                   for seq, x in [self.rec.last(p)] if x and seq > mine]
        if any(x.get("changed") for _, x in senders):
            return ("agent", s, path, scope, dict.fromkeys(names(s), "human"))
        if self.rec.rounds(path, names(s)[0]) < self.rounds:
            for p, _ in senders:
                if self.sent_back(p, scope):
                    return ("agent", s, path, scope, dict.fromkeys(names(s), f"back_to:{p}"))
        return None  # done; any findings still open travel forward

    def sent_back(self, sender: str, scope: Scope) -> list[dict]:
        """The blocker and major findings a later step sends back here; to a piece of work, those naming it as `item`.
        One the developer went through at a human step is settled, and isn't sent back again."""
        seen = self.seen()
        found = [f for f in blockers(self.merged(sender)) if said(f) not in seen]
        return [f for f in found if f.get("item") == scope.sent[sender]] if scope.sent.get(sender) else found

    # Running a step.

    async def attempt(self, s: dict, path: str, scope: Scope, todo: dict) -> None:
        if (spent := self.rec.spent()) >= self.budget:
            raise Stop(f"the change has spent ${spent:.2f} of its ${self.budget} budget; commit a higher budget_usd.change "
                       "in .jungle/config.yaml to go on", path)
        self.keep()
        item = Path(self.wt, OUT, "item.md")  # the piece, for the agent and for scripts
        item.write_text(scope.item[1] + "\n") if scope.item else item.unlink(missing_ok=True)
        with skills(self.wt, [*s.get("skills", []), *(k for a in todo if a != "run" for k in roles.load_agent(a, self.wt).skills)]):
            oks = await asyncio.gather(*(self.one(s, path, scope, a, cause) for a, cause in todo.items()))
        summary = first_line(self.merged(path)["summary"]) or "done"
        if all(oks):  # a failed attempt's files stay uncommitted for its next round
            commit(self.wt, f"{path}: {summary}", bot=self.rec.lines[-1].get("by") != "developer")
            self.push()

    async def one(self, s: dict, path: str, scope: Scope, a: str, cause: str) -> bool:
        """One attempt of one agent, or of a `run` step's command (agent `run`), recorded and checked."""
        stop, head = self.rec.stop_for(path), git(self.wt, "rev-parse", "HEAD")
        env = {"JUNGLE_CHANGE": self.change, "JUNGLE_CHANGE_DIR": f"changes/{self.change}", "JUNGLE_STEP": path,
               "JUNGLE_WORKFLOW_DIR": str(scope.home), "JUNGLE_IN": f"{OUT}/", "JUNGLE_BASE": stop["base"] if stop else head,
               **({"JUNGLE_HEAD": stop["head"]} if stop else {})}
        mine = lambda kind: Path(self.wt, OUT, f"{path.replace('/', '.')}.{kind}.json")  # noqa: E731
        rnd, report = 1 if cause in FRESH else self.rec.rounds(path, a) + 1, None
        # The developer has stepped in, and tidy() committed their changes as theirs: check them first. A step that
        # never ran isn't done just because its check passes.
        if cause == "developer" and s.get("check") and self.rec.last(path, a)[1]:
            rc, report, _ = self.script(s["check"], env, mine(f"{a}.check"))
            if not rc:
                self.rec.add(step=path, agent=a, round=1, cause=cause, status="done", by="developer",
                             output=output("done", "the developer fixed it"), check={"ok": True, "report": first_line(report)})
                return True
        before = git(self.wt, "status", "--porcelain")
        self.rec.add(started=path, agent=a, round=rnd, cause=cause, head=head)
        why = {"check": "after a failed check", "human": "after your review", "need": "a step it needs ran again"}.get(cause) \
            or (f"sent back by {cause.removeprefix('back_to:')}" if cause.startswith("back_to:") else "")
        progress(f"{paint('●', '1')} {paint(path, '1')} · {a}" + (f" · round {rnd}" if rnd > 1 else "") + (f", {why}" if why else ""))
        t0, r, used = time.time(), None, None
        if a == "run":
            rc, tail, mo = self.script(s["run"], env, mine("run"))
            files = uncommitted(self.wt)
            if mo:  # its own record; the exit code still decides whether it passed
                o = {**mo, "status": "failed" if rc else mo["status"], "files": mo["files"] or files}
            elif not rc:
                o = output("done", tail[-1500:] or f"`{s['run']}` passed", files=files)
            else:
                o = output("failed", tail[-1500:], files=files, findings=[{"severity": "blocker", "issue": f"`{s['run']}` failed", "fix": tail[-1500:]}])
        else:
            role = roles.load_agent(a, self.wt)
            # Each failed round since the step last started afresh moves a tier up one.
            up = 0 if cause in FRESH else sum(not ok(x) for x in self.rec.counted(path, a))
            used = self.model(a, s, up)
            out = mine(a)
            out.unlink(missing_ok=True)
            prompt = self.prompt(s, path, scope, a, rnd, cause, out, report)
            try:
                r = await roles.run_role(a, prompt, self.wt, used, self.rec.session(path, a))
                o = output("failed", r.error) if r.error else read_output(out)
            except Exception as e:  # the harness failed before it could report
                o = output("failed", f"{a} didn't finish: {e}")
            if role.tools == "read" and not before and git(self.wt, "status", "--porcelain"):
                git(self.wt, "stash", "push", "-u", "-q", "-m", f"jungle: what {a} wrote at {path}")
                o = output("failed", f"{a} is read-only but changed files; they're in `git stash list`")
        check = None
        if o["status"] == "done" and a != "run" and role.tools == "write" and (t := s.get("template")):
            if errs := doc_errors(Path(self.wt, "changes", self.change, Path(t).name), roles.find(self.wt, "templates", t)):
                check = {"ok": False, "report": "The document doesn't fit its template: " + "; ".join(errs) + "."}
        if o["status"] == "done" and s.get("check") and not check:
            rc, rep, mo = self.script(s["check"], env, mine(f"{a}.check"))
            check = {"ok": not rc, "report": rep if rc else first_line(rep)}  # a pass needs no more, and keeps records small
            if mo:  # a check's findings and data count as the step's own
                o = {**o, "findings": o["findings"] + mo["findings"], "data": {**o["data"], **mo["data"]}}
        self.rec.add(step=path, agent=a, round=rnd, cause=cause, status=o["status"], output=o, check=check,
                     session=r.session_id if r else self.rec.session(path, a), change=self.change,
                     **({"harness": self.cfg["harness"], "model": used, "config": SHA, "tokens": r.tokens if r else {}} if a != "run" else {}),
                     usd=round(r.cost_usd, 4) if r else 0, secs=round(time.time() - t0, 1))
        x = self.rec.lines[-1]
        said = o["summary"] if ok(x) else first_line((check or {}).get("report") or o["summary"] or "")
        progress(f"│ {paint('✓', '32') if ok(x) else paint('✗', '31')} {a} · {x['secs']:.0f}s"
                 + (f" · ${x['usd']:.2f} · {used}" if used else "")
                 + (f" · {n} finding{'s' * (n > 1)} to fix" if ok(x) and (n := len(blockers(o))) else ""), said)
        return ok(x)

    def script(self, cmd: str, env: dict, out: Path) -> tuple[int, str, dict | None]:
        """Runs a `run` step's command or a check, with $JUNGLE_OUT where it may write its own record. Returns the exit
        code, the report and the record, if it wrote one."""
        out.unlink(missing_ok=True)
        rc, report = sh(cmd, self.wt, env | {"JUNGLE_OUT": out.relative_to(self.wt).as_posix()})
        return rc, report, read_output(out) if out.exists() else None

    def keep(self) -> None:
        """Every step's record, merged, as .jungle/out/<step path>.json, for $JUNGLE_IN. Rebuilt from the run record
        before each attempt, because .jungle/out/ isn't in git."""
        Path(self.wt, OUT).mkdir(parents=True, exist_ok=True)
        for p in dict.fromkeys(st for st, _, _ in self.rec.outputs()):
            f = Path(self.wt, OUT, f"{p}.json")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(self.merged(p), indent=2))

    async def human(self, s: dict, path: str, scope: Scope, last: dict | None, started: dict | None) -> None:
        """Opens a session that resumes the back_to step's, and records what the developer changed in it. With no
        terminal, the human step's `started` line marks it as waiting, and the run stops."""
        b = scope.steps[s["back_to"]]
        bpath, bagent = scope.prefix + b["id"], names(b)[0]
        shown = self.shown()
        if not started:
            if last and not set(shown) - set(last.get("shown", [])):  # back again, and nothing new to ask
                self.rec.add(step=path, agent="human", status="done", changed=False, shown=shown,
                             output=output("done", "nothing new to ask the developer"))
                progress(f"{paint('●', '1')} {paint(path, '1')} · you\n│ {paint('✓', '32')} nothing new to ask you", "")
                return
            self.push()  # before the step is marked as waiting: if origin rejects the branch, the next run still asks
            started = self.rec.add(started=path, agent="human", head=git(self.wt, "rev-parse", "HEAD"), shown=shown, at=utc())
            if not self.chat:  # the developer answers in the documents, and runs again
                asked, doc = self.asked(shown)
                if url := self.pr():
                    host.comment(self.wt, url, self.ask(s, path, asked, doc, bagent))
                progress(f"{paint('◐', '33')} {paint(path, '1')} · waiting for you" + (f" on {url}" if url else ""))
                raise Stop(f"{path} is waiting for the developer", kind="waiting", asked=asked, doc=doc)
        rc = 0
        if self.chat:
            progress(f"{paint('●', '1')} {paint(path, '1')} · you, in a session")
            self.checkpoint()  # a human step is a checkpoint: the session may last a day
            rc = roles.interactive(bagent, self.human_prompt(s, shown), self.wt, self.model(bagent, b), self.rec.session(bpath, bagent),
                                  ending="approves this step, and the run carries on")
            commit(self.wt, f"{path}: the developer's review", bot=False)
        else:
            progress(f"{paint('●', '1')} {paint(path, '1')} · you, from your edits")
        read = self.answers(path, started)
        files = git(self.wt, "diff", "--name-only", started["head"], "HEAD").splitlines()
        if rc and not files:
            raise Stop(f"the session at {path} ended with an error (exit {rc}) and changed nothing; run again to reopen it")
        summary = f"the developer changed {', '.join(files)}" if files else "the developer approved it as it was"
        others = {k: v for k, v in self.origins(shown).items() if k not in (bpath, self.origin(bpath, b))}
        self.rec.add(step=path, agent="human", status="done", changed=bool(files), base=started["head"],
                     head=git(self.wt, "rev-parse", "HEAD"), shown=shown, output=output("done", summary, files=files),
                     **({"others": others} if others else {}), **({"read": read} if read else {}))
        progress(f"│ {paint('✓', '32')} {summary.replace('the developer', 'you')}", "")

    def answers(self, path: str, started: dict) -> str | None:
        """Copies the replies on the PR since the developer last went through a human step to changes/<id>/answers.md,
        and commits them as theirs, so they reach the back_to writer as edits to the documents do. Returns when it read
        up to, or None if it read nothing: no PR, no `gh`, or a record from before human steps read replies."""
        since = next((x["read"] for x in reversed(self.rec.lines) if x.get("agent") == "human" and x.get("read")), started.get("at"))
        if not (since and host.usable() and "origin" in git(self.wt, "remote").split() and (url := host.find(self.wt, self.branch))):
            return None
        now = utc()  # ponytail: this machine's clock against the host's; a reply in the same second may wait a round
        got = host.replies(self.wt, url, since)
        if got is None:
            progress(f"│ {paint('!', '33')} couldn't read the replies on {url}; only the documents count", "")
            return None
        if got:
            f = Path(self.wt, "changes", self.change, "answers.md")
            text = f.read_text().rstrip() + "\n" if f.exists() else (
                f"# Answers from the PR\n\nReplies on {url}, copied by the runner at each human step, oldest first. They're "
                "the developer's answers to the open questions: fold each into the document that asked, as theirs.\n")
            for c in got:
                quote = f"\n> {c['context'].lstrip('+- ')}\n" if c.get("context") else ""
                text += f"\n## {c['who']}, {c['at'][:10]}, {c['where']}\n{quote}\n{c['body']}\n"
            f.write_text(text)
            commit(self.wt, f"{path}: the developer's answers on the PR", str(f.relative_to(self.wt)), bot=False)
            progress(f"│ {paint('✓', '32')} {len(got)} repl{'ies' if len(got) > 1 else 'y'} on the PR, copied to answers.md", "")
        return now

    # What an agent is told.

    def prompt(self, s, path, scope, agent, rnd, cause, out, report=None) -> str:
        folder = f"changes/{self.change}"
        intent = Path(self.wt, folder, "intent.md").read_text().strip()
        parts = [f"You're working on change {self.change}. Its folder is {folder}/, and its intent ({folder}/intent.md) is:\n\n{intent}"]
        if scope.item:
            parts.append(f"Your piece of work is {scope.item[0]}, also in {OUT}/item.md:\n\n{scope.item[1]}")
        if before := [f"- {st} ({a}): {o['summary'] or 'no summary'}" + "".join(f"\n  {k}: {json.dumps(o[k])}" for k in
                      ("files", "findings", "questions", "data") if o[k]) for p in scope.given for st, a, o in self.rec.outputs(p)]:
            parts.append(f"What the steps before this one did, from their records in {OUT}/<step>.json:\n" + "\n".join(before))
        if t := s.get("template"):
            body = roles.find(self.wt, "templates", t).read_text().strip()
            if roles.load_agent(agent, self.wt).tools == "read":
                parts.append(f"Judge the work against this rubric:\n\n{body}")
            else:
                parts.append(f"Fill in this template and write the result to {folder}/{Path(t).name}. Keep every heading; a "
                             f"`<!-- N words -->` on a heading caps the words under it, and the runner checks both:\n\n{body}")
        if (wiki := roles.pack(self.wt)) and any(wiki.joinpath(f"{t.stem}s").is_dir() for t in (ROOT / "templates/wiki").glob("*.md")):
            parts.append(f"The team's wiki is in {wiki}. Read the pages that bear on this change, and cite "
                         "the ones you rely on by their path from the wiki's root, such as [payments](services/payments.md). "
                         "Where the wiki and the code disagree, the code wins.")
        if sk := [*s.get("skills", []), *roles.load_agent(agent, self.wt).skills]:
            parts.append(f"Use these skills: {', '.join(dict.fromkeys(sk))}.")
        if c := s.get("check"):
            paths = ", ".join(f"`{k}` is {v}/" for k, v in self.cfg["paths"].items())
            c = c.replace("$JUNGLE_WORKFLOW_DIR", str(scope.home))  # so the agent can run it too
            parts.append(f"When you finish, the runner checks your work with `{c}`. In this repo {paths}"
                         + (f", and the tests run with `{t}`." if (t := self.cfg.get("test_cmd")) else "."))
        if (b := scope.steps.get(s.get("back_to"), {})).get("for_each"):
            parts.append(f"Your blocker and major findings go back to the piece of work in {b['for_each']} that each "
                         "belongs to, which is built again: give each one its piece's ID, such as W2, as `item`. A finding "
                         "without an `item` goes to the developer instead.")
        parts.append(OUTPUT.format(out=Path(out).relative_to(self.wt)))
        if cause != "first":
            parts.append(self.report(s, path, scope, agent, rnd, cause, report))
        return "\n\n".join(parts)

    def report(self, s, path, scope, agent, rnd, cause, report) -> str:
        """Why the step is running again, so it doesn't swing between two fixes."""
        if cause == "need":
            return "You've run before, and the steps before this one have run again since. Look at what they changed, and redo your part where it's affected."
        lines = [f"This is round {rnd} of {self.rounds}."]
        if cause == "human":
            h = max((x for d in scope.steps.values() if d.get("back_to") == s["id"]
                     for _, x in [self.rec.last(scope.prefix + d["id"], "human")] if x and x.get("changed")), key=self.rec.lines.index)
            lines.append(f"The developer has reviewed your work and changed it:\n\n{self.diff(h['base'], h['head'])}\n\n"
                         "Fold their changes into the rest of the document where they affect it, keep what they decided, and write your step output.")
            if h.get("others"):
                lines.append("They were also shown what other steps left open. An answer to one of these belongs in the document "
                             "named, or the one that step wrote: update that document too, and yours where it relies on it.\n"
                             + "\n".join(f"- {k}: {x}" for k, xs in h["others"].items() for x in xs))
        elif cause == "developer":
            stop = self.rec.stop_for(path)
            lines.append(f"The run stopped here ({stop['reason']}). "
                         + (f"Your last attempt is in commit {stop['head'][:8]}. " if stop["head"] != stop["base"] else "")
                         + f"Since then the developer has changed:\n\n{self.diff(stop['head'], 'HEAD') or 'nothing'}\n\nKeep their changes.")
            if report:
                lines.append(f"The check still fails:\n{report}")
        elif cause == "check":
            lines.append(f"Your last attempt failed:\n{why(self.rec.last(path, agent)[1])}")
        else:
            d = cause.split(":", 1)[1]
            lines.append(f"{d} sent this back. Fix each finding, or say in your summary why it's wrong:\n"
                         + json.dumps(self.sent_back(d, scope), indent=2))
        if earlier := self.rec.counted(path, agent):
            lines.append("Earlier rounds:\n" + "\n".join(f"- round {x['round']}: {x['status']}, {first_line(why(x))}" for x in earlier))
        return "\n\n".join(lines)

    def human_prompt(self, s: dict, shown: list[str]) -> str:
        items_ = "\n".join(f"- {k}: {x}" for k, xs in self.origins(shown).items() for x in xs) or "- Nothing is open. Ask the developer what they'd change."
        return (f"{s['human']}\n\nThe developer is with you now. Go through what's open with them, and edit the documents as "
                f"you agree. Ending the session is their approval: tell them so first, and that the run carries on after "
                f"it. Don't write a step output: when the session ends, the runner records what changed.\n\nOpen questions and findings:\n{items_}")

    def origin(self, path: str, s: dict) -> str:
        """Where a step's questions are, for the developer and the writer: the document it fills in, else the step's
        path. A read-only agent's template is its rubric, not a document."""
        if s.get("template") and any(roles.load_agent(a, self.wt).tools == "write" for a in names(s)):
            return f"changes/{self.change}/{Path(s['template']).name}"
        return path

    def origins(self, shown: list[str]) -> dict[str, list[str]]:
        """{origin: what's in `shown` from there}, in the order the steps ran. A finding's is always the step's path,
        since it's in no document."""
        out = {}
        for path, s in self.passed.items():
            for _, _, o in self.rec.outputs(path):
                for x in self.open_items([(path, "", o)]):
                    k = self.origin(path, s) if x in o["questions"] else path
                    if x in shown and x not in out.setdefault(k, []):
                        out[k].append(x)
        return {k: xs for k, xs in out.items() if xs}

    def asked(self, shown: list[str]) -> tuple[str, str | None]:
        """What a waiting human step puts to the developer, the same on the PR and in the terminal, and the documents its
        questions are in. Questions are quoted from the *Open questions* of the document that asks them, as written
        there, so whichever way the developer answers, they read the same words. Those of a step with no document, or
        none with that section, are listed from its step output, and the developer answers on the PR."""
        parts, docs, rest = [], [], []
        for k, xs in self.origins(shown).items():
            doc = Path(self.wt, k)
            if quoted := section(doc.read_text()) if doc.is_file() else "":
                parts.append(f"**Open questions**, from `{k}`:\n\n{quoted}")
                docs.append(k)
            else:
                rest += xs
        if rest:
            parts.append("**Open questions and findings:**\n" + "\n".join(f"- {x}" for x in dict.fromkeys(rest)))
        return "\n\n".join(parts) or "Nothing is open: read the documents, and change what you'd change.", " and ".join(docs) or None

    def ask(self, s: dict, path: str, asked: str, doc: str | None, writer: str) -> str:
        """The PR comment for a human step that's waiting: what to do, what's open, and the next steps."""
        steps = "\n".join(f"- {x}" for x in next_steps("waiting", self.change, doc))
        return f"**`{path}` is waiting for you.** {s['human']} The {writer} folds in what you change.\n\n{asked}\n\n**Next steps:**\n{steps}"

    def merged(self, path: str) -> dict:
        """A step's output. Agents side by side merge theirs, each finding tagged with its agent."""
        outs = [(a, o) for st, a, o in self.rec.outputs(path) if st == path]
        if len(outs) <= 1:
            return outs[0][1] if outs else output("failed", "")
        status = next((st for st in ("needs_input", "failed") if any(o["status"] == st for _, o in outs)), "done")
        return output(status, "\n".join(f"{a}: {o['summary']}" for a, o in outs),
                      files=list(dict.fromkeys(f for _, o in outs for f in o["files"])),
                      findings=[{**f, "agent": a} for a, o in outs for f in o["findings"]],
                      questions=list(dict.fromkeys(q for _, o in outs for q in o["questions"])), data={a: o["data"] for a, o in outs})

    def open_items(self, outs) -> list[str]:
        """The questions and blocking findings in some outputs, each once."""
        return list(dict.fromkeys([q for _, _, o in outs for q in o["questions"]] + [said(f) for _, _, o in outs for f in blockers(o)]))

    def seen(self) -> set[str]:
        """What the developer already went through at a human step."""
        return {x for line in self.rec.lines if line.get("agent") == "human" and "step" in line for x in line.get("shown", [])}

    def still_open(self) -> list[str]:
        """What the run tells the developer is open: less what they already went through at a human step."""
        return [x for x in self.open_items(self.rec.outputs()) if x not in self.seen()]

    def shown(self) -> list[str]:
        """What a human step puts to the developer: what's open in every step before it, whichever workflow it's in,
        less what an earlier human step showed them. Approving a step accepts the proposed answers to what it showed."""
        seen = self.seen()
        return [x for x in self.open_items([x for p in self.passed for x in self.rec.outputs(p)]) if x not in seen]

    def diff(self, base: str, head: str) -> str:
        return (git(self.wt, "diff", "--stat", base, head) + "\n\n" + git(self.wt, "diff", base, head)).strip()[:8000]

    # Starting and stopping.

    def tidy(self) -> None:
        """An interrupted agent step's leftovers go to a stash. Otherwise uncommitted changes are the developer's, and
        they're committed as theirs."""
        dirty = git(self.wt, "status", "--porcelain")
        broken = [p for p, a in self.rec.dangling() if a != "human"]
        if broken and dirty:
            git(self.wt, "stash", "push", "-u", "-q", "-m", f"jungle: leftovers of {', '.join(broken)}")
            print(f"{', '.join(broken)} was interrupted; its leftovers are in `git stash list`, in {self.wt}")
        elif dirty:
            commit(self.wt, "the developer's changes", bot=False)

    def stop(self, e: Stop) -> dict:
        """Commits the last attempt as it was, unchecked, so what the developer changes after it is theirs alone. If
        nothing ran since the run last stopped here, there's no attempt: what's uncommitted is the developer's."""
        if (prev := self.stopped()) and prev["stop"] == e.path:
            base, head = prev["base"], prev["head"]
        elif prev:
            base = head = git(self.wt, "rev-parse", "HEAD")
        else:
            base = git(self.wt, "rev-parse", "HEAD")
            commit(self.wt, f"{e.path or 'run'}: the last attempt, as the run stopped")
            head = git(self.wt, "rev-parse", "HEAD")
        self.rec.add(stop=e.path, kind=e.kind, reason=str(e), base=base, head=head)
        try:
            self.checkpoint()
        except Stop as r:
            if r.kind != e.kind:  # else it's the rejection the run is stopping for
                print(r)
        return self.result("stopped", str(e), next=next_steps(e.kind, self.change, e.doc), **({"asked": e.asked} if e.asked else {}))

    def stopped(self) -> dict | None:
        """The latest stop, if it was at a step and nothing has run since."""
        i, x = next(((i, x) for i, x in reversed(list(enumerate(self.rec.lines))) if "stop" in x), (0, None))
        idle = x and x["stop"] and not any("started" in y or "step" in y for y in self.rec.lines[i:])
        return x if idle else None

    def finish(self) -> dict:
        """Removes the change folder in a last commit, so documents don't pile up in the repo: they stay in the commit
        before, which the PR links to. They stay where they are when they're all the change made, as a spec for a later
        change to build, and in the org repo, where wiki_merged.py reads them."""
        folder, first = f"changes/{self.change}", next(x["head"] for x in self.rec.lines if x.get("head"))
        code = git(self.wt, "log", "-1", "--format=%h", "--first-parent", "--no-merges", f"{first}..HEAD", "--", ".", f":!{folder}")
        if code and own(self.wt, "HEAD").get("pack") != ".":
            shutil.rmtree(Path(self.wt, folder))
            commit(self.wt, f"{self.change}: remove the change folder", folder)
        self.checkpoint()
        return self.result("done", "", pr=self.pr(ready=True))

    def result(self, status: str, reason: str, **extra) -> dict:
        return {"status": status, "reason": reason, "change": self.change, "branch": self.branch, "worktree": self.wt,
                "usd": round(self.rec.spent(), 4), "open": self.still_open(), "next": [], **extra}

    def checkpoint(self) -> None:
        """Where a run pauses: a human step, a stop, the end. Pushes the branch, and the record to its side ref."""
        self.rec.checkpoint()
        self.push(record=True)

    def push(self, record: bool = False) -> None:
        """Pushes the branch after every step, so the developer can follow the run on GitHub, and opens its PR as a
        draft at the first push. The record goes to its side ref only at checkpoints, and only after the branch, so
        origin never has it without the commits it's about. Origin rejecting the branch stops the run, since someone
        else may be running the change too; any other failure, such as being offline, is a warning."""
        if "origin" not in git(self.wt, "remote").split():
            return
        ref = RUNS_REF + self.change
        for r in [self.branch, *([f"{ref}:{ref}"] if record and git_ok(self.wt, "rev-parse", "-q", "--verify", ref) else [])]:
            p = subprocess.run(["git", "push", "--porcelain", "-u", "origin", r], cwd=self.wt, capture_output=True, text=True)
            if r == self.branch and re.search("^!", p.stdout, re.M):  # git's mark for a ref that origin rejected
                raise Stop(f"origin rejected {r}: someone else may have pushed to it, or be running this change too\n{p.stderr.strip()}",
                           kind="rejected")
            if p.returncode:
                return print(f"couldn't push {r}: {p.stderr.strip()}")
        self.pr()

    def pr(self, ready: bool = False) -> str | None:
        """The change's open PR: opened as a draft if there's none, and at the end given its final description and
        marked ready for review. Its URL, or None without `gh` or an origin."""
        if not host.usable() or "origin" not in git(self.wt, "remote").split():
            return None
        url = host.find(self.wt, self.branch)
        if url and not ready:
            return url
        folder = f"changes/{self.change}"
        at = "" if Path(self.wt, folder).is_dir() else documents(self.wt, self.change)
        intent = git(self.wt, "show", f"{at or 'HEAD'}:{folder}/intent.md")
        where = host.tree(url, at, folder) if at and url else f"`{folder}/` at {at}"
        docs = f"The intent and documents are in {where}; the run's last commit removed them." if at else f"The change folder is `{folder}/`."
        still = self.open_items(self.rec.outputs())  # all of it: the PR's reviewers weren't at the human step
        body = (f"Change `{self.change}`, run with jungle-code's `{self.rec.workflow}` workflow. {docs}\n\n"
                + ("" if ready else "**Running:** this PR follows the run, a commit per step, and is marked ready for review when it ends.\n\n")
                + ("**Still open:**\n" + "\n".join(f"- {x}" for x in still) + "\n\n" if still else "")
                + f"**Cost:** ${self.rec.spent():.2f} over {sum(1 for x in self.rec.lines if x.get('usd'))} agent runs.")
        if url:
            host.finish(self.wt, url, body)
            return url
        return host.open_pr(self.wt, self.branch, f"{self.change}: {first_line(intent)}", body, draft=not ready)


def resolve(repo: str, arg: str) -> tuple[str, str | None]:
    """(change ID, task): an existing change's ID, or a task of a few words, which starts a change named after it."""
    if re.fullmatch(r"[\w.-]+", arg):
        branch = f"jungle/{arg}"
        if Path(repo, "changes", arg).is_dir() or git_ok(repo, "rev-parse", "-q", "--verify", f"refs/heads/{branch}") or fetch(repo, branch):
            return arg, None
        raise SystemExit(f"no change {arg!r} here. To start one, describe the task in a few words: jungle run \"add a slugify function\"")
    return re.sub(r"[^a-z0-9]+", "-", arg.lower()).strip("-")[:40].strip("-") or "change", arg


def fetch(repo: str, branch: str) -> bool:
    """Brings origin's copy of the branch here, and its run record's side ref, if there's an origin and it has them."""
    if "origin" not in git(repo, "remote").split():
        return False
    ref = RUNS_REF + branch.removeprefix("jungle/")
    git_ok(repo, "fetch", "-q", "origin", f"{ref}:{ref}")  # not forced: a checkpoint here that origin lacks stays
    return git_ok(repo, "fetch", "-q", "origin", f"+{branch}:refs/remotes/origin/{branch}")


def discard(cwd: str, change: str) -> list[str]:
    """`jungle discard`: closes the change's PR, and deletes its branch and worktree, here and on origin, so its ID can
    start again. Its run record stays, renamed to refs/jungle/runs/<id>.discarded-<UTC time>, so `jungle cost` still
    counts what it spent. Returns what it did."""
    repo = git(cwd, "rev-parse", "--show-toplevel")
    branch, ref = f"jungle/{change}", RUNS_REF + change
    origin = "origin" in git(repo, "remote").split()
    if origin:
        fetch(repo, branch)
    blocks = git(repo, "worktree", "list", "--porcelain").split("\n\n")
    found = [b.split("\n")[0].removeprefix("worktree ") for b in blocks if f"branch refs/heads/{branch}" in b]
    if found and found[0] == blocks[0].split("\n")[0].removeprefix("worktree "):  # the main checkout can't be removed
        raise SystemExit(f"{branch} is checked out in {found[0]}; switch it to another branch first")
    remote = [line.split("\t")[1] for line in git(repo, "ls-remote", "origin", f"refs/heads/{branch}", ref).splitlines()] if origin else []
    local = git_ok(repo, "rev-parse", "-q", "--verify", f"refs/heads/{branch}")
    record = git_ok(repo, "rev-parse", "-q", "--verify", ref)
    if not (found or remote or local or record):
        raise SystemExit(f"no change {change!r} here, nor on origin")
    done = []
    with lock(repo, change):  # not while it runs
        if origin and host.usable() and host.close(repo, branch, "Discarded with `jungle discard`."):
            done.append(f"closed the PR for {branch}")
        for wt in found:
            git(repo, "worktree", "remove", "--force", wt)
            done.append(f"removed the worktree {wt}")
        if local:
            git(repo, "branch", "-D", "-q", branch)
            done.append(f"deleted {branch} here")
        new = f"{ref}.discarded-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
        if record:
            git(repo, "update-ref", new, ref)
            git(repo, "update-ref", "-d", ref)
            done.append(f"kept the run record as {new}")
        if push := ([new] if record and origin else []) + [f":{r}" for r in remote]:
            git(repo, "push", "-q", "origin", *push)
            done.append(f"deleted {' and '.join(r.removeprefix('refs/heads/') for r in remote)} on origin" if remote else "pushed the record")
        git_ok(repo, "update-ref", "-d", f"refs/remotes/origin/{branch}")
    return done


def start(repo: str) -> str:
    """Where a new change's branch starts: origin's default branch when this checkout is only behind it, so a run
    never redoes what has already merged, such as last week's knowledge run; else HEAD, with the developer's commits."""
    if "origin" in git(repo, "remote").split() and git_ok(repo, "fetch", "-q", "origin", "HEAD") \
            and git_ok(repo, "merge-base", "--is-ancestor", "HEAD", "FETCH_HEAD"):
        return git(repo, "rev-parse", "FETCH_HEAD")
    return "HEAD"  # offline, no origin, or local commits origin lacks


def worktree(repo: str, change: str, task: str | None) -> str:
    """The change's worktree, on branch jungle/<id>: found, made, or brought up to date with origin's."""
    branch = f"jungle/{change}"
    remote = fetch(repo, branch)
    git(repo, "worktree", "prune")  # forget worktrees whose folders were deleted by hand
    found = [b.split("\n")[0].removeprefix("worktree ") for b in git(repo, "worktree", "list", "--porcelain").split("\n\n")
             if f"branch refs/heads/{branch}" in b]
    local = git_ok(repo, "rev-parse", "-q", "--verify", f"refs/heads/{branch}")
    if task and (local or remote):
        raise SystemExit(f"change {change} exists already; continue it with `jungle run {change}`")
    wt = Path(found[0]) if found else WORKTREES / Path(repo).name / change
    if not wt.exists():
        if local or remote:
            git(repo, "worktree", "add", "-q", *([] if local else ["-b", branch]), str(wt), branch if local else f"origin/{branch}")
        else:
            git(repo, "worktree", "add", "-q", "-b", branch, str(wt), start(repo))
            src, dst = Path(repo, "changes", change), Path(wt, "changes", change)
            if src.is_dir():  # the intent may not be committed yet
                shutil.copytree(src, dst, dirs_exist_ok=True)
            if task:
                dst.mkdir(parents=True, exist_ok=True)
                (dst / "intent.md").write_text(task.strip() + "\n")
            commit(wt, f"{change}: the intent", bot=False)
    if remote and not git_ok(wt, "merge", "--ff-only", "-q", f"origin/{branch}"):
        if git_ok(wt, "merge-base", "--is-ancestor", "HEAD", f"origin/{branch}"):
            raise SystemExit(f"origin has new commits on {branch}, but uncommitted changes in {wt} are in the way:\n"
                             f"{git(wt, 'status', '--short')}\nRun `git stash push -u` there, run again, then `git stash pop`")
        raise SystemExit(f"{branch} here and on origin have diverged; reconcile them in {wt}, then run again")
    if at := documents(wt, change) if not Path(wt, "changes", change).exists() else "":  # its run finished: back for this one
        git(wt, "checkout", "-q", at, "--", f"changes/{change}")
        commit(wt, f"{change}: bring back the change folder", f"changes/{change}")
    if not Path(wt, "changes", change, "intent.md").is_file():
        raise SystemExit(f"changes/{change}/intent.md is missing in {wt}")
    exclude(wt, f"/{OUT}/")
    exclude(wt, f"/{RUNS}/")
    return str(wt)


@contextmanager
def lock(wt: str, change: str):
    """One run per change: a lock on a file in git's common directory, held until the process ends, however it ends."""
    p = Path(wt, git(wt, "rev-parse", "--git-common-dir"), "jungle", f"{change}.lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            f.seek(0)
            raise SystemExit(f"change {change} is already running, as process {f.read().strip() or '?'}") from None
        f.truncate(0)
        f.write(str(os.getpid()))
        f.flush()
        yield


def awake() -> None:
    """Keeps the laptop awake until this process ends. Closing the lid still sleeps it."""
    me = str(os.getpid())
    cmd = (["caffeinate", "-i", "-w", me] if shutil.which("caffeinate") else
           ["systemd-inhibit", "--what=idle:sleep", "--why=jungle run", "tail", f"--pid={me}", "-f", "/dev/null"]
           if shutil.which("systemd-inhibit") else None)
    if cmd:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def progress(line: str, said: str | None = None) -> None:
    """The run's timeline: a line as each attempt starts and ends, so a run that waits minutes on an agent doesn't look
    hung. Given what an attempt `said`, two lines of it follow, and a gap before the next."""
    if said is not None:
        width = shutil.get_terminal_size((100, 20)).columns - 4
        line = "\n".join([line, *textwrap.wrap(first_paragraph(said), width, max_lines=2, placeholder=" …",
                                               initial_indent="│   ", subsequent_indent="│   "), "│"])
    print(line, file=sys.stderr, flush=True)


def first_paragraph(text: str) -> str:
    return text.strip().split("\n\n")[0]


def paint(text: str, sgr: str) -> str:
    """`text` in a colour or weight (an SGR code), on a terminal, unless NO_COLOR is set."""
    return f"\033[{sgr}m{text}\033[0m" if sys.stderr.isatty() and not os.environ.get("NO_COLOR") else text


def run(cwd: str, arg: str, workflow: str | None = None, chat: bool = False, models: dict | None = None) -> dict:
    """`jungle run`: start or continue a change in the git repo at `cwd`. With `chat`, a human step opens a session in
    the developer's terminal; without it, the run waits there for their edits."""
    repo = git(cwd, "rev-parse", "--show-toplevel")
    change, task = resolve(repo, arg)
    if workflow:
        load_workflow(workflow, repo)
    elif task:  # before there's a branch
        raise SystemExit(which(repo))
    wt = worktree(repo, change, task)
    with lock(wt, change):
        awake()
        return asyncio.run(Runner(wt, change, workflow, chat, models or {}).go())


def cost(cwd: str, change: str | None = None, by: str = "change") -> list[tuple[str, int, float]]:
    """(key, agent runs, dollars), most first, from the run records in refs/jungle/runs/*, fetched first, and in this
    repo's worktrees, for runs since their last checkpoint. A line seen in both is one attempt, so it counts once."""
    repo = git(cwd, "rev-parse", "--show-toplevel")
    if "origin" in git(repo, "remote").split():
        git_ok(repo, "fetch", "-q", "origin", f"{RUNS_REF}*:{RUNS_REF}*")
    files = [git(repo, "show", f"{ref}:{name}") for ref in git(repo, "for-each-ref", "--format=%(refname)", RUNS_REF).split()
             for name in git(repo, "ls-tree", "--name-only", ref).splitlines()]
    files += [f.read_text() for line in git(repo, "worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")
              for f in sorted(Path(line.removeprefix("worktree "), RUNS).glob("*/*.jsonl"))]
    seen, rows = set(), {}
    for f in files:
        workflow = None
        for text in f.splitlines():
            x = json.loads(text)
            workflow = x["workflow"] if "run" in x else workflow
            if "usd" not in x or text in seen or change not in (None, x.get("change")):
                continue
            seen.add(text)
            key = str({"change": x.get("change"), "agent": x["agent"], "model": x.get("model"), "step": x["step"], "workflow": workflow}[by])
            n, usd = rows.get(key, (0, 0.0))
            rows[key] = (n + 1, usd + x["usd"])
    return sorted(((k, n, round(u, 4)) for k, (n, u) in rows.items()), key=lambda r: -r[2])


def resumable(cwd: str) -> list[tuple[str, str]]:
    """(change, `waiting` or `stopped`) for each change here whose run ended at a stop, newest commit first. Its record is
    read from its worktree, else its side ref, as `cost` reads them; a finished or discarded change isn't listed."""
    repo = git(cwd, "rev-parse", "--show-toplevel")
    wts = {b.split("\nbranch refs/heads/")[1].split("\n")[0]: b.split("\n")[0].removeprefix("worktree ")
           for b in git(repo, "worktree", "list", "--porcelain").split("\n\n") if "\nbranch refs/heads/" in b}
    found = []
    for branch in git(repo, "for-each-ref", "--sort=-committerdate", "--format=%(refname:short)", "refs/heads/jungle/").split():
        change, ref = branch.removeprefix("jungle/"), RUNS_REF + branch.removeprefix("jungle/")
        if files := (sorted(Path(wts[branch], RUNS, change).glob("*.jsonl")) if branch in wts else []):
            text = files[-1].read_text()
        elif git_ok(repo, "rev-parse", "-q", "--verify", ref):
            text = git(repo, "show", f"{ref}:{max(git(repo, 'ls-tree', '--name-only', ref).split())}")
        else:
            continue
        if "stop" in (last := json.loads(text.strip().splitlines()[-1])):
            found.append((change, "waiting" if last.get("kind") == "waiting" else "stopped"))
    return found
