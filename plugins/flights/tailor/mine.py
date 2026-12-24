"""`mine ROOT`: which jobs this project's sub-agents repeat and what they cost, read from Claude Code's transcripts.

A run is the project's when its cwd is inside the main checkout (its worktrees and submodules with it) or a linked
worktree outside it. Transcripts are found, summed, cached and priced through `flight_log`; one more streaming pass reads
the paths a run changed with the edit tools. One process holds one transcript at a time and a run keeps a small row, so
memory stays bounded however many runs there are.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import re
import statistics
import sys
import time
from collections import defaultdict
from functools import partial

from codebase_map.cache import cache_dir
from codebase_map.command import Unavailable
from flight_log import Reader, flights, price, read_meta, view
from language_kit import find

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
_MARKS = tuple(f'"{tool}"'.encode() for tool in EDIT_TOOLS)
# Claude Code names a project's transcript folder after its path, every other character a dash, and cuts a long one here.
FOLDER_CHARS = 200
OPENINGS = 8


def project_dirs(root: str) -> list[str]:
    """The folders a run of this project works in: the main checkout, then each linked worktree outside it."""
    main = os.path.realpath(find.main_checkout(find.top(root)))
    dirs, registry = [main], os.path.join(main, ".git", "worktrees")
    try:
        names = sorted(os.listdir(registry))
    except (FileNotFoundError, NotADirectoryError):
        return dirs
    for name in names:
        try:
            with open(os.path.join(registry, name, "gitdir"), encoding="utf-8") as handle:
                worktree = os.path.dirname(os.path.realpath(handle.read().strip()))
        except OSError as error:
            print(f"worktree {name} left out: its gitdir cannot be read ({error.strerror})", file=sys.stderr)
            continue
        if not inside(worktree, [main]):
            dirs.append(worktree)
    return dirs


def inside(path: str, dirs: list[str]) -> bool:
    return any(path == folder or path.startswith(folder + os.sep) for folder in dirs)


def transcripts(projects: str, dirs: list[str], cutoff: float):
    """(transcript, meta file) of each sub-agent whose project folder may be this project's and that was written since
    cutoff; the run's own cwd and start decide later."""
    names = [re.sub(r"[^A-Za-z0-9]", "-", folder)[:FOLDER_CHARS] for folder in dirs]
    for project in sorted(os.listdir(projects)):
        if not any(project == name or project.startswith(name + "-") or len(name) == FOLDER_CHARS and project.startswith(name)
                   for name in names):
            continue
        for folder, _, files in os.walk(os.path.join(projects, project)):
            if "subagents" not in folder.split(os.sep):
                continue
            for name in sorted(files):
                if not name.endswith(".meta.json"):
                    continue
                path = os.path.join(folder, name[: -len(".meta.json")] + ".jsonl")
                try:
                    if os.stat(path).st_mtime < cutoff:
                        continue
                except OSError:
                    pass  # counted as unreadable when the run is read
                yield path, os.path.join(folder, name)


def changed(path: str, cwd: str, dirs: list[str]) -> int:
    """How many of the project's files the run changed with an edit tool; a refused or failed call changes none."""
    edits: dict[str, str] = {}
    failed: set = set()
    with open(path, "rb") as handle:
        for raw in handle:
            if b'"is_error"' not in raw and not any(mark in raw for mark in _MARKS):
                continue
            try:
                content = json.loads(raw)["message"]["content"]
            except (ValueError, KeyError, TypeError):
                continue
            for part in content if isinstance(content, list) else []:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "tool_result" and part.get("is_error"):
                    failed.add(part.get("tool_use_id"))
                if part.get("type") != "tool_use" or part.get("name") not in EDIT_TOOLS or not isinstance(part.get("input"), dict):
                    continue
                target = part["input"].get("file_path") or part["input"].get("notebook_path")
                if isinstance(target, str):
                    edits[part.get("id")] = os.path.realpath(os.path.join(cwd, target))
    return len({target for tool, target in edits.items() if tool not in failed and inside(target, dirs)})


def opening(description: str) -> str:
    """The spawn description's first word, the job's verb: `Fix`, `commit`."""
    found = re.search(r"[A-Za-z][A-Za-z-]*", description)
    return found[0].lower() if found else "-"


def one(item, read, dirs: list[str], cutoff: float):
    """One run's row; None for another project's or an older run, "unreadable" when its files cannot be read."""
    path, meta_path = item
    summary, meta = read(path), read_meta(meta_path)
    if summary is None or meta is None:
        return "unreadable"
    cwd = summary["cwd"]
    if not cwd or not inside(os.path.realpath(cwd), dirs) or summary["first_ms"] is None or summary["first_ms"] < cutoff * 1000:
        return None
    _, usd, unpriced = flights.cost(summary)
    try:
        files = changed(path, cwd, dirs)
    except OSError:
        return "unreadable"
    return {"agent": str(meta.get("agentType") or "-"), "model": price.model_key(flights.model_of(summary)),
            "opening": opening(str(meta.get("description") or "")), "usd": usd, "unpriced": unpriced,
            "minutes": (summary["last_ms"] - summary["first_ms"]) / 60000, "one": files == 1}


def median_priced(runs: list) -> float | None:
    """The median dollars of the runs whose every call has a price; None when none has, never $0."""
    priced = [run[0] for run in runs if not run[3]]
    return statistics.median(priced) if priced else None


def collect(env: dict[str, str], root: str, days: int, mapper=map) -> dict:
    """The mined document; raises ValueError, Unavailable or OSError when there is nothing to look in."""
    dirs = project_dirs(root)
    projects = flights.projects_dir(env)
    if not os.path.isdir(projects):
        raise ValueError(f"Claude Code's transcript folder {projects} does not exist")
    cutoff = time.time() - days * 86400
    read = Reader(cache_dir(env, "flight-log"), env)
    groups, openings = defaultdict(list), defaultdict(lambda: defaultdict(lambda: [0, 0.0, 0]))
    no_model = unreadable = 0
    for row in mapper(partial(one, read=read, dirs=dirs, cutoff=cutoff), transcripts(projects, dirs, cutoff)):
        if row == "unreadable":
            unreadable += 1
        elif row is not None and not row["model"]:
            no_model += 1
        elif row is not None:
            groups[row["agent"], row["model"]].append((row["usd"], row["minutes"], row["one"], row["unpriced"]))
            entry = openings[row["agent"]][row["opening"]]
            entry[0], entry[1], entry[2] = entry[0] + 1, entry[1] + row["usd"], entry[2] + row["unpriced"]
    rows = [{"agent": agent, "model": model, "runs": len(runs), "usd": sum(run[0] for run in runs),
             "unpriced": sum(run[3] for run in runs), "median_usd": median_priced(runs),
             "median_minutes": statistics.median(run[1] for run in runs), "one_file": sum(run[2] for run in runs) / len(runs)}
            for (agent, model), runs in groups.items()]
    rows.sort(key=lambda row: (-row["usd"], -row["runs"], row["agent"], row["model"]))
    commonest = {agent: [{"opening": word, "runs": runs, "usd": usd, "unpriced": unpriced} for word, (runs, usd, unpriced)
                         in sorted(openings[agent].items(), key=lambda item: (-item[1][0], -item[1][1], item[0]))[:OPENINGS]]
                 for agent in dict.fromkeys(row["agent"] for row in rows)}
    return {"root": dirs[0], "projects": projects, "days": days, "rows": rows, "openings": commonest, "no_model": no_model,
            "unreadable": unreadable}


def table(cells: list[list[str]]) -> list[str]:
    """Columns padded to their widest cell: the first two to the left, the numbers to the right."""
    widths = [max(len(row[i]) for row in cells) for i in range(len(cells[0]))]
    return ["  ".join(cell.ljust(width) if i < 2 else cell.rjust(width) for i, (cell, width) in enumerate(zip(row, widths))).rstrip()
            for row in cells]


def words(document: dict) -> str:
    out = [f"sub-agent runs of {document['root']}, last {document['days']} days"]
    if document["rows"]:
        out += table([["agent", "model", "runs", "dollars", "median $", "median min", "one file"]] + [
            [row["agent"], row["model"], str(row["runs"]), view.usd(row["usd"], row["unpriced"]), "unpriced" if row["median_usd"] is None else f"${row['median_usd']:,.2f}",
             f"{row['median_minutes']:.1f}", f"{row['one_file']:.0%}"] for row in document["rows"]])
    else:
        out.append(f"none with a readable model under {document['projects']}")
    for agent, found in document["openings"].items():
        out += ["", f"{agent}: commonest openings"]
        out += ["  " + line for line in table([[entry["opening"], "", str(entry["runs"]), view.usd(entry["usd"], entry["unpriced"])]
                                               for entry in found])]
    out += ["", f"runs with no readable model: {document['no_model']}"]
    if document["unreadable"]:
        out.append(f"runs whose transcript could not be read: {document['unreadable']}")
    return "\n".join(out)


def run(root: str, days: int, as_json: bool) -> int:
    env = dict(os.environ)
    try:
        if not os.path.isdir(root):
            raise ValueError(f"{root} is not a folder")
        # Fork keeps `python3 -I`'s path fix-up, as the flights panel's scan does.
        if "fork" in multiprocessing.get_all_start_methods():
            with multiprocessing.get_context("fork").Pool(min(8, os.cpu_count() or 1)) as pool:
                document = collect(env, root, days, partial(pool.imap_unordered, chunksize=4))
        else:
            document = collect(env, root, days)
    except (ValueError, Unavailable, OSError) as error:
        print(f"FAILED mine: {error}", file=sys.stderr)
        return 1
    print(json.dumps(document, indent=1) if as_json else words(document))
    return 0
