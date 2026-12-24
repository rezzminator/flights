"""What a change leaves outside itself: removed names still standing, unchanged places that use what it works with."""
import collections
import functools
import os
import re

import inventory
import language_kit
from far import USES, Far
from gitread import paths
from textfile import PLACE, Paths, disk


def leftovers(worktree, base):
    """Rows of names the change removed that still stand in the tree, each with the lines around the first places."""
    out = []
    read = functools.cache(disk)
    named = Paths(paths(worktree))
    for row in inventory.rows(worktree, base):
        for path, number in [found.groups() for found in named.finditer(PLACE, row)][:6]:
            lines = read(worktree, path)
            number = int(number)
            span = range(max(1, number - 8), min(len(lines), number + 8) + 1)
            row += f"\n== {path}\n" + "\n".join(f"{at:>6} | {lines[at - 1][:200]}" for at in span)
        out.append(row)
    return out


def outside(worktree, change, texts, cap):
    """Places in files the change left alone that use a name the change works with: the names it writes most and the
    tree least come first."""
    written = collections.Counter()
    touched = {path for path, _ in change.names}
    folders = {os.path.dirname(path) for path in touched}
    for text in texts:
        for line in text.split("\n"):
            if re.match(r"^\s*\d+\+\| ", line):
                written.update(list(dict.fromkeys(re.findall(r"\b(?:[a-z]+(?:[A-Z]\w+)|[A-Z]\w*[a-z]\w*[A-Z]\w+|\w+_\w+)\b", line))))
    names = [name for name, _ in written.most_common(400) if len(name) > 7]
    languages = language_kit.of(worktree)
    skipped = functools.cache(lambda path: path in touched or languages.is_test(path) or languages.is_generated(path))
    far = Far(worktree, skipped)
    far.find(names, uses_only=True)
    ranked = []
    for name in names:
        uses = [(path, int(number)) for path, number, _ in (use.split(":", 2) for use in far.uses.get(name, []))]
        if name[0].islower():  # in Go such a name ends at its package
            uses = [(path, at) for path, at in uses if not path.endswith(".go") or os.path.dirname(path) in folders]
        if uses and far.count[name] <= USES:
            ranked.append((-written[name] / (len(uses) + 2), name, uses))
    return _shown(worktree, ranked, cap)


def _shown(worktree, ranked, cap):
    out = []
    used = 0
    seen = set()
    for _, name, uses in sorted(ranked):
        for path, number in uses:
            if any(other == path and abs(number - at) < 6 for other, at in seen):
                continue
            lines = disk(worktree, path)
            seen.add((path, number))
            span = range(max(1, number - 7), min(len(lines), number + 7) + 1)
            text = f"== {path} (uses {name})\n" + "\n".join(f"{at:>6} | {lines[at - 1][:180]}" for at in span)
            if used + len(text) > cap:
                return "\n\n".join(out)
            used += len(text)
            out.append(text)
    return "\n\n".join(out)
