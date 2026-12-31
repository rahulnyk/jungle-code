---
name: jungle-wiki
description: Keep the team's wiki of OKF pages. Seed a repo's first pages, turn what merged across the repos into pages, or draft standards for an architect. Has the page types, the five tests, the rules and how to cite.
---
# Keeping the wiki

The wiki is one git repo of [OKF v0.2](https://github.com/GoogleCloudPlatform/open-knowledge-format/blob/main/SPEC.md) pages: one Markdown file per page, with YAML frontmatter. It holds what a future change needs and the code can't tell it. The page templates are in [templates/](templates/), one per type: the frontmatter keys every page of the type has, its sections, and a word cap on each. `jungle check <page> --template wiki/<type>.md` checks a page against its template, and your step's check runs it on every page you change.

## Page types

| Type | Folder | Holds |
|---|---|---|
| `service` | `services/` | a deployable: its purpose, boundaries and invariants |
| `feature` | `features/` | what users can do, and the rules behind it |
| `decision` | `decisions/` | a choice, the options it beat, and why |
| `standard` | `standards/` | one rule the architects set, checkable in a plan or a diff |
| `lesson` | `lessons/` | what a change ran into, and what to do differently |
| `concept` | `concepts/` | a domain term, as the org uses it |

A page's path is its name: `services/payments.md`, in kebab-case after its title. `index.md` and `log.md` are reserved by OKF; don't write them. A page's frontmatter has its template's keys and no others: no author, date, source, status or tracking of any kind. Git has those.

## The five tests

A page, or a change to one, earns its place only if it passes all five:

1. A future spec or plan would need it.
2. It makes sense to someone who never saw the change.
3. The code can't tell you: the why, the invariants, the boundaries, the options rejected.
4. It's still true after merge.
5. It would change a future requirement, design or estimate.

What fails one stays out. Leaving a PR out is the default, and the common answer: a page earns its place.

## Nothing transient

A page holds only what stays true. Keep off every page:

- status, plans and work in progress;
- open questions, and claims someone has yet to confirm;
- the story of a change: "this PR", "this change", how it was made;
- names of people, dates, PR or ticket numbers, and paths into `changes/`;
- sections the page's template doesn't have.

A question or an unconfirmed claim goes in your step output's `questions` instead: the architect sees it in the PR. Three gates hold this line. The page check fails on the obvious markers (TODO, "not yet", "for now", "currently", "pending", "this PR", `#123`, `PAY-123`, a date) on any line you add, and on a section the template lacks. Then the `critic` judges every claim you wrote against the five tests, and sends back the ones that fail. Then an architect reads the PR.

## Rules

- **The code wins.** Where a page and the code disagree, trust the code, and correct the page.
- **Standards are read-only to you,** except in the `standards` workflow, which only an architect starts. Never write, propose or seed a standard anywhere else: not in a seed, and not in a `knowledge` run.
- **The system, not the agents.** How agents behave belongs in `AGENTS.md` and prompts, not the wiki.
- **Write only where your step's check allows.** Its `jungle gate --only` names the folders.
- **Within the caps.** Short pages get read.

## Citing

- In a change's documents, cite each wiki page you relied on by its path from the wiki's root: `[payments](services/payments.md)`.
- Between pages, link OKF's way, from the wiki's root: `[ledger](/services/ledger.md)`.

## Your job, by workflow

Every workflow runs in the org repo: edit the pages in your working directory. The record of the step before you names each repo's clone, read-only, in `~/.jungle/cache/`.

**`wiki-seed`**, once per repo. The intent names the repo: read its clone. Write one service page, and a decision page for each decision its docs and ADRs record that passes the five tests. Seed thin: leave out what the code says better. No standards.

**`knowledge`**, weekly, started by an architect or CI. The step before you wrote `changes/<id>/merged.md`: under a heading per repo, a line per commit merged into its main branch since the last run, each a merged PR. For each, read what it changed in the repo's clone (`git show --first-parent -m --stat <commit>`, then the diffs that matter) and its documents, where it has any: the intent says why, and the rest hold the decisions. `merged.md` gives a `git show <commit>:changes/<change id>/` for each change whose run removed its folder; run it in the clone to list the files, then add a file's name to read it. A change that's only documents still has them in `changes/<change id>/`. Then write what passes the five tests: new pages from their templates, and edits to the pages it bears on, two edits to one page as one. A decision that replaces one already in the wiki rewrites that page, with the old choice under *Rejected options*; it never adds a page beside it. Delete a page whose code a PR removed. Most PRs teach nothing new; leave them out. Say in your summary which PRs you turned into which pages. Never touch `standards/`.

**`standards`**, an architect's change, in the org repo. The intent says what to do: seed standards from the sources it names (an org guideline, a style guide, a page), add one, change one, or delete one. Never take a standard from a repo's code. One standard per page in `standards/`, from the `standard` template. For each standard you change or delete, grep the wiki for the pages that cite it, and list them in the *Open questions* of `changes/<id>/standards.md` (the architect reads them there at the review, and the PR description lists them), one entry per standard, such as "standards/no-floats-for-money.md is deleted; cited by decisions/refund-rounding.md". Don't edit those pages.
