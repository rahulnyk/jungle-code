# Questions

## Why
Guess, until the asker answers. The people who own the agents (the pack's owners and architects) change an agent's prompt, tier or skills today and judge it by reading it, with no number to say it got better or worse. The ask is to build Phase 3, evals and the coach, so agents improve from real runs under a measured bar. The design's own bar for done: "one coach PR has merged with an eval table showing the gain" (ARCHITECTURE.md §16). Why now is unknown. Phase 2.5 is nearly done, and Phase 4 (a second harness) needs the eval suites to prove Codex behaves the same.

## What we found
- Phase 3 is `jungle eval`, 5–10 cases per core agent from real work, the `coach` and the `improve` workflow. Done when one coach PR has merged with an eval table showing the gain (ARCHITECTURE.md §16).
- Neither `jungle eval` nor the coach is built: the CLI has no `eval` command, and the README says the coach isn't built (`jungle.py`, `README.md`).
- Phase 2.5's one open item, the clean-laptop run, is set aside by the intent (ARCHITECTURE.md §16).
- A case is a YAML file: the agent, the repo at a commit, input files, and checks that are either a command that must exit 0 or a yes/no question the `critic` answers. The format is designed; `jungle eval` doesn't read it yet (ARCHITECTURE.md §12, `skills/jungle-design/reference.md`).
- The org repo already holds case suites for five pack agents (spec writer, spec interviewer, planner, docs writer, verifier). None exists for the core agents: designer, critic, reviewer, librarian (`evals/` in the org repo).
- Those cases run in a real repo at a pinned commit, such as `jungle-code-org/notes@8e4d874`, so `jungle eval` needs a throwaway checkout of it (`evals/planner/notes-edit-gap.yaml`).
- The run record already holds, per attempt: round, cause, status, the agent's findings, the check result, and the developer's changed files at human steps (with start and end commits), plus each stop with its kind and reason (`pipeline.py`, `Record`, `Runner`).
- Escapes, questions raised after the plan that the spec should have answered, aren't recorded anywhere. They're only an idea (ARCHITECTURE.md §11, `IDEAS.md`).
- Records live on side refs, fetched only by `jungle run`, `jungle cost` and the coach ([run records ride in a side ref](decisions/run-records-ride-in-a-side-ref.md)).
- The coach reads 30 days of records across `repos:`, and proposes six kinds of change, each with a bar: prompts and skills, a repo's rules, eval cases, tier changes, workflows, new agents. A person merges (ARCHITECTURE.md §11).
- The coach's check is `jungle eval --against <base>`, and a proposal that lowers a pass rate goes back to it (ARCHITECTURE.md §11).
- No workflow but an architect's `standards` run may write or propose a standard, so the coach can't ([jungle-code](services/jungle-code.md), `AGENTS.md`).
- The weekly `knowledge` run is started by an architect by hand, with a cron recipe and no scheduler ([knowledge is gathered weekly](decisions/knowledge-is-gathered-weekly.md)).
- `pipeline.py` is 1153 lines, past the 500-line signal, so new code needs a reason to go there (`AGENTS.md`).

## Decisions
None yet.

## Technical calls
- T-1: Build in two stacked PRs, `jungle eval` first and the coach with `improve` second, because the coach's check calls `jungle eval`, and `AGENTS.md` asks for small, stacked slices.
- T-2: `jungle eval` goes in its own module, not `pipeline.py`, because that file is past the 500-line signal. It reuses the runner's step code rather than copying it, as ARCHITECTURE §12 says.
- T-3: Core agents' suites live in jungle-code's own `evals/`, and pack agents' suites stay in the org pack, with lookup layered like agents, because orgs never fork the engine and core agents ship with it.
- T-4: The coach is started by an architect on a weekly rhythm, as `knowledge` is, and no scheduler is built, because §11's "on a schedule" has the same cron recipe as `knowledge` and the design avoids new mechanisms.
- T-5: The eval table in the PR is the printed output of `jungle eval --against`, because that's the one source of the numbers.
- T-6: The coach fetches `refs/jungle/runs/*` from each clone in `repos:`, reusing the existing fetch, because records already travel that way.

## Open questions
### Q1: Who has the problem today, and what happens to them?
Say who is hurt by agents that can't be measured, and what goes wrong when someone edits an agent now.
Recommended: The pack's owners and architects, who change agents by feel and can't tell better from worse; yes?

### Q2: What will be different when this is done, how will we know, and why now?
Say what these people can do afterwards that they can't now, and what proves it worked.
Recommended: They can see a pass rate before and after any agent change, and done is one merged coach PR whose table shows a gain; Phase 4 needs the suites; yes?

### Q3: Which kinds of coach proposal should the first version make?
The design lists six: agent prompts and skills, repo rules, eval cases, tier changes, new workflows, new agents. Each one added makes the coach bigger and harder to check.
Recommended: Only agent prompts and skills, and new eval cases, because evals can measure those; yes?

### Q4: Which real work should the first eval cases come from?
Cases need real inputs. Candidates: this repo's own past changes, or the two practice repos in the example org.
Recommended: Both, with the core agents' cases taken from this repo's past changes; yes?

### Q5: What should the coach learn from first, given escapes aren't recorded yet?
It can learn from what's already recorded: retried steps, the developer's edits at review, and stops. Tracking escapes is extra work nobody has asked for.
Recommended: Only what's already recorded, with escapes left for later; yes?
