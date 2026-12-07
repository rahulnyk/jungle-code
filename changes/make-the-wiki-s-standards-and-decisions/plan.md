# Plan <!-- 1500 words -->
## Approach <!-- 120 words -->
One sentence, built in `Runner.prompt` (`pipeline.py`), joins the page types the wiki has (`standards`, `decisions`) and says they are binding; it reuses the folder check already there. A plain boolean `Role.binding` (`roles.py`), checked by `check_agent` in `jungle.py`, lets the `librarian` opt out. The core `reviewer` and `critic` prompts and the jungle-design reference carry the same rule. Tests extend `tests/test_pipeline.py` and `tests/test_jungle.py`, using `fake()`.

## Global constraints <!-- 120 words -->
- Agents never stop to ask: a question goes into *Open questions* and the step output, never a stop ([agents never stop to ask](decisions/agents-never-stop-to-ask.md)).
- Name only the page types the wiki has; where the wiki and the code disagree on today's system, the code wins.
- `uv run jungle check` and `uv run pytest -q` pass.

## Risks <!-- 150 words -->
Riskiest is W2: its wording reaches every agent's prompt and must not suggest stopping. Its test pins the exact sentences. W1 changes `Role`, which every agent file loads through, so a bad default breaks all agents.

Rejected: core prompts only (leaves pack agents out); a config-wide switch (too coarse); a code check of output (spec non-goal).

Review focus:
- An empty `standards/` folder counts as having the type, as today's folder check does.
- `binding: "false"` (a string) or `binding: null` is rejected by `jungle check`.
- With `binding: false` and one type, the text names only that type.
- A human step resuming an agent's session reuses its prompt, so it keeps the same wording.

## Work
### W1: the `binding` field and the librarian's opt-out
Modifies `roles.py`, `jungle.py`, `agents/librarian.md`, `skills/jungle-design/reference.md` (agent-fields table only), `tests/test_jungle.py`.
Produces `Role.binding: bool = True`; `check_agent(path, repo) -> list[str]` adds an error naming `binding` when the value isn't a `bool`. `agents/librarian.md` sets `binding: false` with a YAML comment saying why: it edits the pages it would be bound by. Tests: `test_bad_agent` gains a non-boolean `binding`; a substring assert that the reference's agent-fields table has a `binding` row; a small test loads the core agents and asserts only `librarian` has `binding` false.
- AC-13: An agent file may set `binding: false`; `jungle check` rejects a non-boolean value, and the reference's agent-fields table lists it, default true.
- AC-16: `agents/librarian.md` sets `binding: false` with a YAML comment saying why; no other core agent sets it.

### W2: the runner's wiki paragraph
Modifies `pipeline.py` (`Runner.prompt`, the wiki paragraph) and `tests/test_pipeline.py`.
Consumes `roles.load_agent(agent, self.wt).binding` (bool) and `wiki / "standards"`, `wiki / "decisions"` (`is_dir()`). Produces `types = " and ".join(t for t in ("standards", "decisions") if (wiki / t).is_dir())`. After the unchanged first two sentences, the paragraph ends in exactly one of these, with `{types}` filled in:
- Binding, the default: "The wiki's {types} are binding: follow them. Where the work can't follow one, don't work around it: raise a blocker or major finding, or a question, citing the page by its path. A conflict with one is a finding, and the code doesn't override it. Where the wiki and the code disagree on how the system works today, the code wins."
- `binding: false`: "The wiki's {types} are guidance: they say how the system should work. If the work departs from one, flag it as a question citing the page by its path, and carry on. Where the wiki and the code disagree on how the system works today, the code wins."
- `types` empty: today's last sentence, "Where the wiki and the code disagree, the code wins."

One offline test with `fake()` points `$JUNGLE_PACK` at a tmp folder that holds only the page folders (a tmp pack has no agents, so both agents must be core ones, found in the engine's `agents/`), takes the paragraph from "The team's wiki" to the next blank line, and asserts, with `reviewer` for the default and `librarian` (W1) for `binding: false`:
- both folders: "The wiki's standards and decisions are binding: follow them."; "don't work around it: raise a blocker or major finding, or a question, citing the page by its path"; "the code doesn't override it"; "how the system works today, the code wins".
- `decisions/` only: "The wiki's decisions are binding"; "standards" absent.
- `standards/` only: "The wiki's standards are binding"; "decisions" absent.
- neither: ends "Where the wiki and the code disagree, the code wins."; "binding" and "guidance" absent.
- `binding: false`, both: "The wiki's standards and decisions are guidance"; "flag it as a question citing the page by its path"; "binding" absent.
- no page folders: no paragraph (the existing assertion at line 401).
- AC-1: With `standards/` and `decisions/` folders, the wiki paragraph says "standards and decisions" are binding.
- AC-2: With `decisions/` only, it says decisions are binding and never says "standards".
- AC-3: With `standards/` only, it says standards are binding and never says "decisions".
- AC-4: With page folders but neither, the paragraph is today's.
- AC-5: With no page folders, there is no wiki paragraph.
- AC-6: The binding sentence says that where the work can't follow one, the agent doesn't work around it but raises a blocker or major finding, or a question, citing the page by its path.
- AC-7: The paragraph keeps "the code wins" for how the system works today, and says a conflict with one is a finding, not overridden by the code.
- AC-14: With `binding: false`, the paragraph names the same types but never says "binding", and says to flag a departure as a question citing the page.
- AC-15: Without `binding`, an agent gets the AC-1 to AC-3 text.

### W3: the core prompts, the reference and the docs
Modifies `agents/reviewer.md`, `agents/critic.md`, `skills/jungle-design/reference.md` ("What every step is told", line 132), `ARCHITECTURE.md` (line 322 says other agents "only read" standards; line 96), `README.md` (wiki section, if it states the rule), `tests/test_jungle.py`.
Prompt text: both agents say "a standard or decision in the wiki, where it has one", leaving the types to the runner. The reviewer lists a conflict with one under what to look for, as a major finding citing the page by its path. The critic judges conformance and reports non-conformance as a major finding citing the page by its path; "where they disagree, the code wins" stays, limited to what a document says about today's system. The reference says every step is told the wiki's standards and decisions are binding, that a pack's prompts needn't repeat it, and that `binding: false` opts out.
Test: substring asserts on `roles.load_agent("reviewer").prompt`, `roles.load_agent("critic").prompt`, and on the reference's paragraph (from "### What every step is told" to the next heading): "binding", "needn't repeat". The last step of this piece runs `uv run jungle check` and `uv run pytest -q`.
- AC-8: `agents/reviewer.md` contains "a standard or decision in the wiki, where it has one" and says a change conflicting with one is a major finding citing the page by its path.
- AC-9: `agents/critic.md` contains the same phrase, judges conformance, and reports non-conformance as a major finding citing the page by its path.
- AC-10: `agents/critic.md` keeps "where they disagree, the code wins" for what a document says about today's system.
- AC-11: `skills/jungle-design/reference.md`, "What every step is told", says the same, including that a pack's prompts needn't repeat it.
- AC-12: `uv run jungle check` and `uv run pytest -q` pass.

### W4: move the test environment guard into tests/
Modifies `conftest.py` (removed), `tests/conftest.py` (new), `IDEAS.md`.
Moves the root `conftest.py` to `tests/conftest.py`, unchanged: it drops `JUNGLE_BASE` and `JUNGLE_HEAD` from the tests' environment, because `jungle gate` leaks the step's values into them. Adds a line under *Later* in `IDEAS.md`: have `jungle gate` run a repo's tests without those variables, if a pack's tests ever read them. No test: the full suite passing from `tests/` is the check.
- AC-12: `uv run jungle check` and `uv run pytest -q` pass.

## Open questions
None.
