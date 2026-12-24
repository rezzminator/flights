"""Tests for `tailor verdict` and `status`: a lane, its held jobs and its results on disk, read through the package's own doors."""

import contextlib
import io
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from tailor import lane, relay, verdict
from tests.tailor_project import install

HELD = ("aaa", "bbb", "ccc")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def sets(*rows):
    """(passes, the set's dollars as its jobs' parts) rows as one list of three (outcome, usd) each; which jobs pass rotates
    by set, so that every job of an arm that passes anything is passed in some of its three sets."""
    return [[("pass" if (i + turn) % 3 < passes else "fail", (list(usd) if isinstance(usd, tuple) else [usd]) + [0] * 3)
             for i in range(3)] for turn, (passes, usd) in enumerate(rows)]


def same(passes, usd):
    return sets(*[(passes, usd)] * 3)


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = os.path.realpath(temp.name)
        self.root = os.path.join(self.tmp, "app")
        os.makedirs(os.path.join(self.root, ".git"))
        patch = mock.patch.dict(os.environ, {"XDG_STATE_HOME": os.path.join(self.tmp, "state"),
                                             "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "config")})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("FLIGHTS_LANES_DIR", None)
        self.folder = os.path.join(self.root, ".flights", "lanes", "line")
        self.definition = os.path.join(self.root, ".claude", "agents", "pcm.md")
        write(self.definition, "---\nname: pcm\n---\nwrite\n")

    def make(self, held=HELD):
        shutil.rmtree(os.path.join(self.tmp, "state"), ignore_errors=True)
        write(os.path.join(self.folder, "lane.json"), json.dumps(
            {"lane": "line", "standard": "pcm", "rewind": "edit", "select": {"agent": "pcm"}, "verdict": None}))
        write(os.path.join(self.folder, "check"), "#!/bin/sh\n")
        write(os.path.join(self.folder, "arms", "small", "tree", "a.md"), "small\n")
        state = lane.load(self.root, "line").state
        for job, group in [(job, "held") for job in held] + [("ppp", "practice")]:
            write(os.path.join(state, "jobs", job, "job.json"), json.dumps({"id": job, "group": group}))

    def ran(self, arm, number, job, outcome, usd, why=""):
        one = lane.load(self.root, "line")
        write(os.path.join(one.state, "runs", arm, str(number), job, "result.json"), json.dumps(
            {"job": job, "set": number, "outcome": outcome, "usd": usd, "minutes": 1, "requests": 2,
             "model": "claude-haiku-5-5" if arm == "small" else "claude-opus-5-5", "why": why, "parts": one.parts(arm)}))

    def fill(self, standard, small):
        for arm, rows in (("standard", standard), ("small", small)):
            for number, row in enumerate(rows, 1):
                for i, (job, (outcome, usd)) in enumerate(zip(HELD, row)):
                    self.ran(arm, number, job, outcome, usd[i])
        self.ran("small", 1, "ppp", "fail", 99)

    def call(self, function, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = function(self.root, *args)
        return code, out.getvalue(), err.getvalue()

    def saved(self):
        with open(os.path.join(self.folder, "lane.json"), encoding="utf-8") as handle:
            return json.load(handle)["verdict"]


class RuleTest(Project):
    def test_each_keeping_condition_and_each_near_miss(self):
        cheaper = "and its dearest set {} costs less than the standard's cheapest {}"
        table = [
            ("as many passes, every set cheaper", same(2, 1.0), same(2, 0.9999), "kept",
             "it passes 6 against the standard's 6, " + cheaper.format("$0.9999", "$1.0000")),
            ("a tie in dollars", same(2, 1.0), same(2, 1.0), "dropped",
             "its dearest set $1.0000 is not below the standard's cheapest $1.0000, and its worst set passes 2, not more than the standard's best 2"),
            ("a tie that float sums would break", same(2, (0.1, 0.2)), same(2, 0.3), "dropped",
             "its dearest set $0.3000 is not below the standard's cheapest $0.3000, and its worst set passes 2, not more than the standard's best 2"),
            ("one pass fewer", same(2, 1.0), sets((2, 0.5), (2, 0.5), (1, 0.5)), "dropped",
             "it passes 5 against the standard's 6, and its worst set passes 1, not more than the standard's best 2"),
            ("one set dearer than the standard's cheapest", same(2, 1.0), sets((2, 0.5), (2, 0.5), (2, 1.0001)), "dropped",
             "its dearest set $1.0001 is not below the standard's cheapest $1.0000, and its worst set passes 2, not more than the standard's best 2"),
            ("the worst set beats the best at the same median", same(2, 1.0), sets((3, 0.5), (3, 1.0), (3, 2.0)), "kept",
             "its worst set passes 3, more than the standard's best 2, and its median set $1.0000 costs no more than the standard's $1.0000"),
            ("the worst set only ties the best", sets((2, 1.0), (2, 1.0), (1, 1.0)), sets((3, 1.0), (3, 1.0), (2, 1.0)), "dropped",
             "its dearest set $1.0000 is not below the standard's cheapest $1.0000, and its worst set passes 2, not more than the standard's best 2"),
            ("more passes at a dearer median", same(2, 1.0), sets((3, 0.5), (3, 1.0001), (3, 2.0)), "dropped",
             "its dearest set $2.0000 is not below the standard's cheapest $1.0000, and its median set $1.0001 costs more than the standard's $1.0000"),
            ("no pass against passes", same(2, 1.0), same(0, 0.5), "dropped", "it passes nothing, and an arm with no pass is never kept"),
        ]
        for name, standard, small, result, reason in table:
            with self.subTest(name):
                self.make()
                self.fill(standard, small)
                code, _, err = self.call(verdict.run, "line", "small")
                self.assertEqual((0, "", result, reason), (code, err, self.saved()["result"], self.saved()["reason"]))

    def test_the_table_and_what_is_written(self):
        self.make()
        self.fill(same(2, 1.0), same(3, 0.5))
        code, out, err = self.call(verdict.run, "line", "small")
        self.assertEqual((0, ""), (code, err))
        self.assertEqual("""line, arm small: 3 held jobs, 3 sets an arm
set  standard passes  standard $  small passes  small $
  1                2     $1.0000             3  $0.5000
  2                2     $1.0000             3  $0.5000
  3                2     $1.0000             3  $0.5000
all                6     $3.0000             9  $1.5000
KEPT: it passes 9 against the standard's 6, and its dearest set $0.5000 costs less than the standard's cheapest $1.0000
""", out)
        self.assertEqual({"result": "kept", "arm": "small", "date": time.strftime("%Y-%m-%d"), "jobs": 3,
                          "reason": "it passes 9 against the standard's 6, and its dearest set $0.5000 costs less than the standard's cheapest $1.0000",
                          "standard": {"passes": [2, 2, 2], "usd": [1.0, 1.0, 1.0], "model": "claude-opus-5-5"},
                          "tailored": {"passes": [3, 3, 3], "usd": [0.5, 0.5, 0.5], "model": "claude-haiku-5-5"},
                          "sha256": lane.load(self.root, "line").parts("small")}, self.saved())


class RefusalTest(Project):
    def refused(self, *named):
        code, out, err = self.call(verdict.run, "line", "small")
        self.assertEqual((1, "", "FAILED verdict: line, arm small, is not judged:\n" + "".join(f"  {hole}\n" for hole in named), None),
                         (code, out, err, self.saved()))

    def path(self, arm, number, job):
        return os.path.join(lane.load(self.root, "line").state, "runs", arm, str(number), job)

    def test_every_hole_is_named(self):
        self.make()
        self.refused("standard: 0 complete sets, 3 are needed", "small: 0 complete sets, 3 are needed")

        self.make(held=HELD[:2])
        for arm in ("standard", "small"):
            for number in (1, 2, 3):
                for job in HELD[:2]:
                    self.ran(arm, number, job, "pass", 1)
        self.refused("2 held jobs, 3 are needed")

        self.make()
        self.fill(same(2, 1.0), same(2, 0.5))
        shutil.rmtree(self.path("small", 2, "bbb"))
        self.refused("incomplete set: small set 2 lacks bbb", "small: 2 complete sets, 3 are needed")

        self.make()
        self.fill(same(2, 1.0), same(2, 0.5))
        for number in (1, 2, 3):
            shutil.rmtree(self.path("small", number, "ccc"))
        self.refused("unequal jobs: standard ran aaa, bbb, ccc; small ran aaa, bbb", "incomplete set: small set 1 lacks ccc",
                     "incomplete set: small set 2 lacks ccc", "incomplete set: small set 3 lacks ccc",
                     "small: 0 complete sets, 3 are needed")

        self.make()
        self.fill(same(2, 1.0), same(2, 0.5))
        self.ran("standard", 3, "aaa", "error", None, "the relay never spawned")
        self.refused("unresolved error: standard set 3 job aaa: the relay never spawned", "standard: 2 complete sets, 3 are needed")

        self.make()
        self.fill(same(2, 1.0), same(2, 0.5) + sets((2, 0.5)))
        self.refused("unequal sets: standard has 3, small has 4")

        self.make()
        self.fill(same(2, 1.0), same(2, 0.5))
        write(os.path.join(self.folder, "check"), "#!/bin/sh\nexit 0\n")
        self.refused("standard: 0 complete sets, 3 are needed", "small: 0 complete sets, 3 are needed")

    def test_only_a_tailored_arm_with_a_folder_is_judged(self):
        self.make()
        for arm in ("standard", "none", "../arms/small"):
            with self.subTest(arm):
                self.assertEqual((1, "", f"FAILED verdict: {arm!r} is no tailored arm of line: {self.folder}/arms holds them\n"),
                                 self.call(verdict.run, "line", arm))


class SuspectTest(Project):
    """A held job no standard run passes in any set: the rule is applied with it and without it."""

    JOBS = ("aaa", "bbb", "ccc", "ddd")

    def judged(self, standard, small, usd=(1.0, 0.5), jobs=JOBS):
        """Three equal sets an arm; standard and small name the jobs each passes, usd is {arm's dollars a job} or one job's own."""
        self.make(held=jobs)
        for arm, passed, price in (("standard", standard, usd[0]), ("small", small, usd[1])):
            for number in (1, 2, 3):
                for job in jobs:
                    cost = price.get(job, price[""]) if isinstance(price, dict) else price
                    self.ran(arm, number, job, "pass" if job in passed.split() else "fail", cost)
        return self.call(verdict.run, "line", "small")

    def test_kept_only_when_both_readings_keep(self):
        cheaper = "it passes {} against the standard's {}, and its dearest set {} costs less than the standard's cheapest {}"
        table = [
            ("kept both ways, three jobs left", "aaa bbb ccc", "aaa bbb ccc ddd", (1.0, 0.5), "kept",
             cheaper.format(12, 9, "$2.0000", "$4.0000") + "; kept without the suspect ddd, which no standard run passes, too",
             "suspect, no standard run passes it: ddd; without it standard passes 9, small passes 9", (12, 9)),
            ("kept on all, dropped without the suspect", "aaa bbb ccc", "aaa bbb ddd", (1.0, 0.5), "dropped",
             "without the suspect ddd, which no standard run passes, it passes 6 against the standard's 9, and its worst set "
             "passes 2, not more than the standard's best 3",
             "suspect, no standard run passes it: ddd; without it standard passes 9, small passes 6", (9, 9)),
            ("dropped on dollars without the suspect", "aaa bbb ccc", "aaa bbb ccc",
             ({"": 1.0, "ddd": 2.0}, {"": 1.0, "ddd": 0.1}), "dropped",
             "without the suspect ddd, which no standard run passes, its dearest set $3.0000 is not below the standard's "
             "cheapest $3.0000, and its worst set passes 3, not more than the standard's best 3",
             "suspect, no standard run passes it: ddd; without it standard passes 9, small passes 9", (9, 9)),
            ("dropped on all", "aaa bbb ccc", "aaa bbb ccc", (1.0, 1.0), "dropped",
             "its dearest set $4.0000 is not below the standard's cheapest $4.0000, and its worst set passes 3, not more than "
             "the standard's best 3; suspect, no standard run passes it: ddd",
             "suspect, no standard run passes it: ddd; without it standard passes 9, small passes 9", (9, 9)),
            ("no suspect", "aaa bbb ccc ddd", "aaa bbb ccc ddd", (1.0, 0.5), "kept",
             cheaper.format(12, 12, "$2.0000", "$4.0000"), None, (12, 12)),
        ]
        for name, standard, small, usd, result, reason, said, passes in table:
            with self.subTest(name):
                code, out, err = self.judged(standard, small, usd)
                saved = self.saved()
                self.assertEqual((0, "", result, reason, 4), (code, err, saved["result"], saved["reason"], saved["jobs"]))
                self.assertEqual(passes, (sum(saved["tailored"]["passes"]), sum(saved["standard"]["passes"])))
                lines = out.splitlines()
                self.assertEqual(f"{result.upper()}: {reason}", lines[-1])
                self.assertEqual([said] if said else [], [one for one in lines if one.startswith("suspect")])

    def test_a_job_passed_in_one_set_alone_is_no_suspect(self):
        self.make(held=self.JOBS)
        for arm, price in (("standard", 1.0), ("small", 0.5)):
            for number in (1, 2, 3):
                for job in self.JOBS:
                    failed = arm == "standard" and job == "ddd" and number != 3
                    self.ran(arm, number, job, "fail" if failed else "pass", price)
        code, out, _ = self.call(verdict.run, "line", "small")
        self.assertEqual((0, False, "kept"), (code, "suspect" in out, self.saved()["result"]))

    def test_half_suspects_or_too_few_jobs_left_is_no_ruling(self):
        twelve = tuple(f"j{number:02}" for number in range(1, 13))
        refused = ("{}, which no standard run passes: {} of {} held jobs; half or more, or fewer than 3 jobs left, is no ruling. "
                   "Read the standard's failed runs, skip in lane.json the briefs whose rebuilt start lacks what they need, "
                   "and study new unseen jobs")
        table = [
            ("5 of 12, below half", twelve, " ".join(twelve[:7]), None),
            ("6 of 12, half", twelve, " ".join(twelve[:6]), refused.format("suspects " + ", ".join(twelve[6:]), 6, 12)),
            ("7 of 12, above half", twelve, " ".join(twelve[:5]), refused.format("suspects " + ", ".join(twelve[5:]), 7, 12)),
            ("2 left, below half", HELD, "aaa bbb", refused.format("suspect ccc", 1, 3)),
            ("1 left", self.JOBS, "aaa", refused.format("suspects bbb, ccc, ddd", 3, 4)),
            ("none left", HELD, "", refused.format("suspects aaa, bbb, ccc", 3, 3)),
        ]
        for name, jobs, standard, hole in table:
            with self.subTest(name):
                code, out, err = self.judged(standard, " ".join(jobs), jobs=jobs)
                if hole:
                    self.assertEqual((1, "", f"FAILED verdict: line, arm small, is not judged:\n  {hole}\n", None),
                                     (code, out, err, self.saved()))
                else:
                    self.assertEqual((0, "", "kept", 12), (code, err, self.saved()["result"], self.saved()["jobs"]))


class StatusTest(Project):
    def test_kept_stale_by_each_part_and_the_unjudged(self):
        self.assertEqual((0, "no lanes\n", ""), self.call(verdict.status))
        self.make()
        self.assertEqual((0, "line: no verdict\n", ""), self.call(verdict.status))
        self.fill(same(2, 1.0), same(2, 0.5))
        self.call(verdict.run, "line", "small")
        day = time.strftime("%Y-%m-%d")
        kept = f"line: kept, arm small: passes 6 against 6, median set $0.5000 against $1.0000, 3 held jobs, {day}\n"
        self.assertEqual((0, kept, ""), self.call(verdict.status))
        settings = os.path.join(self.folder, "lane.json")
        with open(settings, encoding="utf-8") as handle:
            judged = handle.read()
        parts = {"lane.json": (settings, judged.replace('"edit"', '"commit"')),
                 "check": (os.path.join(self.folder, "check"), "#!/bin/sh\nexit 1\n"),
                 "arm": (os.path.join(self.folder, "arms", "small", "tree", "a.md"), "bigger\n"),
                 "standard agent": (self.definition, "---\nname: pcm\n---\nwrite more\n")}
        before = {}
        for part, (path, text) in parts.items():
            with self.subTest(part):
                with open(path, encoding="utf-8") as handle:
                    before[part] = handle.read()
                write(path, text)
                self.assertEqual((0, f"line: stale, changed since the {day} verdict on arm small: {part}\n", ""), self.call(verdict.status))
                write(path, before[part])
                self.assertEqual((0, kept, ""), self.call(verdict.status))
        os.unlink(os.path.join(self.folder, "check"))
        self.assertEqual((0, f"line: stale, what arm small's verdict rests on cannot be read: {self.folder}/check cannot be read: "
                             "No such file or directory\n", ""), self.call(verdict.status))
        write(settings, json.dumps({**json.loads(judged), "verdict": {"result": "kept"}}))
        self.assertEqual((0, "line: the verdict in lane.json cannot be read, run `verdict` again\n", ""), self.call(verdict.status))

    def judge(self, standard):
        """A kept verdict on a lane of this standard agent; (the line that says so, the line that cannot tell)."""
        self.make()
        settings = os.path.join(self.folder, "lane.json")
        with open(settings, encoding="utf-8") as handle:
            held = json.load(handle)
        write(settings, json.dumps({**held, "standard": standard}))
        self.fill(same(2, 1.0), same(2, 0.5))
        self.assertEqual(0, self.call(verdict.run, "line", "small")[0])
        day = time.strftime("%Y-%m-%d")
        numbers = f"passes 6 against 6, median set $0.5000 against $1.0000, 3 held jobs, {day}"
        return (f"line: kept, arm small: {numbers}\n",
                f"line: cannot tell whether the standard agent {standard} changed since the {day} verdict on arm small, "
                f"which was kept: {numbers}: no file defines it here\n")

    def test_a_plugin_agent_is_read_from_the_folder_really_installed(self):
        config, day = os.path.join(self.tmp, "config"), time.strftime("%Y-%m-%d")
        for directory, plugin, standard, file, model in ((True, "crew", "crew:boss", "agents/boss.md", "opus"),
                                                         (False, "cached", "cached:deep:hand", "agents/deep/hand.md", "inherit")):
            with self.subTest(standard):
                definition = f"---\nname: {standard.split(':')[-1]}\nmodel: {model}\n---\nlead\n"
                folder = install(config, self.tmp, plugin, {file: definition}, market=plugin, directory=directory)
                kept, blind = self.judge(standard)
                self.assertEqual(os.path.join(folder, file), lane.agent_file(self.root, standard))
                self.assertEqual((0, kept, ""), self.call(verdict.status))
                # A pinned model is the agent's own; an unpinned one runs as the recorded run did.
                asked = relay.model_for(lane.load(self.root, "line"), "standard", {"model": "claude-sonnet-5-6"})
                self.assertEqual(None if model == "opus" else "sonnet", asked)
                write(os.path.join(folder, file), definition + "more\n")
                self.assertEqual((0, f"line: stale, changed since the {day} verdict on arm small: standard agent\n", ""), self.call(verdict.status))
                os.unlink(os.path.join(folder, file))
                lane.agents_in.cache_clear()  # as the next `status` starts
                self.assertEqual((0, blind, ""), self.call(verdict.status))

    def test_of_two_plugins_of_a_name_the_enabled_one_is_read(self):
        config = os.path.join(self.tmp, "config")
        folders = [install(config, self.tmp, "crew", {"agents/boss.md": f"---\nname: boss\n---\n{market}\n"}, market=market) for market in ("one", "two")]
        settings = os.path.join(config, "settings.json")
        for on, folder in zip(("one", "two"), folders):
            with self.subTest(on):
                write(settings, json.dumps({"enabledPlugins": {f"crew@{market}": market == on for market in ("one", "two")}}))
                self.assertEqual(os.path.join(folder, "agents", "boss.md"), lane.agent_file(self.root, "crew:boss"))
        write(settings, json.dumps({"enabledPlugins": {"crew@one": True, "crew@two": True}}))
        self.assertIsNone(lane.agent_file(self.root, "crew:boss"))  # two answers are none
        registry = os.path.join(config, "plugins", "installed_plugins.json")
        write(registry, "{")
        with self.assertRaises(ValueError) as refused:
            lane.agent_file(self.root, "crew:boss")
        self.assertTrue(str(refused.exception).startswith(f"{registry} cannot be read: "), refused.exception)

    def test_an_agent_without_a_file_is_never_silently_kept(self):
        for standard in ("general-purpose", "Explore", "gone:boss"):
            with self.subTest(standard):
                _, blind = self.judge(standard)
                self.assertEqual((0, blind, ""), self.call(verdict.status))
        day = time.strftime("%Y-%m-%d")
        write(os.path.join(self.folder, "check"), "#!/bin/sh\nexit 1\n")
        self.assertEqual((0, f"line: stale, changed since the {day} verdict on arm small: check; cannot tell whether the standard agent "
                             "gone:boss changed: no file defines it here\n", ""), self.call(verdict.status))


if __name__ == "__main__":
    unittest.main()
