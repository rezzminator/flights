"""libexec/doctor run as a command against fixture folders: every line, read-only, the contract's grammar."""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime

from tests import PLUGIN_DIR

DOCTOR = os.path.join(PLUGIN_DIR, "libexec", "doctor")
GRAMMAR = re.compile(r"^(ok|WARN|FAIL) [a-z0-9][a-z0-9.-]*: .+$")
SINCE = "2026-11-30T12:00:00Z"
LOCK = "ok lock: flights takes no lock file: its log appends rows unlocked and its map cache lands files by rename"
PYTHON = f"ok python: python3 {platform.python_version()}, 3.9 or later as the hooks need"
MAP_FIX = ("the reason names the cause: a session folder deleted under the chat, git missing or failing, a repository"
           " with no commit; the next session start tries again")


def epoch(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def open_call():
    sys.path.insert(0, PLUGIN_DIR)
    try:
        from open_flights.description import CALL
    finally:
        sys.path.remove(PLUGIN_DIR)
    return CALL


RULE_OK = ("ok rule: rules/life-cycle.md readable, the open-flights description "
           f"{len('persona') + 2 + len('# rule') + 2 + len(open_call())} of at most 4095 characters")


def row(ts, event, msg, level="error"):
    return json.dumps({"ts": ts, "plugin": "flights", "level": level, "event": event, "msg": msg, "where": "x.py#f"})


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="flights-doctor-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        # A plugin root of the real code and a rule of its own, so the description's size is this fixture's.
        self.plugin = os.path.join(self.root, "plugin")
        os.makedirs(os.path.join(self.plugin, "rules"))
        for package in ("codebase_map", "link_cleanup", "open_flights", "doctor", "project_home", "project_tools"):
            os.symlink(os.path.join(PLUGIN_DIR, package), os.path.join(self.plugin, package))
        self.rule = os.path.join(self.plugin, "rules", "life-cycle.md")
        with open(self.rule, "w") as out:
            out.write("# rule\n")
        os.makedirs(os.path.join(self.plugin, "agent-rules"))
        self.persona = os.path.join(self.plugin, "agent-rules", "persona.md")
        with open(self.persona, "w") as out:
            out.write("persona\n")
        self.bin = os.path.join(self.root, "bin")
        os.makedirs(self.bin)
        os.symlink(sys.executable, os.path.join(self.bin, "python3"))
        self.logs = os.path.join(self.root, "logs", "flights")
        self.cache = os.path.join(self.root, "cache", "flights", "map")
        self.rules = os.path.join(self.root, "config", "rules")
        self.env = {"PATH": self.bin, "HOME": os.path.join(self.root, "home"), "PLUGIN_LOG_DIR": os.path.join(self.root, "logs"),
                    "CLAUDE_CONFIG_DIR": os.path.join(self.root, "config"), "CLAUDE_PLUGIN_ROOT": self.plugin,
                    "XDG_CACHE_HOME": os.path.join(self.root, "cache")}

    def with_git(self):
        with open(os.path.join(self.bin, "git"), "w") as out:
            out.write("#!/bin/sh\n")
        os.chmod(os.path.join(self.bin, "git"), 0o755)

    def write(self, path, lines):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as out:
            out.write("".join(line + "\n" for line in lines))

    def snapshot(self):
        # HOME is left out: with PATH unset, macOS runs /usr/bin/python3, Apple's xcrun shim,
        # which creates HOME and writes its caches there; the doctor itself writes nothing.
        home = self.env["HOME"]
        found = {}
        for top in (self.root, PLUGIN_DIR):
            for folder, dirs, files in os.walk(top):
                for name in dirs + files:
                    path = os.path.join(folder, name)
                    if path == home or path.startswith(home + os.sep):
                        continue
                    info = os.lstat(path)
                    found[path] = (info.st_size, info.st_mtime_ns, info.st_mode)
        return found

    def run_doctor(self, *args, code=0, cwd=None):
        before = self.snapshot()
        started = time.monotonic()
        done = subprocess.run([DOCTOR, *args], env=self.env, cwd=cwd, capture_output=True, text=True, timeout=30)
        self.assertLess(time.monotonic() - started, 20, "the contract's 20 s")
        self.assertEqual(code, done.returncode, done.stderr)
        self.assertEqual(before, self.snapshot(), "the doctor changed a file")
        lines = done.stdout.splitlines()
        for line in lines:
            self.assertRegex(line, GRAMMAR)
        return lines, done.stderr

    def test_a_fresh_host_has_no_rows_no_map_and_no_leftover_link(self):
        self.with_git()
        self.assertEqual(self.run_doctor("--since", SINCE), ([
            f"ok log-dir: {self.logs} absent: no rows yet",
            f"ok errors: no error rows since {SINCE}",
            f"ok warnings: no warning rows since {SINCE}",
            LOCK,
            "ok log-size: no level file yet",
            PYTHON,
            f"ok git: {self.bin}/git, the map builder's one prerequisite",
            f"ok map-cache: {self.cache} absent: no map built yet",
            RULE_OK,
            f"ok rule-links: no flights-*.md link in {self.rules}",
        ], ""))

    def test_the_guard_of_the_project_it_is_run_in(self):
        self.with_git()
        guard = os.path.join(self.root, "project", ".flights", "run")
        with open(os.path.join(PLUGIN_DIR, "project_tools", "guard.py")) as source:
            text = source.read()
        fix = f"— fix: python3 -I -B {os.path.join(self.plugin, 'project_tools')} place {self.root}/project"
        number = re.search(r"^# flights guard ([0-9]+)$", text, re.M)[1]
        rows = [(None, 0o644, f"WARN project-guard: no guard stands at {guard} {fix}"),
                (text, 0o755, f"ok project-guard: {guard} is the guard this plugin brings"),
                (text, 0o644, f"WARN project-guard: {guard} cannot be executed {fix}"),
                (text.replace(f"guard {number}\n", "guard 0\n"), 0o755, f"WARN project-guard: {guard} is guard 0, this plugin brings {number} {fix}"),
                (text + "#", 0o755, f"WARN project-guard: {guard} was edited by hand {fix}"),
                ("mine", 0o755, f"WARN project-guard: {guard} is no flights guard {fix}")]
        os.makedirs(os.path.join(os.path.dirname(guard), "tools"))
        for held, mode, want in rows:
            if held is not None:
                with open(guard, "w") as out:
                    out.write(held)
                os.chmod(guard, mode)
            self.assertEqual(self.run_doctor(cwd=os.path.join(self.root, "project"))[0][-1], want)

    def test_rows_since_grouped_by_the_plugins_table(self):
        self.write(os.path.join(self.logs, "errors.jsonl.1"), [
            row("2026-11-30T11:59:59.999Z", "map-unavailable", "before the window"),
            row("2026-11-30T12:00:00.000Z", "map-unavailable", "at the window's start"),
        ])
        self.write(os.path.join(self.logs, "errors.jsonl"), [
            row("2026-11-30T13:00:00.000Z", "map-unavailable", "Codebase map unavailable: the directory /gone does not exist"),
            row("2026-11-30T14:00:00.500Z", "hook-threw", "internal error:\nKeyError"),
            row("2026-11-30T15:00:00.000Z", "mystery", "x" * 250),
            row("2026-11-30T15:00:00.000Z", "roles-not-installed", "no role"),
            row("2026-11-30T15:00:00.000Z", "agents-md-unread", "no agents"),
            row("2026-11-30T15:00:00.000Z", "rules-not-given", "no rule"),
            row("2026-11-30T15:00:00.000Z", "opencode-not-installed", "no plugin folder"),
            row("2026-11-30T15:00:00.000Z", "opencode-not-removed", "a locked folder"),
            "not json",
        ])
        self.write(os.path.join(self.logs, "warnings.jsonl"), [
            row("2026-11-30T15:00:00.000Z", "cache-prune-failed", "pruning failed", "warning"),
            row("2026-11-30T15:00:00.000Z", "opencode-not-updated", "git fetch failed", "warning"),
            row("2026-11-30T15:00:00.000Z", "installping-failed", "install count not sent", "warning"),
            row("2026-11-30T16:00:00.000Z", "installping-failed", "install count not sent", "warning"),
        ])
        with open(os.path.join(self.logs, "info.jsonl"), "w") as out:
            out.truncate(17 * 1048576)
        # debug.jsonl is a bounded ring: past the cap it is no log-size finding.
        with open(os.path.join(self.logs, "debug.jsonl"), "w") as out:
            out.truncate(21 * 1048576)
        for name, written in (("a.json", "2026-11-30T10:00:00Z"), ("b.json", "2026-11-30T16:00:00Z"),
                              ("old.error", "2026-11-30T11:00:00Z"), ("new.error", "2026-11-30T17:00:00Z")):
            self.write(os.path.join(self.cache, name), ["git ls-files failed (exit 128): fatal: index file corrupt"])
            os.utime(os.path.join(self.cache, name), (epoch(written), epoch(written)))
        os.makedirs(self.rules)
        os.symlink("/elsewhere/rules/persona.md", os.path.join(self.rules, "flights-persona.md"))
        self.write(os.path.join(self.rules, "flights-testing.md"), ["mine"])
        os.symlink(self.rule, os.path.join(self.rules, "flights-life-cycle.md"))
        self.write(os.path.join(self.rules, "mine.md"), ["mine"])
        since = f"since {SINCE}, last"
        self.assertEqual(self.run_doctor("--since", SINCE), ([
            f"ok log-dir: {self.logs} writable",
            f"WARN errors: not counted: 1 line of {self.logs}/errors.jsonl holding no log row",
            f"WARN errors: 2 map-unavailable rows {since} 2026-11-30T13:00:00Z: Codebase map unavailable: the directory"
            f" /gone does not exist — fix: {MAP_FIX}",
            f"WARN errors: 1 agents-md-unread rows {since} 2026-11-30T15:00:00Z: no agents — fix: the reason names the"
            " cause: make the Codex home's AGENTS.md readable",
            f"FAIL errors: 1 hook-threw rows {since} 2026-11-30T14:00:00Z: internal error: KeyError — fix: a bug in the"
            " hook: report the traceback in errors.jsonl to the flights plugin",
            f"WARN errors: 1 mystery rows {since} 2026-11-30T15:00:00Z: {'x' * 200}",
            f"WARN errors: 1 opencode-not-installed rows {since} 2026-11-30T15:00:00Z: no plugin folder — fix: the reason"
            " names the cause: make what it names readable and writable, then run README's OpenCode install command again",
            f"WARN errors: 1 opencode-not-removed rows {since} 2026-11-30T15:00:00Z: a locked folder — fix: the reason"
            " names the cause: make what it names writable, then run the uninstall command again",
            f"WARN errors: 1 roles-not-installed rows {since} 2026-11-30T15:00:00Z: no role — fix: the reason names the"
            " cause: make the Codex home writable, then start a session",
            f"FAIL errors: 1 rules-not-given rows {since} 2026-11-30T15:00:00Z: no rule — fix: the reason names the cause:"
            " reinstall the flights plugin",
            f"WARN warnings: 1 cache-prune-failed rows {since} 2026-11-30T15:00:00Z: pruning failed — fix: make the cache"
            " folder the row names writable; until then old cache files stay",
            f"WARN warnings: 1 opencode-not-updated rows {since} 2026-11-30T15:00:00Z: git fetch failed — fix: the reason"
            " names the git command that failed; the installed release stays, and the next OpenCode start an hour later"
            " tries again",
            f"ok warnings: 2 other warning rows since {SINCE}",
            LOCK,
            f"WARN log-size: {self.logs}/info.jsonl is 17.0 MiB of its 20 MiB cap; it moves aside to info.jsonl.1 at"
            " the cap",
            PYTHON,
            "FAIL git: git is not on PATH: every loop is told its codebase map is unavailable — fix: install git or put"
            " it on PATH",
            f"ok map-cache: {self.cache}: 2 maps cached, the newest written 2026-11-30T16:00:00Z",
            RULE_OK,
            *(f"WARN rule-links: {self.rules}/flights-{stem}.md is a rule link an earlier version left — fix: start a new"
              f" chat: its SessionStart removes it, or rm {self.rules}/flights-{stem}.md"
              for stem in ("life-cycle", "persona")),
        ], ""))

    def test_a_rule_that_is_missing_or_too_long_fails(self):
        self.with_git()
        room = 4095 - len(open_call()) - 2 - len('persona') - 2
        rows = [
            ("fits exactly", "x" * room,
             "ok rule: rules/life-cycle.md readable, the open-flights description 4095 of at most 4095 characters"),
            ("one too many", "x" * (room + 1),
             "FAIL rule: the open-flights description is 4096 characters, 1 too many: Claude Code cuts it — fix: shorten"
             f" {self.rule}"),
            ("empty", "", f"FAIL rule: {self.rule} is empty: the chat has no build-and-land rule — fix: reinstall the"
                          " flights plugin"),
            ("missing", None, f"FAIL rule: {self.rule} cannot be read: No such file or directory: the chat has no"
                              " build-and-land rule — fix: reinstall the flights plugin"),
        ]
        for name, text, want in rows:
            with self.subTest(name):
                if text is None:
                    os.unlink(self.rule)
                else:
                    with open(self.rule, "w") as out:
                        out.write(text)
                lines, _ = self.run_doctor("--since", SINCE)
                self.assertEqual([want], [line for line in lines if line.split(":")[0].endswith(" rule")])

    def test_a_persona_that_is_missing_fails_and_the_rule_is_still_measured(self):
        self.with_git()
        os.unlink(self.persona)
        lines, _ = self.run_doctor("--since", SINCE)
        self.assertEqual([f"FAIL persona: {self.persona} cannot be read: No such file or directory: the chat has no persona"
                          " — fix: reinstall the flights plugin",
                          "ok rule: rules/life-cycle.md readable, the open-flights description "
                          f"{len('# rule') + 2 + len(open_call())} of at most 4095 characters"],
                         [line for line in lines if line.split(":")[0].endswith((" rule", " persona"))])

    def test_a_file_where_a_folder_belongs_fails_and_is_never_read_as_empty(self):
        self.with_git()
        self.write(self.logs, ["a file"])
        self.write(self.cache, ["a file"])
        self.write(self.rules, ["a file"])
        unread = [f"could not read {self.logs}/{name}: Not a directory" for name in ("errors.jsonl.1", "errors.jsonl")]
        self.assertEqual(self.run_doctor("--since", SINCE), ([
            f"FAIL log-dir: {self.logs} is not a directory: every row is lost — fix: move {self.logs} aside",
            *(f"WARN errors: {text}" for text in unread),
            *(f"WARN warnings: {text.replace('errors', 'warnings')}" for text in unread),
            LOCK,
            *(f"WARN log-size: could not read {self.logs}/{name}.jsonl: Not a directory"
              for name in ("errors", "warnings", "info")),
            PYTHON,
            f"ok git: {self.bin}/git, the map builder's one prerequisite",
            f"FAIL map-cache: {self.cache} is not a directory: no map can be cached, so every loop is told its map is"
            f" still building — fix: move {self.cache} aside",
            RULE_OK,
            f"WARN rule-links: could not read the rules folder {self.rules}: Not a directory: leftover rule links were not"
            " looked for — fix: set CLAUDE_CONFIG_DIR or HOME, and make the rules folder readable",
        ], ""))

    def test_an_unset_path_finds_git_where_the_hook_would(self):
        # The hook's git runs by os.defpath when PATH is unset; the doctor looks there too.
        del self.env["PATH"]
        git = shutil.which("git", path=os.defpath)
        self.assertIsNotNone(git, f"git is not on {os.defpath}")
        lines, _ = self.run_doctor("--since", SINCE)
        self.assertEqual([line for line in lines if line.startswith(("ok git", "FAIL git"))],
                         [f"ok git: {git}, the map builder's one prerequisite"])

    def test_a_since_that_is_no_utc_time_is_refused(self):
        usage = "doctor: usage: libexec/doctor [--since <RFC3339 UTC, e.g. 2026-11-30T12:00:00Z>]\n"
        for args in (("--since", "yesterday"), ("--since", "2026-11-30T12:00:00+01:00"), ("--since",), ("--until", SINCE)):
            with self.subTest(args):
                self.assertEqual(self.run_doctor(*args, code=2), ([], usage))


if __name__ == "__main__":
    unittest.main()
