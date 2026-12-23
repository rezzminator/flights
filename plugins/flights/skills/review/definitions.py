"""Definitions in any language an indent can cut: where one starts and ends, whether a line opens one."""
import re

from gitread import KIND
from textfile import disk, indent

SPOT = re.compile(r"([\w@-][\w.@-]*\.\w{1,5})`?(?::| (?:around |at |near )?lines? )~?(\d+)")  # `file.py:12` in a claim
WORDS = re.compile(r"[A-Za-z_]\w{2,}")


def block(lines, start, most=70):
    """First and last line of the definition that opens on line `start`, its comment included."""
    depth = indent(lines[start])
    first = start
    while (first > 0 and start - first < 15 and lines[first - 1].strip() and indent(lines[first - 1]) == depth
           and re.match(r"\s*(//|#|\*|/\*|@|--)", lines[first - 1])):
        first -= 1

    def inside(line):
        # A blank or deeper line, or the closing bracket of a signature that goes on.
        return (not line.strip() or indent(line) > depth
                or re.match(r"\s*[)\]]", line) and line.rstrip().endswith(("{", "(", ":")))

    end = start + 1
    while end < len(lines) and end - start < most and inside(lines[end]):
        end += 1
    if end < len(lines) and re.match(r"\s*[)\]}`]", lines[end]):
        return first, end
    end -= 1
    while end > start and not lines[end].strip():
        end -= 1
    return first, end


def defines(line, name):
    """Does this line open the definition of name: a keyword before it, a method with its body, or a first assignment?"""
    at = line.find(name)
    before = line[:at]
    after = line[at + len(name):]
    if before.rstrip()[-1:] in ("", "*", "&", ")") or before[-1:] == " ":
        if re.search(rf"(^|\s){KIND}\s+(\([^)]*\)\s*)?[*&]?$", before):
            return True
    if after.rstrip()[-1:] in ("{", ":") and after.lstrip()[:1] in ("(", "<") and ";" not in after:
        modifiers = r"\s*((public|private|protected|static|async|override|final|get|set)\s+)*([\w<>\[\],*&]+\s+)?"
        statement = r"\b(return|await|if|for|while|else|new|with|elif)\s+$"
        return re.fullmatch(modifiers, before) is not None and re.search(statement, before) is None
    return not before and re.match(r"\s*(:[^=]+)?=[^=]", after) is not None


def twins(worktree, path, shown, cap):
    """Unchanged definitions in a changed file of what its new lines call or define: the override, the variant and the
    twin that a reader of the change alone never sees."""
    new = "\n".join(re.findall(r"(?m)^\s*\d+\+\| (.*)$", shown))
    have = {int(number) for number in re.findall(r"(?m)^\s*(\d+)[+ ]\| ", shown)}
    names = set(re.findall(r"\b([A-Za-z_]\w{2,})\s*\(", new))
    lines = disk(worktree, path)
    out = []
    used = 0
    for index, line in enumerate(lines):
        if index + 1 in have and index + 2 in have:
            continue
        name = next((word for word in WORDS.findall(line[:300]) if word in names and defines(line, word)), None)
        if not name:
            continue
        first, last = block(lines, index, 40)
        text = "\n".join(f"{number + 1:>6} | {lines[number]}" for number in range(first, last + 1))
        if used + len(text) > cap:
            break
        used += len(text)
        out.append(text)
    if not out:
        return ""
    return "\n      … unchanged, the same names defined elsewhere in this file\n" + "\n".join(out) + "\n"
