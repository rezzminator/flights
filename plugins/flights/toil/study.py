"""The study folder: `runs.json`, `digests/`, `batches/`, `rows/`, `priced.json`, `chores.json`, `held/`."""
from __future__ import annotations

import json
import os
import re

from flight_log import price

# A run's name: it becomes a file name, so it is nothing that could leave the folder.
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}")
HEAD = re.compile(r"(?m)^#(\d+) \+\d+m\d\ds thinks ")
JUDGMENTS = ("none", "some", "all")


class Fault(ValueError):
    """What keeps a verb from answering; its text is printed as it stands."""


def shorten(text: str, home: str, dashed: bool = False) -> str:
    """`text` with the home folder's path as `~`; `dashed`, in the form of Claude Code's project folder names too."""
    for folder in {home, os.path.realpath(home)} if home else ():
        if len(folder) > 1:
            folder = folder.rstrip(os.sep)
            text = re.sub(re.escape(folder) + r"(?![A-Za-z0-9_-])", "~", text)
            if dashed:
                text = re.sub(re.escape(re.sub(r"[^A-Za-z0-9]", "-", folder)) + r"(?![A-Za-z0-9_])", "~", text)
    return text


def load_json(path: str, shape: type):
    try:
        with open(path, encoding="utf-8") as handle:
            held = json.load(handle)
    except (OSError, ValueError) as error:
        raise Fault(f"{path} cannot be read: {error}") from None
    if not isinstance(held, shape):
        raise Fault(f"{path} is not a JSON {'object' if shape is dict else 'list'}")
    return held


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", errors="replace") as handle:
        handle.write(text)


def runs(folder: str) -> dict[str, dict]:
    """{run name: its record} of the study's runs that were picked, the held ones with them."""
    held = load_json(os.path.join(folder, "runs.json"), dict)
    out = {}
    if not isinstance(held.get("runs"), list):
        raise Fault(f"{folder}/runs.json holds no list of runs")
    for one in held["runs"]:
        if one.get("status") not in ("picked", "held"):
            continue
        if not NAME.fullmatch(str(one.get("run"))):
            raise Fault(f"{folder}/runs.json names a run {one.get('run')!r} that is no file name")
        out[one["run"]] = one
    return out


def batch(path: str) -> tuple[str, list[str]]:
    """(the study folder a batch file lies in, the runs it names, each once, in its order)."""
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise Fault(f"{path} is no file: BATCH is a file in a study's batches/ folder")
    parent = os.path.dirname(full)
    folder = os.path.dirname(parent)
    if os.path.basename(parent) != "batches" or not os.path.isfile(os.path.join(folder, "runs.json")):
        raise Fault(f"{path} does not lie in a study's batches/ folder")
    with open(full, encoding="utf-8", errors="replace") as handle:
        named = list(dict.fromkeys(line.rstrip() for line in handle.read().split("\n") if line.strip()))
    if not named:
        raise Fault(f"{path} is empty: it names no run")
    return folder, named


def digest_path(folder: str, run: str) -> str:
    return os.path.join(folder, "digests", run + ".txt")


def rows_path(folder: str, run: str) -> str:
    return os.path.join(folder, "rows", run + ".jsonl")


def digest(folder: str, run: str) -> tuple[str, int]:
    """A run's digest and how many requests it declares; a Fault when it cannot be read or is cut short."""
    path = digest_path(folder, run)
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError as error:
        raise Fault(f"digest of {run} cannot be read: {error.strerror}") from None
    declared = re.match(r"(\d+) requests", text)
    if not declared:
        raise Fault(f"digest of {run} is cut short: its first line declares no requests")
    count, found = int(declared[1]), [int(number) for number in HEAD.findall(text)]
    if found != list(range(count)):
        raise Fault(f"digest of {run} is cut short: {len(found)} of {count} requests are there")
    return text, count


def rows(folder: str, run: str, count: int) -> tuple[list[tuple[int, dict]], list[str]]:
    """A run's rows as ([(line number, row)], faults); a row with a fault is left out. `count`: the run's requests."""
    path = rows_path(folder, run)
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().split("\n")
    except OSError as error:
        raise Fault(f"rows of {run} cannot be read: {error.strerror}") from None
    out, faults, seen = [], [], {}
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            first, last = row["from"], row["to"]
            if type(first) is not int or type(last) is not int:
                raise ValueError("from and to are whole numbers")
            missing = [key for key in ("chore", "question", "by_hand", "answer", "trouble", "script", "quote") if not isinstance(row.get(key), str)]
            if missing:
                raise ValueError(f"no text in {', '.join(missing)}")
            if row.get("judgment") not in JUDGMENTS:
                raise ValueError("judgment is none, some or all")
        except (ValueError, KeyError, TypeError) as error:
            faults.append(f"BAD row {number} not readable: {error}")
            continue
        if not 0 <= first <= last < count:
            faults.append(f"BAD row {number} requests #{first}-#{last} do not exist: the run has #0 to #{count - 1}")
            continue
        twice = [at for at in range(first, last + 1) if at in seen]
        if twice:
            faults.append(f"BAD row {number} request {twice[0]} is already in row {seen[twice[0]]}")
            continue
        seen.update(dict.fromkeys(range(first, last + 1), number))
        out.append((number, row))
    return out, faults


def request_usd(request: list) -> float | None:
    """The price of one request as `runs.json` keeps it; None for a model without a price."""
    return price.call_usd(request[6], request[:5], bool(request[5]))


def usd(amount: float) -> str:
    return f"${amount:,.2f}"
