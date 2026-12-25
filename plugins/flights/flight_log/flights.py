"""Every flight on the machine, from Claude Code's own transcripts: which agents flew it, when, its status and price.

A flight is the work of `flights:*` agents in one worktree `{repo}/.worktrees/{flight}/`: a `flights:*` agent whose
Agent brief, else whose transcript cwd, names that path flies it, and so does every agent it spawned, at any depth (a
sub-agent's `.meta.json` `toolUseId` is the Agent tool_use of the transcript that started it). Flights group by repo and
flight name across sessions. Its window runs from the first agent's start to the last one's end; its status is the
first word of the last lander's return. The main chat's share is an estimate: each API call of a session that spawned
the flight, stamped inside its window, split evenly among that session's flights whose windows hold the call.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from functools import partial

from . import price

LANDER = "flights:lander"
VERDICTS = ("PASS", "FIXED", "FAIL", "BLOCKED", "REVIEWED")
NO_LANDER = "no lander"
NO_VERDICT = "no verdict"
_WORKTREE = re.compile(r"(/[^\s'\"`<>()|,;]*?)/\.worktrees/([A-Za-z0-9][A-Za-z0-9._-]*)")


def projects_dir(env: dict[str, str]) -> str:
    """Claude Code's transcript folder: `$CLAUDE_CONFIG_DIR/projects`, else `~/.claude/projects`."""
    config = env.get("CLAUDE_CONFIG_DIR") or (os.path.join(env["HOME"], ".claude") if env.get("HOME") else "")
    if not config:
        raise ValueError("neither CLAUDE_CONFIG_DIR nor HOME is set, so there is no transcript folder")
    return os.path.join(config, "projects")


def worktree_of(brief: str, cwd: str) -> tuple[str, str] | None:
    """The (repo, flight) a brief names, else the one a cwd sits in; None when neither names a flight worktree."""
    for text in (brief, cwd + "/"):
        found = _WORKTREE.search(text or "")
        if found:
            return found.group(1), found.group(2).rstrip(".")
    return None


def sessions(projects: str, read_meta):
    """Each session folder holding a `flights:*` sub-agent: (main transcript path, {agent id: (type, toolUseId,
    transcript path)}). read_meta(path) answers a `.meta.json`'s dict, or None where it cannot be read."""
    for project in sorted(os.listdir(projects)):
        top = os.path.join(projects, project)
        if not os.path.isdir(top):
            continue
        for session in sorted(os.listdir(top)):
            folder = os.path.join(top, session, "subagents")
            if not os.path.isdir(folder):
                continue
            agents = {}
            for name in os.listdir(folder):
                if not name.endswith(".meta.json"):
                    continue
                meta = read_meta(os.path.join(folder, name))
                if meta is None:
                    continue
                stem = name[: -len(".meta.json")]
                agents[stem] = (str(meta.get("agentType") or ""), str(meta.get("toolUseId") or ""), os.path.join(folder, stem + ".jsonl"))
            if any(kind.startswith("flights:") for kind, _, _ in agents.values()):
                yield os.path.join(top, session + ".jsonl"), agents


def session_agents(agents: dict, read) -> dict[str, tuple[tuple[str, str], dict, str]]:
    """The agents of one session that fly a flight: {agent id: ((repo, flight), summary, type)}. read(path) answers a
    transcript's summary, or None where it cannot be read; only `flights:*` agents and their descendants are read."""
    summaries = {}
    wanted = [stem for stem, (kind, _, _) in agents.items() if kind.startswith("flights:")]
    while wanted:
        for stem in wanted:
            summaries[stem] = read(agents[stem][2])
        spawned = {tool for summary in summaries.values() if summary for tool in summary["spawned"]}
        wanted = [stem for stem, (_, tool, _) in agents.items() if stem not in summaries and tool in spawned]
    parent = {tool: stem for stem, summary in summaries.items() if summary for tool in summary["spawned"]}
    flown: dict[str, tuple[str, str] | None] = {}

    def flight_of(stem: str, seen: frozenset) -> tuple[str, str] | None:
        if stem in flown:
            return flown[stem]
        kind, tool, _ = agents[stem]
        summary = summaries.get(stem)
        own = worktree_of(summary["brief"], summary["cwd"]) if summary and kind.startswith("flights:") else None
        up = parent.get(tool)
        flown[stem] = own or (flight_of(up, seen | {stem}) if up and up not in seen else None)
        return flown[stem]

    return {stem: (flight, summaries[stem], agents[stem][0]) for stem in summaries
            if summaries[stem] and summaries[stem]["first_ms"] is not None and (flight := flight_of(stem, frozenset()))}


def priced(calls: list) -> tuple[list[int], float, int]:
    """Calls' summed tokens [input, output, cache read, cache write], their priced USD and how many went unpriced."""
    tokens, usd, unpriced = [0, 0, 0, 0], 0.0, 0
    for call in calls:
        part = call[2:7]
        tokens = [tokens[0] + part[0], tokens[1] + part[1], tokens[2] + part[2], tokens[3] + part[3] + part[4]]
        cost = price.call_usd(call[1], part, bool(call[7]))
        if cost is None:
            unpriced += 1
        else:
            usd += cost
    return tokens, usd, unpriced


def cost(summary: dict) -> tuple[list[int], float, int]:
    """What one transcript spent, its reading tools' models with it: its own tokens, the priced USD, how many calls went unpriced."""
    tokens, usd, unpriced = priced(summary["calls"])
    readers = [price.spent_usd(spent) for spent in summary["spent"]]
    return tokens, usd + sum(cost for cost in readers if cost is not None), unpriced + readers.count(None)


def model_of(summary: dict) -> str:
    """The model that answered most of a transcript's calls, "" without one."""
    models = Counter(call[1] for call in summary["calls"])
    return models.most_common(1)[0][0] if models else ""


def status_of(agents: list[dict]) -> str:
    landers = sorted((agent for agent in agents if agent["type"] == LANDER), key=lambda agent: agent["end_ms"])
    if not landers:
        return NO_LANDER
    word = re.sub(r"[^A-Z]", "", landers[-1]["last_text"].upper())
    return word if word in VERDICTS else NO_VERDICT


def session_rows(item, read) -> tuple[str, list, list | None]:
    """One session's flown agents as (main transcript, [((repo, flight), agent row)], the main chat's calls, None where
    its transcript could not be read)."""
    main, agents = item
    session = os.path.basename(main)[: -len(".jsonl")]
    rows = []
    for stem, (key, summary, kind) in session_agents(agents, read).items():
        tokens, usd, unpriced = cost(summary)
        rows.append((key, {"id": stem, "type": kind, "model": model_of(summary),
                           "tokens": tokens, "usd": usd, "unpriced": unpriced, "start_ms": summary["first_ms"],
                           "end_ms": summary["last_ms"], "last_text": summary["last_text"], "session": session}))
    summary = read(main) if rows else None
    return session, rows, summary["calls"] if summary else None


def build(projects: str, read, read_meta, mapper=map) -> list[dict]:
    """Every flight under the transcript folder, newest first; mapper runs session_rows over the sessions (a process
    pool's map in a scan, the builtin in a test)."""
    flights: dict[tuple[str, str], dict] = {}
    mains: list[tuple[list | None, set]] = []
    for session, rows, calls in mapper(partial(session_rows, read=read), list(sessions(projects, read_meta))):
        for key, agent in rows:
            flight = flights.setdefault(key, {"repo": key[0], "project": os.path.basename(key[0]), "flight": key[1],
                                              "agents": [], "sessions": []})
            flight["agents"].append(agent)
            if session not in flight["sessions"]:
                flight["sessions"].append(session)
        if rows:
            mains.append((calls, {key for key, _ in rows}))
    for flight in flights.values():
        flight["agents"].sort(key=lambda agent: agent["start_ms"])
        flight["start_ms"] = flight["agents"][0]["start_ms"]
        flight["end_ms"] = max(agent["end_ms"] for agent in flight["agents"])
        flight["status"] = status_of(flight["agents"])
        flight["agents_usd"] = sum(agent["usd"] for agent in flight["agents"])
        flight["agents_unpriced"] = sum(agent["unpriced"] for agent in flight["agents"])
        flight.update(share_usd=0.0, share_unpriced=0, share_calls=0.0)
    for calls, keys in mains:
        if calls is None:
            # The main chat could not be read: its share is unknown, never $0.
            for key in keys:
                flights[key]["share_unpriced"] += 1
            continue
        share(calls, [flights[key] for key in keys])
    return sorted(flights.values(), key=lambda flight: (-flight["start_ms"], flight["project"], flight["flight"]))


def share(calls: list, session_flights: list[dict]) -> None:
    """Adds each main-chat call's even split to the flights of its session whose windows hold it."""
    for call in calls:
        holders = [flight for flight in session_flights if flight["start_ms"] <= call[0] <= flight["end_ms"]]
        if not holders:
            continue
        _, usd, unpriced = priced([call])
        for flight in holders:
            flight["share_usd"] += usd / len(holders)
            flight["share_unpriced"] += unpriced
            flight["share_calls"] += 1 / len(holders)
