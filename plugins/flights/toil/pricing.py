"""`price STUDY`: every row with its dollars and seconds into `priced.json`. A request's price holds the reading of all
the context before it, so a row's share of carrying the context is in the sum of its requests."""
from __future__ import annotations

import json
import os
import re
from collections import defaultdict

from . import study
from .rows import check

PAGE_BYTES = 29_000
FIELD_CHARS = {"chore": 120, "question": 240, "trouble": 240}


def priced(folder: str) -> dict:
    """{rows, gaps}: every row that holds, priced, and every gap by name."""
    rows, gaps = [], []
    for run, record in study.runs(folder).items():
        stands = os.path.exists(os.path.join(folder, "rows", run + ".jsonl"))
        if record["status"] == "held":
            if stands:
                gaps.append(f"BAD {run}: it is held for cases, so its rows are not priced")
            continue
        requests = record.get("requests") or []
        if not stands:
            gaps.append(f"NO ROWS {run} ({record.get('type')})")
            continue
        try:
            faults, _ = check(folder, run)
            text, count = study.digest(folder, run)
            if count != len(requests):
                raise study.Fault(f"digest of {run} holds {count} requests, runs.json {len(requests)}")
        except study.Fault as error:
            gaps.append(f"NO ROWS {run} ({record.get('type')}): {error}")
            continue
        if faults:
            gaps.append(f"NO ROWS {run} ({record.get('type')}): `rows` rejects its file, {len(faults)} BAD lines, the first: {faults[0]}")
            continue
        costs = [study.request_usd(request) for request in requests]
        for _, row in study.rows(folder, run, count)[0]:
            stretch = range(row["from"], row["to"] + 1)
            unpriced = sum(costs[at] is None for at in stretch)
            rows.append({**{key: row[key] for key in ("from", "to", "chore", "question", "by_hand", "answer", "judgment", "trouble", "script")},
                         "id": f"{run}:{row['from']}", "run": run, "type": record.get("type"),
                         "usd": sum(costs[at] or 0.0 for at in stretch), "unpriced": unpriced,
                         "s": sum(requests[at][7] + requests[at][8] for at in stretch)})
            if unpriced:
                gaps.append(f"UNPRICED {run}:{row['from']}: {unpriced} requests of a model without a price")
    return {"rows": rows, "gaps": gaps}


def line(row: dict) -> str:
    def cell(key: str) -> str:
        text = re.sub(r"\s+", " ", row[key]).replace("|", "/").strip()
        return text if len(text) <= FIELD_CHARS[key] else text[: FIELD_CHARS[key]] + "…"

    cost = f"${row['usd']:.2f}" + ("+unpriced" if row["unpriced"] else "")
    return f"{row['id']} {cost} {round(row['s'])}s {row['judgment']} | {cell('chore')} | {cell('question')} | {cell('trouble')}"


def totals(document: dict) -> list[str]:
    rows = document["rows"]
    all_usd, all_s = sum(row["usd"] for row in rows), sum(row["s"] for row in rows)

    def share(part: float, whole: float) -> str:
        return f"{100 * part / whole:.0f}%" if whole else "0%"

    unpriced = "+unpriced" if any(row["unpriced"] for row in rows) else ""
    out = [f"{len(rows)} rows, {study.usd(all_usd)}{unpriced}, {all_s / 60:.0f} min"]
    for label, key, order in (("judgment", "judgment", study.JUDGMENTS), ("agent", "type", None)):
        groups = defaultdict(list)
        for row in rows:
            groups[row[key]].append(row)
        for name in order or sorted(groups, key=str):
            part = groups.get(name, [])
            cost, seconds = sum(row["usd"] for row in part), sum(row["s"] for row in part)
            out.append(f"{label} {name}: {len(part)} rows, {study.usd(cost)} ({share(cost, all_usd)}), {seconds / 60:.0f} min ({share(seconds, all_s)})")
    out.append(f"gaps: {len(document['gaps'])}")
    return out + document["gaps"]


def pages(lines: list[str]) -> list[list[str]]:
    out, size = [[]], 0
    for one in lines:
        length = len(one.encode("utf-8", "replace")) + 1
        if out[-1] and size + length > PAGE_BYTES:
            out.append([])
            size = 0
        out[-1].append(one)
        size += length
    return out


def run(folder: str, page: int, only_totals: bool = False) -> int:
    document = priced(folder)
    study.write(os.path.join(folder, "priced.json"), json.dumps(document, indent=1) + "\n")
    lines = totals(document) + ([] if only_totals else [line(row) for row in document["rows"] if row["judgment"] != "all"])
    cut = pages(lines)
    if page > len(cut):
        print(f"there is no page {page}: {len(cut)} pages")
        return 2
    print("\n".join(cut[page - 1] + [f"page {page} of {len(cut)}"]))
    return 0 if document["rows"] else 1
