# Jungle Code: rules for working on this repo

Jungle Code is a substrate. Read ARCHITECTURE.md before changing anything; it's the design, and these are the rules behind it.

## What to build
- **Only the substrate.** That means the runner, checks, pipelining, state, harness adapters and cost.
  - It also includes five core agents: designer, critic, reviewer, librarian, coach.
  - It includes the wiki's structure too.
  - Every other agent and workflow is built by the designer, on request, in a pack. Ideas go in IDEAS.md, not in code.
  - jungle-code ships no example workflow for building code. How an org tests and reviews is the designer's to work out with it, from the skill's *Workflows that write code*.
- **Over-engineering** means any of three things:
  - code that's complex or specific to one workflow;
  - deciding things for the user up front and baking them into code or the architecture;
  - a build phase that's complex.

  Each phase is small, and its "done when" is tested on real use, with costs reported.
- **Borrow the most, build the least.** Prefer an existing standard or tool to our own, for example:
  - OKF pages and Agent Skills;
  - the MCP authorization spec and each harness's own login;
  - CODEOWNERS, `gh`, and git refs.

  Vendor what you borrow, with its notice and upstream commit.

## Fewest mechanisms
- Four step types (`agent`, `run`, `workflow`, `human`) and four control fields (`needs`, `check`, `back_to`, `for_each`).
- A new field must pass Archon's three questions (ARCHITECTURE §4).
- Before adding a field, command, step or skill, ask whether an agent's prompt or an existing mechanism already covers it. It usually does.
- The test is the developer's experience: start the run, step in once, done.

## Checks
- Few checks, run by code, never by trusting the agent.
- Checks never prompt.
- Don't police corner cases. Assume good human judgement.
- After a stop, what the developer commits is theirs. Only an agent's changes are held to a step's scope.
- A step's scope is "everything except" a short list (green: everything but tests), not an allow-list. `.gitignore` already hides `.env`, `.venv` and `node_modules`.

## Humans
- Humans come in only for key decisions and risk.
- Agents never stop to ask. A question goes into the document's *Open questions*, with a proposed answer, and the agent carries on.
- The developer answers questions at a human step. The PR is the sign-off.
- There are no approvers per step, and no approval fields or commands.

## Harnesses, models, cost
- Nothing outside the adapter (`roles.py`) may depend on one harness. It's Claude Code today, then Codex and Gemini CLI.
- Agents default to the cheapest tier that does the job (`fast`, `balanced`, `deep`). Each failed round moves a step up one tier.
- Every attempt's cost goes in the run record.

## Artefacts and state
- Change documents are code: terse, filled from a template with word caps, and grounded in the code. When the wiki and the code disagree, the code wins.
- Change documents leave the branch in the run's last commit, and the PR links to the commit before. They stay when they're the whole change, and in the org repo.
- Run records are never committed to the change or to a branch, because they bloat diffs and confuse reviewers.
  - They live in the worktree during a run, and go to `refs/jungle/runs/<id>` at checkpoints.
  - There's no fallback branch for hosts that refuse side refs.
- The pack is named by `pack:` in the repo's config. `$JUNGLE_PACK` overrides it, to try a pack. Run records carry the pack's SHA.

## The wiki
- The wiki is OKF v0.2 typed pages. Today they're in their own repo; from Phase 2.5, they're in the org repo, beside the pack.
- No bookkeeping: no author, approval, source or tracking fields. Git has them.
- Knowledge comes from one `knowledge` workflow.
  - An architect runs it weekly (later, CI), in the wiki repo, over the PRs merged since the last run.
  - Architects merge one PR a week.
  - There's no per-change `knowledge.md`.
  - A run takes in what had merged when it started; don't design for knowledge arriving mid-run.
- **Standards belong to architects.**
  - They seed, add, change and delete standards through the `standards` workflow, with intents they write.
  - CODEOWNERS makes them the reviewers.
  - Standards are never taken from a repo.
  - No other workflow writes or proposes one.
- The coach and the librarian are core. The wiki is the feedback loop's memory.

## Adoption
- Developers install and go: one install, the harness's login, then `jungle run`. Setup belongs to architects and `jungle init`.
- A team onboards its own repo with `jungle init <org repo URL>`.
- Orgs never fork the engine. Everything org-specific lives in the org repo: the pack, its config and the wiki.

## Signals, not limits
- **Runner + Record size.** Notice when they pass about 500 lines, and explain in the PR why the code belongs there rather than in a script, workflow or skill.
- **Docs and code.** Docs may design ahead, but they must say clearly what's built and what isn't, so the designer never relies on something unbuilt.

## How to work here
- **PRs:**
  - Keep them small, and stacked when a feature has slices.
  - Update ARCHITECTURE, README and `skills/jungle-design/reference.md` in the same PR.
  - The description says what changed, what was deliberately left out and when it would be added, anything added that wasn't asked for (flagged as such), and the test results.
- **Merging a stack:**
  - Merge bottom-up with merge commits (`gh pr merge N --merge`, without `--delete-branch`).
  - Retarget the next PR to main.
  - Then delete the merged branch. Deleting a base branch first makes GitHub close the PR stacked on it.
- **Tests:**
  - Offline, with the fake adapter: one small test per behaviour, not a suite.
  - `uv run pytest -q` runs the tests in `tests/` in parallel (pytest-xdist), in under a minute.
  - Run `uv run jungle check` after editing an agent, workflow or template.
- **Names:** in code, agents have functional names (`critic`, `reviewer`). The Jungle Book names are for the docs.
- **Diagrams:** draw Mermaid square or portrait (`flowchart TD`), never as a long left-to-right chain.
