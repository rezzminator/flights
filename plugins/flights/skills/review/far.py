"""The code a text points at from far off: the definitions and uses of the names it mentions, the places it cites."""
import collections
import os
import re
from concurrent.futures import ThreadPoolExecutor

from definitions import SPOT, block, defines
from gitread import GEN, KIND, SOURCE, TEST, git
from textfile import disk

WORD = re.compile(r"[A-Za-z_]\w{3,}")
USES = 25  # a name used more often than this says nothing by its uses


def grep(worktree, names, defs):
    """Lines that open a definition of one of the names, or lines that name one, up to sixty a file (definition lines uncapped)."""
    either = "|".join(names)
    args = ["grep", "-n", "-I", *([] if defs else ["-m", "60"])]
    try:
        if not defs:
            return git(worktree, *args, "-P", rf"\b(?:{either})\b")
        modifiers = r"(?:(?:export|default|pub|async|static|public|private|protected|abstract|final|declare)\s+)*"
        keyword = git(worktree, *args, "-P", rf"^\s*{modifiers}{KIND}\b.*\b(?:{either})\b")
        # A method carries no keyword in these languages: its name, its parameters and the opening brace.
        method = rf"^\s*(?:[\w<>\[\],.&*]+\s+)*(?:{either})\s*(?:<[^>]*>)?\(.*\{{\s*$"
        kinds = ("java", "cs", "ts", "tsx", "js", "jsx", "mjs", "kt", "c", "cc", "cpp", "h", "hpp", "dart", "php")
        return keyword + git(worktree, *args, "-P", method, "--", *(f"*.{kind}" for kind in kinds))
    except ValueError as error:
        if "fatal" not in str(error):
            raise
        # A git built without Perl patterns.
        return git(worktree, *args, "-w", "-F", *(word for name in names for word in ("-e", name)))


class Far:
    """Definitions and uses of the names a text mentions, looked up in one pass over the tree."""

    def __init__(self, worktree, skip=lambda path: False):
        self.worktree = worktree
        self.skip = skip
        self.defs = collections.defaultdict(list)
        self.uses = collections.defaultdict(list)
        self.count = collections.Counter()

    def names(self, says, near):
        """The names a text leans on, the most written first, without those `near` already defines."""
        counted = collections.Counter(re.findall(r"\b([A-Za-z_]\w{3,})\s*\(", says))
        for quoted in re.findall(r"`([^`]{3,160})`", says):
            counted.update(list(dict.fromkeys(re.findall(r"\b[A-Za-z_]\w{3,}\b", quoted))))
        counted.update(re.findall(r"\b(?:[a-z]+(?:[A-Z]\w+)|[A-Z]\w*[a-z]\w*[A-Z]\w+|\w+_\w+)\b", says))
        here = {name for line in near.split("\n")
                for name in re.findall(rf"\b{KIND}\s+(?:\([^)]*\)\s*)?[*&]?(\w+)", line[:300])}
        return [name for name, _ in counted.most_common(40) if name not in here][:18]

    def find(self, names):
        """All names in few passes over the tree: git's Perl patterns take a hundred names at once, its other kinds try
        each name on every line."""
        names = sorted(names)
        parts = [names[i:i + 100] for i in range(0, len(names), 100)]
        jobs = [(part, defs) for part in parts for defs in (True, False)]
        with ThreadPoolExecutor(8) as pool:
            done = list(pool.map(lambda job: (*job, grep(self.worktree, *job)), jobs))
        for part, defs, out in done:
            self._take(set(part), defs, out)

    def _take(self, wanted, defs, out):
        for row in out.split("\n"):
            path, _, rest = row.partition(":")
            number, _, line = rest.partition(":")
            line = line[:400]
            hit = wanted.intersection(WORD.findall(line))
            if not hit or not number.isdigit() or not SOURCE.search(path) or self.skip(path):
                continue
            for name in hit:
                if defs:
                    if defines(line, name):
                        self.defs[name].append((path, int(number)))
                    continue
                self.count[name] += 1
                if self.count[name] <= USES:
                    self.uses[name].append(f"{path}:{number}: {line.strip()[:140]}")

    def spots(self, says, own, tracked):
        """The places in other files a text points at by file and line, each with the lines around it."""
        out = []
        seen = set()
        for name, number in SPOT.findall(says):
            number = int(number)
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
            return (path != own, os.path.dirname(path) != os.path.dirname(own), bool(TEST.search(path)),
                    GEN.search(path) is not None, spot)

        for name in names:
            for path, number in sorted(set(self.defs.get(name, ())), key=rank)[:2]:
                if (path, number) in seen:
                    continue
                lines = disk(self.worktree, path)
                if number > len(lines):
                    continue
                first, last = block(lines, number - 1)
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
        ordered = sorted(uses, key=lambda use: TEST.search(use.split(":")[0]) is not None)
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
