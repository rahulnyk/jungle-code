# How it works

## A run

`jungle run "<task>"` starts a change named after the task and runs a workflow on it (`tdd` from the example pack unless you pass `--workflow`). Agents only edit files and write their step output. The runner does the rest: it makes the worktree (under `~/.jungle/worktrees/`) and branch, commits and pushes each step, opens the PR as a draft at the first push, and marks it ready at the end.

A run that stops (a check that keeps failing, the budget, or a human step) continues with `jungle run <id>`, on this laptop or another.

## Checks

Checks are run by code, never by trusting the agent, and never prompt. In `tdd`:

- **Red** may change only files under `tests/`, and the new tests must fail (`jungle gate --only tests --expect fail`). For a piece of work, each `AC-n` needs a failing test named with it (`jungle_pack/workflows/tdd/tdd_red.py`).
- **Green** may change anything but the tests, and the whole suite must pass (`jungle gate --except tests --expect pass`). What `.gitignore` names is out of reach anyway.
- **Review** reports findings. Anything rated `major` or `blocker` sends the change back to green, for at most 3 runs of green.

After a stop, what you commit is yours; only an agent's changes are held to a step's scope.

## Human steps

Agents never stop to ask: a question goes into the document's *Open questions* with a proposed answer. At a human step, the questions are on the PR as a comment (marked ◐ in the timeline). Answer them in the documents on the branch, then `jungle run <id>`, which approves the step. `jungle run <id> --chat` goes through them with the writer in your terminal instead.

## Run records and cost

The record of a run is never committed to the change. It lives in `.jungle/runs/<id>/` in the worktree and goes to the side ref `refs/jungle/runs/<id>` at each checkpoint. Each attempt's cost, model and result is in it, and the header has the SHAs of jungle-code and the pack.

```bash
jungle cost --by agent      # or change, model, step, workflow
```

`jungle discard <id>` drops a change and frees its ID; its record stays, so `jungle cost` still counts it.

## Models

```bash
jungle run "..." --model dev_green=claude-sonnet-5-5 --model reviewer=deep
```

An agent's `model` is a tier (`fast`, `balanced`, `deep`) or an exact model ID. `tiers` in `jungle.yaml` maps tiers to models per harness. Each failed round of a step moves up one tier. Only the adapter (`roles.py`) knows the harness; another harness is another adapter.

See [ARCHITECTURE.md](../ARCHITECTURE.md) §4, §7–§9 for the design.
