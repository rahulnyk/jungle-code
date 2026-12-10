# Questions <!-- 2200 words -->
## Why <!-- 150 words -->
Interviewer's guess, until the asker answers (marked as a guess):
- Who: a developer running `jungle run` when a run stops for them, and whoever reads the PR comment. (guess; the intent names both)
- Today: the next step is buried in one long sentence, so the developer hunts for what to do. (intent.md: "the next steps are burried in the text")
- Afterwards: next steps are a few short bullets, seen at a glance, in the terminal and on the PR. (intent.md)
- How we'll know, and why now: not stated yet (Q1, Q2).
- A second ask: typing just `jungle` opens a menu to pick what to do, so people needn't know the commands first. (intent.md)

## What we found <!-- 400 words -->
- At a waiting human step, the terminal gets one sentence holding everything: where to answer, plain `jungle run <id>` (which approves the step), and `--chat`. (`pipeline.py`, `waiting`)
- The PR comment for that step says the same again in other words, with the open questions first. (`pipeline.py`, `ask`)
- The final terminal output is `<status>: <reason>`, `worktree:`, `spent:`, `PR:`, then `still open:` bullets, all printed in one place. (`jungle.py`, `run`)
- Other stops get a tail: "Fix it in <worktree>, or change the budget or workflow, then run `jungle run <id>`", unless the reason already holds a `jungle run`. (`pipeline.py`, `stop`)
- Start-up errors are scattered one-liners ending "run again" or "fix these first": missing setup, a failing workflow check, a diverged branch, a dirty worktree, `--chat` without a terminal. (`jungle.py`, `pipeline.py`)
- The PR's final description lists "Still open" and the cost, with no next steps. (`pipeline.py`, `pr`)
- The live timeline goes to stderr, with colour that follows `NO_COLOR` and a terminal check. (`pipeline.py`, `progress`, `paint`)
- Typing `jungle` alone is an error today: `argparse` requires a subcommand. (`jungle.py`, `main`)
- Run records are in the side refs `refs/jungle/runs/*` and in the repo's worktrees; `jungle cost` already reads both. (`pipeline.py`, `cost`)
- The only dependencies are the Claude Agent SDK and PyYAML. (`pyproject.toml`)
- Tests run offline; some already fake `isatty`, and one checks the stop reason text. (`tests/test_jungle.py`, `tests/test_pipeline.py`)
- No standard sets message wording. The rules that bear: build the least, and add no mechanism an existing one covers. ([substrate only](decisions/jungle-code-is-a-substrate.md))
- Docs change in the same PR: ARCHITECTURE, README, `skills/jungle-design/reference.md`. (`AGENTS.md`)

## Decisions <!-- 600 words -->
None yet.

## Technical calls <!-- 400 words -->
- T-1: The terminal and PR comment share one set of bullets, written once and shaped for each (plain text, Markdown), because two copies drifted apart.
- T-2: `jungle` with no subcommand and a terminal opens the wizard; without a terminal it prints usage and exits with an error as today, because a menu can't be answered there.
- T-3: New text keeps the `NO_COLOR` and terminal checks, because the rule exists.
- T-4: The wizard is a branch in `main`, not a command. It calls the code `jungle run`, `cost` and the others already use, so a stop it starts prints the same bullets. Because of that, no new command, step type or field is added.
- T-5: Run a workflow lists the workflows the pack provides, from the same source `jungle run` uses, then asks for the task in words. One workflow is chosen without asking.
- T-6: Nothing to resume prints "nothing to resume" and returns to the menu.
- T-7: Ctrl-C or Esc leaves quietly, with no error or traceback.
- T-8: A choice that needs setup the repo lacks (not a git repo, no config) says what's missing and stops, with the same check `jungle run` makes first.
- T-9: Resume lists changes whose branch still exists (a discarded change's branch is gone, and its `.discarded-` record is left out) and whose record ends at a stop or a waiting human step (a finished run is left out), because it should read the records `jungle cost` reads and keep no second state.
- T-10: Choices pass through one small function that tests replace. The menu library isn't run in tests, so the real arrow-key screen isn't covered by them.
- T-11: Arrow keys come from one small existing library, because a TUI was asked for. The cost is a third dependency; typed numbers need none.
- T-12: ARCHITECTURE, README and the design reference are updated, and the tests that quote the old stop text.
- T-13: Not in this change: new commands, step types or fields, or rewording `check`, `gate`, `cost` or `design` output.

## Open questions
### Q1: What goes wrong today when someone reads the stop message?
Do they miss what to do, run the wrong command, or take too long to find it? The answer tells us what the new text must make obvious, such as that running again approves the step.

Recommended: They can't tell at a glance which command to run, or that running it approves the step, so they read the whole paragraph to find out.

### Q2: How will we know the new help text worked, and why does it matter now?
For example: a first-time user can say what to do next within seconds, without help. A reason now might be that more people are about to try it.

Recommended: A developer seeing a stop for the first time can say what to do next within a few seconds, without help, and we're doing it now because more people are about to try it.

### Q3: Is the wizard part of this change, or a separate one?
The help text and the menu share one goal, but they're two features. Together means one review; apart, each is smaller. If you say separate, skip Q6 and Q7.

Recommended: Yes, keep it in this change, as a second slice built after the help text.

### Q4: Which messages get the bullet style?
Three groups tell people what to do next: the stop that waits for you (terminal and PR comment), other stops (a failed check, a budget limit), and start-up problems (missing setup, a diverged branch). The PR's final description has no next steps today, since the run is over by then.

Recommended: Yes: the waiting stop and the other stops get bullets. Start-up problems stay as they are, and the final description gets no next steps because the run is over.

### Q5: Should "Next steps" be the last block of the terminal output, below the open questions?
Today the stop message comes first and the open questions last. The bottom lines are what the eye lands on.

Recommended: Yes: status first, then worktree, cost and open questions, with "Next steps" last as short bullets.

### Q6: What should the wizard's first menu offer? (Skip if Q3 is no.)
Your example is "run a workflow" and "resume a previous run". Others that exist are costs, discarding a change, designing an agent or workflow, setting up a repo and checking files.

Recommended: Yes: start with run a workflow, resume a previous run and see costs; add the rest if people ask.

### Q7: Which runs does "resume a previous run" list, and what happens on choosing one? (Skip if Q3 is no.)
It could list every change in this repo, or only those that can carry on. For one waiting for you, you also say whether to answer in the documents or go through it with the writer.

Recommended: Yes: only waiting or stopped changes, newest first, each with its status. Choosing one runs it; for a waiting one, ask "answer in documents" or "go through it with the writer".
