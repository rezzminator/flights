"""What the hooks need: python and git for the map, the map cache's state, and the rule links SessionStart makes."""

import os
import platform
import shutil
import sys
from datetime import datetime, timezone

from codebase_map import cache
from codebase_map.command import Unavailable
from project_home import tracked
from project_tools import place
from rule_links import links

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


def check_rule_links(plugin_root, env):
    try:
        rules = os.path.join(links.config_dir(env), "rules")
    except links.NotInstalled as error:
        say("FAIL", "rule-links", f"{error}: the rules cannot be linked", "set CLAUDE_CONFIG_DIR or HOME")
        return
    try:
        stems = links.shipped_stems(plugin_root)
    except links.NotInstalled as error:
        say("FAIL", "rule-links", str(error), "reinstall the flights plugin")
        return
    try:
        present = sorted(os.listdir(rules))
    except FileNotFoundError:
        present = []
    except OSError as error:
        say("WARN", "rule-links", f"could not read {rules}: {error.strerror}")
        return
    linked, missing, found = [], [], False
    for stem in stems:
        name = f"{links.PREFIX}{stem}.md"
        path, want = os.path.join(rules, name), links.target(plugin_root, stem)
        if os.path.islink(path):
            target = os.readlink(path)
            if target == want:
                linked.append(name)
            else:
                say("WARN", "rule-links", f"{path} points at {target}, not this plugin's {want}",
                    "start a new chat: its SessionStart re-points it")
                found = True
        elif os.path.lexists(path):
            say("WARN", "rule-links", f"{path} is not a symlink, so its rule is not installed", f"move {path} aside")
            found = True
        else:
            missing.append(name)
    if missing:
        say("WARN", "rule-links", f"{', '.join(missing)} not linked in {rules}", "start a new chat: its SessionStart links them")
        found = True
    for name in present:
        stem = name[len(links.PREFIX):-3]
        path = os.path.join(rules, name)
        if name.startswith(links.PREFIX) and name.endswith(".md") and stem not in stems and os.path.islink(path):
            say("WARN", "rule-links", f"{path} links a rule this plugin no longer ships",
                "start a new chat: its SessionStart removes it")
            found = True
    if not found:
        say("ok", "rule-links", f"{', '.join(linked)} linked into {rules}")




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
