"""The wait-4-min kit (skills/wait-4-min/wait-4-min.py), run as the `wait-4-min` tool runs it, over logs a test writes."""
import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

KIT = Path(__file__).resolve().parents[1] / "plugins/flights/skills/wait-4-min/wait-4-min.py"
USAGE = ("usage: wait-4-min.py SECONDS [AGE] LOG... (a positive number, the message's age in seconds or unknown, then absolute log paths; "
         "AGE may be left out, as by an older hook that an open chat still runs)\n")


def run(*args):
    return subprocess.run([sys.executable, "-I", "-B", str(KIT), *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=120)


UNSURE = ("exit code unknown: no process was found that still writes it, and no exit file of this run; the form that keeps "
          "the code: rm -f {log}.rc; ({command}) > {log} 2>&1; echo $? > {log}.rc")
# The kit among the processes a test started: those working in its folder, and the kit's own ancestors. The machine's others
# may be runs too, and rightly leave a doubt. A folder that is no /proc makes the kit ask `ps` and `lsof`, as on macOS;
# TOOLS names others for them, "{lsof}:{ps}".
ALONE = """import importlib.util, os, subprocess, sys
spec = importlib.util.spec_from_file_location("wait_4_min", sys.argv[1])
kit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kit)
writers, folder = kit.writers, os.path.realpath(sys.argv[4])
lsof = writers.LSOF  # the real one: TOOLS names others for the kit, never for this filter
def cwds(pids):
    '''{pid: the folder it works in}; one that cannot be read is left out.'''
    if os.path.isdir("/proc/self"):
        found = {}
        for pid in pids:
            try:
                found[pid] = os.readlink(f"/proc/{pid}/cwd")
            except OSError:
                pass
        return found
    out = subprocess.run([lsof, "-w", "-n", "-P", "-d", "cwd", "-F", "pn"], capture_output=True, text=True,
                         errors="replace", timeout=60).stdout
    found, pid = {}, None
    for line in out.splitlines():
        if line[:1] == "p":
            pid = int(line[1:])
        elif line[:1] == "n":
            found[pid] = line[1:]
    if os.getpid() not in found:
        sys.exit("lsof did not tell where this process works, so the test's processes cannot be told apart")
    return found
def alone(listed):
    def table():
        found = listed()
        keep, pid = {1}, os.getpid()
        while pid in found and pid not in keep:
            keep.add(pid)
            pid = found[pid].parent
        where = cwds(found)
        return {pid: one for pid, one in found.items() if pid in keep or os.path.realpath(where.get(pid, "/")) == folder}
    return table
writers._from_proc, writers._from_ps = alone(writers._from_proc), alone(writers._from_ps)
writers.PROC, writers.LOOK = sys.argv[2], 60  # a loaded machine is no reason to doubt here
for name, path in zip(("LSOF", "PS"), sys.argv[3].split(":")):
    setattr(writers, name, path or getattr(writers, name))
sys.exit(kit.main(sys.argv[5:]))
"""


FILLED = ("exit code unknown: this run's start stood in double quotes, where `$?` is filled in before the run, so the {} "
          "in {} is not its code")


# Beside a helper, outside its group: stdin reports EOF once the test process is gone, however it died.
WATCH = """import os, signal, sys
sys.stdin.read()
try:
    os.killpg(int(sys.argv[1]), signal.SIGKILL)
except (ProcessLookupError, PermissionError):  # it ended by itself; macOS refuses a group of zombies alone
    pass
"""


def wait_alone(seconds, *logs, proc="/proc", tools=""):
    return subprocess.run([sys.executable, "-I", "-B", "-c", ALONE, str(KIT), proc, tools, os.path.dirname(logs[0]), seconds,
                           "0", *logs], capture_output=True, text=True, encoding="utf-8", timeout=600)


def wait_no_proc(seconds, *logs, tools=""):
    return wait_alone(seconds, *logs, proc="/no-such-proc", tools=tools)


def wait(seconds, *logs, age="0"):
    return run(seconds, age, *logs)


def kit():
    spec = importlib.util.spec_from_file_location("wait_4_min", KIT)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(module)
    return module


class WaitTest(unittest.TestCase):
    maxDiff = None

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

    def tie(self, group):
        """Ends the process group at the test's end, or once this runner is gone."""
        watcher = subprocess.Popen([sys.executable, "-I", "-B", "-c", WATCH, str(group)], stdin=subprocess.PIPE,
                                   start_new_session=True)
        self.addCleanup(watcher.communicate)

    def hold(self, path):
        """A live process that has the log open for writing and prints nothing."""
        touched = os.stat(path)
        with open(path, "a", encoding="utf-8") as out:
            child = subprocess.Popen(["sleep", "300"], stdout=out, cwd=self.root, start_new_session=True)
        os.utime(path, (touched.st_atime, touched.st_mtime))
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        self.tie(child.pid)
        return child

    def script(self, name, text):
        path = os.path.join(self.root, name)
        Path(path).write_text(f"#!/bin/bash\n{text}\n", encoding="utf-8")
        os.chmod(path, 0o755)

    def start(self, command):
        """As an agent does: a shell of its own group starts the run in the background and is gone; returns the group."""
        shell = subprocess.Popen(["bash", "-c", command], cwd=self.root, start_new_session=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        self.tie(shell.pid)
        self.assertEqual(shell.wait(30), 0)
        return shell.pid

    def until(self, holds, what):
        ends = time.monotonic() + 20
        while not holds():
            self.assertLess(time.monotonic(), ends, f"{what} under {self.root}")
            time.sleep(0.02)

    def assert_answer(self, ran, want):
        # An age a loaded machine stretched by the run's own seconds reads as the age the test set.
        def age(found):
            value = int(found[1])
            return f"{next((set_ for set_ in (0, 600, 700) if set_ <= value <= set_ + 60), value)} s ago"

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
        for live in (running, empty_rc, quoted, blank, inside, own_rc):
            self.hold(live)
        tail = "".join(f"line {n}\n" for n in range(6, 21))
        began = time.monotonic()
        ran = wait_alone("1", passed, failed, running, missing, empty_rc, silent, noted, killed, quoted, blank, inside, own_rc)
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
        ran = wait_alone("90", missing, ended)
        self.assertLess(time.monotonic() - began, 45)
        self.assert_answer(ran, f"NO SUCH LOG {missing}\nENDED {ended} · exit 0 · 0 s ago\nfine\n")

    def test_an_rc_appearing_ends_the_wait(self):
        running = self.log("run.log", "go\n")
        self.hold(running)
        # Over 2 s after the holder started: where `ps` tells starts, one closer to the exit file counts as a later run.
        timer = threading.Timer(2.5, self.log, ("run.log", None, "0\n"))
        timer.start()
        self.addCleanup(timer.cancel)
        began = time.monotonic()
        ran = wait("90", running)
        self.assertLess(time.monotonic() - began, 45)
        self.assert_answer(ran, f"ENDED {running} · exit 0 · 0 s ago\ngo\n")

    def test_a_closing_exit_line_ends_the_wait(self):
        running = self.log("run.log", "go\n")
        self.hold(running)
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
        watch = module.Watch(log)
        watch.update(None)
        self.assertEqual(module.state(watch), (f"ENDED {log} · exit 2, read from its last line · 0 s ago", []))

    def test_the_wait_is_counted_from_the_message(self):
        budget = kit().budget
        for age, want in ((0.0, 240), (100.0, 140), (224.0, 16), (225.0, 15), (226.0, 15), (900.0, 15), (None, 170)):
            with self.subTest(age=age):
                self.assertEqual(budget(240.0, age), want)
        running = self.log("run.log", "one\n", age=600)
        self.hold(running)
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
        ran = wait_alone("1", *logs)
        # 8 logs of 15 full lines are 36,000 characters: every log keeps its head and the same, shorter tail.
        self.assert_answer(ran, "".join(f"ENDED {log} · exit 0 · 0 s ago\n" + "".join(lines[-8:]) for log in logs))
        # Each block is 48 characters, and 414 of them fit.
        many = wait_alone("1", *[f"{folder.name}/no-such-{n:04}.log" for n in range(1000)])
        said = many.stdout.splitlines()
        self.assertEqual((many.returncode, len(said), said[0], said[-1]),
                         (0, 415, f"NO SUCH LOG {folder.name}/no-such-0000.log",
                          "NOT SHOWN: 586 more logs; ask for them in another call"), many.stdout[-300:])

    def test_an_exit_code_older_than_its_log_is_an_earlier_runs(self):
        again = self.log("again.log", "second run\n", "0\n", age=600, rc_age=700)
        self.hold(again)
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
        self.hold(running)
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


    def test_a_process_working_outside_the_test_folder_is_none_of_its_runs(self):
        """`wait_alone` keeps the rest of the machine out on macOS too: there a child of this runner with a piped stdout,
        as `tie` starts, would otherwise be a run that may still write the log, for good."""
        bystander = subprocess.Popen(["sleep", "300"], stdout=subprocess.PIPE, cwd="/", start_new_session=True)
        self.addCleanup(bystander.communicate)
        self.addCleanup(bystander.kill)
        self.tie(bystander.pid)
        log = self.log("done.log", "run\n")
        ran = wait_no_proc("5", log)
        self.assertIsNone(bystander.poll())
        self.assert_answer(ran, f"ENDED {log} · {UNSURE}\nrun\n")

    def test_a_finished_run_ends_the_wait_whatever_its_exit_file_is_called(self):
        self.script("var.sh", 'echo "run $1"; sleep 2; exit $1')
        read = "exit {}, read from {}: not this run's code if its start stood in double quotes, where `$?` is filled in before the run"
        for name, command, exit_file, why in (
                ("the stem's, quotes double", 'nohup bash -c "./var.sh 3 > {0}.log 2>&1; echo $? > {0}.rc" &', "rc", read.format(0, "{}.rc")),
                ("the stem's, quotes single", "nohup bash -c './var.sh 3 > {0}.log 2>&1; echo $? > {0}.rc' &", "rc", read.format(3, "{}.rc")),
                ("the documented one", "rm -f {0}.log.rc; (./var.sh 3) > {0}.log 2>&1; echo $? > {0}.log.rc", "log.rc", "exit 3"),
                ("another one", "nohup bash -c './var.sh 3 > {0}.log 2>&1; echo $? > {0}.code' &", "code", UNSURE),
                ("none", "nohup ./var.sh 3 > {0}.log 2>&1 &", None, UNSURE)):
            for ended, waiting in ((False, wait_alone), (True, wait_alone), (name == "none", wait_no_proc)):
                with self.subTest(name=name, ended=ended, waiting=waiting.__name__):
                    stem = os.path.join(self.root, f"d{len(os.listdir(self.root))}")
                    log = f"{stem}.log"
                    group = self.start(command.format(os.path.basename(stem)))
                    if ended:
                        self.until(lambda: not alive(group) and (not exit_file or os.path.exists(f"{stem}.{exit_file}")), "the run ends")
                    began = time.monotonic()
                    ran = waiting("300", log)
                    self.assertLess(time.monotonic() - began, 150, ran.stdout)
                    said = why.format(stem) if "read from" in why else why
                    if not ended and name == "the stem's, quotes double":  # seen running with `echo 0` already in it
                        said = FILLED.format(0, f"{stem}.rc")
                    self.assert_answer(ran, f"ENDED {log} · {said}{'' if why == UNSURE else ' · 0 s ago'}\nrun 3\n")

    def test_a_killed_run_has_ended_with_no_code(self):
        self.script("var.sh", "echo go; sleep 300")
        group = self.start("nohup bash -c './var.sh > d.log 2>&1; echo $? > d.rc' &")
        log = os.path.join(self.root, "d.log")
        self.until(lambda: os.path.exists(log) and os.path.getsize(log), "the run writes")
        timer = threading.Timer(2, os.killpg, (group, signal.SIGKILL))
        timer.start()
        self.addCleanup(timer.cancel)
        began = time.monotonic()
        ran = wait_alone("300", log)
        self.assertLess(time.monotonic() - began, 150, ran.stdout)
        self.assert_answer(ran, f"ENDED {log} · {UNSURE}\ngo\n")

    def test_a_live_run_that_holds_no_log_open_is_waited_for(self):
        # Each script writes once and closes its log, or has not made it yet, then says nothing.
        self.script("given.sh", 'echo one >> "$1"; exec -a quiet sleep 300 & wait')
        self.script("inside.sh", "echo one >> inside.log; sleep 300 & wait")
        self.script("computed.sh", 'n=$(basename "$0" .sh); echo one >> "$n.log"; sleep 300 & wait')
        self.script("late.sh", "sleep 300 & wait; echo one >> late.log")
        lives = " · 1 lines, last grew 0 s ago · no process holds it open, but pid N (bash), which names it or wrote it, still lives\none\n"
        absent = " · it is not there yet, but pid N (bash), which names it or wrote it, still lives\n"
        doubt = " · 1 lines, last grew 0 s ago · no process holds it open, but pid N (bash) lives and may still write it: look at that process, or wait again\none\n"
        for log, command, want in (("given.log", "nohup ./given.sh given.log &", f"RUNNING {{}}{lives}"),
                                   ("inside.log", "nohup ./inside.sh > /dev/null 2>&1 &", f"RUNNING {{}}{lives}"),
                                   ("computed.log", "nohup ./computed.sh &", f"UNKNOWN {{}}{doubt}"),
                                   ("late.log", "nohup ./late.sh &", f"RUNNING {{}}{absent}"),
                                   ("soon.log", "nohup bash -c 'sleep 300; echo one > soon.log' &", f"RUNNING {{}}{absent}")):
            for waiting in (wait_alone, wait_no_proc):
                with self.subTest(log=log, waiting=waiting.__name__):
                    path = os.path.join(self.root, log)
                    if os.path.exists(path):
                        os.remove(path)
                    group = self.start(command)
                    if "one" in want:
                        self.until(lambda: os.path.exists(path) and os.path.getsize(path), "the run writes")
                    began = time.monotonic()
                    ran = waiting("7", path)
                    self.assertGreaterEqual(time.monotonic() - began, 7)
                    os.killpg(group, signal.SIGKILL)
                    self.until(lambda: not alive(group), "the run is gone")
                    ran.stdout = re.sub(r"pid \d+ \((bash)\)( or one of \d+ more)?", r"pid N (\1)", ran.stdout)
                    self.assert_answer(ran, want.format(path))

    def test_a_writer_seen_once_stands_for_its_run(self):
        # Its script names the log nowhere: only the look that meets `slow` writing tells whose log it is.
        self.script("computed.sh", 'n=$(basename "$0" .sh); sleep 3 >> "$n.log"; sleep 300 & wait')
        self.start("nohup ./computed.sh &")
        log = os.path.join(self.root, "computed.log")
        self.until(lambda: os.path.exists(log), "the run opens its log")
        ran = wait_alone("7", log)
        self.assertRegex(ran.stdout, rf"\ARUNNING {re.escape(log)} · 0 lines, last grew \d+ s ago · no process holds it open, "
                                     r"but pid \d+ \(bash\), which names it or wrote it, still lives\n\Z")

    def test_an_exit_file_of_an_earlier_run_is_not_this_runs(self):
        self.script("var.sh", "sleep 300")
        self.script("append.sh", "sleep 300 & wait; echo x >> append.log")
        for rc in ("d.rc", "d.log.rc"):
            for waiting in (wait_alone, wait_no_proc):
                with self.subTest(rc=rc, waiting=waiting.__name__):
                    log = self.log("d.log", "")
                    Path(self.root, rc).write_text("0\n", encoding="utf-8")
                    time.sleep(0.2)  # within the exit file's second, to which `ps` cuts the start
                    group = self.start("nohup ./var.sh >> d.log 2>&1 &")
                    self.until(lambda: alive(group), "the run lives")
                    ran = waiting("1", log)
                    os.killpg(group, signal.SIGKILL)
                    self.assert_answer(ran, f"RUNNING {log} · 0 lines, last grew 0 s ago · {self.root}/{rc} holds exit 0 from "
                                            "0 s ago, before this run started\n")
                    os.remove(os.path.join(self.root, rc))
        log = self.log("append.log", "old\n")
        Path(self.root, "append.rc").write_text("0\n", encoding="utf-8")
        time.sleep(0.2)
        self.start("nohup ./append.sh &")
        self.assertRegex(wait_alone("1", log).stdout, rf"\ARUNNING {re.escape(log)} · .*append\.rc holds exit 0 from \d+ s ago, before "
                                                r"this run started · no process holds it open, but pid \d+ \(bash\)")
        # The log grew after the exit file and nobody writes it: ended, and the old code is not claimed.
        old = self.log("old.log", "second\n", age=600)
        Path(self.root, "old.rc").write_text("0\n", encoding="utf-8")
        os.utime(os.path.join(self.root, "old.rc"), (time.time() - 700,) * 2)
        self.assert_answer(wait_alone("30", old), f"ENDED {old} · {UNSURE} · {self.root}/old.rc holds exit 0 from 700 s ago and the log "
                                            "grew after it: a new run, or a child still writing\nsecond\n")

    def test_only_an_exit_code_under_the_stem_that_is_the_logs_own_is_read(self):
        for name, rc, owner in (("words.log", "done\n", None), ("empty.log", "", None), ("owned.log", "0\n", "owned")):
            with self.subTest(name=name):
                log = self.log(name, "x\n")
                Path(self.root, name.replace(".log", ".rc")).write_text(rc, encoding="utf-8")
                if owner:
                    self.log(owner, "another log\n")
                self.assert_answer(wait_alone("30", log), f"ENDED {log} · {UNSURE}\nx\n")

    def test_a_reader_and_another_run_do_not_keep_a_finished_run_alive(self):
        log = self.log("d1.log", "x\n")
        self.start("nohup tail -f d1.log > /dev/null 2>&1 &")
        self.script("var.sh", "sleep 300")
        self.start("nohup bash -c './var.sh > d2.log 2>&1; echo $? > d2.code' &")
        # Python, not bash: macOS's `ps -E` tells nothing of the environment of the system's own programs, as `/bin/bash`.
        Path(self.root, "other.sh").write_text(f"#!{sys.executable}\nimport subprocess\nsubprocess.run(['sleep', '300'])\n",
                                               encoding="utf-8")
        os.chmod(os.path.join(self.root, "other.sh"), 0o755)
        self.start("CLAUDE_PID=999999999 nohup ./other.sh &")  # another agent's run
        # Linux's `ps` lacks the `-E` of macOS, which shows the environment behind the command.
        self.script("ps", """[ "$1" = -Eww ] || exec ps "$@"
for pid in ${5//,/ }; do echo "$pid x $(tr '\\0' ' ' < /proc/$pid/environ | grep -o 'CLAUDE_PID=[0-9]*')"; done""")
        os.utime(log)  # all were there before the last line
        told = f":{self.root}/ps" if os.path.isdir("/proc/self") else ""  # without /proc the real `ps` has `-E`
        for waiting in (wait_alone, lambda *args: wait_no_proc(*args, tools=told)):
            with self.subTest(waiting=waiting.__name__):
                began = time.monotonic()
                ran = waiting("300", log)
                self.assertLess(time.monotonic() - began, 150, ran.stdout)
                self.assert_answer(ran, f"ENDED {log} · {UNSURE}\nx\n")

    def test_a_look_that_fails_never_says_ended(self):
        self.assertIsNotNone(shutil.which("lsof"), "lsof is needed: it stands for macOS")
        self.script("broken", "echo no permission >&2; exit 1")
        self.script("silent", "exit 0")
        log = self.log("d.log", "x\n", age=600)
        coded = self.log("coded.log", "x\n", "4\n")
        # A plain code under the stem may be an earlier run's: without a look it says nothing.
        stemmed = self.log("stemmed.log", "x\n", age=600)
        Path(self.root, "stemmed.rc").write_text("0\n", encoding="utf-8")
        for tools, why in ((":/no-such/ps", "ps did not start: No such file or directory"),):
            self.assert_answer(wait_no_proc("3", stemmed, tools=tools),
                               f"UNKNOWN {stemmed} · 1 lines, last grew 600 s ago · {self.root}/stemmed.rc holds exit 0 from 0 s "
                               f"ago, and whether a newer run lives could not be checked: {why}\nx\n")
        for tools, why in (("/no-such/lsof:", "lsof did not start: No such file or directory"),
                           (f"{self.root}/broken:", "lsof exited 1: no permission"),
                           (":/no-such/ps", "ps did not start: No such file or directory"),
                           (f":{self.root}/broken", "broken exited 1: no permission"),
                           (f":{self.root}/silent", "silent exited 0: ")):
            with self.subTest(tools=tools):
                self.assert_answer(wait_no_proc("3", log, coded, tools=tools),
                                   f"UNKNOWN {log} · 1 lines, last grew 600 s ago · whether a process still writes it could not be "
                                   f"checked: {why}\nx\nENDED {coded} · exit 4 · 0 s ago\nx\n")

    def test_an_exit_code_filled_in_before_the_run_is_not_taken(self):
        # In double quotes the caller's shell fills `$?` in: the run exits 3 and its file holds 0.
        self.script("var.sh", "sleep 2; exit 3")
        for waiting in (wait_alone, wait_no_proc):
            with self.subTest(waiting=waiting.__name__):
                stem = f"d{len(os.listdir(self.root))}"
                log = os.path.join(self.root, f"{stem}.log")
                self.start(f'nohup bash -c "./var.sh > {stem}.log 2>&1; echo $? > {stem}.log.rc" &')
                self.assert_answer(waiting("300", log), f"ENDED {log} · {FILLED.format(0, log + '.rc')} · 0 s ago\n")

    def test_a_claude_pid_that_is_no_number_does_not_stop_the_wait(self):
        log = self.log("d.log", "x\n")
        with unittest.mock.patch.dict(os.environ, {"CLAUDE_PID": "none"}):
            self.assert_answer(wait_alone("30", log), f"ENDED {log} · {UNSURE}\nx\n")

    def test_a_machine_that_slept_through_the_wait_answers_what_is_true_on_waking(self):
        # Asleep, the monotonic clock stands still and the wall clock does not.
        for ends, want in ((True, f"ENDED LOG · {UNSURE}"), (False, "RUNNING LOG · 1 lines, last grew ")):
            with self.subTest(ends=ends):
                module = kit()
                log = self.log("d.log", "x\n")
                child = self.hold(log)
                real, slept, pauses = module.time, [0], []

                class Clock:
                    monotonic, strptime, mktime = real.monotonic, real.strptime, real.mktime

                    @staticmethod
                    def time():
                        return real.time() + slept[0]

                    @staticmethod
                    def sleep(seconds):
                        pauses.append(seconds)
                        if len(pauses) == 1:
                            slept[0] = 3600
                            if ends:
                                child.kill()
                                child.wait()
                        real.sleep(seconds)

                module.time = Clock
                watch = module.Watch(log)
                module.wait([watch], 240)
                said = module.state(watch)[0].replace(log, "LOG")
                self.assertEqual(said if ends else re.sub(r"\d+ s ago$", "", said), want)
                self.assertEqual(len(pauses), 2 if ends else 1, "it answers on waking")


def alive(group):
    """Whether a process of the group still runs; one that is dead and not yet reaped does not."""
    listed = subprocess.run(["ps", "-axo", "pgid=,stat="], capture_output=True, text=True, check=True).stdout
    return any(int(line.split()[0]) == group and line.split()[1][0] != "Z" for line in listed.splitlines())


if __name__ == "__main__":
    unittest.main()
