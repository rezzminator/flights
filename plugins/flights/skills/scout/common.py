"""What every step of a scouting reads: the tree's files, the file a name means, the readers' rows, numbered lines."""
import glob
import os
import re

from gitread import git
from textfile import read

HISTORY = re.compile(r"(^|/)(CHANGELOG|HISTORY|CHANGES|NEWS)[^/]*$|(^|/)(releases|CHANGELOG)/", re.I)
BINARY = re.compile(r"\.(png|jpe?g|gif|ico|webp|pdf|zip|gz|tar|woff2?|ttf|eot|mp[34]|mov|wasm|so|dylib|exe|bin|po|mo|svg|jsonl|csv|parquet)$", re.I)
USABLE = r"^\W*((KEEP|OPEN) |NOTHING\W*$)"  # an answer holding none of these has no entry in it
OPENS = re.compile(r"^\W*OPEN `?([^\s`·](?:[^`·]*[^\s`·])?)`?\s*(?:·\s*(.*))?$")


def tree(root):
    """The files worth reading: tracked or new, on disk, no binaries, no histories."""
    listed = git(root, "ls-files", "--cached", "--others", "--exclude-standard", ok=(0,)).split("\n")
    return [path for path in dict.fromkeys(listed) if path and not BINARY.search(path) and not HISTORY.search(path)
            and os.path.isfile(os.path.join(root, path))]


def found(name, files):
    """The files a path or its tail names, at most three."""
    name = name.strip("`'\",;()").rstrip(".:").removeprefix("./")
    hit = [path for path in files if path == name] or [path for path in files if path.endswith("/" + name)]
    return hit if len(hit) <= 3 else []


def rows(out, pattern, only):
    """(reader, match) for each line of the answers named `only…` that the pattern takes."""
    for answer in sorted(glob.glob(f"{out}/answers/{only}*.txt")):
        for line in read(answer).split("\n"):
            match = pattern.match(line)
            if match:
                yield os.path.basename(answer)[:-4], match


def numbered(lines, first, last):
    return "\n".join(f"{n:>6} | {lines[n - 1][:400]}" for n in range(first, last + 1))
