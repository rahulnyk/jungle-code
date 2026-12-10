# Jungle Code

An autonomous coding harness built on the Claude Agent SDK: workflows of agents take a change from an intent to a PR. Each role is played by a character from Kipling's *The Jungle Book*.

## The pack

Jungle Code is a substrate: a small engine, five core agents, and formats for everything else. An org's own agents and workflows are written by the designer, on request.

| Character | Role | Status |
|---|---|---|
| **Akela**, the pack leader | The workflow runner: checks, loops, state in git, the ledger (`jungle run`, `pipeline.py`) | ✅ |
| **Tha**, First of the Elephants, who made the Jungle | Designer: writes agents, workflows and templates, reusing what exists first (`designer`, `jungle design`) | ✅ |
| **Rikki-Tikki-Tavi**, the mongoose | Reviewer: hunts bugs in a code change (`reviewer`) | ✅ |
| **Mang**, the bat | Critic: checks documents against the rubric its step gives it (`critic`) | ✅ |
| **Baloo**, the bear | Librarian: keeps the wiki, turning each week's merged PRs into pages, and drafts standards for architects (`librarian`) | ✅ |
| **Kotick**, the White Seal | Coach: learns from runs and proposes better agents, with eval tables (`coach`) | Phase 3 |
| **Mowgli**, the man-cub | The example pack's `tdd` workflow: `dev_red` writes failing tests, `dev_green` makes them pass | ✅ |

Raksha, Bagheera, Hathi, Kaa and Chil wait in [IDEAS.md](IDEAS.md) for a team that needs them. The wiki is *The Law of the Jungle*. In code, agents keep functional names (`dev_red`, `reviewer`, …) so they're obvious at 3am. The architecture is in [ARCHITECTURE.md](ARCHITECTURE.md).

**`jungle run "<task>"`** starts a change named after the task and runs the example pack's `tdd` workflow on it: `dev_red` (writes failing tests) → `dev_green` (makes them pass) → `reviewer`. If the reviewer finds a blocker, the change goes back to `dev_green`, for at most 3 runs of green. Every check is run by code, not by trusting the agent:

- **Red** may change only files under `tests/`, and the new tests must fail (`jungle gate --only tests --expect fail`). For a piece of work, each `AC-n` needs a failing test named with it (`jungle_pack/workflows/tdd/tdd_red.py`).
- **Green** may change anything but the tests, such as the code and the README, and the whole suite must pass (`jungle gate --except tests --expect pass`). What `.gitignore` names, such as `.env` and `.venv/`, is out of reach anyway.
- **Review** reports findings. Anything rated `major` or `blocker` sends the change back.

Agents only edit files and write their step output. The runner makes the worktree and branch, commits and pushes each step, opens the PR as a draft at the first push so you can follow the run on GitHub, keeps the run record beside the change in the side ref `refs/jungle/runs/<id>`, never in the change itself, and marks the PR ready for review at the end. A run that stops, for a check that keeps failing, the budget or a human step, continues with `jungle run <id>`, on this laptop or another.

## Files

| File | What it is |
|---|---|
| `agents/*.md` | The core agents, one file each: frontmatter (model, effort, tools, budget) and its prompt |
| `workflows/` | The core workflows, run in the org repo, each a folder with its `diagram.md`: `wiki-seed`, `knowledge` and `standards`; and the scripts they share, `wiki_merged.py` and `wiki_pages.py` |
| `templates/` | The core templates: `standards_rubric.md` and `knowledge_rubric.md` (the critic's, for standards and for pages), and the six wiki page types in `templates/wiki/` (OKF frontmatter, sections, word caps) |
| `skills/jungle-wiki/` | The librarian's skill: page types, the five tests a page must pass, the rules, how to cite |
| `roles.py` | Reads agent files; `run_role()` and `interactive()` are the only code that calls a model |
| `pipeline.py` | The workflow runner: state from the run record, steps, checks, loops, human steps, the lock, and `jungle cost` |
| `jungle_pack/` | The example pack: `dev_red` and `dev_green`, and the `tdd` workflow's folder (red → green → review), with `tdd_red.py`, its red check, and `diagram.md`. It's the pack unless a repo's config names your org's |
| `pyproject.toml` | The package: the engine's code and its files, built with hatchling so the wheel keeps the repo's layout |
| `jungle.yaml` | The engine's defaults: the harness and its model tiers, rounds, the change budget, the test command and paths. The org config overrides them, and a repo's `.jungle/config.yaml` overrides that |
| `jungle.py` | The `jungle` CLI: `run`, `cost`, `check` (validates agents and workflows, and a workflow's diagram, or a document against its template), `gate` (a step's scope and test check), `design`, `init` (sets up the org repo, or onboards a repo), and `sync` (refreshes the clones of the org repo and `repos:`) |
| `skills/jungle-design/SKILL.md` | The designer's procedure: interview, reuse before creating, write, `jungle check`, eval cases |
| `skills/jungle-design/setup.md` | The designer's procedures for `jungle init`: setting up the org repo, and onboarding a repo |
| `skills/jungle-design/reference.md` | Every file format, how steps pass information, and the script contract, for people and the `designer` |
| `skills/jungle-design/script_template.py` | The start of every check or `run` script |
| `AGENTS.md` | The rules for working on this repo, for any coding agent; `CLAUDE.md` imports it |
| `ARCHITECTURE.md` | The substrate: workflows, agents, skills, adapters, cost, the wiki, the learning loop, evals, and the build plan |
| `IDEAS.md` | Agents and workflows for the designer to build when a team needs them |
| `tests/test_pipeline.py` | Offline tests of the runner: a fake adapter replaces the model, and everything else runs for real |
| `tests/test_jungle.py` | `jungle check` on the shipped files and on broken ones, `jungle gate`, and the CLI |

## Setup

Install the engine once, as a tool. Its agents, workflows, templates, skills, example pack and `jungle.yaml` come with it, and a release is a tag:

```bash
uv tool install git+ssh://git@github.com/<owner>/jungle-code.git@<tag>
uv tool upgrade jungle-code         # later, for a newer release
jungle --version                    # which release you have
jungle                              # in a terminal: a menu to run a workflow, resume a run, see costs, and the rest
```

Credentials are the harness's: log in to Claude Code once (`claude`), or set `ANTHROPIC_API_KEY` in your environment. Jungle Code keeps none of its own. `jungle run` checks first that Claude Code and `gh` are installed and logged in, and if not, stops with the command that fixes it. It warns, and carries on, when the org repo's `engine:` names a newer jungle-code than yours.

An architect sets up the org once, in an empty folder, which becomes the org repo, `<org>/jungle`: the pack, the org config and the wiki. Then each team onboards its own repo, from its checkout:

```bash
mkdir jungle && cd jungle && jungle init          # an architect, once per org
jungle init git@github.com:<org>/jungle.git       # a team, once per repo: a config PR, and a wiki seed
```

Both open the designer in Claude Code, which asks before every `gh` call.

To work on jungle-code itself:

```bash
uv sync
uv run pytest -q                    # offline, costs nothing
uv run jungle check                 # after editing an agent or workflow
uv run jungle design "<what you want>"   # the designer, in Claude Code, writes an agent, workflow or template here
uv tool install -e .                # a `jungle` on your PATH that follows this checkout
```

## Try it on a demo repo

```bash
mkdir -p /tmp/demo/src /tmp/demo/tests && cd /tmp/demo
printf '[pytest]\npythonpath = src\n' > pytest.ini
printf '__pycache__/\n.pytest_cache/\n' > .gitignore
git init -q -b main && git add -A && git commit -qm init
jungle run "add a slugify(text) function that lowercases, trims and joins words with hyphens"
jungle cost --by agent
```

While it runs, the terminal shows a timeline: a line as each step starts (and why, if it's running again), then a line as it ends, with its time, cost, model and any findings to fix, and two lines of what it did. A human step that's waiting for you is marked ◐, and its questions are on the PR as a comment: answer them in the documents on the branch, then `jungle run <id>`, which approves the step. `jungle run <id> --chat` goes through them with the writer in your terminal instead. Colour follows `NO_COLOR`. At the end, the output shows the status (`done` or `stopped`, and why), the change's worktree under `~/.jungle/worktrees/`, what it spent, and anything still open that you haven't already gone through at a human step. Every stop ends with *Next steps*, a few bullets saying what to do, such as `jungle run <id>` to carry on; a waiting human step's PR comment ends with the same bullets. Typing just `jungle` in a terminal lists the changes you can resume, waiting or stopped, or takes the ID of one on GitHub. To drop one and start its ID again, `jungle discard <id>` closes its PR and deletes its branch and worktree, here and on origin; its run record stays, so `jungle cost` still counts it. For any other repo, set `test_cmd` and `paths` in its `.jungle/config.yaml`.

## Your own agents and workflows

Agents, workflows, templates and skills are looked up by name in the target repo's `.jungle/` first, then in the pack, then in jungle-code. A skill from someone else's repo is pinned under `skills:` in config, by repo, folder, commit and licence, and cloned into `~/.jungle/cache/skills/` on first use. The pack is your org repo, named by `pack:` in the repo's `.jungle/config.yaml` (a path from the repo's root, or a git URL, cloned into `~/.jungle/cache/` and fast-forwarded at the start of every run), or else the example pack in `jungle_pack/`. `$JUNGLE_PACK` overrides it, to try a local pack. `jungle design "<what you want>"` tells the designer where to write: into the pack when you run it in jungle-code or in the pack's own checkout, and into the repo's `.jungle/` anywhere else. The org repo has `pack: .` in its own `.jungle/config.yaml`, the org config, whose keys sit between `jungle.yaml` and each repo's. Commit the files before `jungle run` uses them. Without a terminal, the designer runs headless and lists its assumptions.

## The wiki

The wiki lives in the org repo, beside the pack: OKF pages in `services/`, `features/`, `decisions/`, `standards/`, `lessons/` and `concepts/`, kept by the `librarian`. Every step's prompt names the org repo's clone when it has pages. Once a week, an architect runs `knowledge`: the librarian reads the PRs merged across the repos since the last run, writes what's worth keeping into pages, and opens one PR for the architect to merge. Set it up once:

```bash
# in each code repo's .jungle/config.yaml
pack: git@github.com:<org>/jungle.git
# in the org repo's .jungle/config.yaml, the org config
pack: .
repos: [git@github.com:<org>/product.git]
# in the org repo's .github/CODEOWNERS
* @<org>/architects
```

Then, in the org repo:

```bash
jungle sync                                                          # clones of the repos, in ~/.jungle/cache/
jungle run --workflow wiki-seed "seed git@github.com:<org>/product.git"   # once per repo
jungle run --workflow knowledge "week $(date +%Y-%m-%d)"             # weekly, by an architect or CI; an architect merges the PR
jungle run --workflow standards "seed standards from <a source you name>" # architects only
jungle check standards/*.md --template wiki/standard.md              # any page, against its type's template
```

## Swapping models

```bash
jungle run "..." --model dev_green=claude-sonnet-5-5 --model reviewer=deep
```

An agent's `model` is a tier (`fast`, `balanced`, `deep`) or an exact model ID. `tiers` in `jungle.yaml` maps tiers to models per harness. Each failed round of a step moves a tier up one; the run record has the model each attempt used. Another harness, such as Codex, is another adapter: a `run_role()` and an `interactive()` with the same signatures. `pipeline.py` never sees which harness ran a step.

## Roadmap

- ✅ **Done:** agents as files, `jungle check` and `jungle gate`; the designer; the workflow runner, `jungle run` and `jungle cost`
- ✅ **Phase 1:** the substrate: cleanups, the pack lookup, model tiers, the `critic` and the document check, `wiki:` and `repos:`, the example pack, the step contract, and run records beside the change. Its "done when" is met: a designed writer → critic → human workflow ran end to end
- ✅ **Phase 2:** the wiki and the `librarian`: `wiki:` as a git URL, and `jungle sync`; the page templates, the `librarian`, and `wiki-seed`, the weekly `knowledge` run and `standards`. Its "done when" is met: standards seeded, changed and deleted, a repo seeded, what merged there turned into wiki pages an architect merged, and a later change citing a page
- **Phase 2.5:** adoption, built; its "done when" isn't run yet. The engine installs as a tool, and developers install and go. The pack and the wiki share one org repo, which holds the org's config. `jungle init` sets up the org (architects) or onboards a repo (any developer on its team)
- **Phase 3:** evals and the `coach`
- **Phase 4:** the Codex adapter and MCP servers, then Gemini

See [ARCHITECTURE.md](ARCHITECTURE.md) §16.
