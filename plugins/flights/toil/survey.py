"""`survey ROOT`: the project's sub-agent runs, the dear ones picked and written as digests and batches."""
from __future__ import annotations

import json
import os
import statistics
import time
from collections import Counter

from codebase_map.cache import cache_dir
from flight_log import Reader, flights, price, read_meta, transcript
from project_home import make

from . import digest, find
from .study import Fault, digest_path, shorten, usd, write

ENOUGH = 5
HELD_EVERY = 5
SET_UP, SET_UP_BRIEF = ("flights:toil-reader", "flights:toil-judge"), "SET UP BY THE TAILOR COMMAND"  # /flights:tailor's own runs
SMALL = 0.1  # of its type's median
BATCH_RUNS, BATCH_BYTES = 4, 170_000
# The readers' estimated price. shortcut: a fixed shape of a reader's run, fit it to real readers' transcripts when they exist.
READER, READER_START, READER_TURNS, CHARS_PER_TOKEN, OUT_PER_IN = "claude-sonnet-5-6", 30_000, 6, 3.5, 0.25


def found(env: dict[str, str], root: str, cutoff: float) -> tuple[list[dict], list[str], list[str], int]:
    """(every sub-agent run of the project since cutoff, the unreadable ones, what could not be looked in, the account
    folders)."""
    dirs, gaps = find.checkouts(root)
    projects = find.accounts(env)
    if not projects:
        raise Fault("no account folder holds a transcript folder, so nothing could be looked in")
    read = Reader(cache_dir(env, "flight-log"), env)
    out, unreadable = [], []
    for path, meta_path in find.transcripts(find.folders(projects, dirs, gaps)[0], cutoff, gaps):
        summary, meta = read(path), read_meta(meta_path)
        if summary is None or meta is None:
            unreadable.append(f"{path}: {'its transcript' if summary is None else 'its meta file'} cannot be read")
            continue
        cwd = summary["cwd"]
        if not cwd and summary["first_ms"] is None:
            unreadable.append(f"{path}: no line of it can be read")
            continue
        if not cwd or not find.inside(os.path.realpath(cwd), dirs) or summary["first_ms"] is None or summary["first_ms"] < cutoff * 1000:
            continue
        _, total, unpriced = flights.cost(summary)
        _, own, _ = flights.priced(summary["calls"])
        models = {call[1] for call in summary["calls"] if price.model_key(call[1]) not in price.PRICES}
        flight = flights.worktree_of(summary["brief"], cwd)
        out.append({"id": os.path.basename(path)[: -len(".jsonl")].replace("agent-", "", 1), "path": path,
                    "start_ms": summary["first_ms"], "flight": flight[1] if flight else None,
                    "type": str(meta.get("agentType") or "-"), "set_up": meta.get("agentType") in SET_UP or SET_UP_BRIEF in summary["brief"][:200], "usd": total, "own_usd": own,
                    "unpriced": sorted(models) or (["a reading tool's model"] if unpriced else []),
                    "calls": len(summary["calls"]), "minutes": (summary["last_ms"] - summary["first_ms"]) / 60000})
    return out, unreadable, gaps, len(projects)


def looked(env: dict[str, str], root: str, cutoff: float, since: str, every: list[dict], gaps: list[str]) -> str:
    """The line saying which transcript folders were looked in and what that leaves unseen; `gaps` gains what the count of
    the unseen could not read."""
    dirs = find.checkouts(root)[0]
    ours, others = find.folders(find.accounts(env), dirs, [])  # `found` has named what cannot be listed
    seen = {os.path.basename(run["path"])[: -len(".jsonl")] for run in every}
    said = f"looked in {len(ours)} project folder{'' if len(ours) == 1 else 's'} by name; "
    unread: list[str] = []
    count = find.outside(others, dirs, cutoff, seen, unread)
    if count is None:
        return said + f"sub-agents of chats started outside the project are not looked for (counting them takes over {find.LOOK_S} s)"
    gaps += [line for line in unread if line not in gaps]
    said += f"sub-agent runs of chats started outside the project that worked in it since {since}: {count}, not in this study"
    return said + (f" ({len(unread)} could not be read)" if unread else "")


def name(runs: list[dict]) -> None:
    """Each run's `run`: the shortest start of its agent id, eight characters or more, that no other has."""
    ids = [run["id"] for run in runs]
    for run in runs:
        size = 8
        while size < len(run["id"]) and sum(other.startswith(run["id"][:size]) for other in ids) > 1:
            size += 1
        run["run"] = run["id"][:size]


def pick(runs: list[dict], most: int) -> list[dict]:
    """Marks each run `picked`, `held` or `left out` with why; answers the picked and held ones, dearest first by type."""
    eligible: dict[str, list[dict]] = {}
    dollars: Counter = Counter()
    for kind in sorted({run["type"] for run in runs}):
        priced = [run for run in runs if run["type"] == kind and run["calls"] and not run["unpriced"]]
        median = statistics.median(run["usd"] for run in priced) if priced else 0.0
        for run in runs:
            if run["type"] != kind:
                continue
            run["status"] = "left out"
            if run["unpriced"]:
                run["why"] = f"no price for {', '.join(run['unpriced'])}"
            elif not run["calls"]:
                run["why"] = "no priced request"
            else:
                dollars[kind] += run["usd"]
                if round(run["usd"], 9) < round(median * SMALL, 9):
                    run["why"] = "under a tenth of its type's median"
                else:
                    eligible.setdefault(kind, []).append(run)
    for kind in eligible:
        eligible[kind].sort(key=lambda run: (-run["usd"], run["run"]))
    taken: Counter = Counter()
    for _ in range(most):
        # Sainte-Laguë: each next place goes to the type whose dollars are least served.
        open_ = [kind for kind in eligible if taken[kind] < len(eligible[kind])]
        if not open_:
            break
        taken[max(open_, key=lambda kind: (dollars[kind] / (2 * taken[kind] + 1), kind))] += 1
    chosen = []
    for kind in sorted(eligible, key=lambda kind: (-dollars[kind], kind)):
        for run in eligible[kind][taken[kind]:]:
            run["why"] = f"past the {most} runs asked for"
        chosen += eligible[kind][: taken[kind]]
    for at, run in enumerate(chosen):
        run["status"] = "held" if at % HELD_EVERY == HELD_EVERY - 1 else "picked"
    return chosen


def batches(sizes: list[tuple[str, int]]) -> list[list[tuple[str, int]]]:
    """Runs packed largest first: at most 4 runs or 170 KB a batch; a digest larger than that stands alone."""
    out: list[list[tuple[str, int]]] = []
    for item in sorted(sizes, key=lambda item: (-item[1], item[0])):
        for batch in sorted(out, key=lambda batch: sum(size for _, size in batch)):
            if len(batch) < BATCH_RUNS and sum(size for _, size in batch) + item[1] <= BATCH_BYTES:
                batch.append(item)
                break
        else:
            out.append([item])
    return out


def estimate(groups: list) -> float:
    total = 0.0
    for group in groups:
        read = sum(size for _, size in group) / CHARS_PER_TOKEN
        context = int(READER_START + read)
        total += price.call_usd(READER, [0, int(read * OUT_PER_IN), context * READER_TURNS, context, 0], False)
    return total


def run(root: str, since: tuple[int, str], most: int, agents: str, into: str | None) -> int:
    env = dict(os.environ)
    home = env.get("HOME") or ""
    if not os.path.isdir(root):
        raise Fault(f"{root} is not a folder")
    cutoff = time.time() - since[0]
    every, unreadable, gaps, accounts = found(env, root, cutoff)
    unseen = looked(env, root, cutoff, since[1], every, gaps)
    main, seen = find.checkouts(root)[0][0], len(every)
    said = []
    if agents == "flights":
        chats = {os.path.dirname(one["path"]) for one in every if one["set_up"]}
        every = [one for one in every if not one["set_up"] and (one["type"].startswith("flights:") or os.path.dirname(one["path"]) not in chats)]
        runs = [one for one in every if one["type"].startswith("flights:")]
        if len(runs) < ENOUGH:
            said.append(f"every sub-agent type counts: {len(runs)} runs of the flights agents, fewer than {ENOUGH}")
            runs = every
    else:
        kinds = None if agents == "all" else [kind.strip() for kind in agents.split(",")]
        runs = [one for one in every if kinds is None or one["type"] in kinds]
    holes = ([f"unreadable {len(unreadable)}"] + [f"  {shorten(line, home)}" for line in unreadable] if unreadable else []) \
        + [f"could not look: {shorten(line, home)}" for line in gaps] + [unseen] \
        + ([f"left out {seen - len(every)}: runs of chats that set the project up"] if len(every) < seen else [])
    if len(runs) < ENOUGH:
        print("\n".join(holes + [f"NO HISTORY {len(runs)} runs"]))
        return 1
    folder = os.path.abspath(into) if into else os.path.join(make(root, "study"), time.strftime("%Y%m%d-%H%M"))
    if os.path.exists(os.path.join(folder, "runs.json")):
        raise Fault(f"{folder} already holds a study")
    try:  # the folder is this survey's alone: one that ran here before, or runs now, leaves its digests in it
        os.makedirs(os.path.join(folder, "digests"))
    except FileExistsError:
        raise Fault(f"{folder} already holds a study, or a part of one") from None
    name(runs)
    pick(runs, most)
    sizes, broken, unfinished = [], [], []
    for one in runs:
        try:
            with open(one["path"], "rb") as handle:
                requests, brief, bad = transcript.requests(handle)
        except (OSError, ValueError, TypeError) as error:
            holes.append(f"unreadable run {one['run']}: {shorten(str(error), home)}")
            one.update(status="left out", why="its transcript cannot be read")
            continue
        if bad:
            broken.append(f"{one['run']} ({bad} lines)")
        if one["status"] == "left out":
            continue
        if not requests:
            one.update(status="left out", why="no priced request")
            continue
        if any(call["end_ms"] is None for request in requests for call in request["calls"]):
            unfinished.append(one["run"])
        one["bad_lines"] = bad
        one["requests"] = [[*request["tokens"], int(request["fast"]), request["model"], *seconds]
                           for request, seconds in zip(requests, digest.times(requests))]
        told = digest.text(requests, brief, bad, home, main)
        write(digest_path(folder, one["run"]), told)
        if one["status"] == "picked":
            sizes.append((one["run"], len(told.encode("utf-8", "replace"))))
    groups = batches(sizes)
    for at, group in enumerate(groups):
        write(os.path.join(folder, "batches", f"{at:02d}.txt"), "".join(f"{one}\n" for one, _ in group))
    for one in runs:
        one["path"] = shorten(one["path"], home)
    write(os.path.join(folder, "runs.json"), json.dumps({"root": shorten(main, home), "since": since[1], "runs": runs,
                                                        "unreadable": [shorten(line, home) for line in unreadable]}, indent=1) + "\n")
    chosen = [one for one in runs if one["status"] != "left out"]
    total, own = sum(one["usd"] for one in chosen), sum(one["own_usd"] for one in chosen)
    said = [f"found {len(runs)} runs of {shorten(main, home)} since {since[1]} in {accounts} transcript folder{'s' if accounts > 1 else ''}, every account's"] + said
    said += [f"picked {len(chosen)} runs, {usd(total)} ({usd(total - own)} of it the reading tools)",
             f"held {sum(one['status'] == 'held' for one in chosen)} of them for cases"]
    why: dict[str, list[str]] = {}
    for one in runs:
        if one["status"] == "left out":
            why.setdefault(one["why"], []).append(one["run"])
    for reason, names in sorted(why.items()):
        said.append(f"left out {len(names)}: {reason}" + (f" ({', '.join(names)})" if reason.startswith(("no ", "its ")) else ""))
    said += holes
    if broken:
        said.append(f"half-written {len(broken)}: {', '.join(broken)}")
    if unfinished:
        said.append(f"unfinished {len(unfinished)}, a call without a result: {', '.join(unfinished)}")
    said.append(f"readers: about {usd(estimate(groups))} for {len(groups)} batches (an estimate)")
    said.append(f"study: {folder}")
    said += [f"{os.path.join(folder, 'batches', f'{at:02d}.txt')}  {len(group)} runs, {round(sum(size for _, size in group) / 1000)} KB"
             for at, group in enumerate(groups)]
    print("\n".join(said))
    return 0
