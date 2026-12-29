"""opencode_setup: flights installed for OpenCode, which has no marketplace and never updates a plugin it cached.

`python3 -I -B {any copy of the plugin}/opencode_setup install|update|uninstall`, non-interactive and safe to repeat:
- install: this machine's checkout of the released flights (`main`) at {data home}/flights/opencode/source cloned or
  brought to its newest release, then that release's agents, commands, persona, rule and plugin file placed for OpenCode.
- update: the same, run in the background by the plugin file at an OpenCode start: at most one look at the remote an
  hour, silent, its failures logged, placing only a release it brought whole; it does nothing where flights is not
  installed.
- uninstall: everything install wrote removed, the checkout last.
- sync: the placing alone, from the copy it is run in; install and update run it from the checkout they just updated.

A file of engine-sync's or the user's is never written over or removed (codex_setup.roles). Exit 0 done, 1 something
failed and is named on stderr, 2 wrong use.

- __main__.py: puts the package's parent on sys.path, which `python3 -I` leaves out, and calls main.
- checkout.py: the managed checkout: where it stands, its clone and its update.
- files.py: what stands in OpenCode's config folder and beside the checkout: agents, commands, rules, the plugin file.
- plugin.js: the plugin file's text, its ${...} filled in by files.py.
"""

from __future__ import annotations

import fcntl
import os
import subprocess
import sys

from codebase_map.command import Unavailable
from codebase_map.plugin_log import PluginLog, log_dir, plugin_version
from codex_setup.roles import NotInstalled
from codex_setup.rules import Unreadable

from . import checkout, files

USAGE = "usage: opencode_setup install|update|uninstall"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = (NotInstalled, Unreadable, Unavailable, OSError)


def main(argv: list[str]) -> int:
    env = dict(os.environ)
    if len(argv) != 1 or argv[0] not in ("install", "update", "uninstall", "sync"):
        print(USAGE, file=sys.stderr)
        return 2
    log = PluginLog("flights", lambda: plugin_version({}), log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), "flights"))
    try:
        if argv[0] == "sync":
            return sync(env, log)
        return locked(argv[0], env, log)
    except FAILURES as error:
        event = "opencode-not-removed" if argv[0] == "uninstall" else "opencode-not-installed"
        return failed(log, event, f"Flights {argv[0]} for OpenCode failed: {error}")


def failed(log: PluginLog, event: str, line: str) -> int:
    print(line, file=sys.stderr)
    log.record("warning" if event == "opencode-not-updated" else "error", event, line, "opencode_setup/__init__.py#main")
    return 1


def locked(verb: str, env: dict[str, str], log: PluginLog) -> int:
    """The verb with no other install, update or uninstall beside it; an update gives way to the one running."""
    home = checkout.home(env)
    if verb != "install" and not os.path.isdir(home):
        if verb == "uninstall":
            return uninstall(env, log)
        return 0  # an update after the uninstall
    os.makedirs(home, exist_ok=True)
    held = os.open(home, os.O_RDONLY)
    try:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | (fcntl.LOCK_NB if verb == "update" else 0))
        except BlockingIOError:
            return 0
        return uninstall(env, log) if verb == "uninstall" else refresh(verb, env, log)
    finally:
        os.close(held)


def refresh(verb: str, env: dict[str, str], log: PluginLog) -> int:
    """The checkout brought to the newest release, then its own sync; a release that could not be fetched leaves the
    installed one in place, said and exit 1."""
    source = checkout.source(env)
    code = 0
    if verb == "update" and not (os.path.isdir(source) and checkout.due(source)):
        return 0
    try:
        checkout.bring(source, env)
    except Unavailable as error:
        code = failed(log, "opencode-not-updated", f"Flights not updated for OpenCode: {error}")
        # A background update places only what it brought whole; an install repairs from the checkout that stands.
        if verb == "update" or not os.path.isdir(source):
            return code
    setup = os.path.join(checkout.plugin(source), "opencode_setup")
    if not os.path.isdir(setup):
        return failed(log, "opencode-not-installed", f"Flights not installed for OpenCode: the release in {source} has no OpenCode support")
    # A process of its own: the release just fetched may place its files by other code than the one running here.
    return subprocess.run([sys.executable, "-I", "-B", setup, "sync"], env=env, check=False).returncode or code


def sync(env: dict[str, str], log: PluginLog) -> int:
    outcomes = files.sync(ROOT, env)
    version = plugin_version({})
    changed = [os.path.join(o.agents, name) for o in outcomes for name in o.written + o.removed]
    if any(o.failed for o in outcomes):
        pass  # told() says it: a success line above a failure would read as installed
    elif changed:
        print(f"Flights {version} installed for OpenCode in {files.config_home(env)}: {len(changed)} files changed; a new"
              " OpenCode session loads them.")
    else:
        print(f"Flights {version} for OpenCode is up to date in {files.config_home(env)}.")
    return told(outcomes, "installed", log)


def told(outcomes: list, done: str, log: PluginLog) -> int:
    """The files left to their owner, then the failures; the exit code."""
    kept = [os.path.join(o.agents, name) for o in outcomes for name in o.kept]
    if kept:
        print(f"Left as they are, not written by flights: {', '.join(kept)}.")
    errors = [line for o in outcomes for line in o.failed]
    event = f"opencode-not-{done}"
    return failed(log, event, f"Flights not {done} for OpenCode: {'; '.join(errors)}") if errors else 0


def uninstall(env: dict[str, str], log: PluginLog) -> int:
    outcomes = files.remove(env)
    code = told(outcomes, "removed", log)
    if code:
        return code  # the checkout stays, so the command can be run again
    checkout.remove(env)
    print(f"Flights removed from OpenCode: {sum(len(o.removed) for o in outcomes)} files of {files.config_home(env)} and"
          f" {checkout.home(env)}.")
    return 0
