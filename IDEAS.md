# Jungle Code — Ideas

_Requests for the `designer`, not commitments. Each one is built from the formats in [ARCHITECTURE.md](ARCHITECTURE.md) when a team needs it, lands as a PR to a pack, and earns its place through evals. If one seems to need a new field or command, it must pass the test in ARCHITECTURE.md §4 first._

## Spec workflows: from intent to plan

**Intent to requirements is where the SDLC is won or lost.** A writer turns the intent into requirements, checking every claim about today's behaviour against the wiki and the code. The wiki says where to look; the code says what's true.
- **Unknowns are kept as a ledger.** The requirements have *Answered* questions (with who answered) and *Open* ones. The plan has *Assumptions*, each with what would show it wrong.
- **The plan includes the design.** There's no separate design document. It names the files that change, and flags dependency-graph changes for CODEOWNERS on the PR.
- **Pieces of work** are headings that start with an ID (`### W2: partial refunds`), with acceptance criteria numbered `AC-n`, so one red check serves every flavour.

A likely shape: `spec_writer` (template per flavour) → `critic` with a spec rubric, `back_to` the writer → human step → `planner` → human step → `workflow: tdd` with `for_each: plan.md` → `workflow: knowledge`.

Two flavours to borrow from, if a team wants them (both MIT; keep their notices and upstream commit with the templates):

| | OpenSpec-style: lean, delta-first | spec-kit-style: thorough |
|---|---|---|
| Requirements | `proposal.md` (why, what, impact), then `specs.md`: ADDED / MODIFIED / REMOVED requirements with GIVEN/WHEN/THEN scenarios | `spec.md`: user stories and acceptance scenarios, unclear points as open questions |
| Plan | `plan.md`: design and pieces of work | `plan.md` (design, data model, contracts, a check against `AGENTS.md`), then `tasks.md` |
| Extra critique | — | the critic checks the three files against each other, and that every `AC-n` has a task |

Start with one. Build the second only if a real repo shows the first doesn't fit.

## Escapes

An **escape** is a question raised after the plan is approved that the spec or plan should have answered. Whoever raises it says where the answer was: the code, the wiki, or nowhere. A changed mind isn't an escape. Code or wiki means the drafting missed it, and the coach turns it into an eval case for the writer. Nowhere means the wiki has a gap, and the change's `knowledge.md` picks it up.

## Other agents and workflows

- **Triage** (Chil): picks a workflow for an intent from the pack's workflows, on the `fast` tier. Until then, `--workflow` or a per-repo default.
- **Security** (Kaa): first as `run` steps in a shared `verify` workflow (a dependency audit for hallucinated or vulnerable packages, a static scan such as semgrep), then an LLM agent only if the scans miss what matters.
- **Architect** (Hathi): the `critic` with a standards rubric, on plans that change the dependency graph.
- **Planner** (Bagheera) and **spec writer** (Raksha): see above.
- **Interactive intent capture:** a grilling session that writes `intent.md` (problem, outcome, affected users and systems, constraints, open questions), opened like `jungle design`.
- **Risk as questions:** the reviewer or critic reports a risky change (auth, payments, migrations, the dependency graph) as a question, and a human step with nothing open passes straight through. Low-risk changes then reach a person only at the PR.
- **Docs in the same PR:** when an org standard asks for README changes with an interface change, `tdd`'s green (held to `src/`) can't make them, and the reviewer sends it back every round for nothing (about $0.60 a change in Phase 2's run). A pack's `tdd` could let green touch `README.md`, or end with a small docs step.
- **Replanning on repeated failure:** a piece that keeps failing goes back to the planner with its failure report before it stops for the developer.

## Skills worth vendoring

From mattpocock/skills, if evals keep them: `grill-with-docs` (intent capture), `to-spec`, `codebase-design` and `to-tickets` (plans), `tdd`, `diagnosing-bugs` (bug-fix red), `code-review`, `retro` (the coach).

## Later

- A Gemini CLI adapter after Codex, then CI running the scheduled workflows.
- Dashboards: all three harnesses export OpenTelemetry, so they can feed Langfuse. The ledger stays the record.
- An OS keychain, if environment variables stop being enough for token-based MCP servers.
- `jungle sync` refreshing a pack cloned from a git URL too, if pulling it by hand turns out to be a chore.
