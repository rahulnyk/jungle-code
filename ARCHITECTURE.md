# Jungle Code — Architecture

_Status: proposal · 2026-11-26 · Builds on [DESIGN.md](DESIGN.md). Its decisions on PRD drafting, escapes and the wiki still hold, except that there are no approvers: the developer answers every open question. This replaces its approvals, the close command each developer had to run, and its "Pipeline changes" and "Order of work" sections._

Jungle Code takes a change from an intent to merged code and updated knowledge. Agents run in whichever coding harness is configured, such as Claude Code, Codex or Gemini CLI. Each step leaves a file in git. One developer drives each change and answers the questions agents raise. Every run feeds a loop that improves the agents, and evals measure each improvement.

## 1. The shape

```mermaid
flowchart LR
    subgraph change["A change, in its target repo"]
        direction TB
        I["intent.md<br>person · ticket · alert"] --> T["triage<br>picks a workflow"]
        T --> P["prd.md<br>prd_writer"]
        P --> PL["plan.md<br>planner"]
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
| **Workflows** | YAML: steps over artifacts | OpenSpec's artifact graph and change folders; the playbook's "every stage commits an artifact" | a loader and the next-step rule |
| **Agents** | `agents/<name>.md`: frontmatter and a prompt | Claude Code's subagent file format | nothing |
| **Skills** | Agent Skills (`SKILL.md`), pinned | the agentskills.io standard; mattpocock/skills and any other source | a lockfile and a folder copy |
| **Harness adapters** | one function per harness | spec-kit's integration adapters | about 40 lines each |
| **Orchestrator** (Akela) | runs steps, checks, budgets, the ledger | today's `pipeline.py` | the workflow loop |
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
| 6 | Minimum overhead | One command moves a change on. State lives in files and git. Few automatic checks. No approvers: the run stops only when it needs the developer. | 4, 9 |
| 7 | Human in the loop | The developer answers open questions and checks the plan before build. Existing PR review and the wiki batch do the rest. | 9 |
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
  questions.md    # exists only while questions are open; the developer answers them
  runs/           # run records, one file per run (§13)
```

The files between the intent and the plan depend on the workflow (§4). For example, OpenSpec-style changes have `proposal.md` and `specs.md` where this folder has `prd.md`.

Change folders stay where they are after merge, as the record. Nothing moves them to an archive, since that would cost another commit in the target repo.

- **IDs and branches.** The change ID is the folder name: a ticket key such as `PAY-412`, or a slug. The branch is `jungle/<id>`, pushed whenever a run stops, so anyone can fetch it and continue with `jungle run <id>`. Nothing assigns IDs centrally; if two people pick the same slug, git says so on push.
- **Brownfield by default.** Every step reads the target repo's `AGENTS.md`, the relevant wiki pages and the code. `AGENTS.md` is the repo's conventions file, the harness-neutral version of `CLAUDE.md`, not an agent definition. The PRD's *How it works today* section cites code; when the wiki and code disagree, the code wins. The plan names the files that change. Nothing is specified beyond what the change touches.
- **Questions stop the run.** Any agent can write `questions.md`. The run pauses as `needs_spec`, and the developer answers, asking whoever knows. `jungle run` then re-runs the step that asked, with the answers, and that step folds them into its file.
- **Intents come from anywhere**, including a person, a ticket or a monitoring alert (playbook Stage 6). The harness doesn't care who wrote `intent.md`.

## 4. Workflows

A workflow is a set of steps linked by `needs`. A step is done when its file exists, and it's ready when everything it needs is done. The orchestrator works this out from git alone, so a run can stop for a day while the developer chases an answer, then resume with no database and no workflow engine.

```yaml
# workflows/openspec-tdd.yaml: lean and delta-first, after OpenSpec
name: openspec-tdd
steps:
  - id: proposal
    agent: prd_writer
    needs: [intent.md]
    writes: proposal.md          # why, what changes, impact
    template: openspec/proposal.md
  - id: specs
    agent: prd_writer
    needs: [proposal.md]
    writes: specs.md             # ADDED / MODIFIED / REMOVED requirements, scenarios numbered AC-n
    template: openspec/spec-delta.md
  - id: plan
    agent: planner
    needs: [specs.md]
    writes: plan.md              # design and pieces of work in one file
    template: openspec/plan.md
    pause: true                  # the developer checks the plan before the costly build
    skills: [codebase-design]    # step override; the agent's own skills still load
    model: deep                  # step override
    # harness: codex             # step override
  - id: build
    kind: tdd                    # red → green → review per piece of work; ends with a PR
    needs: [plan.md]
    pieces: plan.md              # where the pieces of work are listed
    agents: {red: dev_red, green: dev_green, review: [reviewer, security]}   # review agents work side by side
```

A workflow ends at the PR. Knowledge is compiled later, in batches across repos (§10), so developers have no close step to remember.

- **Templates make agents reusable.** A step's `template` is the file its agent fills in, as in OpenSpec's schemas. So `prd_writer` writes a PRD, an OpenSpec delta or a spec-kit spec, depending on the step. Templates live in jungle-code's `templates/`.
- **Shipped workflows:** `openspec-tdd` (above) and `speckit-tdd`, compared in §16, plus `small` (build only, which is what v0.1 runs today).
- **Choosing one:** `triage` picks a workflow from the intent, and `--workflow` overrides it. Triage picks from existing workflows; it never invents one at run time.
- **New workflows** are written by hand (`jungle design` helps), or proposed by the coach from existing agents (§11). Either way they land as a PR like any other config change.

**Step kinds.** `kind` says how a step runs. There are two:

| Kind | Runs | Done when |
|---|---|---|
| `agent` (the default, so you never write it) | one agent, which writes one file | the file exists and passes its check |
| `tdd` | `dev_red` → `dev_green` → the review agents side by side, for each piece of work in `plan.md`; at most 3 rounds each; pieces run in parallel where possible; one branch and PR per piece | every piece has an open PR |

A kind is a Python function `(change, step) -> outcome`, registered by name. Add one only when a workflow needs control flow that "one agent, one file" can't express. The likely next one is `command`, which runs a script such as a migration check. YAML has no loop or branching syntax.

**Parallel agents.** One run can have several agents working at once, at four levels:
- **Steps:** every ready step runs, so steps that don't need each other run at the same time. A `threat_model` step for `security` that needs only `prd.md` would run alongside the planner. The run stops for the developer once nothing else can run.
- **Pieces of work:** the planner writes what each piece waits for (`after: W1`) into `plan.md`. The `tdd` step runs every piece that isn't waiting at the same time, each in its own worktree and branch cut from the change branch. The planner makes pieces that touch the same files wait on each other, and the developer can correct that when they check the plan. Merge conflicts show up in the PRs, as they would between people.
- **Review:** a piece's review agents read the same diff side by side, and a blocker from any of them sends the change back to green.
- **Inside an agent:** it may use its harness's own subagents.

`parallel` in config (default 3) caps how many agents run at once in a run, and they all share the change's budget. Agents that write code each get their own worktree. Document steps share the change's worktree, and the orchestrator commits each one's declared file in turn. Separate changes are separate runs, so a developer can also run several changes at once.

**What the orchestrator does for each step:**
1. Resolve the config: step overrides, then the agent file, then repo config, then harness defaults.
2. Check out the change branch in its worktree.
3. Copy the agent's skills and MCP config into the worktree, kept out of git (§6).
4. Build the prompt: the agent's prompt, the input files, where to write the output, and the wiki path.
5. Call the harness adapter.
6. Run the checks (§9).
7. Add the step to the run record, and commit it with the output as `agent-harness`.
8. If `questions.md` has open questions, or the step has `pause: true`, stop for the developer. Whenever the run stops, push the branch.

**No approvers.** When a run stops, the developer reads what's there, edits any file they want, and runs `jungle run <id>` to continue. Their edits are ordinary commits, and they become learning data (§11). Sign-off happens where it already does: code review on the PR.

**Interruptions.** A run is a process on a laptop, so it can be put to sleep or killed.
- **Sleep:** while a run is going, `jungle run` keeps the Mac awake with macOS's own `caffeinate -i -w <pid>` (`systemd-inhibit` on Linux). Closing the lid still sleeps it. After a short sleep, the harness retries its dropped API call and the step carries on.
- **Interrupted steps:** each step writes a `started` line to the run record before it begins. A `started` line with no result after it means the step never finished, because the laptop slept too long or the process died. The next `jungle run <id>` throws away that step's uncommitted leftovers and reruns it. With no interrupted step, any uncommitted changes are the developer's, and they're committed as theirs. Finished steps are already committed, so they never rerun.
- **One run per change:** a lock file holds the run's process ID. A second `jungle run` on the same change refuses, and a lock left by a dead process is cleared.
- **Cost:** an interrupted step never reports its cost, so the ledger slightly undercounts. Its `started` line still shows it happened.
- **Long unattended runs belong off the laptop.** A change's state is all in git, so the same `jungle run <id>` can continue it in a GitHub Actions job or on a cloud machine.

**The runner's limits.** The runner is a small loop, about 150 lines, not a workflow engine. It does five things:
1. find ready steps from the files in git;
2. run them, up to `parallel` at a time;
3. check, record and commit each one;
4. stop when a step pauses, asks questions or fails, or nothing is ready;
5. resume from git, following the interruption rules above.

It never gets any of these:
- timers or schedules, which cron and CI handle;
- retry policies beyond the fixed retries in §9;
- signals from outside, since the developer runs `jungle run`;
- state outside git;
- workers on other machines;
- branching, loops or expressions in YAML.

Needing any of these is the cue to adopt a library rather than grow the loop. The first candidates would be Temporal as the executor, or DBOS, a Python library that keeps workflow state in a database.

## 5. Agents

One Markdown file per agent, in the same format as a Claude Code subagent:

```markdown
---
name: planner
description: Writes plan.md, design included, from prd.md, grounded in the code.
model: deep           # a tier or an exact model ID
tools: read           # read | write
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
| `spec_reviewer` | Mang the bat | Checks requirements, plan and tasks against each other, and that every `AC-n` has a task (spec-kit's analyze) | balanced |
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

- **Interactive skills** such as the grilling ones need a person. They run only in interactive steps (`jungle new`, `jungle design`), where the adapter starts the harness's normal UI. In headless steps, questions go to `questions.md` instead.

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
- **Preflight.** `jungle run` starts with a preflight, and `jungle login` runs it on its own. For every MCP server that the workflow's agents name, it checks that a credential is stored and works, by connecting and listing tools. If not, it logs in right there: the browser for `oauth`, a hidden prompt for `ask`. It also checks that the harness is installed and logged in, and that the target repo is reachable. It fixes what it can and reports the rest in one line each, with the fix, as Bagheera's pre-flight does. Because it runs before any agent, a run never stops halfway for a login. If a token is revoked mid-run anyway, the step fails, the run pauses, and `jungle login <server>` fixes it.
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
parallel: 3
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
4. A step that fails its check retries once on the next tier up.

That's all the routing. The coach recommends tier changes when evals show a cheaper tier passing just as often (§11).

**The ledger.** Each step attempt adds one line to the run record in the change folder (§13):

```json
{"change":"PAY-412","step":"plan","agent":"planner","harness":"claude","model":"claude-opus-5-5","config":"a1b2c3","attempt":1,"tokens":{"in":81200,"out":6100,"cached":64000},"usd":1.84,"secs":212,"outcome":"done"}
```

- **Dollars:** Claude reports dollars directly. Codex and Gemini report tokens, which are priced from a pinned copy of LiteLLM's `model_prices_and_context_window.json`.
- **Config version:** `config` is the harness config's git SHA, so outcomes can be tied to the prompt and skill versions that produced them.
- **Reports:** `jungle cost [<change>] [--by agent|workflow|model|developer] [--since …]` fetches every repo in `jungle.yaml` and prints a table for the whole team. The PR description gets one cost line.
- **Budgets:** each agent has a per-attempt budget (`budget_usd` in its file), and each change has a total (config). Reaching the change budget pauses the run as `needs_human`.
- **The cost of improving:** `jungle eval`, `jungle improve` and `jungle compile` print what they spent and put it in the PR they open.
- **Dashboards are deferred.** All three harnesses export OpenTelemetry, so they can feed Langfuse when a dashboard is needed. The ledger stays the record.

## 8. Harness adapters

An adapter is one function, `run(agent, prompt, cwd, model) -> StepResult(usd, tokens, session_id, transcript)`, plus an `interactive(prompt, cwd)` for interactive steps. Adapters sit in a dict keyed by harness name. Today's `roles.run_role` becomes the Claude adapter unchanged.

| | Claude Code | Codex | Gemini CLI |
|---|---|---|---|
| Headless run | Agent SDK `query()` (today) | `codex exec --json` | `gemini -p --output-format json` |
| Model | `model=` | `-m` | `-m` |
| Read-only or write | allowed tools and sandbox | `--sandbox read-only` / `workspace-write` | sandbox and approval mode |
| Usage | `total_cost_usd` | `usage` on `turn.completed` | `stats.models.*.tokens` |
| Skills folder | `.claude/skills/` | `.agents/skills/` | `.gemini/skills/` |
| MCP servers | `mcp_servers=`, credentials in memory | `-c mcp_servers.<name>…` overrides; token through `bearer_token_env_var` | `.gemini/settings.json` in the worktree, referring to `$VAR`s |
| Repo instructions | `CLAUDE.md` containing `@AGENTS.md` | `AGENTS.md` | `AGENTS.md`, via its settings |

Three rules keep adapters small and harnesses interchangeable:

1. **Outputs are files.** Agents write their artifact, `questions.md` and `review.json` into the worktree, and the orchestrator validates them. An adapter may use its harness's native output schema (Claude's `output_format`, Codex's `--output-schema`), but nothing depends on it.
2. **Checks run outside the harness.** They are git diff scope checks and commands. Claude's `path_guard` hook stays as early feedback only.
3. **Harness features stay inside the agent.** An agent may use subagents, hooks or plugins in its own run, but the orchestrator never relies on them.

`AGENTS.md` is the one instructions file in each target repo, and `CLAUDE.md` imports it, so every harness reads the same rules.

## 9. Checks and the human in the loop

**Automatic checks.** There are few of them, they cost little, and they're deterministic:

| Check | When | On failure |
|---|---|---|
| The output file exists and has its sections and word caps (one check script, shared with the wiki) | after any step that writes a file | retry once with the error |
| Red changed only tests, and the new tests fail | `dev_red` | retry |
| Green changed only source, and the suite passes | `dev_green` | retry, then the next tier up |
| The review has no blocker or major finding | `reviewer` | back to green, at most 3 rounds |
| `questions.md` has open questions | any step | pause for the developer: `needs_spec` |
| The change budget is reached | any step | pause: `needs_human` |

**The developer is the one person in a run.** There are no approvers per step. A run stops for the developer only in these cases:

| When | The developer |
|---|---|
| `questions.md` has open questions | answers them, asking whoever knows, then runs `jungle run` |
| After the plan, in workflows that set `pause: true` | reads the plan, edits it if needed, then runs `jungle run` |
| A check keeps failing, or the budget runs out | fixes, re-scopes or drops the change |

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
| The developer's edits to `prd.md` or `plan.md` before continuing | what the drafter got wrong, in the developer's own words |
| Check failures, retries and tier escalations | where an agent is weak or underpowered |
| Review findings, and which got fixed | what the developer agents keep missing |
| Escapes: questions raised at build or review, after the plan (DESIGN.md) | gaps in drafting or in the wiki |
| `needs_human` pauses and their reasons | where the workflow doesn't fit |
| Cost and time per step, against the outcome | where money is wasted |

The orchestrator writes these into the run record as the run happens, and the record is committed with the change (§13). Transcripts don't need to leave the laptop.

**The coach** runs in batches: `jungle improve`, weekly, run by whoever owns the harness and later by CI. It reads the last 30 days of run records across every repo in `jungle.yaml` (§13), along with the current agents, workflows and skills. It also reads the harness's recent PRs, so it doesn't repeat a proposal that's open or was turned down. Each proposal states its evidence (run IDs) and becomes a PR:

| Proposal | Lands in | Bar |
|---|---|---|
| A change to an agent's prompt or skills | `agents/*.md`, `skills.lock` | seen in at least 2 runs; the agent's eval pass rate doesn't drop |
| A rule for a repo | that repo's `AGENTS.md` | seen at least twice (the playbook's rule) |
| A new eval case | `evals/<agent>/` | every escape, and every defect a person caught |
| A tier change | agent frontmatter | evals: same pass rate for less money, or a gain worth the cost |
| A new or changed workflow, built from existing agents | `workflows/` | a repeated `needs_human` with the same cause |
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
| A change: `intent.md`, `prd.md`, `plan.md`, `questions.md`, and its run records in `runs/` | the target repo, `changes/<id>/` on branch `jungle/<id>` | pushed whenever a run stops; merged with the PR |
| Transcripts | the laptop, `~/.jungle/transcripts/`, kept 30 days | not shared |
| Worktrees and the cache of fetched repos and skills | the laptop | not shared; safe to delete |
| Credentials: MCP tokens, the model API key | `~/.jungle/credentials.json`, mode 600 | never |

- **Nothing that matters lives only on a laptop.** Change IDs, artifacts and run records are all in the target repo. A laptop holds caches and transcripts.
- **Run records ride with the change.** A run record holds the ledger, check failures, review findings, questions, the developer's edits and the wiki pages read. Each run writes `changes/<id>/runs/<run-id>.jsonl`, where the run ID is a timestamp, and commits it alongside the step's own output. That means no second repo and no extra commits or PRs. The record goes up with the branch and merges with the PR. A run writes one file per branch it works on, so piece PRs never conflict. `.gitattributes` marks `changes/*/runs/` as generated, so GitHub folds the files away in review. Records quote code, which is fine because they stay in the repo the code came from.
- **Compiling across repos.** `jungle.yaml` lists the target repos. `jungle compile`, `jungle improve` and `jungle cost` fetch each one into the local cache and read with `git show`, with no checkout needed. They read the default branch and any unmerged `jungle/*` branches, so abandoned and in-progress runs count too. Today an architect runs them on a laptop. Later a scheduled CI job runs the same commands with read access to the repos.
- **Stale laptops show up.** Each ledger line carries the jungle-code SHA it ran with.
- **Config layers,** first match wins: command-line flags (`--harness`, `--model agent=…`, `--workflow`), then the target repo's `.jungle/`, then jungle-code's `jungle.yaml` and defaults. The coach proposes repo-level changes when the evidence comes from one repo, and default-level changes when it shows up across repos.

## 14. Commands

```
jungle new "<idea>"              # interactive intent capture in your harness → changes/<id>/intent.md
jungle run <id | "task">         # preflight, then start or continue; runs until it needs the developer
jungle login [<server>]          # the preflight on its own: log in to MCP servers, store credentials
jungle logout [<server>]
jungle check <file>              # the one check script: sections and word caps, for artifacts and wiki pages
jungle cost [<id>] [--by …]       # across every repo in jungle.yaml
jungle eval <agent> [--against main]
jungle seed <repo> | jungle tidy
jungle compile                   # scheduled: wiki batch from changes merged across the repos
jungle improve                   # scheduled: coach proposals as PRs
jungle design "<what you want>"  # interactive: a new agent or workflow, built from existing ones where possible
```

## 15. What changes in today's code

- **`roles.py`:** the `ROLES` table becomes `agents/*.md`. `run_role` becomes the Claude adapter, unchanged.
- **`pipeline.py`:** `build()` becomes the `tdd` step kind. The new parts are the workflow loop, about 100 lines covering ready steps from git, running them in parallel, checks, the ledger and pauses.
- **Temporal mode is gone:** `worker.py` and the `temporalio` dependency were removed (§17).
- **`test_pipeline.py`:** same pattern, a fake adapter and everything else real.

## 16. Build plan

Each phase ends with something people use, and each later phase is measured by the evals the earlier ones produced.

### Phase 0: formats and the CLI

- **Agent files.** `dev_red`, `dev_green` and `reviewer` move from `ROLES` and `roles/*.md` into `agents/*.md`, and `run_role` reads them. This adds `pyyaml`, the one new dependency.
- **`jungle.py`, the CLI, starting with `jungle check`.** It validates agent and workflow files: their fields, that every agent, skill and template they name exists, and that `needs` has no cycles. It also prints a workflow's step graph.
- **One format reference,** `skills/jungle-design/reference.md`, describes every file format, for people and for the designer alike.
- **Done when** today's tests pass with agents loaded from files, and `jungle check` passes on them.

### Phase 1: the designer, and two TDD workflows

1. **The `designer` agent and its `jungle-design` skill, written by hand.** The skill's procedure:
   - interview the person briefly;
   - list the agents, workflows, templates and skills that exist, and reuse before creating;
   - write the files;
   - run `jungle check` until it's clean;
   - write two or three eval cases for any new agent.

   `jungle design "<request>"` opens it interactively in jungle-code.
2. **The designer builds both TDD workflows,** with their templates and the agents they need: `prd_writer`, `planner` and `spec_reviewer`.
   - The templates are adapted from OpenSpec and spec-kit. Both are MIT-licensed; keep their notices and the upstream commit in `templates/`.
   - A person reviews each result as a PR. Wherever we have to fix its output by hand, the fix becomes one of its eval cases.

   | | `openspec-tdd`: lean, delta-first | `speckit-tdd`: thorough |
   |---|---|---|
   | Requirements | `proposal.md` (why, what, impact), then `specs.md`: ADDED / MODIFIED / REMOVED requirements with GIVEN/WHEN/THEN scenarios | `spec.md`: user stories and acceptance scenarios. Anything unclear goes to `questions.md` (spec-kit's clarify). |
   | Plan | `plan.md`: design and pieces of work in one file | `plan.md`: design, data model, contracts, and a check against `AGENTS.md` (spec-kit's constitution). Then `tasks.md`, with parallel tasks marked `[P]`. |
   | Before build | the developer reads `plan.md` | `spec_reviewer` checks the three files against each other and that every `AC-n` has a task (spec-kit's analyze), then the developer reads |
   | Build | `tdd`, with pieces from `plan.md` | `tdd`, with pieces from `tasks.md`; `[P]` tasks run in parallel |

   Both number their scenarios `AC-n`, so one red gate serves both.
3. **The workflow runner:**
   - ready steps worked out from git;
   - the `agent` and `tdd` kinds, with `template`, `pieces` and `pause`;
   - `questions.md` → `needs_spec`;
   - run records in the change folder;
   - `jungle run` and `jungle cost`;
   - the interruption rules: `started` lines, keeping the laptop awake, and the run lock;
   - a red gate that checks every `AC-n` in a piece has a test named with it, and that the test fails.

   Today's `build()` becomes the `tdd` kind.
4. **Skills binding:** `skills.lock` and the per-step copy, so workflows can use skills such as mattpocock's `tdd`.
5. **Done when** both workflows run end to end on one real brownfield repo, on the same three intents: a bug, a small feature and a medium one. We compare cost, questions raised, the developer's edits, review rounds, and whether the PR merged. That decides whether to keep one workflow, or both for different sizes of change.

### Phase 2: evals and the coach

- `jungle eval`, with `--against`. The first suites:
  - the designer's, from Phase 1's reviewed PRs;
  - `dev_green`'s and `reviewer`'s, from git history;
  - `prd_writer`'s and `planner`'s, from the developer's edits in Phase 1 runs.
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
- **A database or a separate runs repo:** run records ride with the change in git, and `jungle.yaml` says where to look.
- **Temporal:** tried in PR #1 and removed. It needs a server, it keeps a second copy of each run's state alongside git, and on a laptop its worker sleeps with the machine anyway. It stays in git history in case central execution ever needs it.
- **A workflow library,** as long as the runner stays within its limits (§4).
- **An OS keychain for credentials,** for now. The credentials file is enough to start.
- **Composing workflows at run time:** triage picks, and the coach proposes through PRs.
- **The Agent Client Protocol for adapters:** worth another look if we pass four adapters.
- **Provenance fields or approval logs in pages:** git has them (an owner's decision).
