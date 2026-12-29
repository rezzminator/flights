"""`rows BATCH [RUN]`: the runs of one reader's batch and where each stands; with RUN, that run's rows checked: every
request in exactly one row, every quote really inside its row's requests. A run outside BATCH is another reader's."""
from __future__ import annotations

import os
import re

from . import study

QUOTE_LEAST = 8


def check(folder: str, run: str) -> tuple[list[str], int]:
    """(the BAD lines, how many rows hold)."""
    known = study.runs(folder)
    if run not in known:
        raise study.Fault(f"{run} is no run of this study")
    if known[run]["status"] == "held":
        raise study.Fault(f"{run} is held for cases: no reader reads it")
    text, count = study.digest(folder, run)
    rows, faults = study.rows(folder, run, count)
    parts = {}
    for found in re.finditer(r"(?ms)^#(\d+) .*?(?=^#\d+ |\Z)", text):
        parts[int(found[1])] = re.sub(r"\s+", " ", found[0])
    covered = set()
    for number, row in rows:
        stretch = range(row["from"], row["to"] + 1)
        covered |= set(stretch)
        quote = re.sub(r"\s+", " ", row["quote"])
        if len(quote) < QUOTE_LEAST or quote not in " ".join(parts[at] for at in stretch):
            faults.append(f"BAD row {number} quote not found in #{row['from']}-#{row['to']}: {quote[:80]}")
    missing = [at for at in range(count) if at not in covered]
    if missing:
        faults.append(f"BAD no row holds requests {', '.join(map(str, missing[:40]))}" + (f" and {len(missing) - 40} more" if len(missing) > 40 else ""))
    return faults, len(rows)


def standing(folder: str, record: dict | None, name: str) -> tuple[str, bool]:
    """(the line of one run of a batch, whether its rows hold)."""
    if record is None:  # no path is made from a name the study does not hold
        return f"{name} \u00b7 {name} is no run of this study", False
    digest, held = study.digest_path(folder, name), False
    try:
        with open(digest, encoding="utf-8", errors="replace") as handle:
            lines = str(len(handle.read().splitlines()))
    except OSError:
        lines = "?"  # not 0: the state says why it could not be read
    try:
        if record["status"] != "held" and not os.path.exists(study.rows_path(folder, name)):
            study.digest(folder, name)
            state = "TO DO"
        else:
            faults, count = check(folder, name)
            state, held = "BAD" if faults else f"OK {count}", not faults
    except study.Fault as fault:
        state = str(fault)
    return f"{name} \u00b7 {digest} \u00b7 {lines} lines \u00b7 rows: {study.rows_path(folder, name)} \u00b7 {state}", held


def run(batch: str, name: str | None) -> int:
    folder, named = study.batch(batch)
    if name is None:
        known = study.runs(folder)
        os.makedirs(os.path.join(folder, "rows"), exist_ok=True)
        stood = [standing(folder, known.get(one), one) for one in named]
        print("\n".join([f"{len(named)} runs in this batch, no other is yours"] + [line for line, _ in stood]))
        return 0 if all(held for _, held in stood) else 1
    if name not in named:
        raise study.Fault(f"{name} is not in {os.path.basename(batch)}: another reader's run, leave its digest and rows alone")
    faults, held = check(folder, name)
    print("\n".join(faults) if faults else f"OK {held}")
    return 1 if faults else 0
