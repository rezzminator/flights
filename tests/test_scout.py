"""The scout kit (skills/scout) over a small repository with recorded answers: the packs and asks of each step, the
lines printed, what the builder has already been shown, and the pages."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from tests import PLUGIN_DIR
from tests.reading import BASE, CHANGE, GoldenCase, Repository

if PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)
from language_kit import find  # noqa: E402

sys.path.insert(0, os.path.join(PLUGIN_DIR, "skills", "review"))
import gitread  # noqa: E402

BRIEF = "Rename `scale` to `scaled` in app/calc.py and keep double_all() working.\n"


class ScoutTest(GoldenCase, unittest.TestCase):
    def repository(self, files=BASE):
        repo = Repository(files)
        self.addCleanup(repo.close)
        repo.write({"brief.md": BRIEF}, repo.folder)
        return repo

    def test_a_path_with_a_blank_is_named_opened_and_kept(self):
        repo = Repository({"Parsable Properties/Option.swift": "struct Option {\n}\n", "Side Kit/My File.swift": "struct Mine {\n}\n"})
        self.addCleanup(repo.close)
        repo.write({"brief.md": "Change Parsable Properties/Option.swift and `My File.swift`.\n"}, repo.folder)
        repo.run("scout/scout.py", "seek", repo.root, repo.out, f"{repo.folder}/brief.md")
        with open(f"{repo.out}/plan.json", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["named"], ["Parsable Properties/Option.swift", "Side Kit/My File.swift"])
        repo.answer(pick1="OPEN Side Kit/My File.swift \u00b7 it\n")
        repo.run("scout/scout.py", "read", repo.out)
        repo.answer(**{"read1_1": "KEEP Parsable Properties/Option.swift:1-2 \u00b7 EDIT \u00b7 the type\n"})
        repo.run("scout/scout.py", "more", repo.out)
        repo.run("scout/scout.py", "check", repo.out)
        with open(f"{repo.out}/places.json", encoding="utf-8") as handle:
            self.assertEqual([one[:3] for one in json.load(handle)[0]], [["Parsable Properties/Option.swift", 1, 2]])

    def test_a_folder_that_is_no_repository_is_walked_and_searched_without_its_skipped_folders(self):
        # The second kind of folder git answers so for: under a `.git` that is no repository.
        for stray in (False, True):
            with self.subTest(stray=stray):
                repo = self.repository()
                shutil.rmtree(os.path.join(repo.root, ".git"))
                repo.write({"node_modules/dep/calc.py": "def scale(x):\n    return x\n", "__pycache__/calc.py": "scale\n"})
                if stray:
                    os.makedirs(os.path.join(repo.folder, ".git"))
                seek = repo.run("scout/scout.py", "seek", repo.root, repo.out, f"{repo.folder}/brief.md")
                self.assertEqual((seek.returncode, seek.stderr), (0, ""))
                self.assertEqual(json.loads(seek.stdout)["say"], "6 files, 1 named")
                with open(f"{repo.out}/plan.json", encoding="utf-8") as handle:
                    plan = json.load(handle)
                self.assertEqual((plan["named"], plan["defs"]["scale"]), (["app/calc.py"], [["app/calc.py", 1]]))
                shown = repo.run("show/show.py", repo.root, "scale")
                self.assertEqual((shown.returncode, shown.stderr), (0, ""))
                self.assertIn("app/use.py:5: return [scale(value) for value in values]", shown.stdout)
                self.assertNotIn("node_modules", shown.stdout)

    def test_a_walk_past_its_cap_is_refused(self):
        repo = self.repository()
        with mock.patch.object(find, "MOST_WALKED", 6):
            self.assertEqual(sorted(find.walk(repo.root)), sorted(BASE))
        with mock.patch.object(find, "MOST_WALKED", 5), self.assertRaises(ValueError) as refused:
            find.walk(repo.root)
        self.assertEqual(str(refused.exception),
                         f"{repo.root} is no git repository and holds more than 5 files: give a project folder")

    def test_a_folder_removed_while_the_walk_runs_is_left_out_and_a_missing_root_is_refused(self):
        repo = self.repository()
        shutil.rmtree(os.path.join(repo.root, ".git"))
        repo.write({"gone/late.py": "x\n"})
        scandir = os.scandir

        def vanishing(path):
            if os.path.basename(path) == "gone":
                raise FileNotFoundError(2, "No such file or directory", path)
            return scandir(path)

        with mock.patch.object(os, "scandir", vanishing):
            self.assertEqual(sorted(find.walk(repo.root)), sorted(BASE))
        with self.assertRaises(ValueError) as refused:
            find.walk(os.path.join(repo.root, "nope"))
        self.assertIn("cannot be read", str(refused.exception))

    def test_the_listing_of_a_checkout_waits_for_a_slow_git(self):
        repo = self.repository()
        run, bounds = subprocess.run, []

        def recording(*args, **options):
            bounds.append(options["timeout"])
            return run(*args, **options)

        with mock.patch.object(find.subprocess, "run", recording):
            self.assertEqual(sorted(find.present(repo.root)), sorted(BASE))
        self.assertEqual(bounds, [None])

    def test_a_grep_outside_a_repository_needs_no_english_git(self):
        repo = self.repository()
        git = gitread.git

        def translated(worktree, *args, **options):
            if "--no-index" not in args:
                raise ValueError("git grep: fatal: Kein Git-Repository")
            return git(worktree, *args, **options)

        with mock.patch.object(gitread, "git", translated):
            with self.assertRaises(ValueError):  # a repository: the failure is git's own, never searched around
                gitread.grep(repo.root, "-l", "-w", "scale")
            shutil.rmtree(os.path.join(repo.root, ".git"))
            self.assertIn("app/calc.py", gitread.grep(repo.root, "-l", "-w", "scale"))

    def test_git_below_a_mount_point_still_says_there_is_no_repository(self):
        said = (b"fatal: not a git repository (or any parent up to mount point /)\n"
                b"Stopping at filesystem boundary (GIT_DISCOVERY_ACROSS_FILESYSTEM not set).\n")
        done = find.subprocess.CompletedProcess([], 128, b"", said)
        with mock.patch.object(find.subprocess, "run", return_value=done), self.assertRaises(find.NoRepository) as refused:
            find.git("/nowhere", "rev-parse")
        self.assertEqual(str(refused.exception), "git rev-parse failed (exit 128): "
                         "Stopping at filesystem boundary (GIT_DISCOVERY_ACROSS_FILESYSTEM not set).")

    def test_from_the_brief_to_the_lines(self):
        repo = self.repository()
        repo.run("scout/scout.py", "seek", repo.root, repo.out, f"{repo.folder}/brief.md")
        repo.show_file("packs/pick.txt")
        repo.answer(pick1="OPEN app/calc.py · holds it\nOPEN `app/use.py` · calls it\n", pick2="no idea\n")
        repo.run("scout/scout.py", "read", repo.out)
        repo.show_file("packs/read1.txt")
        repo.answer(read1_1="KEEP app/calc.py:1-2 · EDIT · rename it\nKEEP app/use.py:4-5 · NEED · the caller\n"
                            "OPEN legacy_helper · the other helper\nOPEN app/main.py · prints it\n",
                    read1_2="KEEP app/use.py:4-5 · NEED · calls it\nKEEP app/calc.py:5-7 · NEED · beside it\n"
                            "KEEP nowhere.py:1 · EDIT · not a file\n")
        repo.run("scout/scout.py", "more", repo.out)
        repo.show_file("packs/more1.txt")
        repo.answer(more1_1="KEEP app/main.py:1-3 · NEED · the other caller\n")
        repo.run("scout/scout.py", "check", repo.out)
        repo.show_file("packs/check.txt")
        repo.answer(check1="OUT P2, P3\nOPEN tests/test_calc.py:4-5 · drives total\nOPEN total · its body\n",
                    check2="OUT P3\n")
        repo.run("scout/scout.py", "lines", repo.out, f"{repo.out}/seen.json")
        repo.show_file("seen.json")
        # What he was shown is named and not printed again, until the file changes under it.
        repo.run("show/show.py", repo.root, "app/calc.py", "--seen", f"{repo.out}/seen.json")
        repo.write({"app/calc.py": CHANGE["app/calc.py"]})
        repo.run("show/show.py", repo.root, "app/calc.py", "--seen", f"{repo.out}/seen.json")
        self.assert_golden("scout-lines", repo.transcript())

    def test_a_range_past_the_end_of_its_file_is_left_out(self):
        repo = self.repository()
        repo.run("scout/scout.py", "seek", repo.root, repo.out, f"{repo.folder}/brief.md")
        repo.answer(read1_1="KEEP app/calc.py:900-910 · EDIT · gone\nKEEP app/use.py:4-5 · EDIT · kept\n")
        for verb in ("read", "more", "check"):
            ran = repo.run("scout/scout.py", verb, repo.out)
            self.assertEqual(ran.returncode, 0, ran.stderr)
        repo.answer(check1="OPEN app/calc.py:900 · past it\n")
        ran = repo.run("scout/scout.py", "lines", repo.out)
        self.assertEqual((ran.returncode, ran.stdout.split("\n")[:3]),
                         (0, ["# The lines of the repository this request needs, as they stand on disk; 1 files", "",
                              "=== app/use.py (5 lines)"]), ran.stderr)

    def test_an_entry_longer_than_a_page_is_cut_over_pages(self):
        body = "".join(f"value_{n} = '{'x' * 380}'\n" for n in range(200))
        repo = self.repository({"app/wide.py": body})
        repo.write({"plan.json": json.dumps({"root": repo.root, "brief": BRIEF}),
                    "places.json": json.dumps([[["app/wide.py", 1, 200, ["EDIT all"]]], []])}, repo.out)
        ran = repo.run("scout/scout.py", "lines", repo.out)
        pages = ran.stdout.rstrip("\n").split("\f")
        self.assertEqual([len(page) <= 46_000 for page in pages], [True, True], [len(page) for page in pages])
        held = [int(n) for n in re.findall(r"(?m)^ *\d+ \| value_(\d+) = ", "".join(pages))]
        self.assertEqual(held, list(range(200)))

    def test_what_show_printed_stays_on_record(self):
        repo = self.repository()
        record = f"{repo.out}/seen.json"
        repo.run("show/show.py", repo.root, "app/use.py", "--seen", record)
        repo.write({"plan.json": json.dumps({"root": repo.root, "brief": BRIEF}),
                    "places.json": json.dumps([[["app/calc.py", 1, 2, ["EDIT all"]]], []])}, repo.out)
        repo.run("scout/scout.py", "lines", repo.out, record)
        with open(record, encoding="utf-8") as handle:
            self.assertEqual([row[:3] for row in json.load(handle)], [["app/use.py", 1, 5], ["app/calc.py", 1, 2]])

    def test_a_large_file_asked_for_is_named(self):
        repo = self.repository({"app/big.py": "x = 1\n" * 40_000})
        repo.write({"plan.json": json.dumps({"root": repo.root, "brief": BRIEF, "defs": {}, "opened": {}}),
                    "places.json": "[[], []]"}, repo.out)
        repo.answer(read1_1="OPEN app/big.py\n")
        repo.run("scout/scout.py", "more", repo.out)
        self.assertEqual(self.pages(repo)[-1].split("\n")[-1], "NOT READ, no room: app/big.py")

    def test_no_answer_keeps_no_line(self):
        repo = self.repository()
        repo.run("scout/scout.py", "seek", repo.root, repo.out, f"{repo.folder}/brief.md")
        for verb in ("read", "more", "check"):
            repo.run("scout/scout.py", verb, repo.out)
        repo.run("scout/scout.py", "lines", repo.out)
        self.assert_golden("scout-silent", repo.transcript())

    def pages(self, repo):
        ran = repo.run("scout/scout.py", "lines", repo.out)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return ran.stdout.rstrip("\n").split("\f")

    def test_a_pack_past_the_cap_is_not_opened_and_is_named(self):
        repo = self.repository({"app/long.py": "x\n" * 90_000, "app/huge.py": "#" * 700_000 + "\n"})
        repo.write({"plan.json": json.dumps({"root": repo.root, "brief": BRIEF, "named": ["app/long.py", "app/huge.py"],
                                             "defs": {}, "opened": {}}), "places.json": "[[], []]"}, repo.out)
        ran = repo.run("scout/scout.py", "read", repo.out)
        self.assertEqual(json.loads(ran.stdout)["say"], "1 files opened, 216k characters", ran.stderr)
        self.assertEqual(self.pages(repo)[-1].split("\n")[-1], "NOT READ, no room: app/huge.py, app/long.py:73639-90000")
        # A reader who asks for the file gets the lines there was no room for.
        repo.answer(read1_1="OPEN app/long.py · the rest\n")
        ran = repo.run("scout/scout.py", "more", repo.out)
        self.assertEqual(json.loads(ran.stdout)["say"], "1 more files, 0 definitions", ran.stderr)
        self.assertEqual(self.pages(repo)[-1].split("\n")[-1], "NOT READ, no room: app/huge.py")
        with open(f"{repo.out}/plan.json", encoding="utf-8") as handle:
            opened = sorted(json.load(handle)["opened"]["app/long.py"])
        self.assertEqual((opened[0][0], opened[-1][1], [a for (_, b), (a, _) in zip(opened, opened[1:]) if a > b + 1]),
                         (1, 90_000, []))

    def test_the_thirteenth_file_asked_for_is_named(self):
        repo = self.repository({f"app/f{n:02}.py": "x = 1\n" for n in range(13)})
        repo.write({"plan.json": json.dumps({"root": repo.root, "brief": BRIEF, "defs": {}, "opened": {}}),
                    "places.json": "[[], []]"}, repo.out)
        repo.answer(read1_1="".join(f"OPEN app/f{n:02}.py\n" for n in range(13)))
        ran = repo.run("scout/scout.py", "more", repo.out)
        self.assertEqual(json.loads(ran.stdout)["say"], "12 more files, 0 definitions", ran.stderr)
        self.assertEqual(self.pages(repo)[-1].split("\n")[-1], "NOT READ, no room: app/f12.py")

    def test_ranges_past_the_fortieth_are_counted_with_their_files(self):
        repo = self.repository({f"app/f{n:02}.py": ("y" * 400 + "\n") * 60 for n in range(50)})
        repo.write({"plan.json": json.dumps({"root": repo.root, "brief": BRIEF, "opened": {}})}, repo.out)
        repo.answer(read1_1="".join(f"KEEP app/f{n:02}.py:1-60 · EDIT · all\n" for n in range(50)))
        repo.run("scout/scout.py", "check", repo.out)
        more = "… 5 more ranges not listed, in: " + ", ".join(f"app/f{n}.py" for n in range(45, 50))
        with open(f"{repo.out}/packs/check.txt", encoding="utf-8") as handle:
            self.assertEqual(handle.read().rstrip("\n").split("\n")[-1], more)
        left = [[f"app/f{n:02}.py", 1, 2, "NEED", "x"] for n in range(42)]
        repo.write({"places.json": json.dumps([[], left])}, repo.out)
        self.assertEqual(self.pages(repo)[-1].rstrip("\n").split("\n")[-1],
                         "… 2 more ranges not listed, in: app/f40.py, app/f41.py")

    def test_the_row_nothing_is_an_answer_that_keeps_no_line(self):
        repo = self.repository()
        repo.run("scout/scout.py", "seek", repo.root, repo.out, f"{repo.folder}/brief.md")
        usable = json.loads(repo.run("scout/scout.py", "read", repo.out).stdout)["usable"]
        for said, taken in (("NOTHING", True), ("NOTHING.\n", True), ("KEEP a.py:1 · EDIT", True), ("OPEN a.py", True),
                            ("NOTHING here fits", False), ("no idea", False)):
            self.assertEqual(bool(re.search(usable, said, re.M)), taken, said)
        with open(f"{repo.out}/keep.txt", encoding="utf-8") as handle:
            self.assertIn("when no file has anything for him, answer the one row NOTHING.", handle.read())

    def test_an_unforeseen_exception_prints_failed_and_its_traceback(self):
        repo = self.repository()
        repo.write({"plan.json": "[]"}, repo.out)
        ran = repo.run("scout/scout.py", "read", repo.out)
        said = ran.stderr.rstrip("\n").split("\n")
        self.assertEqual((ran.returncode, ran.stdout, said[0], said[-1]), (
            1, "", "Traceback (most recent call last):",
            "FAILED read: TypeError: list indices must be integers or slices, not str"), ran.stderr)

    def test_a_name_a_checker_asks_for_is_looked_up_near_what_is_kept(self):
        def body(name):
            return f"def {name}():\n    return 1\n"

        repo = self.repository({
            "app/kept.py": body("kept_one"), "app/beside.py": body("near_name"), "far/a.py": body("near_name"),
            "far/b.py": body("near_name"), "lib/a.py": body("twice_name"), "lib/b.py": body("twice_name"),
            **{f"pkg{n}/x.py": body("shared_name") for n in range(3)}})
        repo.write({"plan.json": json.dumps({"root": repo.root, "brief": BRIEF}),
                    "places.json": json.dumps([[["app/kept.py", 1, 2, ["EDIT all"]]], []])}, repo.out)
        repo.answer(check1="OPEN near_name · the fixtures P1 uses\nOPEN twice_name · beside P1 and P9\n"
                           "OPEN shared_name · defines what P1 uses\nOPEN nowhere_name · gone\n")
        said = "\n".join(self.pages(repo))
        self.assertEqual(sorted(re.findall(r"(?m)^=== (\S+)", said)),
                         ["app/beside.py", "app/kept.py", "lib/a.py", "lib/b.py"])
        self.assertIn("\nNEED 1-2 the fixtures app/kept.py:1-2 uses\n", said)
        self.assertIn("\nNEED 1-2 beside app/kept.py:1-2 and P9\n", said)
        self.assertEqual(said.split("# Named too, not shown\n")[1].rstrip("\n").split("\n"),
                         ["pkg0/x.py:1-2 defines what app/kept.py:1-2 uses",
                          "pkg1/x.py:1-2 defines what app/kept.py:1-2 uses"])

    def test_long_output_goes_over_pages(self):
        body = "".join(f"    value_{n} = '{'x' * 180}'\n" for n in range(150))
        files = {f"app/{name}.py": f"def {name}():\n{body}" for name in ("first", "second")}
        repo = self.repository(files)
        ranges = [[f"app/{name}.py", 1, 151, ["EDIT 1-151 all of it"]] for name in ("first", "second")]
        repo.write({"plan.json": json.dumps({"root": repo.root, "brief": BRIEF}),
                    "places.json": json.dumps([ranges, [["app/first.py", 3, 4, "NEED", "left over"]]])}, repo.out)
        ran = repo.run("scout/scout.py", "lines", repo.out)
        pages = ran.stdout.rstrip("\n").split("\f")
        self.assertEqual([page.split("\n")[:3] for page in pages], [
            ["# The lines of the repository this request needs, as they stand on disk; 2 files", "",
             "=== app/first.py (151 lines)"],
            ["", "=== app/second.py (151 lines)", "EDIT 1-151 all of it"]])
        self.assertEqual(pages[1].split("\n")[-3:], ["", "# Named too, not shown", "app/first.py:3-4 left over"])


if __name__ == "__main__":
    unittest.main()
