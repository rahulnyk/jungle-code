# Questions <!-- 2200 words -->
## Why <!-- 150 words -->
Interviewer's guess, until the asker answers (marked as a guess):
- Who: a developer running `jungle run`, when a run stops and waits for them. Also whoever reads the PR comment. (guess; the intent names both)
- Today: the next step is buried in a long sentence, so the developer has to hunt for what to do. (intent.md: "the next steps are burried in the text")
- Different afterwards: next steps are a few short bullets that can be seen at a glance, in the terminal and on the PR. (intent.md)
- How we'll know: not stated yet. (see Q2)
- Why now: not stated yet. (see Q2)
- A second ask: typing just `jungle` opens a menu to pick what to do, so people don't need to know the commands first. (intent.md)

## What we found <!-- 400 words -->
- When a run stops at a human step with no terminal chat, the one-sentence "waiting" message holds the whole instruction: where to answer, the plain `jungle run <id>` (which approves the step), and the `--chat` alternative. (`pipeline.py`, `waiting`)
- The same instruction is written a second time, in longer words, as the PR comment for that step. It has the open questions first, then a closing paragraph with the steps. (`pipeline.py`, `ask`)
- The final terminal output is: `<status>: <reason>`, `worktree:`, `spent:`, `PR:` if there is one, then `still open:` with bullets. Everything in it is printed by one place. (`jungle.py`, `run`)
- Other stops add a different tail: "Fix it in <worktree>, or change the budget or workflow, then run `jungle run <id>`", unless the reason already contains a `jungle run`. (`pipeline.py`, `stop`)
- Other next-step lines are scattered one-liners: a session that ended with an error ("run again to reopen it"), a diverged branch, a dirty worktree, a missing setup ("Fix these, then run again"), a workflow that fails its check ("Fix these with `jungle check` first"), `--chat` without a terminal, and an unknown change ID. (`pipeline.py`, `jungle.py`)
- The live timeline goes to stderr, with colour that follows `NO_COLOR` and a terminal check. The final summary goes to stdout and has no colour. (`pipeline.py`, `progress`, `paint`)
- The PR description (at the end of the run) lists "Still open" and the cost, with no next steps. (`pipeline.py`, `pr`)
- Typing `jungle` alone today is an error: a subcommand is required. The commands are `check`, `gate`, `run`, `discard`, `cost`, `design`, `init` and `sync`. (`jungle.py`, `main`)
- The only dependencies are the Claude Agent SDK and PyYAML. The CLI is built on `argparse`. (`pyproject.toml`)
- Output text is tested offline in `tests/`; one existing test checks the stop reason text. (`tests/test_pipeline.py`)
- The wiki sets no standard for message wording. The relevant rules are to borrow the most and build the least, and that humans come in only at key decisions. ([substrate only](decisions/jungle-code-is-a-substrate.md), [agents never stop to ask](decisions/agents-never-stop-to-ask.md))
- Docs must be updated in the same PR as the change: ARCHITECTURE, README and `skills/jungle-design/reference.md`. (`AGENTS.md`)

## Decisions <!-- 600 words -->
None yet.

## Technical calls <!-- 400 words -->
- T-1: The terminal and the PR comment get the same bullets, written once and shaped for each (plain text for the terminal, Markdown for the PR), because two copies of the wording is what let them drift apart.
- T-2: Typing `jungle` with no terminal attached (a script, CI) prints the usual usage and exits with an error as today, because a menu can't be answered there.
- T-3: Colour and bold for the new text follow the existing `NO_COLOR` and terminal checks, because that rule already exists.
- T-4: The wizard hands off to the same code `jungle run`, `jungle cost` and the other commands use, and adds no new step type, field or workflow concept, because that keeps to the "fewest mechanisms" rule.
- T-5: The wizard asks for a task in words when starting a new run, as `jungle run "task"` does, because that is the only input a new run needs.

## Open questions
### Q1: What goes wrong today when someone reads the stop message?
Do they miss what to do, run the wrong command, or take too long to find it? Knowing the real problem tells us what the new text must make obvious (for example, that running again approves the step).

Recommended: They can't tell at a glance which command to run, and that running it approves the step. They find it only after reading the whole paragraph.

### Q2: How will we know the new help text worked, and why does it matter now?
For example: a new user gets through a waiting step without asking anyone, or you can find the next step in a few seconds. A reason now might be that more people are starting to use it.

Recommended: A developer seeing a stop for the first time can say what to do next within a few seconds, without help. We're doing it now because more people are about to try it.

### Q3: Which messages should get the new bullet style?
The stop where a human is needed is the main one, in the terminal and on the PR comment. Other places also tell people what to do next: other stops (a failed check, a budget limit), start-up problems (a missing setup, a diverged branch), and the PR's final description.

Recommended: Yes: do the waiting-for-you stop (terminal and PR comment) and the other stops, which end with a next step. Leave the start-up error messages as they are, for now.

### Q4: Should the next steps come last, below the list of open questions?
Today the order is the stop message, then the worktree, cost and PR, then the open questions. The last lines on a terminal are the ones people see first, so putting "Next steps" at the very bottom puts them where the eye lands.

Recommended: Yes: show the status first and the open questions after it, with the "Next steps" as the last block, as short bullets.

### Q5: Is the wizard part of this change, or a separate one?
The help text and the menu share a goal (it's clear what to do next), but they're two features. Doing them together means one review; apart, each is smaller.

Recommended: Yes, keep it in this change, as a second slice built after the help text is done.

### Q6: What should the wizard's first menu offer?
Your example is "run a workflow" and "resume a previous run". Others that exist today are looking at costs, discarding a change, designing a new agent or workflow, setting up a repo and checking the files.

Recommended: Yes: start with run a workflow, resume a previous run, and see costs; add discard, design and check later if people ask.

### Q7: Which runs should "resume a previous run" list, and what happens when you choose one?
It could list every change in this repo, or only the ones that can carry on (waiting for you, or stopped). For a run waiting for you, you also have to say whether to answer in the documents or talk it through with the writer.

Recommended: Yes: list only changes that are waiting or stopped, newest first, each with its status. Choosing one runs it. For a waiting one, ask "answer in documents" or "go through it with the writer".

### Q8: Should the wizard be arrow keys with Enter, or a typed number?
Arrow keys feel like the TUI you describe but need a small extra library. Typing a number needs nothing extra and works anywhere.

Recommended: Yes: arrow keys with Enter, using a small existing library, because that's the "TUI" you asked for, and building our own would go against borrowing first.
