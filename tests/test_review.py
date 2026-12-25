"""The review kit (skills/review) over a small repository with recorded answers: what `plan`, `settle`, `again`,
`report` and `mark` print and write."""
import json
import os
import re
import sys
import unittest

from tests.reading import CHANGE, KITS, UNTRACKED, GoldenCase, Repository

sys.path.insert(0, str(KITS / "review"))
import inventory  # noqa: E402
from far import Far  # noqa: E402
from layout import around_claims, cited_places, places_around, shown_lines  # noqa: E402
from definitions import SPOT  # noqa: E402
from textfile import Paths  # noqa: E402
from plan import READ_USABLE  # noqa: E402
from sweep import leftovers  # noqa: E402
from settle import verdicts  # noqa: E402

UNKNOWN_BASE = ("FAILED plan: ValueError: git diff --name-status --no-renames " + "0" * 40 +
                ": fatal: bad object " + "0" * 40 + "\n")
READERS = dict(
    request_code1="""C1 · SURE · app/use.py:5
LINE `return [scale(value) for value in values]`
FAIL any call of double_all → `scale` is not defined any more.

C2 · UNSURE · app/calc.py:1
FAIL a caller of the old name → ImportError.
""",
    wiring_code1="""C1 · SURE · use.py:1
LINE `from app.calc import scale`
FAIL importing app.use → ImportError.
""",
    claims_code1="""C1 · SURE · app/calc.py:6
FAIL the docstring names `scale` → a reader looks for a name that is gone.
""",
    order_code1="NONE: nothing is read later than it is set.\n",
    state_code1="I could not decide anything here.\n",
)
SETTLED = dict(
    settle1="""REAL · LOW · K2 · app/calc.py:6
FAIL the docstring names a removed function.
BY `The sum of what`
OPEN · MEDIUM · K1 · app/calc.py:1
FAIL a caller outside app imports the old name.
BY `scale` callers
""",
    settle2="""REAL · HIGH · K3, K4 · app/use.py:1
FAIL importing app.use raises ImportError.
BY `from app.calc import scale`
""",
)
ORDERS = """VERDICT DO NOT MERGE — F1 stays
F1 fixed the guard is in
F2, F3 out the line above rules it out
F4 waived — later
F5 open undecided: a log
F6 same F1
F7 same F8
F9 out same as F2
F99 fixed
F10 same F11
nonsense before any finding
NEW HIGH app/calc.py:7
FAIL an empty list → zero
and a second line
NEW LOW app/use.py:5 a short word
"""


def finding(number, place):
    return f"F{number} · MEDIUM · {place} · status: open\nFAIL {number} goes wrong."


class ReviewTest(GoldenCase, unittest.TestCase):
    def repository(self, change=None, untracked=None):
        repo = Repository()
        self.addCleanup(repo.close)
        repo.write(change or {})
        repo.write(untracked or {})
        return repo

    def test_a_change_from_plan_to_report(self):
        repo = self.repository(CHANGE, UNTRACKED)
        intent = f"{repo.folder}/intent.md"
        repo.write({"intent.md": "Rename scale to scaled and drop the old helper.\n"}, repo.folder)
        repo.run("review/review.py", "plan", repo.root, repo.base, repo.out, intent)
        for name in ("plan.json", "intent.txt", "packs/code1.txt", "packs/tests1.txt", "packs/left1.txt", "change.txt"):
            repo.show_file(name)
        repo.answer(**READERS)
        repo.run("review/review.py", "settle", repo.out)
        repo.show_file("packs/settle1.txt")
        repo.show_file("packs/settle2.txt")
        repo.answer(**SETTLED)
        repo.run("review/review.py", "again", repo.out)
        repo.show_file("packs/open1.txt")
        repo.answer(open1="OPEN · MEDIUM · K1 · app/calc.py:1\nFAIL still no caller shown.\nBY outside callers\n")
        repo.run("review/review.py", "report", repo.out, f"{repo.out}/review.md")
        repo.show_file("review.md")
        repo.show_file("dropped.txt")
        self.assert_golden("review-change", repo.transcript())
        # A report nobody judged is written over; a judged one is kept beside the new one, under the next free number.
        path = f"{repo.out}/review.md"
        kept = []
        for expected, order in ((0, None), (0, "F1 fixed\n"), (1, "F1 waived — later\n"), (2, "F2 waived LOW, not judged\nNEW LOW app/use.py:5 a word\n"),
                                (3, None), (3, None)):
            ran = repo.run("review/review.py", "report", repo.out, path)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(sorted(name for name in os.listdir(repo.out) if name.startswith("review")),
                             sorted(["review.md", *(f"review.{n}.md" for n in range(1, expected + 1))]))
            if order:
                repo.run("review/review.py", "mark", path, stdin=order)
                with open(path, encoding="utf-8") as handle:
                    kept.append(handle.read())
        for number, judged in enumerate(kept, 1):
            with open(f"{repo.out}/review.{number}.md", encoding="utf-8") as handle:
                self.assertEqual(handle.read(), judged)
        # A finding of the lander's own is a judgment too, and the answer says where it went.
        repo.run("review/review.py", "mark", path, stdin="NEW LOW app/use.py:5 a word\n")
        ran = repo.run("review/review.py", "report", repo.out, path)
        self.assertEqual(ran.stdout.rstrip("\n").split("\n")[-1],
                         f"The judged report that stood at {path} is now {repo.out}/review.4.md.", ran.stderr)

    def test_a_change_of_tests_alone(self):
        repo = self.repository({"tests/test_calc.py": CHANGE["tests/test_calc.py"]})
        repo.run("review/review.py", "plan", repo.root, repo.base, repo.out)
        repo.show_file("plan.json")
        repo.run("review/review.py", "settle", repo.out)
        repo.run("review/review.py", "again", repo.out)
        repo.run("review/review.py", "report", repo.out, f"{repo.out}/review.md")
        repo.show_file("review.md")
        self.assert_golden("review-tests-alone", repo.transcript())

    def test_an_empty_change_and_an_unknown_base_fail(self):
        for name, change, base in (("empty", {}, None), ("unknown base", CHANGE, "0" * 40)):
            with self.subTest(name):
                repo = self.repository(change)
                ran = repo.run("review/review.py", "plan", repo.root, base or repo.base, repo.out)
                self.assertEqual((ran.returncode, ran.stdout), (1, ""), ran.stderr)
                self.assertEqual(ran.stderr.replace(repo.base, "BASE"), {
                    "empty": "FAILED plan: ValueError: nothing differs from BASE\n",
                    "unknown base": UNKNOWN_BASE}[name])

    def test_a_submodule_holding_changes_is_named_as_not_read(self):
        repo = self.repository()
        names = ("absent", "ahead", "clean", "edited", "missing", "moved", "untracked")
        for name in names:
            source = Repository({"lib.py": "def lib():\n    return 1\n"})
            self.addCleanup(source.close)
            repo.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", source.root, f"libs/{name}")
        lost = "1" * 40
        repo.git("update-index", "--cacheinfo", f"160000,{lost},libs/missing")
        repo.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "submodules")
        base = repo.git("rev-parse", "HEAD").strip()
        pinned = repo.git("-C", "libs/ahead", "rev-parse", "HEAD").strip()
        repo.git("submodule", "deinit", "-q", "-f", "libs/absent", "libs/moved")
        repo.write({"libs/edited/lib.py": "def lib():\n    return 2\n", "libs/untracked/new.py": "NEW = 1\n",
                    "libs/ahead/lib.py": "def lib():\n    return 3\n"})
        repo.git("-C", "libs/ahead", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "ahead")
        repo.git("update-index", "--cacheinfo", f"160000,{lost},libs/moved")

        def unread(*changed):
            return "".join(f". NOT READ: submodule libs/{name} holds changes of its own; review it with worktree "
                           f"{repo.root}/libs/{name}, base {sha}" for name, sha in sorted(changed))

        reached = [("ahead", pinned), ("edited", pinned), ("missing", lost), ("moved", pinned), ("untracked", pinned)]
        with self.subTest("only submodules changed"):
            ran = repo.run("review/review.py", "plan", repo.root, base, repo.out)
            self.assertEqual((ran.returncode, ran.stdout, ran.stderr),
                             (1, "", f"FAILED plan: ValueError: nothing differs from {base}{unread(*reached)}\n"))
        with self.subTest("the parent changed too"):
            repo.write({"app/use.py": "def double_all(values):\n    return values\n"})
            repo.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", source.root, "libs/fresh")
            empty_tree = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
            ran = repo.run("review/review.py", "plan", repo.root, base, repo.out)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(json.loads(ran.stdout)["say"],
                             "7 files, 1 code parts, 0 test parts, 0 rows of removed names; unread: none"
                             + unread(*reached, ("fresh", empty_tree)))
            with open(f"{repo.out}/packs/code1.txt", encoding="utf-8") as handle:
                pack = handle.read()
            self.assertEqual([line for line in pack.split("\n") if line.startswith("=== ")], ["=== .gitmodules", "=== app/use.py"], pack)

    def test_each_question_names_what_it_asks_about_and_its_files(self):
        repo = Repository({f"f{n}.py": "x = 1\n" for n in range(7)})
        self.addCleanup(repo.close)
        repo.write({f"f{n}.py": "x = 2\n" for n in range(7)})
        repo.write({"tests/test_f0.py": "def test_x():\n    assert 1\n"})
        ran = repo.run("review/review.py", "plan", repo.root, repo.base, repo.out)
        about = {ask["id"]: ask["about"] for ask in json.loads(ran.stdout)["asks"]}
        files = "f0.py, f1.py, f2.py, f3.py, f4.py +2"
        self.assertEqual((about["request-code1"], about["mutation1-tests1"]),
                         (f"what the request asks for in {files}", "what the tests would miss in tests/test_f0.py"))

    def test_a_reason_with_a_backslash_is_written_as_it_stands(self):
        repo = self.repository()
        listed = "\n\n".join(finding(number, place) for number, place in ((1, "a.py:1"), (2, "b.py:1")))
        repo.write({"review.md": f"VERDICT open\n\n{listed}\n\n# RULED OUT\n"}, repo.out)
        ran = repo.run("review/review.py", "mark", f"{repo.out}/review.md",
                       stdin="F1 fixed the \\d class\nF2 out the pattern \\1 stands\n")
        self.assertEqual((ran.returncode, ran.stdout), (0, "1 findings, 0 open: none\n"), ran.stderr)
        with open(f"{repo.out}/review.md", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "VERDICT open\n\nF1 · MEDIUM · a.py:1 · status: resolved — the \\d class\n"
                             "FAIL 1 goes wrong.\n\n# RULED OUT\n\nF2 · MEDIUM · b.py:1 · status: out — the pattern \\1 stands\n"
                             "FAIL 2 goes wrong.\n")

    def test_an_unforeseen_exception_prints_failed_and_its_traceback(self):
        repo = self.repository()
        repo.write({"claims.json": "[]"}, repo.out)
        ran = repo.run("review/review.py", "report", repo.out)
        said = ran.stderr.rstrip("\n").split("\n")
        self.assertEqual((ran.returncode, ran.stdout, said[0], said[-1]), (
            1, "", "Traceback (most recent call last):",
            "FAILED report: AttributeError: 'list' object has no attribute 'items'"), ran.stderr)

    def test_a_claim_neither_round_decided_stays_undecided(self):
        repo = self.repository()
        claims = {f"K{n}": {"by": f"r{n}", "file": "a.py", "line": n * 10, "says": f"claim {n}", "sure": True} for n in (1, 2, 3)}
        repo.write({"claims.json": json.dumps(claims), "plan.json": json.dumps({"worktree": repo.root, "base": repo.base}),
                    "change.txt": ""}, repo.out)
        repo.answer(settle1="OPEN · MEDIUM · K1, K2 · a.py:10\nFAIL unsure.\n", open1="FALSE · K1 · the guard stands\n")
        ran = repo.run("review/review.py", "report", repo.out)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("# 0 findings stand after a check against the code (×n: how many readers brought it); "
                      "1 fell and 2 stayed undecided", ran.stdout)
        with open(f"{repo.out}/dropped.txt", encoding="utf-8") as handle:
            undecided = handle.read().split("# Undecided: LOW, or seen by one reader\n\n")[1]
        self.assertEqual(undecided, "a.py:20 · MEDIUM OPEN ×1 · FAIL unsure.\na.py:30 · MEDIUM OPEN ×1 · claim 3 "
                                    "BY no second reader decided it: read the code\n")

    def test_low_findings_are_counted_and_left_unjudged(self):
        repo = self.repository()
        claims = {f"K{n}": {"by": f"r{n}", "file": "a.py", "line": n * 10, "says": f"claim {n}", "sure": True} for n in (1, 2)}
        repo.write({"claims.json": json.dumps(claims), "plan.json": json.dumps({"worktree": repo.root, "base": repo.base}),
                    "change.txt": ""}, repo.out)
        repo.answer(settle1="REAL · LOW · K1 · a.py:10\nFAIL small.\nREAL · LOW · K2 · a.py:20\nFAIL slight.\n")
        head = ("# 0 findings stand after a check against the code (×n: how many readers brought it); "
                f"0 fell and 0 stayed undecided: {repo.out}/dropped.txt\n# 2 LOW findings stand unjudged, in ")
        ran = repo.run("review/review.py", "report", repo.out)
        self.assertEqual((ran.returncode, ran.stdout), (0, f"{head}{repo.out}/low.txt\n\n"), ran.stderr)
        with open(f"{repo.out}/low.txt", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "F1 a.py:10 · LOW ×1 · FAIL small.\nF2 a.py:20 · LOW ×1 · FAIL slight.\n")
        path = f"{repo.out}/review.md"
        for _ in range(2):  # the second call writes over the first's report
            ran = repo.run("review/review.py", "report", repo.out, path)
            self.assertEqual((ran.returncode, ran.stdout), (0, f"{head}{path}\n\n"), ran.stderr)
        waived = "status: waived — LOW, not judged"
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), f"VERDICT open — 0 findings to judge\n\nF1 · LOW · a.py:10 · {waived}\nFAIL small.\n\n"
                             f"F2 · LOW · a.py:20 · {waived}\nFAIL slight.\n\n# RULED OUT\n")
        ran = repo.run("review/review.py", "mark", path, stdin="VERDICT MERGE\nF2 fixed\n")
        self.assertEqual((ran.returncode, ran.stdout), (0, "2 findings, 0 open: none\n"), ran.stderr)
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), f"VERDICT MERGE\n\nF1 · LOW · a.py:10 · {waived}\nFAIL small.\n\n"
                             "F2 · LOW · a.py:20 · status: resolved\nFAIL slight.\n\n# RULED OUT\n")

    def test_a_reader_answer_is_one_with_a_claim_or_none(self):
        for said, taken in (("C1 · SURE · a.py:1", True), ("NONE: nothing.", True), ("I found NONE.", True),
                            ("NONE of this can be decided yet", True), ("I checked NONE of the callers yet", False)):
            with self.subTest(said):
                self.assertEqual(bool(re.search(READ_USABLE, said, re.M)), taken)

    def test_an_entry_over_two_files_keeps_the_claims_of_its_own(self):
        repo = self.repository()
        claims = {f"K{n}": {"file": name, "line": 1} for n, name in ((1, "a.py"), (2, "b.py"))}
        repo.answer(settle1="REAL · LOW · K1, K2 · a.py:1\nFAIL both.\n")
        keep, _, seen = verdicts(repo.out, "settle", claims)
        self.assertEqual((keep[0]["claims"], sorted(seen)), (["K1"], ["K1"]))

    def test_lines_deleted_at_the_end_stay_with_their_place(self):
        repo = Repository({"long.py": "".join(f"v{n} = {n}\n" for n in range(200))})
        self.addCleanup(repo.close)
        repo.write({"long.py": "".join(f"v{n} = {n}\n" for n in range(198))})
        self.assertNotIn("v199 = 199", places_around(repo.root, repo.base, [("long.py", 1)], 100_000))
        self.assertIn("v199 = 199", places_around(repo.root, repo.base, [("long.py", 198)], 100_000))

    def test_a_removed_file_whose_name_starts_with_a_digit_is_reported(self):
        repo = Repository({"2fa_setup.py": "x = 1\n", "12345.py": "y = 1\n", "use.txt": "see 2fa_setup and 12345\n"})
        self.addCleanup(repo.close)
        repo.write({"2fa_setup.py": None, "12345.py": None})
        self.assertEqual(inventory.rows(repo.root, repo.base),
                         ["GONE 2fa_setup (2fa_setup.py) · deleted · 1 lines · use.txt:1"])

    def test_a_file_without_a_hunk_is_not_called_gone(self):
        repo = Repository({"blob.bin": "a\0b\n", "gone.py": "x = 1\n"})
        self.addCleanup(repo.close)
        repo.write({"blob.bin": "a\0c\n", "gone.py": None})
        self.assertEqual(around_claims(repo.root, repo.base, "blob.bin", [], 1000),
                         "the file is on disk, with no changed lines to show (a mode-only or binary change has none)")
        self.assertEqual(around_claims(repo.root, repo.base, "never.py", [], 1000), "the file is gone")

    def test_far_text_grows_and_counts_a_use_only_by_what_it_appends(self):
        long, short = "#" * 200 + "\n", "x\n"
        inside = "def aaa_name():\n" + "    x\n" * 17 + ("    " + long) * 15
        repo = Repository({"v.py": long * 8 + short * 30, "w.py": short * 7 + inside})
        self.addCleanup(repo.close)
        far = Far(repo.root)
        far.count.update(aaa_name=2, bbb_name=1)
        far.uses.update(aaa_name=["u" * 300], bbb_name=["v.py:1: y"])
        self.assertEqual(far.text(["aaa_name", "bbb_name"], "v.py", 100), "== every line that names bbb_name\nv.py:1: y")
        far.uses["aaa_name"] = ["v.py:10: a", "v.py:18: a"]
        self.assertEqual(far.text(["aaa_name"], "v.py", 700, True).split("\n")[0], "== v.py:9-27 (names aaa_name)")
        far.find(["aaa_name"])
        far.uses["aaa_name"] = ["w.py:16: a"]
        self.assertEqual(far.text(["aaa_name"], "w.py", 700, True).split("\n")[0], "== w.py:7-25 (names aaa_name)")
        self.assertEqual(far.text(["aaa_name"], "w.py", 10_000, True).split("\n")[:2],
                         ["== w.py:8-40", "     8 | def aaa_name():"])

    def test_the_names_a_text_leans_on_come_in_the_order_it_writes_them(self):
        names = [f"{word}_name" for word in ("zeta", "alpha", "mu", "beta", "omega", "kappa", "delta", "iota")]
        written = " ".join(f"`{name}`" for times, name in enumerate(names, 1) for _ in range(times))
        self.assertEqual(Far(".").names(written, ""), names[::-1])

    def test_a_language_without_a_kit_is_named_and_its_test_files_are_tests(self):
        files = {f"src/Cart{n}.groovy": f"class Cart{n}\n{{\n    int Add(int a)\n    {{\n        return a;\n    }}\n}}\n" for n in range(5)}
        repo = Repository(files)
        self.addCleanup(repo.close)
        repo.write({"src/Cart0.groovy": files["src/Cart0.groovy"].replace("return a", "return a + 1"), "src/CartTests.groovy": "class CartTests { }\n"})
        ran = repo.run("review/review.py", "plan", repo.root, repo.base, repo.out)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        with open(f"{repo.out}/packs/tests1.txt", encoding="utf-8") as handle:
            self.assertEqual(re.findall(r"src/\w+\.groovy", handle.read().split("class ")[0])[-1:], ["src/CartTests.groovy"])
        for verb in ("settle", "again", "report"):
            ran = repo.run("review/review.py", verb, repo.out)
            self.assertEqual(ran.returncode, 0, (verb, ran.stderr))
        self.assertEqual(ran.stdout.rstrip("\n").split("\n")[-1], "NO KIT Groovy: read with general patterns, definitions may be missing"
                         " here; tell the main chat to spawn flights:kit-writer.", ran.stderr)

    def test_a_long_line_a_removed_comment_and_a_non_ascii_name_are_read(self):
        repo = Repository({"q.sql": "-- old_total_rows\nselect 1;\n", "use.py": "old_total_rows = 1\n", "café.py": "A = 1\n"})
        self.addCleanup(repo.close)
        repo.write({"q.sql": "select 1;\n", "café.py": "A = 2\nB = '" + "x" * 50_000 + "'\n"})
        ran = repo.run("review/review.py", "plan", repo.root, repo.base, repo.out)
        self.assertEqual(json.loads(ran.stdout.split("\n")[0])["say"],
                         "2 files, 4 code parts, 0 test parts, 1 rows of removed names; unread: none")
        with open(f"{repo.out}/packs/code1.txt", encoding="utf-8") as handle:
            self.assertIn("\n=== café.py\n", handle.read())

    def test_a_path_with_a_blank_is_read_whole_by_every_step(self):
        places = ["Parsable Properties/Option.swift", "app/[id]/page.tsx", "src/Gr\u00f6\u00dfe.cs", "t/A+B.swift",
                  "Side Kit/My File.swift"]
        repo = self.repository()
        repo.write({path: "old\n" for path in places})
        repo.git("add", "-A")
        repo.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "paths")
        base = repo.git("rev-parse", "HEAD").strip()
        repo.write({path: "let oneNewName = 1\n" for path in places})
        self.assertEqual(repo.run("review/review.py", "plan", repo.root, base, repo.out).returncode, 0)
        repo.answer(request_code1="".join(f"C{n} \u00b7 SURE \u00b7 {path}:1\nFAIL wrong\n" for n, path in enumerate(places, 1)))
        self.assertEqual(repo.run("review/review.py", "settle", repo.out).returncode, 0)
        with open(f"{repo.out}/claims.json", encoding="utf-8") as handle:
            self.assertEqual(sorted(claim["file"] for claim in json.load(handle).values()), sorted(places))
        rows = [f"REAL \u00b7 LOW \u00b7 K{n} \u00b7 {path}:1\nFAIL wrong\n" for n, path in enumerate(sorted(places), 1)]
        repo.answer(settle1="".join(rows), settle2="".join(rows), settle3="".join(rows), settle4="".join(rows), settle5="".join(rows))
        path = f"{repo.out}/review.md"
        self.assertEqual(repo.run("review/review.py", "report", repo.out, path).returncode, 0)
        ran = repo.run("review/review.py", "mark", path, stdin="NEW MEDIUM Parsable Properties/Option.swift:558 late\n"
                                                               "F1 same F6\nF2 same F1\n")
        self.assertEqual(ran.stdout.split("\n")[1:], ["NOT TAKEN F1 stays open: F6 stands at another place, and a test that "
                                                      "hides a defect is a defect of its own; F2 stays open: F1 stands at another "
                                                      "place, and a test that hides a defect is a defect of its own", ""], ran.stderr)
        with open(path, encoding="utf-8") as handle:
            self.assertIn("F6 \u00b7 MEDIUM \u00b7 Parsable Properties/Option.swift:558 \u00b7 status: open\nlate", handle.read())
        # A quoted name only one file held: its LITERAL row is that file's, read whole.
        repo.write({"src/Gr\u00f6\u00dfe.cs": 'let a = "sizeOfName"\nlet oneNewName = 1\n',
                    "Side Kit/My File.swift": 'let oneNewName = 1\nlet b = "blankFileName"\n'})
        repo.git("add", "-A")
        repo.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "new names")
        base = repo.git("rev-parse", "HEAD").strip()
        repo.write({"Parsable Properties/Option.swift": "let other = 1\n", "src/Gr\u00f6\u00dfe.cs": "let other = 1\n",
                    "Side Kit/My File.swift": 'let oneNewName = 1\nlet b = ""\n'})
        self.assertEqual([row for row in inventory.rows(repo.root, base) if row.startswith("LITERAL ")],
                         ["LITERAL blankFileName \u00b7 1 lines here, 0 in tests \u00b7 Side Kit/My File.swift:2",
                          "LITERAL sizeOfName \u00b7 1 lines here, 0 in tests \u00b7 src/Gr\u00f6\u00dfe.cs:1"])
        row = [row for row in inventory.rows(repo.root, base) if row.startswith("LEFT oneNewName ")]
        self.assertEqual(len(row), 1, inventory.rows(repo.root, base))
        self.assertIn("Side Kit/My File.swift:1", row[0])
        repo.write({"app/[id]/page.tsx": "one\n", "My Docs/a.md": "one\n"})
        self.assertEqual(cited_places(repo.root, "see app/[id]/page.tsx:1"), [("app/[id]/page.tsx", 1)])
        self.assertEqual(Paths(["My Docs/a.md"]).search(SPOT, "My Docs/a.md.orig:1")[1], "a.md.orig")
        left = [row for row in leftovers(repo.root, base) if row.startswith("LEFT oneNewName ")]
        self.assertIn("\n== Side Kit/My File.swift\n     1 | let oneNewName = 1", left[0])
        self.assertEqual(shown_lines("=== Side Kit/My File.swift (new file)\n     1+| x\n"), {"Side Kit/My File.swift": {1}})
        self.assertEqual(cited_places(repo.root, "see My File.swift:1 and app/[id]/page.tsx:1"),
                         [("Side Kit/My File.swift", 1), ("app/[id]/page.tsx", 1)])

    def test_mark_takes_each_order_and_refuses_the_unfounded(self):
        repo = self.repository()
        places = ["a.py:10", "a.py:20", "a.py:30", "b.py:1", "b.py:2", "a.py:70", "c.py:1", "d.py:1", "a.py:25",
                  "e.py:100", "e.py:161"]
        listed = "\n\n".join(finding(number, place) for number, place in enumerate(places, 1))
        repo.write({"review.md": f"VERDICT open — 11 findings to judge\n\n{listed}\n\n# RULED OUT\n"}, repo.out)
        repo.run("review/review.py", "mark", f"{repo.out}/review.md", stdin=ORDERS)
        repo.show_file("review.md")
        self.assert_golden("review-mark", repo.transcript())
        # A finding another hangs on stands, whether the `same` came in this call or an earlier one.
        listed = "\n\n".join(finding(number, "a.py:1") for number in (1, 2, 3))
        repo.write({"twins.md": f"VERDICT open\n\n{listed}\n\n# RULED OUT\n"}, repo.out)
        for orders, said in (
                ("F2 same F1\nF1 out a fixture\n", "2 findings, 2 open: F1, F3\nNOT TAKEN F1 stays open: F2 hangs on it\n"),
                ("F3 out covered by F1\nF1 same F3\n",
                 "1 findings, 1 open: F1\nNOT TAKEN F1 stays open: F2, F3 hangs on it\n")):
            ran = repo.run("review/review.py", "mark", f"{repo.out}/twins.md", stdin=orders)
            self.assertEqual((ran.returncode, ran.stdout), (0, said), ran.stderr)


if __name__ == "__main__":
    unittest.main()
