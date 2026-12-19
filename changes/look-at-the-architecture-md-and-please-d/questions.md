# Questions

## Why
The pack's owners and architects change agents by feel and can't tell better from worse (D-1). Afterwards they can see a pass rate before and after any agent change. Done is one merged coach PR whose table shows a gain, and Phase 4 needs the suites (D-2). The asker's goal for the coach: "reduce the cost per run ($ and time) and the number of questions that slip past spec or plan phase" (D-3, `answers.md`). Why now is the interviewer's guess: Phase 2.5 is nearly done, and a second harness must pass the same suites (ARCHITECTURE.md §16).

## What we found
- Phase 3 is `jungle eval`, 5–10 cases for each core agent (designer, critic, reviewer, librarian, coach), the coach and the `improve` workflow. Done when one coach PR has merged with an eval table showing the gain (ARCHITECTURE.md §16).
- Neither is built: the CLI has no `eval` command, and the README says the coach isn't (`jungle.py`, `README.md`).
- A case is `evals/<agent>/<case>.yaml`, with inputs in `evals/<agent>/cases/<case>/`. It names the agent, the repo at a commit, the inputs, and checks: a `run:` command that must exit 0, or an `ask:` question the `critic` answers (`evals/planner/notes-edit-gap.yaml`, ARCHITECTURE.md §12).
- The org repo has suites for five pack agents and none for the core agents (`evals/`).
- Cases run in a real repo at a pinned commit, so `jungle eval` needs a throwaway checkout of it (`evals/planner/notes-edit-gap.yaml`).
- Each attempt in the run record holds its round, status, findings, check result, cost in dollars and seconds; human steps hold the developer's changed files; each stop holds its kind and reason (`pipeline.py`, `Record`).
- Escapes, questions the spec or plan should have settled, are recorded nowhere; they're an idea only (ARCHITECTURE.md §11, `IDEAS.md`).
- Records live on side refs, fetched only by `jungle run`, `jungle cost` and the coach ([run records ride in a side ref](decisions/run-records-ride-in-a-side-ref.md)).
- The coach reads 30 days of records across `repos:` and proposes six kinds of change, each with a bar; a person merges. Its check is `jungle eval --against <base>` (ARCHITECTURE.md §11).
- Only an architect's `standards` run writes standards, through intents architects write, and no other workflow may write or propose one ([jungle-code](services/jungle-code.md), `workflows/standards/workflow.yaml`, `AGENTS.md`).
- The weekly `knowledge` run is started by hand, with no scheduler ([knowledge is gathered weekly](decisions/knowledge-is-gathered-weekly.md)).
- A change's run stops at `budget_usd: {change: 40}` (`jungle.yaml`). `pipeline.py` is 1153 lines, past the 500-line signal (`AGENTS.md`).

## Decisions
- D-1 (Q1): The pack's owners and architects have the problem: they change agents by feel and can't tell better from worse. Accepted as recommended.
- D-2 (Q2): They can see a pass rate before and after any agent change; done is one merged coach PR whose table shows a gain; Phase 4 needs the suites. Accepted as recommended.
- D-3 (Q3): "Lets shoot for Prompts, Skills, Standards and Guardrails. The goal of the coach should be to reduce the cost per run ($ and time) and the number of questions that slip past spec or plan phase."
- D-4 (Q4): First eval cases come from both this repo's past changes and the two practice repos in the example org, with the core agents' cases from this repo's past changes. Accepted as recommended.
- D-5 (Q5): "I dont think we should stop the eval at half done, because that may lead to false positive. We should rather 1. Keep the evals from blowing away, 2. Warn the user of the approximate cost that the eval may incur."
- D-6 (Q6): No change to the rule: the coach leaves standards out, and reports a pattern it sees as a finding for architects to act on. Accepted as recommended.
- D-7 (Q7): "Lets drop the guardrails part. I think we will cover most of it in the standards, and prompts any way."
- D-8 (Q8): "Count questions in the later steps that the developer explicitely says belong to a previous step, Please at every step, we should ourself assess if the questions should have been asked at an earlier stage."

## Technical calls
- T-1: Two stacked PRs, `jungle eval` first, then the coach and `improve`, because the coach calls it.
- T-2: `jungle eval` goes in its own module, reusing the runner's step code, because `pipeline.py` is past the signal.
- T-3: Core agents' suites live in jungle-code's `evals/`, pack agents' in the org pack; existing org suites run as they are.
- T-4: An architect starts the coach weekly, as `knowledge` is; no scheduler.
- T-5: The PR's eval table is the printed output of `jungle eval --against`; the coach fetches each `repos:` clone's side refs.
- T-6: Each case runs 3 times, because agents vary. Pass rate is passed over all attempts. A proposal passes if no agent's rate falls below its baseline's.
- T-7: Given D-3, a gain is the same or higher pass rate with lower cost and time per run, from the records' dollars and seconds.
- T-8: Per D-5, a started eval finishes all its cases. Before starting, it prints an approximate cost: cases × 3 × the agent's usual attempt cost, else its `budget_usd`. It refuses to start, never stops midway, above a config ceiling (default $10; a flag overrides).
- T-9: Boundaries, each a plain message and non-zero exit:
  - An agent with no cases, or a missing baseline ref, is an error.
  - A case whose pinned commit can't be fetched is an error, left out of the rate.
  - An `ask:` the `critic` can't answer fails.
  - A coach run with no records, or a pattern in fewer than two runs, opens no PR.
  - With only the bundled example pack, the coach refuses to write.
- T-10: Non-goals: product-change evals, automatic runs. Seed 5 cases each for designer, critic, reviewer, librarian; the coach's follow its first runs.
- T-11: Per D-6 and D-7, the first coach proposes prompts and skills only; a standards-fit pattern is a report finding. Other kinds wait, departing from §11, for review.
- T-12: Per D-8, the runner adds one line to the output instructions it gives every agent step, core or pack, so no pack agent needs editing. For each question the agent raises, it adds `{"question": <its first line>, "stage": "spec" | "plan" | "none"}` to a `slipped` list in the output's `data`. The coach reads `data.slipped` from the records' attempt outputs; the developer's word wins.

## Open questions
None.
