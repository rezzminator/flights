"""What a builder or a lander hears at its start: the proven tools of the checkout it stands in."""
import json
import os
import time

import project_home

from . import contract
from .guard import Project, Refused, read
from .place import standing

# Claude Code's spelling of the agents, then the Codex roles'.
AGENT_TYPES = frozenset(f"flights{mark}{name}" for mark in ":-" for name in ("foreman", "foreman-sonnet", "lander"))
MOST_TOOLS, SECONDS = 12, 0.8
INTRO = ("This project's own tools, proven on its past work. One that answers your question goes before any search or script of yours;"
         " REFUSED means do it by hand. From the checkout you work in: {run} NAME ARGS")


def offered(root):
    """([(use, says)], [(name, why it is left out)], the project) of the checkout's tools, the clock kept."""
    project, end = Project(project_home.tracked(root)), time.monotonic() + SECONDS
    rows, left = [], []
    try:
        names = sorted(os.listdir(project.tools))
    except FileNotFoundError:
        names = []
    for name in names:
        try:
            if len(rows) == MOST_TOOLS:
                raise Refused(f"{MOST_TOOLS} tools are told already")
            if time.monotonic() > end:
                raise Refused(f"the hook's {SECONDS:g}s are over")
            tool = contract.tool(name, read(os.path.join(project.tools, name, "tool.json"), "its tool.json", True))
            project.proven(name)
            rows.append((tool["use"].strip(), tool["says"].strip()))
        except Refused as error:
            left.append((name, str(error)))
    return rows, left, project


def respond(payload, log):
    """The hook's stdout, or None; every tool that is not told is logged with why."""
    if payload.get("hook_event_name") != "SubagentStart" or payload.get("agent_type") not in AGENT_TYPES:
        return None
    cwd, session = payload.get("cwd") or os.getcwd(), payload.get("session_id")
    rows, left, project = offered(cwd)
    if rows and standing(cwd)[1] is None:
        left, rows = left + [(use.split()[0], "no guard stands beside it: run `project_tools place`") for use, _ in rows], []
    for name, why in left:
        log.record("warning", "tool-left-out", f"the project tool {name[:80]} is not told: {why}", "hook.py#respond", session, {"tools": project.tools})
    if not rows:
        return None
    text = "\n".join([INTRO.format(run=os.path.join(project.inside, "run")), *(f"- {use}: {says}" for use, says in rows)])
    return json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": text}})


def main(stdin):
    """Answers one hook call; 0 on every path, since a hook never stops an agent."""
    from codebase_map.plugin_log import PluginLog, log_dir, plugin_version

    env = dict(os.environ)
    log = PluginLog("flights", lambda: plugin_version(env), log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), "flights"))
    raw = stdin.read()
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError(f"expected a JSON object, got {type(payload).__name__}")
    except ValueError as error:
        log.record("error", "payload-unreadable", f"the project's tools are not told: the hook payload is not a JSON object ({error})",
                   "hook.py#main", None, {"bytes": len(raw)})
        return 0
    try:
        out = respond(payload, log)
        if out:
            print(out, flush=True)
    except Exception as error:
        import traceback

        log.record("error", "hook-threw", f"the project's tools are not told: {type(error).__name__}: {error}", "hook.py#main",
                   payload.get("session_id"), {"traceback": traceback.format_exc()})
    return 0
