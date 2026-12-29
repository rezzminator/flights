"""`toil report`: the tools' uses and refusals, the runs before and after the first tool, and UNUSED at ten flights."""
import json
import os
import time
import unittest

from tests.toil_project import ToilProject, stamp


class Report(ToilProject, unittest.TestCase):
    def tool(self, name, built):
        self.put(os.path.join(self.root, ".flights", "tools", name, "tool.json"),
                 json.dumps({"built": time.strftime("%Y%m%d-%H%M", time.localtime(built))}))

    def flight(self, number, write=100000):
        self.agent(f"run{number}xxxxx", [(write, 0, 1000)], start=number * 60 - 3000,
                   brief=f"Work in {self.root}/.worktrees/f{number}/")

    def use(self, tool, at, refused=None):
        return json.dumps({"time": stamp(at), "tool": tool, "args": [], "exit": 3 if refused else 0, "seconds": 2,
                           "bytes": 9, "refused": refused, "checkout": self.root}) + "\n"

    def test_report(self):
        self.assertEqual(self.toil("report", self.root)[1].splitlines(),
                         ["no project tool yet", "no run of this project since 30d", "no use was ever recorded: state/uses.jsonl is not there"])
        built = (self.now - 3100) // 60 * 60
        self.tool("callers", built)
        self.tool("limits", built)
        self.agent("beforexxxx", [(200000, 0, 1000)], start=built - self.now - 600)
        for number in range(9):
            self.flight(number)
        # `limits` was used in the flight that becomes the eleventh newest
        uses = self.use("callers", self.now, "no go on PATH") + self.use("callers", self.now) + self.use("limits", self.now - 3000)
        self.put(os.path.join(self.root, ".flights", "state", "uses.jsonl"), uses + "{half\n")
        lines = self.toil("report", self.root)[1].splitlines()
        self.assertEqual(lines, ["TOOL callers: 2 uses, 1 refused, 4s", "  refused 1: no go on PATH", "TOOL limits: 1 uses, 0 refused, 2s",
                                 "AGENT flights:foreman: before 1 runs, median $0.51, 0.0 min · after 9 runs, median $0.26, 0.0 min",
                                 "state/uses.jsonl: 1 lines unreadable, so not counted"])
        self.flight(9)
        self.assertEqual(self.toil("report", self.root)[1].splitlines()[2], "TOOL limits: 1 uses, 0 refused, 2s")
        self.flight(10)
        self.assertEqual(self.toil("report", self.root)[1].splitlines()[2], "TOOL limits: 1 uses, 0 refused, 2s UNUSED")


if __name__ == "__main__":
    unittest.main()
