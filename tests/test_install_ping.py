"""Tests for the install count: `send` run in-process against a fake counter reached through the one endpoint seam,
and the real entry point run as Claude Code runs it where it never reaches a counter."""

import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import install_ping
from codebase_map.plugin_log import PluginLog
from tests import PLUGIN_DIR

ENTRY = os.path.join(PLUGIN_DIR, "install_ping")
STORED_ID = "3f9c2a7e-1b4d-4e8a-9c2f-6d1e0b7a5c43"
NOTICE = '{"systemMessage": "flights: anonymous install count on (random id, version, OS, arch); set FLIGHTS_INSTALL_PING_OFFLINE=1 to turn it off"}\n'
DAY17 = datetime(2026, 11, 17, 12, 0, tzinfo=timezone.utc)


class Counter(HTTPServer):
    """A stand-in install counter: keeps every request and answers `status`."""

    def __init__(self, status):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(handler):
                body = handler.rfile.read(int(handler.headers["Content-Length"])).decode()
                self.requests.append((handler.path, handler.headers["Content-Type"], handler.headers["User-Agent"], body))
                handler.send_response(self.status)
                handler.end_headers()
                if self.status >= 400:
                    handler.wfile.write(b"invalid body: version\n")

            def log_message(handler, *args):
                pass

        super().__init__(("127.0.0.1", 0), Handler)
        self.status, self.requests = status, []
        self.thread = threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}/v1/ping"

    def stop(self):
        self.shutdown()
        self.server_close()


def go_arch():
    return {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine().lower(), platform.machine().lower())


def request(ident, event, version="2.3.1"):
    body = {"id": ident, "product": "flights", "version": version, "os": platform.system().lower(), "arch": go_arch(),
            "plugins": [], "event": event}
    return ("/v1/ping", "application/json", "flights/2.3.1", json.dumps(body, separators=(",", ":")))


class InstallPingTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="flights-install-ping-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.state = os.path.join(self.root, "xdg", "flights")
        self.logs = os.path.join(self.root, "logs")
        self.plugin = os.path.join(self.root, "plugin")
        self.write(os.path.join(self.plugin, ".claude-plugin", "plugin.json"), '{"name":"flights","version":"2.3.1"}')
        self.env = {"HOME": os.path.join(self.root, "home"), "XDG_STATE_HOME": os.path.join(self.root, "xdg"),
                    "CLAUDE_PLUGIN_ROOT": self.plugin, "PLUGIN_LOG_DIR": self.logs}
        self.log = PluginLog("flights", os.path.join(self.logs, "flights"))
        self.counter = None

    def serve(self, status=204):
        self.counter = Counter(status)
        self.addCleanup(self.counter.stop)
        previous = install_ping.ENDPOINT
        install_ping.ENDPOINT = self.counter.url
        self.addCleanup(setattr, install_ping, "ENDPOINT", previous)
        return self.counter

    def write(self, path, content):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as out:
            out.write(content)

    def read(self, name):
        try:
            with open(os.path.join(self.state, name)) as source:
                return source.read()
        except FileNotFoundError:
            return ""

    def send(self, env=None, now=DAY17):
        out = io.StringIO()
        result = install_ping.send({**self.env, **(env or {})}, self.log, now, out)
        return result, out.getvalue()

    def warnings(self):
        try:
            with open(os.path.join(self.logs, "flights", "warnings.jsonl")) as source:
                return [json.loads(line) for line in source]
        except FileNotFoundError:
            return []

    def test_send_table(self):
        day16 = "2026-11-16\n"
        for name, env, ident, day, now, want, event, new, want_day in [
            ("first run sends install and prints the notice", {}, "", "", DAY17, "sent install", "install", True, "2026-11-17\n"),
            ("the same UTC day sends nothing", {}, STORED_ID + "\n", "2026-11-17\n", DAY17, "skipped: sent 2026-11-17", None, False, "2026-11-17\n"),
            ("the next day sends daily with the same id", {}, STORED_ID + "\n", day16, DAY17, "sent daily", "daily", False, "2026-11-17\n"),
            ("midnight UTC starts the next day", {}, STORED_ID + "\n", day16, datetime(2026, 11, 17, 0, 0, tzinfo=timezone.utc), "sent daily", "daily", False, "2026-11-17\n"),
            ("a clock past local midnight is still the UTC day before", {}, STORED_ID + "\n", day16,
             datetime(2026, 11, 17, 1, 0, tzinfo=timezone(timedelta(hours=2))), "skipped: sent 2026-11-16", None, False, day16),
            ("a stored id with no day file sends install without the notice", {}, STORED_ID + "\n", "", DAY17, "sent install", "install", False, "2026-11-17\n"),
            ("a malformed id file is replaced", {}, "not-an-id\n", day16, DAY17, "sent install", "install", True, "2026-11-17\n"),
            ("an uppercase id is replaced", {}, STORED_ID.upper() + "\n", "", DAY17, "sent install", "install", True, "2026-11-17\n"),
            ("offline 1 refuses", {"FLIGHTS_INSTALL_PING_OFFLINE": "1"}, "", "", DAY17, "refused: FLIGHTS_INSTALL_PING_OFFLINE", None, False, ""),
            ("offline 0 sends", {"FLIGHTS_INSTALL_PING_OFFLINE": "0"}, "", "", DAY17, "sent install", "install", True, "2026-11-17\n"),
            ("offline False sends", {"FLIGHTS_INSTALL_PING_OFFLINE": " False "}, "", "", DAY17, "sent install", "install", True, "2026-11-17\n"),
            ("offline empty sends", {"FLIGHTS_INSTALL_PING_OFFLINE": ""}, "", "", DAY17, "sent install", "install", True, "2026-11-17\n"),
            ("DO_NOT_TRACK 1 refuses", {"DO_NOT_TRACK": "1"}, "", "", DAY17, "refused: DO_NOT_TRACK", None, False, ""),
            ("DO_NOT_TRACK 0 sends", {"DO_NOT_TRACK": "0"}, "", "", DAY17, "sent install", "install", True, "2026-11-17\n"),
            ("CI true refuses", {"CI": "true"}, "", "", DAY17, "refused: CI", None, False, ""),
            ("CI false sends", {"CI": "false"}, "", "", DAY17, "sent install", "install", True, "2026-11-17\n"),
            ("GITHUB_ACTIONS true refuses", {"GITHUB_ACTIONS": "true"}, "", "", DAY17, "refused: GITHUB_ACTIONS", None, False, ""),
            ("GITHUB_ACTIONS false sends", {"GITHUB_ACTIONS": "false"}, "", "", DAY17, "sent install", "install", True, "2026-11-17\n"),
        ]:
            with self.subTest(name):
                shutil.rmtree(self.state, True)
                counter = self.serve()
                if ident:
                    self.write(os.path.join(self.state, "install-id"), ident)
                if day:
                    self.write(os.path.join(self.state, "install-ping-day"), day)
                result, out = self.send(env, now)
                self.assertEqual(want, result)
                self.assertEqual(NOTICE if new else "", out)
                stored = self.read("install-id").strip()
                if want.startswith("refused"):
                    self.assertFalse(os.path.exists(self.state), "a refused run touched the state directory")
                else:
                    self.assertRegex(stored, install_ping.state.ID_PATTERN)
                if ident:
                    self.assertEqual(not new, stored == ident.strip())
                self.assertEqual([request(stored, event)] if event else [], counter.requests)
                self.assertEqual(want_day, self.read("install-ping-day"))
                self.counter.stop()

    def test_state_files_are_private(self):
        self.serve()
        self.send()
        self.assertEqual([0o700, 0o600, 0o600], [os.stat(p).st_mode & 0o777 for p in (
            self.state, os.path.join(self.state, "install-id"), os.path.join(self.state, "install-ping-day"))])

    def test_failure_warns_and_keeps_the_day_open(self):
        for name, status, version, error, step, path, requests in [
            ("a server error", 500, True, "the install counter answered 500: invalid body: version", "post", None, 1),
            ("a refused body", 400, True, "the install counter answered 400: invalid body: version", "post", None, 1),
            ("an unreadable version sends nothing", 204, False, None, "version", "{manifest}", 0),
        ]:
            with self.subTest(name):
                shutil.rmtree(self.state, True)
                shutil.rmtree(self.logs, True)
                counter = self.serve(status)
                manifest = os.path.join(self.plugin, ".claude-plugin", "plugin.json")
                if not version:
                    os.unlink(manifest)
                else:
                    self.write(manifest, '{"version":"2.3.1"}')
                self.write(os.path.join(self.state, "install-id"), STORED_ID + "\n")
                self.write(os.path.join(self.state, "install-ping-day"), "2026-11-16\n")
                result, out = self.send()
                self.assertEqual(("failed: " + step, ""), (result, out))
                self.assertEqual(requests, len(counter.requests))
                rows = self.warnings()
                self.assertEqual(1, len(rows))
                row = rows[0]
                want_error = error or f"read the plugin manifest {manifest}: No such file or directory"
                self.assertEqual(("warning", "installping-failed", {"step": step, "endpoint": counter.url, "path": (path or "").replace("{manifest}", manifest) or None, "error": want_error}),
                                 (row["level"], row["event"], row["detail"]))
                self.assertEqual("2026-11-16\n", self.read("install-ping-day"))
                counter.stop()

    def test_an_unreachable_counter_is_a_post_failure(self):
        counter = self.serve()
        counter.stop()
        self.write(os.path.join(self.state, "install-id"), STORED_ID + "\n")
        result, _ = self.send()
        self.assertEqual("failed: post", result)
        row = self.warnings()[0]
        self.assertEqual(("post", True), (row["detail"]["step"], row["detail"]["error"].startswith("send the ping: ")))
        self.assertEqual("", self.read("install-ping-day"))

    def test_the_production_endpoint_is_refused_under_the_test_runner(self):
        previous = install_ping.ENDPOINT
        self.addCleanup(setattr, install_ping, "ENDPOINT", previous)
        install_ping.ENDPOINT = install_ping.PRODUCTION_ENDPOINT
        self.assertEqual("test run", install_ping.refusal({}))
        install_ping.ENDPOINT = "http://127.0.0.1:1/v1/ping"
        self.assertIsNone(install_ping.refusal({}))

    def test_first_runs_racing_keep_one_id(self):
        counter = self.serve()
        results = []

        def run():
            results.append(self.send())

        threads = [threading.Thread(target=run) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        ident = self.read("install-id").strip()
        self.assertRegex(ident, install_ping.state.ID_PATTERN)
        self.assertEqual(1, sum(1 for _, out in results if out == NOTICE))
        self.assertEqual({request(ident, "install")}, set(counter.requests))
        self.assertEqual(["install-id", "install-ping-day"], sorted(os.listdir(self.state)))

    def entry(self, env):
        done = subprocess.run([sys.executable, "-I", "-B", ENTRY], input=b"{}", env=env, capture_output=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr.decode())
        return done.stdout.decode()

    def test_the_entry_point_exits_zero_and_prints_nothing_when_nothing_is_sent(self):
        # The entry runs outside unittest, so it must never reach the real counter: offline, and a plugin with no manifest.
        base = {"PATH": os.environ.get("PATH", ""), **self.env}
        self.assertEqual("", self.entry({**base, "FLIGHTS_INSTALL_PING_OFFLINE": "1"}))
        self.assertFalse(os.path.exists(self.state))
        os.unlink(os.path.join(self.plugin, ".claude-plugin", "plugin.json"))
        self.assertEqual("", self.entry(base))
        rows = self.warnings()
        self.assertEqual(["version"], [row["detail"]["step"] for row in rows])
        self.assertFalse(os.path.exists(self.state))


if __name__ == "__main__":
    unittest.main()
