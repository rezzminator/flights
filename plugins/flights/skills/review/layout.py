"""Code laid out for a reader: numbered lines of a diff with `+` and `-`, or of a file around the places named."""
import collections
import os
import re

import language_kit
from definitions import SPOT
from gitread import git, is_untracked, paths
from textfile import Paths, disk

FAR, NEAR = 45, 12  # unchanged lines kept on each side of a change: in production code, in a test


def diff_rows(worktree, base, path, new, whole):
    """The diff of one file as (mark, line on disk or 0, text); a mark of `@` opens a hunk."""
    if new:
        diff = git(worktree, "diff", "--no-color", "--no-index", "/dev/null", path)
    else:
        width = ["-W"] if whole else [f"-U{NEAR}"]
        diff = git(worktree, "diff", "--no-color", *width, base, "--", f":(literal){path}")
    rows = []
    number = 0
    for line in diff.split("\n"):
        hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", line)
        if hunk:
            number = int(hunk[1])
            rows.append(("@", 0, ""))
            continue
        if not rows:
            continue
        if line.startswith("+"):
            rows.append(("+", number, line[1:]))
            number += 1
        elif line.startswith("-"):
            rows.append(("-", 0, line[1:]))
        elif line.startswith(" "):
            rows.append((" ", number, line[1:]))
            number += 1
    return rows


def lay_out(rows, keep):
    """The rows `keep(index, mark, number, text)` accepts, each skipped run counted."""
    out = []
    gap = 0
    for index, (mark, number, text) in enumerate(rows):
        if not keep(index, mark, number, text):
            gap += mark != "@"
            continue
        if gap:
            out.append(f"      … {gap} unchanged lines")
            gap = 0
        out.append("" if mark == "@" else f"{number if number else '':>6}{mark}| {text}")
    return "\n".join(out)


def changed_text(worktree, base, path, new, whole):
    """The changed parts of a file with their surroundings and the heads of definitions; "" for no change."""
    rows = diff_rows(worktree, base, path, new, whole)
    hot = [index for index, row in enumerate(rows) if row[0] in "+-"]
    if not hot:
        return ""
    near = [False] * len(rows)
    nearest = 0
    for index in range(len(rows)):
        while nearest + 1 < len(hot) and abs(hot[nearest + 1] - index) <= abs(hot[nearest] - index):
            nearest += 1
        near[index] = abs(hot[nearest] - index) <= FAR

    defined = language_kit.of(worktree).definitions(path, disk(worktree, path)) if not all(near) else ()
    heads = {one.line + 1 for one in defined if one.kind != "value" and not one.local}

    def keep(index, mark, number, _text):
        return near[index] or mark == " " and number in heads

    return lay_out(rows, keep)


def around_claims(worktree, base, path, lines, cap):
    """The changed file as its claims need it: every changed part, or, past cap, the lines near a claim; then the
    claimed lines no change touches."""
    on_disk = disk(worktree, path)
    new = on_disk and is_untracked(worktree, path)
    text = changed_text(worktree, base, path, new, True)
    if len(text) > cap:
        for reach in (90, 50, 25, 12):
            def keep(_index, _mark, number, _text, reach=reach):
                return number and any(abs(number - line) <= reach for line in lines)

            text = lay_out(diff_rows(worktree, base, path, new, True), keep)
            if len(text) <= cap:
                break
    have = {int(number) for number in re.findall(r"(?m)^\s*(\d+)[+ ]\| ", text)}
    more = []
    for claimed in sorted({line for line in lines if line not in have and line <= len(on_disk)}):
        first, last = max(1, claimed - 30), min(len(on_disk), claimed + 30)
        more += [number for number in range(first, last + 1) if number not in have]
        have |= set(range(first, last + 1))
    if more:
        shown = "\n".join(f"{number:>6} | {on_disk[number - 1]}" for number in sorted(more))
        text += "\n\n# The same file, unchanged lines a claim points at\n\n" + shown
    bare = "the file is on disk, with no changed lines to show (a mode-only or binary change has none)"
    return text[:cap + 30_000] or (bare if os.path.exists(os.path.join(worktree, path)) else "the file is gone")


def places_around(worktree, base, places, cap):
    """The lines around each (file, line), as wide as cap allows; nothing when not even a narrow view fits."""
    wanted = collections.defaultdict(set)
    kept = {}
    for path, number in places:
        wanted[path].add(number)
    for path in wanted:
        on_disk = disk(worktree, path)
        new = bool(on_disk) and is_untracked(worktree, path)
        kept[path] = on_disk, diff_rows(worktree, base, path, new, True)
    for reach in (45, 30, 18, 10):
        out = [_around_file(path, *kept[path], lines, reach) for path, lines in sorted(wanted.items())]
        if sum(map(len, out)) <= cap:
            return "\n".join(out)
    return ""


def _around_file(path, on_disk, rows, lines, reach):
    def near(number):
        return any(abs(number - line) <= reach for line in lines)

    known = {number for _, number, _ in rows if number}
    # A deleted line stands where the next kept one does.
    stands = [number for _, number, _ in rows]
    if stands and not stands[-1]:
        stands[-1] = len(on_disk) + 1
    for index in range(len(stands) - 2, -1, -1):
        stands[index] = stands[index] or stands[index + 1]
    diffed = lay_out(rows, lambda index, _mark, _number, _text: near(stands[index]))
    more = [number for number in range(1, len(on_disk) + 1) if number not in known and near(number)]
    plain = "\n".join(f"{number:>6} | {on_disk[number - 1]}" for number in more)
    return f"=== {path}\n" + "\n".join(part for part in (diffed, plain) if part.strip())


def shown_lines(laid):
    """The lines of each file that a laid-out text shows."""
    shown = {}
    path = None
    for line in laid.split("\n"):
        head = re.match(r"^=== (.+?)(?: \(new file\))?(?: \(continued\))?$", line)
        numbered = re.match(r"^\s*(\d+)[+ ]?\| ", line)
        if head:
            path = head[1]
        elif numbered and path:
            shown.setdefault(path, set()).add(int(numbered[1]))
    return shown


def cited_places(worktree, says):
    """The places a claim names, as (file, line), where its name fits one file of the tree."""
    places = []
    if not re.search(r":\d", says):
        return places
    known = paths(worktree)
    for found in Paths(known).finditer(SPOT, says):
        name, number = found[1], found[2]
        hit = [path for path in known if path == name or path.endswith("/" + name)]  # no pathspec: `[id]` is a glob to git
        if len(hit) == 1 and int(number) <= len(disk(worktree, hit[0])):
            places.append((hit[0], int(number)))
    return places
