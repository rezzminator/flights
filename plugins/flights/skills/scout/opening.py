"""`read` and `more`: the chosen files opened whole in packs, then what their readers named and did not see."""
import collections
import json
import os
import re

from common import OPENS, USABLE, found, rows, tree
from definitions import block
from far import Far
from gitread import TEST
from prompts import READER
from textfile import disk, read as read_text, write

PACK, PACKS = 90_000, 9  # characters of one pack, packs of one step


def read(out):
    plan = json.loads(read_text(f"{out}/plan.json"))
    files = tree(plan["root"])
    votes = collections.Counter()
    order = {}
    for path in plan["named"]:
        votes[path] += 3
    for _, where in plan["defs"].items():
        for path, _ in where[:2]:
            votes[path] += 1 if len(where) <= 2 else .4
    for _, match in rows(out, OPENS, "pick"):
        for path in found(match[1].split(":")[0], files):
            votes[path] += 2
            order.setdefault(path, len(order))
    for path in list(votes):
        for test in _beside(path, files)[:2]:
            votes[test] += votes[path] * .5
    chosen = [path for path, vote in sorted(votes.items(), key=lambda item: (-item[1], order.get(item[0], 99)))
              if vote >= 1]
    parts = []
    skipped = []
    size = 0
    for path in chosen:
        bytes_ = os.path.getsize(os.path.join(plan["root"], path))
        if size + bytes_ > PACK * PACKS * .8:
            skipped.append((path, 1, 10 ** 9))
            continue
        size += bytes_ * 1.2
        parts.append((path, 1, 10 ** 9))
    step, kept = _packs(out, plan, parts, "read", 2, skipped)
    opened = dict.fromkeys(path for path, _, _ in kept)
    size = sum(os.path.getsize(os.path.join(plan["root"], path)) * 1.2 for path in opened)
    return {**step, "say": f"{len(opened)} files opened, {size // 1000:.0f}k characters"}


def more(out):
    plan = json.loads(read_text(f"{out}/plan.json"))
    root = plan["root"]
    files = tree(root)
    wanted = collections.Counter(match[1].rstrip("()") for _, match in rows(out, OPENS, "read"))
    parts = []
    names = []
    large = []
    for quoted, _ in wanted.most_common(40):
        named = found(quoted.split(":")[0], files)
        if named:
            for path in named:
                if os.path.getsize(os.path.join(root, path)) >= 200_000:
                    large += [] if path in plan["opened"] else [(path, 1, 10 ** 9)]
                elif path not in plan["opened"]:
                    parts.append((path, 1, 10 ** 9))
                else:  # of a file only partly read, the ranges there was no room for
                    parts += [tuple(one) for one in plan.get("unread", []) if one[0] == path]
        elif re.fullmatch(r"[\w.$:]+", quoted):
            names.append(re.split(r"[.:]", quoted)[-1])
    names = [name for name in dict.fromkeys(names) if len(name) > 3][:25]
    far = Far(root)
    blocks = []
    if names:
        far.find(names)
    for name in names:
        for path, number in sorted(set(far.defs.get(name, ())), key=_production_first)[:2]:
            if (path, 1, 10 ** 9) in parts[:12] or any(a <= number <= b for a, b in plan["opened"].get(path, ())):
                continue
            first, last = block(disk(root, path), number - 1)
            blocks.append((path, first + 1, last + 1))
    parts = list(dict.fromkeys(parts))
    blocks = sorted(set(blocks))
    step, kept = _packs(out, plan, parts[:12] + blocks, "more", 1, [*parts[12:], *dict.fromkeys(large)])
    opened = {path for path, _, _ in kept}
    files_ = {path for path, _, _ in parts[:12] if path in opened}
    return {**step, "say": f"{len(files_)} more files, {len(set(blocks) & set(kept))} definitions"}


def _production_first(spot):
    return bool(TEST.search(spot[0])), spot


def _beside(path, files):
    """The tests that carry a source file's name."""
    if TEST.search(path):
        return []
    stem = os.path.basename(path).split(".")[0]

    def tested(test):
        return re.sub(r"(^test_|_test$|[._-](test|spec)$)", "", re.sub(r"\.\w+$", "", os.path.basename(test)))

    return [test for test in files if TEST.search(test) and tested(test) == stem]


class _Packs:
    """A pack is closed at PACK characters and takes at most 1.15 of that, a longer file goes over several; past PACKS
    they are dropped."""

    def __init__(self, out, plan, kind, draws):
        self.out, self.plan, self.kind, self.draws = out, plan, kind, draws
        self.asks = []
        self.current = ""
        self.made = 0
        self.held, self.kept, self.dropped = [], [], []  # (file, first, last): of the current pack, written, left out

    def flush(self):
        if not self.current or self.made >= PACKS:
            self.dropped += self.held
            self.current, self.held = "", []
            return
        self.made += 1
        for path, first, last in self.held:
            self.plan["opened"].setdefault(path, []).append([first, last])
        self.kept += self.held
        self.held = []
        pack = f"{self.out}/packs/{self.kind}{self.made}.txt"
        write(pack, f"# The request\n\n{self.plan['brief']}\n\n# Files\n\n{self.current}\n")
        self.current = ""
        self.asks.extend({"id": f"{self.kind}{self.made}-{draw}", "prefix": pack,
                          "ask": "Which lines does he need for the request at the top? Rows only."}
                         for draw in range(1, self.draws + 1))

    def add(self, path, first, last):
        lines = disk(self.plan["root"], path)
        last = min(last, len(lines))
        while first <= last:
            piece = []
            size = 0
            start = first
            while first <= last and size < PACK:
                row = f"{first:>6} | {lines[first - 1][:400]}"
                piece.append(row)
                size += len(row) + 1
                first += 1
            if self.current and len(self.current) + size > PACK * 1.15:
                self.flush()
            self.current += f"=== {path}:{start}-{first - 1} of {len(lines)} lines\n" + "\n".join(piece) + "\n\n"
            self.held.append((path, start, first - 1))
            if len(self.current) >= PACK:
                self.flush()


def _packs(out, plan, parts, kind, draws, skipped):
    """Writes the packs of (file, first, last) parts, each read `draws` times, and notes in the plan what was opened and
    what there was no room for, `skipped` among it; also returns the ranges opened."""
    packs = _Packs(out, plan, kind, draws)
    for part in parts:
        packs.add(*part)
    packs.flush()
    plan.setdefault("unread", []).extend([*skipped, *packs.dropped])
    write(f"{out}/keep.txt", READER)
    write(f"{out}/plan.json", json.dumps(plan))
    return {"system": f"{out}/keep.txt", "asks": packs.asks, "usable": USABLE}, packs.kept
