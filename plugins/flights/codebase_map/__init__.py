"""codebase_map: the codebase map, ponytail's symbol map ported: one line per source folder naming its exported functions,
classes and types, within 2000 characters.

Claude Code runs `python3 -I -B {plugin}/codebase_map` (hooks/hooks.json) at the main chat's
SessionStart and at each sub-agent's SubagentStart, with the hook payload on stdin; the map
reaches the main chat and the flights builder agent types only (the SubagentStart matcher starts no process for any
other type, and MAP_AGENT_TYPES decides). Beside the map the main chat in Claude Code hears which languages of the
repository have no language kit (`language_kit/`). `main` is the entry point: with
no argument it answers the hook, with `build {toplevel} {head} {git common dir}` it is the background builder a
cache miss starts.

- __main__.py: puts the package's parent on sys.path, which `python3 -I` leaves out, and calls main.
- hook.py: the hook payload in, the hook JSON out; which loops receive the map (MAP_AGENT_TYPES); a linked worktree's
  changed paths; the languages without a kit, beside the map.
- cache.py: the per-commit cache of a repository's folder lines, one per HEAD; a miss starts the background build and
  serves the repository's newest earlier map, else waits for the build (not after a compaction); a landed build prunes
  week-old files, each repository's newest map kept.
- builder.py: the background build a miss starts: the folder lines into the cache, its map named newest, the cache pruned.
- build.py: the folder lines, ponytail's buildMap ported: the names each tracked source file defines, one line per folder.
- render.py: the map text: every folder line inside the budget, or the changed folders' lines alone.
- repo.py: the git questions: where a folder stands (top level, HEAD, linked or not, in one call), the paths git tracks; a linked worktree's base and
  the paths it changed.
- command.py: the one door for running a command, one running beside another (Beside), the one for starting a background process, Unavailable and its line, Late
  (a timeout or a build still running: logged as info, not a fault).
- plugin_log.py: the plugin-log library: level files under $PLUGIN_LOG_DIR/flights (else ~/.local/state/flights/logs).
"""

from __future__ import annotations

import json
import os
import sys
import time

from .plugin_log import PluginLog, log_dir, plugin_version

PLUGIN = "flights"
# The whole hook answers within this many seconds; a cache miss still building then says so.
CAP_SECONDS = 4.5


def main(argv: list[str]) -> int:
    """Answer one hook call from stdin, or run the background build; always exit 0, never blocking the session."""
    # Imported here: link_cleanup takes plugin_log alone from this package.
    from . import builder, hook
    from .command import UNAVAILABLE

    env = dict(os.environ)
    log = PluginLog(PLUGIN, lambda: plugin_version(env), log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), PLUGIN))
    if len(argv) == 4 and argv[0] == "build":
        builder.run_build(argv[1], argv[2], argv[3], env, log)
        return 0
    deadline = time.monotonic() + CAP_SECONDS
    # Bytes: json.loads decodes them inside the try, so a payload that is not UTF-8 is said, not a traceback.
    raw = sys.stdin.buffer.read()
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError(f"expected a JSON object, got {type(payload).__name__}")
    except ValueError as error:
        # No event to answer by name: plain stdout is what a SessionStart hook adds as context.
        text = f"{UNAVAILABLE}the hook payload is not a JSON object ({error})"
        log.record("error", "payload-unreadable", f"{text}; Claude Code sends a JSON object on stdin, so a hand run of the"
                   " hook pipes one", "__init__.py#main", None, {"bytes": len(raw)})
        print(text)
        return 0
    try:
        out = hook.respond(payload, env, deadline, log)
    except Exception as error:  # a bug still answers the loop, never a silent session start
        import traceback  # here alone: every hook call would pay for it

        traceback.print_exc(file=sys.stderr)
        text = f"{UNAVAILABLE}internal error: {type(error).__name__}: {error}"
        # Logged for every loop: one receiving no map has no other reader.
        log.record("error", "hook-threw", text, "__init__.py#main", payload.get("session_id"), {"traceback": traceback.format_exc()})
        if not hook.receives_map(payload):
            return 0
        # A bug in the map takes nothing from the main chat but the map.
        kits = hook.kit_lines(payload, env, hook.git_timeout(deadline), log) if hook.is_claude_main_chat(payload, env) else []
        out = hook.response(str(payload.get("hook_event_name")), "\n\n".join([text, *kits]))
    if out is not None:
        print(out)
    return 0
