# Questions

## Why
Not answered yet. Best reading, a guess: the people who have the problem are the architects, who write the standards and decisions, and the developers, who get changes that ignore them. Today an agent may or may not read the wiki, and nobody can tell afterwards. The asker wrote: "Not every agent is using the wiki. The idea of the wiki was to have agents use standards and past decisions to better craft the new features." They want agents to "aptly use wiki and follow the org standards" (intent.md). Q1 to Q3 ask the rest.

## What we found
- Every step's prompt gets one sentence about the wiki: where it is, "read the pages that bear on this change", and cite what you rely on. It is advice, and no check enforces it. (`pipeline.py`)
- That sentence appears only when the org repo has at least one wiki page folder. With none, no agent is told a wiki exists. (`pipeline.py`, `tests/test_pipeline.py`)
- Only the spec interviewer and spec writer are told in their own instructions to apply the wiki. The spec writer must flag conflicts with a standard or decision under *Areas of concern*. (`agents/spec_interviewer.md`, `agents/spec_writer.md` in the wiki's cache)
- The planner, test writer, code writer, verifier and docs writer have no wiki instruction beyond the shared sentence, and the `tdd` and `docs` workflows never mention the wiki. The reviewer has none either. (`agents/*.md`, `workflows/*/workflow.yaml` in the wiki's cache)
- The spec and question checklists require conflicts with a standard or decision to be flagged. The code-review checklist never mentions either. (`templates/spec_rubric.md`, `templates/questions_rubric.md`, `templates/code_review_rubric.md`)
- ARCHITECTURE says a critic applies standards to plans and diffs. That isn't built: no workflow does it. (`ARCHITECTURE.md` §10)
- The cached wiki has decisions but no `standards/` folder, so today the only rules agents can follow are decisions, such as [money-is-integer-cents](decisions/money-is-integer-cents.md). Only architects write standards. (`ARCHITECTURE.md` §10)
- Nothing checks that a cited page exists, and the run record doesn't list the pages an agent read. (`pipeline.py`)
- The engine holds the shared prompt and the core agents. The org's pack holds the other agents, workflows and rubrics. ([org-repo-holds-the-pack-and-wiki](decisions/org-repo-holds-the-pack-and-wiki.md), `AGENTS.md`)
- Agents never stop to ask, and checks never prompt. ([agents-never-stop-to-ask](decisions/agents-never-stop-to-ask.md))
- Where the wiki and the code disagree, the code wins. (`AGENTS.md`)
- A new field, step or check must show that a prompt or an existing mechanism can't do the job. ([jungle-code-is-a-substrate](decisions/jungle-code-is-a-substrate.md))

## Decisions
None yet.

## Technical calls
- T-1: Cover both "told to read the wiki" and "shown to have applied it", because today only the first exists and the asker wants "aptly".
- T-2: Prefer changing prompts and rubrics to adding a step, field or command, because an existing mechanism usually covers it.
- T-3: Put the rule on the guidance side in the pack's agents, workflows and rubrics (the org's own), and change the engine only for the shared prompt sentence, because org-specific things belong to the org repo.
- T-4: Show which pages an agent relied on through the citations in its documents, with no new field in the run record, because citations already exist and git keeps the documents.
- T-5: Treat past decisions like standards: a conflict with one is flagged the same way, because decisions are the only rules many wikis have, and the spec rubric already names both.
- T-6: An org with no wiki page folders gets no wiki instruction and nothing is flagged, as today, because there is nothing to follow. Whether to tell it to set one up is not asked, since the intent doesn't call for it.
- T-7: Tests run offline with the fake adapter. They check that the prompts and rubrics carry the wiki rule, that a citation list shows up in a document, and that a planted conflict with a decision is flagged. They can't check that a real model reads the wiki, so that is for real use to show.

## Open questions
### Q1: Who is hurt by this today, and how do you find out?
Why it matters: the fix should serve the people who feel the problem, and show up where they look.
- Option A: Developers. Their feature comes out ignoring a rule, and a reviewer catches it late or not at all.
- Option B: Architects. They wrote a rule, and later find changes that broke it.
- Option C: Both.
Please also say what you saw, for example: "Ana's change stored prices as decimals, and nobody caught it until review."
Recommended: Option C, because the wiki has two readers. Yes accepts this. Add your real example if you have one.

### Q2: When this works, what should you be able to see?
Why it matters: "use the wiki aptly" is open-ended, and a concrete signal tells us when it's done.
- Option A: Each change's documents show which wiki pages were relied on, and a conflict with a standard or decision is flagged. Example: a plan that stores prices as decimals is flagged against [money-is-integer-cents](decisions/money-is-integer-cents.md).
- Option B: Only the visibility. Pages relied on are shown, but a conflict isn't flagged on its own.
Recommended: Option A, because the intent says "follow the org standards". Yes accepts this.

### Q3: Why now, and which stages matter most?
Why it matters: it sets what gets built first.
- Option A: All stages that make something: interview, spec, plan, tests, code, docs and review.
- Option B: Only the stages that decide what gets built: spec and plan.
- Option C: Mainly code and review, where rules get broken.
Also say why this came up now, for example a recent miss.
Recommended: Option A, because the intent says "not every agent". Yes accepts this, and tell us the trigger.

### Q4: When a change breaks a standard or a past decision, what should happen?
Why it matters: this decides whether developers are slowed down or just warned.
Example: Ana's plan stores prices as decimals, but [money-is-integer-cents](decisions/money-is-integer-cents.md) says whole cents.
- Option A: It's flagged as a serious problem and sent back to be fixed. The developer can still accept it at the final review.
- Option B: It's only noted in the document for the reviewer, and nothing is sent back.
- Option C: The run stops until an architect says it's fine. This would break [agents-never-stop-to-ask](decisions/agents-never-stop-to-ask.md) and the rule that the PR is the sign-off.
Recommended: Option A. Yes accepts it, and it holds standards and decisions to the same rule.

### Q5: When the wiki is thin or out of date, what then?
Why it matters: the rule must not cause false alarms in a young wiki.
- Option A: A rule that's written down is still followed. Where the wiki and the code disagree, the code wins and the document says so. With no standards, past decisions still apply.
- Option B: Anything the wiki doesn't clearly cover is flagged for a person to look at.
Recommended: Option A, because the wiki starts thin and the code wins on any disagreement. Yes accepts this.
