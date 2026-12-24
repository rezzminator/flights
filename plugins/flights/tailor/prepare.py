"""A job's private copy of the project: every tree a clone of its own at the commit the run started from, every remote a bare
copy beside it, the files as they lay, and the arm's own files over it.

A copy holds no object of its own: it borrows them from the lane's cache (cache.py), a real copy of the project's, so a run
shares no file with a repository of the project and writes none it shares with another run.
"""

from __future__ import annotations

import os
import re
import shutil

from . import cache, lane as lanes, trees
from .cache import git
from .lane import LaneError, files_in

REMOTES = "/tmp/tailor/remotes"  # where the bare copies stand for whatever runs in the sandbox
KEPT = ("user.name", "user.email", "core.hooksPath", "commit.template")  # what a clone does not take along from its source


class Refused(LaneError):
    """An arm that cannot do this job at all."""


def bare_name(path: str) -> str:
    """The bare copy of the tree at a path."""
    return re.sub(r"[^A-Za-z0-9._-]", "-", path or "project") + ".git"


def clone(lane, source: str, tree: str, commit: str, branch: str, landed: str | None, bare: str) -> None:
    """One repository at a commit, on its branch, knowing nothing younger; with `landed`, that commit's changes lie uncommitted
    in it. `bare` is where its bare copy goes."""
    os.makedirs(os.path.dirname(tree), exist_ok=True)
    store = cache.ensure(lane, source, [one for one in (commit, landed) if one])
    git(source, "clone", "-q", "--shared", "--no-checkout", store, tree)
    git(tree, "checkout", "-q", "-f", "-B", branch, "--no-track", landed or commit)
    if landed:
        git(tree, "reset", "-q", commit)
    # The objects of later commits stay in the packs, but no name leads to them.
    git(tree, "symbolic-ref", "refs/remotes/origin/HEAD", f"refs/remotes/origin/{branch}")
    younger = git(tree, "for-each-ref", "--format=%(refname)", f"--no-merged={commit}").split("\n")
    git(tree, "update-ref", "--stdin", feed="".join(f"delete {ref}\n" for ref in younger if ref and not ref.endswith("/HEAD")).encode())
    git(tree, "update-ref", f"refs/remotes/origin/{branch}", commit)
    folder = os.path.join(tree, ".git")
    shutil.rmtree(os.path.join(folder, "logs"), ignore_errors=True)
    for name in ("ORIG_HEAD", "FETCH_HEAD"):
        if os.path.lexists(os.path.join(folder, name)):
            os.unlink(os.path.join(folder, name))
    git(tree, "clone", "-q", "--bare", "--shared", tree, bare)
    alternates = os.path.join("objects", "info", "alternates")  # the tree's own path is hidden in the sandbox: borrow from the cache
    shutil.copyfile(os.path.join(folder, alternates), os.path.join(bare, alternates))
    git(bare, "remote", "remove", "origin")
    url = f"{REMOTES}/{os.path.basename(bare)}"
    git(tree, "remote", "set-url", "origin", url)
    for name in git(source, "remote").split():
        if name != "origin":
            own = f"{bare[: -len('.git')]}-{re.sub(r'[^A-Za-z0-9._-]', '-', name)}.git"
            shutil.copytree(bare, own)
            git(tree, "remote", "add", name, f"{REMOTES}/{os.path.basename(own)}")
    git(tree, "config", f"branch.{branch}.remote", "origin")
    git(tree, "config", f"branch.{branch}.merge", f"refs/heads/{branch}")
    git(tree, "config", "gc.auto", "0")
    for key in KEPT:
        value = git(source, "config", "--default", "", "--get", key).strip()
        if value and not os.path.isabs(value):
            git(tree, "config", key, value)


def fill(lane, source: str, tree: str, commit: str, taken: set, remotes: str, at: str) -> list[str]:
    """Clones a commit's submodules at their pins from the project's own checkouts, but for the job's own trees, which come with
    their own commits; returns those the project holds no copy of, which stay empty."""
    named, missing = trees.submodules(source, commit), []
    for path, pin in trees.pins(source, commit).items():
        inner, place = os.path.normpath(os.path.join(at, path)), os.path.join(tree, path)
        bare = os.path.join(remotes, bare_name(inner))
        if path in named:
            git(tree, "config", f"submodule.{named[path]}.url", f"{REMOTES}/{bare_name(inner)}")
        if inner in taken:
            continue
        own = trees.source_of(source, path, pin)
        if own:
            clone(lane, own, place, pin, trees.branch_of(own, pin), None, bare)
            missing += fill(lane, own, place, pin, taken, remotes, inner)
        else:
            missing.append(inner)
    return missing


def within(tree: str, path: str) -> str:
    """The place of a path in the copy; refused when a link the project committed leads its folder out of it."""
    place = os.path.join(tree, path)
    if not (os.path.realpath(os.path.dirname(place)) + os.sep).startswith(os.path.realpath(tree) + os.sep):
        raise Refused(f"a link in the project leads {path} out of the copy")
    return place


def put(place: str, data: bytes | None) -> None:
    """A file as it lay: these bytes, or no file."""
    if data is None:
        if os.path.lexists(place):
            os.unlink(place)
        return
    os.makedirs(os.path.dirname(place), exist_ok=True)
    if os.path.islink(place):
        os.unlink(place)
    with open(place, "wb") as handle:
        handle.write(data)


def overlay(lane, arm: str) -> dict[str, str]:
    """{path in the project: file laid there} of an arm: today's definition of the standard agent where the project holds it, and
    over it the arm's own tree."""
    out, definition = {}, lanes.agent_file(lane.root, lane.settings["standard"])
    if definition:
        real = os.path.realpath(definition)
        if real.startswith(lane.root + os.sep):
            out[os.path.relpath(real, lane.root)] = real
    if arm != "standard":
        folder = os.path.join(lane.arm(arm), "tree")
        out.update({path: os.path.join(folder, path) for path in files_in(folder)})
    return out


def lay(tree: str, job: dict, laid: dict[str, str]) -> None:
    """Lays an arm's files over the copy, unseen by git: neither arm's agent finds them among its changes."""
    for path, file in laid.items():
        place = within(tree, path)
        os.makedirs(os.path.dirname(place), exist_ok=True)
        if os.path.lexists(place):
            os.unlink(place)
        shutil.copy2(file, place, follow_symlinks=False)
        unseen(tree, job, path)


def unseen(tree: str, job: dict, path: str) -> None:
    """Keeps what now stands at a path of the copy out of what git calls changed."""
    owner = max((one["path"] for one in job["trees"] if not one["path"] or path.startswith(one["path"] + "/")), key=len)
    at, inner = os.path.join(tree, owner), os.path.relpath(path, owner or ".")
    if git(at, "ls-files", "--", inner).strip():
        git(at, "update-index", "--skip-worktree", "--", inner)
    else:
        os.makedirs(os.path.join(at, ".git", "info"), exist_ok=True)
        with open(os.path.join(at, ".git", "info", "exclude"), "a", encoding="utf-8") as handle:
            handle.write("/" + re.sub(r"([\\*?\[ ])", r"\\\1", inner) + "\n")


def copy(lane, job: dict, arm: str, run: str) -> list[str]:
    """Builds `{run}/tree` and `{run}/tmp/tailor/remotes`; the submodules that stay empty."""
    laid = overlay(lane, arm)
    hit = sorted(set(laid) & set(job["targets"]))
    if hit:
        raise Refused(f"the arm lays its own file over what the job changes: {', '.join(hit)}")
    tree, remotes = os.path.join(run, "tree"), os.path.join(run, "tmp", "tailor", "remotes")
    os.makedirs(remotes)
    taken, missing = {one["path"] for one in job["trees"]}, []
    for one in job["trees"]:
        source, place = os.path.normpath(os.path.join(lane.root, one["source"])), os.path.normpath(os.path.join(tree, one["path"]))
        landed = job.get("landed") if one is job["trees"][-1] else None
        clone(lane, source, place, one["commit"], one["branch"], landed, os.path.join(remotes, bare_name(one["path"])))
        missing += fill(lane, source, place, landed or one["commit"], taken, remotes, one["path"])
    if "landed" not in job:
        folder = os.path.join(lane.state, "jobs", job["id"], "before")
        for path in job["targets"]:
            held = os.path.join(folder, path)
            data = None
            if os.path.isfile(held):
                with open(held, "rb") as handle:
                    data = handle.read()
            put(within(tree, path), data)
    lay(tree, job, laid)
    return missing
