# Jungle Code

An autonomous coding harness built on the Claude Agent SDK: workflows of agents take a change from an intent to a PR. Each role is played by a character from Kipling's *The Jungle Book*.

## The pack

| Character | Role | Status |
|---|---|---|
| **Akela**, the pack leader | Supervisor: the workflow runner, with its checks, loops, run record and ledger (`jungle run`, `pipeline.py`) | ✅ Phase 1 |
| **Mowgli**, the man-cub | Developer: `dev_red` writes failing tests, `dev_green` makes them pass | ✅ v0.1 |
| **Rikki-Tikki-Tavi**, the mongoose | Reviewer: hunts bugs (`reviewer`) | ✅ v0.1 |
| **Raksha**, Mother Wolf | Product manager: turns an intent into the PRD, checked against the wiki and the code (`prd_writer`) | planned |
| **Bagheera**, the panther | Team lead: writes the plan, design included (`planner`) | planned |
| **Hathi**, the elephant | Architect: keeps the Law of the Jungle; checks plans that change the dependency graph (`architect`) | planned |
| **Kaa**, the python | Security: probes every hole (`security`) | planned |
| **Baloo**, the bear | Librarian: seeds the wiki, compiles merged changes into the team's wiki batch, and tidies it (`librarian`) | planned |
| **Chil**, the kite | Triage: scouts incoming intents | planned |
| **Tha**, First of the Elephants, who made the Jungle | Designer: creates agents, workflows and templates, reusing existing ones first (`designer`, `jungle design`) | ✅ Phase 1 |
| **Mang**, the bat | Spec reviewer: checks requirements, plan and tasks against each other before build (`spec_reviewer`) | planned |
| **Kotick**, the White Seal | Coach: learns from runs; proposes changes to prompts, skills, models and workflows, plus new evals and new agents (`coach`) | planned |

The wiki is *The Law of the Jungle*. In code, roles keep their functional names (`dev_red`, `reviewer`, …) so they're obvious at 3am. The target architecture, from intent to wiki, is in [ARCHITECTURE.md](ARCHITECTURE.md). [DESIGN.md](DESIGN.md) holds the earlier decisions it builds on.

**`jungle run "<task>"`** starts a change named after the task and runs `workflows/tdd.yaml` on it: `dev_red` (writes failing tests) → `dev_green` (makes them pass) → `reviewer`. If the reviewer finds a blocker, the change goes back to `dev_green`, for at most 3 runs of green. Every check is run by code, not by trusting the agent:

- **Red** may change only files under `tests/`, and the new tests must fail (`jungle gate --only tests --expect fail`).
- **Green** may change only files under `src/`, and the whole suite must pass.
- **Review** reports findings. Anything rated `major` or `blocker` sends the change back.

Agents only edit files and write their step output. The runner makes the worktree and branch, commits each step, keeps the run record in `changes/<id>/runs/`, and opens the PR. A run that stops, for a check that keeps failing, the budget or a human step, continues with `jungle run <id>`, on this laptop or another.

## Files

| File | What it is |
|---|---|
| `agents/*.md` | One file per agent: frontmatter (model, effort, tools, budget) and its prompt |
| `roles.py` | Reads agent files; `run_role()` and `interactive()` are the only code that calls a model |
| `pipeline.py` | The workflow runner: state from the run record, steps, checks, loops, human steps, the lock, and `jungle cost` |
| `workflows/*.yaml` | Steps with bounded loops and pieces of work. `tdd` is red → green → review |
| `jungle.yaml` | Team defaults: rounds, the change budget, the test command and paths. A repo's `.jungle/config.yaml` overrides them |
| `jungle.py` | The `jungle` CLI: `run`, `cost`, `check` (validates agents and workflows), `gate` (a step's scope and test check) and `design` |
| `skills/jungle-design/SKILL.md` | The designer's procedure: interview, reuse before creating, write, `jungle check`, eval cases |
| `skills/jungle-design/reference.md` | Every file format, for people and the `designer` |
| `ARCHITECTURE.md` | Where the pack is heading: workflows, agents, skills, harness adapters, cost, evals, learning and the wiki |
| `DESIGN.md` | Earlier decisions: PRD drafting, escapes and the wiki |
| `test_pipeline.py` | Offline tests of the runner: a fake adapter replaces the model, and everything else runs for real |
| `test_jungle.py` | `jungle check` on the shipped files and on broken ones, `jungle gate`, and the CLI |

## Setup

```bash
uv sync
uv run pytest -q                    # offline, costs nothing
uv run jungle check                 # after editing an agent or workflow
uv run jungle design "<what you want>"   # the designer, in Claude Code, writes an agent, workflow or template
```

`jungle run` works on the git repo you're in, so install the CLI once to use it from any repo. The install is editable, so it follows this checkout:

```bash
uv tool install -e .                # or, from the target repo: uv run --project <jungle-code> jungle run ...
```

The API key goes in `.env` at the root of jungle-code, unless Claude Code is already logged in. Git ignores that file, and `jungle run` and `jungle design` load it:

```bash
echo 'ANTHROPIC_API_KEY=sk-ant-...' > .env && chmod 600 .env
```

## Try it on a demo repo

```bash
mkdir -p /tmp/demo/src /tmp/demo/tests && cd /tmp/demo
printf '[pytest]\npythonpath = src\n' > pytest.ini
printf '__pycache__/\n.pytest_cache/\n' > .gitignore
git init -q -b main && git add -A && git commit -qm init
jungle run "add a slugify(text) function that lowercases, trims and joins words with hyphens"
jungle cost --by agent
```

The output shows the status (`done` or `stopped`, and why), the change's worktree under `~/.jungle/worktrees/`, what it spent, and anything still open. Continue a stopped change with `jungle run <id>`. For any other repo, set `test_cmd` and `paths` in its `.jungle/config.yaml`.

## Swapping models

```bash
jungle run "..." --model dev_green=claude-sonnet-5-5 --model reviewer=claude-opus-5-5
```

Defaults are in each agent's frontmatter in `agents/`. Another harness, such as Codex, is another adapter: a `run_role()` and an `interactive()` with the same signatures. `pipeline.py` never sees which harness ran a step.

## Roadmap

- ✅ **Phase 0:** agents as files, and the `jungle` CLI with `jungle check`
- **Phase 1:** the designer (`jungle design`), and two TDD workflows inspired by OpenSpec and spec-kit, run end to end
- **Phase 2:** evals for every agent, and the coach
- **Phase 3:** MCP servers, the preflight and the credentials file
- **Phase 4:** the wiki: seed, compile, tidy
- **Phase 5:** Codex and Gemini adapters, then CI

See [ARCHITECTURE.md](ARCHITECTURE.md) §16.
