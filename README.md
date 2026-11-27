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
| **Tha**, First of the Elephants, who made the Jungle | Designer: creates agents, workflows and templates, reusing existing ones first (`designer`, `jungle design`) | ✅ Phase 1 |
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
| `agents/*.md` | One file per agent: frontmatter (model, effort, tools, budget) and its prompt |
| `roles.py` | Reads agent files; `run_role()` and `interactive()` are the only code that calls a model |
| `pipeline.py` | The steps, gates and loop, plus the command-line entry point |
| `workflows/*.yaml` | Steps with bounded loops and fan-out. `tdd` is what `pipeline.py` runs today; the runner comes in Phase 1 |
| `jungle.py` | The `jungle` CLI. So far `jungle check`, which validates agents and workflows; `jungle gate`, a step's scope and test check; and `jungle design` |
| `skills/jungle-design/SKILL.md` | The designer's procedure: interview, reuse before creating, write, `jungle check`, eval cases |
| `skills/jungle-design/reference.md` | Every file format, for people and the `designer` |
| `ARCHITECTURE.md` | Where the pack is heading: workflows, agents, skills, harness adapters, cost, evals, learning and the wiki |
| `DESIGN.md` | Earlier decisions: PRD drafting, escapes and the wiki |
| `test_pipeline.py` | Offline tests: fake roles replace the model, everything else runs for real |
| `test_jungle.py` | `jungle check` on the shipped files and on broken ones, and `jungle gate` |

## Setup

```bash
uv sync
uv run pytest -q                    # offline, costs nothing
uv run jungle check                 # after editing an agent or workflow
uv run jungle design "<what you want>"   # the designer, in Claude Code, writes an agent, workflow or template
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
uv run --env-file .env python pipeline.py /tmp/demo "add a slugify(text) function that lowercases, trims and joins words with hyphens"
```

The output shows the status (`ready` or `needs_human`), the branch, the worktree under `work/`, and the cost of each role. For any other repo, pass `--src`, `--tests` and `--test-cmd`.

## Swapping models

```bash
uv run --env-file .env python pipeline.py /tmp/demo "..." --model dev_green=claude-sonnet-5-5 --model reviewer=claude-opus-5-5
```

Defaults are in each agent's frontmatter in `agents/`. To use a non-Claude provider for a role, add a function that returns a `RoleResult` and pick it from a prefix in the model name. `pipeline.py` never sees which provider ran a role.

## Roadmap

- ✅ **Phase 0:** agents as files, and the `jungle` CLI with `jungle check`
- **Phase 1:** the designer (`jungle design`), and two TDD workflows inspired by OpenSpec and spec-kit, run end to end
- **Phase 2:** evals for every agent, and the coach
- **Phase 3:** MCP servers, the preflight and the credentials file
- **Phase 4:** the wiki: seed, compile, tidy
- **Phase 5:** Codex and Gemini adapters, then CI

See [ARCHITECTURE.md](ARCHITECTURE.md) §16.
