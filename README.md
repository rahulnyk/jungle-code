# Jungle Code

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo/logo-dark.svg">
  <img src="docs/logo/logo.svg" alt="Jungle Code" width="320">
</picture>

Workflows of coding agents that take a change from an intent to a pull request, with every check run by code and the team's knowledge kept in a wiki.

**▶ [Read the explainer](https://rahulnyk.github.io/jungle-code/explainer.html)**: what Jungle Code is and how it fits together, on one interactive page.

Jungle Code is a substrate, not a fixed process: a small engine (the runner, checks, state in git, harness adapters, cost) plus a few core agents. Your org's own agents and workflows are written by the designer, on request, and live in your org repo. Today it drives Claude Code; Codex and Gemini CLI are planned.

## Why

- **Agents drift, so code checks them.** A step's scope and its tests are verified by `jungle gate`, never by trusting the agent's word.
- **Agents never stop to ask.** Questions go into the document's *Open questions* with a proposed answer, and you answer them together at a human step. The PR is the sign-off.
- **Nothing lives only on a laptop.** Code and documents are on the pushed branch; the run record is in a side ref, never in your diff. A stopped run continues with `jungle run <id>`, on any machine.
- **Cost is visible.** Every attempt's cost is in the run record (`jungle cost`), and agents start on the cheapest model tier that does the job.
- **No forks.** Everything org-specific (config, agents, workflows, wiki) sits in one org repo.

## What it does

```mermaid
flowchart TD
    I["intent: jungle run '&lt;task&gt;'"] --> W["workflow from the pack"]
    W --> PR["draft PR: code and changes/&lt;id&gt;/"]
    PR -->|last commit removes changes/&lt;id&gt;/| M["merged"]
    M -->|weekly: knowledge workflow| K[("wiki in the org repo")]
    K -.->|read by every step| W
```

jungle-code has no workflow of its own for building code. An org's first step is to describe how it works, such as "tests first, then the code, with a review of each", and the designer writes the workflow, with checks for the org's own test tools:

```bash
jungle design "how we take a task to a pull request: …"
```

Core agents (`agents/`): `designer` (writes agents, workflows and templates), `critic` (checks documents against a rubric and the wiki, citing its pages; the designer puts one in every workflow unless told otherwise), `reviewer` (hunts bugs in a change), `librarian` (keeps the wiki). The `coach`, which improves agents from run records, isn't built yet (Phase 3). More ideas, not commitments, are in [IDEAS.md](IDEAS.md).

## How it works

Four step types (`agent`, `run`, `workflow`, `human`) and four control fields (`needs`, `check`, `back_to`, `for_each`) build every workflow. The runner makes the worktree and branch, commits and pushes each step, opens the PR as a draft, and marks it ready at the end. Details: [docs/how-it-works.md](docs/how-it-works.md). The full design is [ARCHITECTURE.md](ARCHITECTURE.md).

## Set up

You need `git`, [`uv`](https://docs.astral.sh/uv/), the [`gh`](https://cli.github.com/) CLI and [Claude Code](https://claude.com/claude-code), logged in. Jungle Code keeps no credentials of its own; `jungle run` checks these first and prints the command that fixes what's missing.

```bash
uv tool install git+ssh://git@github.com/<owner>/jungle-code.git@<tag>
jungle --version
```

To update, run the same command with `--force` and the new tag. The install is pinned to its tag, so `uv tool upgrade` keeps it where it is; `jungle run` names the command when the org repo's `engine:` needs a newer one.

An architect sets up the org once, in an empty folder that becomes the org repo; then each team onboards its repo from its checkout:

```bash
mkdir jungle && cd jungle && jungle init     # architect, once per org
jungle init git@github.com:<org>/jungle.git  # team, once per repo
```

More in [docs/org-and-wiki.md](docs/org-and-wiki.md).

## Try it

In a git repo whose committed `.jungle/config.yaml` sets `test_cmd`, such as `uv run pytest -q` or `mvn -B test`, `paths` if they aren't `src/` and `tests/`, and `setup_cmd` if a fresh worktree needs more than its committed files (`jungle init <org repo URL>` writes all three). `jungle run` asks which workflow to use, or takes `--workflow`:

```bash
jungle run "add a slugify(text) function that lowercases, trims and joins words with hyphens"
jungle cost --by agent
```

A timeline shows each step's time, cost, model and findings. At a human step, answer the questions in the documents on the branch or in replies on the PR, then `jungle run <id>`. Every stop ends with *Next steps*. Typing `jungle` alone in a terminal opens a menu.

## Commands

| Command | Does |
|---|---|
| `jungle run <id \| "task"> [--workflow w] [--chat] [--model [AGENT=]MODEL]` | start or continue a change |
| `jungle cost [<id>] [--by change\|agent\|model\|step\|workflow]` | what changes cost |
| `jungle discard <id>` | close the PR, delete branch and worktree; keep the record |
| `jungle design "<request>"` | the designer writes an agent, workflow or template |
| `jungle check [files] [--template t] [--mermaid]` | validate agents, workflows and documents; `--mermaid` writes each folder workflow's `diagram.md` |
| `jungle gate --only DIR \| --except DIR --expect pass\|fail [--test-cmd CMD]` | a step's scope and test check |
| `jungle init [<org repo URL>]` | set up the org repo, or onboard this repo |
| `jungle sync` | refresh clones of the org repo and `repos:` |

## Docs

- [docs/how-it-works.md](docs/how-it-works.md): checks, the run record, human steps, models and cost
- [docs/org-and-wiki.md](docs/org-and-wiki.md): the org repo, packs, config layers, the wiki and its weekly run
- [docs/repo-map.md](docs/repo-map.md): what each file in this repo is
- [ARCHITECTURE.md](ARCHITECTURE.md): the design and build plan · [AGENTS.md](AGENTS.md): rules for working on this repo
- `skills/jungle-design/reference.md`: every file format

## Status

Phases 0–2 are done and Phase 2.5 (adoption) is built, but its "done when" hasn't been run on a clean laptop. Phase 3 (evals and the `coach`) and Phase 4 (Codex, MCP, then Gemini) aren't built. See [ARCHITECTURE.md](ARCHITECTURE.md) §16.

To do:

- Run Phase 2.5's "done when" on a clean laptop.
- Phase 3: evals and the `coach`, which proposes changes from run records.
- Phase 4: Codex, then Gemini CLI adapters. Claude Code is the only harness today. Skills already use the Agent Skills format, which all three read.
- Reports for what run records already hold: review findings, stops, and steps that moved up a model tier.
- Jungle doesn't scan a skill's content, so a person reviews a skill before pinning it.

## Working on jungle-code

```bash
uv sync
uv run pytest -q          # offline, costs nothing
uv run jungle check       # after editing an agent, workflow or template
uv tool install -e .      # a `jungle` that follows this checkout
```
