# Questions <!-- 2200 words -->
## Why <!-- 150 words -->
Best reading so far, a guess until you answer: the developers and architects who run Jungle Code are the ones affected. An agent may skip a wiki page that held the answer, such as a decision that rules out its approach. Then the document or the code contradicts the team's own knowledge, and the developer finds out at review. After this change, agents would reliably look up what bears on their step and cite it. We'd see it in the documents' citations.
## What we found <!-- 400 words -->
- The wiki is the org repo's page folders, read as plain files by grep, with no search server; an MCP search comes in "only if grep stops being enough". ([architecture](ARCHITECTURE.md) §10 Access)
- The one instruction every agent gets is a sentence added to its prompt: where the wiki is, "read the pages that bear on this change", cite by path, and the code wins. (`pipeline.py:701`)
- That sentence appears only when the org repo has page folders. The example pack gets none. (`tests/test_pipeline.py:402`)
- It names the folder only. It says nothing about which page types exist, what each holds, which pages exist, or when to look. (`pipeline.py:701`)
- Agents get Read, Grep and Glob, and writers also Bash. The wiki clone is in `~/.jungle/cache/`, outside the worktree, and the adapter adds no extra folder for it. Whether a headless agent can read it has never been checked by a real run. (`roles.py:244`)
- A human step's chat session gets its own prompt, with no wiki sentence. (`pipeline.py:747`)
- In the org's pack, only `spec_interviewer` and `spec_writer` (and their rubrics) tell the agent to use the wiki. `planner`, `dev_red`, `dev_green`, `verifier` and `docs_writer` never mention it. ([jungle pack](agents/spec_writer.md), `agents/*.md` there)
- Core agents: `critic` checks claims against code and wiki. `librarian` writes the wiki through its `jungle-wiki` skill. `reviewer` doesn't mention the wiki. (`agents/critic.md:12`, `skills/jungle-wiki/SKILL.md`)
- No check requires an agent to look at the wiki or to cite it. Checks cover template sections, word caps and scope. (`ARCHITECTURE.md` §9)
- Citations are the only trace of use, and the unbuilt `wiki-tidy` would count them to prune pages. (`ARCHITECTURE.md` §10)
- Every page has a one-line `description` in its frontmatter. This wiki has 3 service pages and 8 decision pages. ([jungle-code](services/jungle-code.md), `templates/wiki/*.md`)
- Runs refresh the clone at start, so agents read what's merged. ([org repo](decisions/org-repo-holds-the-pack-and-wiki.md))
## Decisions <!-- 600 words -->
None yet.
## Technical calls <!-- 400 words -->
- T-1: Your question "what are the ways, and is it instructed?" is answered in *What we found*: one generic prompt sentence plus per-agent wording in two pack agents. The spec should not re-ask it.
- T-2: Keep grep and Read on plain files as the way in, with no search server, because the architecture reserves one for when grep stops being enough, and nothing here shows that.
- T-3: Any improvement goes into the shared prompt sentence, the core skills and the templates, not a new field, step or command, because AGENTS.md asks for the fewest mechanisms.
- T-4: A human step's chat session gets the same wiki sentence, because its prompt omits it and a developer chatting with the writer should get the same pointer.
- T-5: The build must prove with one real run that a headless agent can read the wiki clone outside its worktree, because the fake adapter can't reach it.
## Open questions
### Q1: What goes wrong today when an agent doesn't use the wiki, and why does it matter now?
Say who has felt it, and give one example if you have one: a document that contradicted a decision, or a question the wiki already answered. This sets what "better" has to fix.
Recommended: The team's own decisions get missed, so the spec or code contradicts them until review. It matters now because the wiki is seeded and agents should use it. Yes?
### Q2: How will we know it worked?
Pick what you'd look at: citations in documents, fewer questions asked of the developer that the wiki answers, or fewer problems found at review.
Recommended: Documents cite the wiki pages that bear on them, and developers see fewer questions the wiki already answers. Yes?
### Q3: Should every agent consult the wiki, or only the ones that write the spec?
Today the planner, test writer, code writer and verifier get one generic sentence and no instruction of their own. If they consult it, code and docs would follow decisions such as money being whole cents.
Recommended: Yes, every agent, through the one shared sentence, because decisions bind builders too.
### Q4: Must agents show they looked, or is it left to their judgement?
"Show" means each document says which pages it relied on, or says none bore on it. "Judgement" means they cite only when something helps, as now.
Recommended: Judgement, as now, but each document that relies on a page cites it, because we assume good judgement.
