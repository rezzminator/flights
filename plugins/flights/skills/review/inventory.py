"""What a change removed that the tree still holds, measured from base to the working tree, untracked files included.

LEFT     a name the diff removed everywhere it touched, still present in the tree
GONE     a file the diff deleted or renamed away, still named in the tree
LITERAL  a gone name that sat inside a string or key on a replaced code or data line
         (a matcher or stored format that may still meet the old spelling)
"""
import collections
import re
import subprocess

import language_kit

TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_\-]*[A-Za-z0-9_]")
HISTORY = re.compile(r"(^|/)(CHANGELOG[^/]*|releases/|testdata/|\.professor/RR/)|retired", re.I)
HEX = re.compile(r"^[0-9a-f]{6,}$")
PROSE = re.compile(r"\.(md|txt|rst)$")
MAX_LEFT, MAX_LOC, MAX_SWAP = 60, 6, 120


def rows(worktree, base):
    """The LEFT, GONE and LITERAL rows; ValueError for an empty diff or a git that fails."""
    new = _git(worktree, "ls-files", "-z", "--others", "--exclude-standard").split("\0")
    diff = _git(worktree, "diff", "--no-color", "-U0", "--no-ext-diff", base)
    for path in (path for path in new if path):
        diff += _git(worktree, "diff", "--no-index", "--no-color", "-U0", "--no-ext-diff", "--", "/dev/null", path)
    if not diff.strip():
        _fail(f"FAILED empty diff {base}..WORKTREE")
    removed, added, added_in, swaps = _read(diff)
    gone = {name for name in removed if name not in added}
    patterns = set()
    for name in gone:
        patterns |= {part for part in _segments(name) if part not in added}
    out = _left(worktree, patterns) + _gone(worktree, base) + _literal(worktree, swaps, added_in)
    return [row for row in out if not re.match(r"(LEFT|GONE|LITERAL) [\d_]+ ", row)]  # a bare number names nothing


def _fail(message):
    raise ValueError(f"inventory: {message.strip()[-200:]}")


def _git(worktree, *args):
    done = subprocess.run(["git", "-C", worktree, "-c", "core.quotepath=off", *args], capture_output=True, text=True)
    if done.returncode not in (0, 1):
        _fail(f"FAILED git {' '.join(args)[:120]}: {done.stderr.strip()[:300]}")
    return done.stdout


def _namelike(token):
    """A name, not a word: `_`, an inner capital, a digit or two hyphens (a key like a-b-c; "re-run" is prose)."""
    return (not HEX.match(token) and len(token) >= 6 and not token.startswith("--")
            and (("_" in token) or token.count("-") >= 2 or re.search(r"[a-z][A-Z]", token) or re.search(r"\d", token)))


def _names(line):
    return {token for token in TOKEN.findall(line[1:]) if _namelike(token)}


def _segments(name):
    return {name} | {part for part in name.split("__") if part != name and _namelike(part)}


def _read(diff):
    """The diff as: {removed name: its files}, the names added, {file: names added there}, and the (file, line, name)
    where a replaced line lost a name from inside quotes."""
    removed = collections.defaultdict(set)
    added = set()
    added_in = collections.defaultdict(set)
    swaps = []
    path, old_path, number, minus = None, None, 0, []
    in_hunk = False  # inside one, `--- ` is a removed `-- ` line and `+++ ` an added `++ ` one
    for line in diff.splitlines():
        if not in_hunk and line.startswith("--- "):
            # git ends a name that holds a blank with a tab
            old_path = line[6:].rstrip("\t") if line.startswith("--- a/") else None
        elif not in_hunk and line.startswith("+++ "):
            # A deleted file (+++ /dev/null) keeps its old path: the names it held were removed too.
            path = line[6:].rstrip("\t") if line.startswith("+++ b/") else old_path
            minus = []
        elif line.startswith("diff --git") or (not in_hunk and line.startswith("index ")):
            in_hunk = False
            continue
        elif line.startswith("@@"):
            in_hunk = True
            hunk = re.search(r"\+(\d+)", line)
            number = int(hunk.group(1)) if hunk else 0
            minus = []
        elif path is None:
            continue
        elif line.startswith("-"):
            names = _names(line)
            for name in names:
                removed[name].add(path)
            minus.append((names, line[1:]))
        elif line.startswith("+"):
            names = _names(line)
            added_in[path].update(names)
            if not HISTORY.search(path):
                added.update(names)  # a name re-added only as history (a retired list) is still gone
            if minus and not PROSE.search(path):
                old, old_line = minus.pop(0)
                for name in sorted(old - names):
                    if re.search(r"[\"'`][^\"'`]*\b" + re.escape(name) + r"\b[^\"'`]*[\"'`]", old_line):
                        swaps.append((path, number, name))
            number += 1
    return removed, added, added_in, swaps


def _hits(out):
    """`file:line:text` rows of a git grep over the working tree."""
    for row in out.splitlines():
        parts = row.split(":", 2)
        if len(parts) == 3:
            yield parts


def _left(worktree, patterns):
    if not patterns:
        return []
    command = ["git", "-C", worktree, "-c", "core.quotepath=off", "grep", "-n", "-o", "-w", "-F", "-I", "--untracked", "-f", "/dev/stdin", "--"]
    done = subprocess.run(command, input="\n".join(sorted(patterns)) + "\n", capture_output=True, text=True)
    if done.returncode not in (0, 1):
        _fail(f"FAILED git grep: {done.stderr.strip()[:300]}")
    hits = collections.defaultdict(list)
    for path, number, name in _hits(done.stdout):
        hits[name].append((path, number))
    found = []
    for name, places in hits.items():
        live = [(path, number) for path, number in places if not HISTORY.search(path)]
        found.append((len(live), name, live, len(places) - len(live)))
    found.sort(key=lambda entry: (-(entry[0] > 0), entry[0]))
    out = []
    for count, name, live, history in [entry for entry in found if entry[0] > 0][:MAX_LEFT]:
        files = collections.defaultdict(list)
        for path, number in live:
            files[path].append(number)
        where = " ".join(f"{path}:{','.join(numbers[:3])}" for path, numbers in list(files.items())[:MAX_LOC])
        more = f" +{len(files) - MAX_LOC} files" if len(files) > MAX_LOC else ""
        out.append(f"LEFT {name} · {count} hits in {len(files)} files · {history} in history files · {where}{more}")
    return out


def _gone(worktree, base):
    """Files the diff deleted or renamed away, still named outside history files."""
    status = _git(worktree, "diff", "--name-status", "-M", "--diff-filter=DR", base)
    files = []
    for row in status.splitlines():
        parts = row.split("\t")
        if parts and parts[0].startswith("D") and len(parts) >= 2:
            files.append((parts[1], "deleted"))
        elif parts and parts[0].startswith("R") and len(parts) >= 3:
            files.append((parts[1], "renamed to " + parts[2]))
    out = []
    for path, how in files[:MAX_LEFT]:
        name = path.rsplit("/", 1)[-1]
        stem = name.rsplit(".", 1)[0] if "." in name[1:] else name
        if not re.search(r"[-_\d]|[a-z][A-Z]", stem):
            stem = name  # a plain word (palette) would match prose; keep the full file name
        if how.startswith("renamed to ") and how.rsplit("/", 1)[-1] == name:
            stem = "/".join(path.split("/")[-2:])  # moved, same name: only its old dir/name is stale
        if len(stem) >= 5:
            out += _still_named(worktree, stem, name, how)
    return out


def _still_named(worktree, stem, name, how):
    # The stem catches prose and comments that name the thing without its extension.
    command = ["git", "-C", worktree, "-c", "core.quotepath=off", "grep", "-n", "-I", "-F", "--untracked", *([] if "/" in stem else ["-w"]), stem, "--"]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode not in (0, 1):
        _fail(f"FAILED git grep {name}: {done.stderr.strip()[:200]}")
    live = [f"{path}:{number}" for path, number, _ in _hits(done.stdout) if not HISTORY.search(path)]
    if not live:
        return []
    more = f" +{len(live) - 2 * MAX_LOC}" if len(live) > 2 * MAX_LOC else ""
    return [f"GONE {stem} ({name}) · {how} · {len(live)} lines · {' '.join(live[:2 * MAX_LOC])}{more}"]


def _literal(worktree, swaps, added_in):
    """One row per (name, non-test file): a big row hides the one matcher that reads old text."""
    lost = collections.defaultdict(list)
    for path, number, name in swaps:
        if name not in added_in[path]:  # the file dropped that spelling; elsewhere it may live on
            lost[name].append(f"{path}:{number}")
    split = []
    for name, places in lost.items():
        files, tests = collections.defaultdict(list), 0
        for place in places:
            path = place.rsplit(":", 1)[0]
            if language_kit.of(worktree).is_test(path):
                tests += 1
            else:
                files[path].append(place)
        split += [(name, in_file, tests) for in_file in files.values()]
    split.sort(key=lambda row: (len(row[1]), row[0]))
    out = []
    for name, places, tests in split[:MAX_SWAP]:
        more = " +" + str(len(places) - MAX_LOC) if len(places) > MAX_LOC else ""
        out.append(f"LITERAL {name} · {len(places)} lines here, {tests} in tests · {' '.join(places[:MAX_LOC])}{more}")
    return out
