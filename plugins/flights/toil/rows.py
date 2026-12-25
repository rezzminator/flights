"""`rows STUDY RUN`: every request in exactly one row, every quote really inside its row's requests."""
from __future__ import annotations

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


def run(folder: str, name: str) -> int:
    faults, held = check(folder, name)
    print("\n".join(faults) if faults else f"OK {held}")
    return 1 if faults else 0
