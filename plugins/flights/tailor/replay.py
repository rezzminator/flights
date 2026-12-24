"""`replay ROOT LANE ARM`: the lane's jobs done again by one arm, each in a private copy of the project (prepare.py) in a sandbox
(sandbox.py): an agent through the relay chat (relay.py), an arm with an executable `run` as that script, without a model or the
network. The lane's check then judges the copy. A run that ends in an error (the API, a limit, a check that broke) says nothing
about the arm: it is no fail, and the next call does it again, unless it is paid for and only its price is missing.
"""

from __future__ import annotations

import contextlib
import json
import os
import shlex
from concurrent.futures import ThreadPoolExecutor

from codebase_map.cache import write_file
from flight_log import view

from . import cache, lane as lanes, prepare, quiet, relay, results, sandbox, space
from .arm import ARM, JOB, agent, check, last_line, script, view_of, within
from .lane import LaneError

def one(lane, arm: str, number: int, job: dict, parts: dict) -> dict:
    """Does one job and writes its result.json, whatever comes of it."""
    run = results.run_folder(lane, arm, number, job["id"])
    done, short = {**results.spent([]), "answer": ""}, {}
    try:
        _, short = make(lane, arm, job, run)
        done = (script if is_script(lane, arm) else agent)(lane, arm, job, run)
        if "outcome" not in done:
            done["outcome"], done["why"] = check(lane, job, run, done["answer"])
    except (ValueError, OSError) as error:
        done.update(outcome="error", why=str(error))
    with open(os.path.join(run, "return.md"), "w", encoding="utf-8", errors="replace") as handle:
        handle.write(done.pop("answer"))
    held = {"job": job["id"], "set": number, **done, **short, "parts": parts}
    write_file(os.path.join(run, "result.json"), json.dumps(held, indent=1, ensure_ascii=False) + "\n")
    if held["outcome"] == "pass":  # what a failed practice run changed is read by whoever mends the arm
        space.remove(os.path.join(run, "changed"))
        with contextlib.suppress(FileNotFoundError):  # a held run has none
            os.unlink(os.path.join(run, "changed.txt"))
    space.clear(run)
    return held


def make(lane, arm: str, job: dict, run: str) -> tuple[list[str], dict]:
    """An empty run folder with the job's copy and its /tmp; the submodules that stay empty, and what of /tmp is not all there:
    `unread`, a count, and `left_out`, the folders over sandbox.NAMED."""
    space.remove(run)
    os.makedirs(run, mode=0o700)
    missing = prepare.copy(lane, job, arm, run)
    with open(os.path.join(lane.state, "jobs", job["id"], "brief.md"), encoding="utf-8", errors="replace") as handle:
        unread, over = sandbox.give_tmp(handle.read(), lane.root, run)
    for name in ("cache", "state", "logs", "gh"):
        os.makedirs(os.path.join(run, "tmp", "tailor", name))
    return missing, {**({"unread": unread} if unread else {}), **({"left_out": over} if over else {})}


def is_script(lane, arm: str) -> bool:
    return arm != "standard" and os.access(os.path.join(lane.arm(arm), "run"), os.X_OK)


def dry(lane, arm: str, number: int, job: dict) -> str:
    """Prepares a run, proves the sandbox starts around it, and says what would run."""
    run = results.run_folder(lane, arm, number, job["id"])
    missing, short = make(lane, arm, job, run)
    if is_script(lane, arm):
        command, mounts = [f"{ARM}/run", JOB], [*view_of(lane, job, run, ""), "--ro-bind", lane.arm(arm), ARM]
    else:
        command, mounts = relay.call(lane, arm, job, run), [*sandbox.config(run), *quiet.mounts(lane, job, run)]
    whole = sandbox.around(lane, run, mounts, is_online=not is_script(lane, arm))
    try:
        code, _, err = within([*whole, "true"], 60)
    finally:
        space.remove(os.path.join(run, "config"))
    if code:
        raise LaneError(f"the sandbox does not start: {last_line(err)}")
    empty = f"\n  submodules left empty: {', '.join(missing)}" if missing else ""
    empty += f"\n  left out of /tmp, unreadable: {short['unread']}" if "unread" in short else ""
    empty += "".join(f"\n  left out of /tmp, over {sandbox.NAMED // 2 ** 20} MiB: {place}" for place in short.get("left_out", ()))
    return f"set {number}  {job['id']}  prepared {os.path.join(run, 'tree')}{empty}\n  {shlex.join([*whole, *command])}"


def due(lane, arm: str, group: str, sets: int, only: list[str] | None, parts: dict) -> tuple[list, int]:
    """([(set, job)] still to do, how many have a result that stands)."""
    jobs = results.jobs(lane, group)
    if only is not None:
        unknown = sorted(set(only) - {job["id"] for job in jobs})
        if unknown:
            raise LaneError(f"no {group} job is called {', '.join(unknown)}")
        jobs = [job for job in jobs if job["id"] in only]
    if not jobs:
        raise LaneError(f"the lane has no {group} jobs: run `jobs` first")
    todo, stand = [], 0
    for number in range(1, sets + 1):
        for job in jobs:
            held = results.result(lane, arm, number, job["id"], parts)
            if held and (held["outcome"] != "error" or held.get("paid")):
                stand += 1
            else:
                todo.append((number, job))
    return todo, stand


def line(lane, arm: str, job: dict, held: dict) -> str:
    price = view.usd(held["usd"] or 0.0, int(held["usd"] is None))
    # What the check says of a held job would tell its content.
    why = "" if job["group"] == "held" and held["outcome"] == "fail" else held["why"]
    where = results.run_folder(lane, arm, held["set"], job["id"]) if job["group"] == "practice" and held["outcome"] != "pass" else ""
    return "  ".join(filter(None, (f"set {held['set']}", job["id"], held["outcome"], price, f"{held['minutes']:.1f} min", why, where)))


def preview(lane, arm: str, todo: list) -> None:
    """A dry run's report: the first run prepared, every other job named without a copy of its own."""
    number, first = todo[0]
    print(dry(lane, arm, number, first), flush=True)
    rest = {}
    for number, job in todo[1:]:
        if job["id"] != first["id"]:
            rest.setdefault(job["id"], []).append(str(number))
    for name, sets in rest.items():
        print(f"{name}  not prepared, sets {', '.join(sets)}")
    if todo[1:]:
        print(f"not prepared: {len(todo) - 1} of {len(todo)} runs")


def run(root: str, name: str, arm: str, group: str, sets: int, only: list[str] | None, at_once: int, is_dry: bool) -> int:
    lane = lanes.load(root, name)
    if arm != "standard" and not (lanes.NAME.fullmatch(arm) and os.path.isdir(lane.arm(arm))):
        raise LaneError(f"the lane has no arm {arm}: {lane.arm(arm)} is not there")
    if arm != "standard" and not is_script(lane, arm) and not lanes.files_in(os.path.join(lane.arm(arm), "tree")):
        raise LaneError(f"the arm {arm} has neither an executable `run` nor a file under `tree/`")
    if not os.access(lane.check, os.X_OK) and not is_dry:
        raise LaneError(f"{lane.check} is missing or not executable")
    sandbox.program()
    parts = None if is_dry and not os.access(lane.check, os.X_OK) else lane.parts(arm)
    with space.alone(lane):
        todo, stand = due(lane, arm, group, sets, only, parts)
        if todo:
            copied = todo[:1] if is_dry else todo  # a dry run prepares its first run alone
            space.room(lane, [job for _, job in copied], min(at_once, len(copied)))
            cache.build(lane, [job for _, job in copied])
        return measure(lane, arm, group, todo, stand, parts, at_once, is_dry)


def measure(lane, arm: str, group: str, todo: list, stand: int, parts: dict, at_once: int, is_dry: bool) -> int:
    """Does what is due and reports it."""
    if stand:
        print(f"{stand} have a result that stands", flush=True)
    if is_dry:
        if todo:
            preview(lane, arm, todo)
        return 0
    said = []
    with ThreadPoolExecutor(max_workers=at_once) as pool:
        for (number, job), held in zip(todo, pool.map(lambda item: one(lane, arm, *item, parts), todo)):
            print(line(lane, arm, job, held), flush=True)
            said.append(held)
    count = {word: sum(held["outcome"] == word for held in said) for word in ("pass", "fail", "error")}
    print(f"{lane.name} {arm}, {group}: {count['pass']} pass, {count['fail']} fail, {count['error']} error, "
          f"{view.usd(sum(held['usd'] or 0.0 for held in said), sum(held['usd'] is None for held in said))}")
    return 1 if count["error"] else 0
