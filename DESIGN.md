# Jungle Code — Design

_Status: draft · 2026-11-24 · Partly superseded by [ARCHITECTURE.md](ARCHITECTURE.md) (2026-11-26). Its approvals, the developer-run close, "Pipeline changes" and "Order of work" no longer apply. The PRD drafting, escapes and wiki sections still hold._

Where the pack is heading: from an intent to merged code and an updated wiki. v0.1 runs the build step. This is the rest of the path. Bagheera specifies the same flow for people working in Claude Desktop and Claude Code; here the pack runs it.

## The flow

| Step | Artifact | Written by | Approved by |
|---|---|---|---|
| Intent | `intent.md` | the originator: a PM, or a developer for a bug | — |
| Triage | labels: feature or bug, team | **Chil** | — |
| PRD | `prd.md` | **Raksha** (`prd_writer`), from the intent, the wiki and the code | the originator, who makes sure it's clear |
| Plan, design included | `plan.md`, plus `dependencies.md` when the dependency graph changes | **Bagheera** (`planner`) | the developer; a senior engineer too for `dependencies.md`, with **Hathi** (`architect`) checking it first |
| Build | tests, code | **Mowgli** (`dev_red`, `dev_green`), checked by **Rikki** (`reviewer`) and **Kaa** (`security`) | the code owner |
| Close | the team's wiki batch | **Baloo** (`librarian`) | a senior engineer, apart from code review |

**Akela** runs the steps and checks every gate in code.

- **Intent to PRD is where the SDLC is won or lost.** Raksha checks every claim about today's behaviour against the wiki and the code. The wiki says where to look; the code says what's true. A conflict becomes a question to one named person, at most 5 open at a time.
- **Unknowns are kept as a ledger.** The PRD has *Answered* questions (with who answered) and *Open* ones. The plan has *Assumptions*, each with what would show it wrong.
- **Approvals happen in GitHub.** A feature is one PR in the product repo, at `changes/<id>/`. The originator marks it ready; CODEOWNERS sends `plan.md` to engineering and `dependencies.md` to senior engineers. Merge means approved. In Temporal mode, the merge webhook becomes a workflow signal.

## Pipeline changes

1. **The input is a piece of work.** `pipeline.py <repo> --plan <product>/changes/<id>/plan.md --work W1`. The criteria `AC-n` come from the plan. A plain task string still works.
2. **Red gate:** each of the piece's criteria has at least one test named with its ID (`test_ac_3_…`), and every one of them fails.
3. **Questions stop the run.** `dev_red`, `dev_green` and `reviewer` return `questions: [...]` beside their result, so the dev roles get a schema. Any question means the plan left something unanswered: the run stops as `needs_spec`, and the question is recorded as an escape.
4. **Close:** after a feature's last piece merges, Baloo writes its knowledge to the team's wiki batch.

## Escapes become evals

An **escape** is a question raised after the plan is approved that the PRD or plan should have answered. Whoever raises it says where the answer was: the code, the wiki, or nowhere. A changed mind isn't an escape.

- **Code or wiki:** the drafting missed it, so the escape becomes an eval case under `evals/drafting/`:

  ```yaml
  name: partial-refunds-currency
  change: seeonee/product#412
  from: {product: a1b2c3, payments-service: d4e5f6, wiki: 789abc}   # as when the plan merged
  question: Do partial refunds settle in the original currency?
  found_in: code
  check: Does the PRD or plan raise or answer the question?
  ```

  The cases run Raksha and Bagheera for real, and a model answers the check yes or no. They run on every change to `roles/prd_writer.md` or `roles/planner.md`, and a change may not lower the pass rate. `test_pipeline.py` stays offline with fake roles.
- **Nowhere:** the wiki has a gap, so Baloo picks the escape up at close.

## The wiki: the Law of the Jungle

- **Format:** one repo of OKF v0.2 pages, strongly typed: `service`, `feature`, `decision`, `standard`, `lesson`, `concept`.
  - A header is OKF's `type`, `title` and `description`, plus the type's own fields (a service has `repo`, `owner_team` and `depends_on`).
  - No author, approval or source fields; git has those.
  - One check script validates headers, sections and word caps.
- **What qualifies:** it must pass all five tests.
  - A future PRD or plan would need it.
  - It makes sense to a reader who never saw the change.
  - The code can't tell you: the why, invariants, boundaries and rejected options.
  - It's still true after merge.
  - It would change a future requirement, design or estimate.
- **Where it comes from:** the PRD's answered questions, the plan's decisions and design, the merged changes, and escapes found nowhere. The intent, PRD and plan stay in the product repo, and the feature page links to them.
- **Batches:** each team has one open wiki PR.
  - Baloo adds each closed feature to it, and folds two features that change one page into one edit.
  - The PR description says what Baloo left out.
  - A senior engineer merges the batch on their own cadence.
  - Raksha also reads plans merged since the last batch, so knowledge waiting in a batch isn't lost.
- **Standards:** Hathi checks plans and diffs against the standards. The council owns `standards/`, and Baloo never writes there.

## Order of work

1. `needs_spec` and the questions field on the existing roles, plus the red gate on criterion IDs
2. `prd_writer` and `planner` roles, reading a local wiki clone and the code
3. Approvals as GitHub merges, signalled to the Temporal workflow
4. `librarian`, closing into the team's wiki batch
5. Drafting evals from escapes
6. `architect` and `security` roles
