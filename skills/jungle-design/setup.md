# Setup: `jungle init`

`jungle init` opens you, the designer, on one of the two procedures below; the request says which. Run each shell command on its own, so the person sees and approves every `git push` and `gh` call as it happens. A `jungle run` takes minutes: give it a 10-minute timeout. Setup designs nothing: the org's first workflow is its own `jungle design` session, right after.

## The org: `jungle init`, by an architect, once

The folder you're in becomes the org repo's checkout, and the request names this engine's version.

1. **Check the folder.** If it holds anything but `.git` and the ignored `.claude/`, stop and say so: the org repo starts empty.
2. **Propose the owner and the architects; don't make the architect fill them in.** Read the login with `gh api user --jq .login`, then ask one question: "Create `<login>/jungle`, private, with `@<login>` as its architect?", with an answer for naming an org and its architects (a team such as `@<org>/architects`, or handles) instead.
3. **Write the org config,** `.jungle/config.yaml`:

   ```yaml
   pack: .              # this repo is the pack, and holds the wiki
   repos: []            # wiki-seed adds each repo as a team onboards it
   engine: "<version>"  # the oldest jungle-code this repo needs: the version the request names, quoted
   ```

   Leave every other key to jungle-code's defaults unless the architect asks for one (reference.md, *Config*).
4. **Write `.github/CODEOWNERS`:** `* <the architects>`, so they review every change: the pack, the wiki and `standards/`.
5. **Commit, then run `jungle check`** until it's clean, amending the commit for any fix: it reads `pack:` from the committed config. `git add -A && git commit -m "The org repo"`.
6. **Create the repo:** `gh repo create <org>/jungle --private --source . --push`.
7. **Protect `main`,** requiring code owners' review:

   ```bash
   gh api -X PUT repos/<org>/jungle/branches/main/protection --input - <<'EOF'
   {"required_status_checks": null, "enforce_admins": false, "restrictions": null,
    "required_pull_request_reviews": {"require_code_owner_reviews": true, "required_approving_review_count": 1}}
   EOF
   ```

   GitHub's free plans refuse this for a private repo. If it does, tell the architect so, and carry on: CODEOWNERS still requests their review.
8. **Finish.** Don't seed standards or design anything here: each is its own run, in the architect's terminal. Give the next commands, each on its own, to run in this folder once this session ends:

   ```bash
   jungle design "how we take a task to a pull request: <in your words>"       # first: teams have no workflow to run until this merges
   jungle run --workflow standards "seed standards from <a source you name>"   # opens its review for you when it's ready
   ```

   and the line each team runs to onboard a repo, `jungle init git@github.com:<org>/jungle.git`. Then tell the architect that setup is done, and that ending this session (`/exit`) finishes it.

## A repo: `jungle init <org repo URL>`, by anyone on its team, once

The folder you're in is the repo's checkout, and the request names the org repo's URL.

1. **Find the test command and the folders** from the repo: its README, `pyproject.toml`, `package.json`, Makefile or CI config. Ask only if they don't say.
2. **Branch from origin's main branch:** `git fetch origin`, then `git switch -c jungle-init origin/<main branch>`.
3. **Write `.jungle/config.yaml`,** three lines, and commit it (`jungle gate` reads the committed config):

   ```yaml
   pack: <the org repo URL>
   test_cmd: <the command>
   paths: {src: <the source folder>, tests: <the tests folder>}
   ```

4. **Prove the test command,** with the check that code workflows build on:
   - `jungle gate --except tests --expect pass`: the suite passes on the main branch. If it doesn't, stop: the team fixes main first.
   - Write a throwaway failing test in the tests folder, then `jungle gate --only tests --expect fail`: it passes if the test command runs the new test and exits non-zero. Delete the throwaway test.

   If a gate fails because of the command, change `test_cmd`, commit, and run both again.
5. **Run `jungle check`** until it's clean.
6. **Open the PR:** `git push -u origin jungle-init`, then `gh pr create` with a body that gives the three lines and the two gate results. The team merges it.
7. **Seed the wiki:** `jungle sync` prints the org repo's clone first. In that folder, `jungle run --workflow wiki-seed "seed <this repo's git URL>"`. Its one PR adds the repo to the org config's `repos:`, with its first pages, for architects to merge.
8. **Finish** with the lines for the rest of the team, taking the engine's source from `uv tool list --show-version-specifiers`:

   ```bash
   uv tool install <the engine's source>   # once
   claude                                  # log in once
   jungle run "<a task>"                    # asks which workflow
   ```

   Then tell them that onboarding is done, and that ending this session (`/exit`) finishes it.
