"""What a project's `suites.json` must hold, the tool that is made of it, and what no longer fits the project it stands in."""
import fnmatch
import json
import os
import shlex
import shutil
import time

from . import contract
from .guard import Refused, read
from .suites import change

FILE = "suites.json"
PACKAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "suites")
TOP = {"base", "seconds", "suites", "before", "ignored"}
SUITE = {"name", "sources", "tests", "all", "file", "breaks", "cwd", "depends", "one", "affected", "selects", "setup", "alone"}


def is_command(value, *marks):
    return bool(value) and contract.texts(value) and all(any(mark in part for part in value) for mark in marks)


def is_globs(value):
    return bool(value) and contract.texts(value) and all(map(contract.stays, value))


def is_break(value):
    return (isinstance(value, dict) and set(value) == {"file", "old", "new", "test"} and all(isinstance(one, str) for one in value.values())
            and contract.stays(value["file"]) and contract.stays(value["test"].partition("::")[0]) and value["old"] not in ("", value["new"]))


def _suite(raw):
    """The first thing wrong with a suite: (its field, why), or None."""
    has, picks = raw.get, "affected" in raw
    setup, breaks = has("setup"), has("breaks")
    rows = [(key, False, "is no field of a suite") for key in sorted(set(raw) - SUITE)]
    rows += [("name", contract.NAME.fullmatch(str(has("name"))), "is no word of 2 to 32 small letters, digits and dashes"),
             ("cwd", "cwd" not in raw or contract.stays(has("cwd")), "is no folder inside the checkout"),
             ("sources", is_globs(has("sources")), "is no list of globs inside the checkout"),
             ("tests", is_globs(has("tests")), "is no list of globs inside the checkout"),
             ("depends", is_globs(has("depends")) if picks or "depends" in raw else True, "is no list of globs of what decides how its tests are picked"),
             ("all", is_command(has("all")), "is no command, a list of texts"),
             ("file", is_command(has("file")) and any("{file}" in part or "{dir}" in part for part in has("file")), "is no command with {file} or {dir}"),
             ("one", "one" not in raw or is_command(has("one"), "{name}"), "is no command with {name}"),
             ("affected", not picks or is_command(has("affected"), "{report}") and is_command(has("all"), "{report}"),
              "is no command with {report}, or \"all\" has none: only a report says which tests ran"),
             ("selects", is_globs(has("selects")) if picks else "selects" not in raw, "is no list of the globs that \"affected\" understands, or stands alone"),
             ("setup", setup is None or isinstance(setup, dict) and set(setup) == {"makes", "run"} and contract.stays(setup["makes"])
              and is_command(setup["run"]), "is no {makes: a path, run: a command}"),
             ("alone", isinstance(has("alone", False), bool), "is neither true nor false"),
             ("breaks", isinstance(breaks, list) and len(breaks) >= 1 + picks and all(map(is_break, breaks)),
              f"is no list of {1 + picks} or more {{file, old, new, test}}")]
    return next(((key, why) for key, is_right, why in rows if not is_right), None)


def check(raw):
    """The file, checked; Refused names the first field that is wrong."""
    suites, seconds = raw.get("suites"), raw.get("seconds")
    rows = [(key, False, "is no field of it") for key in sorted(set(raw) - TOP)]
    rows += [("base", isinstance(raw.get("base"), str) and raw["base"] and not raw["base"].startswith("-"), "is no branch"),
             ("seconds", type(seconds) is int and 1 <= seconds <= contract.MOST_SUITES, f"is no whole number from 1 to {contract.MOST_SUITES}"),
             ("before", "before" not in raw or isinstance(raw["before"], str) and raw["before"].strip(), "is no shell command"),
             ("ignored", "ignored" not in raw or is_globs(raw["ignored"]), "is no list of globs inside the checkout"),
             ("suites", isinstance(suites, list) and suites and all(isinstance(one, dict) for one in suites), "is no list of suites")]
    for key, is_right, why in rows:
        if not is_right:
            raise Refused(f"its {FILE}: \"{key}\" {why}")
    for at, one in enumerate(suites, 1):
        if wrong := _suite(one):
            raise Refused(f"its {FILE}: suite {one.get('name') or at}: \"{wrong[0]}\" {wrong[1]}")
    if len({one["name"] for one in suites}) < len(suites):
        raise Refused(f"its {FILE}: two suites have one name")
    return raw


def faults(project, config):
    """Where the file and the checkout do not agree: what a grown project makes of it."""
    unknown, unclaimed = change.strangers(project, config)
    lines = [f"{len(paths)} {what}: {', '.join(paths[:8])}" for paths, what in
             ((unknown, "files are in no suite's sources and not ignored"), (unclaimed, "test files no suite collects")) if paths]
    if not change.Change(project.root, config).since:
        lines.append(f"base {config['base']}: no commit is common with it here")
    for suite in config["suites"]:
        at, own = f"suite {suite['name']}: ", change.standing(project.root, change.reads(suite))
        lines += [f"{at}\"{key}\" {glob} matches no file" for key in ("sources", "tests", "depends", "selects") for glob in suite.get(key, [])
                  if not change.standing(project.root, [glob])]
        tests, understood = change.standing(project.root, suite["tests"]), change.standing(project.root, suite.get("selects", []))
        if not tests <= own:
            lines.append(f"{at}{len(tests - own)} of its tests lie outside its sources: {min(tests - own)}")
        for one in suite["breaks"]:
            path, test = one["file"], os.path.normpath(one["test"].partition("::")[0])
            times = read(os.path.join(project.root, path), path).decode("utf-8", "replace").count(one["old"]) if path in own else 0
            lines += [f"{at}the break in {path} {why}" for is_so, why in
                      ((path not in own, "is in none of its sources"), (path in own and times != 1, f"finds its old text {times} times, not once"),
                       (path in own and "selects" in suite and path not in understood, "is in no file its selection understands"),
                       (test not in tests, f"names {test}, which is none of its tests")) if is_so]
    return lines


def differs(project, name):
    """Whether the runner that stands in the tool is another than the one this plugin ships."""
    def files(folder):
        return {one: read(os.path.join(folder, one), one) for one in os.listdir(folder) if fnmatch.fnmatch(one, "*.py")}
    mine = os.path.join(project.tools, name, "suites")
    return not os.path.isdir(mine) or files(mine) != files(PACKAGE)


def stale(project, name):
    """What outdated a test tool that stands, one line each."""
    folder = os.path.join(project.tools, name)
    config = check(read(os.path.join(folder, FILE), f"its {FILE}", True))
    lines = faults(project, config)
    if differs(project, name):
        lines.append("its runner is not the one this plugin brings")
    if os.path.isfile(os.path.join(folder, "proof.json")):
        was = read(os.path.join(folder, "proof.json"), "its proof.json", True).get("rests") or {}
        lines += [f"suite {one['name']}: what its selection rests on changed since the proof, so it runs whole" for one in config["suites"]
                  if "affected" in one and was.get(one["name"]) != change.rests(project.root, one)]
    return lines


def fit(project, name):
    """(its suites, its tool.json), the runner and the tool.json written beside the suites.json."""
    from codebase_map.cache import write_file

    folder = os.path.join(project.tools, name)
    config = check(read(os.path.join(folder, FILE), f"its {FILE}", True))
    if differs(project, name):
        shutil.rmtree(os.path.join(folder, "suites"), ignore_errors=True)
        shutil.copytree(PACKAGE, os.path.join(folder, "suites"), ignore=shutil.ignore_patterns("__pycache__"))
    try:
        built = read(os.path.join(folder, "tool.json"), "", True).get("built")
    except Refused:  # none yet, or one that this writes anew
        built = None
    whole = "; ".join(f"{'cd ' + shlex.quote(one['cwd']) + ' && ' if one.get('cwd') else ''}{shlex.join(one['all'])}" for one in config["suites"])
    tool = {"says": "runs this project's tests, in place of any other test command: what your change needs, a file, one test, or all of them",
            "use": f"{name} [--base REV] | {name} PATH[::NAME] ... | {name} --all [SUITE ...]", "run": ["python3", "-I", "-B", "{tool}/suites"],
            "seconds": config["seconds"] + 20, "needs": ["git"], "depends": [], "suites": True,
            "by_hand": whole if len(whole) <= 500 else f"the \"all\" command of each suite in {project.inside}/tools/{name}/{FILE}",
            "chore": "run the tests", "built": built or time.strftime("%Y%m%d-%H%M", time.gmtime())}
    write_file(os.path.join(folder, "tool.json"), json.dumps(contract.tool(name, tool), indent=1, ensure_ascii=False) + "\n")
    return config, tool
