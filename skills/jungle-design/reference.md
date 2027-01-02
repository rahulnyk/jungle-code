# Jungle Code file formats

The formats of the files that make up the pack, for people and for the `designer` agent. `jungle check` enforces the fields, names and links on this page, so run it after every edit. It doesn't check values such as `model` or `effort`, which the harness rejects at run time.

```bash
jungle check                      # every agent and workflow the repo you're in can use, with its path
jungle check .jungle/workflows/spec/workflow.yaml             # one file; a workflow also prints its step graph
jungle check .jungle/workflows/spec/workflow.yaml --mermaid   # writes the workflow's diagram.md
```

## Where files live

Agents, workflows, templates and skills are looked up by name in three layers, first match wins:

| Layer | Folder | For |
|---|---|---|
| Repo | the target repo's `.jungle/` (`.jungle/agents/`, `.jungle/workflows/`, …), committed | one repo's own, or an override of a pack's or the engine's |
| Pack | the org repo: `$JUNGLE_PACK`, or else the folder `pack:` names in the repo's config (`agents/`, `workflows/`, …) | an org's own; beside them in the org repo, the wiki's pages |
| Engine | jungle-code (`agents/`, `workflows/`, `templates/`, `skills/`) | the core agents (`designer`, `critic`, `reviewer`, `librarian`); the core workflows `wiki-seed`, `knowledge` and `standards`, which run in the org repo; their templates, and the wiki page templates in `templates/wiki/` |

`jungle design` tells you which layer to write to: the pack, when it's run in jungle-code or in the pack's own checkout, or else the repo's `.jungle/`. Core agents in jungle-code's own `agents/` change by hand, not through the designer.

The org repo has `pack: .` in its own `.jungle/config.yaml`. Before creating anything, list what exists in all three and reuse it: `jungle check` prints every agent and workflow with its path, and templates and skills sit in the same layers. A new agent is the last resort.

## Agents: `agents/<name>.md`

One Markdown file per agent, in the shape of a Claude Code subagent. The frontmatter configures the agent, and the body is its prompt, appended to the harness's own system prompt.

```markdown
---
name: reviewer
description: Reviews a change for bugs and reports findings by severity. Read-only.
model: claude-sonnet-5-6
effort: medium
tools: read
budget_usd: 1
max_turns: 30
---
You are a code reviewer. ...
```

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | the file name without `.md`; snake_case, functional (`test_writer`, not `mowgli`) |
| `description` | yes | one line: what it writes or returns, from what |
| `model` | yes | a tier, `fast` · `balanced` · `deep`, or an exact model ID. A step's `model` overrides it, the config's `model` overrides both unless it's `auto`, and `--model` overrides all three. A tier moves up one for each failed round of the step, and the run record has the model actually used; an exact ID never moves. |
| `tools` | yes | `read` (Read, Grep, Glob, plus writing its own step output and running `git diff`, `log` and `show`) or `write` (Read, Grep, Glob, Edit, Write, Bash) |
| `effort` | no | the harness's reasoning effort: `low` · `medium` · `high` · `xhigh` · `max` |
| `budget_usd` | no, 1 | when one attempt stops: at the end of the turn that passes it, so it can cost more |
| `max_turns` | no, 30 | the most turns one attempt may take |
| `skills` | no, [] | skill names; each must be in a layer's `skills/`, or pinned in config's `skills:` |

Unknown fields are errors, so a typo can't silently do nothing. Keep the prompt short and specific: what the agent is, what it may touch, and what it finishes with. The target repo's `AGENTS.md` (or `CLAUDE.md`) supplies the repo's conventions, and the runner adds the rest to every prompt (see *What every step is told* below), so don't repeat either here. On Claude Code, agents also run with the repo's committed `.claude/rules/` and the hooks in `.claude/settings.json`; that's specific to Claude Code and the runner never relies on it, so no workflow should either.

## Workflows: `workflows/<name>/`

A workflow is a folder: `workflow.yaml`, its steps; the scripts it ships, such as a check; and `diagram.md`, a Mermaid flowchart of its steps. `jungle check <workflow.yaml> --mermaid` writes the diagram, and `jungle check` fails when it doesn't match `workflow.yaml`, so it can't drift. Write every workflow as a folder. A script that several workflows share sits in `workflows/` beside their folders, called as `$JUNGLE_WORKFLOW_DIR/../<script>.py`, as the core wiki workflows call `wiki_pages.py`. A pack written before folders may still have a workflow as a file, `workflows/<name>.yaml`, with no diagram; it runs as before, and moving it into a folder is a rename. A layer with both a file and a folder of the same name is an error: delete one.

A workflow is a list of steps. `needs` says which steps must finish first, and steps that don't need each other run side by side. Loops come from `check` and `back_to`, and are bounded by `rounds` in config. There are no conditions or expressions.

```yaml
name: spec                     # the folder's name
description: Requirements, written and critiqued before the developer sees them.
steps:
  - id: prd
    agent: prd_writer
    template: prd.md
  - id: critique
    agent: spec_reviewer
    needs: [prd]
    back_to: prd               # blocker or major findings go back to the writer
  - id: review
    human: Read prd.md and answer its open questions.
    needs: [critique]
    back_to: prd               # the developer's changes go round the loop again, through the writer
```

The top level has `name`, `steps` and an optional `description`. Each step has an `id`, unique in the workflow, and exactly one of these four, which sets its type:

| Field | The step |
|---|---|
| `agent` | runs an agent. A list, such as `[reviewer, security]`, runs them side by side on the same input and merges their findings. |
| `run` | runs a shell command |
| `workflow` | runs another workflow, which must not lead back to this one |
| `human` | waits for the developer: the run stops, and the text, with what's open in every step before it, in this workflow or an earlier one, goes to the PR as a comment. What an earlier human step showed isn't shown again: approving a step accepts the proposed answers to what it showed. The developer edits the documents, or replies on the PR, and runs again, which approves the step (the comment and the terminal end with these as *Next steps*). Replies are copied to `changes/<id>/answers.md` and committed as the developer's edit, so they go back to the writer like any other edit: no step is needed for them. The writer is told which questions came from other steps' documents, and updates those too; `--chat` instead opens a session that resumes the `back_to` step's, where ending the session approves it. The text says what the step is for |

Any step can also have these:

| Field | Meaning |
|---|---|
| `needs` | the IDs of steps that must be done first. When a step runs again, every step that needs it runs again too. |
| `check` | a command run after the step, such as `jungle gate --only tests --expect fail`. A non-zero exit runs the step again, with the command's output as the failure report. |
| `back_to` | a step this one needs, directly or further back, with one agent, or (not from a human step) a `workflow` step. Blocker or major findings in this step's output, or the developer's changes at a human step, send the work back there. Every human step has one. Not on a `workflow` step. |
| `for_each` | a file in the change folder that lists items, such as the pieces of work in `plan.md`. Only on a `workflow` step: the workflow runs once per item, one after another, in file order. |

An agent step can also take `template` (a file in a layer's `templates/` for the agent to fill in), `skills` (on top of the agent's own) and `model` (a tier or an ID, overriding the agent's).

**Back to a `workflow` step.** The findings land on the first steps of the workflow it runs, those with no `needs`. With `for_each`, a finding names its piece of work by ID, `"item": "W2"`, and only that piece runs again, then the steps after it, the sender included; a finding without an `item` travels forward to the developer. The runner tells an agent whose step goes back to a `for_each` step to set `item`. The piece's first step must be able to take a finding: in a tests-first workflow, it adds a test that fails for it.

`rounds` in config caps a loop. Each run of a step is a round, whether its check failed, its output failed or a `back_to` sent it back. A rerun only because a step it needs ran again starts a fresh count, and so does the developer stepping in, at a stop or at any human step, even one they approve unchanged. After the last round, open findings travel forward to the next human step; once one has been shown there, it's settled and isn't sent back, and a failing check stops the run for the developer.

### The step output

Every step returns the same record, a JSON object, which an agent writes to `.jungle/out/<step>.<agent>.json`. The runner tells it the exact path. A missing or invalid file is a failed attempt. The runner keeps each step's record, with agents side by side merged into one, as `.jungle/out/<step path>.json`.

```json
{
  "status": "done",
  "summary": "what it did, in a few lines",
  "files": ["every file it wrote or changed"],
  "findings": [{"severity": "major", "file": "src/refund.py", "issue": "…", "fix": "…", "item": "W2 (only when it goes back to a for_each step)"}],
  "questions": ["each open question's first line, as in its document; in full without a template"],
  "data": {}
}
```

`status` is `done`, `failed`, or `needs_input` only when it can't go on at all. A finding's `severity` is `blocker`, `major` or `minor`; blocker and major send work `back_to`. A finding sent back to a `for_each` step names its piece of work as `item`. `data` is anything later steps should have. When a step is done, the runner prints the first two lines of its `summary` in the developer's terminal, so a summary leads with what it did. People write YAML (workflows, config, eval cases); what steps pass between them is JSON (ARCHITECTURE.md §4).

Agents don't stop to ask questions. They put each one in their document's *Open questions* with a proposed answer, list its first line in `questions` too, and carry on. The developer answers them at a human step, where the comment and the terminal quote the *Open questions* of each document that asks something, as written there (the file its step's `template` names), so the developer reads the same words on the PR and in the file. A writer whose step has no template has its `questions` listed instead, written in full, and the developer answers on the PR.

### How steps pass information

Steps share two things, and nothing else:

1. **Files in git.** The main channel. A writer leaves `changes/<id>/spec.md`, and the steps after it read it. Code is files too. The change folder doesn't reach the main branch: the run's last commit removes it, unless documents are all the change made. So a document that must outlive a change with code in it, such as an API contract, goes in the repo's own folders, such as `docs/`.
2. **The step output.** The runner uses `findings` (blocker and major ones go `back_to`) and `questions` (shown at the next human step), and tells each later agent the whole record of each step it needs.

`data` is a loose map with no schema. Whoever writes it documents its keys in its own file: an agent in its prompt, a script in its header. Later agents get it in their prompt, and scripts in `$JUNGLE_IN`.

### What every step is told

The runner builds each agent's prompt from: the change folder and its intent; for a piece of work, the piece's text (also in `.jungle/out/item.md`); the record of each step it needs; the template, to be written to `changes/<id>/<the template's file name>`, or, for an agent that only reads, as its rubric; where the wiki is, if the org repo has page folders, and to cite the pages it relies on by their path, such as `[payments](services/payments.md)`; the step's `check`, with the repo's `paths` and test command; the skills to use; the step output and the rule for questions; and on a rerun, why it's running again and a line per earlier round.

### Items for `for_each`

An item is a heading that starts with its ID, a capital letter or letters and a number. Its text runs to the next heading of the same level. Items run in file order, so write them in the order they should be built.

```markdown
### W2: partial refunds
- AC-3: a partial refund settles in the original currency
```

Before adding a field, apply the test in ARCHITECTURE.md §4: the runner must need to see it, it must be plain data with a fixed meaning, and a `run` step mustn't already cover it.

`jungle check` rejects unknown fields, names that don't exist, `needs` that wait on each other in a cycle, a `back_to` that isn't upstream or doesn't name a single agent or a `workflow` step (a human step's must name a single agent), a human step without `back_to`, `for_each` anywhere but a `workflow` step, a `check` or `back_to` on a `workflow` step, a writer's template without an `Open questions` heading (a critic's template is its rubric, and needs none), and a workflow that calls itself. It fails a folder workflow whose `diagram.md` isn't what `--mermaid` would write. It prints the graph with a number per wave of steps that wait on the same things (the runner still takes them one at a time), and a note for each human step whose `back_to` writer fills in no template, since its questions are then only a list on the PR:

```
  1. tests: test_writer  [check]
  2. code: coder  [check]
  3. review: reviewer  [back to code]
```

`jungle gate --only <dir>... --expect pass|fail [--test-cmd …]` is the check for code steps. It fails if the step changed files outside `--only` (the run record doesn't count), or if the test suite didn't end as expected. `--except <dir>...` instead, or as well, names folders the step may not change, such as `--except tests` for a step that may change anything else; what `.gitignore` names, such as `.env` or `node_modules/`, is never in a step's change anyway. `--only tests` means the repo's `paths.tests`, and the test command defaults to its `test_cmd`. It goes by the test command's exit code, so it works with any language's tools, and doesn't read the output: with `--expect fail`, the step must have changed something and the run must fail, for whatever reason. Anything stricter is the workflow's (*Workflows that write code*). Passing, it prints the test run. After a stop, the runner sets `JUNGLE_BASE`, so the check sees the step's whole change, the last attempt included. Only an agent's changes count against `--only`: an uncommitted file, or one the stopped attempt (up to `JUNGLE_HEAD`) changed that no one has committed to since. The developer's commits are theirs. Agents side by side share the step's checkout, so each one's check sees the others' changes too, finished or not: give a step that changes code and checks it one agent. A check never prompts. `paths` comes from the committed config, and the run's budget and rounds do too.

### Checks

A check is a command on a step, in the workflow, never in the agent: the same agent can be held to different checks in different workflows. The runner runs it after the step, in the change's worktree. Exit 0 passes. Anything else runs the step again, with the command's output as the failure report, until `rounds` runs out and the run stops. Use the first of these that does the job:

1. nothing: the step output and, for a writer with a `template`, the template check run anyway;
2. `jungle gate`, for what a code step changed and how the tests end;
3. a tool the repo already has: its linter, type checker or test runner;
4. a script beside the workflow.

### Workflows that write code

jungle-code ships none, because how code is tested and reviewed is the org's own. Work it out with the org: its languages and test tools, what the tools print when a test fails or doesn't compile, and how strict it wants to be. Read a repo or two before you ask.

- **One workflow serves every repo.** Never name a test tool in the YAML. `jungle gate` takes the command and the folders from each repo's `test_cmd` and `paths`.
- **Tests and code are separate steps, by separate agents,** each held to its scope, so the agent that writes the code can't weaken the tests.
- **Be as strict as the org's tools allow.** The gate knows only what changed and the exit code: `--expect fail` passes on any failure, a broken build included. What else the org wants held, such as that the new tests are the ones that failed, or that each acceptance criterion has a test, goes in a check script beside the workflow, which runs `jungle gate` first. Read the report the tool writes (JUnit XML, from Maven, Gradle or pytest) rather than what it prints, and delete the old reports before the gate runs: a build that doesn't compile leaves the last run's behind.
- **In a compiled language, a good new test often doesn't compile,** because it calls code nobody has written yet, and then there's no report. Accept compile errors that are all in files the step changed and about something missing, such as Java's `cannot find symbol`; reject any other, such as a syntax error.
- **Try the script before you finish,** on a test that passes, one that fails, one that calls a method that doesn't exist, and one with a syntax error.
- **Send each failure to a step that can fix it.** A step has one `back_to`, so review the tests and the code in separate steps:

| What fails | Where it goes |
|---|---|
| a step's own `check` | the same step runs again with the report. Add nothing for it |
| the tests: one is missing, weak or wrong | a review of the tests, `back_to` the tests step, before any code is written. After that, nothing may change them |
| the code | a review of the code, `back_to` the code step |
| a finished piece misses a criterion | a later step, `back_to` the `workflow` step: the piece starts again at its tests step |
| the code step finds that a test is wrong | it can't edit it: its prompt says to report it, its check keeps failing, and the run stops for the developer |

```yaml
steps:
  - {id: tests, agent: test_writer, check: jungle gate --only tests --expect fail}
  - {id: tests_review, agent: reviewer, needs: [tests], back_to: tests}
  - {id: code, agent: coder, needs: [tests, tests_review], check: jungle gate --except tests --expect pass}
  - {id: code_review, agent: reviewer, needs: [tests, code], back_to: code}
```

Start from this and change what the org does differently: some want no test review for small changes, or a linter in the code step's check.

### Scripts

A `run` step or a `check` can call a script that ships with the workflow, in the workflow's own folder. Start from [script_template.py](script_template.py) and call it as `python3 "$JUNGLE_WORKFLOW_DIR/<name>.py"`.

The contract every script can rely on:

| | |
|---|---|
| Where it runs | the change's worktree, as the current directory |
| Its report | its output: the last 4,000 characters reach the agent on its next round. Write each problem as what to fix. |
| Its result | its exit code: 0 passes |
| Its rules | it never prompts, never commits (the runner does), changes nothing outside the worktree, and uses the standard library only, so any `python3` runs it |

What the runner gives it:

| Variable or file | What it is |
|---|---|
| `JUNGLE_CHANGE` | the change's ID |
| `JUNGLE_CHANGE_DIR` | `changes/<id>`, with `intent.md` and the documents the steps wrote |
| `JUNGLE_STEP` | the step's path, such as `spec`, or `build/W1/red` inside a `for_each` |
| `JUNGLE_WORKFLOW_DIR` | the running workflow's folder, for the files shipped beside it |
| `JUNGLE_IN` | `.jungle/out/`, with the record of each step before it as `<step path>.json`, and `item.md`, the piece of work when a `for_each` runs one |
| `JUNGLE_OUT` | where it may write its own step output, as JSON. Its `findings` and `data` count as an agent's would, and for a `run` step it is the step's record. |
| `JUNGLE_BASE` | the commit before the step; after a stop, the commit before the stopped step |
| `JUNGLE_HEAD` | after a stop: the stopped attempt's last commit |

A failed `run` step with a `back_to` sends its findings there, or its report as one blocker if it wrote no record. Without a `back_to`, it stops the run, because running a command again won't change its result.

## Config: `jungle.yaml`, the org config and `.jungle/config.yaml`

Three layers, each over the one before: `jungle.yaml` in jungle-code, the engine's defaults; the org config, the org repo's `.jungle/config.yaml`; and the repo's own `.jungle/config.yaml`. Maps merge one level deep. In the org repo the last two are the same file.

| Key | Default | Meaning |
|---|---|---|
| `harness` | `claude` | the adapter that runs agents |
| `tiers` | `{claude: {fast: claude-haiku-5-5, balanced: claude-sonnet-5-6, deep: claude-opus-5-6}}` | the model ID for each tier, per harness. Opus 5.6 needs 30-day data retention, so an org with zero data retention sets `deep` to `claude-opus-5-5` in its org config, unless Anthropic has authorised it; it lists all three tiers, because its `claude` map replaces this one whole. |
| `model` | `auto` | the model for every agent in `jungle run`: a tier or an exact model ID, over the step's and the agent's own. `auto` leaves each agent its own. `--model MODEL` overrides it for a run, and `--model auto` undoes it. `jungle design` ignores it. |
| `rounds` | 3 | how often a step runs before the developer steps in |
| `budget_usd` | `{change: 40}` | a change's run stops once its record has spent this |
| `test_cmd` | none | what `jungle gate` runs without `--test-cmd`. With neither, the gate fails and says so. |
| `setup_cmd` | none | makes a fresh worktree able to run the tests, such as `npm ci`: a worktree has only committed files, so no `.env`, `node_modules` or `.venv`. The runner runs it in the worktree, outside the agent's sandbox, at every start and resume, before any agent, with `JUNGLE_CHANGE` set, so it must be quick and safe to repeat. If it fails, the run stops with its output. A dependency an agent adds mid-run isn't installed until the next start, unless `test_cmd` does it, as Maven and `uv run` do. |
| `paths` | `{src: src, tests: tests}` | what `--only src` and `--only tests` mean |
| `pack` | none | the org repo, which holds the pack and the wiki: a path from the repo's root (`~` allowed, `.` in the org repo), or a git URL, cloned into `~/.jungle/cache/<name>`. `jungle run` and `jungle sync` fast-forward the clone, and carry on with it as it was if they can't (offline). `$JUNGLE_PACK` overrides it. It's read only from the repo's own config. |
| `engine` | none | in the org config: the oldest jungle-code the org repo needs, quoted, such as `"0.2.0"`. An older engine warns at `jungle run`'s start, naming the command that installs that version (`uv tool install --force` from the tag `v<engine>`, for a tagged install), and carries on. |
| `repos` | `[]` | in the org config: the repos the wiki's workflows read across, as git URLs, such as `git@github.com:<org>/product.git`. `jungle sync` keeps clones of them in `~/.jungle/cache/`. |
| `skills` | `{}` | skills pinned from other repos, by name: `{repo, path, commit, license}` (*Skills*, below). A repo's own pin of a name replaces the org's. |

## Templates: `templates/<path>`

A template is the skeleton of the document an agent step writes, with its headings and a line under each saying what goes there. It lets one agent write different documents: `prd_writer` fills in a PRD, an OpenSpec delta or a spec-kit spec, depending on the step. A template borrowed from another project keeps its licence notice and the upstream commit beside it.

**Sections and word caps.** Every heading in a template is required, except the `#` title: the document must have it, with the same text and level. A heading comment caps the words under that heading, its subsections included. On the title, it caps the whole document:

```markdown
# Spec <!-- 600 words -->
## Problem <!-- 80 words -->
What's wrong today, for whom, with evidence from the code or the wiki.
## Open questions
Each question, with a proposed answer.
```

Words don't include comments or marks such as `#` and `-`, and headings inside code blocks don't count. Put a heading in a template only if every document needs it. When an agent that writes (`tools: write`) finishes a step with a `template`, the runner checks `changes/<id>/<the template's file name>` against it. If the document doesn't fit, the step runs again with what's wrong, as for a failed `check`. `jungle check <doc> --template <name>` runs the same check by hand, or in an eval case.

**Frontmatter.** A template that starts with YAML frontmatter, as the wiki page templates in `templates/wiki/` do, names the keys every document from it must have, each with a value (`[]` counts). The values in the template are notes on what goes there, and its sections are the only ones a page may have at their levels. `jungle check <page> --template wiki/service.md` checks a page's keys, sections and caps; architects check their standards with `--template wiki/standard.md`.

**Rubrics.** For an agent that only reads, such as the `critic`, the step's template is its rubric: the points it judges the work by. It writes no document. A rubric is a heading and a list of points, and nothing checks its shape. The `critic` checks the work against the wiki and cites the pages whatever its rubric, so a rubric leaves that out. The designer puts a critic step in every workflow unless the request says otherwise.

## Skills

A skill is an Agent Skills folder with a `SKILL.md`. An agent or step names it, and the runner copies it into the harness's skills folder for the step. It comes from the first of:

1. a layer's `skills/<name>/`, for the org's own skills;
2. a pin under `skills:` in config, for someone else's: the repo it comes from, its folder there, the commit, and its licence (an SPDX ID such as `MIT`, from the repo's `LICENSE`):

```yaml
# the org config, .jungle/config.yaml in the org repo
skills:
  writing-plans: {repo: https://github.com/obra/superpowers, path: skills/writing-plans, commit: 22f0b463e7a5e579904dd6211a520321035526f7, license: MIT}
```

Pin rather than copy. The runner clones the repo at the commit into `~/.jungle/cache/skills/` the first time a step uses the skill, or at `jungle sync`, and uses that clone from then on, offline too. Updating a skill is a PR that changes its commit. `jungle check` fails a pin that lacks any of the four keys. A copied skill with an `UPSTREAM.md` beside it becomes a pin by moving its repo, folder, commit and licence into config and deleting the copy.

## Eval cases: `evals/<agent>/<case>.yaml`

A case freezes an agent's inputs and says what counts as a pass. Every new agent gets two or three. `jungle eval` runs them from Phase 2; until then, people read them.

```yaml
agent: planner
repo: seeonee/product@a1b2c3                     # where the case runs: owner/name@commit
inputs: {prd.md: cases/partial-refunds/prd.md}   # files the agent is given, from evals/<agent>/
checks:
  - run: grep -q '^## Open questions' plan.md   # a command that must exit 0
  - ask: Does the plan raise or answer whether partial refunds settle in the original currency?
```

| Field | Meaning |
|---|---|
| `agent` | the agent under test |
| `repo` | the repo and commit it runs in; `jungle-code@<commit>` for the designer |
| `inputs` | a file name for each input, mapped to a file under `evals/<agent>/`. They go in the change folder before the run. The designer's input is `request.md`, the request. |
| `checks` | each one is `run:`, a command that must exit 0, or `ask:`, a yes-or-no question a model answers about the result. Prefer `run:`. |

## Not yet

These are in ARCHITECTURE.md, at the root of jungle-code, but don't run yet. `budget_usd` and `max_turns` cap headless runs only; an interactive session, such as `jungle design` or a human step, has no cap. `jungle check` rejects the `harness` and `mcp` fields. There's no `wiki-tidy` yet.
