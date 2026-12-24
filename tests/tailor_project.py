"""A throwaway project for the tests of `tailor`: a repository with commits of known dates, the transcripts of past agent runs in
it, a lane, and a fake `claude` that does what a brief tells it to. It stands outside /tmp, which a replay's sandbox replaces.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from unittest import mock

from tailor.__main__ import main

NOTE = "one\ntwo\nthree\n"
T0 = 1767225600  # 2026-01-01T00:00:00Z
AGENT = "---\nname: fixer\n---\nFix one line.\n"
# The relay chat and the agent it starts, by the brief: each line after `$ ` is a command the agent runs.
CLAUDE = r'''#!{python}
import json, os, subprocess, sys, time
mode = os.environ.get("FAKE_CLAUDE", "")
with open(sys.argv[sys.argv.index("--settings") + 1]) as handle:
    hook = json.load(handle)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
def ask(**call):
    said = subprocess.run(["sh", "-c", hook], input=json.dumps(call), capture_output=True, text=True, check=True).stdout
    return json.loads(said)["hookSpecificOutput"] if said else None
wanted = {{"subagent_type": "other", "description": "job", "prompt": "JOB"}}
calls = [ask(tool_name="Bash", tool_input={{}}), ask(tool_name="Agent", tool_input=wanted), ask(tool_name="Agent", tool_input=wanted),
         ask(tool_name="Bash", tool_input={{}}, agent_id="a1")]
folder = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects", "p", "s1")
os.makedirs(os.path.join(folder, "subagents"))
def row(kind, content, model="claude-opus-5-6", **more):
    message = {{"role": kind, "content": content}}
    if kind == "assistant":
        message.update(id="m%d" % time.monotonic_ns(), model=model, usage={{"input_tokens": 100000, "output_tokens": 0}})
    return json.dumps({{"type": kind, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), "cwd": os.getcwd(), "message": message, **more}}) + "\n"
def agent(name, kind, call, rows):
    with open(os.path.join(folder, "subagents", "agent-%s.meta.json" % name), "w") as handle:
        json.dump({{"agentType": kind, "toolUseId": call}}, handle)
    with open(os.path.join(folder, "subagents", "agent-%s.jsonl" % name), "w") as handle:
        handle.writelines(rows)
with open(os.path.join(folder + ".jsonl"), "w") as handle:
    handle.write(row("assistant", [{{"type": "text", "text": "the relay's own"}}], "claude-haiku-5-5"))
if mode != "silent":
    job = calls[1]["updatedInput"]
    if mode == "hang":
        agent("a1", job["subagent_type"], "c1", [row("user", job["prompt"]), row("assistant", [{{"type": "tool_use", "id": "b1", "name": "Bash", "input": {{"command": "sleep 60"}}}}])])
        time.sleep(60)
    out = ""
    for line in job["prompt"].splitlines():
        if line.startswith("$ "):
            ran = subprocess.run(line[2:], shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            out += "%d %s" % (ran.returncode, ran.stdout or "\n")
    rows = [row("user", job["prompt"]), row("assistant", [{{"type": "tool_use", "id": "c2", "name": "Agent", "input": {{}}}}]), row("user", [{{"type": "tool_result", "tool_use_id": "c2"}}]),
            row("assistant", [{{"type": "text", "text": out + "done"}}], "claude-unheard-9" if mode == "unpriced" else "claude-opus-5-6")]
    if mode == "api":
        rows[-1] = row("assistant", [{{"type": "text", "text": "API Error: 529 overloaded"}}], "<synthetic>", isApiErrorMessage=True)
    agent("a1", job["subagent_type"], "c1", rows)
    agent("a2", "helper", "c2", [row("user", "help"), row("assistant", [{{"type": "text", "text": "ok"}}], "claude-sonnet-5-6")])
login = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], ".credentials.json")
print(json.dumps({{"result": "DONE", "calls": calls, "login": json.load(open(login)) if os.path.exists(login) else None}}))
'''


def install(config, base, plugin, files, market="local", directory=True):
    """A plugin as Claude Code records an installed one, enabled: of a directory marketplace, read from the marketplace's own folder,
    else from its install path in the cache; the folder."""
    def write(path, held):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(held if isinstance(held, str) else json.dumps(held))

    def read(path, empty):
        if not os.path.isfile(path):
            return empty
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    cache = os.path.join(config, "plugins", "cache", market, plugin, "1.0.0")
    location = os.path.join(base, "markets", market)
    folder = os.path.join(location, "plugins", plugin) if directory else cache
    for name, held in files.items():
        write(os.path.join(folder, name), held)
    if directory:  # the cache holds a copy Claude Code does not read
        for name, held in files.items():
            write(os.path.join(cache, name), "stale copy" if name.endswith(".md") else held)
        listing = os.path.join(location, ".claude-plugin", "marketplace.json")
        listed = read(listing, {"name": market, "plugins": []})
        listed["plugins"].append({"name": plugin, "source": f"./plugins/{plugin}"})
        write(listing, listed)
    known = os.path.join(config, "plugins", "known_marketplaces.json")
    source = {"source": "directory", "path": location} if directory else {"source": "github", "repo": "a/b"}
    write(known, {**read(known, {}), market: {"source": source, "installLocation": location}})
    installed = os.path.join(config, "plugins", "installed_plugins.json")
    held = read(installed, {"version": 2, "plugins": {}})
    held["plugins"][f"{plugin}@{market}"] = [{"scope": "user", "installPath": cache, "version": "1.0.0"}]
    write(installed, held)
    settings = os.path.join(config, "settings.json")
    said = read(settings, {})
    write(settings, {**said, "enabledPlugins": {**said.get("enabledPlugins", {}), f"{plugin}@{market}": True}})
    return folder


class TailorProject:
    """A mixin of a TestCase: self.root is the project, self.lane its one lane's folder."""

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="flights-tailor-", dir="/var/tmp"))
        self.addCleanup(shutil.rmtree, self.base)
        self.root, self.home = os.path.join(self.base, "app"), os.path.join(self.base, "home")
        self.config, self.bin = os.path.join(self.home, ".claude"), os.path.join(self.base, "bin")
        self.lane = os.path.join(self.root, ".flights", "lanes", "line")
        self.projects = os.path.join(self.config, "projects")
        self.state = os.path.join(self.base, "state", "flights", "tailor", self.root.replace("/", "-").replace("_", "-"), "line")
        os.makedirs(self.projects)
        env = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "HOME": self.home, "CLAUDE_CONFIG_DIR": self.config, "GIT_CONFIG_NOSYSTEM": "1",
               "XDG_CACHE_HOME": os.path.join(self.base, "cache"), "XDG_STATE_HOME": os.path.join(self.base, "state"),
               "PLUGIN_LOG_DIR": os.path.join(self.base, "logs"), "FAKE_CLAUDE": ""}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("FLIGHTS_LANES_DIR", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_ALLOW_PROTOCOL"):
            os.environ.pop(name, None)
        self.put(os.path.join(self.bin, "claude"), CLAUDE.format(python=sys.executable), 0o755)
        self.repository(self.root, {"note.txt": NOTE, "crlf.txt": NOTE.replace("\n", "\r\n"), ".claude/agents/fixer.md": AGENT, ".gitignore": ".flights/\n"})

    def put(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.chmod(path, mode)

    def get(self, path):
        with open(path, encoding="utf-8", newline="") as handle:
            return handle.read()

    def git(self, at, *args, seconds=0):
        date = f"@{T0 + seconds} +0000"
        return subprocess.run(["git", "-C", at, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "protocol.file.allow=always", *args], check=True,
                              capture_output=True, text=True, timeout=60,
                              env={**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}).stdout.strip()

    def repository(self, at, files):
        """A repository with these files committed at T0, and the bare one it was pushed to."""
        os.makedirs(at)
        self.git(at, "init", "-q", "-b", "main")
        self.commit(at, files, "base", 0)
        self.git(self.base, "clone", "-q", "--bare", at, at + "-origin.git")
        self.git(at, "remote", "add", "origin", at + "-origin.git")

    def commit(self, at, files, message, seconds):
        for name, text in files.items():
            self.put(os.path.join(at, name), text)
        self.git(at, "add", "-A")
        self.git(at, "commit", "-qm", message, seconds=seconds)
        return self.git(at, "rev-parse", "HEAD")

    def agent(self, name, brief, *steps, start=100, cwd=None, kind="fixer", answer="done"):
        """A past run of 10 seconds: its brief, its steps (rows of a call or a result), its answer."""
        def stamp(at):
            return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(T0 + at))

        rows = [{"type": "user", "timestamp": stamp(start), "message": {"role": "user", "content": brief}},
                *({"timestamp": stamp(start + 5), **step} for step in steps),
                {"type": "assistant", "timestamp": stamp(start + 10), "message": {
                    "role": "assistant", "id": name, "model": "claude-opus-5-6", "usage": {"input_tokens": 100000},
                    "content": [{"type": "text", "text": answer}] if answer else [{"type": "tool_use", "id": "x", "name": "Read", "input": {}}]}}]
        folder = os.path.join(self.projects, self.root.replace("/", "-").replace("_", "-"), "s1", "subagents")
        self.put(os.path.join(folder, f"agent-{name}.jsonl"), "".join(json.dumps({"cwd": cwd or self.root, **row}) + "\n" for row in rows))
        self.put(os.path.join(folder, f"agent-{name}.meta.json"), json.dumps({"agentType": kind, "toolUseId": name}))

    def edit(self, path, old, new, at=1, original=None):
        """The result of an Edit of one line."""
        patch = [{"oldStart": at, "lines": ["-" + old, "+" + new]}]
        return {"type": "user", "message": {"role": "user", "content": []}, "toolUseResult": {
            "filePath": os.path.join(self.root, path), "oldString": old, "newString": new, "originalFile": original, "structuredPatch": patch}}

    def shell(self, command):
        return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "b", "name": "Bash", "input": {"command": command}}]}}

    def settle(self, check="#!/bin/sh\nexit 0\n", **settings):
        """Writes the lane."""
        held = {"lane": "line", "job": "change a line", "standard": "fixer", "select": {"agent": "fixer"}, "rewind": "edit", "verdict": None, **settings}
        self.put(os.path.join(self.lane, "lane.json"), json.dumps(held))
        self.put(os.path.join(self.lane, "check"), check, 0o755)

    def tailor(self, verb, *words):
        """(exit code, stdout, stderr) of a verb, this test's own folder written BASE."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([verb, self.root, *words])
        return code, out.getvalue().replace(self.base, "BASE"), err.getvalue().replace(self.base, "BASE")

    def held(self, name, *place):
        """A file of the lane's state folder."""
        return self.get(os.path.join(self.state, name, *place))
