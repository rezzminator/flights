"""Tests for the flights panel's scan: a transcript tree built here, run through the real entry point as the panel's
hooks module runs it, and the price and money words it rests on."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from flight_log import price, view
from tests import PLUGIN_DIR

ENTRY = os.path.join(PLUGIN_DIR, "flight_log")
DAY = "2026-11-20T"
NEXT_DAY = "2026-11-21T"


def user(ts, text, cwd):
    return {"type": "user", "timestamp": ts, "cwd": cwd, "message": {"role": "user", "content": text}}


def assistant(ts, cwd, model="", msg_id="", usage=None, text="", spawn=""):
    content = ([{"type": "text", "text": text}] if text else []) + (
        [{"type": "tool_use", "id": spawn, "name": "Agent", "input": {"prompt": "go"}}] if spawn else [])
    message = {"role": "assistant", "content": content}
    if model:
        message.update(model=model, id=msg_id, usage=usage or {})
    return {"type": "assistant", "timestamp": ts, "cwd": cwd, "message": message}


def usage(**tokens):
    out = {"input_tokens": tokens.get("inp", 0), "output_tokens": tokens.get("out", 0),
           "cache_read_input_tokens": tokens.get("read", 0),
           "cache_creation": {"ephemeral_5m_input_tokens": tokens.get("w5", 0), "ephemeral_1h_input_tokens": tokens.get("w1", 0)}}
    if tokens.get("fast"):
        out["speed"] = "fast"
    return out


OPUS, SONNET, HAIKU = "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"
MILLION = 1_000_000
# Session A (project /r/app): flights alpha and beta, and agents that fly no flight.
SESSION_A = {
    "main": [assistant(DAY + "10:00:00Z", "/r/app", OPUS, "m1", usage(inp=MILLION)),
             assistant(DAY + "10:10:00Z", "/r/app", OPUS, "m2", usage(inp=MILLION)),
             assistant(DAY + "10:30:00Z", "/r/app", OPUS, "m3", usage(inp=MILLION)),
             assistant(DAY + "12:00:00Z", "/r/app", OPUS, "m4", usage(inp=MILLION))],
    "agents": {
        "agent-f1": ("flights:foreman", "tu-main-1", [
            user(DAY + "10:05:00Z", "Goal: build it.\nWORKTREE: /r/app/.worktrees/alpha (branch flight/alpha)", "/r/app"),
            assistant(DAY + "10:06:00Z", "/r/app", OPUS, "f1-a", usage(out=10), spawn="tu-f1-1"),
            assistant(DAY + "10:07:00Z", "/r/app", OPUS, "f1-a", usage(out=MILLION)),
            assistant(DAY + "10:40:00Z", "/r/app", text="DONE alpha")]),
        "agent-d1": ("general-purpose", "tu-f1-1", [
            user(DAY + "10:15:00Z", "explore the parser", "/r/app"),
            assistant(DAY + "10:20:00Z", "/r/app", "claude-unknown-9", "d1-a", usage(inp=500))]),
        "agent-l1": ("flights:lander", "tu-main-2", [
            user(DAY + "10:41:00Z", "Land the flight", "/r/app/.worktrees/alpha"),
            assistant(DAY + "10:50:00Z", "/r/app/.worktrees/alpha", OPUS, "l1-a", usage(read=MILLION, w5=MILLION, w1=MILLION),
                      text="**PASS** landed on develop")]),
        "agent-b1": ("flights:foreman-sonnet", "tu-main-4", [
            user(DAY + "10:25:00Z", "WORKTREE: /r/app/.worktrees/beta", "/r/app"),
            assistant(DAY + "10:33:00Z", "/r/app", SONNET, "b1-a", usage(out=MILLION, fast=True))]),
        "agent-l2": ("flights:lander", "tu-main-5", [
            user(DAY + "10:34:00Z", "Land /r/app/.worktrees/beta", "/r/app"),
            assistant(DAY + "10:35:00Z", "/r/app", text="Working on it")]),
        "agent-t1": ("flights:tracer", "tu-main-6", [
            user(DAY + "10:12:00Z", "where is the parser", "/r/app"),
            assistant(DAY + "10:13:00Z", "/r/app", OPUS, "t1-a", usage(out=MILLION))]),
        "agent-g1": ("general-purpose", "tu-main-7", [
            user(DAY + "10:14:00Z", "look at /r/app/.worktrees/alpha", "/r/app"),
            assistant(DAY + "10:16:00Z", "/r/app", OPUS, "g1-a", usage(out=MILLION))]),
    },
}
# Session B (project /r/other): flight gamma the next day, and a reviewer of alpha from another session.
SESSION_B = {
    "main": [],
    "agents": {
        "agent-x1": ("flights:foreman", "tu-b-1", [
            user(NEXT_DAY + "09:00:00Z", "WORKTREE: /r/other/.worktrees/gamma", "/r/other"),
            assistant(NEXT_DAY + "09:30:00Z", "/r/other", HAIKU, "x1-a", usage(inp=MILLION))]),
        "agent-x2": ("flights:reviewer", "tu-b-2", [
            user(DAY + "10:45:00Z", "Review the diff in /r/app/.worktrees/alpha", "/r/other"),
            assistant(DAY + "10:46:00Z", "/r/other", text="CLEAN")]),
    },
}

ALPHA = {"key": "/r/app#alpha", "title": "app · alpha", "status": "PASS",
         "facts": [["window", "2026-11-20 10:05 → 2026-11-20 10:50"], ["duration", "45m 00s"], ["repo", "/r/app"],
                   ["main chat", "s-a, s-b"]],
         "header": view.AGENT_HEADER,
         "agents": [["foreman", OPUS, "0", "1.00M", "0", "0", "$20.00", "35m 00s"],
                    ["general-purpose", "claude-unknown-9", "500", "0", "0", "0", "unpriced", "5m 00s"],
                    ["lander", OPUS, "0", "0", "1.00M", "2.00M", "$13.20", "9m 00s"],
                    ["reviewer", "-", "0", "0", "0", "0", "$0.00", "1m 00s"]],
         "lines": [["agents", "$33.20 + unpriced", "4 agents"],
                   ["main-chat share", "$6.00", f"{view.SHARE_NOTE} (1.5 calls)"],
                   ["total", "$39.20 + unpriced", "agents exact, main-chat share estimated"]]}
BETA = {"key": "/r/app#beta", "title": "app · beta", "status": "no verdict",
        "facts": [["window", "2026-11-20 10:25 → 2026-11-20 10:35"], ["duration", "10m 00s"], ["repo", "/r/app"],
                  ["main chat", "s-a"]],
        "header": view.AGENT_HEADER,
        "agents": [["foreman-sonnet", SONNET, "0", "1.00M", "0", "0", "$20.00", "8m 00s"],
                   ["lander", "-", "0", "0", "0", "0", "$0.00", "1m 00s"]],
        "lines": [["agents", "$20.00", "2 agents"], ["main-chat share", "$2.00", f"{view.SHARE_NOTE} (0.5 calls)"],
                  ["total", "$22.00", "agents exact, main-chat share estimated"]]}
GAMMA = {"key": "/r/other#gamma", "title": "other · gamma", "status": "no lander",
         "facts": [["window", "2026-11-21 09:00 → 2026-11-21 09:30"], ["duration", "30m 00s"], ["repo", "/r/other"],
                   ["main chat", "s-b"]],
         "header": view.AGENT_HEADER,
         "agents": [["foreman", HAIKU, "1.00M", "0", "0", "0", "$0.50", "30m 00s"]],
         "lines": [["agents", "$0.50", "1 agent"], ["main-chat share", "$0.00", f"{view.SHARE_NOTE} (0.0 calls)"],
                   ["total", "$0.50", "agents exact, main-chat share estimated"]]}
ROWS = [{"key": "/r/other#gamma", "status": "no lander", "cells": ["2026-11-21 09:00", "other", "gamma", "no lander", "1", "$0.50"]},
        {"key": "/r/app#beta", "status": "no verdict", "cells": ["2026-11-20 10:25", "app", "beta", "no verdict", "2", "$22.00"]},
        {"key": "/r/app#alpha", "status": "PASS", "cells": ["2026-11-20 10:05", "app", "alpha", "PASS", "4", "$39.20 + unpriced"]}]


def write_session(projects, project, session, spec):
    folder = os.path.join(projects, project, session, "subagents")
    os.makedirs(folder)
    with open(os.path.join(projects, project, session + ".jsonl"), "w") as out:
        out.writelines(json.dumps(line) + "\n" for line in spec["main"])
    for stem, (kind, tool, lines) in spec["agents"].items():
        with open(os.path.join(folder, stem + ".meta.json"), "w") as out:
            json.dump({"agentType": kind, "toolUseId": tool}, out)
        with open(os.path.join(folder, stem + ".jsonl"), "w") as out:
            out.write("not json\n")
            out.writelines(json.dumps(line) + "\n" for line in lines)
    with open(os.path.join(folder, "agent-broken.meta.json"), "w") as out:
        out.write("{not json")


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="flight-log-test-")
        self.addCleanup(shutil.rmtree, self.root)
        self.projects = os.path.join(self.root, "config", "projects")
        write_session(self.projects, "-r-app", "s-a", SESSION_A)
        write_session(self.projects, "-r-other", "s-b", SESSION_B)
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": self.root, "TZ": "UTC",
                    "CLAUDE_CONFIG_DIR": os.path.join(self.root, "config"), "XDG_CACHE_HOME": os.path.join(self.root, "cache"),
                    "PLUGIN_LOG_DIR": os.path.join(self.root, "logs")}

    def run_scan(self):
        ran = subprocess.run([sys.executable, "-I", "-B", ENTRY], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""), ran.stdout)
        document = json.loads(ran.stdout)
        self.assertIsInstance(document.pop("seconds"), float)
        return document

    def test_scan_groups_prices_and_orders_every_flight(self):
        expected = {"rows": ROWS, "details": {"/r/other#gamma": GAMMA, "/r/app#beta": BETA, "/r/app#alpha": ALPHA},
                    "flights": 3, "total": "$61.70 + unpriced", "projects": self.projects}
        self.assertEqual(self.run_scan(), expected)
        # The second scan reads every transcript from the cache and answers the same.
        cached = os.listdir(os.path.join(self.root, "cache", "flights", "flight-log", "files"))
        self.assertEqual(len(cached), 10, cached)
        self.assertEqual(self.run_scan(), expected)

    def test_the_reading_tools_spend_is_added_to_the_agents_price(self):
        def tool(ts, use_id, name, answer):
            use = assistant(ts, "/r/other")
            use["message"]["content"] = [{"type": "tool_use", "id": use_id, "name": name, "input": {}}]
            result = {"type": "tool_result", "tool_use_id": use_id, "content": [{"type": "text", "text": answer}]}
            return [use, {"type": "user", "timestamp": ts, "cwd": "/r/other", "message": {"role": "user", "content": [result]}}]

        def spent(millions_in, millions_written, millions_read, millions_out):
            return (f"report\nSPENT haiku 7 answers, tokens: {millions_in * MILLION} input, {millions_written * MILLION} cache write, "
                    f"{millions_read * MILLION} cache read, {millions_out * MILLION} output, 12 s")

        lines = (tool(NEXT_DAY + "09:10:00Z", "r1", "mcp__flights__review", spent(1, 0, 10, 1))
                 + tool(NEXT_DAY + "09:11:00Z", "s1", "mcp__flights__scout", spent(0, 4, 0, 0))
                 + tool(NEXT_DAY + "09:12:00Z", "b1", "Bash", spent(9, 9, 9, 9))
                 + tool(NEXT_DAY + "09:14:00Z", "s3", "mcp__flights__scout",
                        spent(1, 0, 0, 0).replace("haiku", "claude-haiku-4-5-20251001"))
                 + tool(NEXT_DAY + "09:15:00Z", "s4", "mcp__flights__scout", spent(9, 9, 9, 9).replace("haiku", "who-knows"))
                 + tool(NEXT_DAY + "09:13:00Z", "s2", "mcp__flights__scout", spent(9, 9, 9, 9) + "\nquoted above its end"))
        with open(os.path.join(self.projects, "-r-other", "s-b", "subagents", "agent-x1.jsonl"), "a") as out:
            out.writelines(json.dumps(line) + "\n" for line in lines)
        # $0.50 of calls, then at Haiku's short rates whatever the totals: 0.10 + 0.10 + 0.50 and 4 x 0.125 of writes;\n        # $1.00 for the model a reply named (Haiku 4.5), nothing for one the table does not price.
        want = {"key": "/r/other#gamma", "status": "no lander",
                "cells": ["2026-11-21 09:00", "other", "gamma", "no lander", "1", "$2.70 + unpriced"]}
        self.assertEqual(self.run_scan()["rows"][0], want)
        self.assertEqual(self.run_scan()["rows"][0], want)

    def test_changed_transcript_is_read_again(self):
        self.run_scan()
        path = os.path.join(self.projects, "-r-other", "s-b", "subagents", "agent-x1.jsonl")
        with open(path, "a") as out:
            out.write(json.dumps(assistant(NEXT_DAY + "09:40:00Z", "/r/other", HAIKU, "x1-b", usage(inp=MILLION))) + "\n")
        row = self.run_scan()["rows"][0]
        self.assertEqual(row, {"key": "/r/other#gamma", "status": "no lander",
                               "cells": ["2026-11-21 09:00", "other", "gamma", "no lander", "1", "$1.00"]})

    def test_unwritable_cache_keeps_every_flight(self):
        # The cache folder is a file: no entry can be written, and every flight is still read and priced.
        with open(os.path.join(self.root, "cache"), "w") as out:
            out.write("not a folder")
        self.assertEqual(self.run_scan()["rows"], ROWS)
        with open(os.path.join(self.root, "logs", "flights", "warnings.jsonl")) as rows:
            events = {json.loads(line)["event"] for line in rows}
        self.assertEqual(events, {"flight-log-cache-failed"})

    def test_unreadable_transcripts_leave_the_rest(self):
        # gamma's only agent holds a malformed usage line, and session A's main chat is gone: gamma drops out alone,
        # and alpha's and beta's main-chat shares read unpriced, never $0.
        with open(os.path.join(self.projects, "-r-other", "s-b", "subagents", "agent-x1.jsonl"), "a") as out:
            out.write(json.dumps(assistant(NEXT_DAY + "09:40:00Z", "/r/other", HAIKU, "x1-b", {"input_tokens": "many"})) + "\n")
        os.remove(os.path.join(self.projects, "-r-app", "s-a.jsonl"))
        document = self.run_scan()
        self.assertEqual(document["rows"], [
            {"key": "/r/app#beta", "status": "no verdict", "cells": ["2026-11-20 10:25", "app", "beta", "no verdict", "2", "$20.00 + unpriced"]},
            {"key": "/r/app#alpha", "status": "PASS", "cells": ["2026-11-20 10:05", "app", "alpha", "PASS", "4", "$33.20 + unpriced"]}])
        self.assertEqual(document["details"]["/r/app#beta"]["lines"][1],
                         ["main-chat share", "unpriced", f"{view.SHARE_NOTE} (0.0 calls)"])

    def test_cache_prunes_entries_unused_for_a_week(self):
        self.run_scan()
        files = os.path.join(self.root, "cache", "flights", "flight-log", "files")
        used, stale = os.path.join(files, sorted(os.listdir(files))[0]), os.path.join(files, "gone.json")
        with open(stale, "w") as out:
            out.write("{}")
        week_ago = time.time() - 8 * 24 * 3600
        for path in (used, stale):
            os.utime(path, (week_ago, week_ago))
        self.run_scan()
        self.assertEqual((os.path.exists(used), os.path.exists(stale)), (True, False), files)

    def test_missing_transcript_folder_is_said(self):
        self.env["CLAUDE_CONFIG_DIR"] = os.path.join(self.root, "nowhere")
        ran = subprocess.run([sys.executable, "-I", "-B", ENTRY], env=self.env, capture_output=True, text=True, timeout=60)
        folder = os.path.join(self.root, "nowhere", "projects")
        self.assertEqual((ran.returncode, json.loads(ran.stdout)),
                         (1, {"error": f"the flights panel cannot scan: Claude Code's transcript folder {folder} does not exist"}))


class PriceTest(unittest.TestCase):
    def test_call_usd(self):
        for model, tokens, fast, expected in [
            (OPUS, [MILLION, MILLION, MILLION, MILLION, MILLION], False, 4 + 20 + 0.2 + 5 + 8),
            (OPUS + "[1m]", [MILLION, 0, 0, 0, 0], False, 4.0),
            ("claude-opus-5-6", [MILLION] * 5, False, 4 + 20 + 0.2 + 5 + 8),
            ("claude-sonnet-5-6", [MILLION] * 5, False, 2 + 10 + 0.1 + 2.5 + 4),
            ("claude-fable-5-1", [0, 0, MILLION, 0, 0], False, 0.25),
            ("claude-mythos-5", [0, 0, MILLION, 0, 0], False, 1.0),
            (HAIKU, [40_000, MILLION, 50_000, 5_000, 5_000], False, 0.506125),
            (HAIKU, [40_000, MILLION, 50_000, 5_000, 5_001], False, 2.530626),
            ("claude-haiku-4-5-20251001", [0, MILLION, 0, 0, 0], False, 5.0),
            (SONNET, [0, MILLION, 0, 0, 0], True, 20.0),
            ("claude-unknown-9", [MILLION, 0, 0, 0, 0], False, None),
            ("<synthetic>", [0, 0, 0, 0, 0], False, None),
        ]:
            with self.subTest(model=model, fast=fast):
                got = price.call_usd(model, tokens, fast)
                self.assertEqual(None if got is None else round(got, 6), expected)

    def test_usd_words(self):
        for amount, unpriced, expected in [(0.0, 0, "$0.00"), (0.0, 2, "unpriced"), (1.5, 1, "$1.50 + unpriced"),
                                           (1234.5, 0, "$1,234.50")]:
            with self.subTest(amount=amount, unpriced=unpriced):
                self.assertEqual(view.usd(amount, unpriced), expected)


if __name__ == "__main__":
    unittest.main()
