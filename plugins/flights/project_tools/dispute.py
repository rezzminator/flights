"""A held case and the tool answer differently: which of the two is wrong is settled by a third answer, never by either's word.

`prove` writes the dispute beside the held file, `{held}.disputed-{case}.json`: the question and the two answers, not saying
whose each is. Whoever settles it writes `{held}.disputed-{case}.sh`, the witness: shell text that works the answer out from
the files, by hand, and prints it as the two answers are written, one line each, ending with the exit they carry. Here it is
run in the case's own tree. It agrees with the case: the tool is wrong. It is the tool's answer line by line: the case is
wrong and takes that answer. Anything else settles nothing. A disputed case that was changed or taken out of the held file
stops the proof, so no tool is proven by losing the case it failed."""
import copy
import glob
import hashlib
import json
import os
import tempfile

from . import contract
from .guard import Refused, Unlooked, Wrong, fault, read

SECONDS = 600
# The guard takes no answer without its two last lines; the empty one ends a line the witness left open.
RUN = 'sh -c "$0" sh "$@"; end=$?; echo; echo "COVERED 1 witness"; echo "UNREAD none"; exit $end'
QUESTION = ("at", "paths", "made", "break", "args")


def body(answer):
    """(exit, its lines without the two on what it covered, in no order); a refusal's lines are no answer."""
    return answer.exit, [] if answer.why else sorted(line for line in answer.lines[:-2] if line.strip())


def claimed(raw):
    """The case's answer in the same shape."""
    lines = raw["out"].rstrip("\n").split("\n")[:-2] if "out" in raw else raw.get("says", [])
    return raw["exit"], sorted(line for line in lines if line.strip())


def paths(held_file, raw):
    mark = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()[:12]
    base = f"{os.path.splitext(held_file)[0]}.disputed-{mark}"
    return base + ".json", base + ".sh"


def record(held_file, case, answer):
    """Writes the dispute of a held case the tool answered otherwise; False when both say the same: then the tool alone is at fault."""
    sides = [claimed(case.raw), body(answer)]
    if sides[0] == sides[1]:
        return False
    file, _ = paths(held_file, case.raw)
    shown = [{"exit": code, "lines": lines} for code, lines in sorted(sides, key=lambda one: hashlib.sha256(repr(one).encode()).digest())]
    from codebase_map.cache import write_file  # whole or not at all: half a dispute would stop every later proof

    asked = {key: case.raw[key] for key in QUESTION if key in case.raw}
    write_file(file, json.dumps({"question": asked, "answers": shown}, indent=1, ensure_ascii=False))
    return True


def ask(project, text, raw):
    """What the witness answers to a case, the tool nowhere near."""
    alone = copy.copy(project)
    with tempfile.TemporaryDirectory(prefix="flights-witness-") as alone.tools:
        os.mkdir(os.path.join(alone.tools, "witness"))
        return alone.run_case({"run": ["sh", "-c", RUN, text], "seconds": SECONDS}, "witness", raw)


def verdict(project, text, raw, others):
    """The case as the witness leaves it: itself, or with the tool's answer; Unlooked when it settles nothing. `others`: the
    recorded answers that are not the case's."""
    here = ask(project, text, raw)
    whole = ask(project, text, {**raw, "break": []}) if raw.get("break") else here
    if whole.why or whole.exit not in (0, 1):
        raise Unlooked(f"it gives no answer: {whole.why or f'it ended with exit {whole.exit}'}")
    if body(ask(project, text, {"made": {"nothing": ""}, "args": raw["args"]}))[1] == body(whole)[1]:
        raise Unlooked("it answers the same where there is nothing to look at")
    if raw.get("break"):
        if body(here) != body(whole):
            # What is spoiled is needed. A tool that did not say so is wrong; one that did may refuse or answer in part.
            code = next((code for code, _ in others if code in (3, 4)), raw["exit"])
            # A refusal prints none of the lines the case expected of an answer.
            gone = ("says", "out") if code == 3 != raw["exit"] else ()
            return {**{key: value for key, value in raw.items() if key not in gone}, "exit": code}
    elif not fault({key: value for key, value in raw.items() if key != "out"}, here) and ("out" not in raw or body(here) == claimed(raw)):
        return raw
    if body(here) not in others:
        raise Unlooked("it agrees with neither answer")
    code, lines = body(here)
    kept = {key: value for key, value in raw.items() if key not in ("out", "never", "break")}
    try:
        never = [text for text in raw.get("never", []) if not any(text in line for line in lines)]
        return contract.case({**kept, "exit": code, "says": lines, **({"never": never} if never else {})})
    except Wrong as error:
        raise Unlooked(f"what it agrees with is no answer: {error.args[1]}") from None


def settle(project, held_file, cases):
    """(the held cases as their witnesses leave them, [a note on each settled one], {its label})."""
    known = {}  # dispute file: every held case it is about, alike ones share it
    for at, one in enumerate(cases):
        known.setdefault(paths(held_file, one.raw)[0], []).append(at)
    cases, notes, settled = list(cases), [], set()
    for file in sorted(glob.glob(glob.escape(os.path.splitext(held_file)[0]) + ".disputed-*.json")):
        if file not in known:
            raise Unlooked(f"the held case disputed in {file} was changed or taken out of {held_file}: put it back")
        case = cases[known[file][0]]
        witness = paths(held_file, case.raw)[1]
        if not os.path.lexists(witness):
            continue
        try:
            sides = [(one["exit"], one["lines"]) for one in read(file, f"the dispute {file}", True)["answers"]]
            raw = verdict(project, os.fsdecode(read(witness, "it")), case.raw, [one for one in sides if one != claimed(case.raw)])
        except (KeyError, TypeError):
            raise Unlooked(f"{file} is not as prove wrote it") from None
        except (Refused, Wrong) as error:
            raise Unlooked(f"the witness {witness} settles nothing: {': '.join(map(str, error.args))}") from None
        said = "its witness agrees with the case" if raw == case.raw else "the case was wrong, it takes the answer its witness and the tool agree on"
        for at in known[file]:
            notes.append(f"SETTLED {cases[at].label}: {said}")
            settled.add(cases[at].label)
            cases[at] = cases[at]._replace(raw=raw)
    return cases, notes, settled
