"""The guard's copy in a project: which one stands there, and the current one written."""
import fcntl
import os
import re

import project_home

SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard.py")
MARK = re.compile(rb"#![^\n]*\n# flights guard ([0-9]{1,6})\n")


def number(text):
    """The guard's number; None for a file that is no guard."""
    found = MARK.match(text)
    return int(found[1]) if found else None


def shipped():
    with open(SHIPPED, "rb") as handle:
        return handle.read()


def standing(root):
    """(the path of a checkout's guard, its text or None)."""
    path = os.path.join(project_home.tracked(root), "run")
    try:
        with open(path, "rb") as handle:
            return path, handle.read()
    except FileNotFoundError:
        return path, None


def behind(root):
    """What is wrong with the guard that stands in the checkout; None when it is the shipped one."""
    path, text = standing(root)
    ours = shipped()
    if text is None:
        return f"no guard stands at {path}"
    if text != ours:
        found, new = number(text), number(ours)
        return (f"{path} is no flights guard" if found is None else f"{path} is guard {found}, this plugin brings {new}" if found != new
                else f"{path} was edited by hand")
    return None if os.access(path, os.X_OK) else f"{path} cannot be executed"


def place(root):
    """(what was done, whether the current guard stands there)."""
    folder = project_home.tracked(root)
    os.makedirs(folder, exist_ok=True)
    held = os.open(folder, os.O_RDONLY)  # one placing at a time: an older plugin must not write over a newer guard
    try:
        fcntl.flock(held, fcntl.LOCK_EX)
        return _place(root)
    finally:
        os.close(held)


def _place(root):
    from codebase_map.cache import write_file

    path, text = standing(root)
    ours, was = shipped(), None if text is None else number(text)
    if text is not None and was is None:
        return f"NOT PLACED: {path} is no flights guard: move it away first", False
    if was and was > number(ours):
        return f"NOT PLACED: {path} is guard {was}, newer than this plugin's {number(ours)}: update the plugin", False
    if behind(root) is None:
        return f"guard {number(ours)} stands at {path}", True
    os.makedirs(os.path.dirname(path), exist_ok=True)
    project_home.keep_out(os.path.dirname(path))
    write_file(path, ours.decode("utf-8"))
    os.chmod(path, 0o755)
    return (f"guard {number(ours)} written to {path}" if text is None else f"guard {was} at {path} updated to {number(ours)}"), True
