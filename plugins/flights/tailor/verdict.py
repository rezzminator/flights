"""`verdict ROOT LANE ARM` rules on a tailored arm by its held jobs, and `status ROOT` says what still stands.

The rule, on the sums of each set (one pass of an arm over all held jobs): KEPT when the arm passes at least as many as
the standard in total and its dearest set costs less than the standard's cheapest, or when its worst set passes more
than the standard's best and its median set costs no more. Anything else is DROPPED. Fewer than 3 held jobs, fewer than
3 complete sets an arm, unequal jobs or sets, an incomplete set or an unresolved error is no ruling: the holes are
named and lane.json is left as it was.

A held job no standard run passes in any set is suspect: its rebuilt start probably lacks something the original run had,
so a careful standard refuses rightly and a careless arm passes. The rule is then applied twice, to all held jobs and to
those without the suspects, and the arm is KEPT only when both say so. Half or more of the held jobs suspect, or fewer
than 3 left without them, is no ruling.
"""

from __future__ import annotations

import math
import os
import statistics
import sys
import time

from .lane import Lane, lanes, load, save_verdict
from .results import jobs, results

STANDARD = "standard"
KEPT, DROPPED = "kept", "dropped"
LEAST_JOBS = LEAST_SETS = 3


def money(amount: float) -> str:
    """Four decimals: a near miss of the rule must not print as a tie."""
    return f"${amount:,.4f}"


def holes(held: list[str], found: dict[str, list[dict]]) -> list[str]:
    """What keeps the results from being judged; found is {arm: its results of held jobs}."""
    out = []
    if len(held) < LEAST_JOBS:
        out.append(f"{len(held)} held job{'' if len(held) == 1 else 's'}, {LEAST_JOBS} are needed")
    ran = {arm: sorted({one["job"] for one in runs}) for arm, runs in found.items()}
    if len({tuple(names) for names in ran.values()}) > 1:
        out.append("unequal jobs: " + "; ".join(f"{arm} ran {', '.join(names) or 'none'}" for arm, names in ran.items()))
    complete = {}
    for arm, runs in found.items():
        complete[arm] = 0
        for number in sorted({one["set"] for one in runs}):
            here = {one["job"]: one for one in runs if one["set"] == number}
            broken = [one for one in here.values() if one["outcome"] not in ("pass", "fail") or one["usd"] is None]
            out += [f"unresolved error: {arm} set {number} job {one['job']}: {one['why'] or one['outcome']}" for one in broken]
            lacks = [job for job in held if job not in here]
            if lacks:
                out.append(f"incomplete set: {arm} set {number} lacks {', '.join(lacks)}")
            complete[arm] += not broken and not lacks
        if complete[arm] < LEAST_SETS:
            out.append(f"{arm}: {complete[arm]} complete set{'' if complete[arm] == 1 else 's'}, {LEAST_SETS} are needed")
    if not out and len(set(complete.values())) > 1:
        out.append("unequal sets: " + ", ".join(f"{arm} has {count}" for arm, count in complete.items()))
    return out


def totals(runs: list[dict]) -> dict:
    """An arm's sets in order: each one's passes and dollars, to the micro-dollar so that a tie stays a tie."""
    sets = [[one for one in runs if one["set"] == number] for number in sorted({one["set"] for one in runs})]
    return {"passes": [sum(one["outcome"] == "pass" for one in here) for here in sets],
            "usd": [round(math.fsum(one["usd"] for one in here), 6) for here in sets],
            "model": ", ".join(sorted({one["model"] for one in runs if one["model"]}))}


def rule(standard: dict, tailored: dict) -> tuple[str, str]:
    """(kept or dropped, why) of two arms' totals."""
    passes, standards = sum(tailored["passes"]), sum(standard["passes"])
    if not passes:
        return DROPPED, "it passes nothing, and an arm with no pass is never kept"
    dearest, cheapest = max(tailored["usd"]), min(standard["usd"])
    worst, best = min(tailored["passes"]), max(standard["passes"])
    median, typical = (round(statistics.median(arm["usd"]), 6) for arm in (tailored, standard))
    if passes >= standards and dearest < cheapest:
        return KEPT, (f"it passes {passes} against the standard's {standards}, and its dearest set {money(dearest)} costs "
                      f"less than the standard's cheapest {money(cheapest)}")
    if worst > best and median <= typical:
        return KEPT, (f"its worst set passes {worst}, more than the standard's best {best}, and its median set "
                      f"{money(median)} costs no more than the standard's {money(typical)}")
    first = (f"it passes {passes} against the standard's {standards}" if passes < standards else
             f"its dearest set {money(dearest)} is not below the standard's cheapest {money(cheapest)}")
    second = (f"its worst set passes {worst}, not more than the standard's best {best}" if worst <= best else
              f"its median set {money(median)} costs more than the standard's {money(typical)}")
    return DROPPED, f"{first}, and {second}"


def suspects(held: list[str], standard: list[dict]) -> list[str]:
    """The held jobs no standard run passes in any set."""
    passed = {one["job"] for one in standard if one["outcome"] == "pass"}
    return [job for job in held if job not in passed]


def refuse(lane: str, arm: str, missing: list[str]) -> int:
    print(f"FAILED verdict: {lane}, arm {arm}, is not judged:\n" + "\n".join(f"  {hole}" for hole in missing), file=sys.stderr)
    return 1


def run(root: str, lane: str, arm: str) -> int:
    one = load(root, lane)
    if arm == STANDARD or not os.path.isdir(one.arm(arm)) or os.path.basename(arm) != arm:
        print(f"FAILED verdict: {arm!r} is no tailored arm of {lane}: {os.path.join(one.folder, 'arms')} holds them", file=sys.stderr)
        return 1
    held = sorted(job["id"] for job in jobs(one, "held"))
    found = {name: [entry for entry in results(one, name) if entry["job"] in held] for name in (STANDARD, arm)}
    missing = holes(held, found)
    if missing:
        return refuse(lane, arm, missing)
    doubted = suspects(held, found[STANDARD])
    noun, it = ("suspect", "it") if len(doubted) == 1 else ("suspects", "them")
    named, said = f"{noun} {', '.join(doubted)}", f"{noun}, no standard run passes {it}: {', '.join(doubted)}"
    if len(doubted) * 2 >= len(held) or len(held) - len(doubted) < LEAST_JOBS:
        return refuse(lane, arm, [f"{named}, which no standard run passes: {len(doubted)} of {len(held)} held jobs; half or more, "
                                  f"or fewer than {LEAST_JOBS} jobs left, is no ruling. Read the standard's failed runs, skip in "
                                  "lane.json the briefs whose rebuilt start lacks what they need, and study new unseen jobs"])
    standard, tailored = totals(found[STANDARD]), totals(found[arm])
    result, reason = rule(standard, tailored)
    if doubted:
        without = {name: totals([entry for entry in runs if entry["job"] not in doubted]) for name, runs in found.items()}
        second, why = rule(without[STANDARD], without[arm])
        if result == DROPPED:
            reason += f"; {said}"
        elif second == DROPPED:
            result, reason = DROPPED, f"without the {named}, which no standard run passes, {why}"
        else:
            reason += f"; kept without the {named}, which no standard run passes, too"
    save_verdict(one, {"result": result, "arm": arm, "date": time.strftime("%Y-%m-%d"), "jobs": len(held), "reason": reason,
                       STANDARD: standard, "tailored": tailored, "sha256": one.parts(arm)})
    print(f"{lane}, arm {arm}: {len(held)} held jobs, {len(standard['usd'])} sets an arm")
    cells = [["set", "standard passes", "standard $", f"{arm} passes", f"{arm} $"]]
    for number, row in enumerate(zip(standard["passes"], standard["usd"], tailored["passes"], tailored["usd"]), 1):
        cells.append([str(number), str(row[0]), money(row[1]), str(row[2]), money(row[3])])
    cells.append(["all", str(sum(standard["passes"])), money(math.fsum(standard["usd"])), str(sum(tailored["passes"])),
                  money(math.fsum(tailored["usd"]))])
    widths = [max(len(row[i]) for row in cells) for i in range(len(cells[0]))]
    for row in cells:
        print("  ".join(cell.rjust(width) for cell, width in zip(row, widths)))
    if doubted:
        print(f"{said}; without {it} standard passes "
              f"{sum(without[STANDARD]['passes'])}, {arm} passes {sum(without[arm]['passes'])}")
    print(f"{result.upper()}: {reason}")
    return 0


def line(lane: Lane) -> str:
    said = lane.settings["verdict"]
    if said is None:
        return f"{lane.name}: no verdict"
    try:
        result, arm, date, count, then = (said[key] for key in ("result", "arm", "date", "jobs", "sha256"))
        standard, tailored = said[STANDARD], said["tailored"]
        numbers = (f"passes {sum(tailored['passes'])} against {sum(standard['passes'])}, median set "
                   f"{money(statistics.median(tailored['usd']))} against {money(statistics.median(standard['usd']))}, "
                   f"{count} held jobs, {date}")
        try:
            now = lane.parts(arm)
        except ValueError as error:
            return f"{lane.name}: stale, what arm {arm}'s verdict rests on cannot be read: {error}"
        # Without a definition file there is nothing to compare: that is neither a change nor the lack of one.
        blind = "" if now["standard agent"] else f"cannot tell whether the standard agent {lane.settings['standard']} changed"
        changed = [part for part, sha in now.items() if then.get(part) != sha and (sha or part != "standard agent")]
    except (KeyError, TypeError, ValueError, AttributeError):
        return f"{lane.name}: the verdict in lane.json cannot be read, run `verdict` again"
    if changed:
        return (f"{lane.name}: stale, changed since the {date} verdict on arm {arm}: {', '.join(changed)}"
                + (f"; {blind}: no file defines it here" if blind else ""))
    if blind:
        return f"{lane.name}: {blind} since the {date} verdict on arm {arm}, which was {result}: {numbers}: no file defines it here"
    return f"{lane.name}: {result}, arm {arm}: {numbers}"


def status(root: str) -> int:
    found = lanes(root)
    print("\n".join(map(line, found)) if found else "no lanes")
    return 0
