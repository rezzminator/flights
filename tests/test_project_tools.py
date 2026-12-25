"""A project's own tools: the guard that runs one or refuses, the proof that lets it, what the agents hear of them."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from project_tools import cases, contract, dispute, guard, hook, observe, place, prove
from tests import PLUGIN_DIR
from tests.tool_project import MOODY, READER, SETTERS, Tools

HELD = [{"held": True, "from": "0a0a0a0a #3", "made": {"layout.txt": ".conf", "ü x.conf": "zone=1\n"}, "args": ["zone"], "exit": 0,
         "says": ["ü x.conf:1 sets zone"]}]


# Linux runs these with strace on PATH, and fails without it; macOS has none, so there `prove` watches nothing and says so.
IS_WATCHED = sys.platform == "linux"
UNOBSERVED = ("UNOBSERVED every read: {}; every file of a case stood for one it read, files alike as representatives, "
              "so one it did read may not have been spoiled")
UNWATCHED = [] if IS_WATCHED else [UNOBSERVED.format("there is no strace on PATH")]


def proven(counts, answering):
    """The verdict of a tool with so many answering cases."""
    return f"PROVEN {counts}" + ("" if IS_WATCHED else f", UNOBSERVED {answering}")


class ToolCase(unittest.TestCase):
    def tools(self):
        repo = Tools()
        self.addCleanup(repo.close)
        return repo

    def judged(self, repo, *args, **more):
        """`prove`, its progress lines taken off stderr."""
        code, out, err = repo.door("prove", repo.root, *args, **more)
        return code, out, "".join(line for line in err.splitlines(True) if not line.startswith("prove: "))


class ProveTest(ToolCase):
    def test_the_worked_example_and_its_three_twins(self):
        repo = self.tools()
        repo.setters()
        held = os.path.join(repo.folder, "held ö.json")
        with open(held, "w", encoding="utf-8") as handle:
            json.dump(HELD, handle)
        lines = [*UNWATCHED, "0 of 20 spoiled runs gave the same answer: what was spoiled was not needed there", proven("5 cases, 1 held, 20 spoiled", 4)]
        self.assertEqual(self.judged(repo, "setters", "--held", held), (0, "\n".join(lines) + "\n", ""))
        folder = os.path.join(repo.home, "tools", "setters")
        with open(os.path.join(folder, "cases", "held-1.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {key: value for key, value in HELD[0].items() if key != "held"})
        with open(os.path.join(folder, "proof.json"), encoding="utf-8") as handle:
            proof = json.load(handle)
        self.assertEqual({key: proof[key] for key in ("cases", "held", "spoiled", "unobserved")},
                         {"cases": 5, "held": 1, "spoiled": 20, "unobserved": 0 if IS_WATCHED else 4})
        code, out, _ = repo.door("prove", repo.root, "setters", "--held", held)
        self.assertEqual((code, out.splitlines()[-1]), (0, proven("5 cases, 1 held, 20 spoiled", 4)), "a held case is taken in once and stays held")
        code, out, _ = repo.door("prove", repo.root, "setters")
        self.assertEqual((code, out.splitlines()[-1]), (0, proven("5 cases, 1 held, 20 spoiled", 4)), "without --held too")

        mute = SETTERS.replace('            unread.append(f"{path} {type(error).__name__}")\n', "")
        self.assertNotEqual(mute, SETTERS)
        repo.setters("mute", mute)
        repo.setters("lost", needs=["git", "flights-no-such-command"])
        repo.setters("sly", depends=[])
        none = "expected {}, came exit 0: none | COVERED {} files | UNREAD none"
        rows = [("mute", [
            "case locked.json: exit: expected exit 4, came exit 0: etc/api v2.conf:2 sets host | COVERED 3 files | UNREAD none",
            "case host.json: SILENT: with etc/api v2.conf unreadable: expected etc/api v2.conf:2 sets host or a refusal,"
            " came exit 0: etc/böse.conf:1 sets host | COVERED 3 files | UNREAD none",
            "case host.json: SILENT: with etc/böse.conf unreadable: expected etc/böse.conf:1 sets host or a refusal,"
            " came exit 0: etc/api v2.conf:2 sets host | COVERED 3 files | UNREAD none",
            "case port.json: SILENT: with etc/api v2.conf unreadable: " + none.format("etc/api v2.conf:1 sets port or a refusal", 3)]),
            ("lost", ["it needs flights-no-such-command, which is not on PATH"]),
            ("sly", [f"case {case}.json: UNDECLARED: without layout.txt the answer changes: the tool's code names that file, \"depends\" does not;"
                     " came exit 3 (it ended with exit 5, its last error line: could not look: [Errno 2] No such file or directory: 'layout.txt'): "
                     for case in ("host", "nobody", "port")])]
        for name, faults in rows:
            with self.subTest(name):
                code, out, err = self.judged(repo, name)
                self.assertEqual((code, out.replace(": \n", ":\n"), err),
                                 (1, "".join(line.rstrip() + "\n" for line in (faults if name == "lost" else UNWATCHED + faults)) + f"NOT PROVEN {len(faults)} faults\n", ""))
                self.assertFalse(os.path.exists(os.path.join(repo.home, "tools", name, "proof.json")))

    def test_an_input_is_what_a_run_read_not_what_the_code_names(self):
        repo = self.tools()
        repo.reader({f"data/{at}/stdout": "x\n" for at in range(3)}, read="layout.txt", depends=["layout.txt"])
        code, out, _ = repo.door("prove", repo.root, "reader")
        self.assertEqual((code, out.splitlines()[-1]), (0, proven(f"4 cases, 0 held, {6 if IS_WATCHED else 15} spoiled", 3)), out)
        self.assertEqual([line for line in out.splitlines() if line.startswith("UNOBSERVED")], UNWATCHED)

    def test_a_file_the_question_names_is_no_undeclared_input(self):
        code = ("import json, os, sys\nasked = {}\ntry:\n    if asked.endswith('.json'):\n        asked = json.load(open(asked))['file']\n"
                "    state = open(asked).read().strip()\nexcept OSError as error:\n    sys.exit(f'could not look: {{error}}')\n"
                "print(state)\nprint('COVERED 1 file')\nprint('UNREAD none')\n")
        real = {"from": "a1 #1", "made": {"state": "green\n"}, "args": ["state"], "exit": 0, "says": ["green"]}
        cases = {"a": real, "b": {**real, "from": "b2 #1"}, "gone": {**real, "exit": 3, "says": [], "break": [{"remove": "state"}]},
                 "list": {**real, "made": {**real["made"], "list.json": '{"file": "state"}'}, "args": ["list.json"]}}
        for name, asked, args, last in (("asked", "sys.argv[1]", None, proven("4 cases, 0 held, 4 spoiled", 3)),
                                        ("sly", "'state'", ["other"], "NOT PROVEN 3 faults")):
            with self.subTest(name):
                repo = self.tools()
                repo.add(name, code.format(asked), {case: {**raw, "args": args or raw["args"]} for case, raw in cases.items()}, needs=[], depends=[])
                _, out, _ = repo.door("prove", repo.root, name)
                self.assertEqual((out.splitlines()[-1], out.count(": UNDECLARED: without state ")), (last, 3 if args else 0), out)

    def test_files_read_alike_are_spoiled_as_representatives(self):
        repo = self.tools()
        data = {f"data/{at}.txt": "x\n" for at in range(6)}
        repo.reader(data, read="data")
        code, out, _ = repo.door("prove", repo.root, "reader")
        self.assertEqual((code, out.splitlines()[-1]), (0, proven(f"4 cases, 0 held, {4 if IS_WATCHED else 7} spoiled", 3)), out)
        self.assertEqual([line for line in out.splitlines() if line.startswith("GROUP ")], [
            "GROUP data/**/*.txt (read): 6 files, spoiled only as representatives: without data/0.txt, with data/1.txt empty, "
            "with data/2.txt reshaped, with data/3.txt unreadable"])
        few = self.tools()
        few.reader({f"data/{at}.txt": "x\n" for at in range(4)}, read="data")
        code, out, _ = few.door("prove", few.root, "reader")
        self.assertEqual((code, out.splitlines()[-1]), (0, proven(f"4 cases, 0 held, {12 if IS_WATCHED else 15} spoiled", 3)), "a group of 4 is spoiled file by file")
        self.assertNotIn("GROUP", out)
        silent = self.tools()
        silent.reader(data, read="data", on_error="print('less'); continue")
        for env in (None, silent.shim("strace", "exit 1")):  # watched or not, its silence is found
            code, out, _ = silent.door("prove", silent.root, "reader", env=env)
            self.assertEqual((code, [line.split(": expected")[0] for line in out.splitlines() if "SILENT" in line]),
                             (1, ["case a.json: SILENT: with data/3.txt unreadable (one of 6 data/**/*.txt)"]), out)

    def test_what_it_cannot_observe_is_said(self):
        for tracer, why in (("exit 1", UNOBSERVED.format("strace cannot trace here: it ended with exit 1")), (None, None)):
            with self.subTest(tracer):
                repo = self.tools()
                repo.setters()
                if tracer:
                    env = repo.shim("strace", tracer)
                else:
                    env = repo.shim("docker", "exit 0")
                    repo.setters(code=SETTERS.replace("    try:\n", "    subprocess.run([\"docker\"], check=True)\n    try:\n", 1))
                    why = (UNWATCHED or ["UNOBSERVED case host.json: the tool ran docker: what is read there is not seen; inputs were taken by name too"])[0]
                code, out, _ = repo.door("prove", repo.root, "setters", env=env)
                self.assertEqual((code, out.splitlines()[0], out.splitlines()[-1]),
                                 (0, why, "PROVEN 5 cases, 0 held, 16 spoiled, UNOBSERVED 3"), out)

    def test_it_reports_progress_and_refuses_a_plan_above_its_limit(self):
        repo = self.tools()
        repo.reader({}, read="layout.txt", needs=["git"], depends=["layout.txt"])
        _, _, err = repo.door("prove", repo.root, "reader")
        lines = err.splitlines()
        self.assertEqual(lines[0], "prove: plan: 4 cases")
        self.assertEqual(sorted(re.sub(r": (?:a|b|c|stuck)\.json.*", "", line) for line in lines[1:5]), [f"prove: case {at} of 4" for at in (1, 2, 3, 4)])
        self.assertEqual(lines[5], "prove: plan: 9 spoiled runs in 2 groups")
        self.assertEqual(sorted(line.split(" done: ")[0] for line in lines[6:]), ["prove: group 1 of 2", "prove: group 2 of 2"])
        for most, want in ((9, (0, proven("4 cases, 0 held, 9 spoiled", 3))), (8, (1, "NOT PROVEN 1 faults"))):
            with self.subTest(most), mock.patch.object(prove, "MOST_SPOILED", most), mock.patch.dict(os.environ, repo.env, clear=True):
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                    code = prove.prove(repo.root, "reader")
                self.assertEqual((code, out.getvalue().splitlines()[-1]), want, out.getvalue())
        self.assertEqual(out.getvalue().splitlines()[len(UNWATCHED)], "plan: 9 spoiled runs are more than MOST_SPOILED 8: nothing was spoiled")

    def test_runs_at_once_are_a_quarter_of_the_cpus(self):
        self.assertEqual([prove.at_once(cpus) for cpus in (None, 1, 7, 8, 23, 64)], [1, 1, 1, 2, 5, 8])

    def test_a_trace_is_read_for_what_was_opened_and_looked_at(self):
        folder = self.tools().folder
        os.mkdir(logs := os.path.join(folder, "trace"))
        with open(os.path.join(logs, "log.1"), "w", encoding="utf-8") as handle:
            handle.write('openat(AT_FDCWD</t>, "b\\303\\266", O_RDONLY) = 3</t/b\\303\\266>\n'
                         'openat(AT_FDCWD</t>, "out", O_WRONLY|O_CREAT, 0666) = 3</t/out>\n'
                         'openat(AT_FDCWD</t>, "d", O_RDONLY|O_DIRECTORY) = 3</t/d>\n'
                         'openat(AT_FDCWD</t>, "gone", O_RDONLY) = -1 ENOENT (No such file)\n'
                         'newfstatat(AT_FDCWD</t/d>, "seen", {st_mode=S_IFREG}, 0) = 0\n'
                         'access("plain", R_OK) = 0\n'
                         'newfstatat(AT_FDCWD, "bare", {st_mode=S_IFREG}, 0) = 0\n'
                         'execve("/t/run.sh", ["run.sh"], 0x1 /* 2 vars */) = 0\n'
                         'connect(3<UNIX:[1]>, {sa_family=AF_UNIX, sun_path="/var/run/docker.sock"}, 23) = 0\n')
        self.assertEqual(observe.seen(logs, "/t"), ({"bö", "run.sh"}, {"bare", "d/seen", "plain"}, ["docker"]))

    def test_a_held_case_the_tool_answers_otherwise_waits_for_a_witness(self):
        repo = self.tools()
        repo.setters()
        held = os.path.join(repo.folder, "held.json")
        with open(held, "w", encoding="utf-8") as handle:
            json.dump([{**HELD[0], "says": ["secret answer"]}, {**HELD[0], "exit": 1}, {**HELD[0], "never": ["sets zone"]}], handle)
        repo.ready("setters")
        code, out, err = self.judged(repo, "setters", "--held", held)
        waits = "".join(f"DISPUTED held case {at}: {repo.folder}/held.disputed-HASH.json waits for its witness, the same name ending in .sh\n" for at in (1, 2))
        self.assertEqual((code, re.sub("disputed-[0-9a-f]{12}", "disputed-HASH", out), err),
                         (2, waits + "NOT JUDGED: the tool or a held case is wrong, and nothing here says which: its witness decides\n", ""))
        self.assertEqual(sorted(os.listdir(os.path.join(repo.home, "tools", "setters"))), ["cases", "setters.py", "tool.json"], "no proof stands on")
        self.assertEqual(len(os.listdir(os.path.join(repo.home, "tools", "setters", "cases"))), 5)

    def test_a_corrected_case_keeps_what_still_holds(self):
        def answer(line):
            return guard.Answer(0, f"{line}\nCOVERED 1 a\nUNREAD none\n".encode())

        raw = {"from": "a1 #1", "made": {"a": ""}, "args": ["x"], "exit": 0, "says": ["wrong"], "never": ["_test.go", "other"]}
        partial = {**raw, "exit": 4, "break": [{"remove": "a"}]}
        rows = [("a refusal drops the lines expected of an answer", partial, [guard.Answer(3, why="refused"), answer("x"), answer("n")], [(3, [])],
                 {key: value for key, value in partial.items() if key != "says"} | {"exit": 3}),
                ("what is forbidden stays, but for what the answer holds", raw, [answer("x other"), answer("n")], [(0, ["x other"])],
                 {**raw, "says": ["x other"], "never": ["_test.go"]})]
        for what, case, answers, others, want in rows:
            with self.subTest(what), mock.patch.object(dispute, "ask", side_effect=answers):
                self.assertEqual(dispute.verdict(None, "witness", case, others), want)

    def test_alike_held_cases_are_settled_together(self):
        held = os.path.join(self.tools().folder, "held.json")
        raw = {"from": "a1 #1", "made": {"a": ""}, "args": ["x"], "exit": 0, "says": ["wrong"]}
        alike = [cases.Case(f"held case {at}", True, raw, True) for at in (1, 2)]
        self.assertTrue(dispute.record(held, alike[0], guard.Answer(0, b"right\nCOVERED 1 a\nUNREAD none\n")))
        with open(dispute.paths(held, raw)[1], "w", encoding="utf-8") as handle:
            handle.write("witness")
        with mock.patch.object(dispute, "verdict", return_value={**raw, "says": ["right"]}):
            settled, _, labels = dispute.settle(None, held, alike)
        self.assertEqual(([one.raw["says"] for one in settled], labels), ([["right"], ["right"]], {"held case 1", "held case 2"}))

    def test_a_proof_that_cannot_be_written_leaves_no_held_case_behind(self):
        from codebase_map import cache

        repo = self.tools()
        repo.setters()
        written = cache.write_file

        def full(path, text):
            if path.endswith("proof.json"):
                raise OSError("no space")
            written(path, text)

        folder = os.path.join(repo.home, "tools", "setters", "cases")
        before = sorted(os.listdir(folder))
        with mock.patch.object(cache, "write_file", side_effect=full), self.assertRaisesRegex(OSError, "no space"):
            prove.write(guard.Project(repo.home), "setters", [HELD[0]], {})
        self.assertEqual(sorted(os.listdir(folder)), before)

    def test_a_witness_tells_a_wrong_case_from_a_wrong_tool(self):
        right, by_hand = HELD[0], "grep -Hn \"^$1=\" *.conf | sed 's/:\\([0-9]*\\):.*/:\\1 sets '$1/"
        wrong = {**right, "says": ["ü x.conf:2 sets zone"]}
        idle = {**right, "made": {**right["made"], "spare": "x"}, "break": [{"remove": "spare"}], "exit": 3, "says": []}
        needed = {**idle, "made": {**right["made"], "a.conf": "b=1\n"}, "break": [{"unreadable": "ü x.conf"}]}
        blind = SETTERS.replace("if line.startswith(", 'if args[0] != "zone" and line.startswith(')
        mute = SETTERS.replace('            unread.append(f"{path} {type(error).__name__}")\n', "")
        agrees, was_wrong = "its witness agrees with the case", "the case was wrong, it takes the answer its witness and the tool agree on"
        nothing = "the witness {} settles nothing: "
        rows = [("a wrong case", SETTERS, wrong, by_hand, 0, was_wrong, {**right, "says": right["says"]}),
                ("a wrong tool", blind, right, by_hand, 1, agrees, None),
                ("a wrong tool, its answer echoed", blind, right, "echo none", 2, nothing + "it answers the same where there is nothing to look at", None),
                ("a wrong tool, the witness as blind", blind, right, "test -f layout.txt && echo nothing", 2, nothing + "it agrees with neither answer", None),
                ("a witness that breaks", SETTERS, wrong, "echo half; exit 9", 2,
                 nothing + "it gives no answer: it ended with exit 9, its last error line: none", None),
                ("a break nothing needs", SETTERS, idle, by_hand, 0, was_wrong, {key: value for key, value in {**idle, **right}.items() if key != "break"} | {"made": idle["made"]}),
                ("a break said in part", SETTERS, needed, by_hand, 0, was_wrong, {**needed, "exit": 4}),
                ("a break not said", mute, needed, by_hand, 1, agrees, None)]
        for what, code, case, witness, want, said, stored in rows:
            with self.subTest(what):
                repo = self.tools()
                repo.setters(code=code)
                held = os.path.join(repo.folder, "held.json")
                with open(held, "w", encoding="utf-8") as handle:
                    json.dump([case], handle)
                self.assertEqual(self.judged(repo, "setters", "--held", held)[0], 2)
                file, = (os.path.join(repo.folder, name) for name in os.listdir(repo.folder) if name.startswith("held.disputed-"))
                script = file.removesuffix(".json") + ".sh"
                with open(script, "w", encoding="utf-8") as handle:
                    handle.write(witness)
                got, out, _ = self.judged(repo, "setters", "--held", held)
                first = "NOT JUDGED: " + said.format(script) if want == 2 else f"SETTLED held case 1: {said}"
                self.assertEqual((got, out.splitlines()[0]), (want, first), out)
                proof = os.path.join(repo.home, "tools", "setters", "proof.json")
                self.assertEqual(os.path.exists(proof), want == 0)
                if want == 1:
                    self.assertIn(f"held case 1: {'exit' if case is needed else 'answer'}", out.splitlines())
                    self.assertRegex(out.splitlines()[-1], "^NOT PROVEN [1-9]")
                if stored:
                    with open(os.path.join(repo.home, "tools", "setters", "cases", "held-1.json"), encoding="utf-8") as handle:
                        self.assertEqual(json.load(handle), {key: value for key, value in stored.items() if key != "held"})
                    self.assertEqual(self.judged(repo, "setters", "--held", held)[:2], (0, out), "a settled case is taken in once")
                for less in ([], [{**case, "says": ["none"], "exit": 0, "break": []}]):  # thrown out, or bent to the tool
                    with open(held, "w", encoding="utf-8") as handle:
                        json.dump(less, handle)
                    self.assertEqual(self.judged(repo, "setters", "--held", held),
                                     (2, f"NOT JUDGED: the held case disputed in {file} was changed or taken out of {held}: put it back\n", ""))

    def test_too_few_cases_and_bad_ones(self):
        repo = self.tools()
        real = {"from": "a1 #1", "made": {"a": ""}, "args": ["glad"], "exit": 0, "says": ["glad"]}
        repo.add("moody", MOODY, {"a": real, "b": {**real, "from": "a1 #2"}, "c": {**real, "at": repo.base, "made": {}, "paths": ["gone"]},
                                  "d": {**real, "says": []}, "e": {**real, "at": "f" * 40, "paths": ["etc"]},
                                  "f": {**real, "args": [os.path.join(repo.root, "etc")]}, "g": {**real, "made": {"../a": ""}}}, needs=[], depends=["*.none", "etc/*"])
        code, out, _ = repo.door("prove", repo.root, "moody")
        self.assertEqual((code, out), (1, "nothing here matches *.none, which it depends on\nNOT PROVEN 1 faults\n"))
        with open(os.path.join(repo.home, "tools", "moody", "tool.json"), encoding="utf-8") as handle:
            tool = json.load(handle)
        repo.write({".flights/tools/moody/tool.json": json.dumps({**tool, "depends": ["etc/z*"]}), ".flights/tools/moody/cases/h.json": "{"})
        code, out, _ = repo.door("prove", repo.root, "moody")
        self.assertEqual((code, out.splitlines()), (1, [
            *UNWATCHED,
            "case d.json: case: \"says\" is no list of lines, and there is no \"out\"",
            "case g.json: case: \"made\" is no table of path and text",
            "the case h.json cannot be read: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)",
            "cases with \"break\": expected at least 1, found 0",
            "past runs behind the answering cases: expected at least 2, found 1",
            f"case c.json: case: commit {repo.base} does not hold all of gone",
            f"case e.json: UNCHECKED: this clone does not hold {'f' * 40}",
            "case f.json: case: its arguments name the real checkout",
            "depends etc/z*: NOT TRIED: no case that came out right holds a file it matches",
            "NOT PROVEN 9 faults"]))

    def test_it_says_when_it_could_not_judge(self):
        repo = self.tools()
        repo.setters()
        bad = os.path.join(repo.folder, "bad.json")
        with open(bad, "w", encoding="utf-8") as handle:
            handle.write('{"cases": []}')
        odd, gone = os.path.join(repo.folder, "odd.json"), os.path.join(repo.folder, "gone.json")
        for file, more in ((odd, {"exit": 9}), (gone, {"at": "f" * 40, "paths": ["etc"]})):
            with open(file, "w", encoding="utf-8") as handle:
                json.dump([{**HELD[0], **more}], handle)
        tools = os.path.join(repo.home, "tools")
        rows = [(("none",), f"NOT JUDGED: there is no tool none in {tools}\n"),
                (("setters", "--held", bad), f"NOT JUDGED: {bad} is no list of cases\n"),
                (("setters", "--held", odd), f"NOT JUDGED: held case 1 in {odd} is no case: \"exit\" is none of 0, 1, 2, 3, 4\n"),
                (("setters", "--held", gone), f"NOT JUDGED: held case 1 is wrong, not the tool: this clone does not hold {'f' * 40}\n"),
                (("setters", "--held", bad + "x"), f"NOT JUDGED: the held cases in {bad}x cannot be read: [Errno 2] No such file or directory: '{bad}x'\n")]
        for args, want in rows:
            with self.subTest(args):
                self.assertEqual(self.judged(repo, *args), (2, want, ""))
        tree = repo.git("rev-parse", "HEAD^{tree}").strip()
        os.unlink(os.path.join(repo.root, ".git", "objects", tree[:2], tree[2:]))
        code, out, _ = repo.door("prove", repo.root, "setters")
        self.assertEqual((code, re.sub(r"\): .*", "", out)), (2, "NOT JUDGED: git read-tree failed (exit 128\n"))

    def test_a_contract_with_one_field_wrong(self):
        good = {"says": "a", "use": "ab KEY", "run": ["x"], "seconds": 1, "needs": [], "depends": [], "by_hand": "b", "chore": "c", "built": "20260101-1200"}
        self.assertEqual(contract.tool("ab", {**good, "says": "é" * 160, "seconds": 600}), {**good, "says": "é" * 160, "seconds": 600})
        rows = [("says", "é" * 161), ("says", "a\nb"), ("says", None), ("says", " "), ("use", "abc KEY"), ("run", []), ("run", "x"), ("run", [1]), ("seconds", 0),
                ("seconds", 601), ("seconds", True), ("seconds", "5"), ("needs", ["a b"]), ("needs", None), ("depends", ["../a"]), ("depends", ["/a"]), ("by_hand", ""), ("built", "today")]
        for key, value in rows:
            with self.subTest(key, value=value), self.assertRaises(guard.Refused) as caught:
                contract.tool("ab", {**good, key: value})
            self.assertEqual(str(caught.exception).split('"')[1], key)
        with self.assertRaises(guard.Wrong) as wrong:
            contract.case({"from": "a1 #1", "args": [], "made": {"a": ""}})
        self.assertEqual(wrong.exception.args[1].split('"')[1], "exit")
        for name in ("a", "a" * 33, "Ab", "1a", "a b"):
            with self.subTest(name), self.assertRaises(guard.Refused):
                contract.tool(name, {**good, "use": name})


class GuardTest(ToolCase):
    def test_what_each_way_to_end_comes_to(self):
        repo = self.tools()
        repo.moody()
        repo.ready("moody")
        end, hand = "COVERED 1 mood\nUNREAD none\n", "BY HAND: grep -rn '^KEY=' etc\n"
        lacks = "its last two lines do not say what it covered and what it left unread, its last error line: none"

        def refused(why, *said):
            return 3, f"REFUSED moody: {why}\n{hand}" + ("It said, which is no answer:\n" + "".join(f"  | {line}\n" for line in said) if said else ""), ""
        cover = ("COVERED 1 mood", "UNREAD none")
        rows = [("fine ü x", (0, "fine ü x\n" + end, "")), ("red", (1, "red\n" + end, "")), ("usage", (2, "usage\n" + end, "")),
                ("part", (4, "x\nCOVERED 1 mood\nUNREAD 2: a b, ü\n", "")), ("half zero", (0, "none\nCOVERED 0 files, 2 moods\nUNREAD none\n", "")),
                ("done child", (0, "done child\n" + end, "")),
                ("hang", refused("it took longer than 4s", "hang", *cover)),
                ("child", refused("it left a process of its own running", "child", *cover)),
                ("killed", refused("it was killed by signal 9", "killed", *cover)),
                ("flood", refused("it printed more than 1000000 bytes", "x" * 4000)),
                ("middle", refused(lacks, *cover, "and more")),
                ("malformed", refused(lacks, "x", "COVERED some moods", "UNREAD none")),
                ("no unread", refused(lacks, "x", "COVERED 1 mood")),
                ("zero unread", refused(lacks, "x", "COVERED 1 mood", "UNREAD 0: none")),
                ("silence", refused(lacks)),
                ("zero", refused("it covered nothing: COVERED 0 files, 0 moods", "none", "COVERED 0 files, 0 moods", "UNREAD none")),
                ("seven", refused("it ended with exit 7, its last error line: the last word", "seven", *cover))]
        for mood, want in rows:
            with self.subTest(mood):
                self.assertEqual(repo.call("moody", mood), want)
        uses = repo.uses()
        self.assertEqual([(row["tool"], row["args"], row["exit"], row["checkout"]) for row in uses],
                         [("moody", [mood], want[0], repo.root) for mood, want in rows])
        self.assertEqual([row["bytes"] for row in uses], [len(want[1].encode()) for _, want in rows])
        self.assertEqual([row["refused"] for row in uses][5:8], [None, "it took longer than 4s", "it left a process of its own running"])
        self.assertEqual(sorted(uses[0]), ["args", "bytes", "checkout", "exit", "refused", "seconds", "time", "tool"])

    def test_a_worktree_with_blanks_answers_for_itself_and_shares_the_proof(self):
        repo = self.tools()
        repo.setters()
        repo.ready("setters")
        repo.git("add", "-A")
        repo.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "tools")
        tree = os.path.join(repo.folder, "tree ü x")
        repo.git("worktree", "add", "-q", "--detach", tree)
        self.assertEqual(repo.call("setters", "zone"), (0, "etc/z.conf:1 sets zone\nCOVERED 3 files\nUNREAD none\n", ""))
        proofs = os.listdir(os.path.join(repo.home, "state", "proofs"))
        repo.write({"etc/z.conf": "a=1\nzone=2\n"}, tree)
        self.assertEqual(repo.call("setters", "zone", root=tree, cwd=os.path.join(tree, "etc")), (0, "etc/z.conf:2 sets zone\nCOVERED 3 files\nUNREAD none\n", ""))
        self.assertEqual(os.listdir(os.path.join(repo.home, "state", "proofs")), proofs, "one proof for both")
        self.assertEqual([row["checkout"] for row in repo.uses()], [repo.root, tree])
        self.assertEqual((repo.git("status", "--short"), os.path.exists(os.path.join(tree, ".flights", "state"))), ("", False))

    def test_a_tool_that_is_no_longer_what_was_proven(self):
        repo = self.tools()
        repo.setters()
        repo.ready("setters")
        folder = os.path.join(repo.home, "tools", "setters")
        kept = os.path.join(repo.folder, "kept")
        shutil.copytree(folder, kept)
        layout = os.path.join(repo.root, "layout.txt")
        listed = "- setters KEY: which file sets a key\n1 tools in " + os.path.join(repo.home, "tools") + "\n"
        self.assertEqual(repo.call(), (0, listed, ""))

        def told(why):
            hand = "its tool.json does not say how" if why.startswith("its tool.json") else "grep -rn '^KEY=' etc"
            return 3, f"REFUSED setters: {why}\nBY HAND: {hand}\n", ""
        changed = "its files changed since it was proven"
        rows = [("tool.json", "{", "its tool.json cannot be read: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"),
                ("tool.json", "[]", "its tool.json cannot be read: it is no JSON object"),
                ("tool.json", None, "its tool.json cannot be read: No such file or directory"),
                ("setters.py", SETTERS + "\n", changed), ("cases/port.json", "{}", changed), ("extra.py", "", changed),
                ("proof.json", None, "it is not proven: its proof.json cannot be read: No such file or directory"),
                ("proof.json", "{}", changed)]
        for file, text, why in rows:
            with self.subTest(file, text=text):
                if text is None:
                    os.unlink(os.path.join(folder, file))
                else:
                    repo.write({f".flights/tools/setters/{file}": text})
                self.assertEqual(repo.call("setters", "zone"), told(why))
                self.assertEqual(repo.call()[1].splitlines()[0], f"LEFT OUT setters: {why}")
                shutil.rmtree(folder)
                shutil.copytree(kept, folder)
        os.symlink(layout, os.path.join(folder, "link"))
        self.assertEqual(repo.call("setters", "zone"), told("its link is a link: a tool holds its own files"))
        os.unlink(os.path.join(folder, "link"))
        os.unlink(layout)
        self.assertEqual(repo.call("setters", "zone"), told("nothing here matches layout.txt, which it depends on"))
        repo.write({"layout.txt": ".conf\n"})
        self.assertEqual(repo.call("setters", "zone")[0], 0)
        self.assertEqual(repo.call("nosuch", "x"), (2, listed.rstrip("\n") + ", none named nosuch\n", ""))

    def test_its_cases_run_again_when_what_it_rests_on_changed(self):
        repo = self.tools()
        repo.setters()
        repo.ready("setters")
        own = os.path.join(repo.folder, "bin")
        os.makedirs(own)
        env = {**repo.env, "PATH": own + os.pathsep + repo.env["PATH"]}
        real = shutil.which("git", path=repo.env["PATH"])
        with open(os.path.join(own, "git"), "w", encoding="utf-8") as handle:
            handle.write(f'#!/bin/sh\nexec {real} "$@"\n')
        os.chmod(os.path.join(own, "git"), 0o755)
        self.assertEqual([repo.call("setters", "zone", env=one)[0] for one in (env, repo.env)], [0, 0])
        # At the same path a new git that lists nothing: the answer would be a calm `none`.
        fake = f'#!/bin/sh\ncase "$*" in "ls-files -z") exit 0;; esac\nexec {real} "$@"\n'
        with open(os.path.join(own, "git"), "w", encoding="utf-8") as handle:
            handle.write(fake)
        code, out, _ = repo.call("setters", "zone", env=env)
        self.assertEqual((code, out), (3, "REFUSED setters: its case host.json is not right here: exit: expected exit 0, came exit 3 (it covered nothing:"
                                          " COVERED 0 files): none | COVERED 0 files | UNREAD none\nBY HAND: grep -rn '^KEY=' etc\n"))
        self.assertEqual(repo.call("setters", "zone")[0], 0, "the old git's proof stands")

    def test_a_proof_is_not_kept_for_files_that_changed_under_it(self):
        repo = self.tools()
        repo.setters()
        repo.ready("setters")
        with mock.patch.dict(os.environ, repo.env, clear=True):
            project = guard.Project(repo.home)
            tool, _ = project.proven("setters")
            with self.assertRaises(guard.Refused) as caught:
                project.hold(tool, "setters", "what stood before")
        self.assertEqual(str(caught.exception), "what it rests on changed while its cases ran")
        self.assertFalse(os.path.exists(os.path.join(project.state, "proofs", "setters-what stood before")))

    def test_what_the_guard_cannot_look_at_is_said(self):
        repo = self.tools()
        repo.moody()
        repo.ready("moody")
        alone = os.path.join(repo.folder, "alone")
        os.makedirs(alone)
        os.symlink(shutil.which("python3"), os.path.join(alone, "python3"))
        hand = "BY HAND: grep -rn '^KEY=' etc\n"
        self.assertEqual(repo.call("moody", "glad", env={**repo.env, "PATH": alone}),
                         (3, "REFUSED moody: its cases need git, which did not run: [Errno 2] No such file or directory: 'git'\n" + hand, ""))
        # A file where the state folder should be stops root too.
        shutil.rmtree(os.path.join(repo.home, "state"))
        repo.write({".flights/state": "in the way"})
        code, out, err = repo.call("moody", "glad")
        self.assertEqual((code, out), (0, "glad\nCOVERED 1 mood\nUNREAD none\n"))
        self.assertEqual([line.split(" could not be kept: ")[0] for line in err.splitlines()],
                         ["its proof, so its cases run again at each call,", "the row of this use"])

        shutil.rmtree(os.path.join(repo.home, "tools"))
        repo.write({".flights/tools": "in the way"})
        self.assertEqual([repo.call(*args) for args in ((), ("moody", "glad"))],
                         [(3, f"REFUSED: the guard broke: NotADirectoryError: [Errno 20] Not a directory: '{repo.home}/tools'\n", "")] * 2)

        clone = self.tools()
        clone.setters()
        clone.ready("setters")
        lost = os.path.join(clone.folder, "lost")  # the same files in a repository that never had the cases' commit
        shutil.copytree(clone.root, lost, ignore=shutil.ignore_patterns(".git", "state"))
        for args in (("init", "-q"), ("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "new")):
            subprocess.run(["git", "-C", lost, *args], env=clone.env, check=True)
        self.assertEqual(clone.call("setters", "zone", root=lost)[0], 0, "a case that needs no commit was checked")
        shutil.rmtree(os.path.join(lost, ".flights", "state"))
        project = guard.Project(os.path.join(lost, ".flights"))
        os.unlink(os.path.join(project.tools, "setters", "cases", "nobody.json"))
        with mock.patch.dict(os.environ, clone.env, clear=True), self.assertRaises(guard.Refused) as caught:
            project.hold(guard.read(os.path.join(project.tools, "setters", "tool.json"), "", True), "setters", "mark")
        self.assertEqual(str(caught.exception), "none of its answering cases could be checked: this clone does not hold their commits")

    def test_two_first_calls_at_once(self):
        repo = self.tools()
        repo.setters()
        repo.ready("setters")
        both = [repo.start("setters", key) for key in ("zone", "port")]
        said = [child.communicate(timeout=300) + (child.returncode,) for child in both]
        self.assertEqual(said, [("etc/z.conf:1 sets zone\nCOVERED 3 files\nUNREAD none\n", "", 0), ("etc/api v2.conf:1 sets port\nCOVERED 3 files\nUNREAD none\n", "", 0)])
        self.assertEqual((sorted(row["args"][0] for row in repo.uses()), len(os.listdir(os.path.join(repo.home, "state", "proofs")))), (["port", "zone"], 1))

    def test_a_guard_that_is_stopped_stops_its_tool(self):
        repo = self.tools()
        repo.moody(seconds=60)
        repo.ready("moody")
        self.assertEqual(repo.call("moody", "glad")[0], 0)
        child = repo.start("moody", "hang")
        self.addCleanup(child.kill)
        tool, end = None, time.monotonic() + 30
        while tool is None and time.monotonic() < end:
            listed = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, check=True).stdout.split("\n")
            tool = next((int(row.split()[0]) for row in listed if row.split()[1:] == [str(child.pid)]), None)
        self.assertIsNotNone(tool)
        time.sleep(0.2)  # shortcut: SIGTERM must meet the tool running, not its start
        child.terminate()
        out, _ = child.communicate(timeout=30)
        self.assertEqual((child.returncode, out.splitlines()[0]), (3, "REFUSED moody: the guard was stopped or broke: KeyboardInterrupt"))
        with self.assertRaises(ProcessLookupError):
            os.kill(tool, 0)

    def test_a_case_never_sees_the_real_checkout(self):
        repo = self.tools()
        spy = ("import os, sys\nroot = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'root')).read()\n"
               "for key, value in sorted(os.environ.items()):\n    if root in value or key.startswith('GIT_'):\n        print(key, value)\n"
               "print(os.getcwd() == os.environ['PWD'], root in os.getcwd(), root in ' '.join(sys.argv), os.path.exists('.git'), os.environ['KEPT'])\n"
               "print('COVERED 1 look\\nUNREAD none')\n")
        repo.add("spy", spy, {}, needs=[], depends=[])
        repo.write({".flights/tools/spy/root": repo.root})
        link = os.path.join(repo.folder, "link")
        os.symlink(repo.root, link)
        project = guard.Project(repo.home)
        tool = guard.read(os.path.join(project.tools, "spy", "tool.json"), "", True)
        case = {"at": repo.base, "paths": ["etc"], "args": [], "exit": 0}
        env = {**os.environ, "PWD": repo.root, "OLDPWD": repo.root, "GIT_DIR": repo.root + "/.git", "MINE": repo.root, "KEPT": repo.root + "2",
               "PATH": os.pathsep.join([repo.root + "/bin", link + "/bin", os.environ["PATH"]]), "LIST": f"/a:{repo.root}/b:{link}/c"}
        with mock.patch.dict(os.environ, env, clear=True):
            answer = project.run_case(tool, "spy", case)
            self.assertEqual(guard.outer("/t", {repo.root})["LIST"], "/a")
        self.assertEqual((answer.exit, answer.lines), (0, [f"KEPT {repo.root}2", f"True False False True {repo.root}2", "COVERED 1 look", "UNREAD none"]))
        with mock.patch.dict(os.environ, {"KEPT": "x"}), mock.patch.object(tempfile, "gettempdir", return_value=repo.root):
            self.assertEqual(project.run_case(tool, "spy", case).lines[0], "True False False True x", "a temporary folder inside the checkout is not used")

    def test_a_spoiled_file(self):
        folder = os.path.realpath(tempfile.mkdtemp(prefix="flights-spoil-"))
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "ü x")
        # A mode stops nobody who is root, in a container as elsewhere: chmod that does nothing stands for that.
        for label, chmod in (("a user", os.chmod), ("root", lambda *_: None)):
            for kind, want in (("unreadable", "error"), ("empty", ""), ("remove", None)):
                with self.subTest(label, kind=kind):
                    if os.path.lexists(path):
                        os.unlink(path)
                    with open(path, "w", encoding="utf-8") as handle:
                        handle.write("text")
                    with mock.patch.object(guard.os, "chmod", chmod):
                        guard.spoil(kind, path)
                    try:
                        with open(path, encoding="utf-8") as handle:
                            got = handle.read()
                    except FileNotFoundError:
                        got = None
                    except OSError:
                        got = "error"
                    self.assertEqual((got, os.listdir(folder)), (want, [] if want is None else ["ü x"]))
        with self.assertRaises(guard.Wrong):
            guard.spoil("empty", path)
        with self.assertRaises(guard.Wrong):
            guard.inside(folder, "../x")


class PlaceTest(ToolCase):
    def test_the_guard_is_written_updated_and_never_overwrites_another_file(self):
        repo = self.tools()
        path, now = os.path.join(repo.home, "run"), place.number(place.shipped())
        with open(place.SHIPPED, encoding="utf-8") as handle:
            text = handle.read()
        self.assertLessEqual(text.count("\n"), 240)
        newer, older = (text.replace(f"# flights guard {now}\n", f"# flights guard {n}\n", 1) for n in (now + 1, now - 1))
        rows = [(None, 0, f"guard {now} written to {path}", text), (text, 0, f"guard {now} stands at {path}", text),
                (older, 0, f"guard {now - 1} at {path} updated to {now}", text), (text + "#", 0, f"guard {now} at {path} updated to {now}", text),
                (newer, 1, f"NOT PLACED: {path} is guard {now + 1}, newer than this plugin's {now}: update the plugin", newer),
                ("mine\n", 1, f"NOT PLACED: {path} is no flights guard: move it away first", "mine\n")]
        for stands, code, said, left in rows:
            with self.subTest(said):
                if stands is not None:
                    repo.write({".flights/run": stands})
                self.assertEqual(repo.door("place", repo.root), (code, said + "\n", ""))
                with open(path, encoding="utf-8") as handle:
                    self.assertEqual(handle.read(), left)
        os.unlink(path)
        self.assertEqual(repo.door("list", repo.root),
                         (0, f"0 tools in {repo.home}/tools\nGUARD: no guard stands at {path}: run `project_tools place`\n", ""))
        self.assertEqual([repo.door(*args)[0] for args in ((), ("prove", repo.root), ("list", repo.root + "x"), ("prove", repo.root, "a", "--hel", "b"))], [2] * 4)


    def test_a_newer_guard_placed_meanwhile_is_not_written_over(self):
        repo = self.tools()
        path, now = os.path.join(repo.home, "run"), place.number(place.shipped())
        text = place.shipped().decode("utf-8")
        older, newer = (text.replace(f"# flights guard {now}\n", f"# flights guard {n}\n", 1) for n in (now - 1, now + 1))
        repo.write({".flights/run": older})
        with mock.patch.object(place.fcntl, "flock", side_effect=lambda *_: repo.write({".flights/run": newer})):
            self.assertEqual(place.place(repo.root)[1], False)
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), newer)


class HookTest(ToolCase):
    def hear(self, repo, agent="flights:foreman", cwd=None, raw=None):
        payload = {"hook_event_name": "SubagentStart", "agent_type": agent, "agent_id": "a", "session_id": "s", "cwd": cwd or repo.root}
        code, out, err = repo.door("hook", stdin=json.dumps(payload) if raw is None else raw)
        self.assertEqual((code, err), (0, ""))
        return out and json.loads(out)

    def rows(self, repo, name):
        try:
            with open(os.path.join(repo.folder, "logs", "flights", name), encoding="utf-8") as handle:
                return [(row["event"], row["msg"]) for row in map(json.loads, handle)]
        except FileNotFoundError:
            return []

    def test_the_builders_and_the_lander_hear_of_the_proven_tools(self):
        repo = self.tools()
        self.assertEqual((self.hear(repo), self.rows(repo, "warnings.jsonl")), ("", []), "a project without tools")
        repo.moody()
        repo.setters()
        repo.door("prove", repo.root, "moody")
        self.assertEqual(self.hear(repo), "")
        self.assertEqual(self.rows(repo, "warnings.jsonl"), [
            ("tool-left-out", "the project tool setters is not told: it is not proven: its proof.json cannot be read: No such file or directory"),
            ("tool-left-out", "the project tool moody is not told: no guard stands beside it: run `project_tools place`")])
        repo.ready("setters")
        text = ("This project's own tools, proven on its past work. One that answers your question goes before any search or script of yours;"
                " REFUSED means do it by hand. From the checkout you work in: .flights/run NAME ARGS\n"
                "- moody KEY: which file sets a key\n- setters KEY: which file sets a key")
        want = {"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": text}}
        with open(os.path.join(PLUGIN_DIR, "hooks", "hooks.json"), encoding="utf-8") as handle:
            matcher, = [entry["matcher"] for entry in json.load(handle)["hooks"]["SubagentStart"] if "project_tools" in entry["hooks"][0]["command"]]
        for agent in ("flights:foreman", "flights:foreman-sonnet", "flights:lander", "flights-foreman", "flights-foreman-sonnet", "flights-lander"):
            with self.subTest(agent):
                self.assertEqual((self.hear(repo, agent, os.path.join(repo.root, "etc")), bool(re.search(matcher, agent))), (want, True))
        for agent in ("flights:reviewer", "flights:foreman-haiku", "my-flights:lander", "foreman", None):
            with self.subTest(agent):
                self.assertEqual((self.hear(repo, agent), bool(re.search(matcher, str(agent)))), ("", False))
        for raw in ("", "[]", "{", "\0"):
            with self.subTest(raw=raw):
                self.assertEqual(self.hear(repo, raw=raw), "")
        self.assertEqual([event for event, _ in self.rows(repo, "errors.jsonl")], ["payload-unreadable"] * 4)
        for name, value, why in (("MOST_TOOLS", 1, "1 tools are told already"), ("SECONDS", 0, "the hook's 0s are over")):
            with self.subTest(name), mock.patch.object(hook, name, value):
                rows, left, _ = hook.offered(repo.root)
                self.assertEqual((len(rows), left[-1]), (value, ("setters", why)))

    def test_a_broken_hook_is_logged_and_stops_nobody(self):
        repo = self.tools()
        stdin = io.BytesIO(json.dumps({"hook_event_name": "SubagentStart", "agent_type": "flights:lander", "cwd": repo.root}).encode())
        with mock.patch.dict(os.environ, repo.env), mock.patch.object(hook, "offered", side_effect=RuntimeError("boom")), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual((hook.main(stdin), out.getvalue()), (0, ""))
        self.assertEqual(self.rows(repo, "errors.jsonl"), [("hook-threw", "the project's tools are not told: RuntimeError: boom")])


if __name__ == "__main__":
    unittest.main()
