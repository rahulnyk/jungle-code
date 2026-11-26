# Jungle Code

An autonomous TDD coding pipeline built on the Claude Agent SDK. Each role is played by a character from Kipling's *The Jungle Book*.

## The pack

| Character | Role | Status |
|---|---|---|
| **Akela**, the pack leader | Supervisor: the pipeline that runs the gates and loop (`pipeline.py`) | ✅ v0.1 |
| **Mowgli**, the man-cub | Developer: `dev_red` writes failing tests, `dev_green` makes them pass | ✅ v0.1 |
| **Rikki-Tikki-Tavi**, the mongoose | Reviewer: hunts bugs (`reviewer`) | ✅ v0.1 |
| **Raksha**, Mother Wolf | Product manager: turns an intent into the PRD, checked against the wiki and the code (`prd_writer`) | planned |
| **Bagheera**, the panther | Team lead: writes the plan, design included (`planner`) | planned |
| **Hathi**, the elephant | Architect: keeps the Law of the Jungle; checks plans that change the dependency graph (`architect`) | planned |
| **Kaa**, the python | Security: probes every hole (`security`) | planned |
| **Baloo**, the bear | Librarian: seeds the wiki, compiles merged changes into the team's wiki batch, and tidies it (`librarian`) | planned |
| **Chil**, the kite | Triage: scouts incoming intents | planned |
| **Tha**, First of the Elephants, who made the Jungle | Designer: creates agents, workflows and templates, reusing existing ones first (`designer`, `jungle design`) | next |
| **Mang**, the bat | Spec reviewer: checks requirements, plan and tasks against each other before build (`spec_reviewer`) | planned |
| **Kotick**, the White Seal | Coach: learns from runs; proposes changes to prompts, skills, models and workflows, plus new evals and new agents (`coach`) | planned |

The wiki is *The Law of the Jungle*. In code, roles keep their functional names (`dev_red`, `reviewer`, …) so they're obvious at 3am. The target architecture, from intent to wiki, is in [ARCHITECTURE.md](ARCHITECTURE.md). [DESIGN.md](DESIGN.md) holds the earlier decisions it builds on.

**v0.1:** `dev_red` (writes failing tests) → `dev_green` (makes them pass) → `reviewer`. If the reviewer finds a blocker, the change goes back to `dev_green`, for at most 3 rounds. Every gate is checked by code, not by trusting the agent:

- **Red** may change only files under `tests/`, and the new tests must fail.
- **Green** may change only files under `src/`, and the whole suite must pass.
- **Review** returns structured findings. Anything rated `major` or `blocker` sends the change back.

Agents only edit files. The harness makes the git worktree, branch and commits.

## Files

| File | What it is |
|---|---|
| `roles.py` | Role table (model, effort, tools, budget) and `run_role()`, the only code that calls a model |
| `pipeline.py` | The steps, gates and loop, plus the command-line entry point |
| `worker.py` | Temporal mode: the loop as a durable workflow, each step as an activity |
| `roles/*.md` | One prompt file per role |
| `ARCHITECTURE.md` | Where the pack is heading: workflows, agents, skills, harness adapters, cost, evals, learning and the wiki |
| `DESIGN.md` | Earlier decisions: PRD drafting, escapes and the wiki |
| `test_pipeline.py` | Offline tests: fake roles replace the model, everything else runs for real |

## Setup

```bash
uv sync
uv run pytest -q                    # offline, costs nothing
```

The API key goes in `.env` at the repo root. Git ignores that file, and the SDK doesn't read it, so pass it with `uv run --env-file .env`:

```bash
echo 'ANTHROPIC_API_KEY=sk-ant-...' > .env && chmod 600 .env
uv run --env-file .env python pipeline.py <repo> "<task>"
```

## Try it on a demo repo

```bash
mkdir -p /tmp/demo/src /tmp/demo/tests && cd /tmp/demo
printf '[pytest]\npythonpath = src\n' > pytest.ini
printf '__pycache__/\n.pytest_cache/\n' > .gitignore
git init -q -b main && git add -A && git commit -qm init
cd -
uv run python pipeline.py /tmp/demo "add a slugify(text) function that lowercases, trims and joins words with hyphens"
```

The output shows the status (`ready` or `needs_human`), the branch, the worktree under `work/`, and the cost of each role. For any other repo, pass `--src`, `--tests` and `--test-cmd`.

## Temporal mode (durable runs and a dashboard)

With `--temporal`, the same loop runs as a Temporal workflow. Each step (worktree, each agent, each gate, each commit) is an activity, so the Temporal UI shows it live with its inputs, outputs, timings and errors. A failed API call is retried on its own, and a run that dies picks up where it stopped. Gate failures aren't retried; the workflow fails with the gate's message.

One-time setup:

```bash
brew install temporal
```

Then use three terminals:

```bash
temporal server start-dev --db-filename ~/.temporal/dev.db   # 1: server; UI at http://localhost:8233
uv run --env-file .env python worker.py                       # 2: worker; runs the agents, so it needs the key
uv run python pipeline.py /tmp/demo "<task>" --temporal       # 3: submit a task and wait for the result
```

Open http://localhost:8233 and click the `build-…` workflow to watch it. The `--db-filename` flag keeps history across server restarts. Without it, the history is held in memory. On a server, point `ADDRESS` in `worker.py` at Temporal Cloud or a self-hosted cluster.

## Swapping models

```bash
uv run python pipeline.py /tmp/demo "..." --model dev_green=claude-sonnet-5-5 --model reviewer=claude-opus-5-5
```

Defaults are in `ROLES` in `roles.py`. To use a non-Claude provider for a role, add a function that returns a `RoleResult` and pick it from a prefix in the model name. `pipeline.py` never sees which provider ran a role.

## Roadmap

- ~~Temporal workflow~~ ✅ (stays optional)
- **Phase 0:** agents as files, and the `jungle` CLI with `jungle check`
- **Phase 1:** the designer (`jungle design`), and two TDD workflows inspired by OpenSpec and spec-kit, run end to end
- **Phase 2:** evals for every agent, and the coach
- **Phase 3:** MCP servers, the preflight and the credentials file
- **Phase 4:** the wiki: seed, compile, tidy
- **Phase 5:** Codex and Gemini adapters, then CI

See [ARCHITECTURE.md](ARCHITECTURE.md) §16.
