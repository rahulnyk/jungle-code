"""The change's pull request, on the host the repo's origin is on: everything the runner does there.

GitHub, through `gh` and its own login (`GH_TOKEN` in CI), is the only host. Another one, such as GitLab through
`glab`, would be these functions again, picked by the origin's URL; the runner calls nothing else on the host.
"""
import json
import shutil
import subprocess

MARK = "<!-- jungle -->"  # on every comment the runner posts, so it never takes its own for a reply


def gh(cwd, *args) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], cwd=cwd, capture_output=True, text=True)


def usable() -> bool:
    return bool(shutil.which("gh"))


def find(cwd, branch: str) -> str:
    """The branch's open PR's URL, or ""."""
    v = gh(cwd, "pr", "view", branch, "--json", "url,state", "--jq", 'select(.state == "OPEN") | .url')
    return v.stdout.strip() if not v.returncode else ""


def open_pr(cwd, branch: str, title: str, body: str, draft: bool) -> str:
    """Opens the branch's PR, as a draft if asked and the host allows it. Its URL, or why it couldn't."""
    new = ["pr", "create", "--head", branch, "--title", title, "--body", body]
    p = gh(cwd, *new, *(["--draft"] if draft else []))
    if p.returncode and draft:  # a plan without drafts on private repos: an ordinary PR, open from the start
        p = gh(cwd, *new)
    return (p.stdout or p.stderr).strip()


def finish(cwd, url: str, body: str) -> None:
    """Gives the PR its final description, and marks it ready for review."""
    gh(cwd, "pr", "edit", url, "--body", body)
    gh(cwd, "pr", "ready", url)  # fails harmlessly when it was never a draft


def tree(url: str, commit: str, path: str) -> str:
    """Where to read a folder as it was at a commit, in the repo of the PR at `url`."""
    return f"{url.rsplit('/pull/', 1)[0]}/tree/{commit}/{path}"


def close(cwd, branch: str, why: str) -> bool:
    """Closes the branch's PR with a comment saying why. Whether it did."""
    return gh(cwd, "pr", "close", branch, "--comment", f"{why}\n\n{MARK}").returncode == 0


def comment(cwd, url: str, body: str) -> None:
    gh(cwd, "pr", "comment", url, "--body", f"{body}\n\n{MARK}")


def replies(cwd, url: str, since: str) -> list[dict] | None:
    """What people other than the runner and bots wrote on the PR after `since` (UTC, as `2026-12-10T13:15:53Z`),
    oldest first: conversation comments, review summaries and comments on a file's lines, each as {who, at, body,
    where, context}, where `context` is the line commented on. None if the host can't be read."""
    n, api, found = url.rstrip("/").rsplit("/", 1)[-1], "repos/{owner}/{repo}", []
    who = '{who: .user.login, bot: (.user.type == "Bot"), body'
    for path, jq in ((f"{api}/issues/{n}/comments", f'.[] | {who}, at: .created_at}}'),
                     (f"{api}/pulls/{n}/reviews", f'.[] | select(.body != "") | {who}, at: .submitted_at}}'),
                     (f"{api}/pulls/{n}/comments", f'.[] | {who}, at: .created_at, path, line: (.line // .original_line), '
                                                   'context: (.diff_hunk | split("\\n") | last)}')):
        p = gh(cwd, "api", "--paginate", path, "--jq", jq)
        if p.returncode:
            return None
        for c in (json.loads(x) for x in p.stdout.splitlines() if x.strip()):
            body = (c.get("body") or "").strip()
            if (c.get("at") or "") > since and body and not c.get("bot") and MARK not in body:
                where = f"on {c['path']} line {c['line']}" if "path" in c else "in a review" if "reviews" in path else "on the PR"
                found.append({**c, "body": body, "where": where})
    return sorted(found, key=lambda c: c["at"])
