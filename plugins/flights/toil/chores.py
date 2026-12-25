"""`chores STUDY`: the judge's `chores.json` checked, then each chore priced by rebuilding the bills without its rows."""
from __future__ import annotations

import os
import re

from . import rebuild, study

# A chore's id names its tool and its held file.
ID = re.compile(r"[a-z][a-z0-9-]{1,31}")


def resolve(known: dict, name: str) -> str | None:
    """The one run a name, or the start of one, means."""
    if name in known:
        return name
    found = [run for run in known if len(name) >= 8 and run.startswith(name)]
    return found[0] if len(found) == 1 else None


def load(folder: str) -> tuple[dict, dict, dict, list[str]]:
    """(chores.json with each row id resolved, the priced rows by id, the runs, the faults)."""
    known = study.runs(folder)
    rows = {row["id"]: row for row in study.load_json(os.path.join(folder, "priced.json"), dict).get("rows") or []}
    held = study.load_json(os.path.join(folder, "chores.json"), dict)
    faults: list[str] = []
    placed: dict[str, str] = {}

    def listed(value, what: str) -> list:
        if isinstance(value, list):
            return value
        faults.append(f"BAD {what} is not a list")
        return []

    def row_id(given, where: str) -> str | None:
        run, colon, number = str(given).rpartition(":")
        name = resolve(known, run)
        full = f"{name}:{number}"
        if not colon or full not in rows:
            faults.append(f"BAD {where}: row {given} does not exist")
            return None
        return full

    def place(given, where: str) -> str | None:
        full = row_id(given, where)
        if full and full in placed:
            faults.append(f"BAD {where}: row {given} is already in {placed[full]}")
            return None
        if full:
            placed[full] = where
        return full

    chores, seen = [], set()
    for at, chore in enumerate(listed(held.get("chores"), "chores"), 1):
        if not isinstance(chore, dict) or not ID.fullmatch(str(chore.get("id"))):
            faults.append(f"BAD chore {at}: no id of small letters, digits and dashes, 2 to 32 long")
            continue
        where = f"chore {chore['id']}"
        if chore["id"] in seen:
            faults.append(f"BAD {where}: two chores carry this id")
        seen.add(chore["id"])
        faults += [f"BAD {where}: no {key}" for key in ("asks", "use") if not isinstance(chore.get(key), str) or not chore[key]]
        ids = [full for full in (place(one, where) for one in listed(chore.get("rows"), f"{where} rows")) if full]
        for number, case in enumerate(listed(chore.get("cases"), f"{where} cases"), 1):
            found = re.fullmatch(r"(\S+) #(\d+)", str(case.get("from"))) if isinstance(case, dict) else None
            name = resolve(known, found[1]) if found else None
            if not name:
                faults.append(f"BAD {where} case {number}: its run does not exist ({case.get('from') if isinstance(case, dict) else case})")
            elif int(found[2]) >= len(known[name].get("requests") or []):
                faults.append(f"BAD {where} case {number}: run {name} has no request #{found[2]}")
            elif not isinstance(case.get("held"), bool):
                faults.append(f"BAD {where} case {number}: \"held\" is not true or false")
            else:
                case["held"] = case["held"] or known[name]["status"] == "held"
        chores.append({**chore, "rows": ids})
    for at, one in enumerate(listed(held.get("loose"), "loose"), 1):
        if not isinstance(one, dict) or not isinstance(one.get("why"), str) or not one["why"].strip():
            faults.append(f"BAD loose {at}: no reason")
        if isinstance(one, dict):
            place(one.get("row"), "loose")
    for at, cause in enumerate(listed(held.get("causes"), "causes"), 1):
        for one in listed(cause.get("rows") if isinstance(cause, dict) else None, f"cause {at} rows"):
            full = row_id(one, f"cause {at}")
            if full and full not in placed:
                faults.append(f"BAD cause {at}: row {one} is in no chore and not in loose")
    faults += [f"BAD row {name} ({row['judgment']}) is in no chore and not in loose"
               for name, row in rows.items() if row["judgment"] != "all" and name not in placed]
    return {**held, "chores": chores}, rows, known, faults


def run(folder: str) -> int:
    held, rows, known, faults = load(folder)
    if faults:
        print("\n".join(faults + [f"{len(faults)} faults"]))
        return 1
    runs, gaps = {}, []
    with_rows = {row["run"] for row in rows.values()}
    for name, record in known.items():
        if record["status"] != "picked":
            continue
        if name not in with_rows:
            gaps.append(f"NO ROWS {name}: left out of the bills")
        elif any(study.request_usd(one) is None for one in record["requests"]):
            gaps.append(f"UNPRICED {name}: a model without a price, left out of the bills")
        else:
            runs[name] = record["requests"]
    if not runs:
        raise study.Fault("no run has rows and a price for every request, so there is no bill to rebuild")

    def total(ids: set) -> tuple[float, float]:
        dollars = seconds = 0.0
        for name, requests in runs.items():
            spans = [(rows[one]["from"], rows[one]["to"]) for one in ids if rows[one]["run"] == name]
            cost, took = rebuild.bill(requests, spans)
            dollars, seconds = dollars + cost, seconds + took
        return dollars, seconds

    real = sum(study.request_usd(one) for requests in runs.values() for one in requests)
    base = total(set())

    def saved(label: str, ids: set) -> str:
        dollars, seconds = total(ids)
        money, minutes = base[0] - dollars, (base[1] - seconds) / 60
        return (f"{label}: saves {study.usd(money)} ({100 * money / base[0] if base[0] else 0:.1f}%), "
                f"{minutes:.0f} min ({100 * minutes * 60 / base[1] if base[1] else 0:.1f}%), {len(ids)} rows")

    out = [f"rebuilt bill {study.usd(base[0])} against the real {study.usd(real)}: {100 * (base[0] / real - 1) if real else 0:+.1f}% off, "
           f"{len(runs)} runs"]
    out += [saved(chore["id"], set(chore["rows"])) for chore in held["chores"]]
    out.append(saved("all chores", {one for chore in held["chores"] for one in chore["rows"]}))
    print("\n".join(out + gaps))
    return 0
