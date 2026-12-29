"""`lines`: what the builder gets after the check, in pages, and what was named and did not fit."""
import collections
import glob
import json
import os
import re

import language_kit
import show
from check import listing, places, snap
from common import found, numbered, tree
from far import Far
from textfile import disk, read, write

SHOWN, SHORT, REACH = 104_000, 25, 500  # characters printed; lines under which EDIT outlasts OUT; lines of the missing
PAGE = 46_000  # characters: past 50,000 Claude Code hands the builder a file to open instead of an answer


def lines(out, seen=None):
    plan = json.loads(read(f"{out}/plan.json"))
    root = plan["root"]
    files = tree(root)
    at, left = json.loads(read(f"{out}/places.json"))
    answers = [read(path) for path in sorted(glob.glob(f"{out}/answers/check*.txt"))]
    held = {(path, first, last): why for path, first, last, why in at}
    ranges = _staying(at, answers)
    extra, spare, strangers = _missing(root, files, answers, at, ranges + left)
    edited = [one for one in ranges if _edits(held[(one[0], one[1], one[2])])]
    rest = [one for one in ranges if one not in edited]
    at, over = places(root, edited + extra + rest + spare, SHOWN)
    left = [[*one[:4], one[4] or (held.get((one[0], one[1], one[2])) or [""])[0]] for one in left + over + strangers]
    if seen:
        try:
            before = json.loads(read(seen))  # what `show` printed stays on record
        except FileNotFoundError:
            before = []  # none yet, or runs.py removed it
        write(seen, json.dumps(before + [[path, first, last, show.mark(disk(root, path), first - 1, last - 1)]
                                         for path, first, last, _ in at]))
    return "\f".join(_pages(root, at, held, left, _unread(root, plan, at)))


def _unread(root, plan, shown):
    """What was chosen and never read for want of room, unless a later step or the pages brought it after all: a file's
    path, or `path:A-B` where only a part is missing."""
    gone = collections.defaultdict(set)
    total = {}
    for path, first, last in plan.get("unread", []):
        if path not in total:
            total[path] = len(disk(root, path))
        gone[path].update(range(first, min(last, total[path]) + 1))
    out = []
    for path, missing in gone.items():
        read_ = list(plan.get("opened", {}).get(path, ())) + [(a, b) for other, a, b, _ in shown if other == path]
        for first, last in read_:
            missing.difference_update(range(first, last + 1))
        if missing:
            starts = sorted(n for n in missing if n - 1 not in missing)
            ends = sorted(n for n in missing if n + 1 not in missing)
            out += [path] if len(missing) == total[path] else [f"{path}:{a}-{b}" for a, b in zip(starts, ends)]
    return out


def _edits(why):
    return any(reason.startswith("EDIT") for reason in why)


def _staying(at, answers):
    """The places both checkers did not take out; a short one he edits stays anyway."""
    out = [{int(n) for line in text.split("\n") if re.match(r"^\W*OUT\b", line)
            for n in re.findall(r"\bP(\d+)", line)} for text in answers]
    gone = set.intersection(*out) if len(out) > 1 else set()
    return [[path, first, last, "", ""] for n, (path, first, last, why) in enumerate(at, 1)
            if n not in gone or _edits(why) and last - first < SHORT]


def _missing(root, files, answers, at, kept):
    """The ranges the checkers asked for: those that fit REACH lines, shortest first, the spare ones, and the
    definitions of a name that may be anyone's: many in the tree, none in or beside a file with a kept place."""

    def place(label):
        number = int(label[1])
        return "{}:{}-{}".format(*at[number - 1][:3]) if 0 < number <= len(at) else label[0]

    names = {}
    extra = []
    for text in answers:
        for line in text.split("\n"):
            match = re.match(r"^\W*OPEN (.*?)(?:\s·\s*(.*))?$", line)
            if match:
                why = re.sub(r"\bP(\d+)\b", place, match[2] or "")  # the builder never sees those labels
                _asked(root, files, match[1], why, names, extra)
    far = Far(root)
    if names:
        far.find(list(names))
    folders = {os.path.dirname(one[0]) for one in kept}
    strangers = []
    for name, why in names.items():
        where = sorted(set(far.defs.get(name, ())), key=lambda spot: (language_kit.of(root).is_test(spot[0]), spot))
        close = [spot for spot in where if os.path.dirname(spot[0]) in folders]
        into = extra if close or len(where) <= 2 else strangers
        for path, number in (close or where)[:2]:
            first, last = far.span((path, number), 160)
            into.append([path, first + 1, last + 1, "NEED", why])
    extra.sort(key=lambda one: one[2] - one[1])
    total = 0
    spare = []
    for one in list(extra):  # the long things he may miss come after what the readers kept
        total += one[2] - one[1] + 1
        if total > REACH:
            extra.remove(one)
            spare.append(one)
    return extra, spare, strangers


def _asked(root, files, opened, why, names, extra):
    """One OPEN row: places go to `extra`, bare names to `names` to be looked up."""
    says = [part.strip("`'\" ") for part in re.split(r"[|,]", opened) if part.strip("`'\" ")]
    spots = []
    for quoted in says:
        parts = re.match(r"^(.*?)(?::(\d+)(?:-(\d+))?)?$", quoted)
        for path in found(parts[1], files)[:1]:
            spots.append((path, int(parts[2] or 0), int(parts[3] or parts[2] or 0)))
    named = [re.split(r"[.:]", quoted.rstrip("()"))[-1] for quoted in says
             if re.fullmatch(r"[\w.$:()]+", quoted) and not found(quoted.split(":")[0], files)]
    names.update({name: why for name in named if len(name) > 3})
    # Where only a later path carries a line, the ones with a line are meant.
    lined = [spot for spot in spots if spot[1]]
    if lined and not (spots and spots[0][1] > 0):
        spots = lined
    for path, first, last in spots:
        text = disk(root, path)
        if first > len(text):  # a range past the file's end names nothing
            continue
        if first:
            first, last = snap(root, path, first, min(last, first + 260))
            extra.append([path, first, last, "NEED", why])
        elif len(text) <= 260 and not any(name in "\n".join(text) for name in named):
            extra.append([path, 1, len(text), "NEED", why])


def _fitting(text, most):
    """An entry longer than a page, cut into pieces that each fit one: at line ends, mid-line where none fits."""
    while len(text) > most:
        cut = text.rfind("\n", 1, most)
        cut = cut if cut > 0 else most
        yield text[:cut]
        text = text[cut:]
    yield text


def _pages(root, at, held, left, unread):
    entries = []
    for path, first, last, why in at:
        text = disk(root, path)
        reasons = [reason for (other, a, b), of_place in held.items() if other == path and a <= last and first <= b
                   for reason in of_place]
        reasons += [reason for reason in why if len(reason) > 5 and not reason.startswith(" ")]
        head = "".join("\n" + reason for reason in list(dict.fromkeys(reasons))[:3])
        entries.append((path, len(text), head + "\n" + numbered(text, first, last)))
    count = len({path for path, *_ in at})
    pages = [f"# The lines of the repository this request needs, as they stand on disk; {count} files\n"]
    last_path = None
    for path, total, text in [(path, total, part) for path, total, text in entries for part in _fitting(text, PAGE - 300)]:
        if len(pages[-1]) + len(text) > PAGE and len(pages[-1]) > 200:
            pages.append("")
            last_path = None
        pages[-1] += (f"\n=== {path} ({total} lines)" if path != last_path else "      …") + text + "\n"
        last_path = path
    tail = [f"\n# Named too, not shown\n{listing(left)}\n"] if left else []
    if unread:
        tail.append(f"\nNOT READ, no room: {', '.join(unread)}\n")
    for text in tail:
        if len(pages[-1]) + len(text) > PAGE:
            pages.append("")
        pages[-1] += text
    return pages
