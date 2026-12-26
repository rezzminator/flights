"""The checkout of the released flights that OpenCode's files point into: cloned once, then moved to the tip of `main`,
which moves only at a release. git is asked through codebase_map.command.run, the one bounded door."""

from __future__ import annotations

import os
import shutil
import time

from codebase_map.command import Unavailable, run
from codebase_map.repo import git_env

REMOTE = "https://github.com/rezzminator/flights"
BRANCH = "main"
GIT_SECONDS = 120.0
LOOK_EVERY = 3600.0  # seconds between two looks at the remote by `update`
# git's settings that name another repository: a git hook running this command sets them.
FOREIGN = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE", "GIT_PREFIX")


def home(env: dict[str, str]) -> str:
    """{data home}/flights/opencode: all that flights keeps for OpenCode outside OpenCode's own config folder."""
    data = env.get("XDG_DATA_HOME") or (os.path.join(env["HOME"], ".local", "share") if env.get("HOME") else None)
    if not data:
        raise Unavailable("neither XDG_DATA_HOME nor HOME is set")
    return os.path.join(data, "flights", "opencode")


def source(env: dict[str, str]) -> str:
    return os.path.join(home(env), "source")


def plugin(checkout: str) -> str:
    return os.path.join(checkout, "plugins", "flights")


def git(args: list[str], cwd: str, env: dict[str, str]) -> None:
    clean = {k: v for k, v in git_env(env).items() if k not in FOREIGN}
    # No prompt for a login, and none of the user's git hooks on a checkout that is not theirs to work in.
    result = run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd, {**clean, "GIT_TERMINAL_PROMPT": "0"}, GIT_SECONDS)
    if result.code != 0:
        # The first line names what was wrong; git ends an unreachable remote's message with general advice.
        said = [line.strip() for line in result.stderr.splitlines() if line.strip()] or ["no error output"]
        raise Unavailable(f"git {args[0]} failed (exit {result.code}): {said[0]}")


def due(checkout: str) -> bool:
    """The last look at the remote, one that failed included, is an hour old, or there was none."""
    try:
        return time.time() - os.stat(os.path.join(checkout, ".git", "FETCH_HEAD")).st_mtime >= LOOK_EVERY
    except FileNotFoundError:
        return True


def unlock(git_dir: str) -> None:
    """The lock files a git killed midway left, which stop every later one. The caller holds flights' own lock, so no
    other git works in this checkout."""
    for at, _, names in os.walk(git_dir):
        for name in names:
            if name.endswith(".lock"):
                os.unlink(os.path.join(at, name))


def bring(checkout: str, env: dict[str, str]) -> None:
    """checkout at the newest release. shortcut: a session running during an update may call a kit script newer than the
    agent text it loaded, give each release its own folder when a kit's command line changes incompatibly."""
    if os.path.isdir(os.path.join(checkout, ".git")):
        unlock(os.path.join(checkout, ".git"))
        git(["fetch", "-q", "--depth", "1", "origin", BRANCH], checkout, env)
        git(["reset", "-q", "--hard", "FETCH_HEAD"], checkout, env)
        return
    parent = os.path.dirname(checkout)
    fresh = checkout + ".new"  # a clone cut off halfway never stands under the checkout's own name
    shutil.rmtree(fresh, ignore_errors=True)
    git(["clone", "-q", "--depth", "1", "--branch", BRANCH, REMOTE, fresh], parent, env)
    # A folder without .git is no checkout: git run in it would work in whatever repository encloses it.
    shutil.rmtree(checkout, ignore_errors=True)
    os.rename(fresh, checkout)


def remove(env: dict[str, str]) -> None:
    folder = home(env)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    try:
        os.rmdir(os.path.dirname(folder))
    except OSError:
        pass  # another part of flights keeps something there, or it never was
