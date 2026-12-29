"""Where kits stand and which file belongs to which language."""
import functools
import json
import os
import re
import subprocess

import project_home
from project_home import main_checkout, top  # noqa: F401  asked here by every reader of kits

from .kit import CHECKED_NAME, KitError, load

HERE = os.path.dirname(os.path.abspath(__file__))
MOST_KITS = 40  # files looked at in one folder
# A folder git knows nothing of has no ignore rules to read: what these hold is nobody's own code.
SKIPPED = (".git", ".hg", ".svn", "node_modules", "bower_components", ".yarn", "vendor", "third_party", "dist", ".venv",
           "venv", "__pycache__", ".cache")
MOST_WALKED = 20_000  # shortcut: a walk has no index to stand on; raise it when a real project folder is refused
VENDORED = re.compile(r"(^|/)(node_modules|vendor|third_party|bower_components|\.yarn|dist)/")


class Late(ValueError):
    """git was slower than its bound: a loaded host, no fault."""


class NoRepository(ValueError):
    """The folder is in no git repository, a `.git` that is none included."""


def git(root, *args, timeout=60, raw=False, feed=b"", env=None):
    """What git prints; ValueError with its reason when it fails or is missing, Late when it is slower than `timeout`."""
    try:
        done = subprocess.run(["git", "-C", root, *args], capture_output=True, timeout=timeout, input=feed,
                              env={**(os.environ if env is None else env), "LC_ALL": "C", "GIT_OPTIONAL_LOCKS": "0"})
    except subprocess.TimeoutExpired:
        raise Late(f"git {args[0]} took longer than {timeout:g}s") from None
    except OSError as error:
        raise ValueError(f"git could not start: {error.strerror}") from None
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip().split("\n")[-1]
        kind = NoRepository if b"not a git repository" in done.stderr else ValueError
        raise kind(f"git {args[0]} failed (exit {done.returncode}): {said[:200]}")
    return done.stdout if raw else done.stdout.decode("utf-8", "replace")


def tracked(root, timeout=60, env=None):
    return [path for path in git(root, "ls-files", "-z", timeout=timeout, env=env).split("\0") if path]


def walk(root):
    """The files of a folder in no repository, relative to it, less the SKIPPED folders; ValueError past MOST_WALKED, a
    part of a tree never passing for all of it, and where a folder cannot be read."""
    def unread(error):
        if isinstance(error, FileNotFoundError) and error.filename != root:
            return  # removed while the walk ran: no file of the folder any more
        raise ValueError(f"the folder {error.filename} cannot be read: {error.strerror}")

    found = []
    for folder, folders, names in os.walk(root, onerror=unread):
        folders[:] = sorted(name for name in folders if name not in SKIPPED)
        found += (os.path.relpath(os.path.join(folder, name), root) for name in sorted(names))
        if len(found) > MOST_WALKED:
            raise ValueError(f"{root} is no git repository and holds more than {MOST_WALKED} files: give a project folder")
    return found


def present(root):
    """The files of a checkout, tracked or new; of a folder in no repository, what stands in it."""
    try:
        listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", timeout=None)  # a slow host is no fault
        return [path for path in listed.split("\0") if path]
    except NoRepository:
        return walk(root)


def new_folder(root):
    """Where a kit written for this repository goes."""
    return os.path.join(project_home.folder(root), "kit")


def new_file(root, language):
    slug = language.lower().replace("#", "sharp").replace("+", "p")
    return os.path.join(new_folder(root), re.sub(r"[^a-z0-9]+", "-", slug).strip("-") + ".json")


def folders(root):
    """The checkout's own, whose branch may bring a kit, then the main one's."""
    return [os.path.join(place, "kit") for place in dict.fromkeys((project_home.tracked(root), project_home.folder(root)))]


def kits(root):
    """([the kits that count, the first that names an ending first], [(file, why) of each one left out])."""
    used, left_out = [], []
    ours = shipped()
    for folder in folders(root):
        try:
            names = sorted(name for name in os.listdir(folder) if name.endswith(".json"))
        except FileNotFoundError:
            continue
        except OSError as error:
            left_out.append(("folder", f"it cannot be read ({type(error).__name__})"))
            continue
        if len(names) > MOST_KITS:
            left_out.append(("files", f"a kit folder holds more than {MOST_KITS}, the rest was not read"))
        for name in names[:MOST_KITS]:
            try:
                kit = load(os.path.join(folder, name))
            except KitError as error:
                left_out.append((name if re.fullmatch(r"[\w+#-]{1,40}\.json", name, re.A) else "of an unsafe file name", str(error)))
                continue
            why = kit.unproven()
            if kit.not_code and any(ending in one.endings for one in ours for ending in kit.endings):
                why = "it says a language flights ships a kit for is no code"
            if why:
                left_out.append((kit.file, why))
            else:
                used.append(kit)
    return used + ours, list(dict.fromkeys(left_out))


@functools.lru_cache(maxsize=None)
def shipped():
    place = os.path.join(HERE, "kits")
    return [load(os.path.join(place, name), is_project=False) for name in sorted(os.listdir(place))
            if name.endswith(".json") and name != "general.json"]


@functools.lru_cache(maxsize=None)
def general():
    """The patterns a language without a kit is read with."""
    return load(os.path.join(HERE, "kits", "general.json"), is_project=False)


@functools.lru_cache(maxsize=None)
def listed():
    """({ending: language} of the languages no kit is shipped for, the endings that are no code)."""
    with open(os.path.join(HERE, "languages.json"), encoding="utf-8") as handle:
        said = json.load(handle)
    return {ending: name for name, endings in said["no_kit"].items() for ending in endings}, frozenset(said["not_code"])


def ending(path):
    """The path's last ending with its dot; "" for none, a dotfile among them."""
    return os.path.splitext(path)[1]


def language(path):
    """The language of an ending no kit names, for an ending that is known as code; else None."""
    known = listed()[0]
    return known.get(ending(path)) or known.get(ending(path).lower())


def unknown(ending_):
    """The checked name an ending that is neither code nor known as something else goes by, else None."""
    known, not_code = listed()
    name = ending_[1:]
    if not name:
        return None
    return name if ending_.lower() not in not_code and ending_.lower() not in known and CHECKED_NAME.fullmatch(name) else None
