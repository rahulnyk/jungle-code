"""Agents, read from agents/*.md, and the Claude adapter that runs them: run_role() headless, interactive() in Claude Code's UI.
The only file that talks to a model."""
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, ResultMessage, query

AGENTS = Path(__file__).parent / "agents"
READ = ["Read", "Grep", "Glob"]
TOOLS = {"read": READ, "write": READ + ["Edit", "Write", "Bash"]}
SKILLS_DIR = ".claude/skills"  # where Claude Code finds a project's skills

FINDINGS = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["blocker", "major", "minor"]},
                    "file": {"type": "string"},
                    "issue": {"type": "string"},
                    "fix": {"type": "string"},
                },
                "required": ["severity", "issue"],
            },
        },
    },
    "required": ["summary", "findings"],
}


SCHEMAS = {"findings": FINDINGS}  # an agent's `output` names one; it must then return JSON matching it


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
    output: str | None = None  # a key of SCHEMAS
    skills: list[str] = field(default_factory=list)  # checked by `jungle check`; loaded per step from Phase 1


def read_agent(path: Path) -> Role:
    text = path.read_text()
    head, sep, body = text.removeprefix("---\n").partition("\n---\n")
    if not text.startswith("---\n") or not sep:
        raise ValueError("no frontmatter between --- lines")
    return Role(**yaml.safe_load(head), prompt=body.strip())  # TypeError names an unknown or missing field


def load_agent(name: str) -> Role:
    return read_agent(AGENTS / f"{name}.md")


@dataclass
class RoleResult:
    output: dict | str  # structured output if the role has a schema, else the final text
    cost_usd: float
    session_id: str


def in_scope(rel_path: str, dirs: list[str]) -> bool:
    return any(rel_path == d.rstrip("/") or rel_path.startswith(d.rstrip("/") + "/") for d in dirs)


def path_guard(cwd: str, writable: list[str]) -> dict:
    """Early feedback for the agent. The real gate is the git diff check in pipeline.py (Bash can write too)."""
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


# ponytail: Claude-only. Another provider = another function returning RoleResult, picked by a model prefix.
async def run_role(name: str, prompt: str, cwd: str, writable: list[str] | None = None,
                   model: str | None = None) -> RoleResult:
    r = load_agent(name)
    opts = ClaudeAgentOptions(
        model=model or r.model,
        effort=r.effort,
        system_prompt={"type": "preset", "preset": "claude_code", "append": r.prompt},
        tools=TOOLS[r.tools],
        allowed_tools=TOOLS[r.tools],
        permission_mode="dontAsk",  # anything not pre-approved is denied, never prompts
        cwd=cwd,
        setting_sources=["project"],  # target repo's CLAUDE.md and .claude/skills
        max_turns=r.max_turns,
        max_budget_usd=r.budget_usd,
        output_format={"type": "json_schema", "schema": SCHEMAS[r.output]} if r.output else None,
        hooks=path_guard(cwd, writable) if writable else None,
        sandbox={"enabled": True, "failIfUnavailable": True},
    )
    res = None
    try:
        async for msg in query(prompt=prompt, options=opts):
            if isinstance(msg, ResultMessage):
                res = msg  # keep draining so the SDK shuts down cleanly
    except Exception:
        if res is None:
            raise  # failed before producing a result
        # the SDK raises after yielding an error result; `res` explains it below
    if res is None:
        raise RuntimeError(f"{name} ended without a result")
    if res.is_error or res.subtype != "success":
        raise RuntimeError(f"{name} failed: subtype={res.subtype} stop={res.stop_reason} "
                           f"api_status={res.api_error_status} errors={res.errors} result={res.result!r}")
    out = res.structured_output if r.output else (res.result or "")
    if out is None:
        raise RuntimeError(f"{name} returned no structured output")
    return RoleResult(out, res.total_cost_usd or 0.0, res.session_id)


def interactive(name: str, prompt: str, cwd: str, model: str | None = None, resume: str | None = None) -> int:
    """Opens Claude Code's own UI on the agent, for human steps and `jungle design`. Returns when the developer ends it."""
    r = load_agent(name)
    cmd = ["claude", prompt,  # the prompt first: --allowed-tools takes every argument after it
           "--model", model or r.model, "--append-system-prompt", r.prompt, "--setting-sources", "project",
           *(["--effort", r.effort] if r.effort else []), *(["--resume", resume] if resume else []),
           "--allowed-tools", *[t for t in TOOLS[r.tools] if t != "Bash"], "Skill"]  # Bash still asks
    return subprocess.run(cmd, cwd=cwd).returncode
