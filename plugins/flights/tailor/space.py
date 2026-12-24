"""The disk a replay takes: the check that its copies fit before one is made, what a failed practice run keeps of its copy, and
the removal of every copy, a killed replay's too. A run that has ended keeps no clone, no bare copy and no /tmp.
"""

from __future__ import annotations

import contextlib
import fcntl
import glob
import hashlib
import os
import shutil
import stat

from . import cache, sandbox
from .lane import LaneError

MARGIN = 2 ** 30  # left free beside the copies
FILE, TOTAL = 2 ** 20, 20 * 2 ** 20  # what one kept file, and all of one run's together, may weigh
COPIES = ("tree", "tmp", "config", "quiet", "job")  # in a run's folder; `config` holds the login


def remove(folder: str) -> None:
    """Deletes a run's folder, the read-only folders a build tool left in it and those a chmod closed to everyone too."""
    def again(call, path, _):
        os.chmod(os.path.dirname(path), stat.S_IRWXU)
        if not os.path.lexists(path):  # gone with a folder removed below
            return
        if not os.path.islink(path):
            os.chmod(path, stat.S_IRWXU)
        if call in (os.unlink, os.rmdir):
            call(path)
        elif os.path.isdir(path) and not os.path.islink(path):
            remove(path)  # what failed opens or lists the folder and removes nothing: the folder, now open, goes whole
        else:
            os.unlink(path)

    if os.path.lexists(folder):
        shutil.rmtree(folder, onerror=again)


def clear(run: str) -> None:
    for name in COPIES:
        remove(os.path.join(run, name))


@contextlib.contextmanager
def alone(lane):
    """Held while a replay works. One that starts while no other works on the project first deletes the copies left in any run
    folder, those of a killed replay among them; the lock of a killed one is gone with its process."""
    project = os.path.dirname(lane.state)
    os.makedirs(project, exist_ok=True)
    with open(os.path.join(project, ".replay.lock"), "w", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            for run in glob.glob(os.path.join(glob.escape(project), "*", "runs", "*", "*", "*")):
                clear(run)
        fcntl.flock(handle, fcntl.LOCK_SH)
        yield


def weigh(lane, job: dict) -> int:
    """The bytes one copy of a job takes: its checked-out files and what its brief names under /tmp. A tree git cannot read counts
    nothing, its run says why."""
    total = 0
    with contextlib.suppress(ValueError):
        for source, commits in cache.repositories(lane, job):
            for line in cache.git(source, "ls-tree", "-r", "-l", "-z", commits[-1]).split("\0"):
                size = line.partition("\t")[0].split()[-1:]
                total += int(size[0]) if size and size[0] != "-" else 0
    with open(os.path.join(lane.state, "jobs", job["id"], "brief.md"), encoding="utf-8", errors="replace") as handle:
        return total + sandbox.tmp_size(handle.read(), lane.root)


def stored(lane, jobs: list[dict]) -> int:
    """The bytes of the caches the jobs need and do not have yet, each counted once however many runs borrow it."""
    # shortcut: what a fetch adds to a cache that stands is not counted; count it when a fetch ever fills a disk
    sizes = {}
    for job in jobs:
        with contextlib.suppress(ValueError):
            for source, _ in cache.repositories(lane, job):
                store = cache.path(lane, source)
                if store not in sizes and not os.path.isdir(store):
                    said = dict(line.split(": ", 1) for line in cache.git(source, "count-objects", "-v").splitlines())
                    sizes[store] = 1024 * (int(said["size"]) + int(said["size-pack"]))
    return sum(sizes.values())


def room(lane, jobs: list[dict], copies: int) -> None:
    """Refuses a replay whose `copies`, all standing at once, do not fit the disk the run folders are on."""
    jobs = list({job["id"]: job for job in jobs}.values())
    need = copies * max(weigh(lane, job) for job in jobs) + stored(lane, jobs) + MARGIN
    place = os.path.dirname(lane.state)
    free = shutil.disk_usage(place).free
    if free < need:
        raise LaneError(f"the copies made at once ({copies}) need {need / 2 ** 30:.1f} GiB free and {free / 2 ** 30:.1f} GiB is free at "
                        f"{lane.state}: free disk, or lower --at-once")


def _mark(path: str) -> tuple:
    """(kind, what tells its content) of what stands at a path; a link is never followed, a pipe or socket never opened."""
    try:
        mode = os.lstat(path).st_mode
        if stat.S_ISLNK(mode):
            return "link", os.readlink(path)
        if not stat.S_ISREG(mode):
            return "other", ""
        held = hashlib.sha256()
        with open(path, "rb") as handle:
            for part in iter(lambda: handle.read(2 ** 20), b""):
                held.update(part)
        return "file", (held.digest(), mode & 0o111)
    except OSError as error:
        return "unread", error.strerror


def snapshot(tree: str) -> dict[str, tuple]:
    """{path: mark} of everything in a copy but git's own folders. Read by walking it: git is never run on a repository an agent
    has had its hands on, whose settings can name commands."""
    out = {}

    def unread(error):
        out[os.path.relpath(error.filename, tree)] = ("unread", error.strerror)

    for at, folders, names in os.walk(tree, onerror=unread):
        folders[:] = [name for name in folders if name != ".git"]
        for name in names + [one for one in folders if os.path.islink(os.path.join(at, one))]:
            if name != ".git":
                path = os.path.join(at, name)
                out[os.path.relpath(path, tree)] = _mark(path)
    return out


def keep(run: str, before: dict[str, tuple]) -> None:
    """Writes `changed.txt`, one line a path that differs from the job's start, and under `changed/` those files themselves."""
    tree = os.path.join(run, "tree")
    after, lines, left = snapshot(tree), [], TOTAL
    for path in sorted(set(before) | set(after)):
        if before.get(path) == after.get(path):
            continue
        if path not in after:
            lines.append(f"deleted {path}")
            continue
        kind, held = after[path]
        word = "changed" if path in before else "added"
        if kind == "link":
            lines.append(f"link {path} -> {held}")
        elif kind != "file":
            lines.append(f"{word} {path}, {held or 'not a file'}")
        else:
            size = os.path.getsize(os.path.join(tree, path))
            if size > min(FILE, left):
                lines.append(f"{word} {path}, not kept: too large")
                continue
            left -= size
            place = os.path.join(run, "changed", path)
            os.makedirs(os.path.dirname(place), exist_ok=True)
            shutil.copyfile(os.path.join(tree, path), place)
            lines.append(f"{word} {path}")
    with open(os.path.join(run, "changed.txt"), "w", encoding="utf-8", errors="replace") as handle:
        handle.write("".join(line + "\n" for line in lines))


@contextlib.contextmanager
def changes(run: str, is_kept: bool):
    """Around the command that works in `{run}/tree`: with `is_kept`, what it changed there is kept."""
    before = snapshot(os.path.join(run, "tree")) if is_kept else None
    try:
        yield
    finally:
        if is_kept:
            keep(run, before)
