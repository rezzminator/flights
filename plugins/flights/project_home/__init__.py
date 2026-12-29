"""The one folder flights keeps its things in, inside the project they belong to; every other package asks here.
`python3 -I -B {plugin}/project_home ROOT PART` makes a part of it and prints its path.

- `folder(root)`: the project's one, in its main checkout, so that every worktree finds it
- `tracked(root)`: the same folder of the checkout `root` itself, whose branch carries its own kits and tools
- `make(root, part)`: makes a part of `folder(root)`, what is no project file kept out of git
- `top(path)`, `main_checkout(root)`: the checkout holding a path, and the main one behind a worktree
"""
import os
import re

IGNORED = ("/.gitignore", "/doctor/", "/flights/", "/state/", "/study/")


def top(path):
    """The checkout holding a path: the nearest folder above it with a `.git`; the path's own folder outside one."""
    start = at = os.path.realpath(path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path)))
    while not os.path.lexists(os.path.join(at, ".git")):
        if os.path.dirname(at) == at:
            return start
        at = os.path.dirname(at)
    return at


def main_checkout(root):
    """The repository's main checkout when root is a linked worktree, a submodule's too, else root: read from git's own
    files, `.git`, `commondir` and `config`, so that no answer waits for a git process."""
    try:
        with open(os.path.join(root, ".git"), encoding="utf-8", errors="surrogateescape") as handle:
            place = os.path.join(root, re.match(r"gitdir: (.*)", handle.read(5000))[1].strip())
        with open(os.path.join(place, "commondir"), encoding="utf-8", errors="surrogateescape") as handle:
            common = os.path.realpath(os.path.join(place, handle.read(5000).strip()))
        if os.path.basename(common) == ".git":
            return os.path.dirname(common)
        # A submodule's repository lies inside its superproject's and names its checkout itself.
        with open(os.path.join(common, "config"), encoding="utf-8", errors="surrogateescape") as handle:
            main = os.path.realpath(os.path.join(common, re.search(r"^\s*worktree = (.+)$", handle.read(), re.M)[1].strip()))
        return main if os.path.isdir(main) else root
    except (OSError, TypeError, ValueError):  # `.git` is a folder, or a submodule's file: no linked worktree
        return root


def _name(main):
    return os.path.join(".professor", ".flights") if os.path.isdir(os.path.join(main, ".professor")) else ".flights"


def folder(root):
    main = main_checkout(top(root))
    return os.path.join(main, _name(main))


def tracked(root):
    here = top(root)
    return os.path.join(here, _name(main_checkout(here)))


def make(root, part):
    """The path of `part`, a relative one, made; ValueError for a part that would leave the folder, OSError when it cannot
    be made."""
    names = part.split("/")
    if os.path.isabs(part) or any(name in ("", ".", "..") or "\0" in name for name in names):
        raise ValueError(f"{part!r} is no part of the flights folder")
    home = folder(root)
    path = os.path.join(home, *names)
    os.makedirs(path, exist_ok=True)
    keep_out(home)
    return path


def keep_out(home):
    """The folder's `.gitignore` names what is no project file, itself first, so that making it dirties no checkout; one
    that stands gains only the lines it lacks."""
    file = os.path.join(home, ".gitignore")
    try:
        with open(file, encoding="utf-8", errors="surrogateescape", newline="") as handle:
            stands = handle.read()
    except FileNotFoundError:
        stands = ""
    lacks = [line for line in IGNORED if line not in stands.splitlines()]
    if lacks:
        with open(file, "a", encoding="utf-8") as handle:
            handle.write(("\n" if stands and not stands.endswith("\n") else "") + "".join(f"{line}\n" for line in lacks))
