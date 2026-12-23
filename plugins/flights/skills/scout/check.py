"""`check`: the kept ranges laid out as the builder would get them, for two asks that take places out and name what is
missing."""
import collections
import json
import re

import language_kit
from common import found, numbered, rows, tree
from prompts import CHECKER
from textfile import disk, read, write

DRAFT, WHOLE = 125_000, 60  # characters laid out; lines of a definition that is kept whole
ROW = re.compile(r"^\W*KEEP `?([^\s`][^`]*?):(\d+)(?:\s*[-–]\s*(\d+))?`?\s*·\s*(EDIT|NEED)\s*·?\s*(.*)$")


def snap(root, path, first, last):
    """The range with the short definition it cuts through made whole: the nearest type, function or non-local value that starts in or above
    its first line."""
    lines = disk(root, path)
    first = max(1, min(first, len(lines)))
    last = min(len(lines), last)
    above = [one for one in language_kit.of(root).definitions(path, lines)
             if one.first < first and one.first >= first - WHOLE - 1 and not (one.local and one.kind == "value")]
    if above and above[-1].last - above[-1].top < WHOLE and above[-1].last + 1 >= first:
        first, last = min(first, above[-1].top + 1), max(last, above[-1].last + 1)
    return first, last


def _chosen(out):
    """The ranges the readers kept, each [file, first, last, EDIT|NEED, why], best first: what two kept, what he edits,
    and every range of the `more` readers."""
    root = json.loads(read(f"{out}/plan.json"))["root"]
    files = tree(root)
    kept = []
    for reader, match in rows(out, ROW, ""):
        path = next(iter(found(match[1], files)), None)
        first = int(match[2])
        last = int(match[3] or match[2])
        lines = disk(root, path) if path else []
        if path and first <= last and first <= len(lines):  # a range past the file's end names nothing
            first, last = snap(root, path, first, min(last, first + 260))
            kept.append([path, first, last, match[4], match[5], reader])

    def readers(one, among):
        return len({other[5] for other in among if other[0] == one[0] and other[1] <= one[2] and one[1] <= other[2]})

    kept = [one for one in kept if one[3] == "EDIT" or one[5].startswith("more") or readers(one, kept) > 1]

    def rank(one):
        return -(2 * (one[3] == "EDIT") + min(2, readers(one, kept))), one[2] - one[1]

    return [one[:5] for one in sorted(kept, key=rank)]


def places(root, ranges, most):
    """The ranges as places without overlap, up to `most` characters: [file, first, last, whys]: code, then pages, then tests, by path within each; then the ranges left out."""
    taken = collections.defaultdict(set)
    why = collections.defaultdict(list)
    used = 0
    left = []
    for path, first, last, kind, said in ranges:
        lines = disk(root, path)
        last = min(last, len(lines))
        new = [n for n in range(first, last + 1) if n not in taken[path]]
        size = sum(min(len(lines[n - 1]), 400) + 8 for n in new)
        if used + size > most:
            left.append([path, first, last, kind, said])
            continue
        used += size
        taken[path] |= set(new)
        why[path].append((first, last, kind, said))
    out = []
    languages = language_kit.of(root)
    for path in sorted(taken, key=lambda path: (languages.is_test(path), not languages.is_code(path), path)):
        for first, last in _runs(sorted(taken[path])):
            reasons = {}
            for start, end, kind, said in why[path]:
                if start <= last and first <= end:
                    reasons.setdefault((start, end), f"{kind} {start}-{end} {said}")
            out.append([path, first, last, list(reasons.values())[:4]])
    return out, left


def _runs(numbers):
    """Sorted line numbers as [first, last] runs, a gap of up to three lines bridged."""
    runs = []
    for n in numbers:
        if runs and n - runs[-1][1] <= 4:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return runs


def listing(left):
    """The ranges left out, one a line: the first forty, then how many more and in which files."""
    rows = "\n".join(f"{path}:{first}-{last} {said}" for path, first, last, _, said in left[:40])
    if len(left) > 40:
        files = ", ".join(dict.fromkeys(one[0] for one in left[40:]))
        rows += f"\n… {len(left) - 40} more ranges not listed, in: {files}"
    return rows


def check(out):
    plan = json.loads(read(f"{out}/plan.json"))
    at, left = places(plan["root"], _chosen(out), DRAFT)
    shown = [f"=== P{n} {path}:{first}-{last}\n" + "\n".join(why) + "\n" + numbered(disk(plan["root"], path), first, last)
             for n, (path, first, last, why) in enumerate(at, 1)]
    pack = f"{out}/packs/check.txt"
    text = f"# The request\n\n{plan['brief']}\n\n# The places he gets\n\n" + "\n\n".join(shown)
    if left:
        text += "\n\n# Kept too, not shown\n\n" + listing(left)
    write(pack, text + "\n")
    write(f"{out}/check.txt", CHECKER)
    write(f"{out}/places.json", json.dumps([at, left]))
    asks = [{"id": f"check{i}", "prefix": pack, "ask": "What is missing, and what goes? Rows only."} for i in (1, 2)]
    return {"system": f"{out}/check.txt", "asks": asks if at else [], "usable": r"^\W*(OPEN|OUT|ENOUGH)\b",
            "effort": "medium", "say": f"{len(at)} places kept"}
