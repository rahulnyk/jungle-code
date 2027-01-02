# How it works

## A run

`jungle run "<task>"` starts a change named after the task and runs a workflow on it: the one `--workflow` names, or the one you pick when it asks. Agents only edit files and write their step output. The runner does the rest: it makes the worktree (under `~/.jungle/worktrees/`) and branch, commits and pushes each step, opens the PR as a draft at the first push, and marks it ready at the end.

A change's intent and documents are in `changes/<id>/` on its branch while it runs. The last commit removes the folder, so it doesn't reach your main branch, and the PR links to it as it was. A change that's only documents, such as a spec, keeps them.

A run that stops (a check that keeps failing, the budget, or a human step) continues with `jungle run <id>`, on this laptop or another. A run also stops if origin rejects its branch, because someone else may be running the same change: merge what they pushed, then run again.

## What a worktree needs

A run works in its own worktree, which has only committed files: no `.env`, `node_modules` or `.venv`. If your tests need any, set `setup_cmd` in `.jungle/config.yaml`; `jungle init` writes and tries it. It runs at every start and resume, before any agent, and the run stops if it fails.

- **Use test-only credentials.** Agents can read whatever it puts in the worktree or finds in the environment.
- **On a server,** there's no `.env` to link. Supply the variables through the environment, such as with your vault's CLI.
- **Changes that run at the same time** and would share a database or a port need their own. The setup script can name them after `$JUNGLE_CHANGE`.
- **An activated virtualenv isn't used.** It belongs to your main checkout, and could test that code instead.

## Checks

Checks are run by code, never by trusting the agent, and never prompt. Which ones is up to the org's workflow. In one that writes tests first, for example:

- **The tests step** may change only files under `tests/`, and the test run must then fail (`jungle gate --only tests --expect fail`).
- **The code step** may change anything but the tests, and the whole suite must pass (`jungle gate --except tests --expect pass`). What `.gitignore` names is out of reach anyway.
- **Review** reports findings, including tests that prove nothing and acceptance criteria that no test covers. Anything rated `major` or `blocker` goes back to the step that can fix it, for at most 3 runs of that step.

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
jungle run "..." --model coder=claude-sonnet-5-6 --model reviewer=deep   # one agent each
jungle run "..." --model deep                                            # every agent, for this run
```

To choose for every run, set `model` in the org's or the repo's config to a tier or a model ID. Its default, `auto`, leaves each agent the model its step or its own file names, and `--model auto` goes back to that for one run. A flag isn't remembered when you resume: give it again.

An agent's `model` is a tier (`fast`, `balanced`, `deep`) or an exact model ID. `tiers` in `jungle.yaml` maps tiers to models per harness. Each failed round of a step moves up one tier. Only the adapter (`roles.py`) knows the harness; another harness is another adapter.

See [ARCHITECTURE.md](../ARCHITECTURE.md) §4, §7–§9 for the design.
