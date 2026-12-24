"""One bare copy of each repository a lane's runs read, under the lane state: its objects are written once, and every run's tree and
bare remotes borrow them (git's alternates) while the sandbox shows them read-only. A cache is only ever added to: no gc and no
repack runs in it, so nothing a copy borrows vanishes.
"""

from __future__ import annotations

import contextlib
import fcntl
import glob
import hashlib
import os
import shutil

from language_kit import find

from . import trees

SECONDS = 600  # one git call on a loaded host


def git(at: str, *args: str, feed: bytes = b"") -> str:
    return find.git(at, *args, timeout=SECONDS, feed=feed)


def repositories(lane, job: dict):
    """(source checkout, commits its copy needs, the one checked out last) of every repository a copy of the job clones."""
    taken = {one["path"] for one in job["trees"]}

    def below(source, commit, at):
        for path, pin in trees.pins(source, commit).items():
            inner, own = os.path.normpath(os.path.join(at, path)), trees.source_of(source, path, pin)
            if own and inner not in taken:
                yield own, [pin]
                yield from below(own, pin, inner)

    for one in job["trees"]:
        landed = job.get("landed") if one is job["trees"][-1] else None
        source = os.path.normpath(os.path.join(lane.root, one["source"]))
        yield source, [commit for commit in (one["commit"], landed) if commit]
        yield from below(source, landed or one["commit"], one["path"])


def path(lane, source: str) -> str:
    """The cache of a checkout; checkouts that share one object store, as linked worktrees do, share one cache."""
    shared = os.path.realpath(os.path.join(source, git(source, "rev-parse", "--git-common-dir").strip()))
    return os.path.join(os.path.realpath(lane.state), "cache", hashlib.sha256(shared.encode()).hexdigest()[:16] + ".git")


def holds(store: str, commit: str) -> bool:
    try:
        git(store, "cat-file", "-e", commit + "^{commit}")
    except find.Late:
        raise
    except ValueError:
        return False
    return True


def ensure(lane, source: str, commits: list[str]) -> str:
    """The cache of a checkout, made when there is none and fetched into when it lacks one of the commits."""
    store = path(lane, source)
    os.makedirs(os.path.dirname(store), exist_ok=True)
    with open(store + ".lock", "w", encoding="utf-8") as handle:  # another replay of the lane may be at it
        fcntl.flock(handle, fcntl.LOCK_EX)
        if not os.path.isdir(store):
            part = store + ".part"
            shutil.rmtree(part, ignore_errors=True)  # a killed replay's
            git(source, "clone", "-q", "--bare", "--no-hardlinks", source, part)
            git(part, "config", "gc.auto", "0")
            git(part, "config", "maintenance.auto", "false")
            os.rename(part, store)
        missing = [commit for commit in commits if not holds(store, commit)]
        if missing:
            git(store, "fetch", "-q", source, "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*",
                *(f"+{commit}:refs/tailor/{commit}" for commit in missing))
    return store


def build(lane, jobs: list[dict]) -> None:
    """Every cache the jobs need, before a run starts; what git cannot read is said by the run that meets it."""
    for job in jobs:
        with contextlib.suppress(ValueError):
            for source, commits in repositories(lane, job):
                ensure(lane, source, commits)


def mounts(lane) -> list[str]:
    """Shows the caches' objects, and nothing else of them, at the path the copies name."""
    found = glob.glob(os.path.join(glob.escape(os.path.realpath(lane.state)), "cache", "*.git", "objects"))
    return [word for one in sorted(found) for word in ("--ro-bind", one, one)]
