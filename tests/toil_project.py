"""A throwaway project for the tests of `toil`: a home with two account folders and made-up sub-agent transcripts."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import time
from unittest import mock

from toil.__main__ import main

SONNET = "claude-sonnet-5-6"


def stamp(at):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(at))


class ToilProject:
    """A mixin of a TestCase: self.root is the project, self.study a study folder not yet made."""

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="flights-toil-"))
        self.addCleanup(shutil.rmtree, self.base)
        self.home = os.path.join(self.base, "home")
        self.root = os.path.join(self.home, "app")
        self.study = os.path.join(self.base, "study")
        os.makedirs(os.path.join(self.root, ".git"))
        os.makedirs(os.path.join(self.home, ".claude", "projects"))
        self.now = int(time.time()) - 3600
        env = {"HOME": self.home, "CLAUDE_CONFIG_DIR": os.path.join(self.home, ".claude"),
               "XDG_CACHE_HOME": os.path.join(self.base, "cache"), "PLUGIN_LOG_DIR": os.path.join(self.base, "logs")}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def read(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as handle:
            return handle.read()

    def folder(self, account=".claude", session="s1", started=None):
        name = "".join(c if c.isalnum() else "-" for c in started or self.root)
        return os.path.join(self.home, account, "projects", name, session, "subagents")

    def agent(self, name, requests=None, kind="flights:foreman", model=SONNET, start=0, cwd=None, brief="Do the job.",
              account=".claude", session="s1", tail="", started=None):
        """A past run. A request is (cache write, cache read, output) with an optional list of (command, result) calls;
        request i happens `start` + 100 i seconds after self.now."""
        cwd = cwd or self.root
        rows = [{"type": "user", "timestamp": stamp(self.now + start), "message": {"role": "user", "content": brief}}]
        for at, request in enumerate(requests if requests is not None else [(100000, 0, 1000)]):
            write, read, out, *calls = request
            when = self.now + start + 100 * at
            usage = {"input_tokens": 0, "cache_creation_input_tokens": write, "cache_read_input_tokens": read, "output_tokens": out}
            content = [{"type": "tool_use", "id": f"{name}-{at}-{n}", "name": "Bash", "input": {"command": command}}
                       for n, (command, _) in enumerate(calls[0] if calls else [])] or [{"type": "text", "text": f"step {at} of {name}"}]
            rows.append({"type": "assistant", "timestamp": stamp(when), "message": {
                "role": "assistant", "id": f"{name}-{at}", "model": model, "usage": usage, "content": content}})
            for n, (_, result) in enumerate(calls[0] if calls else []):
                if result is not None:
                    rows.append({"type": "user", "timestamp": stamp(when), "message": {"role": "user", "content": [
                        {"type": "tool_result", "tool_use_id": f"{name}-{at}-{n}", "content": result}]}})
        folder = self.folder(account, session, started)
        self.put(os.path.join(folder, f"agent-{name}.jsonl"), "".join(json.dumps({"cwd": cwd, **row}) + "\n" for row in rows) + tail)
        self.put(os.path.join(folder, f"agent-{name}.meta.json"), json.dumps({"agentType": kind, "toolUseId": name}))

    def toil(self, *args):
        """(exit code, printed text)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main([str(arg) for arg in args])
        return code, out.getvalue()

    def runs(self):
        return {run["run"]: run for run in json.loads(self.read(self.study, "runs.json"))["runs"]}

    def row(self, first, last, quote, judgment="none", **more):
        return json.dumps({"from": first, "to": last, "chore": "find callers", "question": "who calls f?", "by_hand": "grep f(",
                           "answer": "two", "judgment": judgment, "trouble": "", "script": "", "quote": quote, **more})

    def rows(self, run, *lines):
        self.put(os.path.join(self.study, "rows", run + ".jsonl"), "".join(line + "\n" for line in lines))
