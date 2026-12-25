"""The project's past sub-agent runs: which account folders hold transcripts, which of them are this project's."""
from __future__ import annotations

import glob
import json
import os
import re
import time

from flight_log.transcript import parse_ms
from project_home import main_checkout, top

# Claude Code names a project's transcript folder after its path, every other character a dash, and cuts a long one here.
FOLDER_CHARS = 200
# The longest `outside` looks before it gives up its count.
LOOK_S = 5


def accounts(env: dict[str, str]) -> list[str]:
    """Every account's transcript folder, each real folder once: `$CLAUDE_CONFIG_DIR`, `~/.claude*` and `~/.cc/*`."""
    home = env.get("HOME") or ""
    configs = [env.get("CLAUDE_CONFIG_DIR") or ""]
    if home:
        base = glob.escape(home)
        configs += sorted(glob.glob(os.path.join(base, ".claude*"))) + sorted(glob.glob(os.path.join(base, ".cc", "*")))
    found = [os.path.realpath(os.path.join(config, "projects")) for config in configs if config]
    return list(dict.fromkeys(folder for folder in found if os.path.isdir(folder)))


def checkouts(root: str) -> tuple[list[str], list[str]]:
    """(the folders a run of this project works in: the main checkout, then each linked worktree outside it; what could
    not be read of them)."""
    main = os.path.realpath(main_checkout(top(root)))
    dirs, gaps, git = [main], [], os.path.join(main, ".git")
    try:
        if os.path.isfile(git):  # a submodule's checkout: its registry lies where `.git` points
            with open(git, encoding="utf-8") as handle:
                git = os.path.join(main, handle.read().replace("gitdir:", "", 1).strip())
        names = sorted(os.listdir(os.path.join(git, "worktrees")))
    except (FileNotFoundError, NotADirectoryError):
        return dirs, gaps
    for name in names:
        try:
            with open(os.path.join(git, "worktrees", name, "gitdir"), encoding="utf-8") as handle:
                worktree = os.path.dirname(os.path.realpath(handle.read().strip()))
        except OSError as error:
            gaps.append(f"worktree {name}: its gitdir cannot be read ({error.strerror})")
            continue
        if not inside(worktree, [main]):
            dirs.append(worktree)
    return dirs, gaps


def inside(path: str, dirs: list[str]) -> bool:
    return any(path == folder or path.startswith(folder + os.sep) for folder in dirs)


def folders(projects: list[str], dirs: list[str], gaps: list[str]) -> tuple[list[str], list[str]]:
    """(the transcript folders whose name may be this project's, every other one) of the account folders."""
    names = [re.sub(r"[^A-Za-z0-9]", "-", folder)[:FOLDER_CHARS] for folder in dirs]
    ours, others = [], []
    for folder in projects:
        try:
            listed = sorted(os.listdir(folder))
        except OSError as error:
            gaps.append(unlisted(error))
            continue
        for project in listed:
            path = os.path.join(folder, project)
            if not os.path.isdir(path):
                continue
            mine = any(project == name or project.startswith(name + "-") or len(name) == FOLDER_CHARS and project.startswith(name)
                       for name in names)
            (ours if mine else others).append(path)
    return ours, others


def unlisted(error: OSError) -> str:
    return f"{error.filename}: cannot be listed ({error.strerror})"


def transcripts(looked: list[str], cutoff: float, gaps: list[str], deadline: float | None = None) -> list[tuple[str, str]] | None:
    """[(transcript, meta file)] of each sub-agent in the transcript folders `looked` that was written since cutoff; a run held
    by two account folders, or copied into a forked chat's, comes once, its longest copy. `gaps` gains what could not be looked
    in. None when `deadline`, a monotonic time, passed first."""
    found: dict[str, tuple[int, str, str]] = {}

    def unseen(error: OSError) -> None:
        gaps.append(unlisted(error))

    for project in looked:
        for at, _, files in os.walk(project, onerror=unseen):
            if deadline is not None and time.monotonic() >= deadline:
                return None
            if "subagents" not in at.split(os.sep):
                continue
            for name in sorted(files):
                if not name.endswith(".meta.json"):
                    continue
                stem = name[: -len(".meta.json")]
                path = os.path.join(at, stem + ".jsonl")
                try:
                    stat = os.stat(path)
                    size, written = stat.st_size, stat.st_mtime
                except OSError:
                    size = -1  # no transcript here: counted as unreadable unless another copy holds one
                    try:
                        written = os.stat(os.path.join(at, name)).st_mtime
                    except OSError:
                        written = cutoff
                if written >= cutoff and (stem not in found or size > found[stem][0]):
                    found[stem] = (size, path, os.path.join(at, name))
    return [(path, meta) for _, path, meta in (found[key] for key in sorted(found))]


def began(path: str) -> tuple[str, int | None]:
    """(the working folder, the first stamp in ms) a transcript opens with, read no further than the line naming the folder;
    ("", stamp) when no line names one."""
    first = None
    with open(path, "rb") as handle:
        for raw in handle:
            try:
                line = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(line, dict):
                continue
            first = parse_ms(line.get("timestamp")) if first is None else first
            if isinstance(line.get("cwd"), str) and line["cwd"]:
                return line["cwd"], first
    return "", first


def outside(others: list[str], dirs: list[str], cutoff: float, seen: set[str], gaps: list[str]) -> int | None:
    """How many sub-agent runs since cutoff worked in `dirs` from a chat whose transcript folder is in `others`, those in
    `seen` (agent file stems) aside; `gaps` gains what could not be read. None, `gaps` untouched, when the look takes over LOOK_S.

    shortcut: a chat started outside the project keeps its agents under its own folder's name, so `survey` counts those
    runs and does not study them; take them into the study when they are wanted."""
    deadline, missed, count = time.monotonic() + LOOK_S, [], 0
    runs = transcripts(others, cutoff, missed, deadline)
    if runs is None:
        return None
    for path, _ in runs:
        if time.monotonic() >= deadline:
            return None
        if os.path.basename(path)[: -len(".jsonl")] in seen:
            continue
        try:
            cwd, first = began(path)
        except OSError as error:
            missed.append(f"{path}: cannot be read ({error.strerror})")
            continue
        if not cwd:
            missed.append(f"{path}: no line of it names a working folder")
        elif inside(os.path.realpath(cwd), dirs) and first is not None and first >= cutoff * 1000:
            count += 1
    gaps += missed
    return count
