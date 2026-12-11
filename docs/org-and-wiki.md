# The org repo, packs and the wiki

## The org repo

Everything org-specific lives in one repo, `<org>/jungle`: the **pack** (agents, workflows, templates, skills), the org config, and the **wiki**. Orgs never fork the engine.

```bash
mkdir jungle && cd jungle && jungle init          # an architect, once per org
jungle init git@github.com:<org>/jungle.git       # a team, once per repo: a config PR, and a wiki seed
```

Both open the designer in Claude Code, which asks before every `gh` call.

## Lookup and config layers

Agents, workflows, templates and skills are looked up by name in the target repo's `.jungle/`, then the pack, then jungle-code. Config has the same layers: `jungle.yaml` (engine defaults), the org config, then the repo's `.jungle/config.yaml`.

The pack is named by `pack:` in a repo's `.jungle/config.yaml`: a path, or a git URL cloned into `~/.jungle/cache/` and fast-forwarded at the start of every run. Without it, the example pack in `jungle_pack/` is used. `$JUNGLE_PACK` overrides either, to try a local pack. The org repo has `pack: .` in its own config.

`jungle design "<what you want>"` writes into the pack when run in jungle-code or in the pack's checkout, and into the repo's `.jungle/` anywhere else. Commit files before `jungle run` uses them. Skills from someone else's repo are pinned under `skills:` in config by repo, folder, commit and licence.

## The wiki

OKF pages in `services/`, `features/`, `decisions/`, `standards/`, `lessons/` and `concepts/`, kept by the `librarian`. Every step's prompt names the org repo's clone when it has pages. Once a week an architect runs `knowledge`: the librarian reads the PRs merged across the repos since the last run, writes what's worth keeping, and opens one PR for the architect to merge. Standards belong to architects, through the `standards` workflow.

```yaml
# each code repo's .jungle/config.yaml
pack: git@github.com:<org>/jungle.git
# the org repo's .jungle/config.yaml
pack: .
repos: [git@github.com:<org>/product.git]
```

Put `* @<org>/architects` in the org repo's `.github/CODEOWNERS`. Then, in the org repo:

```bash
jungle sync
jungle run --workflow wiki-seed "seed git@github.com:<org>/product.git"   # once per repo
jungle run --workflow knowledge "week $(date +%Y-%m-%d)"                  # weekly
jungle run --workflow standards "seed standards from <a source you name>" # architects only
jungle check standards/*.md --template wiki/standard.md                   # a page against its template
```

See [ARCHITECTURE.md](../ARCHITECTURE.md) §10 and §15.
