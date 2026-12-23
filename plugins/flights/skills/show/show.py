#!/usr/bin/env python3
"""The show kit's one entry: the code behind names, in one call. `scout`'s `show` argument runs it, and
the scout kit marks with it what its reader has been shown.

shapes.py  what a definition looks like: the line that opens one, where it ends
"""
import functools
import json
import os
import re
import subprocess
import sys
import zlib

# Run as `python3 -I`, or imported by the scout kit: the text helpers live in the review kit.
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "review")]

from shapes import OUTLINE, argument, block, definition  # noqa: E402
from textfile import disk as _disk  # noqa: E402

disk = functools.cache(_disk)  # one call, one read of each file: what is recorded as shown is what was printed

USAGE = """show.py ROOT NAME|PATH[:A-B] … : the code behind names, in one call.

NAME     every definition of it whole (function, method, class, type, constant), its uses one line each, tests apart
PATH     a file: whole when short, else its outline (line definition); PATH:A-B those lines
--max N      characters printed, default 28000; what did not fit is named with its lines
--seen FILE  the places its reader has already been shown, [[path, first, last, checksum]]: named, not printed again while they stand as they did; the new ones are added
"""
# These differ from the review kit's patterns (more definition words, e2e folders count as tests): a name is looked up
# here, a change is read there.
CODE = re.compile(r"\.(go|py|[mc]?[jt]sx?|rs|java|kt|swift|rb|php|c|h|cc|cpp|hpp|cs|scala|sh|bash|lua|ex|exs|zig|dart|vue|svelte)$")
TEST = re.compile(r"(_test\.\w+$|\.(test|spec)\.\w+$|(^|/)test_[^/]*$|(^|/)(tests?|__tests__|testdata|fixtures|e2e)/)")
# A missing path ending or starting so is a file, not a dotted name; CODE's endings count too.
PLAIN = re.compile(r"\.(md|txt|rst|json|ya?ml|toml|ini|cfg|lock|html|css|sql|xml|csv|mod|sum|proto)$|\.$|^\.")
HISTORY = re.compile(r"(^|/)(CHANGELOG|HISTORY|CHANGES)[^/]*$|(^|/)releases/", re.I)


def files(root):
    command = ["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"FAILED git ls-files in {root}: {done.stderr.strip()[:200]}")
    return [path for path in done.stdout.split("\0") if path]


def mark(lines, first, last):
    """The checksum that tells whether shown lines still stand as they did."""
    return zlib.crc32("\n".join(lines[first:last + 1]).encode("utf-8", "replace"))


class Answer:
    """One call's output: what fits `cap` is printed, the rest named; lines the reader holds are not printed again."""

    def __init__(self, cap):
        self.cap = cap
        self.out = []
        self.left = []
        self.used = 0
        self.shown = {}  # {path: [(first, last), …]}, from 0

    def note(self, text, name):
        """Keeps `text` while it fits `cap`, else names it among the lines not shown; says whether it was kept."""
        if self.used + len(text) > self.cap:
            self.left.append(name)
            return False
        self.used += len(text)
        self.out.append(text)
        return True

    def put(self, head, path, first, last, lines):
        shown = self.shown.get(path, [])
        if any(a <= first and last <= b for a, b in shown):
            self.out.append(f"== {head}{path}:{first + 1}-{last + 1}: you have these lines")
            return
        rows = []
        at = first
        while at <= last:
            until = max((b for a, b in self.shown.get(path, []) if a <= at <= b), default=None)
            if until is not None and min(until, last) - at >= 5:
                rows.append(f"      … {at + 1}-{min(until, last) + 1}: you have these lines")
                at = min(until, last) + 1
                continue
            rows.append(f"{at + 1:>5} {lines[at]}")
            at += 1
        text = f"== {head}{path}:{first + 1}-{last + 1}\n" + "\n".join(rows)
        if self.note(text, f"{head}{path}:{first + 1}-{last + 1}"):
            self.shown.setdefault(path, []).append((first, last))


def show_path(answer, root, path, span):
    """The lines asked for, a short file whole, a long one as its outline."""
    lines = disk(root, path)
    total = len(lines)
    if span:
        first, last = int(span[0]), int(span[1])
        if 1 <= first <= min(last, total):
            answer.put("", path, first - 1, min(last, len(lines)) - 1, lines)
        else:
            answer.out.append(f"== {path}:{first}-{last}: the file has {total} lines")
    elif total == 0:
        answer.out.append(f"== {path}: the file has 0 lines")
    elif len(lines) <= 300:
        answer.put("", path, 0, len(lines) - 1, lines)
    else:
        rows = [f"{n + 1:>5} {line.rstrip()[:140]}" for n, line in enumerate(lines) if OUTLINE.match(line)]
        text = f"== {path}: {len(lines)} lines, outline\n" + "\n".join(rows)
        answer.note(text[:9000], f"{path} (outline)")


def show_name(answer, root, tree, name, asked):
    """Every definition of the name whole, then its uses and its tests, one line each."""
    opens = definition(re.escape(name))
    named = re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])")
    definitions, uses, tests = [], [], []
    for path in (path for path in tree if not HISTORY.search(path)):
        lines = disk(root, path)
        for index, line in enumerate(lines):
            if not named.search(line):
                continue
            if CODE.search(path) and opens.match(line) and not re.match(r"\s*(return|if|for|while|else|import|from)\b", line):
                if not argument(path, lines, index):
                    definitions.append((bool(TEST.search(path)), path, index, lines))
                    continue
                (tests if TEST.search(path) else uses).append(f"{path}:{index + 1}: {line.strip()[:150]}")
            else:
                (tests if TEST.search(path) else uses).append(f"{path}:{index + 1}: {line.strip()[:150]}")
    if asked != name:
        answer.out.append(f"== {asked}: looked up as {name}" + ("" if definitions else ", defined nowhere"))
    definitions.sort(key=lambda found: found[:3])
    for _, path, index, lines in definitions[:12]:
        answer.put(f"{name} · ", path, *block(lines, index), lines)
    if len(definitions) > 12:
        rest = " ".join(f"{path}:{index + 1}" for _, path, index, _ in definitions[12:])
        answer.note(f"-- {name}: {len(definitions) - 12} more definitions, ask PATH:A-B for one: {rest}",
                    f"{name} ({len(definitions) - 12} more definitions)")
    for title, found, most in (("uses", uses, 30), ("in tests", tests, 15)):
        if found:
            more = f"\n… {len(found) - most} more" if len(found) > most else ""
            answer.note(f"-- {name}: {len(found)} {title}\n" + "\n".join(found[:most]) + more, f"{name} ({title})")
    if not definitions and not uses and not tests:
        answer.out.append(f"== {name}: nowhere in the tree")


def take_option(args, name):
    """Removes `name value` from args and returns the value, else None."""
    if name not in args:
        return None
    at = args.index(name)
    if at + 1 == len(args) or args[at + 1].startswith("--") or name == "--max" and not args[at + 1].isdigit():
        sys.exit(USAGE)
    value = args[at + 1]
    del args[at:at + 2]
    return value


def main():
    args = sys.argv[1:]
    most = take_option(args, "--max")
    answer = Answer(28000 if most is None else int(most))
    seen = take_option(args, "--seen")
    if len(args) < 2:
        sys.exit(USAGE)
    root, asks = args[0], args[1:]
    tree = files(root)
    held = set(tree)
    before = []
    if seen and os.path.exists(seen):
        with open(seen, encoding="utf-8") as handle:
            before = json.load(handle)
    for path, first, last, was in before:
        if mark(disk(root, path), first - 1, last - 1) == was:
            answer.shown.setdefault(path, []).append((first - 1, last - 1))
    for ask in asks:
        parts = re.match(r"^(.*?)(?::(\d+)-(\d+))?$", ask)
        path = os.path.relpath(parts[1], root) if os.path.isabs(parts[1]) else parts[1]
        if path in held or os.path.isfile(os.path.join(root, path)):
            show_path(answer, root, path, (parts[2], parts[3]) if parts[2] else None)
        elif "/" in ask or not re.fullmatch(r"[\w$.\-]+", ask) or CODE.search(ask) or PLAIN.search(ask):
            answer.out.append(f"== {ask}: no such file")
        else:
            show_name(answer, root, tree, ask.rsplit(".", 1)[-1], ask)
    print("\n".join(answer.out))
    if answer.left:
        print("NOT SHOWN, over --max:", " ".join(answer.left))
    if seen:
        kept = [[path, a + 1, b + 1, mark(disk(root, path), a, b)]
                for path, spans in answer.shown.items() for a, b in spans]
        with open(f"{seen}.tmp", "w", encoding="utf-8") as handle:
            json.dump(kept, handle)
        os.replace(f"{seen}.tmp", seen)  # a call cut short leaves the last record whole


if __name__ == "__main__":
    main()
