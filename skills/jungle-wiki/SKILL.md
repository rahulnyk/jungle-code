---
name: jungle-wiki
description: Keep the team's wiki of OKF pages. Write a change's knowledge.md, seed a repo's first pages, compile a batch of knowledge into pages, or draft standards for an architect. Has the page types, the five tests, the rules and how to cite.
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

What fails one stays out. "Nothing new" is the common answer, and a good one.

## Rules

- **The code wins.** Where a page and the code disagree, trust the code, and correct the page.
- **Standards are read-only to you,** except in the `standards` workflow, which only an architect starts. Never write, propose or seed a standard anywhere else: not in a `knowledge.md`, a seed or a batch.
- **The system, not the agents.** How agents behave belongs in `AGENTS.md` and prompts, not the wiki.
- **Write only where your step's check allows.** Its `jungle gate --only` names the folders.
- **Within the caps.** Short pages get read.

## Citing

- In a change's documents, cite each wiki page you relied on by its path from the wiki's root: `[payments](services/payments.md)`.
- Between pages, link OKF's way, from the wiki's root: `[ledger](/services/ledger.md)`.

## Your job, by workflow

Your step's intent, template and check say which this is. In the wiki repo, edit the pages in your working directory; the wiki clone the prompt names is read-only.

**`knowledge`**, the last step of a change, in its repo. Read what the change did: its intent and documents, the records of the steps before you, and the branch's commits (`git log`, `git diff`). Read the wiki pages it bears on. Write `changes/<id>/knowledge.md` from its template: a delta per page that passes the five tests, or "Nothing new." If the file is there already, from an earlier piece of the same change, add to it. Change nothing else.

**`wiki-seed`**, once per repo, in the wiki repo. The intent names the repo, and the step before you ran `jungle sync`, whose output lists the clones: read that repo's clone. Write one service page, and a decision page for each decision its docs and ADRs record that passes the five tests. Seed thin: leave out what the code says better. No standards.

**`wiki-compile`**, the team's batch, in the wiki repo. The step before you copied each `knowledge.md` merged since the last batch into `changes/<batch>/gathered/<repo>/<change>.md`. Apply their deltas to the pages: fold two deltas to one page into one edit, make new pages from their templates, and test each delta again, against the five tests and against the code in the repo's clone. Drop what fails, and say why in your summary. Never touch `standards/`.

**`standards`**, an architect's change, in the wiki repo. The intent says what to do: seed standards from the sources it names (an org guideline, a style guide, a page), add one, change one, or delete one. Never take a standard from a repo's code. One standard per page in `standards/`, from the `standard` template. For each standard you change or delete, grep the wiki for the pages that cite it, and list them in your step output's `questions` (the architect sees them at the review, and the PR description lists them), one entry per standard, such as "standards/no-floats-for-money.md is deleted; cited by decisions/refund-rounding.md". Don't edit those pages.
