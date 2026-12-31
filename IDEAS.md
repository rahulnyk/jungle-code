# Jungle Code — Ideas

_Requests for the `designer`, not commitments. Each one is built from the formats in [ARCHITECTURE.md](ARCHITECTURE.md) when a team needs it, lands as a PR to a pack, and earns its place through evals. If one seems to need a new field or command, it must pass the test in ARCHITECTURE.md §4 first._

## Spec workflows: from intent to plan

**Intent to requirements is where the SDLC is won or lost.** A writer turns the intent into requirements, checking every claim about today's behaviour against the wiki and the code. The wiki says where to look; the code says what's true.
- **Unknowns are kept as a ledger.** The requirements have *Answered* questions (with who answered) and *Open* ones. The plan has *Assumptions*, each with what would show it wrong.
- **The plan includes the design.** There's no separate design document. It names the files that change, and flags dependency-graph changes for CODEOWNERS on the PR.
- **Pieces of work** are headings that start with an ID (`### W2: partial refunds`), with acceptance criteria numbered `AC-n`, so one red check serves every flavour.

A likely shape: `spec_writer` (template per flavour) → `critic` with a spec rubric, `back_to` the writer → human step → `planner` → human step → the org's build workflow, with `for_each: plan.md`.

Two flavours to borrow from, if a team wants them (both MIT; keep their notices and upstream commit with the templates):

| | OpenSpec-style: lean, delta-first | spec-kit-style: thorough |
|---|---|---|
| Requirements | `proposal.md` (why, what, impact), then `specs.md`: ADDED / MODIFIED / REMOVED requirements with GIVEN/WHEN/THEN scenarios | `spec.md`: user stories and acceptance scenarios, unclear points as open questions |
| Plan | `plan.md`: design and pieces of work | `plan.md` (design, data model, contracts, a check against `AGENTS.md`), then `tasks.md` |
| Extra critique | — | the critic checks the three files against each other, and that every `AC-n` has a task |

Start with one. Build the second only if a real repo shows the first doesn't fit.

## Escapes

An **escape** is a question raised after the plan is approved that the spec or plan should have answered. Whoever raises it says where the answer was: the code, the wiki, or nowhere. A changed mind isn't an escape. Code or wiki means the drafting missed it, and the coach turns it into an eval case for the writer. Nowhere means the wiki has a gap, which the week's `knowledge` run fills from the merged PR.

## Other agents and workflows

- **Triage** (Chil): picks a workflow for an intent from the pack's workflows, on the `fast` tier. Until then, `--workflow` or a per-repo default.
- **Security** (Kaa): first as `run` steps in a shared `verify` workflow (a dependency audit for hallucinated or vulnerable packages, a static scan such as semgrep), then an LLM agent only if the scans miss what matters.
- **Architect** (Hathi): the `critic` with a standards rubric, on plans that change the dependency graph.
- **Planner** (Bagheera) and **spec writer** (Raksha): see above.
- **Interactive intent capture:** a grilling session that writes `intent.md` (problem, outcome, affected users and systems, constraints, open questions), opened like `jungle design`.
- **Risk as questions:** the reviewer or critic reports a risky change (auth, payments, migrations, the dependency graph) as a question, and a human step with nothing open passes straight through. Low-risk changes then reach a person only at the PR.
- **Replanning on repeated failure:** a piece that keeps failing goes back to the planner with its failure report before it stops for the developer. The same route would let a verifier's finding that no piece owns add a piece, where today it travels to the developer.

## Skills worth vendoring

From mattpocock/skills, if evals keep them: `grill-with-docs` (intent capture), `to-spec`, `codebase-design` and `to-tickets` (plans), `tdd`, `diagnosing-bugs` (bug-fix red), `code-review`, `retro` (the coach).

## From the first onboarding

Seen on 2026-12-02, setting up an org repo and seeding its standards. Engine changes, each waiting on a decision:

- **Agents that can read the web.** Headless steps run sandboxed, with no network, so a `standards` run seeded from two style-guide URLs wrote its rules from memory, and two draft and critique rounds checked them against nothing. The options are WebFetch for every agent, or for the agents that need it, such as the librarian. It's a prompt-injection surface either way.
- **No writer rerun after a review the writer was in.** At a human step the developer and the resumed writer edit the documents together, and the step's check can pass in the session. The runner still runs the writer again to fold the changes in, then the critic: more cost and time, and the point where that run died. When the session changed files, running only the writer's check may be enough. It changes ARCHITECTURE §4's *Human steps*.
- **`jungle run <id>` from the wrong folder.** It says there's no such change, and suggests starting one. It could look in `~/.jungle/worktrees/*/<id>` and name the checkout to run it from.

## Reading a large wiki

Every agent step is told to read the wiki pages that bear on its change, and the critic checks against them. A page is capped near 1,000 tokens, so a step's cost grows with the pages it opens, not with the wiki.

Two prompt lines don't bound that yet, and should before a large wiki:

- **The critic is told to read "the standards, the decisions"**, unfiltered (`agents/critic.md`, since 0.7.0), which read literally is all of them on every critic step. It should be the standards and decisions that bear on the change. Whether it actually reads them all hasn't been measured: no critic has run since, and run records hold cost, not the files an agent opened.
- **The runner's wiki line** (`pipeline.py`, `prompt`) says to read the pages that bear on the change, but not how to find them. It could say: search titles and `description:` lines for what the change touches, open only the pages that govern a choice, and never read the wiki whole. Every page template already requires a one-sentence description, so the frontmatter is the index.

If `jungle cost --by step` on a real run against a large wiki shows the reads still cost too much:

- **Read once per run.** A first step finds the pages that bear on the change and writes their paths in a document; later steps read that list instead of searching. It's an ordinary agent step with a template, so a pack can build it with no engine change.
- **A search server.** ARCHITECTURE §10's MCP search over the pages, for when searching titles and descriptions with grep stops being enough.

## Later

- A Gemini CLI adapter after Codex, then CI running the scheduled workflows.
- Dashboards: all three harnesses export OpenTelemetry, so they can feed Langfuse. The ledger stays the record.
- An OS keychain, if environment variables stop being enough for token-based MCP servers.
