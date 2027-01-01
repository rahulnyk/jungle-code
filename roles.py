"""Agents, read from agents/*.md, and the Claude adapter that runs them: run_role() headless, interactive() in Claude Code's UI.
The only file that talks to a model. find() looks up agents, workflows, templates and skills."""
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, ResultMessage, query

ENGINE = Path(__file__).parent
READ = ["Read", "Grep", "Glob"]
TOOLS = {"read": READ, "write": READ + ["Edit", "Write", "Bash"]}
SKILLS_DIR = ".claude/skills"  # where Claude Code finds a project's skills
OUT = ".jungle/out"  # the step output; a read agent may write here and nowhere else
GIT_READ = ["Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)"]  # so a read agent can see the change
CACHE = Path.home() / ".jungle" / "cache"  # read-only clones of the org repo (pack and wiki) and of `repos:`
URL = re.compile(r"\w+://|[\w.-]+@[\w.-]+:")  # a git URL, as opposed to a path


@dataclass(frozen=True)
class Role:
    """An agent file: the frontmatter fields, plus the body as `prompt`."""
    name: str
    description: str
    model: str
    tools: str  # a key of TOOLS
    prompt: str
    effort: str | None = None
    budget_usd: float = 1.0
    max_turns: int = 30
    skills: list[str] = field(default_factory=list)  # checked by `jungle check`; loaded per step from Phase 1


def frontmatter(text: str) -> tuple[str | None, str]:
    """The YAML between the opening `---` lines, and the body after it; (None, text) if there's none."""
    head, sep, body = text.removeprefix("---\n").partition("\n---\n")
    return (head, body) if text.startswith("---\n") and sep else (None, text)


def read_agent(path: Path) -> Role:
    head, body = frontmatter(path.read_text())
    if head is None:
        raise ValueError("no frontmatter between --- lines")
    return Role(**yaml.safe_load(head), prompt=body.strip())  # TypeError names an unknown or missing field


def pack(repo, fresh: bool = False) -> Path | None:
    """The org repo, which holds the pack and the wiki: $JUNGLE_PACK, to try one; else `pack:` in the repo's own
    committed .jungle/config.yaml, a path from the repo's root (`.` in the org repo) or a git URL, cloned into CACHE;
    else None, as before an org has one. `fresh` fast-forwards the clone, as at a run's start; offline, the clone
    stays as it was."""
    import pipeline  # here, because pipeline imports this module
    v = os.environ.get("JUNGLE_PACK") or pipeline.own(repo, "HEAD").get("pack")
    if not v:
        return None
    p = where(v, repo, CACHE)
    if URL.match(v) and (fresh or not p.exists()) and (err := refresh(v, repo, CACHE)):
        if not p.exists():
            raise SystemExit(f"pack: {err}")
        print(f"pack: {err}\nCarrying on with the org repo as it was.", file=sys.stderr)  # offline is fine
    if not p.is_dir():
        raise SystemExit(f"pack: no folder at {p}; check `pack:` in .jungle/config.yaml, or $JUNGLE_PACK")
    return p


def where(v: str, repo, cache: Path) -> Path:
    """Where `pack:` or an entry of `repos:` is: a path from the repo's root (`~` allowed), or a git URL's
    clone in `cache`, named after the URL's last part."""
    return cache / repo_name(v) if URL.match(v) else Path(repo, Path(v).expanduser())


def repo_name(url: str) -> str:
    return re.split(r"[/:]", url.rstrip("/"))[-1].removesuffix(".git")


def refresh(v: str, repo, cache: Path) -> str | None:
    """Clones a git URL into `cache`, or fetches and fast-forwards its clone; a path is left as it is. Returns what
    went wrong, if anything, so offline the caller can carry on with the clone as it was."""
    p = where(v, repo, cache)
    if not URL.match(v):
        return None
    for cmd in [["fetch", "-q"], ["merge", "--ff-only", "-q", "@{u}"]] if p.exists() else [["clone", "-q", v, str(p)]]:
        if (r := subprocess.run(["git", *cmd], cwd=p if p.exists() else None, capture_output=True, text=True)).returncode:
            return f"can't {cmd[0]} {v}: {r.stderr.strip()}"
    return None


def layers(repo) -> list[Path]:
    """Where agents, workflows, templates and skills come from, first match wins: the repo's .jungle/, the pack, then
    jungle-code."""
    return [d for d in (Path(repo, ".jungle"), pack(repo), ENGINE) if d]


def find(repo, kind: str, name: str) -> Path | None:
    """The first `<layer>/<kind>/<name>` that exists, such as find(repo, "agents", "critic.md")."""
    return next((p for d in layers(repo) if (p := d / kind / name).exists()), None)


def every(repo, kind: str, pattern: str = "*") -> dict[str, Path]:
    """{name: path} for everything of a kind that `repo` can use, first match wins."""
    found = {}
    for d in reversed(layers(repo)):
        found |= {p.name: p for p in sorted((d / kind).glob(pattern))}
    return found


def workflow_in(layer: Path, name: str) -> Path | None:
    """A layer's workflow: its folder's `workflows/<name>/workflow.yaml`, or the file `workflows/<name>.yaml`. With both,
    it refuses to choose, so neither shadows the other unnoticed."""
    folder, file = layer / "workflows" / name / "workflow.yaml", layer / "workflows" / f"{name}.yaml"
    if folder.is_file() and file.is_file():
        raise SystemExit(f"workflow {name!r} is both {file} and {folder}; delete one")
    return folder if folder.is_file() else file if file.is_file() else None


def workflow(repo, name: str) -> Path | None:
    return next((p for d in layers(repo) if (p := workflow_in(d, name))), None)


def workflows(repo) -> dict[str, Path]:
    """{name: its workflow.yaml or <name>.yaml} for every workflow `repo` can use, first match wins."""
    found = {}
    for d in reversed(layers(repo)):
        w = d / "workflows"
        found |= {n: workflow_in(d, n) for n in sorted({p.stem for p in w.glob("*.yaml")} | {p.parent.name for p in w.glob("*/workflow.yaml")})}
    return found


def workflow_name(path: Path) -> str:
    return path.parent.name if path.name == "workflow.yaml" else path.stem


PIN = ("repo", "path", "commit", "license")  # what a skill's pin in config's `skills:` must say


def pinned(repo, name: str) -> dict | None:
    """A skill's pin in config's `skills:`: the repo it comes from, its folder there, the commit and the licence."""
    import pipeline
    pin = (pipeline.config(repo).get("skills") or {}).get(name)
    return pin if isinstance(pin, dict) else None


def skill(repo, name: str) -> Path | None:
    """A skill's folder: skills/<name>/ in the first layer that has it, else its pin's folder in a clone of the pinned
    repo at the pinned commit, in CACHE/skills/. The clone is made once and never changes, so offline it's used as it
    is. Raises ValueError when a pin can't be cloned or has no SKILL.md."""
    if p := find(repo, "skills", f"{name}/SKILL.md"):
        return p.parent
    if not (pin := pinned(repo, name)):
        return None
    clone = CACHE / "skills" / f"{repo_name(str(pin.get('repo')))}@{pin.get('commit')}"
    if not clone.is_dir():
        tmp = clone.with_name(clone.name + ".part")  # a clone that was cut off is never used
        shutil.rmtree(tmp, ignore_errors=True)
        for cmd in (["clone", "-q", "--no-checkout", str(pin.get("repo")), str(tmp)], ["-C", str(tmp), "checkout", "-q", "--detach", str(pin.get("commit"))]):
            if (r := subprocess.run(["git", *cmd], capture_output=True, text=True)).returncode:
                raise ValueError(f"skill {name!r}: can't {cmd[0] if cmd[0] == 'clone' else 'check out'} {pin.get('repo')}@{pin.get('commit')}: {r.stderr.strip()}")
        tmp.rename(clone)
    if not (clone / str(pin.get("path")) / "SKILL.md").is_file():
        raise ValueError(f"skill {name!r}: no SKILL.md in {pin.get('path')!r} of {pin.get('repo')}@{pin.get('commit')}")
    return clone / str(pin.get("path"))


def load_agent(name: str, repo=".") -> Role:
    path = find(repo, "agents", f"{name}.md")
    if path is None:
        raise FileNotFoundError(f"no agent {name!r} in .jungle/agents/, the pack's agents/ or jungle-code's")
    return read_agent(path)


NEEDS = [  # what a run needs on the machine: (the command that answers 0 when it's ready, to install it, to log in)
    (["claude", "auth", "status"], "curl -fsSL https://claude.ai/install.sh | bash", "claude auth login, or set ANTHROPIC_API_KEY"),
    (["gh", "auth", "status"], "brew install gh, or see https://cli.github.com", "gh auth login"),
]


def missing() -> list[str]:
    """What this machine lacks for a run, as the commands that fix it: the harness, logged in, and gh."""
    return [f"{cmd[0]} isn't installed: {install}" if not shutil.which(cmd[0]) else f"{cmd[0]} isn't logged in: {login}"
            for cmd, install, login in NEEDS if not shutil.which(cmd[0]) or subprocess.run(cmd, capture_output=True).returncode]


@dataclass
class RoleResult:
    text: str  # the agent's last message; its step output is the file it wrote under .jungle/out/
    cost_usd: float
    session_id: str
    tokens: dict = field(default_factory=dict)  # in, out, cached
    error: str | None = None  # the run ended in an error, such as its budget or turn limit; cost and session still count


def in_scope(rel_path: str, dirs: list[str]) -> bool:
    return any(rel_path == d.rstrip("/") or rel_path.startswith(d.rstrip("/") + "/") for d in dirs)


def path_guard(cwd: str, writable: list[str]) -> dict:
    """Keeps a read agent's Write and Edit inside `writable`. Checks that matter run outside the harness."""
    root = Path(cwd).resolve()

    async def guard(inp, tool_use_id, ctx):
        target = (root / inp["tool_input"].get("file_path", "")).resolve()
        try:
            ok = in_scope(target.relative_to(root).as_posix(), writable)
        except ValueError:  # outside the worktree
            ok = False
        if ok:
            return {}
        return {"hookSpecificOutput": {
            "hookEventName": inp["hook_event_name"],
            "permissionDecision": "deny",
            "permissionDecisionReason": f"This phase may only write under: {', '.join(writable)}",
        }}

    return {"PreToolUse": [HookMatcher(matcher="Write|Edit", hooks=[guard])]}


# ponytail: Claude-only. Another harness = another pair of functions with these signatures, picked by `harness`.
async def run_role(name: str, prompt: str, cwd: str, model: str | None = None, resume: str | None = None) -> RoleResult:
    """Runs the agent headless. Resuming is a saving, never a dependency: if it fails, a fresh session starts."""
    if resume:
        try:
            return await _run(name, prompt, cwd, model, resume)
        except _NoResult:
            pass
    return await _run(name, prompt, cwd, model, None)


class _NoResult(RuntimeError):
    pass


async def _run(name, prompt, cwd, model, resume) -> RoleResult:
    r = load_agent(name, cwd)
    read = r.tools == "read"
    opts = ClaudeAgentOptions(
        model=model or r.model,
        effort=r.effort,
        system_prompt={"type": "preset", "preset": "claude_code", "append": r.prompt},
        tools=TOOLS[r.tools] + (["Write", "Bash"] if read else []) + ["Skill"],
        allowed_tools=TOOLS[r.tools] + (["Write", *GIT_READ] if read else []) + ["Skill"],
        permission_mode="dontAsk",  # anything not pre-approved is denied, never prompts
        cwd=cwd,
        setting_sources=["project"],  # target repo's CLAUDE.md and .claude/skills
        strict_mcp_config=True,  # not the connectors on the developer's account: 100,000 tokens an agent can't use
        max_turns=r.max_turns,
        max_budget_usd=r.budget_usd,
        hooks=path_guard(cwd, [OUT]) if read else None,
        sandbox={"enabled": True, "failIfUnavailable": True, "autoAllowBashIfSandboxed": False},  # Bash only as allowed
        resume=resume,
    )
    res = None
    try:
        async for msg in query(prompt=prompt, options=opts):
            if isinstance(msg, ResultMessage):
                res = msg  # keep draining so the SDK shuts down cleanly
    except Exception as e:
        if res is None:
            raise _NoResult(f"{name} failed before a result: {e}") from e  # e.g. a session that can't be resumed
        # the SDK raises after yielding an error result; `res` explains it below
    if res is None:
        raise _NoResult(f"{name} ended without a result")
    error = None
    if res.is_error or res.subtype != "success":
        error = (f"{name} failed: {res.result or '; '.join(res.errors or []) or res.subtype} "
                 f"(subtype={res.subtype} stop={res.stop_reason} api_status={res.api_error_status})")
    u = res.usage or {}
    tokens = {"in": u.get("input_tokens", 0), "out": u.get("output_tokens", 0), "cached": u.get("cache_read_input_tokens", 0)}
    return RoleResult(res.result or "", res.total_cost_usd or 0.0, res.session_id, tokens, error)


def interactive(name: str, prompt: str, cwd: str, model: str | None = None, resume: str | None = None,
                ending: str = "brings you back to this terminal") -> int:
    """Opens Claude Code's own UI on the agent, for human steps and `jungle design`. Returns its exit code when the
    developer ends it. A resumed session is forked, so the headless one it came from stays as it was: the writer's
    next headless run resumes that, without the whole conversation. If resuming fails, a fresh session opens instead.
    `ending` says what ending the session does; it's printed, in colour, before the session opens."""
    r = load_agent(name, cwd)

    def claude(resume):
        return subprocess.run(["claude", prompt,  # the prompt first: --allowed-tools takes every argument after it
            "--model", model or r.model, "--append-system-prompt", r.prompt, "--setting-sources", "project",
            *(["--effort", r.effort] if r.effort else []), *(["--resume", resume, "--fork-session"] if resume else []),
            "--allowed-tools", *[t for t in TOOLS[r.tools] if t != "Bash"], "Skill"], cwd=cwd).returncode  # Bash still asks

    say(f"▶ Opening Claude Code as {name}. Type /exit when you're finished: ending the session {ending}.")
    rc = claude(resume)
    if rc and resume:  # ponytail: a session that won't resume and a session ended with an error look alike here
        rc = claude(None)
    say("◀ Claude Code closed. Back in jungle.")
    return rc


def say(line: str) -> None:
    """A line the developer mustn't miss, around an interactive session: bold yellow, unless NO_COLOR is set."""
    color = sys.stderr.isatty() and not os.environ.get("NO_COLOR")
    print(f"\n\033[1;33m{line}\033[0m\n" if color else f"\n{line}\n", file=sys.stderr, flush=True)
