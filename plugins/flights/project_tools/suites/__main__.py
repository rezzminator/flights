"""This project's tests, the fast way; `run {this folder's name}`, the guard beside `tools`, calls it.
  test [--base REV]        what the change since the base branch needs, uncommitted work too
  test PATH[::NAME] ...    these test files, or one test of a file
  test --all [SUITE ...]   everything, or these suites whole
What the project's suites are stands in suites.json. A selection that could not be worked out runs its whole suite, and says why.
Written by `project_tools prove` of the flights plugin: an edit here is lost. `--record FILE` is for `prove`."""
import concurrent.futures
import json
import os
import re
import signal
import sys
import time

HERE = sys.path[0] = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

from suites import ask, change, guard  # noqa: E402

MOST_TOLD, SLOWEST = 5, 5  # red tests whose words are shown; slowest tests named after --all


def slowest(done):
    return sorted(((seconds, one["suite"], name) for one in done for name, seconds in one["tests"].items()), reverse=True)[:SLOWEST]


def tell(done, is_all):
    for one in done:
        count = "tests not counted" if ask.WHOLE in one["tests"] else f"{len(one['tests'])} tests"
        told = f"{one['suite']}: {count}, {one['seconds']}s, {one['how']}: {one['why']}"
        print(f"LEFT OUT {one['suite']}: {one['why']}" if one["how"] == "none" else f"NOT RUN {one['suite']}: {one['unread']}" if one["unread"]
              else f"RED {len(one['red'])} of {told}" if one["red"] else f"GREEN {told}")
    for at, (suite, name, text) in enumerate((one["suite"], name, text) for one in done for name, text in one["red"].items()):
        lines = [line for line in re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines() if line.strip()]
        print(f"RED {suite} {name}")
        if at < MOST_TOLD:
            print("\n".join(f"  | {line[:400]}" for line in lines[:ask.MOST_LINES]))
    for seconds, suite, name in slowest(done) if is_all else ():
        print(f"SLOWEST {seconds:.2f}s {suite} {name}")


def outcomes(project, jobs, end):
    """What each job came to, the suites side by side but those that must be alone."""
    root = project.root
    failed = ask.prepare(project, os.path.join(HERE, "suites.json"), root, [suite for suite, ways, _ in jobs if ways], end)
    done, waiting = [None] * len(jobs), {}
    with concurrent.futures.ThreadPoolExecutor(max(1, len(jobs))) as pool:
        for at, (suite, ways, why) in enumerate(jobs):
            blank = {"suite": suite["name"], "how": "none", "why": why, "tests": {}, "red": {}, "unread": None, "seconds": 0}
            if not ways or suite["name"] in failed:
                done[at] = {**blank, "how": "setup", "unread": failed[suite["name"]]} if ways else blank
            elif not suite.get("alone"):
                waiting[at] = pool.submit(ask.carry, root, jobs[at], end)
        for at, future in waiting.items():
            done[at] = future.result()
    return [one or ask.carry(root, job, end) for one, job in zip(done, jobs)]


def options(args):
    """({--base, --record} given, the other arguments)."""
    given = {}
    for flag in ("--base", "--record"):
        if flag in args:
            at = args.index(flag)
            given[flag] = (args[at + 1:at + 2] or [None])[0]
            args = args[:at] + args[at + 2:]
    if None in given.values() or any(one.startswith("-") and one != "--all" for one in args) or args and "--base" in given:
        raise SystemExit(__doc__)
    return given, args


def main(args):
    began, project = time.time(), guard.Project(os.path.dirname(os.path.dirname(HERE)))
    given, args = options(args)
    config, proof = guard.read(os.path.join(HERE, "suites.json"), "suites.json", True), os.path.join(HERE, "proof.json")
    proof = guard.read(proof, "proof.json", True) if os.path.isfile(proof) else {}
    end = time.monotonic() + config["seconds"]
    changed = None if args else change.Change(project.root, config, given.get("--base"))
    if changed and not changed.since and "--base" in given:
        raise SystemExit(f"no commit is common with {given['--base']}")
    if changed and changed.since and not changed.files:
        raise SystemExit(f"nothing changed since {changed.since[:12]}: name a test file, --all, or another --base")
    unknown, unclaimed = change.strangers(project, config, changed) if changed or args == ["--all"] else ([], [])
    done = outcomes(project, change.plan(project.root, config, args, changed, unknown, proof), end)
    tell(done, "--all" in args)
    if unknown and changed:
        print(f"IN NO SUITE {len(unknown)}: {', '.join(unknown[:10])}: every suite ran whole; suites.json must say who reads them")
    ran = [one for one in done if one["tests"] and not one["unread"]]
    unread = [f"{one['suite']}: {one['unread']}" for one in done if one["unread"]] + [f"{path}: a test file no suite collects" for path in unclaimed]
    is_red = any(one["red"] for one in done)
    row = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(began)), "exit": int(is_red), "seconds": round(time.time() - began, 2),
           "since": changed and changed.since, "changed": changed and len(changed.files), "unread": len(unread), "checkout": project.root,
           "suites": [{**one, "tests": None if ask.WHOLE in one["tests"] else len(one["tests"]), "red": len(one["red"]), "why": guard.short(one["why"]), "unread": bool(one["unread"])}
                      for one in done], "slowest": slowest(done)}
    project.keep(os.path.join(project.state, "tests.jsonl"), json.dumps(row, ensure_ascii=False) + "\n", "the row of this test run")
    if given.get("--record"):
        with open(given["--record"], "w", encoding="utf-8") as handle:
            json.dump({"suites": done, "unread": unread}, handle)
    if not ran and not unread:
        print("NOTHING TO TEST: only files that no suite reads changed")
    uncounted = sum(ask.WHOLE in one["tests"] for one in ran)
    print(f"COVERED {sum(len(one['tests']) for one in ran) - uncounted} tests, {len(ran)} suites"
          + (f", {uncounted} of them not counted" if uncounted else "")
          + (f", {len(changed.files)} changed files" if changed and (ran or not unread) else ""))
    print(f"UNREAD {len(unread)}: {guard.short('; '.join(unread), 1000)}" if unread else "UNREAD none")
    return int(is_red)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, ask.stopped)
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit as error:
        if isinstance(error.code, str):
            print(error.code, file=sys.stderr)
            sys.exit(2)
        raise
    except guard.Refused as error:
        print(f"it could not look: {error}", file=sys.stderr)
        sys.exit(5)
