# Jungle Code

An autonomous TDD coding pipeline built on the Claude Agent SDK. Each role is played by a character from Kipling's *The Jungle Book*.

## The pack

| Character | Role | Status |
|---|---|---|
| **Akela**, the pack leader | Supervisor: the pipeline that runs the gates and loop (`pipeline.py`) | ✅ v0.1 |
| **Mowgli**, the man-cub | Developer: `dev_red` writes failing tests, `dev_green` makes them pass | ✅ v0.1 |
| **Rikki-Tikki-Tavi**, the mongoose | Reviewer: hunts bugs (`reviewer`) | ✅ v0.1 |
| **Raksha**, Mother Wolf | Product manager: speaks for the user (spec and UX acceptance) | planned |
| **Bagheera**, the panther | Team lead: plans the work | planned |
| **Hathi**, the elephant | Architect: keeps the Law of the Jungle (org standards and archetypes) | planned |
| **Kaa**, the python | Security: probes every hole | planned |
| **Baloo**, the bear | Librarian: teaches the Law and maintains the wiki | planned |
| **Chil**, the kite | Triage: scouts incoming work | planned |

The wiki is *The Law of the Jungle*. In code, roles keep their functional names (`dev_red`, `reviewer`, …) so they're obvious at 3am.

**v0.1:** `dev_red` (writes failing tests) → `dev_green` (makes them pass) → `reviewer`. If the reviewer finds a blocker, the change goes back to `dev_green`, for at most 3 rounds. Every gate is checked by code, not by trusting the agent:

- **Red** may change only files under `tests/`, and the new tests must fail.
- **Green** may change only files under `src/`, and the whole suite must pass.
- **Review** returns structured findings. Anything rated `major` or `blocker` sends the change back.

Agents only edit files. The harness makes the git worktree, branch and commits.

## Files

| File | What it is |
|---|---|
| `roles.py` | Role table (model, effort, tools, budget) and `run_role()`, the only code that calls a model |
| `pipeline.py` | The gates and loop, plus the command-line entry point |
| `roles/*.md` | One prompt file per role |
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

## Swapping models

```bash
uv run python pipeline.py /tmp/demo "..." --model dev_green=claude-sonnet-5-5 --model reviewer=claude-opus-5-5
```

Defaults are in `ROLES` in `roles.py`. To use a non-Claude provider for a role, add a function that returns a `RoleResult` and pick it from a prefix in the model name. `pipeline.py` never sees which provider ran a role.

## Roadmap

1. PM spec, then a Lead/Architect plan with a human approval in Slack
2. Temporal workflow (durable waits, retries) and a Slack Bolt app
3. Security role (writes failing exploit tests)
4. `org-wiki` repo with standards, archetype skills, a generated service catalog, and a Librarian role
5. Langfuse cost and trace dashboard
