"""Whether a project's test tool may be used: its suites run whole in a throwaway copy, without the files they do not name, and on
code that was broken on purpose, where what is picked must hold every red that the whole suite shows."""
import json
import os
import shutil
import tempfile
import time

from . import suites_contract as wanted
from .guard import Project, Refused, Unlooked, commit_all, elsewhere, git, outer, short
from .suites import ask, change


class Copy:
    """The checkout as it stands, uncommitted work too, as a repository of one commit in a folder of its own."""
    def __init__(self, project, name, config, tool, top):
        self.name, self.config, self.tool = name, config, tool
        self.root, self.record = os.path.join(top, "tree"), os.path.join(top, "record.json")
        os.mkdir(self.root)
        proof = os.path.join(project.inside, "tools", name, "proof.json")
        for path in (change.standing(project.root) | change.listed(project.root, ["**"], "ls-files", "-c", "--recurse-submodules")) - {proof}:
            real, mine = os.path.join(project.root, path), os.path.join(self.root, path)
            if os.path.islink(real) or os.path.isfile(real):
                os.makedirs(os.path.dirname(mine), exist_ok=True)
                shutil.copy2(real, mine, follow_symlinks=False)
        commit_all(self.root)
        self.env = outer(self.root, {project.root, project.main})
        self.project = Project(os.path.join(self.root, project.inside))
        self.made = [one["setup"]["makes"] for one in config["suites"] if "setup" in one]

    def asked(self, *args):
        """({suite: its outcome}, seconds) of one question to the tool; Unlooked when the tool itself gave none."""
        if os.path.exists(self.record):
            os.unlink(self.record)
        began = time.monotonic()
        answer = self.project.ask(self.tool, self.name, [*args, "--record", self.record], self.root, self.env)
        if not os.path.exists(self.record):
            raise Unlooked(f"{' '.join([self.name, *args])}: {answer.why or short(answer.err)}")
        with open(self.record, encoding="utf-8") as handle:
            return {one["suite"]: one for one in json.load(handle)["suites"]}, round(time.monotonic() - began, 1)

    def reset(self):
        git(self.root, "reset", "-q", "--hard")
        git(self.root, "clean", "-ffdq", *(part for one in self.made for part in ("-e", "/" + one)))


def told(one):
    """A suite's outcome in a few words."""
    first = next(iter(one["red"].items()), None)
    return one["unread"] or (f"{len(one['red'])} red: {first[0]}: {short(first[1])}" if first else f"{len(one['tests'])} tests, none red")


def is_same(one, other):
    return (set(one["red"]), bool(one["unread"])) == (set(other["red"]), bool(other["unread"]))


def hidden(copy, suite, first, say):
    """The suite alone, all files it does not name taken away: ([its faults], the reds that come and go)."""
    name = suite["name"]
    say(f"suite {name} without the files it does not name")
    kept = change.standing(copy.root, change.reads(suite) + [copy.project.inside + "/**"])
    for path in change.standing(copy.root) - kept:
        if not any((path + "/").startswith(one.rstrip("/") + "/") for one in copy.made):
            os.unlink(os.path.join(copy.root, path))
    alone = copy.asked("--all", name)[0][name]
    if is_same(alone, first):
        copy.reset()
        return [], set()
    twice = copy.asked("--all", name)[0][name]  # a difference may be a test that comes and goes: each way once more
    copy.reset()
    again = copy.asked("--all", name)[0][name]
    loose = set(first["red"]) ^ set(again["red"]) | set(alone["red"]) ^ set(twice["red"])
    if not alone["unread"] and set(alone["red"]) - set(first["red"]) <= loose:
        return [], loose
    return [f"suite {name}: HIDDEN INPUT: it reads a file that its \"sources\" do not name; without the others came {told(alone)}"], loose


def broken(copy, suite, one, first, loose, say):
    """([the faults of one break], its times, whether its selection ran fewer tests than all)."""
    name, path, faults = suite["name"], one["file"], []
    at = f"suite {name}: the break in {path}: "
    say(f"suite {name}: {path} broken")
    file = os.path.join(copy.root, path)
    with open(file, "rb") as handle:
        text = handle.read()
    with open(file, "wb") as handle:
        handle.write(text.replace(one["old"].encode(), one["new"].encode(), 1))
    whole, all_seconds = copy.asked("--all", name)
    new = set(whole[name]["red"]) - set(first["red"]) - loose
    times = {"file": path, "all": all_seconds, "tests": len(whole[name]["tests"])}
    is_narrow = False
    if not new:
        faults.append(f"{at}no test notices it: {told(whole[name])}")
    if "affected" in suite:
        picked, times["affected"] = copy.asked("--base", "HEAD")
        mine = picked[name]
        times["picked"], is_narrow = len(mine["tests"]), mine["how"] == "picked" and len(mine["tests"]) < len(whole[name]["tests"])
        missed = new - set(mine["red"])
        if missed and mine["how"] == "picked":  # one that comes and goes was not missed
            missed &= set(copy.asked("--all", name)[0][name]["red"])
        if missed := sorted(missed):
            faults.append(f"{at}MISSED {len(missed)} reds that the whole suite shows: {', '.join(missed[:5])}; it ran {mine['how']}: {mine['why']}")
        if mine["how"] != "picked":
            faults.append(f"{at}nothing was picked: {mine['why']}")
    single, times["one"] = copy.asked(one["test"])
    if new and not single[name]["red"]:
        faults.append(f"{at}{one['test']} does not show it: {told(single[name])}")
    is_alone = "::" in one["test"] and "one" in suite or len(change.standing(copy.root, suite["tests"])) > 1
    if is_alone and any("{report}" in part for part in suite["all"]) and len(single[name]["tests"]) >= len(whole[name]["tests"]) > 1:
        faults.append(f"{at}{one['test']} ran {len(single[name]['tests'])} tests, as many as the whole suite")
    copy.reset()
    return faults, times, is_narrow


def measured(copy, say):
    """([faults], [notes], {what: its seconds}, [breaks]) of the tool in the copy."""
    config, faults, notes, times, breaks = copy.config, [], [], {}, []
    end = time.monotonic() + config["seconds"]
    say("setup")
    failed = ask.prepare(copy.project, os.path.join(copy.project.tools, copy.name, wanted.FILE), copy.root, config["suites"], end)
    if failed:
        return [f"suite {name}: {why}" for name, why in failed.items()], notes, times, breaks
    say("everything, once")
    first, times["all"] = copy.asked("--all")
    faults += [f"suite {name}: NOT RUN: {one['unread']}" for name, one in first.items() if one["unread"]]
    faults += [f"suite {name}: {told(one)}" for name, one in first.items() if ask.RUN in one["red"]]
    if faults:
        return faults, notes, times, breaks
    for name, one in first.items():
        if one["red"]:
            notes.append(f"RED ALREADY {name}, before anything was broken: {', '.join(sorted(one['red'])[:10])}")
    if "before" in config:
        say("the command of before")
        copy.reset()
        got = ask.ask(copy.root, {}, ["sh", "-c", config["before"]], time.monotonic() + config["seconds"])
        times["before"] = round(got["seconds"], 1)
        if why := got["unread"] or got["red"].get(ask.RUN):
            notes.append(f"BEFORE did not end well, so its time says little: {short(why)}")
    copy.reset()
    for suite in config["suites"]:
        wrong, loose = hidden(copy, suite, first[suite["name"]], say)
        faults += wrong
        if loose:
            notes.append(f"UNSTEADY {suite['name']}: red in one run and not in another: {', '.join(sorted(loose)[:10])}")
        done = [broken(copy, suite, one, first[suite["name"]], loose, say) for one in suite["breaks"]]
        faults += [line for one in done for line in one[0]]
        breaks += [{"suite": suite["name"], **one[1]} for one in done]
        if "affected" in suite and not any(one[2] for one in done):
            faults.append(f"suite {suite['name']}: NARROWS NOTHING: no break ran fewer tests than the whole suite")
        if "affected" in suite and all(one[1]["affected"] > one[1]["all"] + 1 for one in done):  # less is noise
            notes.append(f"SLOWER {suite['name']}: at every break picking took longer than the whole suite: a cheaper \"affected\", or none")
    slow = sorted(((seconds, one["suite"], test) for one in first.values() for test, seconds in one["tests"].items()), reverse=True)[:10]
    notes += [f"SLOWEST {seconds:.2f}s {suite} {test}" for seconds, suite, test in slow]
    return faults, notes, times, breaks


def judge(project, name, held_file, say):
    """As `prove.judge`: ([notes], [lines], is it proven), with what the proof holds beside its hash as the fourth."""
    if held_file:
        raise Unlooked("a test tool takes no held cases: its breaks judge it")
    if not os.path.isfile(os.path.join(project.home, "run")):
        raise Unlooked(f"no guard stands at {project.home}: run `project_tools place`")
    try:
        config, tool = wanted.fit(project, name)
        found, faults = project.files_hash(name), wanted.faults(project, config)
    except Unlooked:
        raise
    except Refused as error:
        return [], [str(error)], False, None
    if faults:
        return [], faults, False, None
    with tempfile.TemporaryDirectory(prefix="flights-tool-", dir=elsewhere({project.root, project.main})) as top:
        copy = Copy(project, name, config, tool, os.path.realpath(top))
        # what each selection rests on, as the copy took it: an edit made while the proof ran stays a change
        rests = {one["name"]: change.rests(copy.root, one) for one in config["suites"] if "affected" in one}
        faults, notes, times, breaks = measured(copy, say)
    if faults:
        return notes, faults, False, None
    if project.files_hash(name) != found:
        raise Unlooked("its files changed while it was proven: prove it again")
    lines = [f"TIME {times['before']}s the command of before"] if "before" in times else []
    lines += [f"TIME {times['all']}s everything"]
    lines += [f"TIME {one['file']} broken in {one['suite']}: " + (f"{one['affected']}s its change ({one['picked']} of {one['tests']} tests), " if "affected" in one
              else "") + f"{one['one']}s its one test, {one['all']}s its whole suite" for one in breaks]
    return notes, [*lines, f"PROVEN {len(config['suites'])} suites, {len(breaks)} breaks"], True, {"rests": rests, "breaks": breaks, "times": times}
