---
name: jungle-design
description: Create or change agents, workflows, templates, check scripts and eval cases, reusing what exists before making anything new. Use when asked for a new agent, workflow, template or check, or to change one.
---
# Designing for the pack

You add agents, workflows, templates, check scripts and eval cases to one layer: the pack, or a target repo's own `.jungle/`. The request names the folder, and you write only there, in its `agents/`, `workflows/`, `templates/`, `skills/` and `evals/`, and in its config's `skills:`. [reference.md](reference.md) has every file format, the lookup order, how steps pass information, the script contract, and what `jungle check` enforces. Read it before you write anything. [script_template.py](script_template.py) is the start of every script. A `jungle init` request follows [setup.md](setup.md) instead of the procedure below.

## Procedure

1. **Interview the person briefly.** Ask only what you can't find out yourself: what goes in, what should come out, who reads it, and what a good result looks like. Ask once, a few questions at a time. If nobody is there to answer, as in a headless run, skip the interview and list your assumptions in your summary.
2. **List what exists, and reuse before creating.** Run `jungle check` for every agent and workflow you can use, with its path, and read the `templates/` and `skills/` beside them. Pick the first of these that does the job:
   1. an existing workflow, as it is or with a step added;
   2. an existing agent, given a different `template`, `skills` or `model` on a step;
   3. a new template for an existing agent;
   4. a new agent.

   Do the same for each check (reference.md, *Checks*): what runs anyway, `jungle gate`, a tool the repo has, and only then a new script. Tell the person which you picked, and why the cheaper options don't fit.
3. **Write the files**, following the rules below.
4. **Draw each new or changed workflow** with `jungle check workflows/<name>/workflow.yaml --mermaid`, which writes its `diagram.md`. Show the person the diagram.
5. **Run `jungle check` until it's clean.** Fix each line it prints. Don't work around a check. Run each new script once by hand on a sample change folder, with the variables it reads set, and see it both pass and fail. Check a sample document against each new template with `jungle check <doc> --template <name>`.
6. **Write two or three eval cases for each new agent,** in `evals/<agent>/` (format in reference.md). Each states a real input and what counts as a pass. Prefer a `run:` check, which is deterministic, and add an `ask:` check for what only a judge can see.
7. **Finish with a short summary:** what you created or changed, what you reused, any rows in README.md or ARCHITECTURE.md that your change makes stale, and anything the person should decide before they open the PR.

## Rules

- **Fewest mechanisms.** Use the four step types and four control fields as they are. Don't invent a field, command, step type or skill. If you think one is needed, say so in your summary and build the closest thing with what exists. The same goes for a gap in the runner, something every workflow would need: report it in your summary as the runner's to fix, rather than patching it in one workflow. A new field must pass the three questions in reference.md, and the owner decides.
- **Agents do one job each.** Give them functional snake_case names, such as `prd_writer`, not `raksha`. The prompt says what the agent is, what it may touch, and what it finishes with. Leave out what the runner already puts in every prompt: the step output format, the template, the outputs of earlier steps, the failure report on a rerun, and how to handle questions. Leave out the target repo's conventions too, because its `AGENTS.md` supplies them.
- **Agents never stop to ask.** A question goes into the document's *Open questions* section with a proposed answer, and the agent carries on.
- **Steps pass information through files.** A step that a later one depends on leaves a document in the change folder, and the later step's prompt or script reads it. `data` in the step output is a loose map: if an agent writes it, its prompt says which keys. Don't invent a shared store or variables.
- **Checks belong to steps, not agents.** Put each in the step's `check`, never in the agent's prompt; the runner tells the agent what will check it. A script lives beside its workflow, starts from `script_template.py`, keeps to the contract in reference.md, and reads only the variables listed there. Its report lines say what the agent must fix.
- **Code needs strict checks, and they're the org's own.** For any step that writes code or tests, follow *Workflows that write code* in reference.md: learn the org's test tools, keep tests and code in separate steps, and send each failure to a step that can fix it.
- **Pick the cheapest tier that can do the job:** `fast` for routing, `balanced` for critique, review and most writing, `deep` only where `balanced` has been seen to fail. A failed round moves a tier up by itself. Give `tools: read` to any agent that only judges.
- **Skills from another repo are pinned, not copied:** an entry under `skills:` in the layer's config with `repo`, `path`, `commit` and `license` (reference.md, *Skills*). Pin a full commit SHA, from `git ls-remote <repo> HEAD`, and take the licence from the repo's `LICENSE`. Run `jungle sync` to fetch it and read its `SKILL.md` before naming it on a step.
- **Templates** are headings with one line under each saying what goes there, and a word cap on each heading that needs one (`## Problem <!-- 80 words -->`) and on the title. Every heading is required, so leave out any a document might not need. Every document template ends with *Open questions*. A critic's template is its rubric: a list of points to judge by. A template borrowed from another project keeps its licence notice and the upstream commit beside it, in `templates/`.
- **Workflows** are folders, `workflows/<name>/`: `workflow.yaml`, the scripts it ships, and the `diagram.md` that `--mermaid` writes. They stay short. Loops come from `check` and `back_to`, never from repeated steps. Every workflow that writes documents has a `critic` step, unless the request says otherwise: after the writer whose work the rest builds on, with a rubric template and `back_to` that writer. The critic checks the work against the wiki and cites the pages whatever its rubric, so a rubric never repeats that. A human step goes where the developer must decide something, usually once after the requirements and once before the build. It has `back_to` the writer of the document it reviews, whose session it resumes. The runner does everything else at every human step: it shows the writer's open questions as written in its document, takes the developer's answers from their edits and their replies on the PR, sends them back to the writer with fresh rounds, and never shows what the developer has already been through. Add no step, script or prompt line for any of that.
