# Spec <!-- 900 words -->
## Problem <!-- 100 words -->
The runner's wiki paragraph (`pipeline.py`, `prompt`) says where the wiki is, to read the pages that bear on the change, to cite them, and that the code wins on disagreement. It never says standards and decisions must be followed. A pack has to repeat that in its own prompts and rubrics, and a step that doesn't (planner, developer, verifier) can break a decision unflagged. The core `reviewer` and `critic` prompts don't mention conformance either. The wiki's decisions, such as [agents never stop to ask](decisions/agents-never-stop-to-ask.md), only bind if agents are told so.

## Goals and non-goals <!-- 120 words -->
Goals: every agent step is told the wiki's standards and decisions are binding, naming only the page types the wiki has. The `reviewer` and `critic` check conformance. The reference says so.

Non-goals: no new config field, step type or check; no change to how conflicts are detected beyond the agents' judgement; no code check of agents' output; no change to the `standards` or `knowledge` workflows.

Anti-goal: telling a wiki with no standards to follow standards. A second anti-goal is letting the code override a standard or decision.

## Requirements <!-- 300 words -->
- AC-1: With `standards/` and `decisions/` folders, the wiki paragraph says "standards and decisions" are binding, for read-only and writing agents alike.
- AC-2: With `decisions/` only, the paragraph says decisions are binding and never says "standards".
- AC-3: With `standards/` only, the paragraph says standards are binding and never says "decisions".
- AC-4: With page folders but neither, the paragraph is today's text, with no binding sentence.
- AC-5: With no page folders, the prompt has no wiki paragraph.
- AC-6: The binding sentence says that where the work can't follow a standard or decision, the agent doesn't work around it but raises a blocker or major finding, or a question, citing the page by its path from the wiki's root.
- AC-7: The paragraph keeps "where the wiki and the code disagree, the code wins" for how the system works today, and says a conflict with a standard or decision is a finding, not something the code overrides.
- AC-8: `agents/reviewer.md` contains "a standard or decision in the wiki, where it has one" and says a change conflicting with one is a major finding citing the page by its path.
- AC-9: `agents/critic.md` contains "a standard or decision in the wiki, where it has one", says it judges whether a document conforms to them, and reports non-conformance as a major finding citing the page by its path.
- AC-10: `agents/critic.md` keeps "where they disagree, the code wins" for what a document says about today's system.
- AC-11: `skills/jungle-design/reference.md` "What every step is told" says the wiki's standards and decisions are binding (only the types the wiki has), the finding-or-question rule with the cited path, and that a pack's prompts needn't repeat it.
- AC-12: `uv run jungle check` and `uv run pytest -q` pass.

## Design <!-- 250 words -->
Approaches: (a) one sentence in the runner's wiki paragraph, plus the two core agent prompts and the reference; (b) the rule only in core agent prompts, which leaves pack agents out; (c) a new `binding:` config field, which fails §4's test since a prompt covers it. Picked (a): the runner already builds this paragraph for every agent, and the page types come from the same folder check. The core prompts are fixed text, so they can't vary by wiki: they say "a standard or decision in the wiki, where it has one", and leave which types exist to the runner's paragraph, which both agents also get. A wiki with none gives them nothing to cite.

Touches: `pipeline.py` (the paragraph), `agents/reviewer.md`, `agents/critic.md`, `skills/jungle-design/reference.md`, and per AGENTS.md ARCHITECTURE.md (line 322 says other agents "only read" standards; line 96 says the code wins) and README if it states it.

In `prompt`, build the type list from which of `standards/` and `decisions/` exist in the wiki root, joined with "and". If the list is empty, add nothing. No interface changes. Errors: nothing new to fail. Agents raise findings or questions through the existing step output, and still never stop to ask.

Tests: one small offline test with the fake adapter checks the prompt for AC-1 to AC-7. Prompt-file edits are checked by `jungle check` and a substring test.

## Areas of concern <!-- 120 words -->
- [Agents never stop to ask](decisions/agents-never-stop-to-ask.md): "a question" must mean an *Open question*, never a stop. The wording must not suggest stopping.
- The `standards` and `knowledge` workflows' librarians change or record standards and decisions. An unqualified "binding" could make them flag the very page their intent edits.
- ARCHITECTURE.md line 322 becomes stale; update it in the same PR.

## Open questions
- Should the core prompts name the types, conditionally as in AC-8 and AC-9 (proposed), or drop the names and say "what the runner's wiki paragraph calls binding"? The second never names an absent type but reads less plainly.
- Is major the right severity for a non-conforming document (AC-9)? Proposed: yes, as for the reviewer.
- Should the rule exempt a change whose intent edits that page? Proposed: no, state it unqualified as the intent does; the architect's intent names the page.
- Does an existing but empty `standards/` folder count as having standards? Proposed: yes, as the folder check does today.
