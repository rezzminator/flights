"""`toil rows`, `price`, `chores` and `brief` on one surveyed study."""
import json
import os
import shutil
import unittest

from tests.toil_project import ToilProject
from toil import brief, rebuild

# $0.260, $0.045, $0.046 at Sonnet 5.6's rates: $0.351
THREE = [(100000, 0, 1000, [("grep -rn resolveSeat .", "main.go:88")]), (10000, 100000, 1000), (10000, 110000, 1000)]


class Study(ToilProject, unittest.TestCase):
    def setUp(self):
        super().setUp()
        for at in range(5):
            self.agent(f"run{at}xxxxx", THREE, start=at)
        self.assertEqual(self.toil("survey", self.root, "--into", self.study)[0], 0)
        self.quote = "grep -rn resolveSeat ."

    def good(self, run="run0xxxx", judgment="none"):
        self.rows(run, self.row(0, 0, self.quote, "all"), self.row(1, 2, "step 2 of run", judgment))

    def test_rows(self):
        for lines, want in (
                (None, "FAILED rows: rows of run0xxxx cannot be read: No such file or directory\n"),
                ([], "BAD no row holds requests 0, 1, 2\n"),
                (["{half"], "BAD row 1 not readable: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)\nBAD no row holds requests 0, 1, 2\n"),
                ([self.row(0, 2, self.quote, "maybe")], "BAD row 1 not readable: judgment is none, some or all\nBAD no row holds requests 0, 1, 2\n"),
                ([self.row(0, 3, self.quote)], "BAD row 1 requests #0-#3 do not exist: the run has #0 to #2\nBAD no row holds requests 0, 1, 2\n"),
                ([self.row(0, 2, self.quote), self.row(2, 2, "step 2 of run")], "BAD row 2 request 2 is already in row 1\n"),
                ([self.row(0, 0, self.quote), self.row(1, 2, self.quote)], f"BAD row 2 quote not found in #1-#2: {self.quote}\n"),
                ([self.row(0, 2, "grep -r")], "BAD row 1 quote not found in #0-#2: grep -r\n"),
                ([self.row(0, 2, "grep -rn")], "OK 1\n")):
            with self.subTest(want=want):
                if lines is not None:
                    self.rows("run0xxxx", *lines)
                self.assertEqual(self.toil("rows", self.study, "run0xxxx"), (0 if want.startswith("OK") else 1, want))
        self.assertEqual(self.toil("rows", self.study, "run4xxxx"), (1, "FAILED rows: run4xxxx is held for cases: no reader reads it\n"))
        path = os.path.join(self.study, "digests", "run0xxxx.txt")
        self.put(path, self.read(path).split("#2 ")[0])
        self.assertEqual(self.toil("rows", self.study, "run0xxxx"), (1, "FAILED rows: digest of run0xxxx is cut short: 2 of 3 requests are there\n"))

    def test_price(self):
        self.good()
        self.rows("run1xxxx", self.row(0, 2, "no such words anywhere"))
        self.rows("run4xxxx", self.row(0, 2, self.quote))
        document = json.loads(self.read(self.study, "runs.json"))
        next(run for run in document["runs"] if run["run"] == "run2xxxx")["requests"][1][6] = "claude-unheard-9"
        self.put(os.path.join(self.study, "runs.json"), json.dumps(document))
        self.good("run2xxxx", "some")
        totals = [
            "4 rows, $0.66+unpriced, 7 min",
            "judgment none: 1 rows, $0.09 (14%), 3 min (50%)",
            "judgment some: 1 rows, $0.05 (7%), 3 min (50%)",
            "judgment all: 2 rows, $0.52 (79%), 0 min (0%)",
            "agent flights:foreman: 4 rows, $0.66 (100%), 7 min (100%)",
            "gaps: 5",
            "NO ROWS run1xxxx (flights:foreman): `rows` rejects its file, 1 BAD lines, the first: BAD row 1 quote not found in #0-#2: no such words anywhere",
            "UNPRICED run2xxxx:1: 1 requests of a model without a price",
            "NO ROWS run3xxxx (flights:foreman)",
            "BAD run4xxxx: it is held for cases, so its rows are not priced",
        ]
        lines = ["run0xxxx:1 $0.09 200s none | find callers | who calls f? | ",
                 "run2xxxx:1 $0.05+unpriced 200s some | find callers | who calls f? | "]
        code, out = self.toil("price", self.study, "--totals")
        shown = out.splitlines()
        totals[5] = f"gaps: {len(shown) - 7}"
        self.assertEqual((code, shown), (0, totals + ["page 1 of 1"]))
        self.assertEqual(self.toil("price", self.study)[1].splitlines(), totals + lines + ["page 1 of 1"])
        self.assertEqual(self.toil("price", self.study, "--page", "2"), (2, "there is no page 2: 1 pages\n"))
        self.assertEqual([row["id"] for row in json.loads(self.read(self.study, "priced.json"))["rows"]],
                         ["run0xxxx:0", "run0xxxx:1", "run2xxxx:0", "run2xxxx:1"])

    def test_pages_stay_under_30_kb(self):
        from toil import pricing
        cut = pricing.pages(["x" * 999] * 60)
        self.assertEqual([len(page) for page in cut], [29, 29, 2])

    def judge(self, **more):
        case = {"held": False, "from": "run0xxxx #0", "args": ["resolveSeat"], "exit": 0, "says": ["main.go:88 in runSeat"]}
        held = {"held": False, "from": "run4xxxx #0", "args": ["secretSymbol"], "exit": 0, "says": ["hidden.go:7 in keepOut"]}
        chore = {"id": "callers", "asks": "who calls a function", "use": "callers NAME", "rows": ["run0xxxx:1"], "door": None,
                 "rests_on": ["Go syntax"], "by_hand": "grep -rn NAME", "cases": [case, held]}
        chore.update(more.pop("chore", {}))
        document = {"chores": [chore], "causes": [], "loose": [], **more}
        self.put(os.path.join(self.study, "chores.json"), json.dumps(document))

    def test_chores(self):
        self.good()
        self.toil("price", self.study)
        self.judge()
        code, out = self.toil("chores", self.study)
        self.assertEqual((code, out.splitlines()), (0, [
            "rebuilt bill $0.35 against the real $0.35: +0.0% off, 1 runs",
            "callers: saves $0.08 (21.9%), 2 min (70.0%), 1 rows",
            "all chores: saves $0.08 (21.9%), 2 min (70.0%), 1 rows",
            "NO ROWS run1xxxx: left out of the bills",
            "NO ROWS run2xxxx: left out of the bills",
            "NO ROWS run3xxxx: left out of the bills"]))

    def test_chores_faults(self):
        self.good()
        self.toil("price", self.study)
        case = {"held": False, "from": "run0xxxx #0"}
        for more, want in (
                ({"chore": {"id": "../up"}}, "BAD chore 1: no id of small letters, digits and dashes, 2 to 32 long"),
                ({"chore": {"rows": []}}, "BAD row run0xxxx:1 (none) is in no chore and not in loose"),
                ({"chore": {"rows": ["run0xxxx:1", "run0xxxx:2"]}}, "BAD chore callers: row run0xxxx:2 does not exist"),
                ({"loose": [{"row": "run0xxxx:1", "why": "judgment"}]}, "BAD loose: row run0xxxx:1 is already in chore callers"),
                ({"chore": {"rows": []}, "loose": [{"row": "run0xxxx:1", "why": " "}]}, "BAD loose 1: no reason"),
                ({"causes": [{"what": "x", "rows": ["run0xxxx:0"], "owner": "y"}]}, "BAD cause 1: row run0xxxx:0 is in no chore and not in loose"),
                ({"chore": {"cases": [{**case, "from": "nobody12 #0"}]}}, "BAD chore callers case 1: its run does not exist (nobody12 #0)"),
                ({"chore": {"cases": [{**case, "from": "run0xxxx #3"}]}}, "BAD chore callers case 1: run run0xxxx has no request #3"),
                ({"chore": {"cases": [{"from": "run0xxxx #0"}]}}, "BAD chore callers case 1: \"held\" is not true or false")):
            with self.subTest(want=want):
                self.judge(**more)
                code, out = self.toil("chores", self.study)
                self.assertEqual((code, out.splitlines()[0]), (1, want))

    def test_what_only_a_held_case_forbids_is_secret_too(self):
        self.assertEqual(brief.secrets([{"never": ["keepOut"]}], [{"never": ["shown"]}]), {"keepOut"})

    def test_a_study_without_a_list_of_runs_is_not_read_as_empty(self):
        self.put(os.path.join(self.study, "runs.json"), "{}")
        code, out = self.toil("price", self.study)
        self.assertEqual((code, out.rstrip("\n").split("runs.json")[-1]), (1, " holds no list of runs"), out)

    def test_brief_keeps_held_cases_out(self):
        self.good()
        self.rows("run1xxxx", self.row(0, 0, self.quote, "all"),
                  self.row(1, 2, "step 2 of run", question="who calls secretSymbol?"))
        self.toil("price", self.study)
        self.judge(chore={"rows": ["run0xxxx:1", "run1xxxx:1"]})
        code, out = self.toil("brief", self.study, "callers", self.root)
        self.assertEqual(code, 0, out)
        for hidden in ("secretSymbol", "hidden.go:7", "keepOut", "run4xxxx", "held/", self.study, self.home):
            self.assertNotIn(hidden, out)
        for shown in ("# Build the project tool `callers`\n", "The folder: `~/app/.flights/tools/callers/`.\n",
                      "- $0.09, 200s: who calls f?\n  by hand: grep f(\n(1 rows left out of this list.)\n", '"main.go:88 in runSeat"',
                      "project_tools prove ~/app callers`\n"):
            self.assertIn(shown, out)
        self.assertEqual([case["args"] for case in json.loads(self.read(self.study, "held", "callers.json"))], [["secretSymbol"]])
        self.judge(chore={"by_hand": "read hidden.go:7 in keepOut"})
        self.assertEqual(self.toil("brief", self.study, "callers", self.root),
                         (1, "BAD row run1xxxx:1 (none) is in no chore and not in loose\n1 faults: no brief\n"))
        self.judge(chore={"rows": ["run0xxxx:1", "run1xxxx:1"], "by_hand": "read hidden.go:7 in keepOut"})
        self.assertEqual(self.toil("brief", self.study, "callers", self.root),
                         (1, "FAILED brief: chore callers: its by_hand holds text of a held case, so the builder would see it\n"))

    def test_rebuild(self):
        def request(write, read, out=1000, seconds=10):
            return [0, out, read, write, 0, 0, "claude-sonnet-5-6", seconds, 0]

        plain = [request(100000, 0), request(10000, 100000)]
        for requests, spans, want in (
                (plain, [], (0.305, 20)),
                (plain, [(0, 0)], (0.305, 20)),  # the start context is never taken
                (plain, [(1, 1)], (0.27425, 20)),
                ([request(100000, 0, seconds=0), request(10000, 100000, seconds=90)], [(1, 1)], (0.27425, 60)),
                ([request(100000, 0), request(110000, 0)], [], (0.545, 20)),  # an expired cache is written again
                ([request(100000, 0), request(30000, 0)], [], (0.345, 20))):  # a compaction starts the context over
            with self.subTest(requests=requests, spans=spans):
                cost, seconds = rebuild.bill(requests, spans)
                self.assertEqual((round(cost, 6), seconds), want)


if __name__ == "__main__":
    unittest.main()
