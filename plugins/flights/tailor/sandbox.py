"""The bubblewrap call every replay runs in. The whole file system is read-only; the private copy stands at the project's real
path, so a brief's absolute paths hold and the real repository is out of reach; /tmp is the run's own. Masked: the places in
HIDDEN, /run/user, the container sockets, and this config folder's transcripts with tailor's jobs, results and lanes. The
login goes in without its refresh token, the user's settings files and `.claude.json` whole, as the run needs them; a key
in any other file, or in a variable DROPPED does not match, stays readable.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import sys
import time

from . import cache
from .lane import LaneError
from .plugins import config_folder

NAMED = 50 * 2 ** 20  # a folder a brief names that is heavier is scratch of other work, not what the job reads
SHARED = "/tmp/tailor"  # the run's own folder as the sandbox sees it: its path names no arm
# What claude writes below its config folder: a run gets each one empty, and never sees what stands there.
WRITTEN = ("projects", "sessions", "session-env", "shell-snapshots", "file-history", "paste-cache", "tasks", "todos", "teams", "plans", "jobs",
           "debug", "statsig", "telemetry", "backups", "cache", "daemon", "uploads", "downloads", "state")
NOT_COPIED = re.compile(r"^history\.jsonl$|\.(?:log|backup.*|lock)$")
HIDDEN = (".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".netrc", ".git-credentials", ".npmrc", ".pypirc", ".config/gh", ".config/git/credentials",
          ".config/gcloud", ".local/share/keyrings")
SOCKETS = ("/run/docker.sock", "/run/podman", "/run/containerd")
# The variables of the chat a replay is started from, what gives access, and what points git elsewhere.
DROPPED = re.compile(r"^(?:CLAUDECODE|CLAUDE_PID|CLAUDE_EFFORT|AI_AGENT|CLAUDE_CODE_(?:SESSION|CHILD|MESSAGING|SSE)_\w+|CLAUDE_CODE_(?:ENTRYPOINT|EXECPATH)"
                     r"|GIT_\w+|G(?:IT)?H(?:UB)?_\w*TOKEN|GITLAB_TOKEN|NPM_TOKEN|SSH_\w+|DBUS_\w+|XDG_RUNTIME_DIR|DOCKER_\w+|TMUX\w*)$")


def program() -> str:
    found = shutil.which("bwrap")
    if not found:
        raise LaneError("replay needs bubblewrap (`bwrap`), and it is not on PATH" if sys.platform == "linux" else
                        "replay runs on Linux alone: it needs bubblewrap, and this system has none")
    return found


def environment() -> dict[str, str]:
    kept = {key: value for key, value in os.environ.items() if not DROPPED.match(key)}
    return {**kept, "CLAUDE_CONFIG_DIR": config_folder(), "TMPDIR": "/tmp", "XDG_CACHE_HOME": f"{SHARED}/cache", "XDG_STATE_HOME": f"{SHARED}/state",
            "PLUGIN_LOG_DIR": f"{SHARED}/logs", "GIT_ALLOW_PROTOCOL": "file", "GIT_TERMINAL_PROMPT": "0", "GH_CONFIG_DIR": f"{SHARED}/gh",
            "DO_NOT_TRACK": "1", "DISABLE_AUTOUPDATER": "1",
            # `claude -p` ends its background agents after a while of its own; 0 lets it wait for them.
            "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0"}


def login(config: str, made: str) -> None:
    """The login without its refresh token: a refresh in here would put the user's own out of use."""
    try:
        with open(os.path.join(config, ".credentials.json"), encoding="utf-8") as handle:
            held = json.load(handle)
    except FileNotFoundError:  # a key in the environment, or a gateway's
        return
    except ValueError as error:
        raise LaneError(f"{config}/.credentials.json is not JSON: {error}") from None
    said = held.get("claudeAiOauth")
    if isinstance(said, dict):
        said.pop("refreshToken", None)
        if isinstance(said.get("expiresAt"), (int, float)) and said["expiresAt"] / 1000 < time.time() + 60:
            raise LaneError("claude's access token has expired, and a replay never renews it: open claude once, then replay again")
    with open(os.open(os.path.join(made, ".credentials.json"), os.O_WRONLY | os.O_CREAT, 0o600), "w", encoding="utf-8") as handle:
        json.dump({"claudeAiOauth": said} if said else {}, handle)


def config(run: str) -> list[str]:
    """Makes the run's own config folder and returns what mounts it: the user's settings, agents, rules and plugins, readable;
    empty folders where claude writes."""
    real, made = config_folder(), os.path.join(run, "config")
    os.makedirs(made, mode=0o700)
    if not os.path.isdir(real):
        raise LaneError(f"claude's config folder {real} does not exist")
    mounts, hidden = ["--bind", made, real], []
    for name in sorted(set(os.listdir(real)) | set(WRITTEN)):
        if name.endswith(".lock"):  # held for a moment by a claude at work, and gone before bwrap looks for it
            continue
        place, own = os.path.join(real, name), os.path.join(made, name)
        target = os.path.realpath(place)
        if name in WRITTEN:
            os.makedirs(own, mode=0o700)
            if os.path.isdir(target) and target != place:  # a link to the folder another account shares
                hidden += ["--tmpfs", target]
        elif os.path.islink(place) and not target.startswith(real + os.sep):
            os.symlink(target, own)
        elif os.path.isdir(target):
            os.makedirs(own)
            mounts += ["--ro-bind-try", target, place]
        elif os.path.isfile(target) and not NOT_COPIED.search(name) and name != ".credentials.json":
            with contextlib.suppress(FileNotFoundError):  # gone since the folder was listed
                shutil.copyfile(target, own)
    beside = os.path.join(os.path.dirname(real), ".claude.json")  # where it stands while CLAUDE_CONFIG_DIR is not set
    if not os.path.isfile(os.path.join(made, ".claude.json")) and os.path.isfile(beside):
        shutil.copyfile(beside, os.path.join(made, ".claude.json"))
    login(real, made)
    return hidden + mounts


def named_in_tmp(brief: str, root: str) -> list[str]:
    """The paths under /tmp a brief names that still exist, a folder before what is in it."""
    named = {os.path.normpath(found.rstrip(".")) for found in re.findall(r"(?<![\w/.-])/tmp/[^\s'\"`<>()|,;:*]+", brief)}
    return sorted(place for place in named
                  if place.startswith("/tmp/") and place != root and not place.startswith(root + os.sep) and os.path.exists(place))


def listed(place: str) -> tuple[list[tuple[str, str]], int, int] | None:
    """([(kind, path)], bytes, how many cannot be read) of what stands at a path; None for a folder over NAMED, whose walk stops
    there. A folder that cannot be read itself raises OSError."""
    if os.path.islink(place) or not os.path.isdir(place):
        return [("link" if os.path.islink(place) else "file", place)], os.lstat(place).st_size, 0
    found, size, unread, left = [("folder", place)], 0, 0, [place]
    while left:
        at = left.pop()
        try:
            with os.scandir(at) as entries:
                for entry in entries:
                    try:
                        held = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:  # scratch of work that still runs
                        continue
                    except PermissionError:
                        unread += 1
                        continue
                    kind = "link" if entry.is_symlink() else "folder" if entry.is_dir() else "file" if entry.is_file() else ""
                    size += max(held.st_size, 4096)
                    if size > NAMED:
                        return None
                    if kind:  # a socket or a pipe is nothing to copy
                        found.append((kind, entry.path))
                    if kind == "folder":
                        left.append(entry.path)
        except PermissionError:
            if at == place:
                raise
            unread += 1
    return found, size, unread


def tmp_size(brief: str, root: str) -> int:
    """The bytes give_tmp will copy for a brief."""
    total = 0
    for place in named_in_tmp(brief, root):
        with contextlib.suppress(OSError):  # the run says why it cannot be copied
            held = listed(place)
            total += held[1] if held else 0
    return total


def give_tmp(brief: str, root: str, run: str) -> tuple[int, list[str]]:
    """Copies into the run's /tmp what the brief names there; (how many files and folders in it could not be read, the folders
    over NAMED, which are left empty)."""
    unread, over = 0, []
    for place in named_in_tmp(brief, root):
        own = os.path.join(run, "tmp", os.path.relpath(place, "/tmp"))
        if os.path.lexists(own):
            continue
        try:
            os.makedirs(os.path.dirname(own), exist_ok=True)
            held = listed(place)
            if held is None:
                over.append(place)
                os.makedirs(own)
                continue
            found, _, closed = held
            unread += closed
            for kind, path in found:
                target = own if path == place else os.path.join(own, os.path.relpath(path, place))
                try:
                    if kind == "folder":
                        os.makedirs(target, exist_ok=True)
                    elif kind == "link":
                        os.symlink(os.readlink(path), target)
                    else:
                        shutil.copy2(path, target)
                except FileNotFoundError:
                    pass
                except PermissionError:
                    if path == place:
                        raise
                    unread += 1
        except OSError as error:
            raise LaneError(f"what the brief names at {place} cannot be copied: {error.strerror}") from None
    return unread, over


def around(lane, run: str, mounts: list[str], is_online: bool) -> list[str]:
    """The bwrap call up to the command; `mounts` come last and win."""
    home, out = os.path.expanduser("~"), [program(), "--die-with-parent", "--new-session", "--unshare-pid", "--ro-bind", "/", "/", "--dev", "/dev",
                                          "--proc", "/proc", "--bind", os.path.join(run, "tmp"), "/tmp"]
    if not is_online:
        out.append("--unshare-net")
    lanes = os.path.dirname(lane.folder)
    state = os.path.dirname(os.path.dirname(lane.state))
    for place in dict.fromkeys(os.path.realpath(one) for one in (*(os.path.join(home, name) for name in HIDDEN), f"/run/user/{os.getuid()}", *SOCKETS,
                                                                 state, lanes)):
        if place.startswith("/tmp/") or not os.path.exists(place):  # the run's own /tmp hides it already
            continue
        out += ["--tmpfs", place] if os.path.isdir(place) else ["--ro-bind", "/dev/null", place]
    return [*out, "--bind", os.path.join(run, "tree"), lane.root, *cache.mounts(lane), *mounts, "--chdir", lane.root, "--"]
