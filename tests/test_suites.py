"""The project's test tool: what a change, a file, one test and everything run; what proves it; what outdates it."""
import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from project_tools import guard, suites_contract, suites_prove
from project_tools.suites import ask
from tests.suite_project import FILES, PY, SMOKE, UNIT, Suites

SLOW = ["SLOWEST 2.00s unit tests/test_a.py test_slow", "SLOWEST 0.50s unit tests/test_b.py test_two", "SLOWEST 0.50s unit tests/test_a.py test_one"]
TWO_RED = ["RED unit tests/test_b.py test_two", "  | AssertionError()"]
NO_SMOKE = "LEFT OUT smoke: none of its files changed"


class SuitesCase(unittest.TestCase):
    def suites(self, **files):
        repo = Suites(**files)
        self.addCleanup(repo.close)
        self.assertEqual(repo.door("place", repo.root)[0], 0)
        return repo

    def judged(self, repo):
        """(exit, the lines of `prove`, seconds told as T and the shell suite's own left out)."""
        code, out, err = repo.door("prove", repo.root, "test")
        self.assertEqual([line for line in err.splitlines() if not line.startswith("prove: ")], [])
        return code, [line for line in re.sub(r"\b[0-9]+\.[0-9]s", "T", out).splitlines() if "(the whole suite)" not in line]


class ProveSuitesTest(SuitesCase):
    def test_a_right_one_is_proven_and_timed(self):
        repo = self.suites()
        repo.config(before="python3 -B mini.py /dev/null all")
        self.assertEqual(self.judged(repo), (0, [
            *SLOW, "TIME T the command of before", "TIME T everything",
            "TIME src/a.py broken in unit: T its change (2 of 3 tests), T its one test, T its whole suite",
            "TIME src/b.py broken in unit: T its change (1 of 3 tests), T its one test, T its whole suite",
            "TIME src/a.py broken in smoke: T its one test, T its whole suite", "PROVEN 2 suites, 3 breaks"]))
        self.assertEqual(repo.git("status", "--porcelain", "--", ":!.flights"), "", "it works in a copy")

    def test_what_is_wrong_with_a_suite_is_named(self):
        two = UNIT["breaks"][1]
        flip = ("import os\n\n\ndef test_flip():\n    path = os.path.join(os.environ['HOME'], 'flip')\n    is_there = os.path.exists(path)\n"
                "    (os.unlink if is_there else lambda one: open(one, 'w').close())(path)\n    assert not is_there\n")
        rows = {
            "a selection that misses a red": (
                {"src/narrow.py": "N = 1\n", "tests/test_n.py": "from src.narrow import N\n\n\ndef test_n():\n    assert N == 1\n"},
                {"breaks": [two, {"file": "src/narrow.py", "old": "N = 1", "new": "N = 2", "test": "tests/test_n.py"}]}, 1,
                ["suite unit: the break in src/narrow.py: MISSED 1 reds that the whole suite shows: tests/test_n.py test_n; it ran picked: 1 changed files"]),
            "a file it reads and does not name": (
                {"data.md": "1", "tests/test_d.py": "def test_d():\n    assert open('data.md').read() == '1'\n"}, {}, 1,
                ["suite unit: HIDDEN INPUT: it reads a file that its \"sources\" do not name; without the others came 1 red: tests/test_d.py test_d: "
                 "FileNotFoundError(2, 'No such file or directory')"]),
            "a selection of everything": ({}, {"affected": [*PY, "all", "{files}"]}, 1,
                                          ["suite unit: NARROWS NOTHING: no break ran fewer tests than the whole suite"]),
            "a selection that crashes": (
                {"src/crash.py": "C = 1\n", "tests/test_c.py": "from src.crash import C\n\n\ndef test_c():\n    assert C == 1\n"},
                {"breaks": [two, {"file": "src/crash.py", "old": "C = 1", "new": "C = 2", "test": "tests/test_c.py"}]}, 1,
                ["suite unit: the break in src/crash.py: nothing was picked: its selection gave no answer: python3 ended with exit 1, its report cannot be "
                 "read: No such file or directory the selection crashed"]),
            "a break nobody notices, a test that does not show one, one test that runs all": (
                {}, {"one": [*PY, "all", "{name}"], "breaks": [two, {"file": "src/a.py", "old": "one():\n", "new": "one(): \n", "test": "tests/test_a.py"},
                                                              {"file": "src/a.py", "old": "return 1", "new": "return 3", "test": "tests/test_b.py"},
                                                              {"file": "src/a.py", "old": "return 1", "new": "return 4", "test": "tests/test_a.py::test_one"}]}, 1,
                ["suite unit: the break in src/a.py: no test notices it: 3 tests, none red",
                 "suite unit: the break in src/a.py: tests/test_b.py does not show it: 1 tests, none red",
                 "suite unit: the break in src/a.py: tests/test_a.py::test_one ran 3 tests, as many as the whole suite"]),
            "a suite that cannot start": ({}, {"all": ["no-such-runner", "{report}"]}, 1,
                                          ["suite unit: NOT RUN: no-such-runner could not start: No such file or directory"]),
            "a setup that fails": ({}, {"setup": {"makes": "ready", "run": ["sh", "-c", "mkdir ready; exit 3"]}}, 1,
                                   ["suite unit: its setup failed: sh ended with exit 3"]),
            "a red that stands and one that comes and goes": (
                {"tests/test_z.py": "def test_z():\n    assert 0\n", "tests/test_f.py": flip}, {}, 0,
                ["RED ALREADY unit, before anything was broken: tests/test_z.py test_z", "UNSTEADY unit: red in one run and not in another: tests/test_f.py test_flip",
                 "PROVEN 1 suites, 2 breaks"]),
            "a selection dearer than everything": (
                {}, {"affected": ["sh", "-c", "sleep 3; exec \"$@\"", "sh", *PY, "related", "{files}"]}, 0,
                ["SLOWER unit: at every break picking took longer than the whole suite: a cheaper \"affected\", or none", "PROVEN 1 suites, 2 breaks"])}
        for what, (files, unit, code, lines) in rows.items():
            with self.subTest(what):
                repo = self.suites(**files)
                repo.config(unit, smoke=False)
                got, said = self.judged(repo)
                self.assertEqual((got, [one for one in said if not one.startswith(("SLOWEST ", "TIME ")) and "UNSTEADY" not in one and "PROVEN" not in one]
                                  if code else [one for one in said if one.startswith(("RED ", "UNSTEADY ", "SLOWER ", "PROVEN "))]), (code, lines), said)
                self.assertEqual(os.path.exists(os.path.join(repo.home, "tools", "test", "proof.json")), code == 0)

    def test_a_grown_project_is_named_before_anything_runs(self):
        repo = self.suites()
        repo.config({"sources": ["src/**", "tests/**", "lib/**"], "breaks": [UNIT["breaks"][0], {**UNIT["breaks"][1], "old": "return"}]})
        repo.write({"src/b.py": "def two():\n    return 1\n    return 2\n", "web/app.js": "", "web/app.test.js": "", "tests/other_test.py": ""})
        lines = ["2 files are in no suite's sources and not ignored: web/app.js, web/app.test.js", "2 test files no suite collects: tests/other_test.py, web/app.test.js",
                 "suite unit: \"sources\" lib/** matches no file", "suite unit: the break in src/b.py finds its old text 2 times, not once"]
        self.assertEqual(self.judged(repo), (1, [*lines, "NOT PROVEN 4 faults"]))
        code, out, _ = repo.door("list", repo.root)
        self.assertEqual((code, out.splitlines()), (0, ["LEFT OUT test: it is not proven: its proof.json cannot be read: No such file or directory",
                                                        *(f"STALE test: {line}" for line in lines), f"1 tools in {repo.home}/tools"]))

    def test_an_edit_made_during_the_proof_stays_a_change(self):
        repo = self.suites()
        repo.config()
        real = suites_prove.measured

        def edited(copy, say):
            got = real(copy, say)
            repo.write({"mini.py": FILES["mini.py"] + "\n"})
            return got
        with mock.patch.object(suites_prove, "measured", edited):
            data = suites_prove.judge(guard.Project(repo.home), "test", None, lambda _: None)[3]
        self.assertEqual(data["rests"]["unit"], {"mini.py": hashlib.sha256(FILES["mini.py"].encode()).hexdigest()})

    def test_a_file_with_one_field_wrong(self):
        good = {"base": "main", "seconds": 60, "suites": [UNIT, SMOKE]}
        self.assertEqual(suites_contract.check(good), good)
        rows = (({"seconds": 3601}, '"seconds" is no whole number from 1 to 3600'), ({"seconds": 0}, '"seconds" is no whole number from 1 to 3600'),
                ({"base": "--all"}, '"base" is no branch'), ({"suites": []}, '"suites" is no list of suites'), ({"ignore": ["a"]}, '"ignore" is no field of it'),
                ({"ignored": ["../a"]}, '"ignored" is no list of globs inside the checkout'), ({"before": ""}, '"before" is no shell command'),
                ({"suites": [UNIT, UNIT]}, "two suites have one name"))
        unit = (({"source": []}, '"source" is no field of a suite'), ({"name": "U"}, '"name" is no word of 2 to 32 small letters, digits and dashes'),
                ({"sources": []}, '"sources" is no list of globs inside the checkout'), ({"cwd": "/tmp"}, '"cwd" is no folder inside the checkout'),
                ({"file": ["pytest"]}, '"file" is no command with {file} or {dir}'), ({"one": ["pytest", "{file}"]}, '"one" is no command with {name}'),
                ({"affected": ["pytest"]}, '"affected" is no command with {report}, or "all" has none: only a report says which tests ran'),
                ({"all": ["pytest"]}, '"affected" is no command with {report}, or "all" has none: only a report says which tests ran'),
                ({"selects": []}, '"selects" is no list of the globs that "affected" understands, or stands alone'),
                ({"depends": []}, '"depends" is no list of globs of what decides how its tests are picked'),
                ({"setup": {"makes": "x"}}, '"setup" is no {makes: a path, run: a command}'), ({"alone": 1}, '"alone" is neither true nor false'),
                ({"breaks": UNIT["breaks"][:1]}, '"breaks" is no list of 2 or more {file, old, new, test}'))
        for change, why in [*rows, *(({"suites": [{**UNIT, **one}]}, f"suite {one.get('name', 'unit')}: {why}") for one, why in unit)]:
            with self.subTest(change):
                with self.assertRaises(guard.Refused) as raised:
                    suites_contract.check({**good, **change})
                self.assertEqual(str(raised.exception), f"its suites.json: {why}")


class ReportTest(unittest.TestCase):
    def test_tests_of_one_name_in_two_files_stay_two(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "report.xml")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write('<testsuites><testcase file="/repo/a.ts" classname="test" name="adds" time="0.5"/><testcase file="/repo/b.ts" classname="test" '
                             'name="adds" time="1,500.5"><failure message="no"/></testcase><testcase classname="C" name="late"><skipped/></testcase></testsuites>')
            self.assertEqual(ask.report(path, "/repo"), ({"a.ts test adds": 0.5, "b.ts test adds": 1500.5}, {"b.ts test adds": "no"}))


class StopTest(unittest.TestCase):
    def test_a_stop_while_a_suite_starts_waits_for_its_group(self):
        seen, real = [], subprocess.Popen
        self.addCleanup(ask.DUE.clear)

        def starting(*args, **more):
            child = real(*args, **more)
            ask.stopped()
            seen.append(("started", child.pid))
            return child
        with mock.patch.object(ask.subprocess, "Popen", starting), mock.patch.object(ask, "clean", lambda: seen.append(("cleaned", set(ask.GROUPS)))), \
                tempfile.TemporaryDirectory() as folder:
            ask.ask(folder, {}, ["true"], time.monotonic() + 30)
        pid = dict(seen)["started"]
        self.assertEqual(seen, [("started", pid), ("cleaned", {pid})])


class RunSuitesTest(SuitesCase):
    def proven(self, *args, **files):
        repo = self.suites(**files)
        repo.config(*args)
        code, lines = self.judged(repo)
        self.assertEqual(code, 0, lines)
        repo.commit("tool")
        repo.git("checkout", "-qb", "flight")
        return repo

    def test_what_each_question_runs(self):
        repo = self.proven()
        self.assertEqual(repo.test()[0::2], (2, f"nothing changed since {repo.git('rev-parse', 'HEAD')[:12]}: name a test file, --all, or another --base\n"))
        bad = "def two():\n    return 7\n"
        rows = (
            ("committed work", {"src/b.py": bad}, (), 1, ["RED 1 of unit: 1 tests, T, picked: 1 changed files", NO_SMOKE, *TWO_RED,
                                                         "COVERED 1 tests, 1 suites, 1 changed files", "UNREAD none"]),
            ("both suites", {"src/a.py": FILES["src/a.py"] + "\n"}, (), 0,
             ["GREEN unit: 2 tests, T, picked: 1 changed files", "GREEN smoke: tests not counted, T, whole: it has no selection",
              "COVERED 2 tests, 2 suites, 1 of them not counted, 1 changed files", "UNREAD none"]),
            ("a suite without a report", {"src/a.py": "def one():\n    return 0 + 1\n"}, (), 1,
             ["GREEN unit: 2 tests, T, picked: 1 changed files", "RED 1 of smoke: tests not counted, T, whole: it has no selection", "RED smoke (its run)",
              "  | sh ended with exit 1", "  | a lost its one", "COVERED 2 tests, 2 suites, 1 of them not counted, 1 changed files", "UNREAD none"]),
            ("a file nobody reads", {"README.md": "ho\n"}, (), 0,
             ["LEFT OUT unit: none of its files changed", NO_SMOKE, "NOTHING TO TEST: only files that no suite reads changed",
              "COVERED 0 tests, 0 suites, 1 changed files", "UNREAD none"]),
            ("a file no suite names", {"new file.ini": ""}, (), 0,
             ["GREEN unit: 3 tests, T, whole: new file.ini is in no suite", "GREEN smoke: tests not counted, T, whole: new file.ini is in no suite",
              "IN NO SUITE 1: new file.ini: every suite ran whole; suites.json must say who reads them", "COVERED 3 tests, 2 suites, 1 of them not counted, 1 changed files",
              "UNREAD none"]),
            ("a test no suite collects", {"src/b_test.py": ""}, (), 4,
             ["GREEN unit: 3 tests, T, whole: its selection gave no answer: it ran no test", NO_SMOKE, "COVERED 3 tests, 1 suites, 1 changed files",
              "UNREAD 1: src/b_test.py: a test file no suite collects"]),
            ("a file the selection does not understand", {"src/data.txt": ""}, (), 0,
             ["GREEN unit: 3 tests, T, whole: its selection does not understand src/data.txt", NO_SMOKE, "COVERED 3 tests, 1 suites, 1 changed files",
              "UNREAD none"]),
            ("a file that is gone", {"src/__init__.py": None}, (), 0,
             ["GREEN unit: 3 tests, T, whole: src/__init__.py was removed", NO_SMOKE, "COVERED 3 tests, 1 suites, 1 changed files", "UNREAD none"]),
            ("a selection that crashes", {"src/crash.py": ""}, (), 0,
             ["GREEN unit: 3 tests, T, whole: its selection gave no answer: python3 ended with exit 1, its report cannot be read: No such file or directory "
              "the selection crashed", NO_SMOKE, "COVERED 3 tests, 1 suites, 1 changed files", "UNREAD none"]),
            ("the runner itself changed", {"mini.py": FILES["mini.py"] + "\n"}, (), 0,
             ["GREEN unit: 3 tests, T, whole: what its selection rests on changed since the proof: prove it again", NO_SMOKE,
              "COVERED 3 tests, 1 suites, 1 changed files", "UNREAD none"]),
            ("one test", {}, ("tests/test_a.py::test_one",), 0,
             ["GREEN unit: 1 tests, T, one: tests/test_a.py::test_one", "COVERED 1 tests, 1 suites", "UNREAD none"]),
            ("two files", {"src/b.py": bad}, ("tests/test_a.py", "./tests/test_b.py"), 1,
             ["GREEN unit: 2 tests, T, file: tests/test_a.py", "RED 1 of unit: 1 tests, T, file: tests/test_b.py", *TWO_RED, "COVERED 3 tests, 2 suites",
              "UNREAD none"]),
            ("one test where none runs alone", {}, ("smoke/check.sh::a",), 0,
             ["GREEN smoke: tests not counted, T, file: smoke/check.sh, whole: this suite runs no test alone", "COVERED 0 tests, 1 suites, 1 of them not counted", "UNREAD none"]),
            ("one suite", {}, ("--all", "unit"), 0, ["GREEN unit: 3 tests, T, whole: asked for", *SLOW, "COVERED 3 tests, 1 suites", "UNREAD none"]))
        for what, files, args, code, lines in rows:
            for is_kept in (False, True) if not args and code < 4 else (False,):
                with self.subTest(what, is_kept=is_kept):
                    repo.write(files)
                    if is_kept:
                        repo.commit()
                    self.assertEqual(repo.test(*args), (code, lines, ""))
                    repo.git("reset", "-q", "--hard", "flight@{1}" if is_kept else "HEAD")
                    repo.git("clean", "-fdq")
        self.assertEqual({key: value for key, value in repo.runs()[1].items() if key in ("exit", "changed", "unread", "checkout")},
                         {"exit": 1, "changed": 1, "unread": 0, "checkout": repo.root})
        for args, said in ((("tests/none.py",), "tests/none.py is a test file of no suite\n"), (("--all", "e2e"), "the suites are unit, smoke\n"),
                           (("--base", "nowhere"), "no commit is common with nowhere\n")):
            with self.subTest(args):
                self.assertEqual(repo.test(*args), (2, [""], said) if repo.test(*args)[1] else (2, [], said))

    def test_no_common_commit_runs_everything(self):
        repo = self.proven(None, False)
        repo.git("branch", "-D", repo.branch)
        self.assertEqual(repo.test(), (0, [f"GREEN unit: 3 tests, T, whole: no commit is common with {repo.branch}", "COVERED 3 tests, 1 suites, 0 changed files",
                                           "UNREAD none"], ""))

    def test_an_edited_tool_is_refused_and_says_the_command_by_hand(self):
        repo = self.proven(None, False)
        repo.config({"alone": True}, False)
        self.assertEqual(repo.test("--all"), (3, ["REFUSED test: its files changed since it was proven", "BY HAND: python3 -B mini.py '{report}' all"], ""))

    def test_a_setup_runs_once_and_what_it_half_made_goes(self):
        script = "echo x >> \"$HOME/setups\"; mkdir ready; test ! -e \"$HOME/fail\""
        setup = {"setup": {"makes": "ready", "run": ["sh", "-c", script]}}
        repo = self.proven(setup, setup)
        marks, fail = os.path.join(repo.folder, "setups"), os.path.join(repo.folder, "fail")
        open(fail, "w").close()
        self.assertEqual(repo.test("--all")[1][0], "REFUSED test: it covered nothing: COVERED 0 tests, 0 suites")
        self.assertFalse(os.path.exists(os.path.join(repo.root, "ready")), "a half made setup would pass for ready")
        os.unlink(fail)
        os.unlink(marks)
        self.assertEqual([repo.test("--all")[0] for _ in range(2)], [0, 0])
        with open(marks, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "x\n")

    def test_a_setup_that_was_killed_is_made_again_and_a_held_one_is_not_waited_for_without_end(self):
        script = "echo x >> \"$HOME/setups\"; mkdir ready; if test -e \"$HOME/die\"; then kill -9 $PPID; fi"
        setup = {"setup": {"makes": "ready", "run": ["sh", "-c", script]}}
        repo = self.proven(setup, False)
        marks, die = os.path.join(repo.folder, "setups"), os.path.join(repo.folder, "die")
        os.unlink(marks)
        open(die, "w").close()
        self.assertNotEqual(repo.test("--all")[0], 0)
        self.assertTrue(os.path.isdir(os.path.join(repo.root, "ready")), "the killed run left it half made")
        os.unlink(die)
        self.assertEqual([repo.test("--all")[0] for _ in range(2)], [0, 0])
        with open(marks, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "x\nx\n")
        repo.config(setup, False, seconds=1)
        tool = os.path.join(repo.home, "tools", "test")
        with open(os.path.join(tool, "suites.json"), "rb") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            done = subprocess.run(["python3", "-I", "-B", os.path.join(tool, "suites"), "--all"], cwd=repo.root, env=repo.env, capture_output=True,
                                  text=True, timeout=60)
        self.assertEqual(done.stdout.splitlines()[0], "NOT RUN unit: its setup failed: another run held the setup until the time for all suites was over")

    def test_a_run_that_is_stopped_or_too_long_leaves_nothing_running(self):
        nap = "import os, subprocess, time\n\n\ndef test_nap():\n    path = os.path.join(os.environ['HOME'], 'nap')\n    if os.path.exists(path):\n" \
              "        child = subprocess.Popen(['sleep', '60'])\n        with open(path, 'w') as out:\n            out.write(str(child.pid))\n        time.sleep(60)\n"
        repo = self.proven(None, False, **{"tests/test_nap.py": nap})
        pid_file = os.path.join(repo.folder, "nap")

        def napping():
            for _ in range(1000):
                with open(pid_file, encoding="utf-8") as handle:
                    if text := handle.read():
                        return int(text)
                time.sleep(0.02)
            self.fail("the test never started")

        def gone(pid):
            for _ in range(500):
                if subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()[:1] in ("", "Z"):
                    return True
                time.sleep(0.02)
            return False
        open(pid_file, "w").close()
        child = repo.start("test", "--all")
        pid = napping()
        child.send_signal(signal.SIGTERM)
        out, _ = child.communicate(timeout=30)
        self.assertEqual((child.returncode, out.splitlines()[0]), (3, "REFUSED test: the guard was stopped or broke: KeyboardInterrupt"))
        self.assertTrue(gone(pid), "a suite outlived the guard")
        open(pid_file, "w").close()
        repo.config({"breaks": UNIT["breaks"]}, False, seconds=2)
        tool = os.path.join(repo.home, "tools", "test")
        done = subprocess.run(["python3", "-I", "-B", os.path.join(tool, "suites"), "--all"], cwd=repo.root, env=repo.env, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.splitlines()), (0, [
            "NOT RUN unit: python3 was stopped: the time for all suites was over", "COVERED 0 tests, 0 suites",
            "UNREAD 1: unit: python3 was stopped: the time for all suites was over"]))
        self.assertTrue(gone(napping()), "a suite outlived its time")

    def test_what_changed_since_the_proof_is_listed_as_stale(self):
        repo = self.proven()
        told = "- test [--base REV] | test PATH[::NAME] ... | test --all [SUITE ...]: runs this project's tests, in place of any other test command: " \
               "what your change needs, a file, one test, or all of them"
        end = f"1 tools in {repo.home}/tools"
        self.assertEqual(repo.door("list", repo.root), (0, f"{told}\n{end}\n", ""))
        repo.write({"mini.py": FILES["mini.py"] + "\n", "web/a.spec.ts": ""})
        self.assertEqual(repo.door("list", repo.root)[1].splitlines(), [
            told, "STALE test: 1 files are in no suite's sources and not ignored: web/a.spec.ts", "STALE test: 1 test files no suite collects: web/a.spec.ts",
            "STALE test: suite unit: what its selection rests on changed since the proof, so it runs whole", end])
        runner = os.path.join(repo.home, "tools", "test", "suites", "ask.py")
        with open(runner, "a", encoding="utf-8") as handle:
            handle.write("# mine\n")
        lines = repo.door("list", repo.root)[1].splitlines()
        self.assertEqual((lines[0], lines[-3]), ("LEFT OUT test: its files changed since it was proven", "STALE test: its runner is not the one this plugin brings"))
        os.unlink(os.path.join(repo.root, "web", "a.spec.ts"))
        self.assertEqual(self.judged(repo)[0], 0, "proving it again brings the runner back")
        self.assertEqual(repo.door("list", repo.root)[1], f"{told}\n{end}\n")


if __name__ == "__main__":
    unittest.main()
