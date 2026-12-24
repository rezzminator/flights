"""The files a kit is written from and the files it is proven on: the same choice for the same commit, whoever asks."""
import collections
import hashlib
import itertools
import os
import re

from . import find

SMALLEST, LARGEST, BYTES = 5, 450, 60_000  # lines of a file worth reading, and the most bytes of one looked at
BANDS = ((151, LARGEST), (51, 150), (SMALLEST, 50))  # lines; a part takes its files from each in turn
TESTS, OTHERS = 2, 6  # files that look like tests, and others, in one part
LOOKED_AT = 160  # files of each of the two sorts whose text is read to choose from
HEAD = 2000  # characters of a file looked at for a mark that it is generated
FEWEST = 6  # with fewer files than this there is no held-out part
LOOKS_LIKE_TEST = re.compile(r"test|spec", re.I)


def choose(root, endings, commit="HEAD"):
    """({commit, endings, write: [paths], held_out: [paths]}, {path: its lines at that commit}). ValueError when git cannot say."""
    commit = find.git(root, "rev-parse", "--verify", "--end-of-options", f"{commit}^{{commit}}").strip()
    blobs, general = {}, find.general()
    for row in find.git(root, "ls-tree", "-r", "-l", "-z", commit).split("\0"):
        said, _, path = row.partition("\t")
        mode, kind, blob, size = (said.split() + [""] * 4)[:4]
        if (kind == "blob" and mode != "120000" and find.ending(path) in endings and int(size) <= BYTES and "\ufffd" not in path
                and "\n" not in path and not find.VENDORED.search(path) and not any(one.search(path) for one in general.generated_paths)):
            blobs[path] = blob
    sorts = [_spread(path for path in blobs if bool(LOOKS_LIKE_TEST.search(path)) is is_test)[:LOOKED_AT] for is_test in (True, False)]
    texts = {}
    for path, text in _read(root, {path: blobs[path] for path in sorts[0] + sorts[1]}):
        lines = text.replace("\r\n", "\n").split("\n")
        if lines[-1] == "":
            lines.pop()
        if SMALLEST <= len(lines) <= LARGEST and "\0" not in text and not any(one.search(text[:HEAD]) for one in general.generated_heads):
            texts[path] = lines
    tests, others = ([path for path in sort if path in texts] for sort in sorts)
    if len(tests) + len(others) < FEWEST:
        write, held_out = sorted(tests + others), []
    else:
        parts = [], []
        for paths, most in ((tests, TESTS), (others, OTHERS)):
            for at, path in enumerate(_by_size(paths, texts, 2 * most)):
                parts[at % 2 if paths is others else 1 - at % 2].append(path)
        write, held_out = map(sorted, parts)
    chosen = {"commit": commit, "endings": sorted(endings), "write": write, "held_out": held_out}
    return chosen, {path: texts[path] for path in write + held_out}


def _order(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).digest()


def _spread(paths):
    """One file of every folder, then a second of each, …: a large folder does not fill the sample."""
    folders = collections.defaultdict(list)
    for path in sorted(paths, key=_order):
        folders[os.path.dirname(path)].append(path)
    rounds = itertools.zip_longest(*(folders[folder] for folder in sorted(folders, key=_order)))
    return [path for one in rounds for path in one if path]


def _by_size(paths, texts, most):
    """`most` paths, two of each band of sizes at a time: one goes to each part."""
    bands = [[path for path in paths if low <= len(texts[path]) <= high] for low, high in BANDS]
    out = []
    while len(out) < most and any(bands):
        for band in bands:
            out += band[:2]
            del band[:2]
    return out[:most]


def _read(root, blobs):
    """(path, its text) of each blob, from one git process."""
    said = find.git(root, "cat-file", "--batch", raw=True, feed="".join(f"{blob}\n" for blob in blobs.values()).encode())
    at = 0
    for path in blobs:
        start = said.index(b"\n", at) + 1
        size = int(said[at:start].split()[2])
        yield path, said[start:start + size].decode("utf-8", "replace")
        at = start + size + 1


HOW = ("Fill in `key`: `test` true or false; `definitions` one text each, `KIND NAME FIRST-LAST`, as in `function parse 12-30`: KIND "
       "is type, function or value, NAME stands within its first four lines (or behind its body, as in `typedef struct {…} name;`), FIRST is the definition's own first line, not that of "
       "a comment or an attribute above it, LAST the line it ends on, its closing bracket or end word included. Every type and "
       "function goes in, nested ones too; variables inside functions may stay out. Lines count from 1. `write` is what the "
       "kit's patterns are written from; `held_out` is what they are proven on: no pattern is made from it. A file a tool wrote, "
       "not people, has `{\"generated\": true}` as its whole entry: it counts in no number, the kit's `generated` patterns must "
       "match it, and at most a quarter of a part's files may be so marked.")


def told(root, endings):
    """What `sample` prints: the choice, where the kit goes, and the key to fill in."""
    chosen, texts = choose(root, endings)
    if not texts:
        raise ValueError(f"no file to sample: none tracked at HEAD with {', '.join(endings)}, {SMALLEST} to {LARGEST} lines long and not generated")
    changed = []
    for path, lines in texts.items():
        try:
            with open(os.path.join(root, path), encoding="utf-8", errors="replace") as handle:
                is_same = handle.read().rstrip("\n") == "\n".join(lines).rstrip("\n")
        except OSError:
            is_same = False
        if not is_same:
            changed.append(path)
    language = next((find.listed()[0][one] for one in endings if one in find.listed()[0]), endings[0][1:])
    return {
        "commit": chosen["commit"], "endings": chosen["endings"], "kit": find.new_file(root, language),
        "write": {path: len(texts[path]) for path in chosen["write"]},
        "held_out": {path: len(texts[path]) for path in chosen["held_out"]},
        "read_from_git": [f"git show {chosen['commit']}:{path}" for path in changed],
        "how": HOW,
        "key": {"commit": chosen["commit"], "endings": chosen["endings"],
                "files": {path: {"test": None, "definitions": []} for path in texts}},
    }
