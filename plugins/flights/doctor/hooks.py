"""What the hooks need: python and git for the map, the map cache's state, and the rule the
`open-flights` tool carries, with any rule link an earlier version left."""

import os
import platform
import shutil
import sys
from datetime import datetime, timezone

from codebase_map import cache
from codebase_map.command import Unavailable
from link_cleanup import links
from open_flights import description
from project_home import tracked
from project_tools import place

from . import check_folder, say, stamp

PYTHON_MIN = (3, 9)


def check_tools(env):
    """python3 runs every hook; git is the map builder's one prerequisite."""
    if sys.version_info[:2] >= PYTHON_MIN:
        say("ok", "python", f"python3 {platform.python_version()}, 3.9 or later as the hooks need")
    else:
        say("FAIL", "python", f"python3 {platform.python_version()} is older than the 3.9 the hooks need",
            "install python3 3.9 or later")
    # The PATH the hook's subprocess searches: os.defpath when PATH is unset.
    git = shutil.which("git", path=os.pathsep.join(os.get_exec_path(env)))
    if git:
        say("ok", "git", f"{git}, the map builder's one prerequisite")
    else:
        say("FAIL", "git", "git is not on PATH: every loop is told its codebase map is unavailable",
            "install git or put it on PATH")


def check_map_cache(env):
    try:
        directory = cache.cache_dir(env)
    except Unavailable as error:
        say("FAIL", "map-cache", f"{error}: no map can be cached", "set HOME or XDG_CACHE_HOME")
        return
    state = check_folder("map-cache", directory, "no map built yet",
                         "no map can be cached, so every loop is told its map is still building")
    if state is False:
        return
    # A failed build is the errors check's map-build-failed row; its .error file is not counted twice here.
    maps, newest = 0, None
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name.startswith(".") or not entry.name.endswith(".json") or not entry.is_file(follow_symlinks=False):
                    continue
                written = datetime.fromtimestamp(entry.stat(follow_symlinks=False).st_mtime, timezone.utc)
                maps += 1
                newest = written if newest is None or written > newest else newest
    except OSError as error:
        say("WARN", "map-cache", f"could not read {directory}: {error.strerror}")
        return
    if state is None:
        say("ok", "map-cache", f"{directory}: {maps} maps cached, the newest written {stamp(newest)}" if maps
            else f"{directory}: no map cached yet")


def check_rule(plugin_root):
    """The persona and the build-and-land rule are readable and the `open-flights` description they make is not cut."""
    text, fault, persona_fault = description.compose(plugin_root)
    if persona_fault:
        say("FAIL", "persona", f"{persona_fault}: the chat has no persona", "reinstall the flights plugin")
    if fault:
        say("FAIL", "rule", f"{fault}: the chat has no build-and-land rule", "reinstall the flights plugin")
        return
    size = description.length(text)
    if size >= description.LIMIT:
        say("FAIL", "rule", f"the open-flights description is {size} characters, {size - description.LIMIT + 1} too many:"
            " Claude Code cuts it", f"shorten {os.path.join(plugin_root, description.RULE)}")
    else:
        say("ok", "rule", f"{description.RULE} readable, the open-flights description {size} of at most"
            f" {description.LIMIT - 1} characters")


def check_rule_links(env):
    try:
        rules = links.rules_dir(env)
        names = links.leftover(rules)
    except links.NotRemoved as error:
        say("WARN", "rule-links", f"{error}: leftover rule links were not looked for",
            "set CLAUDE_CONFIG_DIR or HOME, and make the rules folder readable")
        return
    for name in names:
        path = os.path.join(rules, name)
        say("WARN", "rule-links", f"{path} is a rule link an earlier version left",
            f"start a new chat: its SessionStart removes it, or rm {path}")
    if not names:
        say("ok", "rule-links", f"no flights-*.md link in {rules}")


def check_project_guard(folder):
    """Silent in a project with neither a guard nor tools."""
    home = tracked(folder)
    if not any(os.path.lexists(os.path.join(home, name)) for name in ("run", "tools")):
        return
    try:
        why = place.behind(folder)
    except OSError as error:
        why = f"{os.path.join(home, 'run')} could not be read: {error.strerror}"
    if why:
        say("WARN", "project-guard", why, f"python3 -I -B {os.path.dirname(place.SHIPPED)} place {folder}")
    else:
        say("ok", "project-guard", f"{os.path.join(home, 'run')} is the guard this plugin brings")
