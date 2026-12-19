# Spec <!-- 900 words -->

## Problem <!-- 100 words -->
The pack's owners and architects change agents by feel and can't tell better from worse (D-1). Phase 3 isn't built: the CLI has no `eval` command, the README says the coach isn't (`jungle.py`, `README.md`), and the core agents have no suites. Escapes, questions the spec or plan should have settled, are recorded nowhere (`IDEAS.md`), so nothing can count them. Phase 4's second harness must pass the same suites (D-2).

## Goals and non-goals <!-- 120 words -->
**Goals:** see a pass rate, cost and time before and after any agent change (D-2). Seed 5 cases each for designer, critic, reviewer and librarian from this repo's past changes (D-4, T-10). A coach whose prompt and skill proposals aim to cut cost per run ($ and time) and slipped questions (D-3, D-7). Done: one merged coach PR whose table shows `gain` (AC-8).

**Non-goals:** evals of product changes, automatic runs, coach cases yet, guardrails (D-7), the coach writing standards (D-6), other proposal kinds (T-11), a scheduler (T-4).

**Anti-goals:** an eval that stops half done and reports a false rate (D-5); a PR table the agent wrote rather than `jungle eval` printed.

## Requirements <!-- 300 words -->
- AC-1: `jungle eval <agent>` runs each `evals/<agent>/*.yaml` case 3 times, printing per case passes of 3, mean dollars and seconds, then the pass rate.
- AC-2: An attempt passes if every `run:` exits 0 and the `critic` answers yes to every `ask:`. An unanswerable `ask:`, or an agent that errors or hits its `budget_usd`, fails it; it's still costed and counted.
- AC-3: No cases, or an unresolvable `--against` ref: exit 1 before any attempt.
- AC-4: A case whose pinned commit can't be fetched is uncounted and exits non-zero.
- AC-5: It first prints `about $N`: cases × 3 × the agent's mean attempt dollars, else its `budget_usd`.
- AC-6: N above `budget_usd.eval` (default 10) exits 1 before any attempt unless `--budget M`, M ≥ N; a started eval runs every case.
- AC-7: `--against <ref>` also runs the working tree's cases against the whole pack at `<ref>`, printing each agent's baseline and new rate, dollars and seconds.
- AC-8: An agent shows `gain` if its rate is no lower and its dollars and seconds are both lower; one absent at `<ref>` shows `new`. Exit 1 only if a rate falls.
- AC-9: `jungle eval --against <ref>` with no agent runs each agent whose file or skills differ from `<ref>`; none: exits 0.
- AC-10: Every agent step's output instructions ask for `data.slipped`: per question `{"question", "stage": "spec"|"plan"|"none"}` (T-12).
- AC-11: Gather lists, from 30 days of `repos:` side refs, each agent's attempts, dollars, seconds and `spec` or `plan` slips, and a signal only if seen in 2+ runs; with none, `improve` opens no PR.
- AC-12: With only the bundled example pack, `improve` refuses to write, exiting 1.
- AC-13: The coach's check is `jungle gate --only agents skills changes` with `jungle eval --against $JUNGLE_BASE` as test command.
- AC-14: `evals/` holds 5 valid cases each for designer, critic, reviewer and librarian.

## Design <!-- 250 words -->
**Approaches.** (1) Grow `pipeline.py`: it's 1153 lines against a 500-line signal (`AGENTS.md`), so no. (2) Make eval a workflow: the coach needs it as a check; a command is simpler. (3) A new module, `evals.py`, reusing the runner's step code (T-2). Picked, as two stacked PRs: `jungle eval`, then the coach and `improve` (T-1).

**Parts.** `evals.py` loads a case, validates its fields as it loads, finds the first workflow step using the agent (for its template and skills), runs it in a throwaway worktree at the case's commit, removed even on failure, then runs the case's checks in the change folder. `--against` uses a worktree of the pack at the ref. The estimate reads real runs' records. `budget_usd` gains `eval`. Eval attempts' dollars are printed only, never written to a run record. `agents/coach.md` and `workflows/improve/` (gather script, coach, a `coach.md` template holding the printed table) are new, as are core suites in `evals/`. One line is added to `OUTPUT` in `pipeline.py`. ARCHITECTURE, README and `reference.md` change in the same PRs.

**Errors** are plain messages with exit 1 (T-9); nothing stops a started eval (D-5).

## Areas of concern <!-- 120 words -->
- §11 lists six proposal kinds; D-3, D-7 and T-11 allow prompts and skills only. ARCHITECTURE §11 must say so.
- `data` is "never read by the runner" and has no schema (§4, §17). `slipped` fixes a key, read only by the gather script.
- Standards belong to architects ([jungle-code](services/jungle-code.md)); the coach only reports a pattern (D-6).
- The estimate may undershoot; each attempt is capped only by its agent's `budget_usd`.
- `AGENTS.md` says every attempt's cost goes in the run record; eval attempts are in no change, and recording them would skew the gather's cost-per-run.
- The done-when needs a real merged PR; tests can't prove it.

## Open questions
- Which step does an eval attempt run? Proposed: the first workflow step, in lookup order, that uses the agent; a case may name `template:` instead, as the `critic` needs a rubric.
- How does `repo: owner/name@commit` find its code? Proposed: the matching `repos:` clone from `jungle sync`, fetched at the commit; no match is the AC-4 error.
- How does "the developer's word wins" (T-12) work? Proposed: the coach also reads `changes/*/answers.md` and reclassifies a question the developer says belongs earlier; no code counts it.
- Should eval attempts' cost be recorded? Proposed: no.
- Does `slipped` count a question the agent marks `spec` at the spec step itself? Proposed: no; the instruction says `none` for a question rightly asked at the agent's own step.
