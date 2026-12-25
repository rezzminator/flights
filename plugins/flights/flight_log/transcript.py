"""One Claude Code transcript (`.jsonl`) read into the summary a flight needs, and the per-file cache that keeps it.

A summary is plain JSON: `first_ms` and `last_ms` (the first and last stamped line), `cwd` (the first line's), `brief`
(the first user message's text, the Agent prompt of a sub-agent, cut to BRIEF_CHARS), `calls` (one per API response,
deduplicated by message id: `[ms, model, input, output, cache read, cache write 5m, cache write 1h, fast]`), `spawned`
(the Agent tool_use ids it issued), `spent` (one `[model, input, cache write, cache read, output]` per answer of the scout or
review tool, from the `SPENT` line that ends it) and `last_text` (the first word of its last assistant text). The cache holds one
file per transcript under `{cache}/files/`, keyed by path and valid for one size and mtime: a changed transcript is read
again whole, and an entry no scan used for a week is pruned.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime

# Bumped when the summary's shape changes, so an older entry is never read.
FORMAT = 3
# The brief keeps this many characters: a worktree path sits in a brief's opening lines.
BRIEF_CHARS = 4000
# The tool names that start a sub-agent.
AGENT_TOOLS = ("Agent", "Task")
# The plugin's own tools that ask models, and the line that ends their answers (hooks/ask.ts).
READING_TOOLS = ("mcp__flights__scout", "mcp__flights__review")
SPENT = re.compile(r"(?m)^SPENT (\S+) \d+ answers, tokens: (\d+) input, (\d+) cache write, (\d+) cache read, (\d+) output, \d+ s\s*\Z")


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


def _spent(content, asked: set) -> list[list]:
    """The model and token totals of the reading tools' answers a user line carries; `asked` holds those tools' tool_use ids."""
    out = []
    for part in content if isinstance(content, list) else []:
        if isinstance(part, dict) and part.get("type") == "tool_result" and part.get("tool_use_id") in asked:
            found = SPENT.search(_text_of(part.get("content")))
            if found:
                out.append([found[1], *map(int, found.groups()[1:])])
    return out


def summarize(lines) -> dict:
    """The summary of a transcript's lines (bytes or str); a line that is not JSON is skipped, as Claude Code skips it."""
    summary = {"first_ms": None, "last_ms": None, "cwd": "", "brief": None, "calls": [], "spawned": [], "spent": [], "last_text": ""}
    calls: dict[str, list] = {}
    asked: set = set()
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
        if kind == "user":
            summary["spent"] += _spent(message.get("content"), asked)
        if kind != "assistant":
            continue
        content = message.get("content") if isinstance(message.get("content"), list) else []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") in AGENT_TOOLS and part.get("id"):
                summary["spawned"].append(part["id"])
            if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") in READING_TOOLS and part.get("id"):
                asked.add(part["id"])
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


def requests(lines) -> tuple[list[dict], str, int]:
    """A transcript request by request, for a reading that needs each call with its result: (requests, the brief, the
    lines that are not a JSON object or a request that cannot be read). A request is {id, model, ms, end_ms, tokens [input, output, cache read, cache
    write 5m, cache write 1h], fast, texts, calls: [{id, name, input, ms, end_ms (None without a result), result, error}]}.
    """
    out: list[dict] = []
    by_id: dict = {}
    calls: dict = {}
    brief, bad = None, 0
    for raw in lines:
        try:
            line = json.loads(raw)
        except ValueError:
            bad += 1 if raw.strip() else 0
            continue
        if not isinstance(line, dict):
            bad += 1
            continue
        message, kind, ms = line.get("message"), line.get("type"), parse_ms(line.get("timestamp"))
        if not isinstance(message, dict) or ms is None:
            bad += kind == "assistant"  # what it cost is left out, so it is counted
            continue
        content = message.get("content") if isinstance(message.get("content"), list) else []
        parts = [part for part in content if isinstance(part, dict)]
        if kind == "user":
            if brief is None:
                brief = _text_of(message.get("content"))
            for part in parts:
                call = calls.get(part.get("tool_use_id")) if part.get("type") == "tool_result" else None
                if call:
                    call.update(end_ms=ms, result=_text_of(part.get("content")), error=bool(part.get("is_error")))
        model = message.get("model")
        if kind != "assistant" or not isinstance(model, str) or model.startswith("<"):
            bad += kind == "assistant" and not isinstance(model, str) and "usage" in message
            continue
        key = message.get("id") or f"line-{len(out)}"
        if key not in by_id:
            by_id[key] = {"id": key, "model": model, "ms": ms, "end_ms": ms, "tokens": [0, 0, 0, 0, 0], "fast": False, "texts": [], "calls": []}
            out.append(by_id[key])
        request = by_id[key]
        request["end_ms"] = ms
        usage = message.get("usage")
        if isinstance(usage, dict):
            try:
                request["tokens"], request["fast"] = _usage_tokens(usage), usage.get("speed") == "fast"
            except (ValueError, TypeError):
                bad += 1
        for part in parts:
            if part.get("type") == "text" and str(part.get("text") or "").strip():
                request["texts"].append(str(part["text"]).strip())
            elif part.get("type") == "tool_use" and part.get("id") and part["id"] not in calls:
                given = part.get("input") if isinstance(part.get("input"), dict) else {}
                calls[part["id"]] = {"id": part["id"], "name": str(part.get("name") or ""), "input": given, "ms": ms, "end_ms": None,
                                     "result": "", "error": False}
                request["calls"].append(calls[part["id"]])
    # A request without a prompt is none that was billed.
    return [one for one in out if sum(one["tokens"]) - one["tokens"][1] > 0], brief or "", bad
