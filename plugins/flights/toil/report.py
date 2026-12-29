"""`report ROOT`: per tool its uses, refusals and seconds; per agent type the median run before and after the first tool."""
from __future__ import annotations

import json
import os
import statistics
import time
from collections import Counter

from flight_log.transcript import parse_ms
from project_home import folder, tracked

from . import survey
from .study import shorten, usd

# A tool none of this many latest flights used is named UNUSED, once that many have started since it was built.
FLIGHTS = 10


def built_ms(text) -> int | None:
    try:
        return int(time.mktime(time.strptime(str(text), "%Y%m%d-%H%M")) * 1000)
    except (ValueError, OverflowError):
        return None


def tools(root: str, gaps: list[str]) -> dict[str, int | None]:
    """{tool: when it was built, None when its tool.json does not say}."""
    at = os.path.join(tracked(root), "tools")
    try:
        names = sorted(name for name in os.listdir(at) if os.path.isdir(os.path.join(at, name)))
    except FileNotFoundError:
        return {}
    out = {}
    for name in names:
        try:
            with open(os.path.join(at, name, "tool.json"), encoding="utf-8") as handle:
                out[name] = built_ms(json.load(handle)["built"])
        except (OSError, ValueError, KeyError, TypeError) as error:
            out[name] = None
            gaps.append(f"tool {name}: its tool.json cannot be read ({type(error).__name__})")
        else:
            if out[name] is None:
                gaps.append(f"tool {name}: \"built\" is no date like 20261224-1530")
    return out


def uses(root: str, gaps: list[str]) -> list[dict]:
    path = os.path.join(folder(root), "state", "uses.jsonl")
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().split("\n")
    except FileNotFoundError:
        gaps.append("no use was ever recorded: state/uses.jsonl is not there")
        return []
    out, bad = [], 0
    for line in filter(str.strip, lines):
        try:
            row = json.loads(line)
            ms = parse_ms(row["time"])
            if ms is None:
                raise ValueError("no time")
            out.append({"tool": str(row["tool"]), "ms": ms, "seconds": float(row.get("seconds") or 0),
                        "refused": str(row["refused"] or "")})
        except (ValueError, KeyError, TypeError, AttributeError):
            bad += 1
    if bad:
        gaps.append(f"state/uses.jsonl: {bad} lines unreadable, so not counted")
    return out


def middle(runs: list[dict]) -> str:
    if not runs:
        return "0 runs"
    return (f"{len(runs)} runs, median {usd(statistics.median(run['usd'] for run in runs))}, "
            f"{statistics.median(run['minutes'] for run in runs):.1f} min")


def run(root: str, since: tuple[int, str]) -> int:
    env = dict(os.environ)
    home = env.get("HOME") or ""
    gaps: list[str] = []
    made, used = tools(root, gaps), uses(root, gaps)
    runs, unreadable, unseen, _ = survey.found(env, root, time.time() - since[0])
    gaps += [shorten(line, home) for line in unseen]
    if unreadable:
        gaps.append(f"unreadable {len(unreadable)} runs: " + ", ".join(shorten(line, home) for line in unreadable))
    starts: dict[str, int] = {}
    for one in runs:
        if one["flight"]:
            starts[one["flight"]] = min(one["start_ms"], starts.get(one["flight"], one["start_ms"]))
    latest = sorted(starts.values(), reverse=True)
    out = []
    for name in sorted(set(made) | {row["tool"] for row in used}):
        mine = [row for row in used if row["tool"] == name]
        refused = Counter(row["refused"] for row in mine if row["refused"])
        built = made.get(name)
        unused = (built is not None and len([at for at in latest if at >= built]) >= FLIGHTS
                  and not any(row["ms"] >= latest[FLIGHTS - 1] for row in mine))
        out.append(f"TOOL {name}: {len(mine)} uses, {sum(refused.values())} refused, {sum(row['seconds'] for row in mine):.0f}s"
                   + (" UNUSED" if unused else "") + ("" if name in made else " (no such tool in this checkout)"))
        out += [f"  refused {count}: {' '.join(shorten(why, home).split())[:200]}" for why, count in refused.most_common()]
    if not made:
        out.append("no project tool yet")
    first = min((at for at in made.values() if at is not None), default=None)
    priced = [one for one in runs if one["calls"] and not one["unpriced"]]
    if len(priced) < len(runs):
        gaps.append(f"{len(runs) - len(priced)} runs without a price or a request, left out of the medians")
    for kind in sorted({one["type"] for one in priced}):
        own = [one for one in priced if one["type"] == kind]
        if first is None:
            out.append(f"AGENT {kind}: {middle(own)}")
        else:
            out.append(f"AGENT {kind}: before {middle([one for one in own if one['start_ms'] < first])} · "
                       f"after {middle([one for one in own if one['start_ms'] >= first])}")
    if not runs:
        out.append(f"no run of this project since {since[1]}")
    print("\n".join(out + gaps))
    return 0
