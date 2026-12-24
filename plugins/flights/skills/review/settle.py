"""`settle` and `again`: the readers' claims grouped by place, put to a second pass beside the code that decides them."""
import collections
import glob
import json
import os
import re

from far import Far
from gitread import git, paths
from layout import around_claims
from questions import SETTLE
from textfile import PLACE, Paths, read, write

SETTLE_CODE, SETTLE_FAR, CLAIMS = 90_000, 50_000, 30
OPEN_CODE, OPEN_FAR, OPENS = 50_000, 110_000, 8
SETTLE_USABLE = r"^\W*(REAL|OPEN|FALSE) · "
# A claim on a file with no extension, which PLACE cannot see: Makefile, Dockerfile, LICENSE, a dotfile.
BARE = re.compile(r"(?<![\w/.-])((?:[\w.@-]+/)*(?:[A-Z][\w-]*file|LICENSE|\.\w[\w-]*)):(\d+)")
VERDICT = re.compile(r"^\W*(REAL|OPEN|FALSE) · (?:(HIGH|MEDIUM|LOW) · )?([K\d, ]+?) · (.*)$")


def claims(out):
    """The claims of every reader's answer, and the readers whose answer had no entry."""
    from plan import READ_USABLE

    found = []
    bad = []
    plan = json.loads(read(f"{out}/plan.json"))
    named = Paths([*paths(plan["worktree"]), *(path for path, _ in plan["files"])])
    for answer in sorted(glob.glob(f"{out}/answers/*.txt")):
        reader = os.path.basename(answer)[:-4]
        if reader.startswith(("settle", "open")):
            continue
        current = None
        text = read(answer)
        if not re.search(READ_USABLE, text, re.M):
            bad.append(reader)
        for line in text.split("\n"):
            if re.match(r"^\W*C\d+ · ", line):
                place = named.search(PLACE, line) or named.search(BARE, line)
                current = {"by": reader, "file": place[1], "line": int(place[2]), "sure": "UNSURE" not in line,
                           "says": ""} if place else None
                if current:
                    found.append(current)
            elif current and line.strip():
                line = line.strip()
                if line.startswith("LINE"):
                    current["quote"] = line[4:].strip()[:160]
                else:
                    current["says"] = (current["says"] + " " + re.sub(r"^FAIL\s*", "", line)).strip()
    return found, bad


def settle(out):
    plan = json.loads(read(f"{out}/plan.json"))
    worktree = plan["worktree"]
    asked = read(f"{out}/intent.txt")[:30_000]
    found, bad = claims(out)
    known = {path for path, _ in plan["files"]}
    by_file = collections.defaultdict(list)
    for claim in found:
        if claim["file"] not in known and not os.path.exists(os.path.join(worktree, claim["file"])):
            claim["file"] = next((path for path in sorted(known) if path.endswith("/" + claim["file"])), claim["file"])
        by_file[claim["file"]].append(claim)
    asks = []
    numbered = {}
    far = Far(worktree)
    jobs = []
    for path, of_file in sorted(by_file.items()):
        of_file.sort(key=lambda claim: claim["line"])
        for start in range(0, len(of_file), CLAIMS):
            part = of_file[start:start + CLAIMS]
            body = []
            for claim in part:
                key = f"K{len(numbered) + 1}"
                numbered[key] = claim
                sure = "SURE" if claim["sure"] else "UNSURE"
                body.append(f"{key} · {sure} · {path}:{claim['line']}\n{claim['says'][:700]}")
            near = around_claims(worktree, plan["base"], path, [claim["line"] for claim in part], SETTLE_CODE)
            said = " ".join(claim["says"] + " " + claim.get("quote", "") for claim in part)
            jobs.append((path, body, near, far.names(said, path, near)))
    far.find({name for job in jobs for name in job[3]})
    for number, (path, body, near, names) in enumerate(jobs, 1):
        pack = f"{out}/packs/settle{number}.txt"
        other = far.text(names, path, SETTLE_FAR) or "none found"
        write(pack, f"{asked}\n\n# {path}, changed parts with the code around them\n\n{near}\n\n"
                    f"# Other code the claims name, as it stands on disk\n\n{other}\n\n# The claims\n\n" + "\n\n".join(body) + "\n")
        asks.append({"id": f"settle{number}", "prefix": pack, "ask": "Decide every claim above."})
    write(f"{out}/settle.txt", SETTLE)
    write(f"{out}/claims.json", json.dumps(numbered))
    say = f"{len(found)} claims in {len(by_file)} files" + (f"; no usable answer: {', '.join(bad)}" if bad else "")
    return {"system": f"{out}/settle.txt", "asks": asks, "usable": SETTLE_USABLE, "say": say}


def _spot(lines, said):
    """The line most of an entry's claims name, the settler's own only between equals: it likes to answer with the head
    of the function."""
    counted = collections.Counter(lines)
    return min(counted, key=lambda line: (-counted[line], abs(line - said)))


def verdicts(out, kind, numbered):
    """What the answers of one round say: the entries that stand, those that fell, the claims some entry names."""
    keep, drop, seen = [], [], set()
    answers = glob.glob(f"{out}/answers/{kind}*.txt")
    for answer in sorted(answers, key=lambda path: int(re.search(r"(\d+)\.txt$", path)[1])):
        current = None
        for line in read(answer).split("\n"):
            entry = VERDICT.match(line)
            if not entry:
                if current and line.strip():
                    current["says"].append(line.strip())
                continue
            keys = [key for key in re.findall(r"K\d+", entry[3]) if key in numbered and key not in seen]
            if keys and entry[1] != "FALSE":  # it stands at one place: another file's claim is not its own
                named = "/" + numbered[keys[0]]["file"]  # a reader may write a file's name without its folders
                keys = [key for key, path in ((key, "/" + numbered[key]["file"]) for key in keys)
                        if named.endswith(path) or path.endswith(named)]
            seen |= set(keys)
            current = None
            if not keys:
                continue
            if entry[1] == "FALSE":
                drop.append((keys, entry[4]))
                continue
            current = _standing(entry, keys, numbered)
            keep.append(current)
    return keep, drop, seen


def _standing(entry, keys, numbered):
    first = numbered[keys[0]]
    said = Paths([first["file"]]).search(PLACE, entry[4])
    lines = [numbered[key]["line"] for key in keys if numbered[key]["file"] == first["file"]]
    line = int(said[2]) if said and said[1] == first["file"] else first["line"]
    return {"is": entry[1], "weight": entry[2] or "MEDIUM", "claims": keys,
            "at": f"{first['file']}:{_spot(lines, line)}", "says": []}


def line_of(entry):
    return int(entry["at"].rsplit(":", 1)[1])


def unnamed(numbered, seen):
    """The claims no entry names, each as an OPEN entry of its own."""
    return [{"is": "OPEN", "claims": [key], "at": f"{claim['file']}:{claim['line']}", "says": [claim["says"][:500]],
             "weight": "MEDIUM"} for key, claim in numbered.items() if key not in seen]


def again(out):
    """The claims the first round left open, each with the code its own words name and the places that use it."""
    plan = json.loads(read(f"{out}/plan.json"))
    worktree = plan["worktree"]
    tracked = git(worktree, "ls-files", ok=(0,)).split("\n") + [path for path, _ in plan["files"]]
    numbered = json.loads(read(f"{out}/claims.json"))
    keep, _, seen = verdicts(out, "settle", numbered)
    asked = read(f"{out}/intent.txt")[:30_000]
    undecided = [entry for entry in keep if entry["is"] == "OPEN"] + unnamed(numbered, seen)
    by_file = collections.defaultdict(list)
    far = Far(worktree)
    jobs = []
    asks = []
    for entry in undecided:
        by_file[entry["at"].rsplit(":", 1)[0]].append(entry)
    for path, entries in sorted(by_file.items()):
        entries.sort(key=line_of)
        for start in range(0, len(entries), OPENS):
            part = entries[start:start + OPENS]
            near = around_claims(worktree, plan["base"], path, [line_of(entry) for entry in part], OPEN_CODE)
            said = [" ".join(entry["says"]) + " " + " ".join(numbered[key]["says"][:400] for key in entry["claims"][:3])
                    for entry in part]
            # The first name of every claim, then the second.
            columns = zip(*(far.names(text) + [""] * 18 for text in said))
            names = list(dict.fromkeys(name for column in columns for name in column if name))
            jobs.append((path, part, near, names, far.spots(" ".join(said), path, sorted(set(tracked)))))
    far.find({name for job in jobs for name in job[3]})
    for number, (path, part, near, names, spots) in enumerate(jobs, 1):
        pack = f"{out}/packs/open{number}.txt"
        other = far.text(names, path, max(0, OPEN_FAR - len(spots)), True) or "none found"
        body = "\n\n".join(f"{', '.join(entry['claims'])} · {entry['at']}\n" + "\n".join(entry["says"]) for entry in part)
        write(pack, f"{asked}\n\n# {path}, changed parts with the code around them\n\n{near}\n\n"
                    f"# Other code the claims name, as it stands on disk\n\n{spots}\n{other}\n\n# The claims\n\n{body}\n")
        asks.append({"id": f"open{number}", "prefix": pack,
                     "ask": "Decide every claim above; numbers that stand together belong to one claim. "
                            "OPEN only when the code shown truly cannot decide it."})
    say = f"{len(undecided)} of them looked at again with the code they name"
    return {"system": f"{out}/settle.txt", "asks": asks, "usable": SETTLE_USABLE, "say": say}
