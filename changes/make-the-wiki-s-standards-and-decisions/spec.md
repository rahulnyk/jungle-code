# Spec <!-- 900 words -->
## Problem <!-- 100 words -->
The runner's wiki paragraph (`pipeline.py`, `prompt`) says where the wiki is, to read the pages that bear on the change, to cite them, and that the code wins on disagreement. It never says standards and decisions must be followed. A pack has to repeat that in its own prompts and rubrics, and a step that doesn't (planner, developer, verifier) can break a decision unflagged. The core `reviewer` and `critic` prompts don't mention conformance either. The wiki's decisions, such as [agents never stop to ask](decisions/agents-never-stop-to-ask.md), only bind if agents are told so.

## Goals and non-goals <!-- 120 words -->
Goals: every agent step is told the wiki's standards and decisions are binding, naming only the page types the wiki has. The `reviewer` and `critic` check conformance. The reference says so. An agent can opt out of enforcement, as the `librarian` does.

Non-goals: no new config field, step type or check (the one new agent field, `binding`, is the exception); no change to how conflicts are detected beyond the agents' judgement; no code check of agents' output; no change to the `standards` or `knowledge` workflows.

Anti-goal: telling a wiki with no standards to follow standards. A second anti-goal is letting the code override a standard or decision.

## Requirements <!-- 300 words -->
- AC-1: With `standards/` and `decisions/` folders, the wiki paragraph says "standards and decisions" are binding.
- AC-2: With `decisions/` only, it says decisions are binding and never says "standards".
- AC-3: With `standards/` only, it says standards are binding and never says "decisions".
- AC-4: With page folders but neither, the paragraph is today's.
- AC-5: With no page folders, there is no wiki paragraph.
- AC-6: The binding sentence says that where the work can't follow one, the agent doesn't work around it but raises a blocker or major finding, or a question, citing the page by its path.
- AC-7: The paragraph keeps "the code wins" for how the system works today, and says a conflict with one is a finding, not overridden by the code.
- AC-8: `agents/reviewer.md` contains "a standard or decision in the wiki, where it has one" and says a change conflicting with one is a major finding citing the page by its path.
- AC-9: `agents/critic.md` contains the same phrase, judges conformance, and reports non-conformance as a major finding citing the page by its path.
- AC-10: `agents/critic.md` keeps "where they disagree, the code wins" for what a document says about today's system.
- AC-11: `skills/jungle-design/reference.md`, "What every step is told", says the same, including that a pack's prompts needn't repeat it.
- AC-12: `uv run jungle check` and `uv run pytest -q` pass.
- AC-13: An agent file may set `binding: false`; `jungle check` rejects a non-boolean value, and the reference's agent-fields table lists it, default true.
- AC-14: With `binding: false`, the paragraph names the same types but never says "binding", and says to flag a departure as a question citing the page.
- AC-15: Without `binding`, an agent gets the AC-1 to AC-3 text.
- AC-16: `agents/librarian.md` sets `binding: false` with a YAML comment saying why; no other core agent sets it.

## Design <!-- 250 words -->
Approaches: (a) one sentence in the runner's wiki paragraph, plus the core prompts and the reference; (b) core prompts only, which leaves pack agents out; (c) a config-wide switch, too coarse. Picked (a), plus a per-agent `binding` field for the librarian: the runner already builds this paragraph for every agent, and the page types come from the same folder check. The core prompts are fixed text, so they say "a standard or decision in the wiki, where it has one" and leave the types to the runner's paragraph.

Touches: `pipeline.py` (the paragraph), `roles.py` (`Role.binding`, default true), `agents/librarian.md`, `agents/reviewer.md`, `agents/critic.md`, `skills/jungle-design/reference.md`, and per AGENTS.md ARCHITECTURE.md (line 322 says other agents "only read" standards; line 96 says the code wins) and README if it states it.

In `prompt`, build the type list from which of `standards/` and `decisions/` exist in the wiki root, joined with "and". If the list is empty, add nothing. With `binding: false`, the sentence calls them guidance: flag a departure as a question citing the page, and carry on. One new agent field, which passes §4's test: the runner builds the paragraph, it's a plain boolean, and no `run` step can do it. Errors: a non-boolean `binding` fails `jungle check` (AC-13); nothing else new fails. Agents raise findings or questions through the existing step output, and still never stop to ask.

Tests: one small offline test with the fake adapter checks the prompt (AC-1 to AC-7, AC-14, AC-15); substring tests check the prompt files.

## Areas of concern <!-- 120 words -->
- [Agents never stop to ask](decisions/agents-never-stop-to-ask.md): "a question" must mean an *Open question*, never a stop. The wording must not suggest stopping.
- The librarians in `standards` and `knowledge` edit the pages they'd be bound by. Settled by developer: `binding: false` for the `librarian` (AC-16); the critic's rubrics still check its pages.
- The intent says "every agent step"; the opt-out and its field go beyond it, and AGENTS.md says to add fields sparingly. The developer asked for it; owner: developer.
- ARCHITECTURE.md line 322 becomes stale; the builder updates it, and the README, in the same PR.

## Open questions
None.
