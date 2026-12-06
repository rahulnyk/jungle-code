Make the wiki's standards and decisions binding on every agent step, not only where a pack's prompt says so.

Today the runner tells each agent where the wiki is and to read the pages that bear on the change (the wiki paragraph in pipeline.py), but nothing says its standards and decisions must be followed. So a pack has to repeat that rule in its own agent prompts and rubrics, and any step whose prompt leaves it out (a planner, a developer, a verifier) can break a decision without anyone flagging it.

- The runner's wiki paragraph says that the wiki's standards and decisions are binding. Where the work can't follow one, the agent doesn't work around it: it raises a blocker or major finding, or a question, that cites the page by its path.
- The core reviewer reports a change that conflicts with a standard or decision as a major finding, citing the page.
- The core critic judges whether a document conforms to the wiki's standards and decisions, not only whether what it says about today's system matches the code and the wiki.
- The jungle-design reference's "What every step is told" says the same, so pack authors know they don't need to repeat it.

The rule names only the page types the wiki actually has: a wiki with decisions but no standards shouldn't tell agents to follow standards. Where the wiki and the code disagree on how the system works today, the code still wins. A standard or decision says how it should work, so a conflict with one is a finding, not something the code overrides.
