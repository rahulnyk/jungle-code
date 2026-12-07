# Verification
## Summary
Ready. 16 ACs: 16 met, 0 not met, 0 unverified. The one thing to look at first is `conftest.py`. The plan doesn't name it, and it hides a runner gate problem, not fixes it.

## Acceptance criteria
- AC-1: met. `Runner.prompt` (pipeline.py:688-698) builds `types` from the folders and says "The wiki's {types} are binding"; `test_ac_1_both_page_types_are_binding` passed in the full run (97 passed).
- AC-2: met. `test_ac_2_a_wiki_with_only_decisions_never_says_standards` passed; `types` only includes folders that exist.
- AC-3: met. `test_ac_3_a_wiki_with_only_standards_never_says_decisions` passed.
- AC-4: met. With neither folder the code falls to "Where the wiki and the code disagree, the code wins."; `test_ac_4_…` passed.
- AC-5: met. The paragraph is only added when a page folder exists (pipeline.py:688); `test_ac_5_…` passed.
- AC-6: met. pipeline.py:691-692 reads "don't work around it: raise a blocker or major finding, or a question, citing the page by its path"; `test_ac_6_…` passed.
- AC-7: met. pipeline.py:693-694 reads "the code doesn't override it" and keeps "how the system works today, the code wins"; `test_ac_7_…` passed.
- AC-8: met. `grep -n "standard or decision" agents/reviewer.md` gives line 12: "a standard or decision in the wiki, where it has one: that's a major finding, citing the page by its path"; `test_ac_8_…` passed.
- AC-9: met. agents/critic.md:12 has the phrase, judges conformance, and calls non-conformance "a major finding, citing the page by its path"; `test_ac_9_…` passed.
- AC-10: met. critic.md:12 keeps "where they disagree, the code wins" in the sentence about today's system, apart from the standard-or-decision sentence; `test_ac_10_…` passed.
- AC-11: met. reference.md:133 says the standards and decisions are binding "(where it has them)", that the code doesn't override them, and "a pack's prompts needn't repeat the rule".
- AC-12: met. `.venv/bin/jungle check` exited 0 (`check=0`), and pytest gave 97 passed.
- AC-13: met. I ran `check_agent` on scratch agents. `binding: "false"` gave "binding must be true or false, not 'false'", `null` and `0` were rejected the same way, and `false` gave `[]`. reference.md:52 has the `binding` row, "no, true".
- AC-14: met. pipeline.py:695-697 gives the "guidance" text, which says "flag it as a question citing the page by its path, and carry on" and doesn't use "binding". `test_ac_14_…` passed.
- AC-15: met. The default `Role.binding` is True, so the prompt holds the AC-1 to AC-3 text; `test_ac_15_…` passed.
- AC-16: met. `grep -rn binding agents/` shows `binding: false` only in agents/librarian.md:11 (with a comment), plus the prose in the critic and reviewer. `test_ac_16_only_the_librarian_opts_out` passed.

## Test run
`.venv/bin/python -m pytest -q`: `97 passed, 1 skipped in 50.87s`, no failures. I used `.venv` because `uv run` panics in this sandbox, so the configured `uv run pytest -q` was not run. The skip is not about this change.

## Against the plan
- Not in the plan: `conftest.py`. It drops `JUNGLE_BASE` and `JUNGLE_HEAD` from the tests' environment. The W1 reviewer already flagged it, and the green step proposed moving it to `tests/conftest.py`.
- ARCHITECTURE.md and README.md are in the plan, and the diff changes both. Every other plan piece is in the diff.
- Risks, review-focus inputs I tried:
  - A non-boolean `binding` ("false", null, 0) is rejected, shown above.
  - With `binding: false` and one type, the text names only that type, because `types` is shared. `test_ac_14_…` covers both types, and I did not run a one-type `binding: false` case.
  - An empty `standards/` folder counts as having the type, since the check is `is_dir()`.
  - A human step resumes the earlier agent's session (pipeline.py:658), so it keeps the prompt that session already had. I read the code and did not run it.

## Open questions
- Settled with the developer: `conftest.py` moves to `tests/conftest.py` (plan piece W4), and the gate-side fix goes in IDEAS.md, not built now.
- Settled: the AC-4 and AC-5 tests stay as they are; each pins today's paragraph and the case beside it.
