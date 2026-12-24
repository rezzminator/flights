"""Tests for `tailor jobs`: past runs of a throwaway project cut into jobs, what it prints and every folder it writes."""
import json
import os
import unittest
from unittest import mock

from tailor.agent_run import writes_in
from tests.tailor_project import NOTE, TailorProject

PLAIN, CRLF, WHOLE, FRESH = "a116c9ed46d6", "c613dc516f32", "5d5766cf2d78", "d098ab5e44b9"
SUB, TREE, LANDED, GONE = "ddc6e2b224d0", "dc9c5edb8b2d", "78ee12c65d40", "da47c2f450a4"
ONE, LAST = "7692c3ad3540", "3547cb112ac4"
DONE = NOTE.replace("two", "2")


class JobsTest(TailorProject, unittest.TestCase):
    maxDiff = None

    def folders(self):
        """{job: {file: text}} of what stands in the state folder, job.json parsed."""
        out, jobs = {}, os.path.join(self.state, "jobs")
        for name in sorted(os.listdir(jobs)):
            files = out[name] = {}
            for at, _, names in os.walk(os.path.join(jobs, name)):
                for one in names:
                    files[os.path.relpath(os.path.join(at, one), os.path.join(jobs, name))] = self.get(os.path.join(at, one))
            files["job.json"] = json.loads(files["job.json"])
        return out

    def write(self, path, text, original=None):
        return {"type": "user", "message": {"role": "user", "content": []}, "toolUseResult": {
            "type": "update" if original else "create", "filePath": os.path.join(self.root, path), "content": text, "originalFile": original, "structuredPatch": []}}

    def test_edit_runs_go_back_to_their_start_or_are_counted_with_the_reason(self):
        root = self.root
        self.repository(os.path.join(self.base, "part"), {"part.txt": NOTE})
        self.git(root, "submodule", "add", "-q", os.path.join(self.base, "part"), "part")
        self.commit(root, {}, "with a part", 50)
        part = self.git(os.path.join(root, "part"), "rev-parse", "HEAD")
        self.git(root, "worktree", "add", "-q", "-b", "side", ".worktrees/side")
        side = self.commit(os.path.join(root, ".worktrees/side"), {"note.txt": "side\n" + NOTE}, "side", 60)
        self.git(root, "worktree", "add", "-q", "-b", "gone", ".worktrees/gone")
        gone = self.commit(os.path.join(root, ".worktrees/gone"), {"note.txt": "gone\n" + NOTE}, "on a worktree removed since", 80)
        self.git(root, "worktree", "remove", ".worktrees/gone")
        self.git(root, "commit", "-q", "--allow-empty", "-m", "newer on main, still before the runs", seconds=70)
        main = self.git(root, "rev-parse", "HEAD")
        self.commit(root, {"late.txt": "late\n"}, "after every run started", 5000)
        swap = self.edit("note.txt", "two", "2", 2)
        self.agent("plain", "fix\nit", swap)
        self.agent("crlf", "fix it", self.edit("crlf.txt", "two", "2", 2))
        self.agent("whole", "fix it", self.write("note.txt", "new\n", "uncommitted\n"))
        self.agent("fresh", "fix it", self.write("dir/new.txt", "a\n"), self.edit("dir/new.txt", "a", "b", original="a\n"))
        self.agent("sub", "fix it", self.edit("part/part.txt", "two", "2", 2))
        self.agent("tree", "fix it", self.edit(".worktrees/side/note.txt", "two", "2", 3))
        self.agent("swap", "fix it", self.edit(".worktrees/gone/note.txt", "two", "2", 3))
        self.agent("landed", "fix it", self.edit("late.txt", "early", "late", original="early\n"), self.shell("sed -i s/early/late/ late.txt"))
        self.agent("beta", "fix it", swap, self.shell("sed -i s/one/1/ note.txt"))
        self.agent("gamma", "fix it", self.edit("note.txt", "gone", "2", 2))
        self.agent("delta", "fix it", self.shell("echo x > made.txt"))
        self.agent("alpha", "fix it", self.shell("cat note.txt > /dev/null"))
        self.agent("cut", "fix it", swap, answer="")
        self.agent("two", "fix it", swap, self.edit("crlf.txt", "two", "2", 2))
        self.agent("skipped", "fix it, but not this", swap)
        self.agent("unmatched", "another thing", swap)
        self.agent("old", "fix it", swap, start=-1)
        self.agent("other", "fix it", swap, kind="writer")
        self.settle(select={"agent": "fixer", "since": "2026-01-01", "match": "^fix", "skip": "not this", "most_files": 1})
        os.makedirs(os.path.join(self.state, "jobs", "000000000000"))
        self.put(os.path.join(self.state, "jobs", "000000000000", "job.json"), json.dumps({"id": "000000000000", "group": "practice"}))
        jobs = "BASE" + self.state[len(self.base):] + "/jobs"
        listed = {PLAIN: "note.txt", CRLF: "crlf.txt", WHOLE: "note.txt", SUB: "part/part.txt", LANDED: "late.txt", GONE: ".worktrees/gone/note.txt"}
        code, out, err = self.tailor("jobs", "line")
        self.assertEqual((code, err), (0, ""))
        head, *said = out.splitlines()
        self.assertEqual(head, "line: 8 jobs, 6 practice and 2 held", out)
        self.assertEqual(sorted(said[:6]), sorted(f"{name}  $0.40  {jobs}/{name}/brief.md  {target}" for name, target in listed.items()))
        self.assertEqual(said[6:], [
            "left out: 1 that changed more than 1 file", "not rewound: 5",
            "  1  a changed file had uncommitted changes at the start, and the transcript does not hold them",
            "  1  it changed files, if any, through the shell and not with the edit tools",
            "  1  it changed no file of the project", "  1  it ended without an answer",
            "  1  it may have changed files through the shell too, and no later commit holds its result"])

        def job(name, group, targets, *more):
            at = {"path": "", "commit": main, "branch": "main", "source": "."}
            return {"id": name, "group": group, "agent": "fixer", "model": "claude-opus-5-6", "usd": 0.4, "minutes": 0.167,
                    "start": "2026-01-01T00:01:40+00:00", "rewind": "edit", "trees": [at, *more], "targets": targets}

        def files(described, before, after, brief="fix it"):
            path = described["targets"][0]
            return {"job.json": described, "brief.md": brief, **({} if before is None else {f"before/{path}": before}), f"after/{path}": after}

        crlf = NOTE.replace("\n", "\r\n")
        self.assertEqual(self.folders(), {
            PLAIN: files(job(PLAIN, "practice", ["note.txt"]), NOTE, DONE, "fix\nit"),
            CRLF: files(job(CRLF, "practice", ["crlf.txt"]), crlf, crlf.replace("two", "2")),
            WHOLE: files(job(WHOLE, "practice", ["note.txt"]), "uncommitted\n", "new\n"),
            FRESH: files(job(FRESH, "held", ["dir/new.txt"]), None, "b\n"),
            SUB: files(job(SUB, "practice", ["part/part.txt"], {"path": "part", "commit": part, "branch": "main", "source": "part"}), NOTE, DONE),
            TREE: files(job(TREE, "held", [".worktrees/side/note.txt"], {"path": ".worktrees/side", "commit": side, "branch": "side", "source": "."}),
                        "side\n" + NOTE, "side\n" + DONE),
            GONE: files(job(GONE, "practice", [".worktrees/gone/note.txt"], {"path": ".worktrees/gone", "commit": gone, "branch": "gone", "source": "."}),
                        "gone\n" + NOTE, "gone\n" + DONE),
            LANDED: files(job(LANDED, "practice", ["late.txt"]), "early\n", "late\n")})

    def test_commit_runs_start_at_the_commit_s_parent(self):
        parent = self.commit(self.root, {"note.txt": "edge\n"}, "a second before the run", 99)
        first = self.commit(self.root, {"note.txt": DONE, "added.txt": "a\n"}, "one: a line\n\nIts body.", 100)
        last = self.commit(self.root, {"note.txt": NOTE}, "the last second", 210)
        self.commit(self.root, {"a.txt": "a"}, "a", 301)
        self.commit(self.root, {"a.txt": "b"}, "b", 302)
        made = self.shell("git commit -qam made")
        self.agent("one", "commit it", made, start=100)
        self.agent("last", "commit it", made, start=200)
        self.agent("alpha", "commit it", made, start=300)
        self.agent("beta", "commit it", made, start=400)
        self.agent("gamma", "commit it", self.shell("git status"), start=205)  # another's commit lies in its time
        self.settle(rewind="commit")
        code, out, err = self.tailor("jobs", "line")
        jobs = "BASE" + self.state[len(self.base):] + "/jobs"
        self.assertEqual((code, out, err), (0, (
            f"line: 2 jobs, 2 practice and 0 held\n{ONE}  $0.40  {jobs}/{ONE}/brief.md  added.txt note.txt\n{LAST}  $0.40  {jobs}/{LAST}/brief.md  note.txt\n"
            "not rewound: 3\n  1  it ran no commit command\n  1  more than one commit was made in the brief's repository during it\n"
            "  1  no commit was made in the brief's repository during it\n"), ""))
        found = self.folders()
        described = {key: found[ONE]["job.json"][key] for key in ("trees", "targets", "landed", "paths", "message")}
        self.assertEqual(described, {
            "trees": [{"path": "", "commit": parent, "branch": "main", "source": "."}], "targets": ["added.txt", "note.txt"], "landed": first,
            "paths": ["added.txt", "note.txt"], "message": "one: a line\n\nIts body."})
        self.assertEqual({name: text for name, text in found[ONE].items() if name != "job.json"}, {
            "brief.md": "commit it", "before/note.txt": "edge\n", "after/note.txt": DONE, "after/added.txt": "a\n"})
        self.assertEqual(found[LAST]["job.json"]["landed"], last)
        with mock.patch("tailor.jobs.write", side_effect=OSError("disk full")):  # a cut that dies leaves the old set whole
            self.assertEqual(self.tailor("jobs", "line"), (1, "", "FAILED jobs: disk full\n"))
        self.assertEqual(self.folders(), found)

    def test_held_jobs_above_the_cap_are_left_out_by_id_order(self):
        for number in range(12):
            self.agent(f"run{number}", "fix it", self.edit("note.txt", "two", "2", 2))

        def cut(**cap):
            self.settle(select={"agent": "fixer", **cap})
            code, out, err = self.tailor("jobs", "line")
            self.assertEqual((code, err), (0, ""))
            groups = {name: files["job.json"]["group"] for name, files in self.folders().items()}
            return (out.splitlines(), [name for name in groups if groups[name] == "held"],
                    [name for name in groups if groups[name] == "practice"])

        _, held, practice = cut()
        self.assertGreater(len(held), 3)
        for most in (3, len(held) - 1, len(held)):
            with self.subTest(most=most):
                said, kept, same = cut(most_held=most)
                self.assertEqual((kept, same), (held[:most], practice))
                self.assertEqual(said[0], f"line: {len(practice) + most} jobs, {len(practice)} practice and {most} held")
                self.assertEqual([line for line in said if line.startswith("left out")],
                                 [f"left out: {len(held) - most} held jobs above the cap of {most}"] if most < len(held) else [])

    def test_a_lane_that_cannot_be_used_says_why(self):
        file = "BASE/app/.flights/lanes/line/lane.json"
        for settings, why in (
                ({"lane": "other"}, f'{file}: "lane" is "other", its folder is line'),
                ({"rewind": "guess"}, f'{file}: "rewind" is "guess", not one of edit, commit'),
                ({"standard": ""}, f'{file}: "standard" names no agent type'),
                ({"select": {}}, f'{file}: "select" names no "agent"'),
                ({"select": {"agent": "a", "from": "x"}}, f'{file}: "select" has the unknown key from'),
                ({"select": {"agent": "a", "since": "May"}}, f'{file}: "since" is not a date like 2026-01-31'),
                ({"select": {"agent": "a", "match": "("}}, f'{file}: "match" is no regular expression: missing ), unterminated subpattern at position 0'),
                ({"run_seconds": 0}, f'{file}: "run_seconds" is not a whole number above 0'),
                *(({"select": {"agent": "a", "most_held": value}}, f'{file}: "most_held" is not a whole number of at least 3') for value in (2, True, "4", 3.5))):
            with self.subTest(settings=settings):
                self.settle(**settings)
                self.assertEqual(self.tailor("jobs", "line"), (1, "", f"FAILED jobs: {why}\n"))
        self.assertEqual(self.tailor("jobs", "../x"), (1, "", "FAILED jobs: '../x' is no lane name: small letters, digits, - and _\n"))
        self.assertEqual(self.tailor("jobs", "none"), (1, "", "FAILED jobs: BASE/app/.flights/lanes/none/lane.json cannot be read: No such file or directory\n"))


class WritesTest(unittest.TestCase):
    def test_what_a_shell_command_may_change(self):
        for command, part in (
                ("cat a.txt", None), ("grep -n x a.txt > /dev/null 2>&1", None), ("cp a.txt /elsewhere/", None), ("cd /elsewhere && rm a", None),
                ("git status; git stash list", None), ("", None), ("python3 -c 'print(1)'", None), ("echo 'a > b'", None),
                ("echo x > a.txt", "echo x > a.txt"), ("cp /elsewhere/a b.txt", "cp /elsewhere/a b.txt"), ("ls; sed -i s/a/b/ a.txt", "sed -i s/a/b/ a.txt"),
                ("cd /elsewhere; cd /p && rm a", "rm a"), ("F=/p/a; rm $F", "rm $F"), ("rm $UNKNOWN", "rm $UNKNOWN"), ("git -C /p checkout x", "git -C /p checkout x"),
                ("prettier --write .", "prettier --write ."), ("cat > a.txt <<'E'\nrm b\nE", "cat > a.txt"),
                ("python3 - <<'E'\nopen('a', 'w')\nE", "a program that writes files"),
                ("git clean -fdx", "git clean -fdx"), ("find . -name a -delete", "find . -name a -delete"), ("find /elsewhere -delete", None),
                ("env X=1 rm a", "rm a"), ("ls | xargs rm a", "rm a"), ("nohup shred a", "shred a"), ("unlink a", "unlink a")):
            with self.subTest(command=command):
                self.assertEqual(writes_in(command, "/p", "/p"), part)
