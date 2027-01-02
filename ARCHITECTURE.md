# Jungle Code — Architecture

_Status: revised 2026-12-01 · Substrate first. Jungle-code builds the engine: the runner, the checks, state in git, the harness adapters, cost and model routing. It also ships five core agents, and the wiki and learning loop they run. Everything else (spec workflows, triage, security and the like) is built on demand by the `designer` from the formats below. Ideas for those are in [IDEAS.md](IDEAS.md), as requests, not commitments._

Jungle Code takes a change from an intent to merged code and updated knowledge. Agents run in whichever coding harness is configured: Claude Code today, then Codex and Gemini CLI. Each step leaves a file in git. One developer drives each change and answers the questions agents raise. Every merged change feeds the wiki, and every run feeds the coach, which improves the agents under evals.

## 1. The shape

```mermaid
flowchart LR
    subgraph change["A change, in its target repo"]
        direction TB
        I["intent.md"] --> W["a workflow<br>from the pack"]
        W --> PR["PR: code and<br>change folder"]
    end
    subgraph loop["Scheduled, across the repos in config"]
        direction TB
        C["knowledge, weekly<br>librarian"] -->|architect merges one PR| WK[("wiki")]
        IM["improve<br>coach"] -->|"PR with eval table"| P[("pack: agents,<br>workflows, skills")]
    end
    change -->|merged PRs and run records| loop
    loop -.->|"wiki read by every step;<br>improved agents"| change
```

Three layers, first match wins:

| Layer | Where | Holds |
|---|---|---|
| **Repo** | the target repo's `.jungle/` | `config.yaml`, and rare overrides of agents, workflows and templates |
| **Pack** | the org repo (§15), named by `pack:` in the repo's own config: a path, or a git URL cloned into `~/.jungle/cache/` and fast-forwarded at every run's start. `$JUNGLE_PACK` overrides it, to try a pack | the org config, and the org's agents, workflows, templates, skills and evals; beside them, the wiki |
| **Engine** | jungle-code | the runner, the CLI, the adapters, the core agents and their workflows, and the defaults in `jungle.yaml` |

Agents, workflows, templates and skills are looked up by name through the three layers, and `jungle check` uses the same lookup. Config has the same three layers: `jungle.yaml`, the org config, then the repo's.

The parts, and what passes between them:

```mermaid
flowchart TD
    dev(["Developer"])
    sched(["cron or CI"])

    subgraph engine["jungle-code · the engine"]
        runner["Runner and CLI · Akela<br>checks · state · ledger · adapters<br>looks up agents and workflows:<br>repo → pack → engine"]
        core["Core agents and workflows<br>designer · critic · reviewer<br>librarian · coach<br>wiki page templates"]
    end

    subgraph org["Org repo · pack: in config"]
        packfiles["The pack: org config · agents<br>workflows · templates · skills · evals"]
        pages["The wiki: OKF pages<br>service · feature · decision<br>lesson · concept"]
        standards["standards/<br>owned by architects"]
    end

    subgraph laptop["Laptop or CI machine"]
        harness["Coding harness<br>Claude Code · Codex · Gemini CLI<br>with its own logins"]
        cache[("~/.jungle<br>worktrees · org repo clone")]
    end

    mcp(["MCP servers<br>Jira · Confluence · …"])

    subgraph target["Target repo"]
        dotjungle[".jungle/<br>config · overrides"]
        change["changes/‹id›/<br>intent · documents"]
        runs["refs/jungle/runs/‹id›<br>run records"]
        code["Code · AGENTS.md"]
    end

    dev -->|"jungle run<br>human steps"| runner
    sched -->|"knowledge<br>improve"| runner
    core -->|"designer writes<br>agents and workflows"| packfiles
    runner -->|"each step,<br>via an adapter"| harness
    harness -->|"tools, via<br>its login"| mcp
    cache -.->|"read by<br>every step"| harness
    harness -->|"works in<br>a worktree"| change
    change -->|"librarian: merged PRs<br>→ weekly PR"| pages
    runner -->|"checkpoints"| runs
    runs -->|"coach: run records<br>→ PR with eval table"| packfiles
```

| Part | What it is | Borrowed from |
|---|---|---|
| **Workflows** | YAML: steps with bounded loops and fan-out | GitHub Actions' `needs`; Archon's rule for new fields; OpenSpec's change folders |
| **Agents** | `agents/<name>.md`: frontmatter and a prompt | Claude Code's subagent format |
| **Skills** | Agent Skills folders, the pack's own or pinned to another repo's commit, copied in per step | the agentskills.io standard |
| **Adapters** | `run` and `interactive`, one pair per harness | spec-kit's integration adapters |
| **Runner** (Akela) | steps, loops, checks, budgets, state, the ledger | Python's `graphlib` |
| **Wiki** (the Law) | typed OKF pages, kept by the librarian | OKF; OpenSpec's "don't back-fill" |
| **Learning** | run records → coach → PRs with eval tables | the playbook: "twice → CLAUDE.md", "every incident becomes an eval" |

## 2. Principles

| Principle | How |
|---|---|
| Substrate first | The engine knows formats, not processes. A process is a workflow in a pack, and the designer writes it. |
| Few mechanisms | Four step types and four control fields. A new field must pass the test in §4. |
| State in git | Code and documents ride with the change, run records beside it in a side ref: in the change they'd bloat diffs and PRs, and confuse reviewers. No database, no server. |
| Brownfield first | Steps read the code, the repo's `AGENTS.md` and the wiki; when they disagree, the code wins. The wiki is seeded thin. |
| Terse and grounded artefacts | Change documents are code: versioned, reviewed in the PR, checked for their sections and word caps (§9). |
| Humans for decisions | Agents don't stop to ask. The developer answers open questions at a human step, and signs off where they already do: the PR. |
| Cheapest model that works | Tiers per agent; a failed check moves up a tier (§7). |
| Any harness | Outputs are files, checks run outside the harness, harness features stay inside adapters (§8). |
| No corner-case policing | Checks only where a mistake is costly. When something odd happens, the run stops and the developer decides. |

## 3. A change

A change is a folder in the target repo, `changes/<id>/`. The runner needs only `intent.md`; the other files are whatever the workflow's templates write. The run record rides beside the change, not in it (§13).

- **IDs and branches.** The ID is the folder name: a ticket key, or a slug of the task for `jungle run "<task>"`. The branch is `jungle/<id>`, pushed after every step, with a draft PR from the first push (§4), so the developer can follow the run on GitHub, and so the change can be continued from there with `jungle run <id>`.
- **One worktree per change,** in `~/.jungle/worktrees/<repo>/<id>`, or whichever checkout has the branch. At start the run fetches the branch and fast-forwards; if it has diverged from origin's, it stops. A new change's branch starts from origin's default branch when the checkout is only behind it, so nothing already merged is done again; it starts from the checkout's HEAD when that has commits origin lacks, or offline.
- **A worktree has only committed files,** so a repo whose tests need more, such as `.env` or `node_modules`, sets `setup_cmd`. ✅ The runner runs it in the worktree, outside the agent's sandbox, at every start and resume, before any agent, with `JUNGLE_CHANGE` set; if it fails, the run stops with its output. What it does is the repo's own: jungle has no list of files to copy. `jungle` also leaves any virtualenv it was started in, so agents and checks never use the main checkout's.
- **Questions don't stop the run.** An agent puts each question in its document's *Open questions*, with a proposed answer, and carries on. The developer answers them together at a human step.
- **Intents come from anywhere:** a person, a ticket, or an alert. The runner doesn't care who wrote `intent.md`.
- **The change folder leaves at the end.** ✅ The run's last commit removes `changes/<id>/`, so old specs don't pile up on the main branch, where agents would take them for current. They stay in the commit before, which the PR links to; GitHub keeps a PR's commits after a squash and after its branch is deleted. Running a finished change again brings the folder back first. Two cases keep it: a change that's only documents, such as a spec that a later change builds, because they're what its PR is for; and the org repo, whose weekly run reads its earlier `merged.md` (§10).

## 4. Workflows

A workflow is a list of steps in YAML. The runner works out what's ready from the run record, so a run can stop for a day and continue where it stopped.

| Step type | The step | Done when |
|---|---|---|
| `agent` | runs an agent. A list runs them side by side on the same input, and merges their findings. | the agent writes its output |
| `run` | runs a shell command | the command exits |
| `workflow` | runs another workflow | its last step is done |
| `human` | opens an interactive session with the developer | see *Human steps* |

| Control field | Meaning |
|---|---|
| `needs` | the steps that must be done first |
| `check` | a command run after the step. Non-zero runs the step again, with the output as the failure report. Checks never prompt. |
| `back_to` | an upstream step with one agent, or a `workflow` step. Blocker or major findings send the work back to it. Every human step has one: the writer whose session it resumes. |
| `for_each` | on a `workflow` step: a file in the change folder that lists items, such as pieces of work. The workflow runs once per item, one after another, in file order. |

An agent step can also take `template`, `skills` and `model`. Rounds, budgets and tiers live in config, not in steps.

```yaml
# an org's workflows/tdd/workflow.yaml, as the designer might write it: one piece of work
name: tdd
steps:
  - id: red
    agent: dev_red
    check: jungle gate --only tests --expect fail
  - id: green
    agent: dev_green
    needs: [red]
    check: jungle gate --except tests --expect pass   # anything but the tests
  - id: review
    agent: reviewer
    needs: [red, green]
    back_to: green
```

**Loops.** When a step runs again, every step that needs it runs again too. So a critic's findings send work back to the writer, and the critic reviews again. `rounds` in config (default 3) caps it.
- A round is one run of a step, whatever sent it back. A fresh count starts when a step it needs ran again, or when the developer steps in: at a stop, or at any human step, even one they approve unchanged, so what they say next always reaches the writer.
- Findings still open after the last round leave the step done. They travel to the next human step, or into the PR description. Once a human step has shown one, it's settled: no later step shows it again or sends it back.
- A check or output that still fails after the last round stops the run for the developer.

**Back to a workflow step** ✅. A finding sent back to a `workflow` step lands on the first steps of the workflow it runs, those that need nothing. With `for_each`, each finding names its piece of work by ID as `item`, such as `"item": "W2"`, and only that piece runs again; the runner tells the sending agent so. A finding with no `item` isn't sent back: it travels forward to the developer. In a tests-first workflow, the piece's tests step adds a test that fails for the finding, then the steps after it and the step that sent it run again, as for any loop. Pieces don't need each other, and a full test run keeps the others passing, so they don't run again. Adding a piece for a finding would need the planner, and steps made at run time, so it isn't built.

**Human steps** ✅ wait for the developer in the documents, not the terminal, so a run in CI or the cloud waits the same way. The run stops at the human step, and posts the step's text, the open questions and the blocking findings of every step before it, whichever workflow each is in, less what an earlier human step showed, as a comment on the change's PR, which GitHub notifies the developer of. ✅ Questions are quoted from the *Open questions* of the document that asks them (the file its step's `template` names), as written there, and the terminal shows the same text, so the developer reads the same words wherever they answer. A writer with no template has its step output's questions listed, and its *Next steps* say to answer on the PR. ✅ `jungle check` fails a writer's template that has no *Open questions* heading, and notes each human step whose writer has no template. The developer answers by editing the documents on the branch, on GitHub or in their checkout, or by replying on the PR, then runs `jungle run <id>`. ✅ Replies count as edits: when the step resumes, the runner copies what people other than itself and bots wrote on the PR since the developer last went through a human step (conversation comments, review summaries, and comments on a document's lines with the line quoted) to `changes/<id>/answers.md`, and commits it as the developer's. Every human step in every workflow does this, so no workflow needs a step for it. Without a PR or `gh`, only the documents count. ✅ The terminal and the comment both end with the same *Next steps* bullets, from one function, and so does every other stop, after what's still open; the stop line in the record carries its `kind` (`waiting` or `stopped`). Running again is the approval:
- **Files changed:** they're committed as the developer's, and the `back_to` writer runs once more, headless, to fold them in. It's told which questions and findings came from other steps, and to update the document that asked as well as its own; the step that asked doesn't run again. The steps that need it run again, and the run comes back to the human step only if something new is open.
- **Nothing changed:** the step is done.
- **`jungle run <id> --chat`** goes through it in the terminal instead: a session in the developer's harness that resumes a fork of the writer's session, showing what's open. The developer is told first, in colour and by the writer, that ending the session approves the step. The writer's own session stays as it was, so the headless run that folds in the changes doesn't carry the whole conversation. A session that ends with an error isn't an approval.

**The step output.** Every step, whatever its type, ends with the same record, in JSON. It's how one step passes information to the next:

```json
{
  "status": "done",
  "summary": "what it did, in a few lines",
  "files": ["what it wrote or changed"],
  "findings": [{"severity": "major", "file": "src/refund.py", "issue": "…", "fix": "…"}],
  "questions": [],
  "data": {}
}
```

`status` is `done`, `failed`, or `needs_input` when it can't go on at all. A finding's `severity` is `blocker`, `major` or `minor`. `data` is anything later steps should have: a loose map, never read by the runner. The developer follows the run on a timeline in their terminal: each attempt's start, its end with time, cost and findings to fix, and two lines of its `summary`.

**JSON or YAML.** People write YAML: workflows, config and eval cases. What the runner, agents and scripts pass between them is JSON: step records and the run record. A script needs only the standard library to read it.

- **Who writes it.** An agent writes its record where the runner tells it. A `run` step's or a check's script may write one to `$JUNGLE_OUT`; if it doesn't, its exit code is its status and the end of its output is its summary. A human step's record is the files the developer changed.
- **Where later steps find it.** The runner validates each record and keeps it as `.jungle/out/<step path>.json`, such as `.jungle/out/build/W1/red.json`. Agents side by side get one merged record, each finding tagged with its agent. A missing or invalid record is a failed attempt.
- **`data` is loose.** Its keys are whatever the producer says they are, documented in the producer's own file: the agent's prompt, or the script's header. The runner passes it on and never reads it.
- There's no other shared state: steps share only these records and the files in git.

**A workflow is a folder** ✅, `workflows/<name>/`: `workflow.yaml`, the scripts it ships, and `diagram.md`, a Mermaid flowchart of its steps. `jungle check <workflow.yaml> --mermaid` generates the diagram from the YAML, and `jungle check` fails when they differ, as it fails a document that doesn't fit its template, so the diagram can't drift. A script that several workflows share, such as the wiki workflows' `wiki_pages.py`, sits in `workflows/` beside their folders, and they call it as `$JUNGLE_WORKFLOW_DIR/../wiki_pages.py`. A pack written before folders may still have a workflow as a file, `workflows/<name>.yaml`, with no diagram; it runs as before. A layer with both a file and a folder of one name is an error, so neither shadows the other unnoticed.

**Scripts.** Any `run` step or `check` can be a script, and a workflow's scripts live in its folder, in whichever layer it's in. The contract:

| | |
|---|---|
| Where it runs | the change's worktree, as the current directory |
| What it's given | `JUNGLE_CHANGE` (the change ID); `JUNGLE_CHANGE_DIR` (`changes/<id>`, its documents); `JUNGLE_STEP` (the step's path, such as `build/W1/red`); `JUNGLE_IN` (`.jungle/out/`, the records of the steps before it, and `item.md`, the piece of work if there is one); `JUNGLE_OUT` (where it may write its own record); `JUNGLE_WORKFLOW_DIR` (the running workflow's folder, for the scripts beside it); `JUNGLE_BASE` (the commit before the step), and after a stop `JUNGLE_HEAD` (the stopped attempt's last commit) |
| What it returns | its exit code: 0 passes. The last 4,000 characters of its output are its report. Optionally, a record at `$JUNGLE_OUT`, whose `findings` and `data` count as an agent's would. |
| Its rules | it never prompts, never commits (the runner does), and changes nothing outside the worktree |

A failed check runs the step again with the report, as for an agent. A failed `run` step with a `back_to` sends its findings there, or its report as one blocker if it wrote no record; a failed `run` step without one stops the run, because running a command again won't change its result.

**What a step is told:** the change folder and intent; the piece of work, if any; the record of each step it needs: summary, files, findings, questions and `data`; the template and where to write it; the check, with the repo's paths and test command; its skills; where the wiki is; the step output and the rule for questions. On a rerun it also gets the failure report, the round, a line per earlier round, and its own last session, resumed. Resuming is a saving, never a dependency.

**State.** The run record is the state; the runner keeps only a copy in memory.
- At start, `jungle run` rebuilds from the record which steps are done. Lines are facts, never decisions.
- During a run the record lives in the worktree, in `.jungle/runs/<id>/`, out of git. Each attempt writes a `started` line, then its result; a passing check's report is kept to its first line, to keep records small. The runner commits each step's files, the code and documents, as `agent-harness`; a step that changes no files, such as a review, leaves no commit.
- **Checkpoints** are where a run pauses anyway: every human step, every stop, and the end. The branch is pushed after every step anyway; at a checkpoint the runner also pushes the record to the side ref `refs/jungle/runs/<id>` (§13).
- **Continuing.** On the same machine, a run continues from its worktree. On another, `jungle run <id>` fetches the branch and the side ref and continues from the last checkpoint; with no side ref, it runs the workflow again on the branch's code.
- **Interruptions:** the run keeps the laptop awake (`caffeinate`, `systemd-inhibit`). A `started` line with no result means the step was interrupted: the next run stashes its leftovers and reruns it. One run per change, held by an OS lock in `.git/jungle/<id>.lock`.
- **Stops:** at a stop the runner commits the last attempt as it was, and its message ends with where to fix it and the command that carries on, `jungle run <id>`. When the run continues, whatever the developer left is committed as theirs, and the stopped step's check runs first. Only an agent's changes are held to a step's scope. If the check passes, the step is done; if not, it runs again with fresh rounds.
- ✅ **A rejected push:** if origin rejects the change's branch, the run stops before the next step, because someone else may be running the change too, and both would pay. The stop says how to reconcile. Nothing else about a push stops a run: being offline, or a host that refuses the side ref, is a warning. The branch goes up before the record, so origin never has a record without the commits it's about.
- ✅ Everything the runner does on the PR is in `host.py`: find it, open it, comment, read the replies, finish it, close it. GitHub, through `gh`, is the only host; another, such as GitLab through `glab`, would be those functions again, picked by the origin.
- ✅ The PR opens with `gh` as a draft at the first push, so the run can be followed there. When the workflow finishes, the runner gives it its description, listing what's still open and one cost line, and marks it ready for review. On a plan without draft PRs for private repos, it's an ordinary PR from the start.

**The runner's limits.** It never gets conditions or expressions in YAML, loops without a limit, steps created at run time, timers (cron and CI do that), a checkpoint step or field, state that isn't pushed at a checkpoint, or workers on other machines.

**Adding a field.** It must pass Archon's three questions: does the runner need to see it to manage the run; is it plain data with a fixed meaning; and could a `run` step already do it? Look again at a library (§17) when a field needs an expression, or when `Runner` and `Record` pass about 500 lines.

## 5. Agents

One Markdown file per agent, in the shape of a Claude Code subagent:

```markdown
---
name: critic
description: Critiques the steps before it against the rubric its step gives it. Read-only.
model: balanced       # a tier or an exact model ID
tools: read           # read | write
skills: []
budget_usd: 1
---
You are a critic. ...
```

**The core agents ship with the engine.** The rest of an org's agents are written by the designer, into the pack.

| Agent | Character | Does | Status |
|---|---|---|---|
| `designer` | Tha | Writes agents, workflows and templates on request, reusing what exists first (`jungle design`) | ✅ |
| `reviewer` | Rikki-Tikki-Tavi | Reviews a code change for bugs | ✅ |
| `critic` | Mang | Critiques documents against the rubric its step's `template` gives it and against the wiki, citing the pages it relies on: stage checks, spec and plan review, standards, the eval judge. The designer puts one in every workflow unless the request says otherwise | ✅ |
| `librarian` | Baloo | Seeds the wiki, turns what merged across the repos into pages each week, and drafts standards when an architect asks (§10) | ✅ |
| `coach` | Kotick | Learns from run records; proposes changes to agents, skills, workflows, tiers and `AGENTS.md`, with eval tables (§11) | Phase 3 |

✅ There's no example pack. jungle-code ships no agent or workflow that builds code: how an org writes, tests and reviews code is its own, so the designer works it out with the org, following *Workflows that write code* in its skill's `reference.md`. `jungle run` has no default workflow either: in a terminal it asks which, and without one it needs `--workflow`. The runner (Akela) is code, not an agent.

A template makes one agent serve many documents: a writer agent can fill a PRD, an OpenSpec delta or a wiki page, depending on its step. So the designer mostly writes templates and workflows, and rarely agents.

## 6. Skills and MCP servers

**Skills** are Agent Skills folders (`SKILL.md`), which all three harnesses read.
- The org's own live in the engine's or the pack's `skills/`. ✅ Someone else's is pinned, not copied: `skills:` in config names its repo, its folder there, the commit and the licence. The runner clones the repo at that commit into `~/.jungle/cache/skills/` on first use, or at `jungle sync`, and works offline from the clone. Updating a skill is a PR that bumps one commit. `jungle check` fails a pin without a commit or a licence.
- Before a step, the runner copies the agent's skills into the harness's skills folder in the worktree, kept out of git, and removes them after. The repo's own committed skills win.
- Adapters start the harness without the developer's personal skills and settings, so a run behaves the same on every laptop.

**MCP servers** follow the standard practice of each harness (Phase 4). ✅ Until an agent can declare one, it gets none: the Claude adapter leaves out the connectors on the developer's own account, which cost 100,000 tokens an agent in one trial and which no agent could use.
- **Declared once** in config, in the `mcpServers` shape that `.mcp.json` uses. Secrets appear only as `${VAR}` references, never as values. An agent's `mcp: [names]` is its allowlist.
- **Logins belong to the harness.** Remote servers use the MCP authorization flow (OAuth 2.1 with PKCE), through the harness's own login: `/mcp` in Claude Code, `codex mcp login` in Codex, `/mcp auth` in Gemini CLI. The harness stores and refreshes the tokens. Servers that take a token read it from the environment: the developer's shell or secret manager, or org secrets in CI.
- **Preflight:** before a run, the runner connects to each server the workflow's agents name. For any that fails, it prints the harness's login command and stops.
- **Translation:** the adapter writes the step's servers into the harness's own format (§8).
- **Use a CLI when there is one,** such as `gh`. MCP is for systems without one.

## 7. Models and cost

**Tiers** keep agents independent of the harness:

```yaml
# jungle.yaml: the engine's defaults; the org config overrides any key, and a repo's .jungle/config.yaml overrides that
harness: claude
tiers:
  claude: {fast: claude-haiku-5-5, balanced: claude-sonnet-5-6, deep: claude-opus-5-6}
model: auto                       # each agent's own; a tier or a model ID puts every agent on it
rounds: 3
budget_usd: {change: 40}
test_cmd: mvn -B test             # what `jungle gate` runs; no default
setup_cmd: npm ci                 # what a fresh worktree needs before its tests run; no default
paths: {src: src, tests: tests}
repos: [git@github.com:<org>/product.git, git@github.com:<org>/payments-service.git]   # in the org config
```

**Routing**, first match wins: `--model AGENT=MODEL`, `--model MODEL` for the whole run, the config's `model` unless it's `auto` (the default), the step's `model`, the agent's `model`. ✅ The config's `model` puts every agent of `jungle run` on one tier or model ID, and `--model auto` undoes it for a run; neither flag is remembered when the run is resumed, and `jungle design` keeps the designer's own model. A step whose check fails moves up one tier for its next round; an exact model ID never moves. That's all the routing; it adapts to task complexity without a classifier. Agents default to the cheapest tier that does the job, and the coach proposes tier changes from evals.

**The ledger.** Each attempt's result line carries `harness`, `model`, `config` (the jungle-code SHA), `tokens`, `usd` and `secs`, including attempts that hit their cap. A run's header line has `jungle` and `pack`, the short SHAs of jungle-code and of the pack's checkout, each with `-dirty` if it has uncommitted changes (an engine installed as a tool records its release instead); `pack` is `null` when the pack isn't a git checkout.
- `jungle cost [<id>] [--by change|agent|model|step|workflow]` reads the run records in `refs/jungle/runs/*`, fetched first, and any run in progress here. The PR gets one cost line.
- **Budgets:** `budget_usd` per attempt in each agent file, and a total per change in config. Both are signals, not hard limits: an attempt stops at the end of the turn that passes its own, and the change's is checked between attempts. Reaching it stops the run; the developer commits a higher budget to go on.
- Codex and Gemini report tokens, which their adapters price from a pinned price table (Phase 4). Interactive sessions aren't costed yet.

## 8. Harness adapters

An adapter is `run(agent, prompt, cwd, model, resume) -> (text, usd, session_id, tokens, error)`, `interactive(agent, prompt, cwd, model, resume, ending)`, and `missing()`, the prerequisite check: what the machine lacks for a run (the harness, logged in, and `gh`), as the commands that fix it. `roles.py` is the Claude adapter; the second adapter (Phase 4) adds a dict keyed by `harness`. `interactive()` resumes a fork of the writer's session (`--fork-session` in the Claude adapter); an adapter whose harness can't fork opens a fresh session with the document and the open items instead. ✅ Before the session opens, `interactive()` prints, in bold yellow (plain under `NO_COLOR`), how to end it in its harness (`/exit` in Claude Code) and what ending it does (`ending`: a human step's approval, or back to the terminal for `jungle design` and `jungle init`), and a line when it closes, so the developer always knows which side of a session they're on.

| | Claude Code | Codex | Gemini CLI |
|---|---|---|---|
| Headless | Agent SDK `query()` | `codex exec --json` | `gemini -p --output-format json` |
| Read-only | allowed tools and sandbox | `--sandbox read-only` | sandbox and approval mode |
| Usage | `total_cost_usd` | `usage` on `turn.completed` | `stats.models.*.tokens` |
| Resume | `resume=` | `codex exec resume <id>` | check when built |
| Skills folder | `.claude/skills/` | `.agents/skills/` | `.gemini/skills/` |
| MCP config | `mcp_servers=` | `-c mcp_servers.<name>…` | `.gemini/settings.json` |

Four rules keep adapters small:
1. **Outputs are files.** Nothing depends on a harness's output schema.
2. **Checks run outside the harness,** and never prompt.
3. **Harness features stay inside the agent.** The runner never relies on subagents, hooks or plugins.
4. **Resuming is a saving.** If a resume fails, the step starts fresh with its failure report.

`AGENTS.md` is each repo's one instructions file, and `CLAUDE.md` imports it. `jungle check` rejects harness-specific fields in agents and workflows.

✅ Agents run with what the target repo commits for Claude Code: its `CLAUDE.md`, `.claude/rules/` and the hooks in `.claude/settings.json`. This is specific to Claude Code, and by rule 3 the runner never relies on it.

## 9. Checks and the human in the loop

**Automatic checks** are few, cheap and deterministic:

| Check | On failure |
|---|---|
| The step output exists and is valid | the step runs again |
| The step's `check`, such as `jungle gate --except tests --expect pass`: only an agent's changes inside the scope, and the tests end as expected | the step runs again; after the last round, the run stops |
| A document's sections and word caps, from its template, and for a wiki page the frontmatter keys its template names: `jungle check <doc> --template t`, run by the runner after every writer's step with a template. It's how change documents and wiki pages stay short. | the writer runs again |
| Blocker or major findings | `back_to` the writer; after the last round they travel forward |
| The change budget | the run stops |

**The developer is the one person in a run.** They answer open questions at a human step, fix or drop a change when a check keeps failing or the budget runs out, and give a `needs_input` step what it can't get itself. Everything else uses reviews the team already has: code review on the PR, CODEOWNERS for flagged dependency changes, architects for the wiki: the weekly `knowledge` PR, and standards (CODEOWNERS of the org repo's `standards/`), and the pack's owner for coach PRs.

## 10. The wiki (the Law of the Jungle)

The wiki is the feedback loop's memory: what changes taught the org, in a form the next change can use. It's the OKF v0.2 pages in the org repo, beside the pack (§15), read by every step as plain files and written only by the librarian, through PRs. Standards change only when an architect asks.

**Structure.**
- ✅ **Six page types:** `service`, `feature`, `decision`, `standard`, `lesson`, `concept`, each in its own folder (`services/`, …). Each is a template in the engine's `templates/wiki/`: OKF's `type`, `title` and `description`, the type's own fields (a service has `repo`, `owner_team` and `depends_on`), its sections and word caps. `jungle check <page> --template wiki/<type>.md` checks a page's frontmatter keys, sections and caps; there's no separate wiki checker.
- ✅ **Citations** are plain links to a page's path from the wiki's root, such as `[payments](services/payments.md)`, in the documents that rely on it. Pages link each other OKF's way, `/services/ledger.md`.
- **No bookkeeping:** no author, approval or source fields. Git has them.
- ✅ **`standards/` belongs to the architects.** Only an architect starts a change to it, with the core `standards` workflow (below). A CODEOWNERS entry for `standards/` in the org repo makes architects the required reviewers, and an architect merges. Standards never come from a repo, and no other workflow writes, proposes or seeds one: not `wiki-seed`, not `knowledge`. Every other agent only reads them; every critic step applies them, and the wiki's decisions, whatever its rubric, citing the page for each finding.
- **The wiki is about the system, not the agents.** Lessons about agent behaviour go to `AGENTS.md` and prompts, through the coach.

**What qualifies:** a page must pass all five tests. A future spec or plan would need it; it makes sense to someone who never saw the change; the code can't tell you (the why, invariants, boundaries, rejected options); it's still true after merge; it would change a future requirement, design or estimate. Leaving a PR out is the default.

**Keeping transient information out** ✅. Nothing on a page may be status, plans, work in progress, an open question, an unconfirmed claim, the story of a change, a name, a date, or a PR or ticket number; questions and unconfirmed claims go to the librarian's questions, which the architect sees in the PR. Four gates hold it, cheapest first:

| Gate | Catches | On failure |
|---|---|---|
| `wiki_pages.py`, in every wiki step's gate | on any line the step added: TODO, TBD, FIXME, "this PR", "this change", "pull request", `#123`, a ticket key such as `PAY-123` (not UTF-8 or SHA-256), a path into `changes/`, a date, "not yet", "for now", "currently", "temporarily", "pending", "in progress" | the librarian runs again with each line |
| `jungle check` against the page's template | a missing frontmatter key or section, a word cap, and a section the template doesn't have, such as *Open questions* | the librarian runs again |
| the `critic`, with `templates/knowledge_rubric.md`, after the librarian in `wiki-seed` and `knowledge` | every claim the librarian wrote, against the five tests, the list above, the code and the other pages | each failing claim is a blocker, `back_to` the librarian |
| an architect | the PR | they don't merge it |

**The lifecycle**, as core workflows run by the librarian with its `jungle-wiki` skill:

| Workflow | When | Does | Lands as |
|---|---|---|---|
| `wiki-seed` ✅ | once per repo, in the org repo, for the repo its intent names, by git URL or as one of `repos:` | Adds a URL it names to `repos:`, then writes a thin layer from the repo's clone: one service page, plus a decision page for each decision its existing docs and ADRs record. No standards. Records the commit it read, where `knowledge` starts for that repo. Its check is `jungle gate --only services decisions`, then the `critic` with the knowledge rubric. | one wiki PR |
| `knowledge` ✅ | weekly, in the org repo, started by an architect (later, CI) | Lists the PRs merged into each of `repos:` since the last run, then reads each one's diff and documents and writes what passes the five tests into pages, two edits to one page as one. A decision that replaces another rewrites its page rather than adding one, and a page whose code a PR removed is deleted, so `decisions/` holds what's in force, not every choice ever made. Most PRs teach nothing new. Its check is `jungle gate` on every page folder but `standards/`, then the `critic` with the knowledge rubric. | one PR a week, merged by an architect |
| `standards` ✅ | when an architect starts it, in the org repo | The intent says what to do: seed from the sources it names (an org guideline, a style guide, a page; never a repo's code), add one, change one or delete one. The librarian drafts against the `standard` template, and lists the pages that cite a changed or deleted standard in the *Open questions* of its document, `changes/<id>/standards.md` (template `standards.md`), without editing them, so the architect reads them there at the human step and the PR description lists them under *Still open*; the `critic` checks with a standards rubric (no duplicates, no conflicts, each checkable), `back_to` the librarian; the architect reviews at a human step. Its check is `jungle gate --only standards changes`. | one PR, merged by an architect |
| `wiki-tidy` | monthly; not built, until there's something to tidy | Proposes deletions, merges and rewrites: pages that fail the five tests, duplicates, contradictions, pages no change has cited in 90 days | one tidy PR |

Every wiki step's gate checks each page it changed against its type's template, and the lines it added for transient markers, through `workflows/wiki_pages.py`, its test command.

**The org repo** (§15) holds the wiki beside the pack. Its `.jungle/config.yaml`, the org config, has `pack: .` and `repos:`, and its CODEOWNERS names architects, `standards/` included. The wiki's workflows run there as changes, so it gets a `changes/` folder from the runner, like any repo, holding each run's intent and `merged.md`. (Strict OKF conformance wants frontmatter on every `.md` in the bundle; an OKF tool that cares would read the six page folders only.)

**The weekly run.** An architect runs `jungle run --workflow knowledge "week $(date +%Y-%m-%d)"` in the org repo, and later CI does. Its first step, `workflows/wiki_merged.py`, writes `changes/<id>/merged.md`: per repo, the commit it read up to and a line per commit merged into the main branch since the last run, each a merged PR (the first-parent line, so merge commits and squashes both count), then a `git show` for the documents of each change among them, from the commit before its run removed them (§3). That commit is in main's history after a merge commit; after a squash, the script fetches it from the PR's own ref, `refs/pull/<n>/head`. It needs no state file: the next run starts from the newest commit any merged `merged.md` names, and a repo's first run starts from where `wiki-seed` read it. A repo not seeded yet is skipped. What merges after a run starts goes in the next one; merge each week's PR before starting the next. The run starts from origin's main (§3), so an org repo checkout that isn't pulled doesn't take in a week twice. With nothing merged, the run stops, with nothing to review.

An architect runs `jungle run --workflow standards "<intent>"` there, and `jungle init <org repo URL>`, run by a team in its repo, runs `jungle run --workflow wiki-seed "seed <repo URL>"` there once per repo.

**Keeping junk out.** Seed thin and grow by use. A page earns its place by being cited: documents cite the wiki pages they relied on, and tidy (not built) will count citations in the documents of merged changes, so pages carry no tracking fields. When a step finds the wiki wrong, the code wins, and the next `knowledge` run corrects the page from what merged.

**Access** ✅. The wiki is the pack's clone: one key, one clone, one refresh. `jungle run` fast-forwards the org repo's clone in `~/.jungle/cache/` at start, and if it can't, warns and carries on with the clone as it was: offline is fine. `jungle sync` does the same, and keeps read-only clones of `repos:` beside it, printing where each is. When the org repo has page folders, every step's prompt names its folder, and agents grep it like any folder. An MCP search server comes in only if grep stops being enough.

## 11. The learning loop

**Signals,** recorded by the runner as runs happen, in the run records:

| Signal | Shows |
|---|---|
| The developer's changes at a human step | what the writer got wrong |
| Check failures, rounds and tier moves | where an agent is weak or underpowered |
| Review findings, and which got fixed | what the developer agents keep missing |
| Escapes: questions raised after the plan that the spec should have answered | gaps in drafting or in the wiki |
| Stops and their reasons | where a workflow doesn't fit |
| Cost and time per step against the outcome | where money is wasted |

**The coach** runs the core `improve` workflow on a schedule, in the pack's repo. It reads the last 30 days of run records across `repos:`, from their side refs, the current agents, workflows and skills, and the pack's recent PRs, so it doesn't repeat a proposal. Its step's check is `jungle eval --against <base>`, so a proposal that lowers a pass rate goes back to it. Each proposal states its evidence (run IDs):

| Proposal | Lands in | Bar |
|---|---|---|
| An agent's prompt or skills | the pack's `agents/`, `skills/` | seen in at least 2 runs; pass rate doesn't drop |
| A rule for a repo | that repo's `AGENTS.md` | seen at least twice |
| An eval case | `evals/<agent>/` | every escape, and every defect a person caught |
| A tier change | agent frontmatter | same pass rate for less money |
| A workflow, from existing agents | `workflows/` | the same stop more than once |
| A new agent | `agents/`, with its eval cases | the same manual step more than once, and no agent covers it |

The coach writes agents and workflows with the designer's `jungle-design` skill, so both routes produce the same files. A person merges.

## 12. Evals

Every agent has a suite in `evals/<agent>/`. A case freezes the inputs and says what counts as a pass:

```yaml
agent: planner
repo: <org>/product@a1b2c3
inputs: {prd.md: cases/partial-refunds/prd.md}
checks:
  - run: jungle check plan.md --template plan.md   # deterministic: prefer these
  - ask: Does the plan say whether partial refunds settle in the original currency?
```

- `jungle eval <agent> [--against <ref>]` runs each case through the production step code in a throwaway worktree, and prints pass rate, cost and time per case. `ask:` checks are answered by the `critic`. `--against` runs the baseline too and prints the difference.
- Evals run on changes to an agent, its skills or its tier, and in the coach's check. Not on product changes.
- **Cases come from real work:** escapes, the developer's edits at human steps, commits from git history (red: new tests fail on the parent and pass on the commit; green: the suite passes), diffs with a known bug put back for the reviewer. Seed 5–10 per core agent before the coach runs.

## 13. Where things live

| What | Where |
|---|---|
| The engine: runner, CLI, adapters, core agents and workflows, templates, `jungle.yaml` | jungle-code |
| The org config, and an org's agents, workflows, templates, skills and evals | the org repo, the pack, named by `pack:` in a repo's config |
| A repo's conventions for agents | the repo's `AGENTS.md` |
| A repo's settings and overrides | the repo's `.jungle/` |
| A change: `intent.md` and its documents | `changes/<id>/` on `jungle/<id>`, removed by the run's last commit and linked from the PR (§3) |
| A change's run records | the side ref `refs/jungle/runs/<id>` in the target repo, pushed at each checkpoint; in the worktree's `.jungle/runs/<id>/` between them |
| The wiki | the org repo's page folders, beside the pack, with CODEOWNERS for `standards/` and its runs in `changes/` (§15) |
| Worktrees, clones of the org repo and `repos:`, harness sessions | the laptop: `~/.jungle/`; safe to delete once pushed |
| Credentials | the harness's own store, or the environment. Never jungle's, never a repo. |

- **A run is one file,** `runs/<n>-<UTC time>.jsonl`: a header line with the SHAs of jungle-code and the pack (§7), then for each attempt a `started` line and a result line (the ledger), and a `stop` line with its reason. A repo's own `.jungle/` overrides need no SHA: the branch's commits have them.
- **The side ref.** At a checkpoint the runner commits the change's run files on no branch, with the previous checkpoint as its parent, and pushes that commit to `refs/jungle/runs/<id>`. A normal clone or fetch doesn't bring a ref outside `refs/heads/` and `refs/tags/`, so only `jungle run`, `jungle cost` and the coach fetch `refs/jungle/runs/*`. Refs are small; deleting old ones can be added when a repo needs it. ✅ `jungle discard <id>` renames a dropped change's ref to `refs/jungle/runs/<id>.discarded-<UTC time>`, so the ID can start again and `jungle cost` still counts what it spent.
- **Nothing that matters lives only on a laptop past a checkpoint.** Code and documents are on the pushed branch, the record on its side ref.

## 14. Commands

```
jungle run <id | "task"> [--workflow w] [--chat]   # start or continue a change; continuing a waiting human step approves it; --chat goes through it in a session
jungle check [<file> ...] [--template t]  # agents and workflows; documents and wiki pages against a template
jungle gate --only <dir> | --except <dir> --expect pass|fail   # a code step's check: scope and tests
jungle cost [<id>] [--by …]
jungle discard <id>                       # close its PR, delete its branch and worktree; keep its run record
jungle design "<what you want>"            # the designer, interactively
jungle eval <agent> [--against <ref>]      # Phase 3
jungle sync                                # refresh the clones of the org repo and repos:, and print where they are
jungle init [<org repo URL>]               # set up the org repo, in an empty folder; or onboard the repo you're in (§15)
jungle                                     # in a terminal: a menu (run a workflow, resume a run, costs, more) that runs the commands above
```

The wiki lifecycle and the coach are workflows, run with `jungle run --workflow …`, not commands.

✅ `jungle` alone, in a terminal, is a menu picked with the arrow keys (`simple-term-menu`); it builds one of the command lines above and runs it, so it adds no logic of its own. *Resume a run* lists this repo's `jungle/*` branches whose record ends at a stop, newest first, as `waiting` (a human step: answer in the documents, or `--chat`) or `stopped`; or takes an ID, fetched from origin. Without a terminal, `jungle` prints usage as before. `gate` stays out of the menu: it needs flags.

## 15. Adoption

_Phase 2.5; built. Its done-when hasn't been run yet (§16)._ A developer installs one tool and goes. Architects take on the setup, once per org. A team onboards its own repo with one command.

**The pieces.** Orgs never fork the engine: everything org-specific lives in one org repo.

| Piece | Where | Owner | Reaches a developer by |
|---|---|---|---|
| The engine | jungle-code: a private repo for now, with tagged releases | its maintainers | `uv tool install git+ssh://git@github.com/<owner>/jungle-code.git@<tag>`; to update, the same with `--force` and the new tag |
| The org repo: pack and wiki | `<org>/jungle` | architects, by CODEOWNERS | cloned into `~/.jungle/cache/` on first use, and fast-forwarded at the start of every run |
| A repo's config | the repo's `.jungle/config.yaml` | the repo's team | `jungle init <org repo URL>`, merged as a PR |
| Credentials | the harness's own login | each developer | `claude`, once. No `.env` in the engine |

**The developer.** In a repo that's been onboarded:

```bash
uv tool install git+ssh://git@github.com/<owner>/jungle-code.git@<tag>   # once
claude                                                                   # log in once
jungle run "add refund limits"
```

✅ `jungle run` starts with two checks, run by code. **Prerequisites:** the adapter says whether its harness is installed and logged in, and whether `gh` is; if not, the run stops with the command that fixes it. **The engine's version:** `engine:` in the org config names the oldest jungle-code the org repo needs; an older install warns, naming the command that installs that version (for a tagged install, `uv tool install --force` with the tag `v<engine>`), and carries on.

**The org repo** holds the pack and the wiki, which have the same readers (every step) and the same owners (architects):

```
<org>/jungle
├── .jungle/config.yaml   # the org config: pack: ., harness, tiers, budget, rounds, repos:, engine:
├── .github/CODEOWNERS    # architects
├── agents/ workflows/ templates/ skills/ evals/                    # the pack
├── services/ features/ decisions/ standards/ lessons/ concepts/   # the wiki
└── changes/              # runs made here: standards, seeds, the weekly knowledge run, designs
```

- ✅ **The `wiki:` key goes.** The wiki is the pack's clone, and every step's prompt names it when the pack has pages. That's one key, one clone and one refresh where there were two.
- ✅ **Config has three layers,** as agents and workflows do: jungle-code's `jungle.yaml`, then the org repo's `.jungle/config.yaml`, then the repo's. `pack:` is read only from the repo you're in, or `$JUNGLE_PACK`. In the org repo the last two layers are the same file.
- **The gates keep the halves apart.** The wiki workflows' gates name only page folders, so a weekly run can't change an agent; a design is an ordinary PR to `agents/` or `workflows/`.
- ✅ `~/.jungle/packs/` folds into `~/.jungle/cache/`.

✅ **`jungle init`** is the designer, following a setup procedure in its skill (`skills/jungle-design/setup.md`). Org mode runs in an empty folder, which becomes the org repo's checkout. It runs interactively in Claude Code, which asks before each shell command, so the developer or architect approves every `gh` call (making a repo, setting branch protection) as it happens. It has two modes:

| | `jungle init`: the org, once, by an architect | `jungle init <org repo URL>`: a repo, once, by anyone on its team |
|---|---|---|
| Writes | `<org>/jungle`: the org config, CODEOWNERS, and branch protection requiring code owners' review | the repo's `.jungle/config.yaml`: `pack:`, and the `test_cmd`, `paths` and `setup_cmd` it finds in the repo |
| Proves | `jungle check` passes | in a fresh worktree, the setup command runs twice, and the test command passes on the main branch and fails with a failing test; and `jungle check` passes |
| Lands as | the repo, pushed to `main`; it proposes the `gh` login as owner and architect, so there's one question | a PR to the repo, which the team merges; and a `wiki-seed` run from the org repo's clone, whose one PR adds the repo to `repos:` with its first pages, for architects to merge |
| Ends with | the next commands, for the architect's own terminal: a `standards` run, `jungle design`, and the line teams onboard with. Each is its own run, so the session ends cleanly. Designing the org's first workflow comes first: teams need one to run | the install line for the rest of the team |

**Workflows and agents** aren't part of setup, but the first workflow is the next thing an architect does, because jungle-code has none for building code. An architect runs `jungle design "<what>"` in their checkout of the org repo, and the PR reaches every developer's next run, with nothing for them to do. A team can design in its own repo's `.jungle/`, and architects move what's useful to others into the org repo.

**Updates.** Merged changes to the org repo reach a developer at their next run, and the run's header records the org repo's SHA, as it does the pack's today. A change continued after the org repo moved runs its remaining steps with the new one. The engine updates by reinstalling from the new tag, with the command the `engine:` warning names; a tagged install is pinned, so `uv tool upgrade` keeps it where it is.

## 16. Build plan

Each phase is small, and its "done when" tests the substrate on real use.

**Done:** Phase 0 (agents as files, `jungle check`, `jungle gate`), the designer and `jungle design`, the workflow runner with `jungle run` and `jungle cost` (PR #5), the after-stop simplification (PR #6), Phase 1 (PRs #8–#17), and Phase 2 (PRs #18–#23).

### Phase 1: finish the substrate
- ✅ The lookup order: repo `.jungle/` → the pack → engine, for agents, workflows, templates and skills.
- ✅ The example pack (since removed): `tdd`, `dev_red` and `dev_green` move to `jungle_pack/`, the pack when none is named. `jungle design` tells the designer which layer it writes to. `JUNGLE_WORKFLOW_DIR` replaces `JUNGLE_ENGINE`.
- ✅ `pack:` in a repo's config: a path, `.` for a pack's own checkout, or a git URL cloned once into `~/.jungle/packs/`. The run header records the pack's SHA.
- ✅ Tiers, and moving up a tier on a failed check. Dev agents default to `balanced`.
- ✅ The `critic` agent, and `jungle check <doc> --template`: sections and word caps.
- ✅ The `wiki:` and `repos:` config keys, and the wiki path in every prompt.
- ✅ Move the AC-n red check out of `jungle gate` into the `tdd` example's own check script (since removed, with the example), drop `after:` from `for_each` items, and drop `skills.lock`.
- ✅ The step contract: every step's record in `.jungle/out/<step path>.json`, the full record in each later step's prompt, the whole script environment, scripts that write records, and a failed `run` step that goes `back_to` or stops.
- ✅ Run records beside the change: in `.jungle/runs/<id>/` during a run, pushed to `refs/jungle/runs/<id>` at each checkpoint; `jungle cost` reads them there. A passing check's report shrinks to its first line, to keep records small.
- ✅ **Done when** the designer writes a writer → critic → human workflow into a target repo's `.jungle/`, and it runs end to end on a real intent. Met on 2026-11-30: on a scratch repo, the designer wrote a `spec` workflow (a new `spec_writer`, the core `critic`, a human step) for $0.40, and "add a notes delete <id> command" ran through it for $0.76, the developer's review included. The interactive session isn't costed yet (§7).

### Phase 2: the wiki and the librarian
- ✅ The six page templates, the `librarian` and its `jungle-wiki` skill, and `jungle check` on a page's frontmatter keys.
- ✅ The weekly `knowledge` workflow, run by an architect in the wiki repo on the PRs merged since the last run (2026-12-01). It replaced the first design: a `knowledge.md` per change, written at the end of `tdd`, and `wiki-compile`, which folded them into batches.
- ✅ `tdd`'s green may change anything but the tests: `jungle gate --except tests`.
- ✅ `wiki:` as a path or a git URL, and `jungle sync`: read-only clones of the wiki and `repos:` in `~/.jungle/cache/`, the wiki's refreshed at the start of every run.
- ✅ The `wiki-seed` and `standards` workflows, and the page check in every wiki step's gate. `wiki-tidy` follows once there's something to tidy.
- ✅ **Done when** one repo is seeded, what merged there becomes wiki pages an architect merges, and a later run cites a page; and an architect seeds standards from a named source, then changes one and deletes one. Met on 2026-11-30 with the first design (a `knowledge.md` per change, folded into batches by `wiki-compile`), on two private scratch repos, a wiki and a small Python `product`. The weekly design met the middle part again on 2026-12-01 (below). A later run citing a page the weekly run wrote hasn't been run; a run reads the wiki the same way, whoever wrote the page. The first run:
  - `standards` seeded five standards from a named org guideline (a local file), then changed the timeouts one (the architect's hand edit at review went round the librarian and critic once) and deleted the money one, listing the page that cites it. Three PRs, each passing `jungle check`; architects merged.
  - `wiki-seed` seeded jungle-code itself: a service page and two decisions from its docs.
  - A `tdd` change in `product` wrote a `knowledge.md` proposing a concept page (money rounding, with the bank-reconciliation reason the code can't give). A batch gathered it and merged. A second batch with nothing to gather stopped, and continuing it after the next change merged gathered and compiled that one; it merged too.
  - That later change's `knowledge.md` cites `[money-rounding](concepts/money-rounding.md)` and a standard; its steps' records cite three standards, and its reviewer applied one.
  - Cost (`jungle cost --by workflow`): `standards` $0.80 over 3 changes, `wiki-seed` $0.11, `wiki-compile` $0.22 over 2 batches (gathering is free), `tdd` $2.88 over 2 changes, of which `knowledge` was $0.20 (`--by step`).
  - Not exercised: an interactive human session (no terminal, so `--no-chat`, with and without hand edits); CODEOWNERS enforcement (the file is there, without branch protection); a schedule (the cron recipe ran by hand); `tdd` under `for_each`; a source behind a login, such as Confluence (Phase 4's MCP); a refresh failing offline at run start (tests only).
- ✅ **The weekly design, run for real** on 2026-12-01, on the same repos. `wiki-seed` seeded `product` and recorded the commit it read. A developer's hand-made PR merged there (refunds after 30 days become store credit, because the card processor rejects older refunds). `jungle run --workflow knowledge "week 2026-12-01"` listed that one PR, and the librarian turned it into a feature page and a decision page, for $0.08; an architect merged the one PR. jungle-code, seeded before seeds recorded a commit, was skipped until it's seeded again. Green's `--except tests` ran in tests only.
- ✅ **The transient-information gates, run for real** on 2026-12-01: a hand-made PR capped instalment plans at 12, with "finance is still deciding" about 24 and a ticket number in its comment. The librarian kept both off the page and put them in its questions. The critic sent the page back twice, for a claimed invariant the code doesn't enforce, a section restating the code, and an unconfirmed requirement, then passed it: $0.72 for the week, against $0.08 for a page that passed first time.

### Phase 2.5: adoption
The design is §15. The decisions behind it were made on 2026-12-01: the engine is hosted in its private repo for now, the pack and the wiki share one org repo, each team onboards its own repo, and the command is `jungle init`.
- ✅ The engine installs as a tool. Its agents, workflows, templates, skills and `jungle.yaml` ship in the package, and releases are tags. Credentials come from the harness's login or the environment, so the engine's `.env` goes.
- ✅ The org repo:
  - config's three layers;
  - `wiki:` dropped, because the wiki is the pack's clone;
  - `~/.jungle/packs/` folded into `~/.jungle/cache/`;
  - the clone fast-forwarded at every run's start and by `jungle sync`.
- ✅ At `jungle run`'s start, the prerequisite check (in the adapter) and the `engine:` warning.
- ✅ `jungle init`, in both modes, with its setup procedure in `skills/jungle-design/`. `wiki-seed` adds its repo to `repos:`.
- ✅ §10, README and reference.md describe the org repo in place of the wiki repo.
- What the pack's first spec-to-test workflow needed from the engine (2026-12-05):
  - ✅ Workflows are folders, each with a `diagram.md` that `jungle check` generates and holds to its YAML (§4).
  - ✅ Skills pinned to their original repo's commit in config, rather than copied into the pack (§6). The designer may write a layer's `skills/` and its pins, so it no longer asks to.
  - ✅ `back_to` a `workflow` step: a verifier's finding for one piece of work sends that piece round red → green → review again (§4).
- **Done when:**
  - on a clean laptop, a developer goes from nothing to a PR in an onboarded repo with the install, a login and `jungle run`, with the minutes reported;
  - in a scratch GitHub org, an architect runs `jungle init`, and a team onboards two repos with `jungle init <url>`, both seeded into the wiki and merged, with time and cost reported;
  - a workflow an architect designs in the org repo reaches a developer's next run without the developer doing anything.
- **Run on 2026-12-05 with v0.1.1,** in the scratch org `jungle-code-org`, on the architect's own account and laptop. The second and third parts are met; the first isn't yet.
  - ✅ **The org and two repos.** The architect's `jungle init` created the org repo by 06:29 UTC. `billing` and `notes` were onboarded with `jungle init <url>`, and their config PRs and wiki-seed PRs were all merged by 06:48, 19 minutes later. `wiki-seed` cost $3.70 (`jungle cost` in the org repo's clone): $2.83 for `billing`, where the critic sent the first pages back with five findings, and $0.87 for `notes`. The interactive init sessions weren't costed (§7).
  - ✅ **A designed workflow reaches the next run.** `jungle design` wrote a `docs` workflow: a new `docs_writer`, the core `critic` with a new rubric, the vendored good-readme skill, and a human review. It merged at 07:21. At 07:24, `jungle run --workflow docs "document discount_cents in the README"` in `billing`, with no pull, sync or upgrade, fast-forwarded the pack's clone and recorded pack `74b1c89`, the merge. The run cost $0.34 and opened a PR. The writer checked the intent against the code: `discount_cents` doesn't exist, so it wrote "Discounts are not supported" and asked about the missing parameter under *Open questions*, rather than documenting something that isn't there.
  - ❌ **A clean laptop.** This hasn't been run. The run used the architect's own account, whose tools were already installed and logged in, and no `tdd` change was made in an onboarded repo.

### Phase 3: evals and the coach
- `jungle eval`, and 5–10 cases per core agent from real work.
- The `coach` and the `improve` workflow.
- **Done when** one coach PR has merged with an eval table showing the gain.

### Phase 4: the second harness, and MCP
- The Codex adapter, passing the same eval suites. MCP config translated per harness, with the preflight. Then Gemini.
- **Done when** `tdd` and the core workflows run the same on Claude and Codex, and an agent reads from an MCP server.

After Phase 4 there are no more phases. Workflows such as spec writing, triage and security are designer requests, picked up when needed ([IDEAS.md](IDEAS.md)).

## 17. Decided against, for now

- **A built-in roster of process agents** (PRD writer, planner, triage, …) and **two competing TDD flavours** to compare (2026-11-28). The designer builds them on demand; see IDEAS.md.
- **Our own MCP credential store and login commands** (2026-11-28). The harnesses already do the standard OAuth flow and store tokens.
- **A skills lockfile.** A pin in config, one commit per skill, is the lock.
- **Checks that prompt, and policing the developer's edits after a stop** (2026-11-28, PR #6). What the developer commits is theirs.
- **Approvers per step, and approval fields or commands.** The developer answers questions; the PR is the sign-off.
- **Stopping to ask questions while drafting.** Questions go into the document with a proposed answer.
- **Step kinds, workflow variables, or a shared store.** Steps pass data only through their records and files.
- **A schema for `data`** (2026-11-30). It's a loose map, documented by whoever writes it.
- **An orphan branch, `jungle-runs`, for hosts that refuse side refs** (2026-11-30). A second place for records; add it if a host the team uses refuses them.
- **Run records committed to the change** (2026-11-30). A plan's records run to 100–200 KB per change, and they'd stay in every repo's history; they ride beside it in a side ref instead.
- **Handing over a change mid-run seamlessly, or a checkpoint field** (2026-11-30). The pauses are the checkpoints; another machine continues from the last one, or starts again.
- **Living behaviour specs per capability** (OpenSpec's `specs/`). They'd duplicate the wiki and the tests.
- **OpenSpec or spec-kit as dependencies.** We borrow their layouts as templates.
- **A workflow framework** (checked 2026-11-27): LangGraph, CrewAI, Pydantic AI, DBOS, Prefect, Microsoft Agent Framework, Conductor and Archon each bring their own state store or model loop, and would replace only the cheap part of the runner. The runner-up is Apache Burr; look again on the signs in §4.
- **A standard workflow language** (checked 2026-11-27): Open Workflow, Amazon States Language, CWL, Argo, Open Agent Spec and GitHub Actions all need expressions for loops back or fan-out, and none has an agent step. We borrow their names: `needs`, `id`, `run`, `workflow`.
- **A database, a separate runs repo, or Temporal** (tried in PR #1). State stays in git.
- **A branch and PR per piece of work, or steps running at the same time.** Pieces run one after another on the change's branch; only a list of agents runs side by side.
- **Provenance fields or approval logs in wiki pages.** Git has them.
- **A `knowledge.md` per change, written at the end of `tdd` and folded into batches** (built in Phase 2, replaced 2026-12-01). It ran after every piece of a plan, and the wiki shouldn't change that often. One weekly `knowledge` run reads the merged PRs instead, and an architect merges one PR.
- **Forking the engine per org** (2026-12-01). Everything org-specific lives in the org repo (§15).
- **A wiki repo separate from the pack** (2026-12-01). The two have the same readers and the same owners. One repo needs one key, one clone and one refresh.
- **Architects onboarding repos in bulk** (2026-12-01). A team onboards its own repo with `jungle init <url>`, and architects merge its wiki PR.
- **Designing an org's workflows during setup** (2026-12-01). It's its own session, `jungle design`, right after.
- **An example pack with a `tdd` workflow** (Phase 1, removed 2026-12-31). As the default workflow, it drew one process's rules, such as `AC-n` test names and one tool's output format, into the engine.
- **The Agent Client Protocol for adapters:** worth another look past four adapters.
