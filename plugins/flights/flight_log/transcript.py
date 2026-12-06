"""One Claude Code transcript (`.jsonl`) read into the summary a flight needs, and the per-file cache that keeps it.

A summary is plain JSON: `first_ms` and `last_ms` (the first and last stamped line), `cwd` (the first line's), `brief`
(the first user message's text, the Agent prompt of a sub-agent, cut to BRIEF_CHARS), `calls` (one per API response,
deduplicated by message id: `[ms, model, input, output, cache read, cache write 5m, cache write 1h, fast]`), `spawned`
(the Agent tool_use ids it issued) and `last_text` (the first word of its last assistant text). The cache holds one
file per transcript under `{cache}/files/`, keyed by path and valid for one size and mtime: a changed transcript is read
again whole, and an entry no scan used for a week is pruned.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime

# Bumped when the summary's shape changes, so an older entry is never read.
FORMAT = 1
# The brief keeps this many characters: a worktree path sits in a brief's opening lines.
BRIEF_CHARS = 4000
# The tool names that start a sub-agent.
AGENT_TOOLS = ("Agent", "Task")


def parse_ms(stamp) -> int | None:
    """An ISO-8601 timestamp (`2026-12-06T10:00:00.000Z`) as epoch milliseconds; None when it is not one."""
    if not isinstance(stamp, str):
        return None
    try:
        return int(datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text")
    return ""


def _usage_tokens(usage: dict) -> list[int]:
    made = usage.get("cache_creation")
    plain_write = int(usage.get("cache_creation_input_tokens") or 0)
    if isinstance(made, dict):
        write_1h = int(made.get("ephemeral_1h_input_tokens") or 0)
        write_5m = int(made.get("ephemeral_5m_input_tokens") or 0)
    else:
        # An older line names no split: its writes go as five-minute ones, the default.
        write_1h, write_5m = 0, plain_write
    return [int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0),
            int(usage.get("cache_read_input_tokens") or 0), write_5m, write_1h]


def summarize(lines) -> dict:
    """The summary of a transcript's lines (bytes or str); a line that is not JSON is skipped, as Claude Code skips it."""
    summary = {"first_ms": None, "last_ms": None, "cwd": "", "brief": None, "calls": [], "spawned": [], "last_text": ""}
    calls: dict[str, list] = {}
    for raw in lines:
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(line, dict):
            continue
        ms = parse_ms(line.get("timestamp"))
        if ms is not None:
            summary["first_ms"] = ms if summary["first_ms"] is None else min(summary["first_ms"], ms)
            summary["last_ms"] = ms if summary["last_ms"] is None else max(summary["last_ms"], ms)
        if not summary["cwd"] and isinstance(line.get("cwd"), str):
            summary["cwd"] = line["cwd"]
        message = line.get("message")
        if not isinstance(message, dict):
            continue
        kind = line.get("type")
        if kind == "user" and summary["brief"] is None:
            summary["brief"] = _text_of(message.get("content"))[:BRIEF_CHARS]
        if kind != "assistant":
            continue
        content = message.get("content") if isinstance(message.get("content"), list) else []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") in AGENT_TOOLS and part.get("id"):
                summary["spawned"].append(part["id"])
        text = _text_of(content).split()
        if text:
            summary["last_text"] = text[0]
        model, usage = message.get("model"), message.get("usage")
        if not isinstance(model, str) or model.startswith("<") or not isinstance(usage, dict) or ms is None:
            continue
        # Claude Code writes one line per content block of a response, each carrying its usage: the last one stands.
        key = message.get("id") or f"line-{len(calls)}"
        first = calls[key][0] if key in calls else ms
        calls[key] = [first, model] + _usage_tokens(usage) + [1 if usage.get("speed") == "fast" else 0]
    summary["calls"] = list(calls.values())
    if summary["brief"] is None:
        summary["brief"] = ""
    return summary


def entry_path(cache_dir: str, path: str) -> str:
    return os.path.join(cache_dir, "files", hashlib.sha256(path.encode()).hexdigest()[:40] + ".json")


def load(cache_dir: str, path: str, size: int, mtime_ns: int) -> dict | None:
    """The cached summary of path at this size and mtime; None when there is none or the cache cannot be read, so the
    transcript is read instead."""
    try:
        with open(entry_path(cache_dir, path), encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(stored, dict) or [stored.get(k) for k in ("format", "path", "size", "mtime_ns")] != [FORMAT, path, size, mtime_ns]:
        return None
    return stored.get("summary")


def read(cache_dir: str, path: str) -> tuple[dict, OSError | None]:
    """The summary of one transcript, and the error that kept it from the cache, if any. A summary read is stored for the
    next scan; a cache hit refreshes its entry's mtime, so the scan's prune keeps it. An unreadable transcript raises
    OSError, a malformed one ValueError or TypeError."""
    stat = os.stat(path)
    target = entry_path(cache_dir, path)
    cached = load(cache_dir, path, stat.st_size, stat.st_mtime_ns)
    if cached is not None:
        try:
            os.utime(target)
        except OSError as error:
            return cached, error
        return cached, None
    with open(path, "rb") as handle:
        summary = summarize(handle)
    from codebase_map.cache import write_file
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        write_file(target, json.dumps({"format": FORMAT, "path": path, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns,
                                       "summary": summary}))
    except OSError as error:
        return summary, error
    return summary, None
