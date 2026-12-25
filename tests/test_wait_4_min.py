"""The wait-4-min kit (skills/wait-4-min/wait-4-min.py), run as the `wait-4-min` tool runs it, over logs a test writes."""
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1] / "plugins/flights/skills/wait-4-min/wait-4-min.py"
USAGE = ("usage: wait-4-min.py SECONDS [AGE] LOG... (a positive number, the message's age in seconds or unknown, then absolute log paths; "
         "AGE may be left out, as by an older hook that an open chat still runs)\n")


def run(*args):
    return subprocess.run([sys.executable, "-I", "-B", str(KIT), *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=120)


def wait(seconds, *logs, age="0"):
    return run(seconds, age, *logs)


def kit():
    spec = importlib.util.spec_from_file_location("wait_4_min", KIT)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(module)
    return module


class WaitTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name

    def log(self, name, text=None, rc=None, age=None, rc_age=None):
        path = os.path.join(self.root, name)
        for file, content in ((path, text), (path + ".rc", rc)):
            if content is not None:
                Path(file).write_text(content, encoding="utf-8")
        for file, old in ((path, age), (path + ".rc", rc_age)):
            if old is not None:
                os.utime(file, (time.time() - old, time.time() - old))
        return path

    def assert_answer(self, ran, want):
        # An age a loaded machine stretched by the run's own seconds reads as the age the test set.
        def age(found):
            value = int(found[1])
            return f"{next((set_ for set_ in (0, 600, 700) if set_ <= value <= set_ + 30), value)} s ago"

        got = re.sub(r"(\d+) s ago", age, ran.stdout)
        self.assertEqual((ran.returncode, got, ran.stderr), (0, want, ""), f"logs under {self.root}")

    def test_each_state_in_the_order_given(self):
        passed = self.log("ok.log", "".join(f"line {n}\n" for n in range(1, 21)), "0\n")
        failed = self.log("bad.log", "boom\n", "1\n")
        running = self.log("run.log", "one\ntwo\n", age=600)
        empty_rc = self.log("empty.log", "", "", age=600)
        missing = self.log("gone.log")
        silent = self.log("silent.log", rc="3\n")
        noted = self.log("noted.log", "a\n[exited with code 0]\n", age=600)
        killed = self.log("killed.log", "[exited with code 143]", age=600)
        quoted = self.log("quoted.log", "[exited with code 1]\nstill going\n", age=600)
        blank = self.log("blank.log", "[exited with code 1]\n\n", age=600)
        inside = self.log("inside.log", "x" * 100 + "[exited with code 1]\n", age=600)
        own_rc = self.log("own-rc.log", "[exited with code 7]\n", "", age=600)
        tail = "".join(f"line {n}\n" for n in range(6, 21))
        began = time.monotonic()
        ran = wait("1", passed, failed, running, missing, empty_rc, silent, noted, killed, quoted, blank, inside, own_rc)
        self.assertGreaterEqual(time.monotonic() - began, 1.0, "a running log is waited for until the limit")
        self.assert_answer(ran, f"ENDED {passed} · exit 0 · 0 s ago\n{tail}"
                                f"ENDED {failed} · exit 1 · 0 s ago\nboom\n"
                                f"RUNNING {running} · 2 lines, last grew 600 s ago\ntwo\n"
                                f"NO SUCH LOG {missing}\n"
                                f"RUNNING {empty_rc} · 0 lines, last grew 600 s ago\n"
                                f"ENDED {silent} · exit 3 · 0 s ago\n"
                                f"ENDED {noted} · exit 0, read from its last line · 600 s ago\na\n[exited with code 0]\n"
                                f"ENDED {killed} · exit 143, read from its last line · 600 s ago\n"
                                "[exited with code 143]\n"
                                f"RUNNING {quoted} · 2 lines, last grew 600 s ago\nstill going\n"
                                f"RUNNING {blank} · 2 lines, last grew 600 s ago\n\n"
                                f"RUNNING {inside} · 1 lines, last grew 600 s ago\n{'x' * 100}[exited with code 1]\n"
                                f"RUNNING {own_rc} · 1 lines, last grew 600 s ago\n[exited with code 7]\n")

    def test_a_missing_log_and_ended_ones_are_not_waited_for(self):
        missing, ended = self.log("gone.log"), self.log("ok.log", "fine\n", "0\n")
        began = time.monotonic()
        ran = wait("90", missing, ended)
        self.assertLess(time.monotonic() - began, 45)
        self.assert_answer(ran, f"NO SUCH LOG {missing}\nENDED {ended} · exit 0 · 0 s ago\nfine\n")

    def test_an_rc_appearing_ends_the_wait(self):
        running = self.log("run.log", "go\n")
        timer = threading.Timer(1.5, self.log, ("run.log", None, "0\n"))
        timer.start()
        self.addCleanup(timer.cancel)
        began = time.monotonic()
        ran = wait("90", running)
        self.assertLess(time.monotonic() - began, 45)
        self.assert_answer(ran, f"ENDED {running} · exit 0 · 0 s ago\ngo\n")

    def test_a_closing_exit_line_ends_the_wait(self):
        running = self.log("run.log", "go\n")
        timer = threading.Timer(1.5, self.log, ("run.log", "go\n[exited with code 2]\n"))
        timer.start()
        self.addCleanup(timer.cancel)
        began = time.monotonic()
        ran = wait("90", running)
        self.assertLess(time.monotonic() - began, 45)
        self.assert_answer(ran, f"ENDED {running} · exit 2, read from its last line · 0 s ago\ngo\n"
                                "[exited with code 2]\n")

    def test_a_log_removed_after_its_closing_line_was_read_is_still_answered(self):
        module = kit()
        log = self.log("gone.log", "go\n[exited with code 2]\n")
        read = module.noted_exit

        def read_then_remove(path):
            found = read(path)
            if os.path.exists(path):
                os.remove(path)
            return found

        module.noted_exit = read_then_remove
        self.assertEqual(module.state(log), (f"ENDED {log} · exit 2, read from its last line · 0 s ago", []))

    def test_the_wait_is_counted_from_the_message(self):
        budget = kit().budget
        for age, want in ((0.0, 240), (100.0, 140), (224.0, 16), (225.0, 15), (226.0, 15), (900.0, 15), (None, 170)):
            with self.subTest(age=age):
                self.assertEqual(budget(240.0, age), want)
        running = self.log("run.log", "one\n", age=600)
        began = time.monotonic()
        ran = wait("20", running, age="100")
        took = time.monotonic() - began
        self.assertTrue(15 <= took < 20, f"an old message leaves the 15 s floor, waited {took}")
        self.assert_answer(ran, f"RUNNING {running} · 1 lines, last grew 600 s ago\none\n")

    def test_an_unknown_message_age_is_said(self):
        ended = self.log("ok.log", "fine\n", "0\n")
        self.assert_answer(wait("240", ended, age="unknown"),
                           "WAIT CAPPED at 170 s, not 240: when your message was sent is unknown\n"
                           f"ENDED {ended} · exit 0 · 0 s ago\nfine\n")

    def test_long_lines_are_cut_past_300_characters(self):
        ended = self.log("ok.log", f"{'a' * 300}\n{'b' * 301}\n{'c' * 400}\n", "0\n")
        self.assert_answer(wait("1", ended),
                           f"ENDED {ended} · exit 0 · 0 s ago\n{'a' * 300}\n{'b' * 299}…\n{'c' * 299}…\n")

    def test_the_answer_stays_under_20000_characters(self):
        lines = [f"{n:02}" + "x" * 298 + "\n" for n in range(15)]
        # A folder whose path is 18 characters wherever the tests run: a long temp path would fit fewer lines.
        folder = tempfile.TemporaryDirectory(prefix="wait-", dir="/tmp")
        self.addCleanup(folder.cleanup)
        logs = [self.log(f"{folder.name}/{n}.log", "".join(lines), "0\n") for n in range(8)]
        ran = wait("1", *logs)
        # 8 logs of 15 full lines are 36,000 characters: every log keeps its head and the same, shorter tail.
        self.assert_answer(ran, "".join(f"ENDED {log} · exit 0 · 0 s ago\n" + "".join(lines[-8:]) for log in logs))
        # Each block is 48 characters, and 414 of them fit.
        many = wait("1", *[f"{folder.name}/no-such-{n:04}.log" for n in range(1000)])
        said = many.stdout.splitlines()
        self.assertEqual((many.returncode, len(said), said[0], said[-1]),
                         (0, 415, f"NO SUCH LOG {folder.name}/no-such-0000.log",
                          "NOT SHOWN: 586 more logs; ask for them in another call"), many.stdout[-300:])

    def test_an_exit_code_older_than_its_log_is_an_earlier_runs(self):
        again = self.log("again.log", "second run\n", "0\n", age=600, rc_age=700)
        self.assert_answer(wait("1", again), f"RUNNING {again} · 1 lines, last grew 600 s ago · {again}.rc holds exit 0 "
                                             "from 700 s ago and the log grew after it: a new run, or a child still "
                                             "writing\nsecond run\n")
        # A log written within 2 seconds of its exit code is that run's own.
        own = self.log("own.log", "last words\n", "0\n", age=699, rc_age=700)
        self.assert_answer(wait("1", own), f"ENDED {own} · exit 0 · 700 s ago\nlast words\n")

    def test_a_log_that_cannot_be_read_is_named_beside_the_others(self):
        folder, ended = self.log("dir.log"), self.log("ok.log", "fine\n", "0\n")
        os.mkdir(folder)
        self.assert_answer(wait("1", folder, ended),
                           f"CANNOT READ {folder}: Is a directory\nENDED {ended} · exit 0 · 0 s ago\nfine\n")

    def test_the_previous_form_leaves_the_age_out(self):
        ended = self.log("ok.log", "fine\n", "0\n")
        other = self.log("bad.log", "boom\n", "1\n")
        running = self.log("run.log", "one\n", age=600)
        passed, failed = f"ENDED {ended} · exit 0 · 0 s ago\nfine\n", f"ENDED {other} · exit 1 · 0 s ago\nboom\n"
        still = f"RUNNING {running} · 1 lines, last grew 600 s ago\none\n"
        capped = "WAIT CAPPED at {} s, not {}: when your message was sent is unknown\n"
        for args, want in ((("240", ended), capped.format(170, 240) + passed),
                           (("240", ended, other), capped.format(170, 240) + passed + failed),
                           (("1", running), capped.format(1, 1) + still),
                           (("1", ended, running, other), capped.format(1, 1) + passed + still + failed),
                           (("1", "0", ended, running), passed + still),
                           (("1", "unknown", running), capped.format(1, 1) + still)):
            with self.subTest(args=args):
                began = time.monotonic()
                ran = run(*args)
                took = time.monotonic() - began
                self.assert_answer(ran, want)
                if running in args:
                    self.assertGreaterEqual(took, 1, f"a running log is waited for, waited {took}")

    def test_usage(self):
        ended = self.log("ok.log", "fine\n", "0\n")
        for args in ((), ("270",), ("270", "0"), ("270", "0", "relative.log"), ("270", "0", ended, "relative.log"),
                     ("0", "0", ended), ("-1", "0", ended), ("nan", "0", ended), ("inf", "0", ended),
                     ("soon", "0", ended), ("270", "-1", ended), ("270", "nan", ended), ("270", "", ended),
                     ("270", "relative.log"), ("270", ended, "relative.log"), ("0", ended), ("-1", ended),
                     ("nan", ended), ("inf", ended), ("soon", ended), ("", ended)):
            with self.subTest(args=args):
                ran = run(*args)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (2, "", USAGE))


if __name__ == "__main__":
    unittest.main()
