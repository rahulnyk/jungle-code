# Spec
## Problem
When a run stops, the terminal prints one long sentence holding everything the developer must do (`pipeline.py` `waiting`, `stop`); the PR comment (`ask`) repeats it differently. Readers get confused and can't see the next step. Adoption suffers. Typing `jungle` alone is an argparse error (`jungle.py` `main`), so newcomers must already know the commands.
## Goals and non-goals
Goals: the next steps are obvious at a glance, in the terminal and on the PR; `jungle` alone opens a menu. Success is a first-time user saying it's clearer (answers.md Q1, Q2).

Non-goals: new commands, step types or fields; rewording `check`, `gate`, `cost` or `design` output; start-up errors; next steps on the PR's final description (the run is over).

Anti-goal: a menu that duplicates `jungle run`'s logic, so the two differ.
## Requirements
- AC-1: At a waiting human step, the terminal output ends with `Next steps:` followed by exactly three bullets, below `still open:`.
- AC-2: Those bullets are: answer the open questions in `changes/<id>/` (worktree or PR branch); `jungle run <id>` (approves, run carries on); `jungle run <id> --chat` (go through them with the writer).
- AC-3: The stop reason is `<path> is waiting for the developer`, with no command in it.
- AC-4: At any other stop, `Next steps:` has two bullets: fix it in the worktree, or change the budget or workflow; `jungle run <id>`. The reason has no tail.
- AC-5: A finished run prints no `Next steps:`.
- AC-6: The PR comment ends with the AC-2 bullets in Markdown.
- AC-7: `jungle` with no arguments and a terminal opens a menu: run a workflow, resume a run, costs, design, more. Each shows its help text.
- AC-8: `more` lists `check`, `discard`, `init`, `sync`, each with its help.
- AC-9: Run a workflow lists the pack's workflows (no question if only one), asks for the task, and runs it as `jungle run` does. An empty task returns to the menu.
- AC-10: Resume lists local changes that stopped or wait for a human, newest first, with status; finished and discarded ones are left out.
- AC-11: Resume always offers `enter a run's id`, which runs that id as `jungle run <id>` does, fetching it from GitHub.
- AC-12: Choosing a waiting run offers `I've answered in the documents` (`jungle run <id>`) or `go through it with the writer` (`--chat`).
- AC-13: Without a terminal, `jungle` prints usage, exit 2, as today.
- AC-14: Ctrl-C or Esc exits 130, no traceback.
- AC-15: Run or resume without setup prints `jungle run`'s fix lines, exit 1.
## Design
Approaches:
1. Reword each message in place. Smallest, but the terminal and PR copies drift again.
2. One function in `pipeline.py` returns the next steps as (what to do, command) pairs for a stop kind; `result()` carries them as `next`, `jungle.py` prints them last, and `ask` renders them as Markdown. One source, small.
3. A message-template system. More than needed.

Pick 2. `waiting` returns only the short reason; `stop` drops its tail; `jungle.py` `run` prints `Next steps:` after `still open:` when status isn't `done`.

The wizard is a branch at the top of `main`, taken when `argv` is empty and stdin and stdout are terminals. It builds `argparse.Namespace`-shaped arguments and calls the existing `run`, `cost`, `design` and the others, so no command or field is added. Menu descriptions come from the subparsers' help strings. Resume reads the records `pipeline.cost` reads (worktrees and `refs/jungle/runs/*`). All choices pass through one function, `choose`, that tests replace; it wraps one small arrow-key library, the third dependency. Errors: existing messages and exit codes are reused; Ctrl-C or Esc inside `choose` ends quietly. A run id typed at resume goes through `resolve`, which already fetches the branch and record from origin, so another developer's run resumes here.
## Areas of concern
- A third dependency conflicts with the lean dependency list; AGENTS.md says to vendor what we borrow, with notice. See Q2.
- Tests that quote the old reason text (`tests/test_pipeline.py`) need updating. The arrow-key screen itself is untested.
- Output parsers matching the old long reason would break; none found in the repo.
- Wiki: [substrate only](decisions/jungle-code-is-a-substrate.md) says to justify new mechanisms; the wizard is justified by the owner's request, and adds no command.
## Open questions
- Q1: Which commands are "basic"? Proposed: run, resume, costs, design; `gate` stays out of the menu, as it needs flags.
- Q2: Which library? Proposed: `simple-term-menu` (small, no dependencies), with typed numbers as no fallback.
- Q3: Do start-up errors get bullets too? Proposed: no, as the interview recommended.
