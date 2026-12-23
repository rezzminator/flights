"""Definitions as the review shows them: the lines of one, and the unchanged twins of what a change calls or defines."""
import re

import language_kit
from textfile import disk

SPOT = re.compile(r"([\w@-][\w.@-]*\.\w{1,5})`?(?::| (?:around |at |near )?lines? )~?(\d+)")  # `file.py:12` in a claim


def cut(one, most, above=15):
    """First and last line, from 0, to show of a definition: at most `above` of the lines that stand above it with its
    comments, and `most` of its own."""
    return max(one.top, one.first - above), min(one.last, one.first + most)


def twins(worktree, path, shown, cap):
    """Unchanged definitions in a changed file of what its new lines call or define: the override, the variant and the
    twin that a reader of the change alone never sees."""
    new = "\n".join(re.findall(r"(?m)^\s*\d+\+\| (.*)$", shown))
    have = {int(number) for number in re.findall(r"(?m)^\s*(\d+)[+ ]\| ", shown)}
    names = set(re.findall(r"\b([A-Za-z_]\w{2,})\s*\(", new))
    lines = disk(worktree, path)
    out = []
    used = 0
    for one in language_kit.of(worktree).definitions(path, lines, names):
        if one.local and one.kind == "value" or one.line + 1 in have and one.line + 2 in have:
            continue
        first, last = cut(one, 40)
        text = "\n".join(f"{number + 1:>6} | {lines[number]}" for number in range(first, last + 1))
        if used + len(text) > cap:
            break
        used += len(text)
        out.append(text)
    if not out:
        return ""
    return "\n      … unchanged, the same names defined elsewhere in this file\n" + "\n".join(out) + "\n"
