"""Every hook but the replay's own, taken out of what a run reads: the user's and the project's settings, and the installed
plugins. Settings keep everything else and plugins stay installed, so instructions, rules and agent definitions load as they do in
real work. The plugin of the standard agent keeps its modules, which register the tools its agents call.
"""

from __future__ import annotations

import json
import os

from . import plugins, prepare

SETTINGS = ("settings.json", "settings.local.json")
HOOKS = ("hooks", "disableAllHooks")  # the second would end the replay's own hook too


def without(path: str, keys: tuple) -> dict | None:
    """A JSON file's content without these keys, None when it holds none of them."""
    held = plugins.record(path)
    return {key: value for key, value in held.items() if key not in keys} if set(keys) & set(held) else None


def write(path: str, held: dict) -> None:
    """A file of its own at this path, never through a link that stands there."""
    if os.path.lexists(path):
        os.unlink(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(held, handle)


def unhooked(root: str, keep: str) -> dict[str, dict]:
    """{file of an installed plugin: what a run reads in its place}; `keep` is the plugin whose modules stay."""
    out = {}
    for key, folder in plugins.folders(root).items():
        hooks = os.path.join(folder, "hooks", "hooks.json")
        if os.path.isfile(hooks):
            modules = plugins.record(hooks).get("modules") if key.partition("@")[0] == keep else None
            out[hooks] = {"hooks": {}, **({"modules": modules} if modules else {})}
        manifest = os.path.join(folder, ".claude-plugin", "plugin.json")
        held = without(manifest, ("hooks",))
        if held is not None:
            out[manifest] = held
    return out


def mounts(lane, job: dict, run: str) -> list[str]:
    """Takes the hooks out of the run's config folder and its copy of the project; returns the mounts that do it to the plugins.
    In the copy git sees none of it."""
    own = os.path.join(run, "config")
    for name in SETTINGS:
        held = without(os.path.join(own, name), HOOKS)
        if held is not None:
            write(os.path.join(own, name), held)
    standard = lane.settings["standard"]
    keep, tree, out = standard.partition(":")[0] if ":" in standard else "", os.path.join(run, "tree"), []
    inside = {os.path.join(".claude", name): without(os.path.join(tree, ".claude", name), HOOKS) for name in SETTINGS}
    for number, (file, held) in enumerate(sorted(unhooked(lane.root, keep).items())):
        real = os.path.realpath(file)
        if real.startswith(lane.root + os.sep):  # the project's own plugin: the sandbox shows the copy there
            inside[os.path.relpath(real, lane.root)] = held
        elif not real.startswith("/tmp/"):  # the run's own /tmp hides it already
            shown = os.path.join(run, "quiet", str(number))
            write(shown, held)
            out += ["--ro-bind", shown, real]
    for path, held in inside.items():
        if held is None or not os.path.isfile(os.path.join(tree, path)):
            continue
        if path in job["targets"]:
            raise prepare.Refused(f"the job changes {path}, whose hooks a replay takes out")
        write(os.path.join(tree, path), held)
        prepare.unseen(tree, job, path)
    return out
