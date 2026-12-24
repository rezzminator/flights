"""One recorded run taken back to its start: the repositories' commits, and each changed file as it stood before and after the
run. What cannot be rebuilt raises NotRewound with the reason.
"""

from __future__ import annotations

import os
import re

from language_kit import find

from . import agent_run, mine, trees


class NotRewound(Exception):
    """Why a run's starting state cannot be rebuilt."""


def replayed(edits: list, before: str | None) -> tuple[str | None, bool]:
    """(the file after a path's edits, done on `before` in order; whether nothing else changed it between them)."""
    now, alone = before, True
    for edit in edits:
        if edit.original is not None and edit.original != now or edit.creates and now is not None:
            now, alone = edit.original, False
        if edit.old is None or edit.creates:
            now = edit.new
            continue
        old = edit.old
        if edit.new == "" and not old.endswith("\n") and now and old + "\n" in now:  # the edit tool takes the emptied line with it
            old += "\n"
        if not now or old not in now:
            return None, False
        now = now.replace(old, edit.new) if edit.everywhere else now.replace(old, edit.new, 1)
    return now, alone


def fits(edit, text: str) -> bool:
    """Whether the lines an edit says it found stand in the text where it says."""
    lines = [line.strip() for line in text.split("\n")]
    for hunk in edit.patch:
        found = [line[1:].strip() for line in hunk.get("lines", []) if line[:1] in (" ", "-")]
        at = max(hunk.get("oldStart", 1) - 1, 0)
        if lines[at:at + len(found)] != found:
            return False
    return True


def start_of(edits: list, committed: bytes | None) -> tuple[bytes | None, bytes, bool]:
    """(a path's bytes before the run, after it, whether the run's edits alone made the change); `committed` = its bytes in
    the commit the run started from."""
    first = edits[0]
    held = committed.decode("utf-8", "replace").replace("\r\n", "\n") if committed is not None else None
    if first.creates:
        before = None
    elif first.original is not None:
        before = first.original
    elif held is None:
        raise NotRewound("the transcript does not hold a changed file's start, nor does the commit before the run")
    elif not fits(first, held):
        raise NotRewound("a changed file had uncommitted changes at the start, and the transcript does not hold them")
    else:
        before = held
    after, alone = replayed(edits, before)
    if after is None:
        raise NotRewound("the recorded edits do not apply to the file's start")
    is_crlf = committed is not None and before == held and b"\r\n" in committed
    made = after.replace("\n", "\r\n") if is_crlf else after
    return (None if before is None else committed if before == held else before.encode()), made.encode(), alone


def landed(source: str, start_ms: int, after: dict[str, bytes]) -> bool:
    """Whether a commit made after the start holds every one of these bytes."""
    want = {path: find.git(source, "hash-object", "--stdin", feed=data).strip() for path, data in after.items()}
    for commit in find.git(source, "rev-list", "--branches", f"--since=@{start_ms // 1000}", "--", *want).split():
        held = {line.partition("\t")[2]: line.split()[2] for line in find.git(source, "ls-tree", "-r", "-z", commit, "--", *want).split("\0") if line}
        if held == want:
            return True
    return False


def edit_job(root: str, run) -> tuple[dict, dict, dict]:
    """(what job.json says of the run, {path: bytes before}, {path: bytes after}) of a run that used the edit tools."""
    by_path: dict[str, list] = {}
    for edit in run.edits:
        place = os.path.normpath(os.path.join(run.cwd, edit.path))
        if mine.inside(place, [root]):
            by_path.setdefault(os.path.relpath(place, root), []).append(edit)
    through = next(filter(None, (agent_run.writes_in(command, cwd, root) for _, cwd, command in run.shell)), None)
    if not by_path:
        raise NotRewound("it changed files, if any, through the shell and not with the edit tools" if through else "it changed no file of the project")
    held, before, after, alone, owned = {"": root}, {}, {}, True, {}
    commits = {"": trees.commit_at(root, "", root, run.start_ms)}
    for path, edits in sorted(by_path.items()):
        for tree, source in trees.chain(root, path, run.start_ms):
            if tree not in commits:
                held[tree], commits[tree] = source, trees.commit_at(root, tree, source, run.start_ms)
        inner = os.path.relpath(path, tree)
        start, after[path], only = start_of(edits, trees.blob(source, commits[tree], inner))
        alone = alone and only
        owned.setdefault((tree, source), {})[inner] = after[path]
        if start is not None:
            before[path] = start
    if (through or not alone) and not all(landed(source, run.start_ms, files) for (_, source), files in owned.items()):
        raise NotRewound("it may have changed files through the shell too, and no later commit holds its result" if through else
                         "a file changed between its edits, and no later commit holds its result")
    return {"trees": _trees(root, held, commits), "targets": sorted(by_path)}, before, after


def _trees(root: str, held: dict[str, str], commits: dict[str, str]) -> list[dict]:
    return [{"path": tree, "commit": commits[tree], "branch": trees.branch_of(source, commits[tree]), "source": os.path.relpath(source, root)}
            for tree, source in held.items()]


def named(root: str, run) -> list[str]:
    """Places below root the run may have committed in: where its commit command ran, what its brief names, its own folder."""
    out = []
    for _, cwd, command in run.shell:
        if re.search(r"\bgit\b[^\n;&|]*\bcommit\b", command):
            moved = re.findall(r"(?:\bgit\s+-C|\bcd)\s+(['\"]?)([^\s'\"$;&|]+)\1", command)
            out += [os.path.join(cwd, place) for _, place in moved[-1:]] or [cwd]
    out += [found.rstrip(".") for found in re.findall(re.escape(root) + r"(?:/[^\s'\"`<>()|,;:]*)?(?![\w-])", run.brief)]
    places = (os.path.normpath(place) for place in [*out, run.cwd])
    return [os.path.relpath(place, root) for place in dict.fromkeys(places) if mine.inside(place, [root])]


def commit_job(root: str, run) -> tuple[dict, dict, dict]:
    """The same of a run that made one commit: its start is the commit's parent with the commit's changes lying uncommitted."""
    if not run.commits and not any(re.search(r"\bcommit\b", command) for _, _, command in run.shell):
        raise NotRewound("it ran no commit command")
    place = (named(root, run) or ["."])[0]
    chain = trees.chain(root, place, run.start_ms)
    tree, source = chain[-1]
    first, last = run.start_ms // 1000, run.end_ms // 1000
    said = find.git(source, "log", "--branches", "--remotes", "--tags", f"--since=@{first - 1}", "--format=%H %ct %P").splitlines()
    inside = [line.split() for line in said if first <= int(line.split()[1]) <= last]
    if len(inside) != 1:
        raise NotRewound("no commit was made in the brief's repository during it" if not inside else
                         "more than one commit was made in the brief's repository during it")
    commit, parents = inside[0][0], inside[0][2:]
    if len(parents) != 1:
        raise NotRewound("its commit is a merge or a repository's first")
    changed = [path for path in find.git(source, "diff-tree", "-r", "-z", "--name-only", "--no-renames", parents[0], commit).split("\0") if path]
    if not changed:
        raise NotRewound("its commit changed no file")
    held = dict(chain)
    commits = {one: parents[0] if one == tree else trees.commit_at(root, one, where, run.start_ms) for one, where in chain}
    listed = _trees(root, held, commits)
    listed[-1]["branch"] = next((made["branch"] for made in run.commits if made.get("branch") and commit.startswith(made["sha"])), listed[-1]["branch"])
    before, after = ({os.path.normpath(os.path.join(tree, path)): data for path in changed
                      if (data := trees.blob(source, one, path)) is not None} for one in (parents[0], commit))
    return {"trees": listed, "targets": sorted(os.path.normpath(os.path.join(tree, path)) for path in changed), "landed": commit,
            "paths": changed, "message": find.git(source, "log", "-1", "--format=%B", commit).rstrip("\n")}, before, after
