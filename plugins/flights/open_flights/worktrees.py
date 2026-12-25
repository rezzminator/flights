"""The open worktrees of a repository: every linked one, one line each; the first entry git lists is the main checkout."""

from __future__ import annotations

import os
import time

from codebase_map.command import Unavailable
from codebase_map.repo import git_lines

TIMEOUT_S = 30.0  # one git call
STATUS = ["git", "status", "--porcelain=v2", "-z", "--untracked-files=all", "--ignore-submodules=none"]
PATH_FIELD = {"1": 8, "2": 9, "u": 10}  # where porcelain v2 puts the path of each kind of changed entry


def records(top: str, env: dict[str, str]) -> list[dict[str, str]]:
    """Each worktree `git worktree list --porcelain` names, as {label: value}; the main checkout first."""
    found: list[dict[str, str]] = []
    for line in git_lines(["git", "worktree", "list", "--porcelain", "-z"], top, env, TIMEOUT_S, "\0"):
        label, _, value = line.partition(" ")
        if label == "worktree":
            found.append({})
        found[-1][label] = value
    return found


def uncommitted(path: str, env: dict[str, str]) -> int:
    """The files changed, staged or untracked in the work tree at path, a dirty submodule counted by its own files.
    --ignore-submodules=none: a repository that sets `ignore = dirty` would otherwise hide them."""
    entries = iter(git_lines(STATUS, path, env, TIMEOUT_S, "\0"))
    count = 0
    for entry in entries:
        kind = entry[0]
        if kind == "2":
            next(entries, None)  # a rename's old path follows as its own field
        field = PATH_FIELD.get(kind)
        if field is None:
            count += 1
            continue
        parts = entry.split(" ", field)
        staged, sub = parts[1][0] != ".", parts[2]
        if sub[0] == "S" and (sub[2] == "M" or sub[3] == "U"):
            inner = uncommitted(os.path.join(path, parts[field]), env)
            count += max(inner + (1 if staged or sub[1] == "C" else 0), 1)
        else:
            count += 1
    return count


def age(seconds: float) -> str:
    seconds = max(int(seconds), 0)
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h" if seconds < 86400 else f"{seconds // 86400}d"


def line(record: dict[str, str], main_head: str, top: str, env: dict[str, str], now: float) -> str:
    path, head = record["worktree"], record.get("HEAD", "")
    branch = record.get("branch", "").removeprefix("refs/heads/")
    parts = [path, f"branch {branch}" if branch else f"detached at {head[:8]}"]
    born = bool(head.strip("0"))  # an orphan branch names no commit yet
    if born:
        counts = git_lines(["git", "rev-list", "--left-right", "--count", f"{main_head}...{head}"], top, env, TIMEOUT_S)
        behind, ahead = counts[0].split()
        parts.append(f"ahead {ahead}, behind {behind}")
    count = None
    if os.path.isdir(path):
        try:
            count = uncommitted(path, env)
        except Unavailable:
            if os.path.isdir(path):
                raise  # not a tree removed while it was being read
    parts.append("folder missing, uncommitted unknown" if count is None else f"uncommitted {count}")
    if "locked" in record:
        reason = " ".join(record["locked"].split())
        parts.append(f"locked: {reason}" if reason else "locked, no reason given")
    if born:
        made = git_lines(["git", "log", "-1", "--format=%ct", head], top, env, TIMEOUT_S)
        parts.append(f"last commit {age(now - int(made[0]))} ago")
    else:
        parts.append("no commit yet")
    return " | ".join(parts)


def listing(repo: str, env: dict[str, str]) -> str:
    """The lines for the repository holding repo (a folder, or a file in one); Unavailable names what failed."""
    top = os.path.dirname(repo) if os.path.isfile(repo) else repo
    env = {**env, "GIT_OPTIONAL_LOCKS": "0"}  # `git status` would otherwise rewrite each tree's index
    main, *linked = records(top, env)
    if not linked:
        return "No open worktree: the repository has no linked worktree."
    if "HEAD" not in main:
        raise Unavailable("git worktree list names no HEAD for the main checkout (a bare repository has none)")
    now = time.time()
    return "\n".join(line(record, main["HEAD"], top, env, now) for record in linked)
