"""codex_setup: what Codex needs from the plugin that a Codex plugin cannot carry: the roles and the rules.

Codex runs `python3 -I -B {plugin}/codex_setup` (codex/hooks.json, named by .codex-plugin/plugin.json) at SessionStart,
with the hook payload on stdin and PLUGIN_ROOT set; Claude Code never reads that hooks file nor sets PLUGIN_ROOT, and
without it the package does nothing. It installs the shipped roles into {codex home}/agents (roles load from the next
session) and answers with one context: the persona, the rules the Codex home's AGENTS.md lacks, one line per role change
or failure, logged, and the plugin-root line every flights skill needs. The persona and the rules come first: nothing that
varies between chats stands before them. `main` is the entry point; it exits 0 on every path.

- __main__.py: puts the package's parent on sys.path, which `python3 -I` leaves out, and calls main.
- roles.py: the roles: the Codex home, the ownership marker, the atomic write, the sync and its line; opencode_setup
  installs its files by them.
- rules.py: the persona, and the rules in rules/: AGENTS.md's compiled-rule labels, the frontmatter cut, the flights:{agent} → flights-{agent} rename.

The hook's JSON answer and the logging library are codebase_map's (hook.response, plugin_log), shared, not copied.
"""

from __future__ import annotations

import json
import os
import sys
import traceback

from codebase_map.hook import response
from codebase_map.plugin_log import PluginLog, log_dir, plugin_version

from .roles import NOT_INSTALLED, NotInstalled, codex_home, sync
from .rules import Unreadable, context, persona

PLUGIN = "flights"
RULES_NOT_GIVEN = "Flights rules not given: "
PERSONA_NOT_GIVEN = "Flights persona not given: "


def root_line(root: str) -> str:
    """What a flights skill written for Claude Code needs to run under Codex."""
    return (f"Flights plugin root: {root}. In a flights skill, ${{CLAUDE_PLUGIN_ROOT}} is this path, and"
            " flights:{agent} names the Codex role flights-{agent}.")


def main(argv: list[str]) -> int:
    """Install the roles and give the rules for one SessionStart; always exit 0, never blocking the session."""
    try:
        return run(dict(os.environ))
    except Exception as error:  # logger setup, the stdin read or the print: still answer, never a traceback
        traceback.print_exc(file=sys.stderr)
        try:
            print(response("SessionStart", f"{NOT_INSTALLED}internal error: {type(error).__name__}: {error}"))
        except OSError:
            pass  # stdout gone: nothing can be answered
        return 0


def run(env: dict[str, str]) -> int:
    """The work of main; any raise is main's to answer."""
    root = env.get("PLUGIN_ROOT")
    if not root:
        return 0  # not Codex: Claude Code takes the rule from the open-flights tool and the agents from the plugin
    log = PluginLog(PLUGIN, plugin_version(env), log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), PLUGIN))
    try:
        payload = json.loads(sys.stdin.buffer.read())
    except (ValueError, OSError):
        payload = None  # nothing here needs it: only the session id for a log row is lost
    if not isinstance(payload, dict):
        payload = {}
    session = payload.get("session_id")
    parts = []
    try:
        home = codex_home(env)
    except NotInstalled as error:
        home = None
        parts.append(f"{NOT_INSTALLED}{error}")
        log.record("error", "roles-not-installed", parts[-1], "__init__.py#main", session, {"plugin": root})
    if home is not None:
        try:
            outcome = sync(root, home)
            if outcome.failed:
                log.record("error", "roles-not-installed", "; ".join(outcome.failed), "__init__.py#main", session, {"home": home})
            line = outcome.line()
            if line:
                parts.append(line)
        except NotInstalled as error:
            parts.append(f"{NOT_INSTALLED}{error}")
            log.record("error", "roles-not-installed", parts[-1], "__init__.py#main", session, {"home": home, "plugin": root})
        except Exception as error:  # a bug still answers the session, never a silent start
            traceback.print_exc(file=sys.stderr)
            parts.append(f"{NOT_INSTALLED}internal error: {type(error).__name__}: {error}")
            log.record("error", "roles-not-installed", parts[-1], "__init__.py#main", session, {"traceback": traceback.format_exc()})
    law = []  # the persona, then the rules: first in the context, the same in every chat
    try:
        law.append(persona(root))
    except Unreadable as error:
        parts.append(f"{PERSONA_NOT_GIVEN}{error}")
        log.record("error", "persona-not-given", parts[-1], "__init__.py#main", session, {"plugin": root})
    try:
        rules, unread = context(root, home)
        if unread:
            log.record("error", "agents-md-unread", f"{unread}; every rule given", "__init__.py#main", session, {"home": home})
        if rules:
            law.append(rules)
    except Unreadable as error:
        parts.append(f"{RULES_NOT_GIVEN}{error}")
        log.record("error", "rules-not-given", parts[-1], "__init__.py#main", session, {"plugin": root})
    except Exception as error:  # a bug still answers the session, never a silent start
        traceback.print_exc(file=sys.stderr)
        parts.append(f"{RULES_NOT_GIVEN}internal error: {type(error).__name__}: {error}")
        log.record("error", "rules-not-given", parts[-1], "__init__.py#main", session, {"traceback": traceback.format_exc()})
    parts.append(root_line(root))
    print(response(str(payload.get("hook_event_name") or "SessionStart"), "\n\n".join(law + parts)))
    return 0
