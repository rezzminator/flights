"""Files as text, for every kit: a whole file, a tree file's lines, a line's indent."""
import os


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


def indent(line):
    return len(line) - len(line.lstrip())
