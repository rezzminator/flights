"""Tests for `tailor mine`: a transcript tree built here, read by the door's `run`, its whole output compared."""

import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from unittest import mock

from tailor import mine

OPUS, SONNET, UNKNOWN = "claude-opus-5-5", "claude-sonnet-5-5", "claude-unknown-9"
MILLION = 1_000_000


def stamp(seconds_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - seconds_ago))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def edit(call, target, is_refused=False):
    return [{"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": call, "name": "Edit", "input": {"file_path": target}}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": call, "content": "x", **({"is_error": True} if is_refused else {})}]}}]


class MineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = os.path.realpath(temp.name)
        self.root = os.path.join(self.tmp, "app")
        self.tree = os.path.join(self.tmp, "trees", "side")
        write(os.path.join(self.root, ".git", "worktrees", "side", "gitdir"), os.path.join(self.tree, ".git") + "\n")
        self.projects = os.path.join(self.tmp, "config", "projects")
        os.makedirs(self.projects)
        env = {"CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "config"), "XDG_CACHE_HOME": os.path.join(self.tmp, "cache"),
               "PLUGIN_LOG_DIR": os.path.join(self.tmp, "logs")}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def agent(self, name, kind, description, cwd, model="", minutes=1, tokens=None, lines=(), days_ago=0, meta=None):
        folder = os.path.join(self.projects, cwd.replace("/", "-").replace(".", "-").replace("_", "-"), "s1", "subagents")
        start = days_ago * 86400 + 3600
        message = {"role": "assistant", "content": []}
        if model:
            message.update(model=model, id=name, usage=tokens or {})
        rows = [{"type": "user", "timestamp": stamp(start), "cwd": cwd, "message": {"role": "user", "content": "go"}},
                *lines,
                {"type": "assistant", "timestamp": stamp(start - minutes * 60), "cwd": cwd, "message": message}]
        write(os.path.join(folder, f"agent-{name}.jsonl"), "".join(json.dumps(row) + "\n" for row in rows))
        write(os.path.join(folder, f"agent-{name}.meta.json"),
              json.dumps({"agentType": kind, "description": description}) if meta is None else meta)

    def mine(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mine.run(*args)
        return code, out.getvalue(), err.getvalue()

    def test_the_table_the_openings_and_the_runs_left_over(self):
        root, inp = self.root, lambda n: {"input_tokens": n}
        self.agent("a1", "pcm", "Fix the line", root, OPUS, 2, inp(MILLION),
                   edit("e1", root + "/CLAUDE.md") + edit("e2", root + "/b.md", is_refused=True) + edit("e3", "/elsewhere/c.md"))
        self.agent("a2", "pcm", "rename it", root + "/plugins/x", OPUS, 4, inp(2 * MILLION),
                   edit("e4", root + "/a.md") + edit("e5", "b.md"))
        self.agent("a3", "gitter", "commit: the pin", self.tree, SONNET, 1, {"output_tokens": MILLION // 10})
        self.agent("a4", "pcm", "Fix more", root, UNKNOWN, 3, inp(5))
        self.agent("a5", "pcm", "no model", root)
        self.agent("a6", "pcm", "another project's", root + "-other", OPUS, 1, inp(MILLION))
        self.agent("a7", "pcm", "too old", root, OPUS, 1, inp(MILLION), days_ago=11)
        self.agent("a8", "pcm", "broken", root, OPUS, meta="{")
        code, out, err = self.mine(root, 10, False)
        self.assertEqual((0, ""), (code, err))
        self.assertEqual(f"""sub-agent runs of {root}, last 10 days
agent   model              runs   dollars  median $  median min  one file
pcm     claude-opus-5-5       2    $12.00     $6.00         3.0       50%
gitter  claude-sonnet-5-5     1     $1.00     $1.00         1.0        0%
pcm     claude-unknown-9      1  unpriced  unpriced         3.0        0%

pcm: commonest openings
  fix       2  $4.00 + unpriced
  rename    1             $8.00

gitter: commonest openings
  commit    1  $1.00

runs with no readable model: 1
runs whose transcript could not be read: 1
""", out)
        document = json.loads(self.mine(root, 10, True)[1])
        self.assertEqual({"agent": "pcm", "model": OPUS, "runs": 2, "usd": 12.0, "unpriced": 0, "median_usd": 6.0,
                          "median_minutes": 3.0, "one_file": 0.5}, document["rows"][0])
        self.assertEqual((1, 1), (document["no_model"], document["unreadable"]))

    def test_an_edit_reached_through_a_link_is_the_project_s(self):
        with tempfile.TemporaryDirectory() as base:
            real, link = os.path.join(os.path.realpath(base), "real"), os.path.join(base, "link")
            os.makedirs(real)
            os.symlink(real, link)
            path = os.path.join(base, "agent.jsonl")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"message": {"content": [{"type": "tool_use", "id": "e", "name": "Edit", "input": {"file_path": "a.md"}}]}}) + "\n")
            self.assertEqual(mine.changed(path, link, [real]), 1)

    def test_nothing_found_and_nothing_to_look_in_read_apart(self):
        self.assertEqual((0, f"sub-agent runs of {self.root}, last 10 days\nnone with a readable model under {self.projects}\n"
                             "\nruns with no readable model: 0\n", ""), self.mine(self.root, 10, False))
        os.rmdir(self.projects)
        self.assertEqual((1, "", f"FAILED mine: Claude Code's transcript folder {self.projects} does not exist\n"),
                         self.mine(self.root, 10, False))
        missing = os.path.join(self.tmp, "gone")
        self.assertEqual((1, "", f"FAILED mine: {missing} is not a folder\n"), self.mine(missing, 10, False))


if __name__ == "__main__":
    unittest.main()
