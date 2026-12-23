"""What git says of the checkout: the change's files, which of them are generated, the patterns that tell tests and
source apart, and the submodules that hold changes of their own."""
import collections
import os
import re
import subprocess

from textfile import disk

TEST = re.compile(r"(_test\.\w+$|\.(test|spec)\.\w+$|(^|/)test_[^/]*$|(^|/)(tests?|testing|__tests__|testdata|fixtures)/)")
GEN = re.compile(r"((^|/)(zz_generated|generated)[^/]*|\.pb\.go$|_pb2\.py$|package-lock\.json$|\.lock$|\.sum$|\.min\.\w+$"
                 r"|(^|/)(openapi|swagger)[^/]*\.json$|openapi-spec/|\.snap$)")
SOURCE = re.compile(r"\.(go|py|[mc]?[jt]sx?|rs|java|kt|swift|rb|php|c|h|cc|cpp|hpp|cs|scala|sh|bash|lua|ex|exs|zig|dart|vue|svelte)$")
KIND = r"(?:func|function|def|class|type|interface|struct|enum|const|let|var|val|fn|trait|module|namespace)"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
# files: (path, is untracked) of each one with code to read; names: (path, what happened); unread: the generated ones;
# pointers: the paths whose diff against base ends in a submodule commit, none of them a file to read.
Change = collections.namedtuple("Change", "files names unread pointers")


def git(worktree, *args, ok=(0, 1)):
    # core.quotepath off: a quoted non-ASCII name is no path on disk, and its file would go unread.
    done = subprocess.run(["git", "-C", worktree, "-c", "core.quotepath=off", *args], capture_output=True, text=True, errors="replace")
    if done.returncode not in ok:
        raise ValueError(f"git {' '.join(args)[:100]}: {done.stderr.strip()[:300]}")
    return done.stdout


def is_untracked(worktree, path):
    return not git(worktree, "ls-files", "--", path, ok=(0,)).strip()


def change(worktree, base):
    """Everything the working tree holds that base lacks: commits, uncommitted and untracked work."""
    diffed = git(worktree, "diff", "--name-status", "--no-renames", base, ok=(0,)).split("\n")
    states = [line.split("\t") for line in diffed if line]
    untracked = git(worktree, "ls-files", "--others", "--exclude-standard", ok=(0,)).split("\n")
    every = sorted([(path, state, False) for state, path in states] + [(path, "A", True) for path in untracked if path])
    pointers = _pointers(worktree, base)
    generated = {path for path, state, _ in every
                 if state != "D" and path not in pointers and _is_generated(worktree, path)}
    files = [(path, new) for path, state, new in every if state != "D" and path not in generated | pointers]
    words = {"A": "new", "D": "deleted", "M": "changed"}
    names = [(path, words.get(state, state) + (", generated" if path in generated else "")) for path, state, _ in every]
    return Change(files, names, sorted(generated), pointers)


def _pointers(worktree, base):
    """The paths whose diff against base ends in a submodule commit (mode 160000)."""
    fields = git(worktree, "diff", "--raw", "-z", "--no-renames", base, ok=(0,)).split("\0")
    return {path for meta, path in zip(fields[::2], fields[1::2]) if meta.split()[1] == "160000"}


def submodules(worktree, base):
    """(path, the commit base pins for it, git's empty tree for one new since base) of each submodule the change reaches:
    its checkout differs from that commit, or the change moves its pointer."""
    out, pinned = [], {}
    for row in git(worktree, "ls-tree", "-r", "-z", base, ok=(0,)).split("\0"):
        meta, _, path = row.partition("\t")
        if not meta.startswith("160000 "):
            continue
        pinned[path] = sha = meta.split()[2]
        checkout = os.path.join(worktree, path)
        # Not checked out: git run in that folder would answer for the parent.
        if not os.path.exists(os.path.join(checkout, ".git")):
            continue
        try:
            differs = bool(change(checkout, sha).names)
        except ValueError:  # could not look (the pinned commit is missing there) never reads as nothing found
            differs = True
        if differs:
            out.append((path, sha))
    named = {path for path, _ in out}
    return sorted(out + [(path, pinned.get(path, EMPTY_TREE)) for path in _pointers(worktree, base) - named])


def _is_generated(worktree, path):
    head = "\n".join(disk(worktree, path, 2000))
    return GEN.search(path) or re.search(r"Code generated .* DO NOT EDIT|@generated", head)
