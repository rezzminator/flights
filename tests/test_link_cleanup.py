"""Tests for the link-cleanup hook end to end: the real entry point run as Claude Code runs it, against a throwaway
config folder."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests import PLUGIN_DIR

if PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)
from link_cleanup import links  # noqa: E402

ENTRY = os.path.join(PLUGIN_DIR, "link_cleanup")
PAYLOAD = json.dumps({"hook_event_name": "SessionStart", "session_id": "s-rules", "source": "startup"})


def context(text: str) -> str:
    return json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}) + "\n"


class LinkCleanupTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="flights-link-cleanup-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.config = os.path.join(self.root, "config")
        self.rules = os.path.join(self.config, "rules")
        self.logs = os.path.join(self.root, "logs")
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": os.path.join(self.root, "home"),
                    "CLAUDE_CONFIG_DIR": self.config, "PLUGIN_LOG_DIR": self.logs}

    def run_hook(self, env=None):
        done = subprocess.run([sys.executable, "-I", "-B", ENTRY], input=PAYLOAD.encode(), env=env or self.env,
                              capture_output=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr.decode())
        return done.stdout.decode()

    def link(self, name, target=None, folder=None):
        target = target or "/old/plugin/rules/" + name.removeprefix("flights-")
        os.makedirs(folder or self.rules, exist_ok=True)
        os.symlink(target, os.path.join(folder or self.rules, name))

    def entries(self, folder=None):
        """Every entry of a folder: a link as `name -> target`, anything else as `name (file|folder)`."""
        folder = folder or self.rules
        rows = []
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if os.path.islink(path):
                rows.append(f"{name} -> {os.readlink(path)}")
            else:
                rows.append(f"{name} ({'folder' if os.path.isdir(path) else 'file'})")
        return rows

    def test_every_flights_link_goes_and_nothing_else_is_touched_then_it_is_silent(self):
        live = os.path.join(self.root, "rules", "life-cycle.md")
        os.makedirs(os.path.dirname(live))
        with open(live, "w") as out:
            out.write("target\n")
        self.link("flights-life-cycle.md", live)  # a link whose target exists
        self.link("flights-persona.md")  # a dangling one
        self.link("flights-old.md")  # a stem no version ships
        for name in ("my-rule.md", "xflights-a.md", "flights-a.txt", "flights.md"):
            self.link(name, "/somewhere")
        self.link("flights-dotfile.md", "/home/u/dotfiles/dotfile.md")  # the user's own: not in a rules folder
        self.link("flights-other.md", "/home/u/rules/notes.md")  # the user's own: another stem
        with open(os.path.join(self.rules, "flights-mine.md"), "w") as out:
            out.write("mine\n")
        self.link("flights-inside.md", folder=os.path.join(self.rules, "flights-folder.md"))  # not directly in rules
        self.assertEqual(context(f"Flights no longer links rules; removed from {self.rules}: flights-life-cycle.md,"
                                 " flights-old.md, flights-persona.md."), self.run_hook())
        kept = ["flights-a.txt -> /somewhere", "flights-dotfile.md -> /home/u/dotfiles/dotfile.md",
                "flights-folder.md (folder)", "flights-mine.md (file)", "flights-other.md -> /home/u/rules/notes.md",
                "flights.md -> /somewhere", "my-rule.md -> /somewhere", "xflights-a.md -> /somewhere"]
        self.assertEqual(kept, self.entries())
        self.assertEqual(["flights-inside.md -> /old/plugin/rules/inside.md"],
                         self.entries(os.path.join(self.rules, "flights-folder.md")))
        with open(live) as kept_target, open(os.path.join(self.rules, "flights-mine.md")) as own:
            self.assertEqual(("target\n", "mine\n"), (kept_target.read(), own.read()))
        self.assertEqual("", self.run_hook())  # only a file and a folder of such names are left
        self.assertEqual(kept, self.entries())

    def test_no_rules_folder_says_nothing_and_makes_none(self):
        self.assertEqual("", self.run_hook())
        self.assertFalse(os.path.lexists(self.config), "the hook made a folder: " + self.config)

    def test_the_config_folder_is_claude_config_dir_else_home(self):
        home_rules = os.path.join(self.env["HOME"], ".claude", "rules")
        for name, config, rules, other in (("CLAUDE_CONFIG_DIR set", self.config, self.rules, home_rules),
                                           ("only HOME", None, home_rules, self.rules)):
            with self.subTest(name):
                self.link("flights-a.md", folder=self.rules)
                self.link("flights-a.md", folder=home_rules)
                env = dict(self.env)
                if config is None:
                    del env["CLAUDE_CONFIG_DIR"]
                self.assertEqual(context(f"Flights no longer links rules; removed from {rules}: flights-a.md."),
                                 self.run_hook(env))
                self.assertEqual(([], ["flights-a.md -> /old/plugin/rules/a.md"]), (self.entries(rules), self.entries(other)))
                os.unlink(os.path.join(other, "flights-a.md"))

    def logged(self):
        with open(os.path.join(self.logs, "flights", "errors.jsonl")) as log:
            row = json.loads(log.readline())
        return row["level"], row["event"], row["msg"], row["session"]

    def test_a_link_that_cannot_be_removed_is_said_and_logged(self):
        self.link("flights-a.md")
        os.chmod(self.rules, 0o555)
        self.addCleanup(os.chmod, self.rules, 0o755)
        line = f"Flights rule links not removed: could not remove {self.rules}/flights-a.md: Permission denied"
        self.assertEqual(context(line), self.run_hook())
        self.assertEqual(("error", "rule-links-not-removed", line, "s-rules"), self.logged())

    def test_a_later_failure_names_the_links_that_already_went(self):
        self.link("flights-a.md")
        self.link("flights-b.md")
        unlink = os.unlink

        def second_fails(path):
            if path.endswith("flights-b.md"):
                raise PermissionError(13, "Permission denied")
            unlink(path)

        with mock.patch.object(links.os, "unlink", second_fails), self.assertRaises(links.NotRemoved) as raised:
            links.remove(self.rules)
        self.assertEqual(f"could not remove {self.rules}/flights-b.md: Permission denied; removed before it: flights-a.md",
                         str(raised.exception))

    def test_a_closed_stdin_still_removes_and_answers(self):
        self.link("flights-a.md")
        done = subprocess.run(["sh", "-c", 'exec "$@" 0<&-', "sh", sys.executable, "-I", "-B", ENTRY], env=self.env,
                              capture_output=True, timeout=30)
        self.assertEqual((0, context(f"Flights no longer links rules; removed from {self.rules}: flights-a.md.")),
                         (done.returncode, done.stdout.decode()), done.stderr.decode())

    def test_a_rules_folder_that_cannot_be_read_is_not_read_as_empty(self):
        os.makedirs(self.config)
        with open(self.rules, "w") as out:
            out.write("a file where the folder belongs\n")
        line = f"Flights rule links not removed: could not read the rules folder {self.rules}: Not a directory"
        self.assertEqual(context(line), self.run_hook())
        self.assertEqual(("error", "rule-links-not-removed", line, "s-rules"), self.logged())

    def test_a_plugin_whose_shared_package_cannot_load_is_said(self):
        lone = os.path.join(self.root, "lone")
        shutil.copytree(ENTRY, os.path.join(lone, "link_cleanup"))  # no codebase_map beside it
        done = subprocess.run([sys.executable, "-I", "-B", os.path.join(lone, "link_cleanup")], input=PAYLOAD.encode(),
                              env=self.env, capture_output=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr.decode())
        self.assertEqual(context("Flights rule links not removed: the cleanup cannot load: ModuleNotFoundError: No module"
                                 " named 'codebase_map'"), done.stdout.decode())


if __name__ == "__main__":
    unittest.main()
