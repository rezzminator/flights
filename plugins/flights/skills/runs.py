#!/usr/bin/env python3
"""runs.py ROOT SESSION: the one rule for how long the review and scout tools keep what they write. Each tool starts it on
its own folder under /tmp at every call. A run folder, and each file of ROOT/seen, that has not changed for a day goes;
what is younger stays, since a later call or a reader still opens it. A link is never followed, nothing else is removed,
and what cannot be removed is a row of the plugin log, never a failed call.
"""
import os
import re
import shutil
import stat
import sys
import time

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # `python3 -I`: codebase_map is the plugin's

from codebase_map.plugin_log import PluginLog, log_dir, plugin_version  # noqa: E402

KEPT_S = 24 * 3600
RUN = re.compile(r".+-\d{13}(-[0-9a-z]*)?")  # {checkout}-{milliseconds}[-{random}], as the hooks name a run


def _entries(folder, failed):
    """The folder's entries with what each is itself, a link not followed; none for a folder that is not there."""
    try:
        if not stat.S_ISDIR(os.lstat(folder).st_mode):
            raise NotADirectoryError(20, "not a folder of its own", folder)
        with os.scandir(folder) as found:
            names = [entry.name for entry in found]
    except FileNotFoundError:
        return
    except OSError as error:
        failed.append((folder, error))
        return
    for name in names:
        path = os.path.join(folder, name)
        try:
            yield name, path, os.lstat(path)
        except FileNotFoundError:
            continue  # another call removed it
        except OSError as error:
            failed.append((path, error))


def _remove(path, is_folder, failed):
    """Removes one run folder or record; another call removing it at the same time is no failure."""
    errors = []

    def refused(_step, _path, error):
        error = error[1] if isinstance(error, tuple) else error
        if not isinstance(error, FileNotFoundError):
            errors.append(error)

    if is_folder:
        shutil.rmtree(path, **{"onexc" if sys.version_info >= (3, 12) else "onerror": refused})
    else:
        try:
            os.unlink(path)
        except OSError as error:
            refused(None, path, error)
    failed.extend((path, error) for error in errors[:1])
    return not errors


def prune(root, now):
    """(removed, kept, [(path, error)]) of one tool's folder."""
    removed, kept, failed = 0, 0, []
    for name, path, found in _entries(root, failed):
        if name == "seen" and stat.S_ISDIR(found.st_mode):
            old = [(at, False, its) for _, at, its in _entries(path, failed) if stat.S_ISREG(its.st_mode)]
        elif RUN.fullmatch(name) and stat.S_ISDIR(found.st_mode):
            old = [(path, True, found)]
        else:
            continue
        for at, is_folder, its in old:
            if now - its.st_mtime <= KEPT_S:
                kept += 1
            elif _remove(at, is_folder, failed):
                removed += 1
    return removed, kept, failed


def main(args):
    env = dict(os.environ)
    log = PluginLog("flights", lambda: plugin_version(env), log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), "flights"))
    began = time.monotonic()
    root, session = args
    removed, kept, failed = prune(root, time.time())
    outcome = "failed" if failed else "done" if removed else "nothing"
    cause = type(failed[0][1]).__name__ if failed else None
    if failed:
        path, error = failed[0]
        log.record("warning", "run-prune-failed", f"{len(failed)} could not be removed, the first {path}: {error}", "runs.py#main", session,
                   {"cause": cause, "failed": len(failed)})
    log.record("info", "runs-pruned", f"old runs of {os.path.basename(root)}: {removed} removed, {kept} kept", "runs.py#main", session,
               {"outcome": outcome, "cause": cause, "removed": removed, "kept": kept, "failed": len(failed),
                "ms": round((time.monotonic() - began) * 1000)})


if __name__ == "__main__":
    main(sys.argv[1:])
