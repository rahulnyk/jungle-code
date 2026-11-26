"""Role table and the one function that runs a role. The only file that talks to a model."""
from dataclasses import dataclass
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, ResultMessage, query

PROMPTS = Path(__file__).parent / "roles"
READ = ["Read", "Grep", "Glob"]
WRITE = READ + ["Edit", "Write", "Bash"]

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


@dataclass(frozen=True)
class Role:
    model: str
    effort: str
    tools: list[str]
    budget_usd: float
    max_turns: int
    schema: dict | None = None  # set → the role must return JSON matching it


ROLES = {
    "dev_red":   Role("claude-opus-5-5",   "high",   WRITE, 3.0, 60),
    "dev_green": Role("claude-opus-5-5",   "xhigh",  WRITE, 10.0, 150),
    "reviewer":  Role("claude-sonnet-5-5", "medium", READ,  1.0, 30, FINDINGS),
}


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
    r = ROLES[name]
    opts = ClaudeAgentOptions(
        model=model or r.model,
        effort=r.effort,
        system_prompt={"type": "preset", "preset": "claude_code", "append": (PROMPTS / f"{name}.md").read_text()},
        tools=r.tools,
        allowed_tools=r.tools,
        permission_mode="dontAsk",  # anything not pre-approved is denied, never prompts
        cwd=cwd,
        setting_sources=["project"],  # target repo's CLAUDE.md and .claude/skills
        max_turns=r.max_turns,
        max_budget_usd=r.budget_usd,
        output_format={"type": "json_schema", "schema": r.schema} if r.schema else None,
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
    out = res.structured_output if r.schema else (res.result or "")
    if out is None:
        raise RuntimeError(f"{name} returned no structured output")
    return RoleResult(out, res.total_cost_usd or 0.0, res.session_id)
