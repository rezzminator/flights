"""What a proven kit reads in all the files of its language: the sample holds 16, a fault may stand in any other. It changes
no verdict."""
import collections
import os

from . import find
from .sample import HEAD

MOST_FILES = 300  # the largest
LONG, SHORT = 300, 50  # lines: a longer definition is listed; so is a longer file with no type or function
SHOWN = 10  # rows of each sort


def cut(text):
    return text.strip()[:140]


def told(languages, root, kit):
    """The lines of the block, at most 40; read with `kit` under the time a project's kit has for each file."""
    try:
        tracked = find.tracked(root)
    except ValueError as error:
        return [f"ALL FILES: not read, {error}."]
    sizes = {}
    for path in tracked:
        place = os.path.join(root, path)
        if (find.ending(path) in kit.endings and not find.VENDORED.search(path) and not languages.is_generated(path)
                and os.path.isfile(place) and not os.path.islink(place)):
            sizes[path] = os.path.getsize(place)
    # The largest of them, read smallest first: a file that stops the reading leaves the rest read.
    chosen = sorted(sizes, key=lambda path: (-sizes[path], path))[:MOST_FILES][::-1]
    long, empty, places, unread, stopped = [], [], collections.defaultdict(list), [], []
    files = count = 0
    for at, path in enumerate(chosen):
        try:
            with open(os.path.join(root, path), encoding="utf-8", errors="replace") as handle:
                lines = handle.read().split("\n")
        except OSError as error:
            unread.append(f"  NOT READ {path}: {type(error).__name__}")
            continue
        if lines[-1] == "":
            lines.pop()
        is_generated = languages.is_generated(path, "\n".join(lines)[:HEAD])
        found = [] if is_generated else [one for one in languages.definitions(path, lines) if one.kind != "value"]
        if kit not in languages.kits:  # it failed or was too slow: what answered in its place says nothing of it
            stopped = [f"  CUT SHORT after {at} of {len(chosen)} files: {path}: {languages.left_out[-1][1]}"]
            break
        if is_generated:
            continue
        files, count = files + 1, count + len(found)
        for one in found:
            places[one.name].append((path, one.line + 1))
            if one.last - one.first + 1 > LONG:
                long.append((one.first - one.last, path, one.first + 1, one.last + 1, one.kind, one.name, cut(lines[one.line])))
        if not found and len(lines) > SHORT:
            empty.append((-len(lines), path))
    out = [f"ALL FILES: {files} files, {count} types and functions"]
    out += [f"  LONGER THAN {LONG} LINES {path}:{first}-{last} {kind} {name}: {text}"
            for _, path, first, last, kind, name, text in sorted(long)[:SHOWN]]
    often = sorted((-len(at), name, min(at)) for name, at in places.items() if len(at) > 1)[:SHOWN]
    out += [f"  NAMED MOST OFTEN {name} ×{-times} ({path}:{line})" for times, name, (path, line) in often]
    out += [f"  NOTHING FOUND IN {path} ({-length} lines)" for length, path in sorted(empty)[:SHOWN]]
    if len(empty) > SHOWN:
        out.append(f"  NOTHING FOUND IN … {len(empty) - SHOWN} more")
    return out + unread[:3] + stopped
