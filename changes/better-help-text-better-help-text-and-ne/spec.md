# Spec
## Problem
When a run stops, the terminal prints one long sentence holding everything the developer must do (`pipeline.py` `waiting`, `stop`); the PR comment (`ask`) repeats it differently. Readers get confused and can't see the next step. Adoption suffers. Typing `jungle` alone is an argparse error (`jungle.py` `main`), so newcomers must already know the commands.
## Goals and non-goals
Goals: the next steps are obvious at a glance, in the terminal and on the PR; `jungle` alone opens a menu. Success is a first-time user saying it's clearer (answers.md Q1, Q2).

Non-goals: new commands, step types or fields; rewording `check`, `gate`, `cost` or `design` output; `gate` in the menu (it needs flags); start-up errors; next steps on the PR's final description (the run is over).

Anti-goal: a menu that duplicates `jungle run`'s logic, so the two differ.
## Requirements
- AC-1: At a waiting human step the output ends with the `Next steps:` block, after `still open:` if printed.
- AC-2: It is `Next steps:` and the three `waiting` lines from Design, each after `- `.
- AC-3: The reason is `<path> is waiting for the developer`, no command.
- AC-4: Any other stop ends with `Next steps:` and the two `stopped` lines; its reason has no tail.
- AC-5: A finished run prints no `Next steps:`.
- AC-6: The PR comment ends with `**Next steps:**` and the `waiting` lines.
- AC-7: `jungle` in a terminal opens a menu: run a workflow, resume a run, costs, design, more; each shows its help. `more` adds `check`, `discard`, `init`, `sync`.
- AC-8: `discard` asks for a change id, `design` its request, `init` a URL (empty: set up the org repo); other empty input returns to the menu. `costs`, `check`, `sync` ask nothing (costs: all changes, `--by change`).
- AC-9: Run a workflow lists the pack's workflows (none asked if one), asks the task, runs it.
- AC-10: Resume lists local changes as `waiting` or `stopped`, sorted by the date of the latest commit on `jungle/<id>`, newest first; finished and discarded are omitted.
- AC-11: Resume also offers `enter a run's id` and `back`. With no runs it prints `nothing to resume`, offering only those.
- AC-12: A typed id runs as `jungle run <id>` does, fetching from GitHub; an unknown one prints `resolve`'s error, exit 1.
- AC-13: A waiting run offers `I've answered in the documents` (`jungle run <id>`) or `go through it with the writer` (`--chat`); a stopped one just runs.
- AC-14: Without a terminal, `jungle` prints usage, exit 2.
- AC-15: Esc or Ctrl-C exits 130.
- AC-16: Missing setup prints `jungle run`'s fixes, exit 1.
## Design
Approaches: (1) reword each message in place: smallest, but the terminal and PR copies drift again; (2) one shared function: one source, small; (3) a template system: more than needed. Pick 2.

`pipeline.next_steps(kind: str, change: str) -> list[str]` returns, for `waiting`: `Answer the open questions in changes/<id>/, in the worktree or on the PR's branch`; `Run jungle run <id> to approve and carry on`; `Run jungle run <id> --chat to go through them with the writer`. For `stopped`: `Fix it in the worktree, or change the budget or workflow`; `Run jungle run <id> to carry on`. `Stop` gains `kind` (default `stopped`; `waiting` raises it as `waiting`). `result()["next"]` holds the list, `[]` when done. `jungle.run` prints it last; `ask` renders it for the PR.

The wizard is a branch at the top of `main`, when `argv` is empty and both streams are terminals. It calls the existing `run`, `cost`, `design`, `check`, `discard`, `init`, `sync` code, so nothing is added to the CLI; help text is the subparsers'. `stop()` records `kind` beside `stop` and `reason`. Resume reads the records `pipeline.cost` reads: a last line holding `stop` shows as `waiting` if its `kind` is `waiting`, else `stopped` (no `kind` counts as stopped); any other record is left out; `resolve` fetches an id from origin. Input goes through `choose(prompt: str, options: list[str]) -> str | None` (None means Esc or Ctrl-C) and `text(prompt: str) -> str`, which tests replace; `choose` wraps one arrow-key library. Errors reuse existing messages and codes.
## Areas of concern
- A third dependency conflicts with the lean dependency list; AGENTS.md says to vendor what we borrow, with notice. See Q2.
- Tests that quote the old reason text (`tests/test_pipeline.py`) need updating. The arrow-key screen itself is untested.
- Output parsers matching the old long reason would break; none found in the repo.
- Wiki: [substrate only](decisions/jungle-code-is-a-substrate.md) says to justify new mechanisms; the wizard is justified by the owner's request, and adds no command.
## Open questions
- Q1: Which commands are "basic"? Proposed: run, resume, costs, design; `gate` stays out of the menu, as it needs flags: a departure from the owner's "all the other commands" (Q6).
- Q2: Which library? Proposed: `simple-term-menu` (small, no dependencies), with typed numbers as no fallback.
- Q3: Do start-up errors get bullets too? Proposed: no, as the interview recommended.
