"""The panel's words: each flight as its list row's cells and its detail's lines, every number formatted here so the
panel only pads and colours them."""

from __future__ import annotations

import time

LIST_HEADER = ["when", "project", "flight", "status", "agents", "total"]
AGENT_HEADER = ["agent", "model", "input", "output", "cache read", "cache write", "price", "time"]
SHARE_NOTE = "estimate: the main chat's calls inside the window, split evenly among its flights then"


def when(ms: int) -> str:
    """Local date and minute."""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ms / 1000))


def span(ms: int) -> str:
    seconds = max(0, round(ms / 1000))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m {seconds:02d}s" if minutes else f"{seconds}s"


def tokens(count: int) -> str:
    if count >= 1_000_000:
        return f"{count / 1_000_000:.2f}M"
    if count >= 1_000:
        return f"{count / 1_000:.1f}k"
    return str(count)


def usd(amount: float, unpriced: int) -> str:
    """A price; `unpriced` where no call of it had a price, `+ unpriced` where some had none: never a false $0."""
    if unpriced and amount == 0:
        return "unpriced"
    text = f"${amount:,.2f}"
    return f"{text} + unpriced" if unpriced else text


def total(flight: dict) -> str:
    return usd(flight["agents_usd"] + flight["share_usd"], flight["agents_unpriced"] + flight["share_unpriced"])


def key(flight: dict) -> str:
    return f"{flight['repo']}#{flight['flight']}"


def row(flight: dict) -> dict:
    return {"key": key(flight), "status": flight["status"],
            "cells": [when(flight["start_ms"]), flight["project"], flight["flight"], flight["status"],
                      str(len(flight["agents"])), total(flight)]}


def detail(flight: dict) -> dict:
    agents = [[agent["type"].removeprefix("flights:"),
               agent["model"] or "-", *[tokens(count) for count in agent["tokens"]],
               usd(agent["usd"], agent["unpriced"]), span(agent["end_ms"] - agent["start_ms"])]
              for agent in flight["agents"]]
    return {
        "key": key(flight),
        "title": f"{flight['project']} · {flight['flight']}",
        "status": flight["status"],
        "facts": [["window", f"{when(flight['start_ms'])} → {when(flight['end_ms'])}"],
                  ["duration", span(flight["end_ms"] - flight["start_ms"])],
                  ["repo", flight["repo"]],
                  ["main chat", ", ".join(sorted(flight["sessions"]))]],
        "header": AGENT_HEADER,
        "agents": agents,
        "lines": [["agents", usd(flight["agents_usd"], flight["agents_unpriced"]), f"{len(flight['agents'])} agent{'s' if len(flight['agents']) != 1 else ''}"],
                  ["main-chat share", usd(flight["share_usd"], flight["share_unpriced"]),
                   f"{SHARE_NOTE} ({flight['share_calls']:.1f} calls)"],
                  ["total", total(flight), "agents exact, main-chat share estimated"]],
    }
