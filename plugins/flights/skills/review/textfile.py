"""Files as text, for every kit: a whole file, a tree file's lines, the paths a text names."""
import os
import re

# `path:line` in free text, as a path nobody knows is read; a path with a blank is read through Paths.
PLACE = re.compile(r"(?<![\w/.-])((?:[\w.@-]+/)*[\w.@-]+\.\w+):(\d+)")
UNREAD = re.compile(r"[^\w./-]")  # a character of a path that some pattern stops at


class Found:
    """A match of the readable text, its groups cut from the text as written."""

    def __init__(self, found, text):
        self.found, self.text = found, text

    def __getitem__(self, group):
        first, last = self.found.span(group)
        return None if first < 0 else self.text[first:last]

    def group(self, group=0):
        return self[group]

    def groups(self):
        return tuple(self[n] for n in range(1, self.found.re.groups + 1))

    def start(self, group=0):
        return self.found.start(group)

    def end(self, group=0):
        return self.found.end(group)


class Paths:
    """`path:line`, `path:a-b` and a bare path read out of text. A blank makes free text ambiguous, so the known files
    decide: where a text names one of them, or its tail from a folder on, the longest wins, and a caller's pattern sees it
    as one word. A path nobody knows is read as that pattern alone reads it."""

    def __init__(self, known):
        tails = set()
        for path in known:
            if UNREAD.search(path):
                parts = path.split("/")
                tails.update(tail for tail in ("/".join(parts[at:]) for at in range(len(parts))) if UNREAD.search(tail))
        self.tails = sorted(tails, key=lambda tail: (-len(tail), tail))

    def _readable(self, text):
        """The text, character for character, with every character of a known path that a pattern stops at made `_`."""
        for tail in self.tails:
            if tail in text:
                text = re.sub(rf"(?<![\w.-]){re.escape(tail)}(?!\w|\.\w)", UNREAD.sub("_", tail), text)
        return text

    def finditer(self, pattern, text):
        return [Found(found, text) for found in pattern.finditer(self._readable(text))]

    def search(self, pattern, text):
        return next(iter(self.finditer(pattern, text)), None)

    def sub(self, pattern, put, text):
        """`pattern.sub`: `put` is a text taken as written, or a function of a Found."""
        out, last = [], 0
        for found in self.finditer(pattern, text):
            out += [text[last:found.start()], put(found) if callable(put) else put]
            last = found.end()
        return "".join(out) + text[last:]


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def disk(root, path, most=3_000_000):
    """The lines of a tree file's first `most` characters as they stand now; none for a file that cannot be opened."""
    try:
        with open(os.path.join(root, path), encoding="utf-8", errors="replace") as handle:
            lines = handle.read(most).split("\n")
    except OSError:
        return []
    if lines[-1] == "":  # what follows the last newline is no line
        lines.pop()
    return lines
