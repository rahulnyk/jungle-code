# Questions

## Why
Guess, until the asker answers. The people who own the agents (the pack's owners and architects) change an agent's prompt, tier or skills today and judge it by reading it, with no number to say it got better or worse. The ask is to build Phase 3, evals and the coach, so agents improve from real runs under a measured bar. The design's own bar for done: "one coach PR has merged with an eval table showing the gain" (ARCHITECTURE.md §16). Why now is unknown. Phase 2.5 is nearly done, and Phase 4 (a second harness) needs the eval suites to prove Codex behaves the same.

## What we found
- Phase 3 is `jungle eval`, 5–10 cases for each core agent (designer, critic, reviewer, librarian, coach), the coach and the `improve` workflow. Done when one coach PR has merged with an eval table showing the gain (ARCHITECTURE.md §16).
- Neither is built: the CLI has no `eval` command, and the README says the coach isn't (`jungle.py`, `README.md`).
- Phase 2.5's open item, the clean-laptop run, is set aside by the intent (ARCHITECTURE.md §16).
- A case is `evals/<agent>/<case>.yaml`, with its input files in `evals/<agent>/cases/<case>/`. It names the agent, the repo at a commit, the inputs, and checks: a `run:` command that must exit 0, or an `ask:` question the `critic` answers (`evals/planner/notes-edit-gap.yaml`, ARCHITECTURE.md §12).
- The org repo has suites for five pack agents (spec writer, spec interviewer, planner, docs writer, verifier) and none for the core agents (`evals/`).
- Cases run in a real repo at a pinned commit, such as `jungle-code-org/notes@8e4d874`, so `jungle eval` needs a throwaway checkout of it (`evals/planner/notes-edit-gap.yaml`).
- The run record holds, per attempt: round, cause, status, findings, check result; the developer's changed files at human steps; and each stop's kind and reason (`pipeline.py`, `Record`).
- Escapes aren't recorded anywhere; they're only an idea (ARCHITECTURE.md §11, `IDEAS.md`).
- Records live on side refs, fetched only by `jungle run`, `jungle cost` and the coach ([run records ride in a side ref](decisions/run-records-ride-in-a-side-ref.md)).
- The coach reads 30 days of records across `repos:` and proposes six kinds of change, each with a bar. A person merges. Its check is `jungle eval --against <base>`, and a proposal that lowers a pass rate goes back to it (ARCHITECTURE.md §11).
- Evals run on changes to an agent, its skills or its tier, and in the coach's check, never on product changes (ARCHITECTURE.md §12).
- Only an architect's `standards` run may write standards, so the coach can't ([jungle-code](services/jungle-code.md)).
- The weekly `knowledge` run is started by hand, with a cron recipe and no scheduler ([knowledge is gathered weekly](decisions/knowledge-is-gathered-weekly.md)).
- A change's run stops at `budget_usd: {change: 40}`; `jungle cost` reports from records (`jungle.yaml`).
- `pipeline.py` is 1153 lines, past the 500-line signal (`AGENTS.md`).

## Decisions
None yet.

## Technical calls
- T-1: Two stacked PRs, `jungle eval` first, then the coach and `improve`, because the coach's check calls `jungle eval`.
- T-2: `jungle eval` goes in its own module, reusing the runner's step code, because `pipeline.py` is past the signal.
- T-3: Core agents' suites live in jungle-code's `evals/`, pack agents' in the org pack, looked up in layers like agents, because orgs never fork the engine. Existing org suites run as they are, with no migration.
- T-4: The coach is started by an architect weekly, as `knowledge` is, with no scheduler, because that's the precedent.
- T-5: The PR's eval table is the printed output of `jungle eval --against`, because that's the one source of the numbers.
- T-6: The coach fetches `refs/jungle/runs/*` from each clone in `repos:`, reusing the existing fetch.
- T-7: Pass rate is passed attempts over all attempts, with each case run 3 times because agents and the `critic` vary. A proposal passes if no agent's rate is below its baseline's. "A gain" for the done-when is a higher rate for the changed agent with none lower, or the same rate for less money.
- T-8: Per-case cost and time are printed and recorded in the run record, and `jungle cost` counts them.
- T-9: Boundaries, each with a plain message and a non-zero exit:
  - An agent with no cases, or a baseline ref that doesn't exist, is an error, not a pass.
  - A case whose pinned commit can't be fetched is reported as an error and left out of the rate.
  - An `ask:` the `critic` can't answer counts as failed.
  - A coach run with no records, or a pattern in fewer than two runs, stops with nothing proposed and no PR.
  - With only the bundled example pack, the coach refuses to write, and says to set `pack:`.
- T-10: Non-goals: evals on product changes, automatic eval runs, a scheduler, and recording escapes. The coach reads only fields the record already has, and proposes eval cases from developers' edits at human steps.
- T-11: Seed 5 cases each for designer, critic, reviewer and librarian first. The coach's suite follows its first real runs, because its cases need them.

## Open questions
### Q1: Who has the problem today, and what happens to them?
Say who is hurt by agents that can't be measured, and what goes wrong when someone edits an agent now.
Recommended: The pack's owners and architects, who change agents by feel and can't tell better from worse; yes?

### Q2: What will be different when this is done, how will we know, and why now?
Say what these people can do afterwards that they can't now, and what proves it worked.
Recommended: They can see a pass rate before and after any agent change, and done is one merged coach PR whose table shows a gain; Phase 4 needs the suites; yes?

### Q3: Which kinds of coach proposal should the first version make?
The design lists six: agent prompts and skills, repo rules, eval cases, tier changes, new workflows, new agents. Each one added makes the coach bigger and harder to check.
Recommended: Only agent prompts and skills, and new eval cases from developers' edits at review, because evals can measure those; yes?

### Q4: Which real work should the first eval cases come from?
Cases need real inputs. Candidates: this repo's own past changes, or the two practice repos in the example org.
Recommended: Both, with the core agents' cases taken from this repo's past changes; yes?

### Q5: Should an eval run stop at a spending limit?
Every case runs real models and costs money, and a large suite could be started by accident.
Recommended: Yes, stop a run at a limit set in config, $5 by default, and show each case's cost; yes?
