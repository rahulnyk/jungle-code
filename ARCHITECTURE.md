# Jungle Code — Architecture

_Status: proposal · 2026-11-26, revised 2026-11-27 · The revision makes loops and fan-out part of every workflow, gives every step one output, and replaces approvals with a single interactive review (§4). Building the runner settled how rounds count, and made pieces of work run one after another on the change's own branch, with one PR per change (§4). Builds on [DESIGN.md](DESIGN.md). Its decisions on PRD drafting, escapes and the wiki still hold, except that there are no approvers: the developer answers every open question. This replaces its approvals, the close command each developer had to run, and its "Pipeline changes" and "Order of work" sections._

Jungle Code takes a change from an intent to merged code and updated knowledge. Agents run in whichever coding harness is configured, such as Claude Code, Codex or Gemini CLI. Each step leaves a file in git. One developer drives each change and answers the questions agents raise. Every run feeds a loop that improves the agents, and evals measure each improvement.

## 1. The shape

```mermaid
flowchart LR
    subgraph change["A change, in its target repo"]
        direction TB
        I["intent.md<br>person · ticket · alert"] --> T["triage<br>picks a workflow"]
        T --> P["prd.md<br>prd_writer ⇄ spec_reviewer"]
        P -->|developer answers questions| PL["plan.md<br>planner"]
        PL -->|developer checks plan| B["build<br>red → green → review"]
        B --> PR["PR: code, change folder,<br>run records"]
        PR -->|code owner merges| M[("target repo")]
    end
    subgraph batch["Scheduled, across the repos in jungle.yaml"]
        direction TB
        CP["compile<br>librarian"] -->|senior merges batch| W[("wiki")]
        IM["improve<br>coach"] -->|"PR with eval diff<br>owner merges"| CFG["agents · skills<br>workflows · AGENTS.md"]
    end
    change -->|merged changes and run records| batch
    batch -.->|"wiki read by every step;<br>improved agents"| change
```

Seven parts, each small and replaceable:

| Part | What it is | Borrowed from | What we build |
|---|---|---|---|
| **Workflows** | YAML: steps with bounded loops and fan-out | GitHub Actions' `needs`; Archon's rule for new fields; OpenSpec's change folders; the playbook's "every stage commits an artifact" | a loader and `jungle check` |
| **Agents** | `agents/<name>.md`: frontmatter and a prompt | Claude Code's subagent file format | nothing |
| **Skills** | Agent Skills (`SKILL.md`), pinned | the agentskills.io standard; mattpocock/skills and any other source | a lockfile and a folder copy |
| **Harness adapters** | one function per harness | spec-kit's integration adapters | about 40 lines each |
| **Orchestrator** (Akela) | runs steps, loops, pieces of work, checks, budgets, the ledger | v0.1's `pipeline.py`; Python's `graphlib` | the runner, `pipeline.py` |
| **Knowledge** (the Law) | typed OKF wiki: seed, compile, tidy | DESIGN.md; KnowledgeX's check-up; OpenSpec's "don't back-fill" | three librarian modes |
| **Learning** | run records → coach → PRs with eval results | the playbook ("twice → CLAUDE.md", "every incident becomes an eval"); mattpocock's `retro` | the coach and an eval runner |

## 2. Principles and where each is met

| # | Principle | Mechanism | § |
|---|---|---|---|
| 1 | Brownfield first | The wiki is seeded thin. A PRD's "today" section cites the code. Changes are deltas. Test commands and paths are set per repo. Evals are mined from git history. | 3, 10, 12 |
| 2 | Model choice | Model tiers per harness. Each agent has a default tier, and a step can override it. A failed check retries on the next tier up. The coach recommends tier changes from evals. | 7 |
| 3 | Cost per implementation | One ledger line per step attempt, committed with the change; `jungle cost` across repos, budgets, and a cost line on the PR | 7, 13 |
| 4 | Self-improvement | Run records go to the coach, which opens PRs | 11 |
| 5 | Evals for every agent | One suite per agent, run through the production code path, baseline against candidate on every config PR | 12 |
| 6 | Minimum overhead | One command moves a change on. State lives in files and git. Few automatic checks. No approvers: at a human step the run opens a session with the developer, and it stops only when it can't go on. | 4, 9 |
| 7 | Human in the loop | The developer answers the spec's open questions in one interactive session, and checks the plan before build. Existing PR review and the wiki batch do the rest. | 4, 9 |
| 8 | Knowledge repository | Seed, compile (scheduled, across repos) and tidy | 10 |
| 9 | Skills, MCP servers and models per step | Agent frontmatter, step overrides, `skills.lock` as the allowlist | 5, 6 |
| 10 | No corner-case policing | Checks only where a mistake is costly; human judgement covers the rest | 9 |
| 11 | Borrow max, build min | See the table above | 1 |
| 12 | Workflows from existing agents; agents that propose agents | A workflow is YAML over the agent library. The coach proposes new agents and workflows from evidence, and `jungle design` helps you write them by hand. | 4, 11 |
| — | Any coding harness | Outputs are files, checks run outside the harness, and adapters translate skills and MCP config | 6, 8 |

## 3. A change, end to end

A change is a folder in the target repo, as in OpenSpec and DESIGN.md:

```
changes/<id>/
  intent.md       # the originator, in any tool (or a script, for alerts)
  prd.md          # prd_writer
  plan.md         # planner, design included
  runs/           # run records, one file per run (§13)
```

The files between the intent and the plan depend on the workflow (§4). For example, OpenSpec-style changes have `proposal.md` and `specs.md` where this folder has `prd.md`.

Change folders stay where they are after merge, as the record. Nothing moves them to an archive, since that would cost another commit in the target repo.

- **IDs and branches.** The change ID is the folder name: a ticket key such as `PAY-412`, or a slug of the task for `jungle run "<task>"`. The branch is `jungle/<id>`, pushed whenever a run stops, so anyone can fetch it and continue with `jungle run <id>`. Nothing assigns IDs centrally; if two people pick the same slug, git says so on push.
- **One worktree per change.** The run works in `~/.jungle/worktrees/<repo>/<id>`, or in whichever checkout already has the branch. It prints the path whenever it stops, so the developer knows where to edit. At start it fetches the branch and fast-forwards; if the branch has diverged from origin's, it stops.
- **Brownfield by default.** Every step reads the target repo's `AGENTS.md`, the relevant wiki pages and the code. `AGENTS.md` is the repo's conventions file, the harness-neutral version of `CLAUDE.md`, not an agent definition. The PRD's *How it works today* section cites code; when the wiki and code disagree, the code wins. The plan names the files that change. Nothing is specified beyond what the change touches.
- **Questions don't stop the run.** An agent puts each question in its document's *Open questions* section, with a proposed answer, and carries on. The developer answers them together at a human step, asking whoever knows, and the writer folds the answers in (§4).
- **Intents come from anywhere**, including a person, a ticket or a monitoring alert (playbook Stage 6). The harness doesn't care who wrote `intent.md`.

## 4. Workflows

A workflow is a list of steps in YAML. Each step does one thing, and `needs` says what must finish first. The runner works out what's ready from the run record in git (§13), so a run can stop for a day and resume on any machine, with no database and no workflow engine.

**Steps.** A step is one of four types, set by which field it has:

| Field | The step | Done when |
|---|---|---|
| `agent` | runs an agent (§5). A list of agents runs them side by side on the same input, and their findings are merged. | the agent returns its output |
| `run` | runs a shell command | the command exits |
| `workflow` | runs another workflow | its last step is done |
| `human` | opens an interactive session with the developer; the text says what it's for | see *Human steps* below |

**Control fields.** There are four:

| Field | Meaning |
|---|---|
| `needs` | the IDs of steps that must be done first |
| `check` | a command run after the step. A non-zero exit runs the step again, with the command's output as the failure report. |
| `back_to` | a step with one agent, upstream of this one. Blocker or major findings in this step's output go to that step, which runs again. A human step must have one: it's the writer whose session it resumes. |
| `for_each` | a file in the change folder that lists items, such as the pieces of work in `plan.md`. The step, which must be a `workflow` step, runs its workflow once per item. |

Agent steps can also take `template`, `skills` and `model`. These say what the agent is given, not how the run flows. Round limits, budgets and model tiers live in config (§7), not in steps.

**One rule makes loops work:** when a step runs again, every step that needs it runs again too. So a critic's findings send work back to the writer, the writer revises, and the critic, which needs the writer, reviews again. `rounds` in config (default 3) caps the loop.
- **A round is one run of a step,** whatever sent it back: its `check`, an output that failed, or a `back_to`. So `rounds: 3` means at most three runs, counted per step and piece.
- **A fresh count starts** when the step runs only because a step it needs ran again, and when the developer steps in: a human step that changed files, or `jungle run` after a stop.
- **Findings still open after the last round** leave the step done. They travel forward to the next human step, which they reopen as new questions do, or into the PR description.
- **A `check` that still fails after the last round,** or an output that still fails, stops the run for the developer, because the output isn't usable. The next `jungle run` first runs that step's check on whatever the developer changed. If it passes, the step is done. If not, the step runs again with fresh rounds and the developer's changes in its report.

```yaml
# workflows/spec.yaml: requirements, written and critiqued before the developer sees them
name: spec
steps:
  - id: prd
    agent: prd_writer
    template: prd.md
  - id: critique
    agent: spec_reviewer
    needs: [prd]
    back_to: prd          # back and forth until no blockers
  - id: review
    human: Read prd.md and answer its open questions.
    needs: [critique]
    back_to: prd          # the session resumes the writer's; changes go round the loop again
```

```yaml
# workflows/tdd.yaml: one piece of work, red → green → review
name: tdd
steps:
  - id: red
    agent: dev_red
    check: jungle gate --only tests --expect fail
  - id: green
    agent: dev_green
    needs: [red]
    check: jungle gate --only src --expect pass
  - id: review
    agent: [reviewer, security]      # security is optional (§5)
    needs: [red, green]
    back_to: green
```

```yaml
# workflows/openspec-tdd.yaml: lean and delta-first, after OpenSpec
name: openspec-tdd
steps:
  - id: proposal
    agent: prd_writer
    template: openspec/proposal.md     # why, what changes, impact
  - id: specs
    agent: prd_writer
    needs: [proposal]
    template: openspec/spec-delta.md   # ADDED / MODIFIED / REMOVED requirements, scenarios numbered AC-n
  - id: critique
    agent: spec_reviewer
    needs: [specs]
    back_to: specs
  - id: review
    human: Read proposal.md and specs.md, and answer their open questions.
    needs: [critique]
    back_to: specs
  - id: plan
    agent: planner
    needs: [review]
    template: openspec/plan.md         # design and pieces of work in one file
    skills: [codebase-design]
    model: deep
  - id: check-plan
    human: Read plan.md before the build starts.
    needs: [plan]
    back_to: plan
  - id: build
    workflow: tdd
    needs: [check-plan]
    for_each: plan.md                  # one tdd run per piece, one after another, on the change's branch
```

**Human steps.** When a run reaches one, the runner opens an interactive session in the developer's harness that **resumes the session of the `back_to` step**, the agent that wrote the document. It shows the step's text and what's open: the open questions and the blocker and major findings of the steps before it. The developer talks them through with the agent that wrote the document: "why did you propose X?", "no, do Y". The agent edits the document as they go. Ending the session is the approval:
- **If the files changed,** they're committed as the developer's, and the writer runs once more, headless, resuming the same session, with the developer's diff as its report. It folds the changes into the rest of the document and writes its step output. That run is its next round, with a fresh count, so the steps that need the writer run again. Here that means the critic checks the result, and the run comes back to the human step.
- **If nothing changed,** the step is done and the run moves on. Proposed answers left in place stand. A session that ends with an error and changes nothing, such as one that can't open, isn't an approval: the run stops, and the next `jungle run` opens it again.
- **When the run comes back to a human step,** it opens a session again only if something new is open. Usually the developer answers once and isn't needed again.

When there's no terminal, as in CI or a run in the background, the run stops at the human step instead and prints where its worktree is. The developer then runs `jungle run <id>`, which opens the session. They can also edit the files by hand and run `jungle run <id> --no-chat`. The changes since the run stopped then go `back_to` the writer as above, and no changes means approved. `--no-chat` means there's no terminal for the rest of that run, so a later human step stops it again. Either way, the developer's edits are ordinary commits, and they become learning data (§11).

**Questions don't stop the run.** An agent that needs a person's answer writes the question into its document's *Open questions* section, with a proposed answer, and carries on. Every agent also lists the questions still open in its output's `questions`, so the runner never parses a document: they show up at the next human step or in the PR description. A step stops the run at once only when it can't go on at all (`status: needs_input`), for example when it can't reach a system it needs.

**The step output.** Every step, of every type, returns the same record:

```yaml
status: done | failed | needs_input
summary: what I did, in a few lines
files: [what I wrote or changed]
findings: [{severity: blocker | major | minor, file, issue, fix}]
questions: []
data: {}       # anything later steps should have; stored and passed on, never read by the runner
```

- **Where it comes from:**
  - an agent writes it to `.jungle/out/<step>.<agent>.yaml` in its worktree (§8), so agents side by side never share a file. A step inside a called workflow uses its path, such as `build.W2.red.dev_red.yaml`. The runner deletes the file before each attempt, and a missing or invalid file is a failed attempt. A `tools: read` agent may write this file and nothing else. The runner lists `.jungle/out/` in `.git/info/exclude`, as it does for skills (§6), so outputs never reach a commit or trip a `check`. It's `.jungle/out/` rather than `.jungle/`, because git keeps one exclude file for the checkout and all its worktrees, and the repo's own `.jungle/config.yaml` must stay visible;
  - a command's exit code gives the status, and on failure the end of its output becomes a blocker finding;
  - a human step's output is the files the developer's session or hand edits changed, whoever typed them.
- **What a step is told:** the runner builds every agent's prompt the same way: the change folder and its intent; for a piece of work, the piece's text; the `summary` and `files` of each step it `needs`, so it doesn't spend tokens finding out what came before (it opens the files itself); the template and where to write it, `changes/<id>/<the template's file name>`; the `check` command, with the repo's `paths` and test command; the skills to use; the step output to write and the rule for questions; and on a rerun, the failure report.
- **No other shared state:** there are no workflow variables, and no store every step can write. Anything bigger than `data` goes in a file in the change folder.

**Reruns carry context.** Whenever a step runs again, through a `check`, a `back_to` or a developer's changes, it gets two things:
1. **The failure report:** the output that sent it back, the round ("round 2 of 3"), and one line for each earlier round, so it doesn't swing between two fixes.
2. **Its own last session, resumed,** so it keeps its reasoning and doesn't rediscover the code (§8).

The report is always sent, and resuming is the saving. When resuming isn't possible, for example on another machine, the step starts fresh with the report. Sessions are keyed by step, piece and agent, so sending piece W2 back to green resumes W2's green session. A step that runs again only because a step it needs did also resumes its session, with a line saying its inputs changed.

**Pieces of work, and agents side by side.** A run does one thing at a time, which keeps branching and process to a minimum:
- **Steps** run one at a time, in `needs` order, in the change's own worktree, and the runner commits each one's files.
- **`for_each`** goes on a `workflow` step. Each item runs the workflow on its own, one after another, on the change's branch, in the order the items' `after:` lines set (file order otherwise). A later piece sees the earlier pieces' code. The record names each item's steps `<step>/<item>/<child>`, such as `build/W2/green`. The change still ends in one PR.
- **Items** are headings that start with the item's ID, such as `### W2: partial refunds`. An item's text runs to the next heading of its level, and an `after: W1` line in it orders it after W1. The planner writes them this way, and the developer can correct the order when they check the plan.
- **A list of agents** reads the same input side by side. Their findings merge, each tagged with the agent that found it, and a blocker from any of them sends the work back. Only an agent whose own output failed runs again.
- **Inside an agent,** it may use its harness's own subagents.

Separate changes are separate runs, and can run at the same time.

- **Templates make agents reusable.** A step's `template` is the skeleton its agent fills in, as in OpenSpec's schemas. So `prd_writer` writes a PRD, an OpenSpec delta or a spec-kit spec, depending on the step. Templates live in jungle-code's `templates/`.
- **Shipped workflows:** `openspec-tdd` (above) and `speckit-tdd`, compared in §16, plus `spec` and `tdd` on their own. `jungle run "<task>"` starts a change named after the task and runs `tdd` on it, as v0.1 did.
- **Choosing one:** `triage` picks a workflow from the intent, and `--workflow` overrides it. Triage picks from existing workflows; it never invents one at run time. Until triage exists (Phase 2), a new change runs `--workflow`, or `tdd`. The record names the workflow, so a change keeps it.
- **New workflows** are written by hand (`jungle design` helps), or proposed by the coach from existing agents (§11). Either way they land as a PR like any other config change.

**What the runner does for each step:**
1. Resolve the config: step overrides, then the agent file, then repo config, then harness defaults.
2. Work in the change's worktree. For a piece of work, write its text to `.jungle/out/item.md`, where the agent and `jungle gate` find it.
3. Copy the agent's skills and MCP config into the worktree, kept out of git (§6).
4. Build the prompt (above).
5. Write a `started` line to the run record, then call the harness adapter, resuming the step's last session if it has one.
6. Read the step output, then run the `check`.
7. Add the result to the run record, and commit it with the step's files as `agent-harness`. A failed attempt commits only its record line, and leaves its files for the next attempt to fix.
8. Decide what comes next: a rerun, a `back_to`, a human step, or the next step. Whenever the run stops or finishes, push the branch. When the workflow finishes, open the change's PR with `gh`, with what's still open and one cost line in its description.

**State.** The runner keeps an in-memory copy of the run record (§13), and nothing else.
- **At start,** `jungle run` reads the record and rebuilds which steps are done, with each one's last output, round, session ID and cost.
- **Lines are facts,** never decisions. Before each step the runner works out from the record alone what runs next: a step is done when its latest result passed and is newer than the latest result of every step it needs.
- **During the run,** it writes each change to the record first, then to memory.
- **What a crash loses:** at most the step that was running.

**No approvers.** When a run stops, the developer reads what's there, edits any file they want, and runs `jungle run <id>`. Sign-off happens where it already does: code review on the PR.

**Interruptions.** A run is a process on a laptop, so it can be put to sleep or killed.
- **Sleep:** while a run is going, `jungle run` keeps the Mac awake with macOS's own `caffeinate -i -w <pid>` (`systemd-inhibit` on Linux). Closing the lid still sleeps it. After a short sleep, the harness retries its dropped API call and the step carries on.
- **Interrupted steps:** a `started` line with no result after it means the step never finished, because the laptop slept too long or the process died. The next `jungle run <id>` moves that step's uncommitted leftovers to a `git stash`, so nothing the developer had there is lost, and reruns the step, resuming its session if it can. An interrupted human session keeps its edits and opens again. With no interrupted step, any uncommitted changes are the developer's. They're committed as theirs, unless the run stopped at a step that reruns for the developer: then that step's first check sees them first (see *Stops*). Finished steps are already committed, so they never rerun.
- **Stops:** at a stop the runner commits the last attempt as it was, unchecked, so whatever the developer changes after it is theirs alone. When the run continues, the stopped step's check looks at everything since the step began (`JUNGLE_BASE`), the last attempt included. Its first check runs before the developer's changes are committed (`JUNGLE_STOP`), and `jungle gate` asks the developer about each uncommitted file outside the step's scope: commit it as their own change, or not. Ctrl-C at the question is no. Yes makes it part of the step's change, tested and committed like any other. With no, or no answer, the developer's changes to those files go to a `git stash` (`jungle: your changes to …, set aside`), untested and uncommitted, and the run goes on with the committed versions: whatever the run itself does to them is tracked and tested as usual. Nothing puts the stash back by itself. `jungle run` lists it each time it ends, and `git stash apply <sha>` brings it back, merging with what the run changed. If the gate can't settle the developer's changes, it exits 3, and the run stops with nothing committed. Outside the scope, a file counts against the step if it has an uncommitted change, or if the stopped attempt changed it (`JUNGLE_HEAD` is where that attempt ended) and no one has committed to it since. If the stopped step reruns without that first check, say because a step it needs ran again, what's uncommitted is committed as the developer's. A stop before anything ran since the last one commits nothing. A step that hadn't run when the run stopped still runs once, even if its check already passes.
- **One run per change:** the run holds a lock on a file in git's common directory (`.git/jungle/<id>.lock`), which the operating system releases when the process ends, however it ends. A second `jungle run` on the same change refuses, naming the process that has it.
- **Cost:** an interrupted step never reports its cost, so the ledger slightly undercounts. Its `started` line still shows it happened.
- **Long unattended runs belong off the laptop.** A change's state is all in git, so the same `jungle run <id>` can continue it in a GitHub Actions job or on a cloud machine.

**The runner's limits.** The runner is a small loop on Python's `graphlib`, not a workflow engine. It does six things:
1. rebuild its state from the run record;
2. find the next step, including `for_each` items in their `after:` order;
3. run it, with a list of agents side by side;
4. check, record and commit each one;
5. send work back through `check`, `back_to` and human steps, within the round limit;
6. open a session at a human step, or stop there if there's no terminal; stop at a check that keeps failing, the budget, or `needs_input`.

It never gets any of these:
- conditions or expressions in YAML;
- loops without a round limit;
- steps created at run time;
- timers or schedules, which cron and CI handle;
- signals from outside, since the developer runs `jungle run`;
- state outside git;
- workers on other machines.

**Adding a field.** A new workflow field must pass Archon's three questions, from its workflow-language constitution:
1. Does the runner need to see it to manage the run?
2. Is it plain data with a fixed meaning, rather than something to evaluate?
3. Could a `run` step already do it? If so, the field has to earn its place.

Two signs mean it's time to look again at a library (§17):
- **Starting with Apache Burr:** a field needs an expression, or the runner's loop (`Runner` and `Record` in `pipeline.py`) passes about 500 lines.
- **A durable executor, such as DBOS on Postgres or Temporal:** runs must move off laptops, with workers that outlive them.

## 5. Agents

One Markdown file per agent, in the same format as a Claude Code subagent:

```markdown
---
name: planner
description: Writes plan.md, design included, from prd.md, grounded in the code.
model: deep           # a tier or an exact model ID
tools: write          # read | write
skills: [to-tickets]
mcp: []               # MCP servers this agent may use (§6)
budget_usd: 3
# harness: codex      # optional; the default comes from config
---
You are the planner. ...
```

| Agent | Character | Does | Default tier |
|---|---|---|---|
| `designer` | Tha, First of the Elephants, who made the Jungle | Creates agents, workflows and templates on request, reusing existing ones first (`jungle design`) | deep |
| `triage` | Chil | Picks the workflow for an intent | fast |
| `prd_writer` | Raksha | Writes the requirements file the step's template asks for, checking claims against the code and wiki | deep |
| `planner` | Bagheera | Writes `plan.md` with the design and pieces of work, and flags dependency changes for the PR description | deep |
| `spec_reviewer` | Mang the bat | Critiques requirements and plans in a loop with their writer: gaps, contradictions, criteria that can't be tested, and an `AC-n` with no task (spec-kit's analyze) | balanced |
| `architect` | Hathi | Checks plans that change the dependency graph against `standards/` (optional) | balanced |
| `dev_red`, `dev_green` | Mowgli | Write failing tests, then make them pass | balanced, deep |
| `reviewer` | Rikki | Checks the diff against the plan; looks for bugs | balanced |
| `security` | Kaa | Probes for vulnerabilities (optional) | balanced |
| `librarian` | Baloo | Seeds, compiles into and tidies the wiki | balanced |
| `coach` | Kotick, the White Seal | Learns from runs; proposes changes, evals, new agents and workflows | deep |

Akela, the orchestrator, is code, not an agent.

**Agents live in jungle-code,** shared by every target repo, so lessons and evals build up in one place. A repo adapts them through its `AGENTS.md`, and rarely needs more. When it does, it can override an agent by name in `.jungle/agents/` (§13).

## 6. Skills and MCP servers

Skills and MCP servers work the same way. They're declared once on an allowlist, named by each agent that needs them, and set up in the worktree for that agent's step only.

- **Format:** the Agent Skills standard, a folder with a `SKILL.md`. Claude Code, Codex and Gemini CLI all read it, each from its own folder.
- **Sources:** a skill is either a folder in jungle-code's `skills/` (our own) or a folder in any git repo, pinned to a commit. Pinning stops an upstream change from silently changing an agent and spoiling eval comparisons:

  ```yaml
  # skills.lock (jungle-code; a target repo may add its own in .jungle/)
  to-tickets:   {git: github.com/mattpocock/skills, path: skills/engineering/to-tickets, rev: 3f2a1c9}
  tdd:          {git: github.com/mattpocock/skills, path: skills/engineering/tdd, rev: 3f2a1c9}
  prd-template: {path: skills/prd-template}
  ```

- **The lock is the allowlist.** An agent that names a skill not in the lock fails before it runs. Adding or bumping a skill is a PR that the lock file's CODEOWNERS review, with an eval diff. Skills the target repo already commits (`.claude/skills/` and the like) are allowed, because that repo reviewed them.
- **Loaded per step.** Before a step, the orchestrator copies that agent's skills, from a local cache of each pinned repo, into the harness's skills folder in the worktree. It lists them in `.git/info/exclude` so they never reach a commit, and removes them after the step. Each agent sees only its own skills, plus the repo's.
- **No personal skills or settings.** Adapters start the harness without the developer's own skills, plugins and settings, so a run behaves the same on every laptop. Claude does this today with `setting_sources=["project"]`; check the other harnesses when their adapters are built.
- **Bound per agent, overridable per step.** The prompt names the skills to use. For a skill that only a user can invoke, the adapter adds its harness's invocation (`/name` in Claude Code, `$name` in Codex).
- **Suggested starting map** (mattpocock/skills; evals decide whether each one stays):

  | Step | Skill |
  |---|---|
  | Intent capture (interactive) | `grill-with-docs` |
  | PRD | `to-spec` |
  | Plan and pieces of work | `codebase-design`, `to-tickets` |
  | Red and green | `tdd` |
  | Bugfix red | `diagnosing-bugs` |
  | Review | `code-review` |
  | Coach | `retro` |

- **Interactive skills** such as the grilling ones need a person. They run only in interactive steps (`jungle new`, `jungle design`), where the adapter starts the harness's normal UI. In headless steps, questions go into the document's *Open questions* instead, and the developer answers them at a human step (§4).

**MCP servers** are declared once in config, in the shape every harness already uses:

```yaml
# jungle.yaml, or a repo's .jungle/config.yaml
mcp:
  github:
    url: https://api.githubcopilot.com/mcp/
    auth: {from: gh auth token}                       # reuses the developer's gh login
  atlassian:
    url: <an Atlassian MCP endpoint>
    auth: oauth                                       # browser login once; refreshed automatically
  confluence:
    command: npx
    args: [-y, <a Confluence MCP server>]
    auth: {ask: [CONFLUENCE_URL, CONFLUENCE_TOKEN]}   # asked once; passed to the server process
```

Config says how a server authenticates, never what the credentials are:

| `auth` | What the preflight does | Suits |
|---|---|---|
| `oauth` | The MCP standard login: opens the browser, stores the access and refresh tokens, and refreshes them when they expire | remote servers that support it |
| `{ask: [names]}` | Asks for each value once, with hidden input, and stores it | servers that take an API token |
| `{from: <command>}` | Runs the command for a fresh token on every run, storing nothing | reusing a CLI's login, such as `gh` |

A remote server gets its token as an `Authorization: Bearer` header. A local server gets its values as environment variables of its own process only.

- **Per agent:** an agent gets only the servers named in its `mcp:` field. The `prd_writer` might get Confluence and Jira; developer agents usually need none.
- **How harnesses use them:** MCP is a standard all three harnesses speak, and only the config format differs. The adapter translates the config for the step, as shown in §8. The agent then calls the server's tools like any other tool, and the adapter adds those tools to its allowed list.
- **Preflight.** `jungle run` starts with a preflight, and `jungle login` runs it on its own. For every MCP server that the workflow's agents name, it checks that a credential is stored and works, by connecting and listing tools. If not, it logs in right there: the browser for `oauth`, a hidden prompt for `ask`. It also checks that the harness is installed and logged in, and that the target repo is reachable. It fixes what it can and reports the rest in one line each, with the fix, as Bagheera's pre-flight does. Because it runs before any agent, a run never stops halfway for a login. If a token is revoked mid-run anyway, the step fails and the run stops; `jungle login <server>`, then `jungle run <id>`, continues it.
- **Credential store.** One file, `~/.jungle/credentials.json`, readable only by you (mode 600), like Claude Code's `~/.claude/.credentials.json`. There is one entry per server, shared by every repo on the laptop, and `jungle logout [<server>]` removes it. Credentials never go in a repo, a `.env` file or a run record. The model API key can live here too, which retires today's `.env`. An OS keychain can come later, behind the same read and write functions.
- **Handing credentials to the harness.** The adapter passes them for one step only. For the Agent SDK they stay in memory. For CLI harnesses, they go into the environment of the harness's own process, which the adapter sets and the developer never sees. Config files in the worktree refer to them by name (§8). Agents can reach only what the developer's own logins allow.
- **Borrowed:** the MCP Python SDK's OAuth client handles discovery, client registration, PKCE and refresh. We write the preflight loop and a small storage class that reads and writes the credentials file. In CI later, a bot identity gets short-lived, narrowly scoped tokens instead.
- **Allowlist:** only servers in config exist, and config changes are PRs.
- **Use a CLI when there is one.** If a good CLI exists, such as `gh`, an agent can run it in a shell. MCP is for systems without one.

## 7. Models and cost

**Tiers** keep workflows and agents independent of the harness:

```yaml
# jungle.yaml in jungle-code: team defaults; a repo's .jungle/config.yaml can override any key
harness: claude
tiers:
  claude: {fast: claude-haiku-5-5, balanced: claude-sonnet-5-5, deep: claude-opus-5-5}
  codex:  {fast: …, balanced: …, deep: …}
budget_usd: {change: 40}
rounds: 3                    # how often a step runs before the developer steps in (§4)
test_cmd: python -m pytest -q
paths: {src: src, tests: tests}
wiki: github.com/seeonee/wiki
repos:                       # where compile, improve and cost look
  - github.com/seeonee/product
  - github.com/seeonee/payments-service
```

```yaml
# .jungle/config.yaml in a target repo
test_cmd: python -m pytest -q
paths: {src: src, tests: tests}
```

**How a model is picked**, first match wins:
1. A `--model agent=…` flag.
2. The step's `model`.
3. The agent's `model`.
4. A step that fails its check retries once on the next tier up (when tiers arrive; until then agents name exact model IDs).

That's all the routing. The coach recommends tier changes when evals show a cheaper tier passing just as often (§11).

**The ledger.** Each step attempt adds one line to the run record in the change folder (§13):

```json
{"step":"plan","agent":"planner","round":1,"cause":"first","status":"done","output":{…},"check":null,"session":"…","change":"PAY-412","harness":"claude","model":"claude-opus-5-5","config":"a1b2c3","tokens":{"in":81200,"out":6100,"cached":64000},"usd":1.84,"secs":212}
```

- **Dollars:** Claude reports dollars directly. Codex and Gemini report tokens, which are priced from a pinned copy of LiteLLM's `model_prices_and_context_window.json`.
- **Config version:** `config` is the harness config's git SHA, so outcomes can be tied to the prompt and skill versions that produced them.
- **Reports:** `jungle cost [<change>] [--by agent|workflow|model|developer] [--since …]` fetches every repo in `jungle.yaml` and prints a table for the whole team. The PR description gets one cost line. Phase 1's `jungle cost [<change>] [--by change|agent|model|step|workflow]` reads the repo it runs in: HEAD, origin's HEAD and every `jungle/*` branch, counting a line seen on two branches once.
- **Budgets:** each agent has a per-attempt budget (`budget_usd` in its file), and each change has a total (config). Reaching the change budget stops the run for the developer, who commits a higher `budget_usd.change` in the repo's `.jungle/config.yaml` to go on: the run reads its settings from the committed config. An interactive session isn't capped and doesn't report its cost yet.
- **The cost of improving:** `jungle eval`, `jungle improve` and `jungle compile` print what they spent and put it in the PR they open.
- **Dashboards are deferred.** All three harnesses export OpenTelemetry, so they can feed Langfuse when a dashboard is needed. The ledger stays the record.

## 8. Harness adapters

An adapter is one function, `run(agent, prompt, cwd, model, resume=None) -> StepResult(text, usd, session_id, tokens, secs)`, plus `interactive(agent, prompt, cwd, model=None, resume=None)`, which opens the harness's own UI on that agent for human steps and `jungle new` and `jungle design`. `resume` is a session ID from the run record; the interactive session keeps it, so the writer's next headless run resumes the conversation with the developer. `roles.run_role` and `roles.interactive` are the Claude adapter. With one harness there's no dict yet; the second adapter adds one, keyed by `harness`.

| | Claude Code | Codex | Gemini CLI |
|---|---|---|---|
| Headless run | Agent SDK `query()` (today) | `codex exec --json` | `gemini -p --output-format json` |
| Model | `model=` | `-m` | `-m` |
| Read-only or write | allowed tools and sandbox; a read agent may also write its step output and run `git diff`, `log` and `show` | `--sandbox read-only` / `workspace-write` | sandbox and approval mode |
| Usage | `total_cost_usd` | `usage` on `turn.completed` | `stats.models.*.tokens` |
| Resume a session | `resume=` | `codex exec resume <id>` | check when its adapter is built |
| Skills folder | `.claude/skills/` | `.agents/skills/` | `.gemini/skills/` |
| MCP servers | `mcp_servers=`, credentials in memory | `-c mcp_servers.<name>…` overrides; token through `bearer_token_env_var` | `.gemini/settings.json` in the worktree, referring to `$VAR`s |
| Repo instructions | `CLAUDE.md` containing `@AGENTS.md` | `AGENTS.md` | `AGENTS.md`, via its settings |

Four rules keep adapters small and harnesses interchangeable:

1. **Outputs are files.** Agents write their artifact and the step output, `.jungle/out/<step>.<agent>.yaml` (§4), into the worktree, and the orchestrator validates them. An adapter may use its harness's native output schema (Claude's `output_format`, Codex's `--output-schema`), but nothing depends on it.
2. **Checks run outside the harness.** They are git diff scope checks and commands. Claude's `path_guard` hook stays as early feedback only.
3. **Harness features stay inside the agent.** An agent may use subagents, hooks or plugins in its own run, but the orchestrator never relies on them.
4. **Resuming is a saving, never a dependency.** Sessions live where the harness keeps them, on one laptop. If a resume fails, the adapter starts a fresh session, and the failure report in the prompt carries the context.

`AGENTS.md` is the one instructions file in each target repo, and `CLAUDE.md` imports it, so every harness reads the same rules.

## 9. Checks and the human in the loop

**Automatic checks.** There are few of them, they cost little, and they're deterministic:

| Check | When | On failure |
|---|---|---|
| The step output exists and is valid; later, a document has its sections and word caps (one check script, shared with the wiki) | after any agent step | run the step again with the error |
| The step's `check` command, such as `jungle gate --only tests --expect fail` for red: only tests changed, the new tests fail, and every `AC-n` of the piece has a failing test named with it. A read-only agent that changed files fails too. | after the step | run it again with the command's output; after the round limit, stop for the developer |
| Blocker or major findings | after a step with `back_to` | back to that step; after the round limit, the open findings travel forward |
| The change budget is reached | any step | stop for the developer |

**The developer is the one person in a run.** There are no approvers per step. A run involves the developer only in these cases:

| When | The developer |
|---|---|
| At a human step, such as reviewing the spec | talks through the open questions in an interactive session that resumes the writer's; the run moves on when no new questions come up |
| A check keeps failing, or the budget runs out | fixes, re-scopes or drops the change |
| A step reports `needs_input` | gives it what it can't get itself, such as access |

Everything else uses reviews the team already has:

| Review | Who | Where |
|---|---|---|
| The code | code review, as the repo does it today | the PR |
| Dependency changes the planner flagged | their owners in CODEOWNERS | the same PR, flagged in its description |
| The knowledge batch | a senior engineer | the wiki PR |
| Harness improvements | the harness owner | a PR with an eval table |

## 10. Knowledge repository (the Law of the Jungle)

DESIGN.md's wiki stands: typed OKF pages, the five-test admission bar, team batches, no bookkeeping fields, and `standards/` owned by the council. What's new is a lifecycle, run by the librarian in three modes:

| Mode | When | Does | Lands as |
|---|---|---|---|
| **seed** | once per repo: `jungle seed <repo>` | A thin layer only: a service page per service (repo, owner team, `depends_on`, entry points), plus decisions and standards drawn from the repo's existing docs, ADRs and READMEs | one wiki PR per repo |
| **compile** | on a schedule: `jungle compile`, later a CI job | For every repo in `jungle.yaml`, takes the changes merged since the last merged batch, skipping those the open batch already names. Distils their PRDs' answered questions, their plans' decisions, and escapes the wiki couldn't answer, into feature, decision and lesson pages | the team's open batch PR |
| **tidy** | monthly, or `jungle tidy` | Proposes deletions, merges and rewrites for: pages that fail the five tests, duplicates and contradictions, pages whose service has changed a lot since the page's last commit, and pages no run has read in 90 days | one tidy PR |

**Keeping junk out:**
- **Seed thin, grow by use.** Depth arrives one change at a time (OpenSpec: don't back-fill).
- **A page earns its place by being read.** Read counts come from run records, where the orchestrator notes the wiki files each agent opened, so pages carry no tracking fields. Deletion is tidy's default proposal.
- **The code wins.** When the prd_writer finds the wiki wrong, the page becomes a tidy candidate.
- **The wiki is about the system, not the agents.** Lessons about agent behaviour go to `AGENTS.md` or agent prompts, through the coach.
- **Access:** agents read a local clone as plain files, which every harness can grep. Only the librarian writes to it, through PRs. An MCP search server, such as KnowledgeX, comes in only if grep stops being enough.

## 11. Learning loop

**Signals.** The orchestrator collects these as runs happen; no agent is needed:

| Signal | Why it matters |
|---|---|
| The changes made at a human step, and the session's summary | what the drafter got wrong, as the developer put it |
| Check failures, retries and tier escalations | where an agent is weak or underpowered |
| Review findings, and which got fixed | what the developer agents keep missing |
| Escapes: questions raised at build or review, after the plan (DESIGN.md) | gaps in drafting or in the wiki |
| Stops (a failing check, the budget, `needs_input`) and their reasons | where the workflow doesn't fit |
| Cost and time per step, against the outcome | where money is wasted |

The orchestrator writes these into the run record as the run happens, and the record is committed with the change (§13). Transcripts don't need to leave the laptop.

**The coach** runs in batches: `jungle improve`, weekly, run by whoever owns the harness and later by CI. It reads the last 30 days of run records across every repo in `jungle.yaml` (§13), along with the current agents, workflows and skills. It also reads the harness's recent PRs, so it doesn't repeat a proposal that's open or was turned down. Each proposal states its evidence (run IDs) and becomes a PR:

| Proposal | Lands in | Bar |
|---|---|---|
| A change to an agent's prompt or skills | `agents/*.md`, `skills.lock` | seen in at least 2 runs; the agent's eval pass rate doesn't drop |
| A rule for a repo | that repo's `AGENTS.md` | seen at least twice (the playbook's rule) |
| A new eval case | `evals/<agent>/` | every escape, and every defect a person caught |
| A tier change | agent frontmatter | evals: same pass rate for less money, or a gain worth the cost |
| A new or changed workflow, built from existing agents | `workflows/` | a repeated stop with the same cause |
| A new agent | `agents/`, with its eval cases and its place in a workflow | the same manual intervention at the same step, more than once, and no existing agent covers it |

Every PR's description holds the eval table: baseline against candidate, with pass rate and cost per agent. A person merges. The coach is an agent like the others, with its own evals.

**Designing by hand.** `jungle design "<what you want>"` opens the `designer` agent interactively in your harness, with the `jungle-design` skill, which ships with jungle-code. The skill knows the agent and workflow formats, the current agents, the skills allowlist and the MCP servers. It reuses existing agents where it can, and writes any new agent together with its first eval cases. You review the result and open a PR. The coach uses the same skill when it proposes an agent or a workflow, so both routes produce the same kind of file.

## 12. Evals

Every agent has a suite in `evals/<agent>/`. A case freezes the agent's inputs and states what counts as a pass:

```yaml
# evals/planner/partial-refunds-currency.yaml   (from an escape)
agent: planner
repo: seeonee/product@a1b2c3
wiki: 789abc
inputs: {prd.md: cases/partial-refunds/prd.md}
checks:
  - run: jungle check plan.md                          # deterministic
  - ask: Does the plan raise or answer whether partial refunds settle in the original currency?
```

- **Runner:** `jungle eval <agent> [--harness h] [--model m] [--repeat 3] [--against main]`. It calls the same step code as production, in a throwaway worktree, so it measures the real agent with its real skills. Results, with pass rate, cost and time per case, go to `evals/results/` on the machine that ran them, and the comparison goes into the PR. `--against` runs the baseline config too and prints the difference.
- **When evals run:** on changes to that agent's prompt, its skills, its tier or the coach's proposals. They don't run on product changes. `--repeat 3` damps the randomness when an eval gates a PR.
- **Where cases come from.** Brownfield repos already hold the data:

  | Agent | Source | Check |
  |---|---|---|
  | `designer` | requests whose result a person reviewed and merged | `jungle check` passes; no new agent where an existing one would do; judge: close to the merged version |
  | `spec_reviewer` | artifact sets with a planted gap, such as an `AC-n` with no task | judge: the gap is reported |
  | `triage` | past intents, with the workflow actually used | exact match |
  | `prd_writer`, `planner` | escapes, and people's edits that changed meaning | judge: raises or answers X |
  | `dev_red` | past commits: the plan and the parent commit | new tests fail on the parent and pass on the real commit |
  | `dev_green` | past commits: the parent commit plus that commit's tests | suite passes |
  | `reviewer` | real diffs with a known bug put back in | judge: bug reported as blocker or major |
  | `librarian` | closed changes and the pages that merged | check script; judge: five tests |
  | `coach` | run records with a planted repeated failure | judge: proposes the fix |

- **Before turning on the coach,** seed 5–10 cases per agent from git history; the playbook's 20–50 can come over time. A few end-to-end cases per workflow, from intent to a passing diff, run before each harness release.
- **Our own runner,** about 100 lines, because it must reuse the production step code. promptfoo can wrap it later if we want a comparison UI.

## 13. Where things live

| What | Where | Shared how |
|---|---|---|
| Agents, workflows, evals, our skills, `skills.lock`, adapters, and `jungle.yaml` (team defaults and the list of target repos) | jungle-code | every developer pulls it; coach PRs change it |
| A repo's conventions for agents | the target repo's `AGENTS.md` | with the repo |
| A repo's settings and rare overrides | the target repo's `.jungle/`: `config.yaml`, `skills.lock`, `agents/`, `workflows/` | with the repo |
| A change: `intent.md`, `prd.md`, `plan.md`, and its run records in `runs/` | the target repo, `changes/<id>/` on branch `jungle/<id>` | pushed whenever a run stops; merged with the PR |
| Transcripts, and the sessions that resuming uses | the laptop: `~/.jungle/transcripts/` (kept 30 days) and the harnesses' own session stores | not shared |
| Worktrees (`~/.jungle/worktrees/<repo>/<id>`) and the cache of fetched repos and skills | the laptop | not shared; safe to delete once pushed |
| Credentials: MCP tokens, the model API key | `~/.jungle/credentials.json`, mode 600 | never |

- **Nothing that matters lives only on a laptop.** Change IDs, artifacts and run records are all in the target repo. A laptop holds caches and transcripts.
- **Run records ride with the change.** A run record is everything a resume needs: each step's `started` line and its output, the round, the harness session ID, and the ledger. It also holds the developer's edits and the wiki pages read. The runner's memory is only a copy of it (§4). Each `jungle run` writes `changes/<id>/runs/<run-id>.jsonl`, where the run ID is a sequence number and a UTC timestamp, so the order never depends on a laptop's clock or time zone, and commits it alongside the step's own output. That means no second repo and no extra commits or PRs. The record goes up with the branch and merges with the PR. `.gitattributes` marks `changes/*/runs/` as generated, so GitHub folds the files away in review. Records quote code, which is fine because they stay in the repo the code came from.
- **The lines:** a header (`run`, `change`, `workflow`, the jungle-code SHA), then for each attempt a `started` line (step, agent, round, cause, HEAD) and a result line (the ledger line in §7, with the step output, the check's result and the session). A human step's result also lists what it showed the developer and whether files changed. A `stop` line gives the reason and HEAD. The runner reads every file in `runs/` in name order.
- **Compiling across repos.** `jungle.yaml` lists the target repos. `jungle compile`, `jungle improve` and `jungle cost` fetch each one into the local cache and read with `git show`, with no checkout needed. They read the default branch and any unmerged `jungle/*` branches, so abandoned and in-progress runs count too. Today an architect runs them on a laptop. Later a scheduled CI job runs the same commands with read access to the repos.
- **Stale laptops show up.** Each ledger line carries the jungle-code SHA it ran with.
- **Config layers,** first match wins: command-line flags (`--harness`, `--model agent=…`, `--workflow`), then the target repo's `.jungle/`, then jungle-code's `jungle.yaml` and defaults. The coach proposes repo-level changes when the evidence comes from one repo, and default-level changes when it shows up across repos.

## 14. Commands

```
jungle new "<idea>"              # interactive intent capture in your harness → changes/<id>/intent.md
jungle run <id | "task">         # preflight, then start or continue; at a human step, opens the interactive session
jungle login [<server>]          # the preflight on its own: log in to MCP servers, store credentials
jungle logout [<server>]
jungle check <file>              # agent and workflow files today; artifact sections and word caps later
jungle gate --only <dir> --expect pass|fail   # the red and green check: what changed, and whether the tests pass
jungle cost [<id>] [--by …]       # across every repo in jungle.yaml
jungle eval <agent> [--against main]
jungle seed <repo> | jungle tidy
jungle compile                   # scheduled: wiki batch from changes merged across the repos
jungle improve                   # scheduled: coach proposals as PRs
jungle design "<what you want>"  # interactive: a new agent or workflow, built from existing ones where possible
```

## 15. What changes in today's code

- **`roles.py`:** the `ROLES` table became `agents/*.md` in Phase 0. `run_role` becomes the Claude adapter, with `resume` added.
- **`pipeline.py`:** `build()` became `workflows/tdd.yaml` in Phase 1, run by the workflow runner that now fills `pipeline.py`. Its scope and test gates became `jungle gate`, and its loop became `check` and `back_to`.
- **Temporal mode is gone:** `worker.py` and the `temporalio` dependency were removed (§17).
- **`test_pipeline.py`:** same pattern, a fake adapter and everything else real.

## 16. Build plan

Each phase ends with something people use, and each later phase is measured by the evals the earlier ones produced.

### Phase 0: formats and the CLI

- ✅ **Agent files.** `dev_red`, `dev_green` and `reviewer` moved from `ROLES` and `roles/*.md` into `agents/*.md`, and `run_role` reads them. This added `pyyaml`, the one new dependency.
- ✅ **`jungle.py`, the CLI, starting with `jungle check`.** It validates agent and workflow files: their fields, that every agent, skill and template they name exists, and that `needs` has no cycles. It also prints a workflow's step graph.
- ✅ **One format reference,** `skills/jungle-design/reference.md`, describes every file format, for people and for the designer alike.
- ✅ **Move `jungle check` and the format reference to the format in §4.** The first version used step kinds, which the 2026-11-27 revision replaced.
  - **Steps:** a step is `agent`, `run`, `workflow` or `human`, with `needs` (step IDs), `check`, `back_to` and `for_each`.
  - **Removed fields:** `kind`, `writes`, `pieces`, `pause` and `agents`. An agent's `output: findings` stays until the Phase 1 runner reads the step output, because `pipeline.py` still uses it.
  - **New structural checks:** a `back_to` target must be a step that the step needs, directly or further back. A step can't have both `for_each` and a list of agents.
  - **Files:** `workflows/small.yaml` becomes `workflows/tdd.yaml`, reviewed by `reviewer` alone until `security` exists. `jungle gate` takes over v0.1's scope and test gates. README's file table follows.
- **Done when** today's tests pass with agents loaded from files, and `jungle check` passes on `workflows/tdd.yaml`. `workflows/spec.yaml` arrives in Phase 1 with its agents.

### Phase 1: the designer, and two TDD workflows

1. ✅ **The `designer` agent and its `jungle-design` skill, written by hand.** The skill's procedure:
   - interview the person briefly;
   - list the agents, workflows, templates and skills that exist, and reuse before creating;
   - write the files;
   - run `jungle check` until it's clean;
   - write two or three eval cases for any new agent.

   `jungle design "<request>"` opens it interactively in jungle-code, through the Claude adapter's `interactive()`. For the session, it copies the designer's skills from `skills/` into `.claude/skills/`, kept out of git. Pinned skills from `skills.lock` come with item 4.
2. **The designer builds both TDD workflows,** with their templates and the agents they need: `prd_writer`, `planner` and `spec_reviewer`.
   - The templates are adapted from OpenSpec and spec-kit. Both are MIT-licensed; keep their notices and the upstream commit in `templates/`.
   - A person reviews each result as a PR. Wherever we have to fix its output by hand, the fix becomes one of its eval cases.

   | | `openspec-tdd`: lean, delta-first | `speckit-tdd`: thorough |
   |---|---|---|
   | Requirements | `proposal.md` (why, what, impact), then `specs.md`: ADDED / MODIFIED / REMOVED requirements with GIVEN/WHEN/THEN scenarios | `spec.md`: user stories and acceptance scenarios. Anything unclear goes into its open questions (spec-kit's clarify). |
   | Plan | `plan.md`: design and pieces of work in one file | `plan.md`: design, data model, contracts, and a check against `AGENTS.md` (spec-kit's constitution). Then `tasks.md`, with parallel tasks marked `[P]`. |
   | Developer | answers the open questions after the `spec_reviewer` loop, then reads `plan.md` | the same, and `spec_reviewer` also checks the three files against each other and that every `AC-n` has a task (spec-kit's analyze) before the developer reads the plan |
   | Build | `tdd`, with pieces from `plan.md` | `tdd`, with pieces from `tasks.md`, one after another; `[P]` stays as spec-kit's marker for tasks that wait on nothing |

   Both number their scenarios `AC-n`, so one red gate serves both.
3. ✅ **The workflow runner** (§4):
   - state rebuilt from the run record, and ready steps worked out with `graphlib`;
   - `agent`, `run`, `workflow` and `human` steps;
   - `check` and `back_to` within the round limit;
   - `for_each`, in `after:` order, one item after another on the change's branch;
   - lists of agents side by side;
   - the step output read from `.jungle/out/`, replacing an agent's `output: findings`, and a failure report plus a resumed session on every rerun;
   - human steps as interactive sessions that resume the writer's session, falling back to a stop when there's no terminal;
   - run records in the change folder, `jungle run` and `jungle cost`;
   - the interruption rules: `started` lines, keeping the laptop awake, and the run lock;
   - `jungle gate`, including a red check that every `AC-n` in a piece has a test named with it, and that the test fails.

   `build()` became `workflows/tdd.yaml`, and its tests moved onto the runner. `jungle check` also rejects what the runner can't run: `for_each` on anything but a `workflow` step, a `check` or `back_to` on a `workflow` step, a human step without `back_to`, and a `back_to` to a step without exactly one agent.
4. **Skills binding:** `skills.lock` and the per-step copy, so workflows can use skills such as mattpocock's `tdd`.
5. **Done when** both workflows run end to end on one real brownfield repo, on the same three intents: a bug, a small feature and a medium one. We compare cost, questions raised, the developer's edits, review rounds, and whether the PR merged. That decides whether to keep one workflow, or both for different sizes of change.

### Phase 2: evals and the coach

- `jungle eval`, with `--against`. The first suites:
  - the designer's, from Phase 1's reviewed PRs;
  - `dev_green`'s and `reviewer`'s, from git history;
  - `prd_writer`'s and `planner`'s, from the changes made at human steps in Phase 1 runs.
- The coach and `jungle improve`. It uses the designer's skill when it proposes an agent or a workflow.
- `triage`, now that there are workflows to choose between.
- **Done when** one coach PR has merged, with an eval table showing the gain.

### Phase 3: MCP

- MCP servers per agent, the preflight, `jungle login`, and the credentials file.
- **Done when** a `prd_writer` run reads a Confluence page or a Jira ticket.

### Phase 4: the wiki

- The librarian: `jungle seed`, `jungle compile` and `jungle tidy`. Agents read the wiki clone.
- **Done when** one compiled batch has merged, and a `prd_writer` run cites a wiki page.

### Phase 5: more harnesses, then CI

- The Codex adapter, then Gemini. Each must pass the same eval suites, so the eval tables compare harnesses too.
- CI runs `jungle compile`, `jungle improve` and the eval suites on a schedule.

## 17. Decided against, for now

- **Living behaviour specs per capability** (OpenSpec's `openspec/specs/`). They would duplicate the wiki and the tests. Change folders stay in place as the record instead.
- **OpenSpec or spec-kit as runtime dependencies.** We take their layouts and formats. The orchestrator reads only files, so their templates can be used later as workflow templates.
- **Approvers per step:** they're hard to get and add process. The developer answers questions, and the PR is the sign-off.
- **Approval fields or commands,** such as a `review: approved` line or a `jungle redo` command. Ending the review session, or running `jungle run`, is the approval.
- **Stopping to ask questions while drafting.** Questions go into the document with a proposed answer, and the developer answers them together at one human step.
- **Step kinds,** such as a `tdd` kind. Loops and fan-out belong to every workflow, and TDD is an ordinary workflow (`workflows/tdd.yaml`).
- **Workflow variables or a shared store.** Steps pass data on only through their output and through files.
- **A workflow framework.** Checked on 2026-11-27 against the design in §4:
  - **LangGraph:** 41 packages, including `langchain-core`; run state in its own checkpoint store; graphs written in Python.
  - **CrewAI:** a Crew agent is CrewAI's own model loop, so a coding harness could only run as its tool, which means two loops; about 119 packages; telemetry on by default.
  - **Pydantic AI and pydantic-graph:** Pydantic AI runs its own model loop, and pydantic-graph 2.x removed state persistence.
  - **DBOS and Prefect:** state in a database, and engines that resume by replaying break when the developer edits a file during a pause.
  - **Microsoft Agent Framework and Conductor:** expressions in their YAML, and they run the model calls themselves.
  - **Archon:** the closest in design, but TypeScript, state in a database, and pre-1.0. We borrow its rule for new fields (§4).

  None of them can run fanned-out items in `after:` order. Each would replace only the cheap part of the runner, about 100 lines, and add a store of run state that competes with git. The runner-up is Apache Burr: it has no required dependencies and a small persistence interface we could point at git, but its parallel mode is experimental and a pause inside a fanned-out item doesn't reach the parent. When to look again is in §4.
- **A standard workflow language.** Checked on 2026-11-27: Open Workflow (formerly Serverless Workflow), Amazon States Language, CWL, Argo, Oracle's Open Agent Spec and GitHub Actions.
  - Each needs expressions for retries, loops back or fan-out, or has no loop back at all.
  - None has an agent step, so our files couldn't run on another engine anyway.
  - Our `tdd` workflow is about 15 lines, against 35–45 in theirs.

  We borrow their names instead: `needs`, `id` and `run` from GitHub Actions, and `workflow` from Archon and Open Workflow.
- **A database or a separate runs repo:** run records ride with the change in git, and `jungle.yaml` says where to look.
- **Temporal:** tried in PR #1 and removed. It needs a server, it keeps a second copy of each run's state alongside git, and on a laptop its worker sleeps with the machine anyway. It stays in git history in case central execution ever needs it.
- **An OS keychain for credentials,** for now. The credentials file is enough to start.
- **Composing workflows at run time:** triage picks, and the coach proposes through PRs.
- **A branch, worktree and PR per piece of work, and steps running at the same time** (2026-11-27, while building the runner). Pieces cut from the change branch never saw the code of the pieces they waited on, and stacking them added branches, merges and PRs to review. Running independent steps at once needed a lock per worktree. Pieces now run one after another on the change's branch, and only a list of agents runs side by side. `parallel` left the config.
- **The Agent Client Protocol for adapters:** worth another look if we pass four adapters.
- **Provenance fields or approval logs in pages:** git has them (an owner's decision).
