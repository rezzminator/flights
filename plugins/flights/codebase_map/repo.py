"""The git questions the map asks: the repository's top level, its HEAD commit, and the paths it tracks; and, for a
linked worktree, its base and the paths it changed since."""

from __future__ import annotations

import os

from .command import NoCommit, Unavailable, run


def git_env(env: dict[str, str]) -> dict[str, str]:
    # git's messages are read below; the C locale keeps them untranslated. No optional lock: a read never holds the
    # index lock against the session's own git.
    return {**env, "LC_ALL": "C", "GIT_OPTIONAL_LOCKS": "0"}


def place(cwd: str, env: dict[str, str], timeout: float) -> tuple[str, str, bool, str] | None:
    """Where cwd stands, asked in one git call: the real path of its work tree, the commit HEAD names (the cache key), and
    whether the work tree is a linked one, its git directory not the repository's common one; and that common directory,
    one name for every work tree of the repository. None when cwd is in no git
    repository. A HEAD the call cannot name is asked again alone, within timeout too, for its reason."""
    result = run(["git", "rev-parse", "--show-toplevel", "--git-dir", "--git-common-dir", "HEAD^0"], cwd, git_env(env), timeout)
    if result.code == 128 and "not a git repository" in result.stderr:
        return None
    lines = result.stdout.splitlines()
    if not lines or not os.path.isabs(lines[0]):
        raise Unavailable(f"git rev-parse --show-toplevel failed (exit {result.code}): {result.last_error_line()}")
    top = os.path.realpath(lines[0])
    dirs = [os.path.realpath(os.path.join(cwd, line)) for line in lines[1:3]]
    if result.code != 0:
        commit = head(top, env, timeout)  # raises NoCommit, or says why HEAD has no name
        return top, commit, False, dirs[-1] if len(dirs) == 2 else os.path.join(top, ".git")
    if len(lines) != 4:
        raise Unavailable(f"git rev-parse printed {len(lines)} lines for a work tree's place, not 4")
    git_dir, common_dir = dirs
    return top, lines[3], git_dir != common_dir, common_dir


def head(top: str, env: dict[str, str], timeout: float) -> str:
    """The commit HEAD names."""
    result = run(["git", "rev-parse", "--verify", "-q", "HEAD"], top, git_env(env), timeout)
    if result.code == 1 and not result.stdout.strip():
        raise NoCommit("the repository has no commit yet, and the map is kept per commit")
    if result.code != 0:
        raise Unavailable(f"git rev-parse HEAD failed (exit {result.code}): {result.last_error_line()}")
    return result.stdout.strip()


def tracked_paths(top: str, env: dict[str, str], timeout: float) -> list[str]:
    """The lines `git ls-files` prints, the paths git tracks relative to top, quoted as git quotes them but for letters beyond
    ASCII, which stay as written; the work tree may no longer hold some."""
    return git_lines(["git", "-c", "core.quotepath=off", "ls-files"], top, env, timeout)


def git_lines(argv: list[str], top: str, env: dict[str, str], timeout: float, end: str = "\n") -> list[str]:
    """The non-empty lines git prints for argv, each ended by end, run in top; a failure is an Unavailable naming the
    command."""
    result = run(argv, top, git_env(env), timeout)
    if result.code != 0:
        said = argv[3:] if argv[1] == "-c" else argv[1:]  # a setting of the call is no part of the command's name
        raise Unavailable(f"git {' '.join(said[:2])} failed (exit {result.code}): {result.last_error_line()}")
    return [line for line in result.stdout.split(end) if line]


def merge_base(top: str, other: str, env: dict[str, str], timeout: float) -> str:
    """The best common ancestor of HEAD and other, a commit or a ref: `main-worktree/HEAD` is the main worktree's HEAD,
    read in this one call."""
    result = run(["git", "merge-base", "HEAD", other], top, git_env(env), timeout)
    if result.code == 1 and not result.stdout.strip():
        raise Unavailable("HEAD and the main worktree's HEAD share no commit")
    if result.code != 0:
        raise Unavailable(f"git merge-base failed (exit {result.code}): {result.last_error_line()}")
    return result.stdout.strip()


def changed_paths(top: str, base: str, env: dict[str, str], timeout: float) -> list[str]:
    """The tracked paths whose work tree content differs from base, committed or not, unquoted: NUL-ended, so a name git
    would quote still names its own folder."""
    return git_lines(["git", "diff", "--name-only", "--no-renames", "-z", base], top, env, timeout, "\0")


def untracked_paths(top: str, env: dict[str, str], timeout: float) -> list[str]:
    """The untracked paths git does not ignore, unquoted as changed_paths prints them."""
    return git_lines(["git", "ls-files", "--others", "--exclude-standard", "-z"], top, env, timeout, "\0")
