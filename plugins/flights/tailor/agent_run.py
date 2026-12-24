"""One recorded sub-agent run, read from its transcript and those of the agents it spawned: its brief, how it ended, what it
changed with the edit tools and what its shell commands may have changed.

Claude Code writes the file as it stood (`originalFile`) into an edit's result only sometimes; the changed text and the
lines it hit (`structuredPatch`) always.
"""

from __future__ import annotations

import json
import os
import re
import shlex
from dataclasses import dataclass, field

from flight_log import read_meta
from flight_log.transcript import AGENT_TOOLS, _text_of, parse_ms

DONE, API_ERROR, UNFINISHED = "done", "api error", "unfinished"


@dataclass
class Edit:
    ms: int
    path: str
    old: str | None  # None: the whole file was written
    new: str
    everywhere: bool
    original: str | None  # None: not recorded, or no such file (creates)
    creates: bool
    patch: list


@dataclass
class Run:
    path: str
    agent_id: str
    brief: str = ""
    cwd: str = ""
    start_ms: int = 0
    end_ms: int = 0
    ended: str = UNFINISHED
    answer: str = ""
    edits: list = field(default_factory=list)
    shell: list = field(default_factory=list)  # (ms, cwd, command)
    commits: list = field(default_factory=list)  # {"sha", "branch"} of each commit its shell results name
    files: list = field(default_factory=list)  # its transcript, then those of every agent it spawned


def rows(path: str):
    """The transcript's lines that are JSON objects."""
    with open(path, encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def _edits(result: dict, ms: int):
    path, original = result.get("filePath"), result.get("originalFile", result.get("originalFileContents"))
    if not isinstance(path, str) or "structuredPatch" not in result:
        return
    patch = result["structuredPatch"] if isinstance(result["structuredPatch"], list) else []
    if isinstance(result.get("edits"), list):  # MultiEdit: its edits in order, the file as it stood before the first
        for one in result["edits"]:
            yield Edit(ms, path, one.get("old_string", ""), one.get("new_string", ""), bool(one.get("replace_all")), original, False, [])
            original = None
    elif isinstance(result.get("content"), str):
        yield Edit(ms, path, None, result["content"], False, original, result.get("type") == "create", patch)
    elif isinstance(result.get("newString"), str):
        # An edit of nothing into something writes a new file.
        yield Edit(ms, path, result.get("oldString") or "", result["newString"], bool(result.get("replaceAll")), original,
                   not result.get("oldString") and not original, patch)


def _read(run: Run, path: str) -> set:
    """Adds one transcript to the run; the ids of the Agent calls it made."""
    spawned, own, cwd = set(), path == run.path, run.cwd
    run.files.append(path)
    for row in rows(path):
        ms, message = parse_ms(row.get("timestamp")) or 0, row.get("message")
        cwd = row.get("cwd") or cwd
        content = message.get("content") if isinstance(message, dict) else None
        if own:
            run.cwd = run.cwd or cwd
            run.start_ms = run.start_ms or ms
            run.end_ms = max(run.end_ms, ms)
            if row.get("type") == "user" and not run.brief:
                run.brief = _text_of(content)
        result = row.get("toolUseResult")
        if isinstance(result, dict):
            run.edits += _edits(result, ms)
            made = (result.get("gitOperation") or {}).get("commit") if isinstance(result.get("gitOperation"), dict) else None
            if isinstance(made, dict) and made.get("sha"):
                run.commits.append(made)
        if row.get("type") == "user" and own:
            run.ended = UNFINISHED
        if row.get("type") != "assistant" or not isinstance(message, dict):
            continue
        parts = [part for part in content if isinstance(part, dict)] if isinstance(content, list) else []
        for part in parts:
            if part.get("type") == "tool_use" and part.get("name") in AGENT_TOOLS:
                spawned.add(part.get("id"))
            if part.get("type") == "tool_use" and part.get("name") == "Bash" and isinstance(part.get("input"), dict):
                run.shell.append((ms, cwd, str(part["input"].get("command") or "")))
        if own:
            text = _text_of(content).strip()
            run.answer = text or run.answer
            run.ended = (API_ERROR if row.get("isApiErrorMessage") else UNFINISHED if any(part.get("type") == "tool_use" for part in parts)
                         else DONE if text else run.ended)
    return spawned


def read(path: str, siblings: dict[str, str] | None = None) -> Run:
    """The run of a transcript; `siblings` = {the Agent call that started it: transcript} of its session's agents, found
    beside it when not given."""
    run = Run(path, re.sub(r"^agent-|\.jsonl$", "", os.path.basename(path)))
    if siblings is None:
        siblings = {}
        folder = os.path.dirname(path)
        for name in os.listdir(folder):
            if name.endswith(".meta.json"):
                meta = read_meta(os.path.join(folder, name)) or {}
                siblings[str(meta.get("toolUseId") or "")] = os.path.join(folder, name[: -len(".meta.json")] + ".jsonl")
    wanted, seen = _read(run, path), {path}
    while wanted:
        found = [siblings[call] for call in wanted if call in siblings and siblings[call] not in seen and os.path.isfile(siblings[call])]
        seen |= set(found)
        wanted = {call for one in found for call in _read(run, one)}
    run.edits.sort(key=lambda edit: edit.ms)
    return run


_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1([^\n]*)\n(.*?)(?:\n[ \t]*\2[ \t]*(?=\n|$|\))|\Z)", re.S)
_CODE_WRITES = re.compile(r"write_text|write_bytes|\.write\(|writeFile|open\([^)]*,\s*['\"][wax+]|os\.(?:rename|replace|remove|unlink)|shutil\.")
_GIT_WRITES = {"mv", "rm", "apply", "checkout", "restore", "stash", "reset", "merge", "revert", "cherry-pick", "pull", "switch", "rebase", "clean"}
_REWRITES = {"--write", "--fix", "-w"}
_ALL = {"rm", "touch", "tee", "truncate", "rmdir", "patch", "unlink", "shred"}  # each word a file it changes
_LAST = {"cp", "mv", "ln", "install", "rsync"}  # the last word is where it writes
_BEFORE = {"env", "nohup", "sudo", "time", "xargs"}  # words that run the command after them


def writes_in(command: str, cwd: str, root: str) -> str | None:
    """The part of a shell command that may change a file below root, None when it sees none. It errs towards yes on a place: one it
    cannot work out counts as the project's.

    shortcut: only the writes it knows count, so another command (mkdir, chmod, tar, make, a script the project holds) or one
    behind a shell keyword (`do`, `then`) gives None, add it when a run that wrote that way is rewound as if it had not."""
    bodies = [found[4] for found in _HEREDOC.finditer(command)]
    bare = _HEREDOC.sub(lambda found: " " + found[3] + "\n", command)
    if re.search(r"\b(python3?|node|ruby|perl)\b", bare) and any(_CODE_WRITES.search(body) for body in [*bodies, bare]):
        return "a program that writes files"
    try:
        lexer = shlex.shlex(bare.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lexer.commenters, lexer.whitespace_split = "", True
        words = list(lexer)
    except ValueError:
        words = bare.split()
    here, names = cwd or root, {}

    def is_ours(word: str) -> bool:
        word = re.sub(r"\$\{?(\w+)\}?", lambda found: names.get(found[1], found[0]), word)
        if "$" in word or "`" in word:
            return True
        place = os.path.normpath(os.path.join(here, os.path.expanduser(word)))
        return place == root or place.startswith(root + os.sep)

    step: list[str] = []
    for word in [*words, ";"]:
        if not re.fullmatch(r"[;&|()]+", word):
            step.append(word)
            continue
        while step and (re.match(r"\w+=", step[0]) or step[0] in _BEFORE):
            name, is_set, value = step.pop(0).partition("=")
            if is_set:
                names[name] = value
        for at, one in enumerate(step):
            if re.fullmatch(r"&?>[>|]?&?", one) and at + 1 < len(step) and not re.fullmatch(r"\d+|-|/dev/\w+", step[at + 1]) and is_ours(step[at + 1]):
                return " ".join(step)
        plain = [one for one in step[1:] if not one.startswith("-") and not re.fullmatch(r"\d|[&<>|]+", one)]
        verb = os.path.basename(step[0]) if step else ""
        if verb == "cd" and plain:
            here = os.path.join(here, os.path.expanduser(re.sub(r"\$\{?(\w+)\}?", lambda found: names.get(found[1], found[0]), plain[0])))
        elif verb == "git":
            rest = [one for at, one in enumerate(step[1:], 1) if not one.startswith("-") and step[at - 1] not in ("-C", "-c")]
            place = step[step.index("-C") + 1] if "-C" in step[:-1] else "."
            if rest and rest[0] in _GIT_WRITES and is_ours(place) and not (rest[0] == "stash" and rest[1:2] in (["list"], ["show"])):
                return " ".join(step)
        elif (verb == "find" and "-delete" in step and is_ours(plain[0] if plain else ".")
              or verb in _ALL and any(map(is_ours, plain)) or verb in _LAST and plain and is_ours(plain[-1])
              or verb in ("sed", "perl") and any(re.match(r"-\w*i|--in-place", one) for one in step[1:]) and any(map(is_ours, plain[1:]))
              or verb not in ("grep", "rg", "wc", "diff", "test") and _REWRITES & set(step) and is_ours(".")):
            return " ".join(step)
        step = []
    return None
