"""One command of a suite run: which tests ran, which are red, or why nothing can be said. What a run says is read from its JUnit report,
never from its text."""
import contextlib
import fcntl
import hashlib
import os
import shutil
import signal
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ElementTree

from . import guard

WHOLE, RUN = "(the whole suite)", "(its run)"  # what stands for the tests of a suite without a report; a red no test owns
MOST_LINES = 40  # of a run that failed without a red test
GROUPS, HALF = set(), set()  # the process groups that run now; the folders that are half made while they do
STARTING, DUE = [], []  # the starts whose group is not in GROUPS yet; a stop that waits for them


def report(path, root):
    """({test: seconds}, {red test: what it said}) of a JUnit report, a file or a folder of them; ValueError when it cannot be read.
    A test is called by its file too where the report has it: two files may hold tests of one name."""
    files = [os.path.join(place, one) for place, _, names in os.walk(path) for one in names if one.endswith(".xml")] if os.path.isdir(path) else [path]
    tests, red = {}, {}
    for file in files:
        try:
            cases = list(ElementTree.parse(file).iter("testcase"))
        except (OSError, ElementTree.ParseError) as error:
            raise ValueError(f"its report cannot be read: {getattr(error, 'strerror', None) or error}") from None
        for case in cases:
            if case.find("skipped") is not None:
                continue
            name = " ".join(filter(None, (case.get("file", "").removeprefix(root + "/"), case.get("classname"), case.get("name"))))
            tests.setdefault(name, 0)
            with contextlib.suppress(ValueError):
                tests[name] += float((case.get("time") or "0").replace(",", ""))
            for bad in [*case.iter("failure"), *case.iter("error")]:
                red[name] = "\n".join(filter(None, (red.get(name), bad.get("message"), bad.text)))
    return tests, red


def filled(command, root, cwd, at, file="", name="", files=()):
    """The command with its marks filled, paths as seen from `cwd`."""
    here, argv = os.path.relpath(os.path.join(root, file), cwd), []
    for part in command:
        if part == "{files}":
            argv += [os.path.relpath(os.path.join(root, one), cwd) for one in files]
            continue
        for mark, value in (("{report}", at), ("{file}", here), ("{dir}", "./" + os.path.dirname(here)), ("{name}", name)):
            part = part.replace(mark, value)
        argv.append(part)
    return argv


def ask(root, suite, command, end, **marks):
    """{tests, red, unread: why nothing can be said, or None, seconds} of a command of the suite."""
    began, cwd, got = time.monotonic(), os.path.join(root, suite.get("cwd", "")), {"tests": {}, "red": {}, "unread": None, "seconds": 0}
    with tempfile.TemporaryDirectory(prefix="flights-suite-") as folder, tempfile.TemporaryFile() as out:
        HALF.add(folder)
        at = os.path.join(folder, "report.xml")
        argv = filled(command, root, cwd, at, **marks)
        child, fault = None, "the run was stopped"
        STARTING.append(folder)
        try:
            if not DUE:
                child = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
                GROUPS.add(child.pid)
        except (OSError, ValueError) as error:
            fault = getattr(error, "strerror", None) or error
        finally:
            STARTING.pop()
        if DUE and not STARTING:
            clean()
        if child is None:
            HALF.discard(folder)
            return {**got, "unread": f"{argv[0]} could not start: {fault}"}
        try:
            code = child.wait(max(0.1, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            code, got["unread"] = None, f"{argv[0]} was stopped: the time for all suites was over"
        finally:
            guard.signalled(child.pid, signal.SIGKILL)
            child.wait()
            GROUPS.discard(child.pid)
            HALF.discard(folder)
        got["seconds"] = round(time.monotonic() - began, 2)
        if code is not None:
            why, got["tests"] = None, {WHOLE: got["seconds"]}
            if any("{report}" in part for part in command):
                try:
                    got["tests"], got["red"] = report(at, root)
                    why = None if got["tests"] else "it ran no test"
                except ValueError as error:
                    why, got["tests"] = str(error), {}
            if code and not got["red"]:
                out.seek(max(0, out.seek(0, os.SEEK_END) - 20_000))
                said = "\n".join(out.read().decode("utf-8", "replace").splitlines()[-MOST_LINES:])
                got["red"] = {RUN: f"{argv[0]} ended with exit {code}{f', {why}' if why else ''}\n{said}"}
                got["tests"] = got["tests"] or {RUN: got["seconds"]}
            else:
                got["unread"] = why
    return got


def prepare(project, lock, root, suites, end):
    """{suite name: why its setup failed}; a setup that two suites share, or two runs in one checkout, happens once. A mark in the
    project's state stands while one runs: what a killed run half made is made again."""
    failed = {}
    suites = [one for one in suites if one.get("setup")]
    if not suites:
        return failed
    with open(lock, "rb") as held:
        while True:
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    return {one["name"]: "its setup failed: another run held the setup until the time for all suites was over" for one in suites}
                time.sleep(0.05)
        for suite in suites:
            setup = suite["setup"]
            made = os.path.join(root, setup["makes"])
            mark = os.path.join(project.state, "setup-" + hashlib.sha256(made.encode()).hexdigest()[:16])
            if os.path.lexists(made) and not os.path.exists(mark):
                continue
            remove(made)
            project.keep(mark, "", "the mark of this setup")
            HALF.add(made)
            got = ask(root, suite, setup["run"], end)
            why = got["unread"] or got["red"].get(RUN) or (None if os.path.lexists(made) else f"it made no {setup['makes']}")
            if why:  # what it half made would pass for ready at the next run
                remove(made)
                failed[suite["name"]] = f"its setup failed: {guard.short(why)}"
            with contextlib.suppress(OSError):
                os.unlink(mark)
            HALF.discard(made)
    return failed


def remove(path):
    """A folder, a file or a link."""
    shutil.rmtree(path, ignore_errors=True)
    with contextlib.suppress(OSError):
        os.unlink(path)


def carry(root, job, end):
    """A job's outcome. What a selection says counts only when it ran a test and every red is a test's own."""
    suite, ways, why = job
    spent = 0
    for how, command, marks in ways:
        got = ask(root, suite, command, end, **marks)
        spent += got["seconds"]
        if how != "picked" or not got["unread"] and RUN not in got["red"]:
            break
        why = f"its selection gave no answer: {guard.short(got['unread'] or got['red'][RUN])}"
    return {"suite": suite["name"], "how": how, "why": why, **got, "seconds": round(spent, 2)}


def stopped(*_):
    """A stopped run leaves no process and nothing half made behind."""
    DUE.append(True)
    if not STARTING:  # else the start that is under way ends the run, once its group is known
        clean()


def clean():
    for group in list(GROUPS):
        guard.signalled(group, signal.SIGKILL)
    for path in list(HALF):
        shutil.rmtree(path, ignore_errors=True)
    os._exit(143)
