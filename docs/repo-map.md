# Repo map

| Path | What it is |
|---|---|
| `jungle.py` | The `jungle` CLI |
| `pipeline.py` | The workflow runner: state from the run record, steps, checks, loops, human steps, the lock, `jungle cost` |
| `roles.py` | The harness adapter: reads agent files; `run_role()` and `interactive()` are the only code that calls a model |
| `jungle.yaml` | Engine defaults: harness and model tiers, rounds, budget, test command and paths |
| `agents/*.md` | Core agents (`designer`, `critic`, `reviewer`, `librarian`): frontmatter and prompt |
| `workflows/` | Core workflows `wiki-seed`, `knowledge`, `standards`, each a folder with a `diagram.md`, and shared scripts |
| `templates/` | Rubrics for standards and wiki pages, the `standards` workflow's document, and the six wiki page templates in `templates/wiki/` |
| `jungle_pack/` | The example pack: `dev_red`, `dev_green` and the `tdd` workflow |
| `skills/jungle-design/` | The designer's skill: `SKILL.md`, `setup.md` (for `jungle init`), `reference.md` (every file format), `script_template.py` |
| `skills/jungle-wiki/` | The librarian's skill |
| `tests/` | Offline tests with a fake adapter in place of the model |
| `ARCHITECTURE.md` | The design and build plan |
| `AGENTS.md` | Rules for working on this repo; `CLAUDE.md` imports it |
| `IDEAS.md` | Agents and workflows to build when a team needs them |
| `docs/logo/` | The logo: `logo.svg` and `mark.svg`, each with a `-dark` version for dark grounds, and `favicon.svg` |
| `docs/explainer.html` | A one-page interactive explainer for CTOs: how the org repo, the pack and target repos fit together. Self-contained; open it in a browser |
