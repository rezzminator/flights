"""`jobs ROOT LANE`: the lane's past runs, each cut into a job that can be done again: the brief, the state of the files the
run started from and the result it reached. A run whose start cannot be rebuilt is counted with its reason, never dropped
in silence.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256

from codebase_map.cache import cache_dir
from codebase_map.command import Unavailable
from flight_log import Reader, flights, read_meta, view

from . import agent_run, lane as lanes, mine, results, rewind
from .lane import LaneError
from .rewind import NotRewound

SHOWN = 4  # targets printed of one job; job.json holds all


def job_id(agent_id: str) -> str:
    return sha256(agent_id.encode()).hexdigest()[:12]


def write(folder: str, job: dict, brief: str, before: dict, after: dict) -> None:
    """A job folder, whole or not at all."""
    os.makedirs(os.path.dirname(folder), mode=0o700, exist_ok=True)
    made = tempfile.mkdtemp(dir=os.path.dirname(folder), prefix=".building-")
    try:
        files = {"job.json": json.dumps(job, indent=1, ensure_ascii=False).encode() + b"\n", "brief.md": brief.encode("utf-8", "surrogatepass"),
                 **{os.path.join("before", path): data for path, data in before.items()},
                 **{os.path.join("after", path): data for path, data in after.items()}}
        for name, data in files.items():
            os.makedirs(os.path.dirname(os.path.join(made, name)), exist_ok=True)
            with open(os.path.join(made, name), "wb") as handle:
                handle.write(data)
        shutil.rmtree(folder, ignore_errors=True)
        os.rename(made, folder)
    except BaseException:
        shutil.rmtree(made, ignore_errors=True)
        raise


def cut(lane, run, agent: str, into: str) -> dict:
    """Rewinds one run and writes its job folder into `into`; its job.json. NotRewound says why it cannot."""
    if run.ended != agent_run.DONE:
        raise NotRewound("it ended without an answer")
    job, before, after = (rewind.edit_job if lane.settings["rewind"] == "edit" else rewind.commit_job)(lane.root, run)
    definition = lanes.agent_file(lane.root, lane.settings["standard"])
    if definition and os.path.relpath(os.path.realpath(definition), lane.root) in job["targets"]:
        raise NotRewound("it changed the standard agent's own definition")
    name, cost = job_id(run.agent_id), results.spent(run.files)
    job = {"id": name, "group": "practice" if int(name, 16) % 2 == 0 else "held", "agent": agent, "model": cost["model"], "usd": cost["usd"],
           "minutes": round((run.end_ms - run.start_ms) / 60000, 3),
           "start": datetime.fromtimestamp(run.start_ms / 1000, timezone.utc).isoformat(timespec="seconds"), "rewind": lane.settings["rewind"], **job}
    if len(job["targets"]) <= lane.settings["select"].get("most_files", len(job["targets"])):
        write(os.path.join(into, name), job, run.brief, before, after)
    return job


def selected(lane):
    """Each run the lane selects by its agent, date and brief; None for one whose transcript cannot be read."""
    select, env = lane.settings["select"], dict(os.environ)
    since = datetime.fromisoformat(select.get("since", "1970-01-02")).replace(tzinfo=timezone.utc).timestamp()
    dirs, read = mine.project_dirs(lane.root), Reader(cache_dir(env, "flight-log"), env)
    for path, meta_path in mine.transcripts(flights.projects_dir(env), dirs, since):
        if (read_meta(meta_path) or {}).get("agentType") != select["agent"]:
            continue
        summary = read(path)
        if summary is None:  # its brief is unknown, so it is counted, selected or not
            yield None
            continue
        if not summary["cwd"] or not mine.inside(os.path.realpath(summary["cwd"]), dirs) or (summary["first_ms"] or 0) < since * 1000:
            continue
        run = agent_run.read(path)
        if re.search(select.get("match") or "", run.brief) and not (select.get("skip") and re.search(select["skip"], run.brief)):
            yield run


def run(root: str, name: str) -> int:
    lane = lanes.load(root, name)
    agent, most = lane.settings["select"]["agent"], lane.settings["select"].get("most_files")
    kept, why, larger = [], Counter(), 0
    folder = os.path.join(lane.state, "jobs")
    fresh = folder + ".new"  # the new set stands beside the old one until it is whole: a cut that dies leaves no mix of both
    shutil.rmtree(fresh, ignore_errors=True)
    os.makedirs(fresh, mode=0o700)
    try:
        for one in selected(lane):
            if one is None:
                why["its transcript is gone or cannot be read"] += 1
                continue
            try:
                job = cut(lane, one, agent, fresh)
            except (NotRewound, LaneError) as error:
                why[str(error)] += 1
                continue
            if most and len(job["targets"]) > most:
                larger += 1
            else:
                kept.append(job)
    except Unavailable as error:
        raise LaneError(str(error)) from None
    cap = lane.settings["select"].get("most_held")
    over = set(sorted(job["id"] for job in kept if job["group"] == "held")[cap:]) if cap else set()  # an id is a hash: the pick is blind
    kept = [job for job in kept if job["id"] not in over]
    for name in over:
        shutil.rmtree(os.path.join(fresh, name), ignore_errors=True)  # one over `most_files` was never written
    shutil.rmtree(folder, ignore_errors=True)
    os.rename(fresh, folder)
    practice = [job for job in kept if job["group"] == "practice"]
    print(f"{lane.name}: {len(kept)} jobs, {len(practice)} practice and {len(kept) - len(practice)} held")
    for job in sorted(practice, key=lambda job: job["start"]):
        price = view.usd(job["usd"] or 0.0, int(job["usd"] is None))
        print(f"{job['id']}  {price}  {os.path.join(folder, job['id'], 'brief.md')}  {' '.join(job['targets'][:SHOWN])}"
              + (f" and {len(job['targets']) - SHOWN} more" if len(job["targets"]) > SHOWN else ""))
    if larger:
        print(f"left out: {larger} that changed more than {most} file{'s' if most > 1 else ''}")
    if over:
        print(f"left out: {len(over)} held jobs above the cap of {cap}")
    if why:
        print(f"not rewound: {sum(why.values())}")
        for reason, count in sorted(why.items(), key=lambda item: (-item[1], item[0])):
            print(f"  {count}  {reason}")
    return 0
