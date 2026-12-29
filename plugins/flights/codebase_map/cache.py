"""The per-commit cache: a repository's map, as its folder lines, keyed by HEAD alone under
${XDG_CACHE_HOME:-$HOME/.cache}/flights/map/, so every work tree at one commit reads one build. A hit runs no build. A
miss starts the build as a detached background process. A repository that has a map of an earlier commit is answered
with its newest at once, the header saying so; one that has none waits for the build up to the hook's deadline, not at
all after a compaction, then says the map is still building, and the build finishes into the cache for the next start.
`{repository}.latest` names that newest map. Each landed build prunes week-old files, but not a standing repository's.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time

from .command import STARTED, Late, Unavailable, start_background
from .plugin_log import PluginLog

# Bumped when the entry format changes, so an older cache is never read (4 was folder lines per HEAD). It is part of the
# key and stored in the entry, which load checks.
FORMAT = 5
# How often a waiting hook looks for the build's result.
POLL_SECONDS = 0.05
# A cache file older than this goes at the next build: an entry long left, a failure's reason, a killed build's temp file.
PRUNE_SECONDS = 7 * 24 * 3600


def cache_dir(env: dict[str, str], part: str = "map") -> str:
    """${XDG_CACHE_HOME:-$HOME/.cache}/flights/{part}: `map` holds the map cache, `flight-log` the flights panel's."""
    base = env.get("XDG_CACHE_HOME") or (os.path.join(env["HOME"], ".cache") if env.get("HOME") else "")
    if not base:
        raise Unavailable("neither XDG_CACHE_HOME nor HOME is set, so there is no cache directory")
    return os.path.join(base, "flights", part)


def pointer_path(env: dict[str, str], common: str) -> str:
    """The file naming the newest map of the repository whose git common directory is common."""
    return os.path.join(cache_dir(env), f"{hashlib.sha256(common.encode()).hexdigest()[:40]}.latest")


def cache_path(env: dict[str, str], head: str) -> str:
    # No top level in the key: another tree at one commit can read a dirty tree's names, the price of one build per commit.
    return os.path.join(cache_dir(env), _entry_name(head))


def _entry_name(head: str) -> str:
    return hashlib.sha256(f"{FORMAT}\0{head}".encode()).hexdigest()[:40] + ".json"


def _error_path(path: str) -> str:
    return path[: -len(".json")] + ".error"


def write_file(path: str, text: str) -> None:
    import tempfile  # only a build writes: a hook that reads the cache skips the import

    # Written beside its final name and renamed into place, so a reader never sees half a file.
    handle, temp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".building-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(temp, path)
    except BaseException:
        os.unlink(temp)
        raise


def load(path: str, head: str) -> list[tuple[str, str]] | None:
    """The cached folder lines, or None without a usable entry for this format and HEAD; its toplevel is not checked."""
    try:
        with open(path, encoding="utf-8") as handle:
            stored = json.load(handle)
    except (FileNotFoundError, ValueError):
        return None
    if not isinstance(stored, dict) or (stored.get("format"), stored.get("head")) != (FORMAT, head):
        return None
    folders = stored.get("folders")
    # A file of another shape is no usable entry: the miss rebuilds it in place.
    if not isinstance(folders, list) or not all(
            isinstance(pair, list) and len(pair) == 2 and all(isinstance(part, str) for part in pair) for pair in folders):
        return None
    return [(folder, line) for folder, line in folders]


def _pointed(path: str, log: PluginLog) -> tuple[str, str] | None:
    """(common directory, head) a pointer file names, or None for no pointer, one of another shape and, said in a warning
    row, one that cannot be read."""
    try:
        with open(path, encoding="utf-8") as handle:
            stored = json.load(handle)
    except (FileNotFoundError, ValueError):
        return None
    except OSError as error:
        log.record("warning", "cache-pointer-unread", f"reading {path} failed: {error}", "cache.py#_pointed", None, {"path": path})
        return None
    if not isinstance(stored, dict) or not all(isinstance(stored.get(key), str) for key in ("repo", "head")):
        return None
    return stored["repo"], stored["head"]


def _earlier(env: dict[str, str], common: str, log: PluginLog) -> tuple[str, list[tuple[str, str]]] | None:
    """(head, folder lines) of the repository's newest map, or None."""
    pointed = _pointed(pointer_path(env, common), log)
    try:
        lines = load(cache_path(env, pointed[1]), pointed[1]) if pointed else None
    except OSError as error:
        log.record("warning", "cache-entry-unread", f"reading the newest map of {common} failed: {error}", "cache.py#_earlier",
                   None, {"head": pointed[1]})
        return None
    return (pointed[1], lines) if lines else None


def _point(env: dict[str, str], common: str, head: str, log: PluginLog) -> None:
    """Name head's map the repository's newest. A failure is a warning row: the map itself is there."""
    path = pointer_path(env, common)
    try:
        write_file(path, json.dumps({"repo": common, "head": head}))
    except OSError as error:
        log.record("warning", "cache-pointer-failed", f"naming the newest map of {common} failed: {error}",
                   "cache.py#_point", None, {"path": path, "head": head})


def _standing(env_dir: str, names: list[str], log: PluginLog) -> set[str]:
    """The pointer and entry names of every repository that still stands: kept at any age, its fallback."""
    kept = set()
    for name in names:
        if name.endswith(".latest"):
            pointed = _pointed(os.path.join(env_dir, name), log)
            if pointed and os.path.isdir(pointed[0]):
                kept.update((name, _entry_name(pointed[1])))
    return kept


def prune(directory: str, now: float, log: PluginLog, what: str = "map cache") -> None:
    """Remove directory's cache files (*.json, *.error, *.latest, .building-*) last written more than PRUNE_SECONDS before
    now, a standing repository's pointer and map kept. A failure is a warning row, never raised: the build has landed."""
    removed = 0
    try:
        with os.scandir(directory) as scan:
            entries = list(scan)
        kept = _standing(directory, [entry.name for entry in entries], log)
        for entry in entries:
            if entry.name in kept or not (entry.name.endswith((".json", ".error", ".latest")) or entry.name.startswith(".building-")):
                continue
            try:
                if entry.is_file(follow_symlinks=False) and now - entry.stat(follow_symlinks=False).st_mtime > PRUNE_SECONDS:
                    os.unlink(entry.path)
                    removed += 1
            except FileNotFoundError:
                pass  # another build's prune took it first
    except OSError as error:
        log.record("warning", "cache-prune-failed", f"pruning the {what} {directory} failed: {error}", "cache.py#prune",
                   None, {"directory": directory, "removed": removed})
        return
    if removed:
        log.record("debug", "cache-pruned", f"removed {removed} {what} files older than 7 days from {directory}",
                   "cache.py#prune", None, {"directory": directory, "removed": removed})


def _reap(build_process: subprocess.Popen, deadline: float) -> None:
    # Its result is written, so it is exiting; one that lingers past the deadline finishes on its own.
    try:
        build_process.wait(timeout=max(0.0, deadline - time.monotonic()))
        STARTED.remove(build_process)
    except subprocess.TimeoutExpired:
        pass


def map_for(top: str, head: str, common: str, env: dict[str, str], deadline: float, log: PluginLog,
            wait: bool = True) -> tuple[list[tuple[str, str]], str]:
    """(the folder lines, [] when no file names anything; the header's note, "" for head's own map). head's map comes
    from the cache, whichever tree built it; else it is built from top in the background and the repository's newest
    earlier map answers at once. With none, the build is waited for until deadline, or not at all without wait."""
    path = cache_path(env, head)
    hit, detail = load(path, head), {"toplevel": top, "head": head, "path": path}
    if hit is not None:
        log.record("debug", "cache-hit", f"map of {top} at {head[:12]} read from the cache", "cache.py#map_for", None, detail)
        # No pointer to an entry (a clone at a commit another built): this one is named; a newer one stays.
        pointed = _pointed(pointer_path(env, common), log)
        if not pointed or not os.path.exists(cache_path(env, pointed[1])):
            try:
                os.utime(path)  # fresh before a pointer names it, so a prune running beside keeps it
            except OSError as error:
                log.record("warning", "cache-touch-failed", f"touching {path} failed: {error}", "cache.py#map_for", None, detail)
            _point(env, common, head, log)
        return hit, ""
    log.record("debug", "cache-miss", f"map of {top} at {head[:12]} not cached; building it", "cache.py#map_for", None, detail)
    earlier = _earlier(env, common, log)
    failed = None  # read before the unlink that clears it for this build
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        failed = _last_failure(path)
        os.unlink(_error_path(path))
    except FileNotFoundError:
        pass
    except OSError as error:
        raise Unavailable(f"the cache directory {os.path.dirname(path)} is unusable: {error}") from None
    note = ", from an earlier commit"
    try:
        build_process = start_background(["build", top, head, common], env, "map build")
    except Unavailable as error:
        if not earlier:
            raise
        log.record("error", "map-build-unstarted", str(error), "cache.py#map_for", None, detail)
        return earlier[1], f"{note}; {error}"
    if earlier:
        log.record("debug", "cache-stale", f"serving {earlier[0][:12]}'s map for {head[:12]}", "cache.py#map_for", None, detail)
        return earlier[1], note + (f"; the last build for HEAD failed: {' '.join(failed.split())}" if failed else "")
    late = f"the map for commit {head[:12]} is still building; it goes on in the background and is ready at the next start"
    if not wait:
        if failed:  # a build that keeps failing is never "still building" for good
            raise Unavailable(failed)
        raise Late(late)
    while True:
        hit = load(path, head)
        if hit is not None:
            _reap(build_process, deadline)
            return hit, ""
        reason = _last_failure(path)
        if reason is not None:
            _reap(build_process, deadline)
            raise Unavailable(reason)
        if time.monotonic() >= deadline:
            raise Late(late)
        time.sleep(POLL_SECONDS)


def _last_failure(path: str) -> str | None:
    """The reason the last build of path's commit failed; None when it left none."""
    try:
        # Left in place: every hook waiting on this commit reads it; the next miss removes it before its build.
        with open(_error_path(path), encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return None
