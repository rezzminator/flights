"""A lane: a job a project's agents repeat, its settings in `lane.json`, and where what belongs to it stands.

Tracked, in the lane folder: `lane.json`, `check`, `arms/{arm}/`. Recorded or replayed, outside every repository, in the
state folder: `jobs/`, `runs/`. FLIGHTS_LANES_DIR, when set, holds the lane folders instead of the project; XDG_STATE_HOME moves
the state folder, as it does every state file of the plugin.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import re

from codebase_map.cache import write_file
from install_ping.state import Failure, state_path
from language_kit import find

from . import plugins

NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
REWINDS = ("edit", "commit")
CHECK_SECONDS, RUN_SECONDS = 120, 1800


class LaneError(ValueError):
    """What keeps a lane from being used; its text is printed as it stands."""


class Lane:
    def __init__(self, root: str, name: str, folder: str, state: str, settings: dict):
        self.root, self.name, self.folder, self.state, self.settings = root, name, folder, state, settings

    @property
    def check(self) -> str:
        return os.path.join(self.folder, "check")

    def arm(self, arm: str) -> str:
        """An arm's folder; `standard` has none."""
        return os.path.join(self.folder, "arms", arm)

    def parts(self, arm: str) -> dict[str, str]:
        """What a result of this arm rests on, each part with its SHA-256: when one changes, the result no longer stands."""
        definition = agent_file(self.root, self.settings["standard"])
        return {"lane.json": _sha(json.dumps({key: value for key, value in self.settings.items() if key != "verdict"}, sort_keys=True).encode()),
                "check": _sha(_bytes(self.check)), "arm": "" if arm == "standard" else folder_sha(self.arm(arm)),
                "standard agent": _sha(_bytes(definition)) if definition else ""}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _bytes(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as error:
        raise LaneError(f"{path} cannot be read: {error.strerror}") from None


def files_in(folder: str) -> list[str]:
    """Every file and link below a folder, relative to it, but for Python's caches; none for a folder that is not there."""
    return sorted(os.path.relpath(os.path.join(at, name), folder) for at, folders, names in os.walk(folder)
                  for name in names + [one for one in folders if os.path.islink(os.path.join(at, one))]
                  if "__pycache__" not in os.path.relpath(at, folder).split(os.sep))


def folder_sha(folder: str) -> str:
    """One SHA-256 over a folder's files: their paths, whether they are executable, and their bytes."""
    lines = []
    for name in files_in(folder):
        path = os.path.join(folder, name)
        held = os.readlink(path).encode() if os.path.islink(path) else _bytes(path)
        lines.append(f"{name}\0{os.path.islink(path)}\0{os.access(path, os.X_OK)}\0{_sha(held)}")
    return _sha("\n".join(lines).encode())


def main_root(root: str) -> str:
    """The project's main checkout, whichever of its folders is named."""
    if not os.path.isdir(root):
        raise LaneError(f"{root} is not a folder")
    return os.path.realpath(find.main_checkout(find.top(root)))


def lanes_folder(root: str) -> str:
    return os.environ.get("FLIGHTS_LANES_DIR") or find.project_folder(main_root(root), "lanes")


def state_folder(root: str, name: str) -> str:
    """`{the plugin's state folder}/tailor/{project}/{lane}`; a project goes by its whole path, as in Claude Code's own folders."""
    try:
        return os.path.join(state_path(os.environ), "tailor", re.sub(r"[^A-Za-z0-9]", "-", main_root(root)), name)
    except Failure as error:
        raise LaneError(f"no state folder: {error}") from None


def agent_file(root: str, agent: str) -> str | None:
    """The file defining an agent type today: a plugin agent's (`plugin:agent`) in the folder the plugin is read from, any other the
    project's own, then the user's; None for a built-in, and for a plugin agent no one file is found for."""
    plugin, colon, name = agent.partition(":")
    if colon:
        found = set()
        for places in plugins.agent_places(main_root(root), plugin):
            held = {}
            for place in places:
                if os.path.isfile(place):
                    held.setdefault(frontmatter(place, "name") or os.path.basename(place)[:-3], place)
                else:
                    held.update(agents_in(place, nested=True))
            found.add(held.get(name))
        return found.pop() if len(found) == 1 else None
    for folder in (os.path.join(main_root(root), ".claude", "agents"), os.path.join(plugins.config_folder(), "agents")):
        found = agents_in(folder).get(agent)
        if found:
            return found
    return None


def frontmatter(path: str, key: str) -> str:
    """A scalar of a definition's frontmatter, "" when it is not there."""
    head = re.match(r"---\n(.*?)\n---", _bytes(path).decode("utf-8", "replace"), re.S)
    found = head and re.search(rf"(?m)^{key}:[ \t]*(.*)$", head[1])
    return found[1].strip().strip("'\"") if found else ""


@functools.lru_cache(maxsize=None)
def agents_in(folder: str, nested: bool = False) -> dict[str, str]:
    """{agent type: file} of a folder of definitions; a name in the frontmatter goes before the file's. `nested`, as in a plugin:
    a subfolder's name leads its agents' (`folder:agent`)."""
    out = {}
    for name in files_in(folder):
        if name.endswith(".md"):
            path = os.path.join(folder, name)
            own = frontmatter(path, "name") or os.path.basename(name)[:-3]
            out.setdefault(":".join([*name.split(os.sep)[:-1], own]) if nested else own, path)
    return out


def _checked(settings, name: str, file: str) -> dict:
    def wrong(why: str):
        raise LaneError(f"{file}: {why}")

    if not isinstance(settings, dict):
        wrong("it is not a JSON object")
    if settings.get("lane") != name:
        wrong(f'"lane" is {json.dumps(settings.get("lane"))}, its folder is {name}')
    if not isinstance(settings.get("standard"), str) or not settings["standard"]:
        wrong('"standard" names no agent type')
    if settings.get("rewind") not in REWINDS:
        wrong(f'"rewind" is {json.dumps(settings.get("rewind"))}, not one of {", ".join(REWINDS)}')
    select = settings.get("select")
    if not isinstance(select, dict) or not isinstance(select.get("agent"), str) or not select["agent"]:
        wrong('"select" names no "agent"')
    unknown = sorted(set(select) - {"agent", "since", "match", "skip", "most_files", "most_held"})
    if unknown:
        wrong(f'"select" has the unknown key {", ".join(unknown)}')
    if "since" in select and not re.fullmatch(r"\d{4}-\d\d-\d\d", str(select["since"])):
        wrong('"since" is not a date like 2026-01-31')
    for key in ("match", "skip"):
        try:
            re.compile(select.get(key) or "")
        except (re.error, TypeError) as error:
            wrong(f'"{key}" is no regular expression: {error}')
    for key, holder, least in (("most_files", select, 1), ("most_held", select, 3), ("check_seconds", settings, 1), ("run_seconds", settings, 1)):
        value = holder.get(key, least)
        if isinstance(value, bool) or not isinstance(value, int) or value < least:
            wrong(f'"{key}" is not a whole number {"above 0" if least == 1 else f"of at least {least}"}')
    return {"check_seconds": CHECK_SECONDS, "run_seconds": RUN_SECONDS, "verdict": None, **settings}


def load(root: str, name: str) -> Lane:
    if not NAME.fullmatch(name):
        raise LaneError(f"{name!r} is no lane name: small letters, digits, - and _")
    main = main_root(root)
    folder = os.path.join(lanes_folder(main), name)
    file = os.path.join(folder, "lane.json")
    try:
        settings = json.loads(_bytes(file))
    except LaneError:
        raise
    except ValueError as error:
        raise LaneError(f"{file} is not JSON: {error}") from None
    return Lane(main, name, folder, state_folder(main, name), _checked(settings, name, file))


def lanes(root: str) -> list[Lane]:
    """Every lane of the project, by name; a folder without a lane.json is none."""
    folder = lanes_folder(root)
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    return [load(root, name) for name in names if os.path.isfile(os.path.join(folder, name, "lane.json"))]


def save_verdict(lane: Lane, verdict: dict | None) -> None:
    """Writes `verdict` into lane.json; every other key stays as its writer left it."""
    file = os.path.join(lane.folder, "lane.json")
    settings = {**json.loads(_bytes(file)), "verdict": verdict}
    write_file(file, json.dumps(settings, indent=1, ensure_ascii=False) + "\n")
    lane.settings["verdict"] = verdict
