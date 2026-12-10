# Questions

## Why
Not answered yet. Best reading, a guess: the people who have the problem are the architects, who write the standards and decisions, and the developers, who get changes that ignore them. Today an agent may or may not read the wiki, and nobody can tell afterwards. The asker wrote: "Not every agent is using the wiki. The idea of the wiki was to have agents use standards and past decisions to better craft the new features." They want agents to "aptly use wiki and follow the org standards" (intent.md). Q1 to Q3 ask the rest.

## What we found
- Every step's prompt gets one sentence about the wiki: where it is, "read the pages that bear on this change", and cite what you rely on. It is advice, and no check enforces it. (`pipeline.py`)
- That sentence appears only when the org repo has at least one wiki page folder. With no page folders, no agent is told a wiki exists. (`pipeline.py`, `tests/test_pipeline.py`)
- Two agents are told in their own instructions to apply the wiki: the spec interviewer (facts, decisions, standards) and the spec writer ("apply the standards and decisions"; conflicts go in *Areas of concern*). (`agents/spec_interviewer.md`, `agents/spec_writer.md` in the wiki's cache)
- The planner, test writer (red), code writer (green), verifier and docs writer have no wiki instruction beyond the shared sentence. The `tdd` and `docs` workflows never mention the wiki or standards. (`agents/*.md`, `workflows/tdd/workflow.yaml`, `workflows/docs/workflow.yaml` in the wiki's cache)
- The core reviewer has no wiki instruction. The critic is told to check claims about today's system against the code and the wiki. (`agents/reviewer.md`, `agents/critic.md`)
- The spec, question and plan checklists mention the wiki. The spec checklist requires every conflict with a standard or decision to be flagged, citing the page. The code-review checklist never mentions standards. (`templates/spec_rubric.md`, `templates/questions_rubric.md`, `templates/code_review_rubric.md` in the wiki's cache)
- ARCHITECTURE says "a critic step with a standards rubric applies them to plans and diffs". The standards rubric in the engine judges draft standards only, and no workflow applies standards to a plan or a diff. This is designed but not built. (`ARCHITECTURE.md` §10, `templates/standards_rubric.md`)
- Documents cite wiki pages as plain links, but nothing checks that a citation exists, and the run record doesn't say which pages an agent read. (`ARCHITECTURE.md` §10, `pipeline.py`)
- The wiki as cached on this machine has `decisions/`, `services/` and others, but no `standards/` folder. Standards are written only by architects, through the `standards` workflow. ([jungle-code](services/jungle-code.md), `ARCHITECTURE.md` §10)
- Agents never stop to ask, and checks never prompt. Checks are few, run by code, and don't police corner cases. (`AGENTS.md`)
- Where the wiki and the code disagree, the code wins. (`AGENTS.md`, [state-lives-in-git](decisions/state-lives-in-git.md))
- The engine is a substrate. A new field, step or check must show that a prompt or an existing mechanism can't do the job. ([jungle-code-is-a-substrate](decisions/jungle-code-is-a-substrate.md), `AGENTS.md`)
- Workflows and agents belong to the org's pack, so an org could change how its own agents use the wiki without changing the engine. ([org-repo-holds-the-pack-and-wiki](decisions/org-repo-holds-the-pack-and-wiki.md))

## Decisions
None yet.

## Technical calls
- T-1: Treat "agents read the wiki" as two things, "told to read it" and "shown to have applied it". The change should cover both, because the first is only advice and the second is what the asker means by "apt". The reason is that today only the first exists.
- T-2: Prefer changing prompts and rubrics to adding a new step, field or command, because AGENTS.md says an existing mechanism usually covers it. Any new mechanism has to pass the three questions in ARCHITECTURE §4.
- T-3: Where an agent's wiki guidance lives (the engine's shared sentence, or each agent's own text) is for the spec review to settle, because nobody using the change would notice it. Whatever is chosen has to work when the org has no `standards/` yet.

## Open questions
### Q1: Who is hurt by this today, and how do you find out?
Why it matters: the fix should serve the people who feel the problem, and it should show up where they look.
- Option A: Developers. Their feature comes out ignoring a rule, and a reviewer catches it late or doesn't.
- Option B: Architects. They wrote a standard, and later find changes that broke it.
- Option C: Both.
Please also say what you saw: for example, "Ana's change used a different money rounding than the team's rule, and nobody caught it until review."
Recommended: Option C, because the wiki has two readers, and the intent talks about both standards (architects) and crafting features (developers). Yes accepts this. Add your real example if you have one.

### Q2: What will be different when this works, and how will we know?
Why it matters: "use the wiki aptly" is open-ended. A concrete signal tells us when to stop.
- Option A: Each change's documents show which wiki pages the agents relied on, and a rule broken on purpose gets flagged. Example: a spec that breaks the money rule is stopped with "this conflicts with the money rule".
- Option B: Only the first part: the pages relied on are visible. A conflict isn't flagged automatically.
- Option C: Another signal of yours.
Recommended: Option A, because it matches "follow the org standards". Yes accepts this.

### Q3: Why now, and which agents matter most?
Why it matters: it sets what gets built first.
- Option A: All agents that make something: interviewer, spec writer, planner, test writer, code writer, docs writer, reviewer.
- Option B: Only the ones that decide what gets built: the spec and plan stages. The code and test writers follow the plan.
- Option C: The code and review stages, because that's where rules get broken.
Also say why this has come up now, for example a recent miss.
Recommended: Option A, because the intent says "not every agent". Yes accepts this, and tell us the trigger.

### Q4: When a change breaks a standard, what should happen?
Why it matters: this decides whether developers are slowed down or just warned.
Example: Ana's plan stores prices as decimals, but the money rule says whole cents.
- Option A: It's flagged as a serious problem and sent back to be fixed. A developer can still choose to accept it at the final review.
- Option B: It's only noted in the document for the reviewer to see, and nothing is sent back.
- Option C: The run stops until an architect says it's fine.
Recommended: Option A, because humans only step in for key decisions and risk, and the developer's sign-off is the PR. It does not add per-step approvals. Option C would break that rule ([agents-never-stop-to-ask](decisions/agents-never-stop-to-ask.md)). Yes accepts Option A.

### Q5: What about an org with no standards, or a wiki that's out of date?
Why it matters: the rule must not cause false alarms or block work in a young wiki.
- Option A: With no standards, nothing is flagged and nobody is told off. If the wiki and the code disagree, the code wins, and the document says so.
- Option B: A missing standards folder is itself reported, so the architect knows the agents have nothing to follow.
Recommended: Option A, because the wiki starts thin and the code wins on any disagreement (`AGENTS.md`). Yes accepts this.
