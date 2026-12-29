"""`report`: what stands after both rounds, short for the lander, whole with a status each at a path of his."""
import json
import os
import re

from layout import cited_places, places_around, shown_lines
from settle import line_of, unnamed, verdicts
from textfile import read, write

ANSWER = 47_000  # past 50,000 Claude Code hands the lander a file to open instead
CITED = 14_000  # characters of code shown beside a change that stands there whole
LISTED = ANSWER - 5_000  # characters of claim rows one answer lists; the rest stand in a file
WAIVED = "waived — LOW, not judged"


def report(out, path=None):
    numbered = json.loads(read(f"{out}/claims.json"))
    keep, drop, weak = _standing(out, numbered)
    findings = None
    if path:
        findings = "\n\n".join(f"F{i} · {entry['weight']} · {entry['at']} · status: {'open' if _to_judge(entry) else WAIVED}\n"
                               + "\n".join(entry["says"]) for i, entry in enumerate(keep, 1))
    judged = sum(map(_to_judge, keep))
    listed = []
    low = []
    last = None
    for number, entry in enumerate(keep, 1):
        if not _to_judge(entry):
            low.append(f"F{number} {_file(entry)}{_row(entry)}\n")
            continue
        if _file(entry) != last:
            last = _file(entry)
            listed.append(f"\n{last}")
        listed.append(f"F{number} {_row(entry)}")
    _write_dropped(out, numbered, drop, weak)
    said = (f"# {judged} findings stand after a check against the code (×n: how many readers brought it); "
            f"{len(drop)} fell and {len(weak)} stayed undecided: {out}/dropped.txt\n")
    if low:
        if not path:
            write(f"{out}/low.txt", "".join(low))
        said += f"# {len(low)} LOW findings stand unjudged, in {path or f'{out}/low.txt'}\n"
    said += _fitting(out, listed)
    answer = "\n".join([*_code_parts(out, keep, said), said])
    if path:  # written last: a call that fails leaves no report that reads as this run's
        moved = _keep_judged(path)
        write(path, f"VERDICT open — {judged} findings to judge\n\n{findings}\n\n# RULED OUT\n")
        answer += f"\nThe judged report that stood at {path} is now {moved}." if moved else ""
    return answer


def _keep_judged(path):
    """A report that holds judgments moves to the next free `name.N.md` beside it, whose path is returned; one as
    `report` wrote it, its LOW ones waived, is written over."""
    if not os.path.exists(path):
        return ""
    text = read(path)
    written = re.match(r"VERDICT open — (\d+) findings to judge\n", text)
    statuses = re.findall(r"(?m)^F\d+ · (\w+) · .*· status: (.*)$", text)
    untouched = all(status == "open" or (weight, status) == ("LOW", WAIVED) for weight, status in statuses)
    if written and untouched and int(written[1]) == sum(status == "open" for _, status in statuses):
        return ""
    stem, kind = os.path.splitext(path)
    number = 1
    while os.path.exists(f"{stem}.{number}{kind}"):
        number += 1
    os.replace(path, f"{stem}.{number}{kind}")
    return f"{stem}.{number}{kind}"


def _fitting(out, listed):
    """The rows as one text; past what an answer holds, those that fit, then where all of them stand."""
    text = "\n".join(listed)
    if len(text) <= LISTED:
        return text
    write(f"{out}/listed.txt", text + "\n")
    cut = text[:text.rfind("\n", 0, LISTED) + 1 or LISTED]
    return f"{cut}\nNOT SHOWN: the findings after these, all listed in {out}/listed.txt"


def _file(entry):
    return entry["at"].rsplit(":", 1)[0]


def _place(entry):
    return _file(entry), line_of(entry)


def _to_judge(entry):
    """A LOW one is counted and kept in the report, never put to the lander."""
    return entry["weight"] != "LOW"


def _row(entry):
    state = "" if entry["is"] == "REAL" else " OPEN"
    return f":{entry['at'].rsplit(':', 1)[1]} · {entry['weight']}{state} ×{entry['n']} · " + " ".join(entry["says"])


def _standing(out, numbered):
    """The findings that stand, in the order of the tree; what fell; what one reader saw and nobody could decide."""
    first, drop, seen = verdicts(out, "settle", numbered)
    second, fell, decided = verdicts(out, "open", numbered)
    # What the first round left open, or never named, and the second did not decide stays undecided.
    left = [_undecided(entry, numbered, decided) for entry in first if entry["is"] == "OPEN"]
    unsaid = unnamed(numbered, seen | decided)
    for entry in unsaid:
        entry["says"].append("BY no second reader decided it: read the code")
    left = [entry for entry in left if entry] + unsaid
    keep = [entry for entry in first if entry["is"] == "REAL"] + second + left
    drop += fell
    for entry in keep:
        entry["n"] = len({numbered[key]["by"] for key in entry["claims"]})
        path, line = entry["at"].rsplit(":", 1)
        also = sorted({numbered[key]["line"] for key in entry["claims"]
                       if numbered[key]["file"] == path and abs(numbered[key]["line"] - int(line)) > 5})
        if also:
            entry["says"].append("ALSO " + ", ".join(f":{other}" for other in also[:6]))
    # What nobody could decide is no finding when only one reader saw it or when it would be a trifle; it stays in a file.
    weak = [entry for entry in keep if entry["is"] == "OPEN" and (entry["n"] == 1 or entry["weight"] == "LOW")]
    keep = [entry for entry in keep if entry not in weak]
    keep.sort(key=_place)
    return keep, drop, weak


def _undecided(entry, numbered, decided):
    """An open entry less the claims since decided, standing where its first remaining one does; empty when none is left."""
    claims = [key for key in entry["claims"] if key not in decided]
    if claims == entry["claims"]:
        return entry
    return claims and {**entry, "claims": claims, "at": f"{numbered[claims[0]]['file']}:{numbered[claims[0]]['line']}"}


def _write_dropped(out, numbered, drop, weak):
    fallen = "\n".join(f"{', '.join(keys)} {numbered[keys[0]]['file']}:{numbered[keys[0]]['line']} · "
                       f"{numbered[keys[0]]['says'][:300]}\n   FALSE: {why}" for keys, why in drop)
    undecided = "\n".join(_file(entry) + _row(entry) for entry in weak)
    write(f"{out}/dropped.txt", f"{fallen}\n\n# Undecided: LOW, or seen by one reader\n\n{undecided}\n")


def _code_parts(out, keep, said):
    """The change whole when it fits, then the code the weightier findings stand on."""
    plan = json.loads(read(f"{out}/plan.json"))
    whole = read(f"{out}/change.txt")
    room = ANSWER - len(said)
    parts = []
    if whole and len(whole) <= room:
        parts.append("# The production change, whole ('+' new, '-' deleted, the number is the line on disk)\n\n" + whole)
        room = min(room - len(whole), CITED)
    else:
        whole = ""
    shown = shown_lines(whole)
    places = [place for entry in keep if _to_judge(entry)
              for place in [_place(entry), *cited_places(plan["worktree"], " ".join(entry["says"]))]
              if place[1] not in shown.get(place[0], ())]
    more = ""
    if places and room > 0:
        more = places_around(plan["worktree"], plan["base"], list(dict.fromkeys(places)), room)
    if more:
        parts.append(f"# The code {'elsewhere ' if whole else ''}that each HIGH, MEDIUM and OPEN claim stands on\n\n{more}")
    return parts
