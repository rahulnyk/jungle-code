# Verification
## Summary
Ready, with one cleanup. 16 ACs: 16 met, 0 not met, 0 unverified. First look at `tests/test_jungle.py:548`, an extra layout test the W4 piece says not to add (plan: "No test"). The developer should delete it.

## Acceptance criteria
Since my last run only W4 changed: `conftest.py` moved to `tests/conftest.py`, an IDEAS.md line was added, and one test was added. `git diff --stat 52d4bf2 HEAD` shows nothing else, so the AC-1 to AC-16 evidence stands. I re-ran the full suite on the current tree.
- AC-1 to AC-7: met. `test_ac_1_…` to `test_ac_7_…` in tests/test_pipeline.py passed in the full run (98 passed).
- AC-8 to AC-11: met. The matching tests in tests/test_jungle.py passed; prompt text in agents/reviewer.md:12, agents/critic.md:12 and reference.md:133 is unchanged since my earlier read.
- AC-12: met. `.venv/bin/jungle check` gave `check=0`; pytest gave `98 passed, 1 skipped`.
- AC-13: met. `test_ac_13_binding_field` and `test_ac_13_reference_lists_binding` passed. They cover "false", null and 0 being rejected, and false being accepted.
- AC-14, AC-15: met. `test_ac_14_…` and `test_ac_15_…` passed.
- AC-16: met. `test_ac_16_only_the_librarian_opts_out` passed.

## Test run
`.venv/bin/python -m pytest -q`: `98 passed, 1 skipped in 52.91s`. No failures. I used `.venv` because `uv run` panics in this sandbox, so `uv run pytest -q` wasn't run. With `JUNGLE_BASE=deadbeef` set, `pytest tests/test_jungle.py -k "ac_12 or ac_13"` gave `4 passed`, so the moved guard still protects the tests.

## Against the plan
- Diff against the commit that last changed plan.md (52d4bf2): IDEAS.md, `conftest.py` to `tests/conftest.py` (rename, 0 lines changed), and tests/test_jungle.py. All of it is W4's scope except the test.
- Departure: tests/test_jungle.py adds `test_ac_12_env_guard_lives_in_tests_and_gate_leak_is_noted` (line 548). W4 says "No test". It checks file layout and IDEAS.md wording, not the guard's behaviour.
- W4's other parts are in the diff: the root `conftest.py` is gone (`ls conftest.py` fails), `tests/conftest.py` is unchanged and drops both variables, and IDEAS.md:55 has the gate line.
- Risks review-focus inputs: I didn't rerun them, because W1 to W3 are unchanged and only W4 moved.

## Open questions
- Delete `test_ac_12_env_guard_lives_in_tests_and_gate_leak_is_noted`? Proposed answer: yes. The gate rejects the build step's attempts to delete it, so the developer deletes it and commits. AC-12 stays covered by the full suite and `jungle check`.
