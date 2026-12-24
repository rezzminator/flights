"""Claude Code's own records of the user's plugins: the folder it reads each installed one from, found without running it. A record
that is not there records nothing; one that cannot be read is an error.
"""

from __future__ import annotations

import json
import os


def config_folder() -> str:
    return os.path.realpath(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"))


def record(path: str) -> dict:
    """A JSON object Claude Code or a plugin keeps; {} for a file that is not there."""
    try:
        with open(path, encoding="utf-8") as handle:
            held = json.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise ValueError(f"{path} cannot be read: {error}") from None
    if not isinstance(held, dict):
        raise ValueError(f"{path} is not a JSON object")
    return held


def _listed(location: str, plugin: str) -> str | None:
    """Where a directory marketplace's listing puts a plugin."""
    for entry in record(os.path.join(location, ".claude-plugin", "marketplace.json")).get("plugins") or []:
        if isinstance(entry, dict) and entry.get("name") == plugin and isinstance(entry.get("source"), str):
            return os.path.normpath(os.path.join(location, entry["source"]))
    return None


def folders(root: str) -> dict[str, str]:
    """{`plugin@marketplace`: folder} of the installed plugins: a directory marketplace's is read where the marketplace lists it,
    any other from its install path, the project's own install before the user's."""
    config = config_folder()
    installed = record(os.path.join(config, "plugins", "installed_plugins.json")).get("plugins") or {}
    known = record(os.path.join(config, "plugins", "known_marketplaces.json"))
    out = {}
    for key in sorted({*installed, *enabled(root)}):
        plugin, _, market = key.partition("@")
        source = known.get(market) or {}
        folder = None
        if (source.get("source") or {}).get("source") == "directory" and source.get("installLocation"):
            folder = _listed(source["installLocation"], plugin)
        if not folder:
            installs = [one for one in installed.get(key) or [] if one.get("installPath")]
            installs.sort(key=lambda one: (one.get("projectPath") != root, one.get("scope") != "user"))
            folder = installs[0]["installPath"] if installs else None
        if folder and os.path.isdir(folder):
            out[key] = folder
    return out


def enabled(root: str) -> list[str]:
    """The `plugin@marketplace` ids the user's and the project's settings turn on."""
    said = {}
    for file in (os.path.join(config_folder(), "settings.json"), os.path.join(root, ".claude", "settings.json"),
                 os.path.join(root, ".claude", "settings.local.json")):
        said.update(record(file).get("enabledPlugins") or {})
    return [key for key, on in said.items() if on is True]


def agent_places(root: str, plugin: str) -> list[list[str]]:
    """For each enabled plugin of this name, else each installed one, the folders and files its agent definitions stand in."""
    found, on = folders(root), set(enabled(root))
    named = [key for key in found if key.partition("@")[0] == plugin]
    out = []
    for key in [key for key in named if key in on] or named:
        more = record(os.path.join(found[key], ".claude-plugin", "plugin.json")).get("agents") or []
        out.append([os.path.join(found[key], "agents"), *(os.path.join(found[key], one) for one in ([more] if isinstance(more, str) else more))])
    return out
