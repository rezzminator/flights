"""`seek`: what the brief names, the files ranked by it, and the two asks that choose which are opened."""
import collections
import json
import math
import os
import re
from concurrent.futures import ThreadPoolExecutor

import language_kit
from common import USABLE, found, tree
from far import Far
from gitread import git
from prompts import PICKER, STOP
from textfile import Paths, disk, read, write

LISTED = 45_000  # characters of the outlines, and of the tree
SPELLED = re.compile(r"[\w@.-]*[\w@-]/[\w@./-]+|[\w@-][\w@.-]*\.\w{1,5}\b")  # a path or a file name


def seek(root, out, brief):
    root = os.path.abspath(root)
    files = tree(root)
    asked = read(brief)
    named = list(dict.fromkeys(path for quoted in Paths(files).finditer(SPELLED, asked) for path in found(quoted[0], files)))
    far = Far(root)
    names = _names(asked)
    if names:
        far.find(names)
    score, why = _score(root, files, asked, names)
    for name in names:
        where = list(dict.fromkeys(path for path, _ in far.defs.get(name, ())))
        if len(where) <= 4:
            for path in where:
                score[path] += .7
    for path in named:
        score[path] += 5
    for path in list(score):
        if far.languages.is_generated(path):
            score[path] *= .2
    top = [path for path, value in score.most_common(90) if value > .3]
    pack = f"{out}/packs/pick.txt"
    write(pack, _request(root, files, asked, top, why))
    write(f"{out}/system.txt", PICKER)
    defs = {name: far.defs[name][:3] for name in names if 0 < len(far.defs.get(name, ())) <= 6}
    write(f"{out}/plan.json", json.dumps({"root": root, "brief": asked, "named": named, "defs": defs, "top": top,
                                          "opened": {}}))
    asks = [{"id": f"pick{i}", "prefix": pack, "ask": "Which files are opened?"} for i in (1, 2)]
    return {"system": f"{out}/system.txt", "asks": asks, "usable": USABLE, "say": f"{len(files)} files, {len(named)} named"}


def _names(asked):
    """The code names a brief writes: called, quoted, or spelled like one."""
    called = re.findall(r"\b([A-Za-z_]\w{3,})\s*\(", asked)
    quoted = [word for text in re.findall(r"`([^`\n]{3,160})`", asked) for word in re.findall(r"[A-Za-z_]\w{3,}", text)]
    spelled = re.findall(r"\b(?:[a-z]+(?:[A-Z]\w+)|[A-Z]\w*[a-z]\w*[A-Z]\w+|\w+_\w+)\b", asked)
    return list(dict.fromkeys(called + quoted + spelled))[:70]


def _score(root, files, asked, names):
    """{file: how much the brief's words point at it}, {file: the words it holds}. A word few files hold says more than
    one that stands everywhere."""
    words = [word for word in dict.fromkeys(re.findall(r"[a-z]{5,}", asked.lower())) if word not in STOP][:60]
    have = set(files)

    def holds(name):
        flags = ["-i"] if name in words else []
        listed = git(root, "grep", "-l", "-I", "-w", "-F", *flags, "-e", name).split("\n")
        return name, [path for path in listed if path in have]

    with ThreadPoolExecutor(8) as pool:
        held = list(pool.map(holds, names + [word for word in words if word not in names]))
    score = collections.Counter()
    why = collections.defaultdict(list)
    most = max(40, len(files) // 8)
    for name, holders in held:
        if not holders or len(holders) > most:
            continue
        weight = (1.0 if name in names else .35) / math.log2(1.5 + len(holders))
        for path in holders:
            score[path] += weight
            why[path].append(name)
    for path in files:
        score[path] += .15 * sum(1 for word in words if word in path.lower())
    return score, why


def _outline(root, path, cap):
    """The outline of a file as numbered lines in one text; one past the cap goes without what stands inside functions."""
    rows = language_kit.of(root).outline(path, disk(root, path))
    for kept in (rows, [row for row in rows if not row[2]]):
        text = "\n".join(f"{n + 1:>6} | {line[:130].rstrip()}" for n, line, _ in kept)
        if len(text) <= cap:
            break
    return text[:cap]


def _request(root, files, asked, top, why):
    """The pick pack: the brief, the files that mention its words, the outlines of the likeliest, the tree."""
    size = {path: len(disk(root, path)) for path in top}
    mentions = "\n".join(f"- {path} ({size[path]} lines){' · ' + ', '.join(why[path][:9]) if why[path] else ''}"
                         for path in top)
    outlines = []
    used = 0
    for path in top[:12]:
        outline = _outline(root, path, 5000)
        if outline and used + len(outline) < LISTED:
            used += len(outline)
            outlines.append(f"=== {path}\n{outline}")
    return (f"# The request\n\n{asked}\n\n# Files that mention its words\n\n{mentions or 'none'}\n\n"
            "# Outline of the likeliest\n\n" + "\n\n".join(outlines) + f"\n\n# The tree\n\n{_tree_text(files, top)}\n")


def _tree_text(files, top):
    """Every file's path; in a large tree the folders of the likeliest, then each folder's size."""
    listed = "\n".join(files)
    if len(listed) <= LISTED:
        return listed
    folders = collections.Counter(os.path.dirname(path) or "." for path in files)
    close = {os.path.dirname(path) or "." for path in top}
    beside = [path for path in files if (os.path.dirname(path) or ".") in close][:700]
    sizes = "\n".join(f"{folder} {count}" for folder, count in folders.most_common())
    return "\n".join(beside)[:LISTED // 2] + "\n\nfolders, with their number of files\n" + sizes[:LISTED // 2]
