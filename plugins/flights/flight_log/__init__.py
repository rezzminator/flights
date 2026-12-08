"""flight_log: every flight on this machine and its price, read from Claude Code's own transcripts, for the `/flights`
panel.

The panel's hooks module (hooks/flights-panel.ts) runs `python3 -I -B {plugin}/flight_log` and draws what it prints: one
JSON document, `{"rows": [...], "details": {key: ...}, "flights": n, "total": price, "projects": folder, "seconds": s}`, or
`{"error": text}` with exit 1 when the scan cannot run; `log {level} {event} {message}` writes one plugin-log row for
it. `main` is the entry point.

- __main__.py: puts the package's parent on sys.path, which `python3 -I` leaves out, and calls main.
- transcript.py: one transcript read into the summary a flight needs (its calls, brief, cwd, spawned agents, times),
  cached per file by size and mtime under ${XDG_CACHE_HOME:-$HOME/.cache}/flights/flight-log/, pruned after a week
  unused.
- flights.py: the transcript folder, which agents fly which flight, the window, the lander's status, the agents' price
  and the main chat's estimated share.
- price.py: the one price table, USD per million tokens by model id, and the door that prices a call.
- view.py: each flight as its list row's cells and its detail's lines.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import time
from functools import partial

from codebase_map.cache import cache_dir, prune
from codebase_map.command import Unavailable
from codebase_map.plugin_log import PluginLog, log_dir, plugin_version

from . import flights, transcript, view

PLUGIN = "flights"


class Reader:
    """transcript.read as a picklable callable for the pool; a transcript it cannot read or parse is logged and answers
    None, and one it could not cache is logged and still answers its summary."""

    def __init__(self, cache: str, env: dict[str, str]):
        self.cache = cache
        self.env = env

    def log(self, event: str, message: str) -> None:
        log = PluginLog(PLUGIN, plugin_version(self.env), log_dir(self.env.get("PLUGIN_LOG_DIR"), self.env.get("HOME"), PLUGIN))
        log.record("warning", event, message, "flight_log/__init__.py#Reader")

    def __call__(self, path: str):
        try:
            summary, unstored = transcript.read(self.cache, path)
        except (OSError, ValueError, TypeError) as error:
            self.log("flight-log-transcript-unreadable", f"the flights panel skipped {path}: {error}")
            return None
        if unstored is not None:
            self.log("flight-log-cache-failed", f"the flights panel could not cache {path}, so the next scan reads it again: {unstored}")
        return summary


def read_meta(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as handle:
            meta = json.load(handle)
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def scan(env: dict[str, str], log: PluginLog, mapper=map) -> dict:
    """The panel's document; raises ValueError or Unavailable when there is no transcript folder or cache."""
    started = time.monotonic()
    projects = flights.projects_dir(env)
    if not os.path.isdir(projects):
        raise ValueError(f"Claude Code's transcript folder {projects} does not exist")
    cache = cache_dir(env, "flight-log")
    found = flights.build(projects, Reader(cache, env), read_meta, mapper)
    if os.path.isdir(os.path.join(cache, "files")):
        prune(os.path.join(cache, "files"), time.time(), log, "flights panel cache")
    return {"rows": [view.row(flight) for flight in found], "details": {view.key(flight): view.detail(flight) for flight in found},
            "flights": len(found), "total": view.usd(sum(flight["agents_usd"] + flight["share_usd"] for flight in found),
                                                      sum(flight["agents_unpriced"] + flight["share_unpriced"] for flight in found)),
            "projects": projects, "seconds": round(time.monotonic() - started, 1)}


def main(argv: list[str]) -> int:
    env = dict(os.environ)
    log = PluginLog(PLUGIN, plugin_version(env), log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), PLUGIN))
    if len(argv) == 4 and argv[0] == "log" and argv[1] in ("error", "warning", "info"):
        # The panel's hooks module logs through the plugin's one log library: `log {level} {event} {message}`.
        log.record(argv[1], argv[2], argv[3], "hooks/flights-panel.ts")
        return 0
    try:
        # Sessions are read side by side: a first scan reads gigabytes. Fork keeps `python3 -I`'s path fix-up.
        if "fork" in multiprocessing.get_all_start_methods():
            with multiprocessing.get_context("fork").Pool(min(8, os.cpu_count() or 1)) as pool:
                document = scan(env, log, partial(pool.imap_unordered, chunksize=1))
        else:
            document = scan(env, log)
    except (ValueError, Unavailable, OSError) as error:
        text = f"the flights panel cannot scan: {error}"
        log.record("error", "flight-log-scan-failed", text, "flight_log/__init__.py#main")
        print(json.dumps({"error": text}))
        return 1
    print(json.dumps(document))
    return 0
