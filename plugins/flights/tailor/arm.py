"""One arm at work on a prepared copy, and the lane's check on what it left: the command each runs in the sandbox."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time

from . import quiet, relay, sandbox, space

JOB, CHECK, ARM = f"{sandbox.SHARED}/job", f"{sandbox.SHARED}/check", f"{sandbox.SHARED}/arm"


def last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1][:300] if lines else ""


def within(argv: list[str], seconds: float) -> tuple[int | None, str, str]:
    """(exit code, stdout, stderr) of a command; None for one stopped at its time, everything it started with it."""
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=sandbox.environment(),
                          start_new_session=True) as child:
        try:
            out, err = child.communicate(timeout=seconds)
            code = child.returncode
        except BaseException as error:
            os.killpg(child.pid, signal.SIGKILL)
            out, err = child.communicate()
            if not isinstance(error, subprocess.TimeoutExpired):
                raise
            code = None
    return code, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def view_of(lane, job: dict, run: str, answer: str) -> list[str]:
    """The job's folder as a check sees it, the arm's last message in it; the mount that shows it."""
    folder = os.path.join(run, "job")
    space.remove(folder)
    shutil.copytree(os.path.join(lane.state, "jobs", job["id"]), folder)
    with open(os.path.join(folder, "return.md"), "w", encoding="utf-8", errors="replace") as handle:
        handle.write(answer)
    return ["--ro-bind", folder, JOB]


def check(lane, job: dict, run: str, answer: str) -> tuple[str, str]:
    """(outcome, why) by the lane's check."""
    mounts = [*view_of(lane, job, run, answer), "--ro-bind", lane.check, CHECK]
    code, out, err = within([*sandbox.around(lane, run, mounts, is_online=False), CHECK, JOB, lane.root], lane.settings["check_seconds"])
    with open(os.path.join(run, "check.txt"), "w", encoding="utf-8") as handle:
        handle.write(out + err)
    if code in (0, 1):
        return ("pass", "") if code == 0 else ("fail", last_line(out) or last_line(err) or "the check gave no reason")
    return "error", (f"the check ran past {lane.settings['check_seconds']}s" if code is None else f"the check broke (exit {code}): {last_line(err) or last_line(out)}")


def script(lane, arm: str, job: dict, run: str) -> dict:
    """One job by an arm that is a script; what it prints is its answer."""
    mounts = [*view_of(lane, job, run, ""), "--ro-bind", lane.arm(arm), ARM]
    began = time.monotonic()
    with space.changes(run, job["group"] == "practice"):
        code, out, err = within([*sandbox.around(lane, run, mounts, is_online=False), f"{ARM}/run", JOB], lane.settings["run_seconds"])
    done = {"usd": 0.0, "requests": 0, "model": "script", "unpriced": [], "minutes": round((time.monotonic() - began) / 60, 3), "answer": out}
    if code is None:
        return {**done, "outcome": "fail", "why": f"it ran past {lane.settings['run_seconds']}s"}
    if code:
        return {**done, "outcome": "fail", "why": f"the script ended with exit {code}: {last_line(err) or last_line(out)}"}
    return done


def agent(lane, arm: str, job: dict, run: str) -> dict:
    """One job by an agent, through the relay."""
    command = relay.call(lane, arm, job, run)
    try:
        mounts = [*sandbox.config(run), *quiet.mounts(lane, job, run)]
        with space.changes(run, job["group"] == "practice"):
            code, out, err = within([*sandbox.around(lane, run, mounts, is_online=True), *command], lane.settings["run_seconds"])
    finally:
        projects = os.path.join(run, "config", "projects")
        if os.path.isdir(projects):
            os.rename(projects, os.path.join(run, "transcripts"))
        space.remove(os.path.join(run, "config"))  # it held the login
    with open(os.path.join(run, "relay.txt"), "w", encoding="utf-8") as handle:
        handle.write(out + err)
    try:
        said = str(json.loads(out)["result"])[:300]
    except (ValueError, KeyError, TypeError):
        said = last_line(err) or last_line(out) or (f"exit {code}" if code else "")
    done = relay.outcome(os.path.join(run, "transcripts"), lane.settings["standard"], said)
    why = done.pop("why")
    if code is None and done["requests"] and not (why or "").startswith("API error"):
        return {**done, "outcome": "fail", "why": f"it ran past {lane.settings['run_seconds']}s"}
    return {**done, "outcome": "error", "why": why} if why else done
