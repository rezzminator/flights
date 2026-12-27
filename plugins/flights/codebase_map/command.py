"""The one door for running a command: bounded by a timeout, every failure an Unavailable that says why (Late for a
timeout); and the one door for starting this package as a detached background process."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from collections.abc import Callable

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
# Background processes this process started and has not reaped: one still running when the hook answers outlives it.
STARTED: list[subprocess.Popen] = []


# The unavailable line a loop receives is this prefix and the reason.
UNAVAILABLE = "Codebase map unavailable: "


class Unavailable(Exception):
    """The map cannot be built; the message is the reason the injected line names."""


class Late(Unavailable):
    """The map did not arrive in the hook's time, a normal state rather than a fault: a build still running, or a
    command slower than its bound on a loaded host; the next start tries again."""


class NoCommit(Unavailable):
    """The repository has no commit yet, a normal state rather than a fault: the map is kept per commit, and the first
    commit brings it."""


class Result:
    # Written out: importing dataclasses costs a hook more than the rest of this package.
    def __init__(self, code: int, stdout: str, stderr: str) -> None:
        self.code, self.stdout, self.stderr = code, stdout, stderr

    def last_error_line(self) -> str:
        lines = [line.strip() for line in self.stderr.splitlines() if line.strip()]
        return lines[-1] if lines else "no error output"


def run(argv: list[str], cwd: str, env: dict[str, str], timeout: float) -> Result:
    """Run argv in cwd with env; a missing directory or a missing program raise Unavailable, the timeout Late."""
    if not os.path.isdir(cwd):
        raise Unavailable(f"the directory {cwd} does not exist")
    try:
        done = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise Unavailable(f"{argv[0]} is not on PATH") from None
    except subprocess.TimeoutExpired:
        raise Late(f"`{' '.join(argv[:2])}` took longer than {timeout:g}s") from None
    except OSError as error:
        raise Unavailable(f"`{' '.join(argv[:2])}` could not start: {error}") from None
    return Result(done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"))


class Beside:
    """One call running on its own thread beside the caller's; a thread by hand, since concurrent.futures loads logging
    into every hook."""

    def __init__(self, call: Callable[..., list[str]], *args: object) -> None:
        self._lines: list[str] = []
        self._failure: Unavailable | None = None
        self._thread = threading.Thread(target=self._run, args=(call, args), daemon=True)
        try:
            self._thread.start()
        except RuntimeError:  # the host refuses a thread: ask in turn instead
            self._thread = None
            self._run(call, args)

    def _run(self, call: Callable[..., list[str]], args: tuple[object, ...]) -> None:
        try:
            self._lines = call(*args)
        except Unavailable as error:
            self._failure = error

    def result(self) -> list[str]:
        """The call's lines, waited for; its Unavailable raised here."""
        if self._thread is not None:
            self._thread.join()
        if self._failure is not None:
            raise self._failure
        return self._lines


def start_background(args: list[str], env: dict[str, str], what: str) -> subprocess.Popen:
    """This package run detached with args (`build {top} {head} {common}`), in its own session; tracked in STARTED.
    what names it in the Unavailable a failed start raises."""
    argv = [sys.executable, "-I", "-B", PACKAGE_DIR, *args]
    try:
        started = subprocess.Popen(
            argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, close_fds=True,
        )
    except OSError as error:
        raise Unavailable(f"the {what} could not start: {error}") from None
    STARTED.append(started)
    return started
