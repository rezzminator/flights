"""What `jobs` cut and `replay` measured, read back: the one door `replay`, `verdict` and `status` ask.

`{state}/jobs/{id}/job.json` is a job, `{state}/runs/{arm}/{set}/{id}/result.json` a run. A result stands only while what it
rests on does (Lane.parts: lane.json, the check, the arm, the standard agent's definition); one that no longer stands is left out.
"""

from __future__ import annotations

import json
import os

from flight_log import flights, transcript

from .lane import Lane, LaneError

KEYS = ("job", "set", "outcome", "usd", "minutes", "requests", "model", "why")


def read(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            held = json.load(handle)
    except (OSError, ValueError) as error:
        raise LaneError(f"{path} cannot be read: {error}") from None
    if not isinstance(held, dict):
        raise LaneError(f"{path} is not a JSON object")
    return held


def _listed(folder: str) -> list[str]:
    try:
        return sorted(name for name in os.listdir(folder) if not name.startswith("."))
    except FileNotFoundError:
        return []


def jobs(lane: Lane, group: str | None = None) -> list[dict]:
    """The lane's jobs, by id; one group's alone when it is named (`practice` or `held`)."""
    folder = os.path.join(lane.state, "jobs")
    found = [read(os.path.join(folder, name, "job.json")) for name in _listed(folder)]
    return [job for job in found if group in (None, job["group"])]


def run_folder(lane: Lane, arm: str, number: int, job: str) -> str:
    return os.path.join(lane.state, "runs", arm, str(number), job)


def agent_files(session: str) -> list[str]:
    """The transcripts of every sub-agent below a session's folder."""
    return sorted(os.path.join(at, name) for at, _, names in os.walk(session) for name in names
                  if name.startswith("agent-") and name.endswith(".jsonl"))


def spent(paths: list[str]) -> dict:
    """What transcripts cost together: usd (None when a call has no price), requests, minutes, model (the first one's), unpriced
    (the models without a price)."""
    usd, requests, first, last, model, unpriced = 0.0, 0, None, None, "", set()
    for path in paths:
        with open(path, "rb") as handle:
            summary = transcript.summarize(handle)
        _, cost, holes = flights.cost(summary)
        usd += cost
        requests += len(summary["calls"])
        if holes:
            unpriced |= {call[1] for call in summary["calls"] if flights.priced([call])[2]} or {"a reading tool's model"}
        model = model or flights.model_of(summary)
        if summary["first_ms"] is not None:
            first = min(first or summary["first_ms"], summary["first_ms"])
            last = max(last or summary["last_ms"], summary["last_ms"])
    return {"usd": None if unpriced else round(usd, 6), "requests": requests, "model": model, "unpriced": sorted(unpriced),
            "minutes": round((last - first) / 60000, 3) if first is not None else 0.0}


def result(lane: Lane, arm: str, number: int, job: str, parts: dict | None) -> dict | None:
    """One run's result, None when there is none or it no longer stands; `parts` None asks only whether there is one. A run is
    priced again from its kept transcripts, so that every run stands at today's prices and a price added needs no new run."""
    folder = run_folder(lane, arm, number, job)
    path = os.path.join(folder, "result.json")
    if not os.path.isfile(path):
        return None
    held = read(path)
    if parts is not None and held.get("parts") != parts:
        return None
    if held["outcome"] == "error":
        return held
    files = agent_files(os.path.join(folder, "transcripts"))
    if files:
        again = spent(files)
        if again["usd"] is None:
            return {**held, "outcome": "error", "why": f"no price for {', '.join(again['unpriced'])} in flight_log/price.py", "paid": True}
        held["usd"] = again["usd"]
    elif held["usd"] is None:
        return {**held, "outcome": "error", "why": "no price: the run's transcripts are gone", "paid": True}
    return held


def results(lane: Lane, arm: str) -> list[dict]:
    """Every result of an arm that stands, by set and job; `set` counts from 1."""
    parts, out = lane.parts(arm), []
    folder = os.path.join(lane.state, "runs", arm)
    for number in sorted(int(name) for name in _listed(folder) if name.isdigit()):
        for job in _listed(os.path.join(folder, str(number))):
            held = result(lane, arm, number, job, parts)
            if held:
                out.append({key: held[key] for key in KEYS})
    return out
