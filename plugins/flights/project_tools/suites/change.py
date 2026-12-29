"""What changed, whose files these are, and how each suite is run for it. A selection that could not be worked out is never one of
nothing: its suite runs whole, and the reason is told."""
import contextlib
import hashlib
import os
import re

from . import guard

TEST_FILE = re.compile(r"(^|/)test_[^/]+\.\w+$|[._-](test|spec)\.\w+$|[a-z0-9](Test|Tests|Spec)\.(java|kt|cs|php|scala|swift|groovy)$")


def listed(root, globs, *args):
    """The paths a git command names within the globs, which are git's own `:(glob)` pathspecs."""
    said = guard.git(root, *args, "-z", "--", *(":(glob)" + one for one in globs)) if globs else b""
    return {os.fsdecode(one) for one in said.split(b"\0") if one}


def standing(root, globs=("**",)):
    """The files of the checkout, new ones too, what git ignores left out."""
    named = listed(root, globs, "ls-files", "-c") | listed(root, globs, "ls-files", "-o", "--exclude-standard")
    return {path for path in named if os.path.lexists(os.path.join(root, path))}


def reads(suite):
    """The globs of all the suite reads: a change to one of these files is a change for it."""
    return suite["sources"] + suite.get("depends", [])


def rests(root, suite):
    """{file: its hash} of what decides how the suite's tests are found and picked."""
    return {path: hashlib.sha256(guard.read(os.path.join(root, path), path)).hexdigest()
            for path in sorted(standing(root, suite.get("depends", []))) if os.path.isfile(os.path.join(root, path))}


def strangers(project, config, change=None):
    """(files that no suite reads and `ignored` does not name, those that look like tests and that no suite collects), of a change or of
    the whole checkout."""
    look = change.within if change else lambda globs: standing(project.root, globs)
    ignored, suites = config.get("ignored", []), config["suites"]
    ours = {path for path in look(["**"]) if not path.startswith(project.inside + "/")}
    collected = look([glob for one in suites for glob in one["tests"]] + ignored)
    return (sorted(ours - look([glob for one in suites for glob in reads(one)] + ignored)),
            sorted(path for path in ours - collected if TEST_FILE.search(path) and os.path.isfile(os.path.join(project.root, path))))


class Change:
    """What differs from the commit the work began at, uncommitted and new files too."""
    def __init__(self, root, config, base=None):
        self.root, self.since = root, None
        for name in [base] if base else [config["base"], "origin/" + config["base"]]:
            with contextlib.suppress(guard.Refused):
                self.since = self.since or guard.git(root, "merge-base", "HEAD", name, missing=guard.Refused("no common commit")).decode().strip()
        self.files = self.within(["**"])
        self.removed = {path for path in self.files if not os.path.lexists(os.path.join(root, path))}

    def within(self, globs):
        if not self.since:
            return set()
        return (listed(self.root, globs, "diff", "--name-only", "--no-renames", "--ignore-submodules=none", self.since)
                | listed(self.root, globs, "ls-files", "-o", "--exclude-standard"))


def why_whole(root, config, suite, change, unknown, proof):
    """Why the suite's tests cannot be picked; None when they can."""
    mine, was = change.within(reads(suite)), (proof.get("rests") or {}).get(suite["name"])
    gone, odd = sorted(mine & change.removed), sorted(mine - change.within(suite.get("selects", [])))
    rows = ((not change.since, f"no commit is common with {config['base']}"), (unknown, f"{', '.join(unknown[:3])} is in no suite"),
            (not suite.get("affected"), "it has no selection"), (gone, f"{', '.join(gone[:3])} was removed"),
            (odd, f"its selection does not understand {', '.join(odd[:3])}"),
            (was is not None and was != rests(root, suite), "what its selection rests on changed since the proof: prove it again"))
    return next((why for is_so, why in rows if is_so), None)


def named(root, suites, address):
    """The job of `PATH[::NAME]`."""
    path, _, name = address.partition("::")
    path = os.path.normpath(path)
    suite = next((one for one in suites if path in standing(root, one["tests"])), None)
    if not suite or not os.path.isfile(os.path.join(root, path)):
        raise SystemExit(f"{path} is a test file of no suite")
    if name and suite.get("one"):
        return suite, [("one", suite["one"], {"file": path, "name": name})], f"{path}::{name}"
    return suite, [("file", suite["file"], {"file": path})], f"{path}, whole: this suite runs no test alone" if name else path


def plan(root, config, args, change, unknown, proof):
    """[(suite, [(how, its command, what fills it)], why it is run so)]; the second way is taken when the first gives no answer."""
    suites, asked = config["suites"], [one for one in args if one != "--all"]
    if "--all" in args:
        if set(asked) - {one["name"] for one in suites}:
            raise SystemExit(f"the suites are {', '.join(one['name'] for one in suites)}")
        return [(one, [("whole", one["all"], {})], "asked for") for one in suites if not asked or one["name"] in asked]
    if asked:
        return [named(root, suites, one) for one in asked]
    jobs = []
    for suite in suites:
        mine, whole = sorted(change.within(reads(suite))), ("whole", suite["all"], {})
        if change.since and not unknown and not mine:
            jobs.append((suite, [], "none of its files changed"))
        elif why := why_whole(root, config, suite, change, unknown, proof):
            jobs.append((suite, [whole], why))
        else:
            jobs.append((suite, [("picked", suite["affected"], {"files": mine}), whole], f"{len(mine)} changed files"))
    return jobs
