"""The cases a tool is put to: its own ones and the held ones."""
import collections
import json
import os

from . import contract, dispute
from .guard import Refused, Unlooked, Wrong, read, short

FEWEST_ANSWERS, FEWEST_RUNS, FEWEST_BROKEN = 3, 2, 1
# `is_held`: its faults name their kind alone; `is_new`: it comes from --held and is not stored yet
Case = collections.namedtuple("Case", "label is_held raw is_new")


def wrong(case, kind, detail):
    """One fault's line; a held case's names its kind alone, for these lines reach the tool's builder."""
    return f"{case.label}: {kind}" if case.is_held else short(f"{case.label}: {kind}: {detail}", 1500)


def held(file):
    """[Case] of a held file; a case nobody can put to a tool says nothing about the tool."""
    try:
        with open(file, "rb") as handle:
            rows = json.loads(handle.read())
    except (OSError, ValueError) as error:
        raise Unlooked(f"the held cases in {file} cannot be read: {error}") from None
    if not isinstance(rows, list) or not all(isinstance(one, dict) for one in rows):
        raise Unlooked(f"{file} is no list of cases")
    cases = []
    for at, raw in enumerate(rows, 1):
        try:
            cases.append(Case(f"held case {at}", True, contract.case(raw), True))
        except Wrong as error:
            raise Unlooked(f"held case {at} in {file} is no case: {error.args[1]}") from None
    return cases


def gathered(project, name, held_file):
    """([Case], [faults], [notes], {label of each settled held case}) of the tool's own cases and the held ones."""
    folder, cases, faults = os.path.join(project.tools, name, "cases"), [], []
    for file in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        one = Case(f"case {file}", file.startswith("held-"), None, False)
        try:
            cases.append(one._replace(raw=contract.case(read(os.path.join(folder, file), f"the case {file}", True))))
        except Refused as error:
            faults.append(str(error))
        except Wrong as error:
            faults.append(wrong(one, *error.args))
    own = [one.raw for one in cases if not one.is_held]
    answering, broken = [raw for raw in own if contract.answers(raw)], [raw for raw in own if raw.get("break")]
    for found, fewest, what in ((len(answering), FEWEST_ANSWERS, "answering cases"), (len(broken), FEWEST_BROKEN, "cases with \"break\""),
                                (len({raw["from"].split()[0] for raw in answering}), FEWEST_RUNS, "past runs behind the answering cases")):
        if found < fewest:
            faults.append(f"{what}: expected at least {fewest}, found {found}")
    new, notes, settled = dispute.settle(project, held_file, held(held_file)) if held_file else ([], [], set())
    stored = [one.raw for one in cases]
    return cases + [one for one in new if one.raw not in stored], faults, notes, settled
