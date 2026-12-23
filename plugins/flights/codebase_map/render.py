"""The map text from its folder lines: ponytail's budget and header (full_map), and flight_map, this plugin's own
selection of a linked worktree's changed folders. Apart from build.py so a hook reading the cache compiles none of the
build's patterns.
"""

from __future__ import annotations

import posixpath

BUDGET = 2000
HEADER = "Codebase map (what already exists; reuse it, read a file only when you need its details):"
FLIGHT_HEADER = ("Codebase map of the folders this worktree changed (what already exists; reuse it, read a file only when"
                 " you need its details):")


def folder_of(path: str) -> str:
    """The folder a path relative to the top sits in, as posixpath.dirname names it, '.' at the root: a folder line's key."""
    return posixpath.dirname(path) or "."


def _render(header: str, lines: list[str]) -> str:
    """buildMap's budget: the header and each line that still fits in BUDGET characters, then the count left out; ''
    when no line fits."""
    kept: list[str] = []
    used = skipped = 0
    for line in lines:
        if used + len(line) > BUDGET:
            skipped += 1
            continue
        kept.append(line)
        used += len(line) + 1
    if not kept:
        return ""
    return "\n".join([header, *kept]) + (f"\n({skipped} more folders not listed)" if skipped else "")


def full_map(lines: list[tuple[str, str]]) -> str:
    """buildMap's text from its folder lines: every folder inside the budget, '' when no file names anything."""
    return _render(HEADER, [line for _, line in lines])


def flight_map(lines: list[tuple[str, str]], paths: list[str]) -> str:
    """The lines of the folders holding the changed paths alone, each path's own folder as folder_of names it, in
    buildMap's order, under FLIGHT_HEADER and inside the same budget, the count after them only of changed folders left
    out; '' when no changed folder has a line."""
    changed = {folder_of(path) for path in paths}
    return _render(FLIGHT_HEADER, [line for folder, line in lines if folder in changed])
