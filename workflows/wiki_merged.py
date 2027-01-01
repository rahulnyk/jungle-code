#!/usr/bin/env python3
"""What merged into each of `repos:` since the wiki last took it in, for the librarian, in the org repo.

    run: python3 "$JUNGLE_WORKFLOW_DIR/../wiki_merged.py"          # knowledge: what merged since the last run
    run: python3 "$JUNGLE_WORKFLOW_DIR/../wiki_merged.py" --seed   # wiki-seed: where the seed read the repo it names

Each run writes $JUNGLE_CHANGE_DIR/merged.md: a `## <repo> @ <commit>` heading per repo, the commit it read up to,
and under it a line per commit merged since the last run (a merged PR, on the main branch's first-parent line), then
where to read the documents of the changes among them.
merged.md merges into the wiki with the run's PR, so the next run starts from the newest commit any merged.md names
for the repo: no state file. A repo no run or seed has named yet is skipped, until wiki-seed takes it in. With nothing
merged anywhere it exits 1, and the run stops. Standard library only; `jungle sync` refreshes the clones.

With --seed, a git URL in the intent that `repos:` in the org config lacks is added to it first, so the seed's one PR
takes the repo in with its first pages.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

HEAD = re.compile(r"^## (\S+) @ ([0-9a-f]{40})$", re.M)
URL = re.compile(r"(?:\w+://|[\w.-]+@[\w.-]+:)\S+")  # a git URL, as roles.URL has it


def add_repo(url: str) -> None:
    """Adds `url` to `repos:` in .jungle/config.yaml, as a flow list (`repos: [a, b]`) or a block one, or as a new key."""
    p = Path(".jungle/config.yaml")
    text = p.read_text() if p.is_file() else ""
    if url in text:
        return
    if m := re.search(r"^repos:[ \t]*\[(.*?)\]", text, re.M):
        items = [x.strip() for x in m.group(1).split(",") if x.strip()] + [url]
        text = text[:m.start()] + f"repos: [{', '.join(items)}]" + text[m.end():]
    elif m := re.search(r"^repos:[ \t]*(#.*)?$", text, re.M):
        text = text[:m.end()] + f"\n  - {url}" + text[m.end():]
    else:
        text += ("\n" if text and not text.endswith("\n") else "") + f"repos: [{url}]\n"
    p.parent.mkdir(exist_ok=True)
    p.write_text(text)


def git(clone, *args) -> str:
    return subprocess.run(["git", *args], cwd=clone, capture_output=True, text=True).stdout.strip()


def documents(clone, since: str, head: str, merged: list[str]) -> list[str]:
    """How to read the documents of each change in `merged`. Its run's last commit removed them, so they're in the commit
    before: in main's history after a merge commit, or behind the PR's own ref on GitHub after a squash, `<title> (#12)`."""
    refs = [f"refs/pull/{m.group(1)}/head" for line in merged if (m := re.search(r"\(#(\d+)\)$", line))]
    tips = [head] + [r for r in refs if subprocess.run(["git", "fetch", "-q", "origin", f"+{r}:{r}"], cwd=clone, capture_output=True).returncode == 0]
    log = git(clone, "log", "--full-history", "--diff-filter=D", "--no-renames", "--name-only", "--format=@%P", *tips, f"^{since}",
              "--", "changes/*/intent.md")
    found = {}  # a change's folder -> the commit that last had it, newest first
    for block in log.split("@")[1:]:
        commit, *paths = block.split()
        for p in paths:
            found.setdefault(os.path.dirname(p), commit)
    return [f"- `git show {commit[:12]}:{folder}/`" for folder, commit in found.items()]


def main() -> int:
    seed = "--seed" in sys.argv
    intent = Path(os.environ["JUNGLE_CHANGE_DIR"], "intent.md").read_text()
    if seed and (url := URL.search(intent)):
        add_repo(url.group(0).rstrip(".,;)"))
    sync = subprocess.run(["jungle", "sync"], capture_output=True, text=True)  # a failed refresh: the clones as they are
    clones = [Path(line) for line in sync.stdout.splitlines() if line and Path(line).resolve() != Path.cwd().resolve()]  # not the org repo
    taken = {}  # repo -> every commit an earlier run or seed read it up to
    for m in HEAD.finditer("\n".join(p.read_text() for p in Path("changes").glob("*/merged.md"))):
        taken.setdefault(m.group(1), []).append(m.group(2))
    doc, report, found = ["# Seeded at" if seed else "# Merged since the last run", ""], [], 0
    for clone in clones:
        name, head = clone.name, git(clone, "rev-parse", "HEAD")
        if seed:
            if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", intent):  # the repo the intent names, by URL or name
                doc += [f"## {name} @ {head}", ""]
                report.append(f"{clone}: seeded at {head[:12]}")
            continue
        if name not in taken:
            report.append(f"{clone}: not seeded yet; run wiki-seed for it first")
            continue
        since = max(taken[name], key=lambda c: int(git(clone, "rev-list", "--count", c) or 0))  # the newest
        merged = git(clone, "log", "--first-parent", "--format=- %h %s", f"{since}..{head}").splitlines()
        found += len(merged)
        doc += [f"## {name} @ {head}", *merged, ""]
        if docs := documents(clone, since, head, merged):
            doc += ["Their documents, each folder at the commit that last had it:", *docs, ""]
        report.append(f"{clone}: {len(merged)} merged since {since[:12]}")
    if seed and len(doc) == 2:
        print(f"The intent names none of these repos, from repos: in .jungle/config.yaml: {', '.join(c.name for c in clones)}")
        return 1
    if not seed and not found:
        print("Nothing has merged since the last run.", *report, sep="\n")  # the first line is the run's stop reason
        return 1
    Path(os.environ["JUNGLE_CHANGE_DIR"], "merged.md").write_text("\n".join(doc))
    print(*report, *filter(None, [sync.stderr.strip()]), sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
