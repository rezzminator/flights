"""The code a text points at from far off: the definitions and uses of the names it mentions, the places it cites."""
import collections
import os
import re
from concurrent.futures import ThreadPoolExecutor

import language_kit
from definitions import SPOT, cut
from gitread import grep as git_grep
from textfile import Paths, disk

WORD = re.compile(r"[A-Za-z_]\w{3,}")
USES = 25  # a name used more often than this says nothing by its uses


def grep(worktree, names, files_only):
    """Lines that name one of the names, up to sixty a file; or only the files that do."""
    args = ["-I", *(["-l"] if files_only else ["-n", "-m", "60"])]
    try:
        return git_grep(worktree, *args, "-P", rf"\b(?:{'|'.join(names)})\b")
    except ValueError as error:
        if "fatal" not in str(error):
            raise
        # A git built without Perl patterns.
        return git_grep(worktree, *args, "-w", "-F", *(word for name in names for word in ("-e", name)))


class Far:
    """Definitions and uses of the names a text mentions, looked up in one pass over the tree."""

    def __init__(self, worktree, skip=lambda path: False):
        self.worktree = worktree
        self.languages = language_kit.of(worktree)
        self.skip = skip
        self.defs = collections.defaultdict(list)
        self.found = {}  # {(file, line): the definition there}
        self.uses = collections.defaultdict(list)
        self.count = collections.Counter()

    def names(self, says, path="", near=""):
        """The names a text leans on, the most written first, without those `near`, a part of the file, already defines."""
        counted = collections.Counter(re.findall(r"\b([A-Za-z_]\w{3,})\s*\(", says))
        for quoted in re.findall(r"`([^`]{3,160})`", says):
            counted.update(list(dict.fromkeys(re.findall(r"\b[A-Za-z_]\w{3,}\b", quoted))))
        counted.update(re.findall(r"\b(?:[a-z]+(?:[A-Z]\w+)|[A-Z]\w*[a-z]\w*[A-Z]\w+|\w+_\w+)\b", says))
        here = self.languages.defined_in(path, near) if near else ()
        return [name for name, _ in counted.most_common(40) if name not in here][:18]

    def find(self, names, uses_only=False):
        """Where the names are used, by grep, and where they are defined, by reading the files that name them."""
        names = sorted(names)
        parts = [names[i:i + 100] for i in range(0, len(names), 100)]
        jobs = [(part, files_only) for files_only in (False, True)[:1 if uses_only else 2] for part in parts]
        with ThreadPoolExecutor(8) as pool:
            done = list(pool.map(lambda job: grep(self.worktree, *job), jobs))
        for part, out in zip(parts, done):
            self._take_uses(set(part), out)
        files = {path for out in done[len(parts):] for path in out.split("\n") if path}
        self._take_definitions(set(names), sorted(path for path in files if self._is_read(path)))

    def _is_read(self, path):
        return self.languages.is_code(path) and not self.skip(path)

    def _take_definitions(self, wanted, files):
        """A variable inside a function counts only for a name nothing else defines."""
        local = collections.defaultdict(list)
        for path in files:
            for one in self.languages.definitions(path, disk(self.worktree, path), wanted):
                into = local if one.local and one.kind == "value" else self.defs
                self.found[path, one.line + 1] = one
                into[one.name.rstrip("?!=")].append((path, one.line + 1))
        for name, spots in local.items():
            if name not in self.defs:
                self.defs[name] = spots

    def _take_uses(self, wanted, out):
        for row in out.split("\n"):
            path, _, rest = row.partition(":")
            number, _, line = rest.partition(":")
            line = line[:400]
            hit = wanted.intersection(WORD.findall(line))
            if not hit or not number.isdigit() or not self._is_read(path):
                continue
            for name in hit:
                self.count[name] += 1
                if self.count[name] <= USES:
                    self.uses[name].append(f"{path}:{number}: {line.strip()[:140]}")

    def span(self, spot, most=70):
        """First and last line, from 0, to show of the definition found at that spot."""
        return cut(self.found[spot], most)

    def spots(self, says, own, tracked):
        """The places in other files a text points at by file and line, each with the lines around it."""
        out = []
        seen = set()
        for found in Paths(tracked).finditer(SPOT, says):
            name, number = found[1], int(found[2])
            hit = [path for path in tracked if path == name or path.endswith("/" + name)]
            if (len(hit) != 1 or hit[0] == own or len(seen) > 11
                    or any(path == hit[0] and abs(at - number) < 30 for path, at in seen)):
                continue
            lines = disk(self.worktree, hit[0])
            seen.add((hit[0], number))
            first, last = max(1, number - 35), min(len(lines), number + 35)
            out.append(f"== {hit[0]}:{first}-{last}\n" + _clipped(lines, first, last))
        return "\n".join(out)

    def text(self, names, own, cap, wide=False):
        """Each name's definitions, then its uses: one line each, or, `wide`, with the lines around them."""
        out = []
        used = 0
        seen = set()

        def rank(spot):
            path = spot[0]
            return (path != own, os.path.dirname(path) != os.path.dirname(own), self.languages.is_test(path),
                    self.languages.is_generated(path), spot)

        for name in names:
            for path, number in sorted(set(self.defs.get(name, ())), key=rank)[:2]:
                if (path, number) in seen:
                    continue
                lines = disk(self.worktree, path)
                if number > len(lines):
                    continue
                first, last = self.span((path, number))
                last = min(last, len(lines) - 1)  # the file may have changed since it was parsed
                body = "\n".join(f"{at + 1:>6} | {lines[at]}" for at in range(first, last + 1))
                text = f"== {path}:{first + 1}-{last + 1}\n" + body
                if used + len(text) > cap:
                    continue
                seen.add((path, number))
                used += len(text)
                out.append(text)
            uses = self.uses.get(name, [])
            if wide and 0 < self.count[name] <= USES:
                used = self._wide_uses(name, uses, cap, used, seen, out)
            elif 0 < self.count[name] <= USES:
                text = f"== every line that names {name}\n" + "\n".join(uses)
                if used + len(text) <= cap:
                    used += len(text)
                    out.append(text)
        return "\n".join(out)

    def _wide_uses(self, name, uses, cap, used, seen, out):
        """Who calls it decides a claim about wiring: each use with the lines around it, production code first."""
        ordered = sorted(uses, key=lambda use: self.languages.is_test(use.split(":")[0]))
        for use in ordered[:8]:
            path, number = use.split(":")[:2]
            number = int(number)
            lines = disk(self.worktree, path)
            first, last = max(1, number - 9), min(len(lines), number + 9)
            if any(other == path and abs(at - number) < 9 for other, at in seen):
                continue
            text = f"== {path}:{first}-{last} (names {name})\n" + _clipped(lines, first, last)
            if used + len(text) <= cap:
                seen.add((path, number))
                used += len(text)
                out.append(text)
        return used


def _clipped(lines, first, last):
    return "\n".join(f"{number:>6} | {lines[number - 1][:200]}" for number in range(first, last + 1))
