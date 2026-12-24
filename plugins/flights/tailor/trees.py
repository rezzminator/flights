"""Which repository of a project a path belongs to, and which commit that repository stood at.

A project is its main checkout, the submodules in it and the linked worktrees under `.worktrees/`, nested as they come. A tree
goes by its path from the project's root ("" for the root); its source is the checkout its commits are taken from, today.
"""

from __future__ import annotations

import functools
import os
import re

from language_kit import find

from .lane import LaneError

WORKTREES = ".worktrees"


@functools.lru_cache(maxsize=None)
def submodules(source: str, commit: str = "") -> dict[str, str]:
    """{path: name} of a checkout's submodules, of one of its commits when that is named."""
    if not commit and not os.path.isfile(os.path.join(source, ".gitmodules")):
        return {}
    where = ("--blob", commit + ":.gitmodules") if commit else ("-f", os.path.join(source, ".gitmodules"))
    try:
        said = find.git(source, "config", *where, "--get-regexp", r"^submodule\..*\.path$")
    except find.Late:
        raise
    except ValueError:  # no .gitmodules in that commit, or one without a submodule
        return {}
    return {path: key[len("submodule."):-len(".path")] for key, _, path in (line.partition(" ") for line in said.splitlines())}


def source_of(parent: str, path: str, pin: str) -> str | None:
    """The checkout in the project that holds a submodule's pinned commit: the one at its path, else, for a submodule that has moved
    since, any other of the parent's; None when no one does."""
    for one in dict.fromkeys([path, *submodules(parent)]):
        place = os.path.join(parent, one)
        if os.path.lexists(os.path.join(place, ".git")):
            try:
                find.git(place, "cat-file", "-e", pin + "^{commit}")
                return place
            except find.Late:
                raise
            except ValueError:
                pass
    return None


@functools.lru_cache(maxsize=None)
def pins(source: str, commit: str) -> dict[str, str]:
    """{path: commit} of the submodules a commit holds."""
    return {path: pin for pin, path in re.findall(r"160000 commit (\w+)\t([^\0]+)", find.git(source, "ls-tree", "-r", "-z", commit))}


def chain(root: str, path: str, ms: int) -> list[tuple[str, str]]:
    """The trees around a path below root as they stood at a time, outermost first, the one that owns it last: [(tree, source)]."""
    out, tree, source, rest = [("", root)], "", root, os.path.normpath(path)
    while True:
        worktree = re.match(rf"{re.escape(WORKTREES)}/([^/]+)(?:/(.*))?$", rest)
        if worktree:
            tree, rest = os.path.join(tree, WORKTREES, worktree[1]), worktree[2] or "."
        else:
            held = pins(source, commit_at(root, tree, source, ms)) if rest != "." else {}
            inner = next((one for one in held if rest == one or rest.startswith(one + "/")), None)
            place = inner and source_of(source, inner, held[inner])
            if not place:
                return out
            tree, source, rest = os.path.join(tree, inner), place, os.path.relpath(rest, inner)
        out.append((tree, source))


@functools.lru_cache(maxsize=None)
def commit_at(root: str, tree: str, source: str, ms: int) -> str:
    """The commit a tree stood at at a time: what its checkout's own record of HEAD says, while a branch still holds that commit;
    else the newest commit any local branch reaches that was made before it."""
    # git counts whole seconds and takes the named one with it.
    second, checkout = ms // 1000 - 1, source
    if os.path.basename(os.path.dirname(tree)) == WORKTREES:
        checkout = os.path.join(root, tree)
    if os.path.lexists(os.path.join(checkout, ".git")):
        for line in find.git(checkout, "log", "-g", "--date=unix", "--format=%H %gd", "HEAD").splitlines():
            commit, when = re.match(r"(\w+) HEAD@\{(\d+)", line).groups()
            if int(when) <= second:
                if find.git(source, "branch", "--contains", commit).strip():
                    return commit
                break
    found = find.git(source, "rev-list", "-1", "--branches", f"--before=@{second}").strip()
    if not found:
        raise LaneError("no commit of a local branch is older than the run")
    return found


def branch_of(source: str, commit: str) -> str:
    """A local branch that holds a commit, the one checked out before every other."""
    held = find.git(source, "branch", "--contains", commit, "--format=%(HEAD)%(refname:short)").splitlines()
    named = [line[1:] for line in sorted(held, key=lambda line: line[:1] != "*") if not line[1:].startswith("(")]
    return named[0] if named else "main"


def blob(source: str, commit: str, path: str) -> bytes | None:
    """A file's bytes in a commit, None when the commit does not hold it as a file."""
    if not re.match(r"100\d+ blob ", find.git(source, "ls-tree", commit, "--", path)):
        return None
    return find.git(source, "cat-file", "blob", f"{commit}:{path}", raw=True)
