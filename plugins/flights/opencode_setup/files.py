"""What flights places for OpenCode, by the ownership law of codex_setup.roles: the agents and the commands engine-sync
rendered (opencode/agents, opencode/command), in the folders engine-sync itself writes on a Professor host so that a
twin of its is met there and kept; the persona and the life-cycle rule beside the checkout; and the plugin file that adds them to
OpenCode's instructions and starts the background update."""

from __future__ import annotations

import json
import os
import re

from codex_setup import rules
from codex_setup.roles import HEADER, OWNER, Kind, NotInstalled, Outcome, place, shipped, write
from open_flights.description import PERSONA

from . import checkout

PLUGIN_FILE = "flights.js"
FRONT = ("---", HEADER, OWNER)
AGENT = Kind("agent", ("opencode", "agents"), ".md", FRONT)
COMMAND = Kind("command", ("opencode", "command"), ".md", FRONT)
PLUGIN = Kind("plugin", ("opencode_setup",), ".js", ("// managed-by: flights",), "flights")
# Each kind's folder in OpenCode's config folder, and the other folder OpenCode reads the same kind from.
FOLDERS = ((AGENT, "agents", "agent"), (COMMAND, "command", "commands"))


def config_home(env: dict[str, str]) -> str:
    """OpenCode's global config folder."""
    base = env.get("XDG_CONFIG_HOME") or (os.path.join(env["HOME"], ".config") if env.get("HOME") else None)
    if not base:
        raise NotInstalled("neither XDG_CONFIG_HOME nor HOME is set")
    return os.path.join(base, "opencode")


def twins(folder: str) -> frozenset[str]:
    """The names in the folder flights never writes to; an unreadable one is an error, never an empty one."""
    try:
        return frozenset(os.listdir(folder))
    except FileNotFoundError:
        return frozenset()
    except OSError as error:
        raise NotInstalled(f"could not read {folder}: {error.strerror}") from None


def sync(root: str, env: dict[str, str]) -> list[Outcome]:
    config = config_home(env)
    outcomes = [place(shipped(root, kind), os.path.join(config, folder), kind, twins(os.path.join(config, other)))
                for kind, folder, other in FOLDERS]
    text = plugin_text(root, place_rules(root, env))
    outcomes.append(place({PLUGIN_FILE: text}, os.path.join(config, "plugins"), PLUGIN))
    return outcomes


def place_rules(root: str, env: dict[str, str]) -> list[dict[str, str]]:
    """The persona, then each rule, written beside the checkout, in a folder that is flights' alone: its path, and the
    pattern under which engine-sync's own instructions file carries it."""
    folder = os.path.join(checkout.home(env), "rules")
    os.makedirs(folder, exist_ok=True)
    source = os.path.join(root, "rules")
    agents = rules.stems(os.path.join(root, "agents"))
    stems = rules.stems(source)
    path = os.path.join(folder, os.path.basename(PERSONA))
    write(path, rules.persona(root) + "\n")
    placed = [{"path": path, "carried": "(?!)"}]  # matches nothing: engine-sync carries no persona
    for stem in stems:
        path = os.path.join(folder, stem + ".md")
        write(path, rules.text(source, stem, agents) + "\n")
        placed.append({"path": path, "carried": rules.COMPILED.format(stem=re.escape(stem))})
    for name in set(os.listdir(folder)) - {os.path.basename(entry["path"]) for entry in placed}:
        if not os.path.isdir(os.path.join(folder, name)):
            os.unlink(os.path.join(folder, name))
    return placed


def plugin_text(root: str, placed: list[dict[str, str]]) -> str:
    with open(os.path.join(root, *PLUGIN.source, "plugin.js"), encoding="utf-8") as f:
        text = f.read()
    return text.replace("${RULES}", json.dumps(placed)).replace("${SETUP}", json.dumps(os.path.join(root, "opencode_setup")))


def remove(env: dict[str, str]) -> list[Outcome]:
    """Every file of flights gone from OpenCode's config folder, the plugin file first: it starts updates."""
    config = config_home(env)
    outcomes = []
    for kind, folder in ((PLUGIN, "plugins"), *((kind, folder) for kind, folder, _ in FOLDERS)):
        path = os.path.join(config, folder)
        outcomes.append(place({}, path, kind))
        try:
            os.rmdir(path)
        except OSError:
            pass  # another file stands there, or the folder never was
    return outcomes
