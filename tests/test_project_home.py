"""The one folder flights keeps its things in: where it stands for each kind of checkout, and what making it leaves behind."""
import os
import subprocess
import sys
import unittest

import project_home
from project_tools import guard
from tests import PLUGIN_DIR
from tests.reading import Repository

IGNORE = "/.gitignore\n/doctor/\n/flights/\n/state/\n/study/\n"


class ProjectHomeTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repository({"a": "", "lib ö/b": ""})
        self.addCleanup(self.repo.close)

    def test_each_kind_of_checkout(self):
        repo, at = self.repo, lambda *parts: os.path.join(self.repo.folder, *parts)
        source = Repository({"c": ""})
        self.addCleanup(source.close)
        repo.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", source.root, "sub")
        repo.git("worktree", "add", "-q", "--detach", at("tree ö"))
        subprocess.run(["git", "-C", at("repo", "sub"), "worktree", "add", "-q", "--detach", at("sub tree")], env=repo.env, check=True)
        rows = [("the main checkout", at("repo"), at("repo"), at("repo")),
                ("a folder of it", at("repo", "lib ö"), at("repo"), at("repo")),
                ("a linked worktree", at("tree ö"), at("repo"), at("tree ö")),
                ("a submodule's checkout", at("repo", "sub"), at("repo", "sub"), at("repo", "sub")),
                ("a linked worktree of a submodule", at("sub tree"), at("repo", "sub"), at("sub tree")),
                ("no repository", at("out"), at("out"), at("out"))]
        for name in (".flights", ".professor/.flights"):
            for label, root, main, own in rows:
                with self.subTest(label, name=name):
                    self.assertEqual((project_home.folder(root), project_home.tracked(root)), (os.path.join(main, name), os.path.join(own, name)))
                    self.assertEqual(guard.main_checkout(own), main, "the guard's copy says the same")
                    self.assertEqual(guard.Project(os.path.join(own, name)).state, os.path.join(main, name, "state"))
            for root in ("repo", "repo/sub", "out"):
                os.makedirs(at(root, ".professor"), exist_ok=True)

    def test_a_part_is_made_and_git_sees_nothing(self):
        door = [sys.executable, "-I", "-B", os.path.join(PLUGIN_DIR, "project_home")]
        path = os.path.join(self.repo.root, ".flights", "flights", "blue fox")
        for _ in range(2):
            done = subprocess.run([*door, self.repo.root, "flights/blue fox"], capture_output=True, text=True, timeout=30)
            self.assertEqual((done.returncode, done.stdout, done.stderr, os.path.isdir(path)), (0, path + "\n", "", True))
            with open(os.path.join(self.repo.root, ".flights", ".gitignore"), encoding="utf-8") as handle:
                self.assertEqual(handle.read(), IGNORE)
        self.repo.write({".flights/flights/blue fox/spec.md": "x"})
        self.assertEqual(self.repo.git("status", "--short"), "")
        self.repo.write({".flights/.gitignore": "mine\n/state/"})
        project_home.make(self.repo.root, "kit")
        with open(os.path.join(self.repo.root, ".flights", ".gitignore"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "mine\n/state/\n/.gitignore\n/doctor/\n/flights/\n/study/\n")

    def test_what_cannot_be_made_is_said(self):
        door = [sys.executable, "-I", "-B", os.path.join(PLUGIN_DIR, "project_home")]
        root = self.repo.root
        rows = [((root, "../x"), f"the flights folder of {root} could not be made: '../x' is no part of the flights folder\n"),
                ((root, "/x"), f"the flights folder of {root} could not be made: '/x' is no part of the flights folder\n"),
                ((root, ""), f"the flights folder of {root} could not be made: '' is no part of the flights folder\n"),
                ((root + "/none", "kit"), f"{root}/none is no folder\n"),
                ((root,), "usage: project_home ROOT PART, ROOT a folder of the project\n")]
        for args, want in rows:
            with self.subTest(args[1:]):
                done = subprocess.run([*door, *args], capture_output=True, text=True, timeout=30)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (2, "", want))
        self.repo.write({".flights": "a file in its place"})
        done = subprocess.run([*door, root, "kit"], capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout), (2, ""))


if __name__ == "__main__":
    unittest.main()
