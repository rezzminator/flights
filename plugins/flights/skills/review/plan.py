"""`plan`: the change cut into packs, and the questions put to each."""
import json
import os
import re

from definitions import twins
from gitread import TEST, change, submodules
from layout import changed_text
from questions import CODE, LEFT, OUTSIDE, READ, TESTS, WHOLE
from sweep import leftovers, outside
from textfile import read, write

# Characters. A reader finds more in a small pack; a large change takes larger ones, so the readers grow slower than the
# change.
LARGE, SMALL, TWINS, TESTPACK, PAIRED, SHOWN, ONCE, BEYOND = 40_000, 20_000, 6_000, 36_000, 90_000, 60_000, 240_000, 140_000
READ_USABLE = r"^\W*(?:C\d+ · |NONE\b)|\bNONE\W*$"  # an answer holding neither has no entry in it


# What a question asks about, in the few words a lost one is named by.
ABOUT = {"request": "what the request asks for", "wiring": "whether what is new is connected",
         "order": "what may happen between two lines", "state": "what the change leaves behind",
         "claims": "whether its sentences are true and what it costs", "mutation": "what the tests would miss",
         "seams": "whether the parts fit each other", "left": "removed names still treated as current",
         "outside": "what was forgotten outside the change"}
NAMED = 5  # files of its pack a question is named with


def plan(worktree, base, out, intents):
    worktree = os.path.abspath(worktree)
    changed = change(worktree, base)
    not_read = "".join(f". NOT READ: submodule {path} holds changes of its own; review it with worktree "
                       f"{os.path.join(worktree, path)}, base {sha}" for path, sha in submodules(worktree, base))
    if all(path in changed.pointers for path, _ in changed.names):
        raise ValueError(f"nothing differs from {base}{not_read}")
    production, tests = _texts(worktree, base, changed)
    total = sum(map(len, production.values()))
    packs = _code_packs(production, LARGE if total > 4 * LARGE else SMALL)
    groups = _test_groups(production, tests, total)
    _add_test_packs(packs, production, groups)
    if len([name for name in packs if name.startswith("code")]) > 1:
        whole = "".join(text for _, text in sorted(production.items()))
        for number, piece in enumerate(_slices(whole, ONCE), 1):
            packs[f"whole{number}"] = piece
    removed = leftovers(worktree, base)
    head = _head(intents, changed)
    asks = _asks(out, head, packs) + _left_asks(out, removed)
    beyond = outside(worktree, changed, production.values(), BEYOND)
    if beyond:
        path = f"{out}/packs/outside.txt"
        write(path, f"{head}\n\n# Places outside the change\n\n{beyond}\n")
        asks.append({"id": "outside-1", "prefix": path, "ask": OUTSIDE})
    _describe(asks)
    write(f"{out}/intent.txt", head)
    write(f"{out}/system.txt", READ)
    code_packs = [name for name in packs if name.startswith("code")]
    write(f"{out}/plan.json", json.dumps({"worktree": worktree, "base": base, "code": code_packs, "files": changed.names,
                                          "asks": len(asks)}))
    # A small change goes to the lander whole; a large one only as the places something is claimed about.
    write(f"{out}/change.txt", "".join(text for _, text in sorted(production.items())) if total <= SHOWN else "")
    say = (f"{len(changed.names)} files, {len([name for name in packs if name[0] == 'c'])} code parts, "
           f"{len(groups)} test parts, {len(removed)} rows of removed names; unread: {', '.join(changed.unread) or 'none'}{not_read}")
    return {"system": f"{out}/system.txt", "asks": asks, "say": say, "usable": READ_USABLE}


def _describe(asks):
    """Gives each ask `about`: what it asks, and the files of its pack. No reader is sent it."""
    carried = []  # the file a piece of the whole change goes on with, when it starts inside one
    for ask in asks:
        kind = re.match(r"[a-z]+", ask["id"])[0]
        pack = read(ask["prefix"])
        if kind in ("left", "outside"):
            body = pack.split("\n# Places outside the change\n\n", 1)[-1]
            files = re.findall(r"(?m)^== (\S+)", body)
        else:
            body = pack.split("\n# Your part of the change\n\n", 1)[-1]
            body = body.split("\n# The production change these tests drive", 1)[0]
            files = re.findall(r"(?m)^=== (.+?)(?: \(new file\))?(?: \(continued\))?$", body)
            if kind == "seams":
                files = files if body.startswith("=== ") else carried + files
                carried = files[-1:]
        files = list(dict.fromkeys(files))
        more = f" +{len(files) - NAMED}" if len(files) > NAMED else ""
        ask["about"] = ABOUT[kind] + (f" in {', '.join(files[:NAMED])}{more}" if files else "")


def _texts(worktree, base, changed):
    """{file: its changed text under a heading}, production and tests apart."""
    production, tests = {}, {}
    for path, new in changed.files:
        is_test = TEST.search(path)
        text = changed_text(worktree, base, path, new, is_test is None)
        if text and not is_test:
            text += twins(worktree, path, text, TWINS)
        if text:
            (tests if is_test else production)[path] = f"=== {path}{' (new file)' if new else ''}\n{text}\n"
    return production, tests


def _slices(text, limit):
    """The text in pieces of at most `limit`, cut at line ends where one fits."""
    while text:
        piece = text if len(text) <= limit else text[:text.rfind("\n", 0, limit) + 1 or limit]
        yield piece
        text = text[len(piece):]


def _code_packs(production, limit):
    packs = {}
    current = []
    size = 0
    for path, text in sorted(production.items()):
        for part, piece in enumerate(_slices(text, limit)):
            if size and size + len(piece) > limit:
                packs[f"code{len(packs) + 1}"] = "".join(current)
                current, size = [], 0
            current.append((f"=== {path} (continued)\n" if part else "") + piece)
            size += len(piece)
    if current:
        packs[f"code{len(packs) + 1}"] = "".join(current)
    return packs


def _stem(path):
    """The name a source file and its test share."""
    name = os.path.basename(path)
    bare = re.sub(r"\.(test|spec)\..*$", "", name) if re.search(r"\.(test|spec)\.", path) else name.split(".")[0]
    return re.sub(r"(^test_|_test$|[._-](test|spec|e2e)$)", "", bare)


def _test_groups(production, tests, total):
    """[the production files a test pack is shown beside, the pack's text]. What a test proves shows beside the
    code it drives (every file of a small change): the same name first, then the same folder, then a name the test mentions."""
    groups = []
    for path, text in sorted(tests.items()):
        def rank(other):
            return (_stem(other) != _stem(path), os.path.dirname(other) != os.path.dirname(path),
                    re.search(rf"\b{re.escape(_stem(other))}\b", text) is None, other)

        near = sorted((other for other in production if not all(rank(other)[:3]) or total <= PAIRED), key=rank)
        for part, piece in enumerate(_slices(text, TESTPACK)):
            piece = (f"=== {path} (continued)\n" if part else "") + piece
            if groups and groups[-1][0] == near and len(groups[-1][1]) + len(piece) <= TESTPACK:
                groups[-1][1] += piece
            else:
                groups.append([near, piece])
    return groups


def _add_test_packs(packs, production, groups):
    for number, (near, text) in enumerate(groups, 1):
        beside = ""
        for path in near:
            if len(beside) + len(production[path]) <= PAIRED:
                beside += production[path]
        heading = "\n# The production change these tests drive (for reading, not under review)\n\n"
        packs[f"tests{number}"] = text + (heading + beside if beside else "")


def _head(intents, changed):
    said = "\n\n".join(read(path) for path in intents).strip() or "none given"
    files = "\n".join(f"- {path} ({state})" for path, state in changed.names)
    return f"# What was asked, and what the builder says he did (claims, not evidence)\n\n{said}\n\n# Files of the change\n\n{files}"


def _asks(out, head, packs):
    asks = []
    for name, body in packs.items():
        path = f"{out}/packs/{name}.txt"
        write(path, f"{head}\n\n# Your part of the change\n\n{body}\n")
        questions = TESTS if name.startswith("tests") else WHOLE if name.startswith("whole") else CODE
        # The questions on code overlap, so each is asked once; a test has one question, so it is asked twice.
        for draw in range(2 if questions is TESTS else 1):
            asks += [{"id": f"{key}{draw or ''}-{name}", "prefix": path, "ask": ask} for key, ask in questions.items()]
    return asks


def _left_asks(out, removed):
    asks = []
    for start in range(0, len(removed), 12):
        number = start // 12 + 1
        path = f"{out}/packs/left{number}.txt"
        write(path, "# Rows\n\n" + "\n\n".join(removed[start:start + 12]) + "\n")
        asks.append({"id": f"left-{number}", "prefix": path, "ask": LEFT})
    return asks
