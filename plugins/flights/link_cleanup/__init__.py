"""link_cleanup: removes the rule links earlier flights versions made in the user's Claude rules folder.

Claude Code runs `python3 -I -B {plugin}/link_cleanup` (hooks/hooks.json) at the main chat's SessionStart, with the hook
payload on stdin. Every symlink named `flights-{stem}.md` directly in `rules` under the Claude config folder
($CLAUDE_CONFIG_DIR, else the one in $HOME) that points at a `rules/{stem}.md` is removed; a regular file, folder or
any other link of such a name is never touched. The
chat hears nothing when there was nothing to remove, one line when a link went, and one
`Flights rule links not removed: {reason}` line, logged, when it could not look or remove. `main` is the entry point; it
exits 0 on every path.

- __main__.py: puts the package's parent on sys.path, which `python3 -I` leaves out, and calls main.
- links.py: the leftover links: the rules folder, their names, their removal.

The hook's JSON answer and the logging library are codebase_map's (hook.response, plugin_log), shared, not copied.
"""

from __future__ import annotations

import json
import os
import sys

from codebase_map.plugin_log import PluginLog, log_dir, plugin_version

from .links import NOT_REMOVED, NotRemoved, remove, rules_dir

PLUGIN = "flights"


def main(argv: list[str]) -> int:
    """Remove the leftover links for one SessionStart; always exit 0, never blocking the session."""
    env = dict(os.environ)
    log = PluginLog(PLUGIN, lambda: plugin_version(env), log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), PLUGIN))
    try:
        payload = json.loads(sys.stdin.buffer.read())
    except (ValueError, OSError, AttributeError):  # AttributeError: a closed stdin is None
        payload = None  # nothing here needs it: only the session id for a log row is lost
    if not isinstance(payload, dict):
        payload = {}
    session = payload.get("session_id")
    rules, text = None, None
    try:
        rules = rules_dir(env)
        removed = remove(rules)
        if removed:
            text = f"Flights no longer links rules; removed from {rules}: {', '.join(removed)}."
    except NotRemoved as error:
        text = f"{NOT_REMOVED}{error}"
        log.record("error", "rule-links-not-removed", text, "__init__.py#main", session, {"rules": rules})
    except Exception as error:  # a bug still answers the chat, never a silent session start
        import traceback  # here alone: every session start would pay for it

        traceback.print_exc(file=sys.stderr)
        text = f"{NOT_REMOVED}internal error: {type(error).__name__}: {error}"
        log.record("error", "rule-links-not-removed", text, "__init__.py#main", session, {"traceback": traceback.format_exc()})
    if text is not None:
        from codebase_map.hook import response  # most starts say nothing

        print(response(str(payload.get("hook_event_name") or "SessionStart"), text))
    return 0
