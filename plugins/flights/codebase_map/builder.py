"""The background build a cache miss starts: the folder lines into the cache, its map named the repository's newest."""

from __future__ import annotations

import json
import os
import time

from . import cache
from .command import Unavailable
from .plugin_log import PluginLog


def run_build(top: str, head: str, common: str, env: dict[str, str], log: PluginLog) -> None:
    """The background build: the folder lines into the cache, then the cache pruned; or the reason it failed into the
    .error file beside it."""
    path = cache.cache_path(env, head)
    try:
        # Imported here: only the background build lists the repository's paths and reads its files.
        from . import build

        started = time.monotonic()
        lines = build.map_lines(top, env)
        # Logged before the cache file lands, so the row precedes every hit it makes possible.
        log.record("debug", "map-built", f"built the map of {top} at {head[:12]}", "builder.py#run_build", None,
                   {"toplevel": top, "head": head, "folders": len(lines), "seconds": round(time.monotonic() - started, 3)})
        cache.write_file(path, json.dumps({"format": cache.FORMAT, "toplevel": top, "head": head, "folders": lines}))
        cache._point(env, common, head, log)  # after the entry: until then the earlier map stays the one named
    except Exception as error:
        reason = str(error) if isinstance(error, Unavailable) else f"building the map failed: {type(error).__name__}: {error}"
        # Logged here: a build failing after its hook answered has no other reader.
        log.record("error", "map-build-failed", reason, "builder.py#run_build", None, {"toplevel": top, "head": head})
        cache.write_file(cache._error_path(path), reason)
        return
    cache.prune(os.path.dirname(path), time.time(), log)
