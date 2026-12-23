"""The hook payload in, the hook JSON out: which loops receive the map, and the map of the repository holding the
loop's folder; in a linked worktree, of the folders it changed."""

from __future__ import annotations

import json
import os
import time

from . import cache, render, repo
from .command import UNAVAILABLE, Beside, Late, NoCommit, Unavailable
from .plugin_log import PluginLog

# The sub-agent types that receive the map at their start, matched exactly; every other sub-agent receives nothing.
# Each is named twice: Claude Code's plugin agent id, and the Codex role the plugin ships for it (codex/agents).
MAP_AGENT_TYPES = frozenset({
    "flights:foreman", "flights-foreman",
    "flights:foreman-sonnet", "flights-foreman-sonnet",
    "flights:lander", "flights-lander",
})
# Each git question the hook asks itself is bounded by this many seconds, the worktree's by what is left of the hook's
# deadline too: one second lost the map to a loaded host's slow git start. A folder's place is asked whatever the
# deadline, twice when HEAD names no commit, so two of these must fit CAP_SECONDS (4.5).
GIT_TIMEOUT = 2.0


def git_timeout(deadline: float) -> float:
    """The bound of the next git question: GIT_TIMEOUT, or less when the hook's deadline is nearer."""
    return max(0.0, min(GIT_TIMEOUT, deadline - time.monotonic()))


def receives_map(payload: dict) -> bool:
    """SubagentStart: an allowed agent type. SessionStart: the main chat, or an allowed sub-agent's own session start."""
    event = payload.get("hook_event_name")
    if event == "SubagentStart":
        return payload.get("agent_type") in MAP_AGENT_TYPES
    if event == "SessionStart":
        # agent_id is present only inside a sub-agent; the main chat (even under --agent) carries none.
        return "agent_id" not in payload or payload.get("agent_type") in MAP_AGENT_TYPES
    return False


def flight_paths(top: str, env: dict[str, str], deadline: float, log: PluginLog, session: str | None) -> list[str] | None:
    """A linked worktree's changed paths: each path git diff names against the merge-base of its HEAD and the main
    worktree's, and each untracked path git does not ignore, listed beside the diff. None when a git read fails or times
    out, logged as info, so the caller serves the full map: the loop still has one."""
    def timeout() -> float:
        return git_timeout(deadline)

    try:
        untracked = Beside(repo.untracked_paths, top, env, timeout())
        base = repo.merge_base(top, repo.main_worktree_head(top, env, timeout()), env, timeout())
        return repo.changed_paths(top, base, env, timeout()) + untracked.result()
    except Unavailable as error:
        log.record("info", "flight-folders-unread", f"the folders this worktree changed could not be read, so it gets the"
                   f" full map: {error}", "hook.py#flight_paths", session, {"toplevel": top})
        return None


def map_text(cwd: str, env: dict[str, str], deadline: float, log: PluginLog, session: str | None = None) -> str | None:
    """The map for the repository holding cwd: a linked worktree's changed folders, else every folder. None outside a
    git repository, which is no failure: there is no codebase to map; None when no tracked source file names anything,
    where ponytail too adds no map."""
    # The question every answer needs gets GIT_TIMEOUT whatever the deadline: a spent one still says why.
    place = repo.place(cwd, env, GIT_TIMEOUT)
    if place is None:
        return None
    top, head, linked = place
    paths = flight_paths(top, env, deadline, log, session) if linked else None
    lines = cache.map_for(top, head, env, deadline, log)
    # A worktree whose changes reach no folder with a line (fresh, or only non-source files) gets the full map.
    flight = render.flight_map(lines, paths) if paths is not None else ""
    return flight or render.full_map(lines) or None


def response(event: str, text: str) -> str:
    return json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})


def respond(payload: dict, env: dict[str, str], deadline: float, log: PluginLog) -> str | None:
    """The hook's stdout for payload, or None when this loop receives nothing; log records each unavailable map, a Late
    one (still building, git slower than its bound) as info: the next start has it, and a NoCommit one (a repository
    with no commit yet) as info: its first commit brings it."""
    if not receives_map(payload):
        return None
    # Claude Code runs the hook in the session's folder; a payload without cwd means that one.
    cwd = payload.get("cwd") or os.getcwd()
    try:
        text = map_text(cwd, env, deadline, log, payload.get("session_id"))
    except Unavailable as error:
        text = f"{UNAVAILABLE}{error}"
        level, event = (("info", "map-late") if isinstance(error, Late) else ("info", "map-no-commit")
                        if isinstance(error, NoCommit) else ("error", "map-unavailable"))
        log.record(level, event, text, "hook.py#respond", payload.get("session_id"),
                   {"cwd": cwd, "event": payload.get("hook_event_name"), "agentType": payload.get("agent_type")})
    if text is None:
        return None
    return response(payload["hook_event_name"], text)
