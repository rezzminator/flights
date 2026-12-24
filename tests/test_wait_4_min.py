"""The wait-4-min kit (skills/wait-4-min/wait-4-min.py), run as the `wait-4-min` tool runs it, over logs a test writes."""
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
USAGE = "usage: wait-4-min.py SECONDS LOG... (a positive number, then absolute log paths)\n"


def wait(*args):
    return subprocess.run([sys.executable, "-I", "-B", str(KIT), *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=120)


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
        tail = "".join(f"line {n}\n" for n in range(6, 21))
        began = time.monotonic()
        ran = wait("1", passed, failed, running, missing, empty_rc, silent)
        self.assertGreaterEqual(time.monotonic() - began, 1.0, "a running log is waited for until the limit")
        self.assert_answer(ran, f"ENDED {passed} · exit 0 · 0 s ago\n{tail}"
                                f"ENDED {failed} · exit 1 · 0 s ago\nboom\n"
                                f"RUNNING {running} · 2 lines, last grew 600 s ago\ntwo\n"
                                f"NO SUCH LOG {missing}\n"
                                f"RUNNING {empty_rc} · 0 lines, last grew 600 s ago\n"
                                f"ENDED {silent} · exit 3 · 0 s ago\n")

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

    def test_usage(self):
        ended = self.log("ok.log", "fine\n", "0\n")
        for args in ((), ("270",), ("270", "relative.log"), ("270", ended, "relative.log"), ("0", ended),
                     ("-1", ended), ("nan", ended), ("inf", ended), ("soon", ended)):
            with self.subTest(args=args):
                ran = wait(*args)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (2, "", USAGE))


if __name__ == "__main__":
    unittest.main()
