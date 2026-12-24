"""Where kits stand and which file belongs to which language."""
import functools
import json
import os
import re
import subprocess

from .kit import CHECKED_NAME, KitError, load

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDERS = (os.path.join(".professor", "flights", "kit"), os.path.join(".flights", "kit"))
MOST_KITS = 40  # files looked at in one folder
VENDORED = re.compile(r"(^|/)(node_modules|vendor|third_party|bower_components|\.yarn|dist)/")


class Late(ValueError):
    """git was slower than its bound: a loaded host, no fault."""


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
        raise ValueError(f"git {args[0]} failed (exit {done.returncode}): {said[:200]}")
    return done.stdout if raw else done.stdout.decode("utf-8", "replace")


def tracked(root, timeout=60, env=None):
    return [path for path in git(root, "ls-files", "-z", timeout=timeout, env=env).split("\0") if path]


def top(path):
    """The checkout holding a path: the nearest folder above it with a `.git`; the path's own folder outside one."""
    start = at = os.path.realpath(path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path)))
    while not os.path.lexists(os.path.join(at, ".git")):
        if os.path.dirname(at) == at:
            return start
        at = os.path.dirname(at)
    return at


def main_checkout(root):
    """The repository's main checkout when root is a linked worktree, else root: read from git's own two files, `.git` and
    `commondir`, so that no answer waits for a git process."""
    try:
        with open(os.path.join(root, ".git"), encoding="utf-8") as handle:
            place = os.path.join(root, re.match(r"gitdir: (.*)", handle.read(5000))[1].strip())
        with open(os.path.join(place, "commondir"), encoding="utf-8") as handle:
            common = os.path.realpath(os.path.join(place, handle.read(5000).strip()))
    except (OSError, TypeError, ValueError):  # `.git` is a folder, or a submodule's file: no linked worktree
        return root
    return os.path.dirname(common) if os.path.basename(common) == ".git" else root


def project_folder(root, name):
    """Where flights keeps its `name` folder for this repository: in its main checkout, so that every worktree finds it."""
    main = main_checkout(root)
    return os.path.join(main, *((".professor", "flights") if os.path.isdir(os.path.join(main, ".professor")) else (".flights",)), name)


def new_folder(root):
    """Where a kit written for this repository goes."""
    return project_folder(root, "kit")


def new_file(root, language):
    slug = language.lower().replace("#", "sharp").replace("+", "p")
    return os.path.join(new_folder(root), re.sub(r"[^a-z0-9]+", "-", slug).strip("-") + ".json")


def folders(root):
    return [os.path.join(place, folder) for place in dict.fromkeys((root, main_checkout(root))) for folder in FOLDERS]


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
