# Jungle Code file formats

The formats of the files that make up the pack, for people and for the `designer` agent. `jungle check` enforces the fields, names and links on this page, so run it after every edit. It doesn't check values such as `model` or `effort`, which the harness rejects at run time.

```bash
uv run jungle check                      # every agent and workflow
uv run jungle check workflows/tdd.yaml   # one file; a workflow also prints its step graph
```

Before creating anything, list what exists (`agents/`, `workflows/`, `templates/`, `skills/`, `skills.lock`) and reuse it. A new agent is the last resort.

## Agents: `agents/<name>.md`

One Markdown file per agent, in the shape of a Claude Code subagent. The frontmatter configures the agent, and the body is its prompt, appended to the harness's own system prompt.

```markdown
---
name: reviewer
description: Reviews a diff for bugs and returns structured findings. Read-only.
model: claude-sonnet-5-5
effort: medium
tools: read
budget_usd: 1
max_turns: 30
output: findings
---
You are a code reviewer. ...
```

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | the file name without `.md`; snake_case, functional (`dev_red`, not `mowgli`) |
| `description` | yes | one line: what it writes or returns, from what |
| `model` | yes | an exact model ID; `--model name=…` overrides it per run |
| `tools` | yes | `read` (Read, Grep, Glob) or `write` (those plus Edit, Write, Bash) |
| `effort` | no | the harness's reasoning effort: `low` · `medium` · `high` · `xhigh` · `max` |
| `budget_usd` | no, 1 | the most one attempt may spend |
| `max_turns` | no, 30 | the most turns one attempt may take |
| `output` | no | the name of a JSON schema the agent must return, from `SCHEMAS` in `roles.py`. Today only `findings`: `{summary, findings: [{severity: blocker·major·minor, file, issue, fix}]}`. It goes when the workflow runner arrives, because every step then returns the step output below. |
| `skills` | no, [] | skill names; each must be in `skills/` or `skills.lock` |

Unknown fields are errors, so a typo can't silently do nothing. Keep the prompt short and specific: what the agent is, what it may touch, and what it finishes with. The target repo's `AGENTS.md` (or `CLAUDE.md`) supplies the repo's conventions, so don't repeat them here.

## Workflows: `workflows/<name>.yaml`

A workflow is a list of steps. `needs` says which steps must finish first, and steps that don't need each other run side by side. Loops come from `check` and `back_to`, and are bounded by `rounds` in config. There are no conditions or expressions.

```yaml
name: spec                     # the file name without .yaml
description: Requirements, written and critiqued before the developer sees them.
steps:
  - id: prd
    agent: prd_writer
    template: prd.md
  - id: critique
    agent: spec_reviewer
    needs: [prd]
    back_to: prd               # blocker or major findings go back to the writer
  - id: review
    human: Read prd.md and answer its open questions.
    needs: [critique]
    back_to: prd               # the session resumes the writer's; changes go round the loop again
```

The top level has `name`, `steps` and an optional `description`. Each step has an `id`, unique in the workflow, and exactly one of these four, which sets its type:

| Field | The step |
|---|---|
| `agent` | runs an agent in `agents/`. A list, such as `[reviewer, security]`, runs them side by side on the same input and merges their findings. |
| `run` | runs a shell command |
| `workflow` | runs another workflow in `workflows/`, which must not lead back to this one |
| `human` | opens an interactive session with the developer, resuming the `back_to` step's session; the text says what it's for |

Any step can also have these:

| Field | Meaning |
|---|---|
| `needs` | the IDs of steps that must be done first. When a step runs again, every step that needs it runs again too. |
| `check` | a command run after the step, such as `jungle gate --only tests --expect fail`. A non-zero exit runs the step again, with the command's output as the failure report. |
| `back_to` | a step this one needs, directly or further back. Blocker or major findings in this step's output, or the developer's changes at a human step, send the work back there. |
| `for_each` | a file that lists items, such as the pieces of work in `plan.md`. The step runs once per item, in the order the items' `after:` lines set. A `workflow` step gives each item its own branch and PR. Not with a list of agents. |

An agent step can also take `template` (a file under `templates/` for the agent to fill in), `skills` (on top of the agent's own) and `model` (overriding the agent's).

Every step returns the same output: `status`, `summary`, `files`, `findings`, `questions` and a free-form `data`. The next step's prompt starts with the summary and files of each step it needs. Agents don't stop to ask questions. They put each one in their document's *Open questions* with a proposed answer, and the developer answers them at a human step.

Before adding a field, apply the test in ARCHITECTURE.md §4: the runner must need to see it, it must be plain data with a fixed meaning, and a `run` step mustn't already cover it.

`jungle check` rejects unknown fields, names that don't exist, `needs` that wait on each other in a cycle, a `back_to` that isn't upstream, and a workflow that calls itself. It prints the graph with a number per wave, so steps that share a number run side by side:

```
  1. red: dev_red  [check]
  2. green: dev_green  [check]
  3. review: reviewer  [back to green]
```

`jungle gate --only <dir>... --expect pass|fail [--test-cmd …]` is the check for code steps. It fails if the step changed nothing or changed files outside `--only`, or if the test suite didn't end as expected.

## Templates: `templates/<path>`

A template is the skeleton of the document an agent step writes, with its headings and a line under each saying what goes there. It lets one agent write different documents: `prd_writer` fills in a PRD, an OpenSpec delta or a spec-kit spec, depending on the step. A template borrowed from another project keeps its licence notice and the upstream commit beside it.

## Skills

A skill is an Agent Skills folder with a `SKILL.md`. It's either our own, in `skills/<name>/`, or pinned from another repo in `skills.lock`:

```yaml
tdd: {git: github.com/mattpocock/skills, path: skills/engineering/tdd, rev: 3f2a1c9}
```

The lock is the allowlist: an agent or step can name only skills that are in it or in `skills/`.

## Eval cases: `evals/<agent>/<case>.yaml`

A case freezes an agent's inputs and says what counts as a pass. Every new agent gets two or three. `jungle eval` runs them from Phase 2; until then, people read them.

```yaml
agent: planner
repo: seeonee/product@a1b2c3                     # where the case runs: owner/name@commit
inputs: {prd.md: cases/partial-refunds/prd.md}   # files the agent is given, from evals/<agent>/
checks:
  - run: grep -q '^## Open questions' plan.md   # a command that must exit 0
  - ask: Does the plan raise or answer whether partial refunds settle in the original currency?
```

| Field | Meaning |
|---|---|
| `agent` | the agent under test |
| `repo` | the repo and commit it runs in; `jungle-code@<commit>` for the designer |
| `inputs` | a file name for each input, mapped to a file under `evals/<agent>/`. They go in the change folder before the run. The designer's input is `request.md`, the request. |
| `checks` | each one is `run:`, a command that must exit 0, or `ask:`, a yes-or-no question a model answers about the result. Prefer `run:`. |

## Not yet

These are in ARCHITECTURE.md, at the root of jungle-code, but don't run yet. `jungle check` doesn't check documents' sections yet, so eval cases use plain commands such as `grep`. `budget_usd` and `max_turns` cap headless runs only; an interactive session, such as `jungle design`, has no cap. Model tiers (`fast` · `balanced` · `deep`) aren't resolved, so use an exact model ID. `jungle check` rejects the `harness` and `mcp` fields, and per-repo overrides in `.jungle/` aren't read. Workflow files are checked today, and the workflow runner that runs them arrives in Phase 1. Until then, `pipeline.py` runs the equivalent of `workflows/tdd.yaml`.
