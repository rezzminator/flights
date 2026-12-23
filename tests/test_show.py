"""The show kit (skills/show): a name's definition, uses and tests, a file, a range, an outline, what is not there."""
import unittest

from tests.reading import BASE, GoldenCase, Repository

LONG = "".join(f"def step_{n}():\n    return {n}\n\n\n" for n in range(80))


class ShowTest(GoldenCase, unittest.TestCase):
    def test_by_name_path_and_range(self):
        repo = Repository({**BASE, "app/long.py": LONG, "tests/test_use.py": "def test_double():\n    scale(1)\n"})
        self.addCleanup(repo.close)
        for asks in (["scale"], ["app/use.py"], ["app/calc.py:5-7"], ["app/long.py"],
                     ["noSuchName", "app/gone.py", "two words"], [f"{repo.root}/app/old.py"],
                     ["app/use.py", "app/calc.py", "--max", "150"]):
            repo.run("show/show.py", repo.root, *asks)
        repo.run("show/show.py", repo.root)
        self.assert_golden("show", repo.transcript())

    def test_an_outline_and_uses_past_the_cap_are_named_not_printed(self):
        repo = Repository({**BASE, "app/long.py": LONG})
        self.addCleanup(repo.close)
        ran = repo.run("show/show.py", repo.root, "app/long.py", "step_1", "--max", "20")
        self.assertEqual((ran.returncode, ran.stdout.split("\n")[-2]),
                         (0, "NOT SHOWN, over --max: app/long.py (outline) step_1 · app/long.py:5-6"), ran.stderr)

    def test_uses_past_what_one_answer_lists_are_counted_or_named(self):
        repo = Repository({**BASE, "app/many.py": "".join(f"total({n})\n" for n in range(40))})
        self.addCleanup(repo.close)
        ran = repo.run("show/show.py", repo.root, "total")
        said = ran.stdout.rstrip("\n").split("\n")
        start = said.index("-- total: 40 uses")
        self.assertEqual((said[start + 1], said[start + 30], said[start + 31]),
                         ("app/many.py:1: total(0)", "app/many.py:30: total(29)", "… 10 more"), ran.stderr)
        ran = repo.run("show/show.py", repo.root, "total", "--max", "200")
        self.assertEqual(ran.stdout.rstrip("\n").split("\n")[-1], "NOT SHOWN, over --max: total (uses) total (in tests)",
                         ran.stderr)

    def test_what_is_no_definition_and_what_is_not_there(self):
        files = {
            "app/empty.py": "",
            "app/sql.py": 'def query():\n    """\nselect 1\n"""\n    return 1\n',
            "app/call.py": "def use(x):\n    return x\n\n\nuse(\n    factor=2,\n)\n",
            "app/wide.py": "def spread(\n    a,\n    b,\n) -> int:\n    return a + b\n\n\nOTHER = 1\n",
            "app/wide.ts": "export function spreadTs(\n  a: number,\n): number {\n  return a;\n}\n",
            "app/wide.go": "func spreadGo(\n\ta int,\n) (int, error) {\n\treturn a, nil\n}\n",
            "app/block.go": "var (\n\tgrouped = 1\n)\n",
            "app/doc.py": 'def held():\n    """A ( left open."""\n    half = 8 // (2)\n    kept = half\n',
            **{f"app/m{n:02}.py": "def many_def():\n    pass\n" for n in range(14)},
        }
        repo = Repository({**BASE, **files})
        self.addCleanup(repo.close)

        def said(*asks):
            ran = repo.run("show/show.py", repo.root, *asks)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            return ran.stdout.rstrip("\n").split("\n")

        for ask, first in (("factor", "-- factor: 1 uses"), ("grouped", "== grouped · app/block.go:2-2"), ("kept", "== kept · app/doc.py:4-4"),
                           ("held", "== held · app/doc.py:1-4"), ("spread", "== spread · app/wide.py:1-5"), ("spreadTs", "== spreadTs · app/wide.ts:1-5"),
                           ("spreadGo", "== spreadGo · app/wide.go:1-5"),
                           ("app/calc.py:0-3", "== app/calc.py:0-3: the file has 7 lines"),
                           ("app/calc.py:9-12", "== app/calc.py:9-12: the file has 7 lines"),
                           ("app/calc.py:5-2", "== app/calc.py:5-2: the file has 7 lines"),
                           ("app/empty.py", "== app/empty.py: the file has 0 lines"),
                           ("app/empty.py:1-1", "== app/empty.py:1-1: the file has 0 lines"),
                           ("app/calc.py:7-9", "== app/calc.py:7-7"),
                           ("query", "== query · app/sql.py:1-5"),
                           ("missing.py", "== missing.py: no such file"), ("notes.md", "== notes.md: no such file"),
                           ("calc.", "== calc.: no such file"), (".envrc", "== .envrc: no such file"), ("calc.scale", "== calc.scale: looked up as scale")):
            with self.subTest(ask):
                self.assertEqual(said(ask)[0], first)
        self.assertEqual(said("calc.nothingHere"), ["== calc.nothingHere: looked up as nothingHere, defined nowhere",
                                                   "== nothingHere: nowhere in the tree"])
        self.assertIn("-- many_def: 2 more definitions, ask PATH:A-B for one: app/m12.py:1 app/m13.py:1", said("many_def"))
        for args in (["scale", "--max"], ["scale", "--seen"], ["--seen", "--max", "5", "scale"], ["scale", "--max", "x"]):
            with self.subTest(args):
                ran = repo.run("show/show.py", repo.root, *args)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr.split(" ")[0]), (1, "", "show.py"), ran.stderr)


if __name__ == "__main__":
    unittest.main()
