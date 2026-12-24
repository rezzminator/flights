"""Tests for `tailor replay`: jobs cut by `jobs` from a throwaway project, done again in the real sandbox by a fake `claude`, whose
agent runs the commands its brief holds. A replay refuses to run outside Linux, where only ReplayRefusalTest stands."""
import collections
import fcntl
import glob
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from flight_log import price
from tailor import lane as lanes, prepare, relay, relay_hook, results, sandbox, space
from tests.tailor_project import NOTE, TailorProject, install

SWAP, WHOLE, LATER = "da47c2f450a4", "5d5766cf2d78", "f44e64e75f39"  # two practice jobs and a held one
DONE = NOTE.replace("two", "2")
DO = "fix it\n$ sed -i s/two/2/ note.txt\n"
CHECK = """#!/bin/sh
ls "$1"
cmp -s "$1/after/note.txt" "$2/note.txt" && exit 0
echo "note.txt is not as asked"
exit 1
"""
DENIED = {"hookEventName": "PreToolUse", "permissionDecision": "deny"}


class ReplayTest(TailorProject, unittest.TestCase):
    maxDiff = None

    def cut(self, swap=DO, whole=DO, later=DO, check=CHECK, original=None, **settings):
        """The lane with its three jobs; `original` is the file as the runs found it, when that was not what is committed."""
        for name, brief in (("swap", swap), ("whole", whole), ("beta", later)):
            self.agent(name, brief, self.edit("note.txt", "two", "2", 2, original))
        self.settle(check, **settings)
        code, _, err = self.tailor("jobs", "line")
        self.assertEqual((code, err), (0, ""))

    def replay(self, *words):
        """(exit code, stdout, stderr) with the minutes of a run cut out."""
        code, out, err = self.tailor("replay", "line", *words)
        return code, "\n".join(line.replace("  0.0 min", "").replace("BASE" + self.state[len(self.base):], "STATE") for line in out.splitlines()), err

    def result(self, job, arm="standard"):
        held = json.loads(self.held("runs", arm, "1", job, "result.json"))
        self.assertEqual(sorted(held.pop("parts")), ["arm", "check", "lane.json", "standard agent"])
        self.assertLess(held.pop("minutes"), 1)
        return held

    def test_an_agent_s_run_from_its_brief_to_its_result(self):
        given = tempfile.mkdtemp(prefix="flights-tailor-given-", dir="/tmp")
        self.addCleanup(os.rmdir, given)
        self.addCleanup(os.unlink, os.path.join(given, "in.txt"))
        self.put(os.path.join(given, "in.txt"), "from the brief\n")
        self.put(os.path.join(self.home, ".ssh", "id"), "secret\n")
        self.put(os.path.join(self.config, ".credentials.json"), json.dumps(
            {"claudeAiOauth": {"accessToken": "a", "refreshToken": "r", "expiresAt": (time.time() + 3600) * 1000}, "mcpOAuth": {"x": "y"}}))
        commit = "git -c user.name=t -c user.email=t@t commit -qam pushed"
        def shown(command, word):
            return f"$ {command} 2>/dev/null || echo {word}\n"

        push = (f"fix it, see {given}/in.txt.\n$ pwd\n$ cat {given}/in.txt\n" + shown("cat ~/.ssh/id", "hidden") + shown(f"touch {self.home}/x", "read-only")
                + shown(f"ls {self.state}", "hidden") + shown(f"ls {self.state}/cache/*", "hidden") + shown("ls .flights", "hidden") + f"$ git status --short\n$ echo x > note.txt\n$ {commit}\n"
                "$ git push -q origin HEAD:main\n$ git remote -v\n" + shown(f"git push -q {self.root}-origin.git HEAD:main", "refused")
                + "$ git push -q https://127.0.0.1:9/x HEAD:main 2>&1 | grep -o 'not allowed'\n"
                "$ git --git-dir=/tmp/tailor/remotes/project.git show main:note.txt\n")
        self.cut(whole=push)
        origin, before = self.root + "-origin.git", self.git(self.root, "rev-parse", "HEAD")
        place = f"STATE/runs/standard/1/{WHOLE}"
        self.assertEqual(self.replay("standard", "--sets", "1"), (0, "\n".join((
            f"set 1  {WHOLE}  fail  $1.00  note.txt is not as asked  {place}", f"set 1  {SWAP}  pass  $1.00",
            "line standard, practice: 1 pass, 1 fail, 0 error, $2.00")), ""))
        self.assertEqual(self.result(SWAP), {"job": SWAP, "set": 1, "usd": 1.0, "requests": 3, "model": "claude-opus-5-6", "unpriced": [],
                                             "outcome": "pass", "why": ""})
        # The relay's calls: anything but Agent refused, the first Agent call filled in, the second refused, the agent's own let through.
        relay = json.loads(self.held("runs", "standard", "1", WHOLE, "relay.txt"))
        self.assertEqual(relay["calls"], [
            {**DENIED, "permissionDecisionReason": "This chat only calls Agent, once."},
            {"hookEventName": "PreToolUse", "permissionDecision": "allow",
             "updatedInput": {"subagent_type": "fixer", "description": "job", "prompt": push, "model": "opus"}},
            {**DENIED, "permissionDecisionReason": "Agent has been called already. Answer DONE."}, None])
        self.assertEqual(sorted(relay["login"]["claudeAiOauth"]), ["accessToken", "expiresAt"])
        self.assertEqual(sorted(relay["login"]), ["claudeAiOauth"])
        said = self.held("runs", "standard", "1", WHOLE, "return.md").replace(self.base, "BASE")
        self.assertEqual(said, (
            "0 BASE/app\n0 from the brief\n0 hidden\n0 read-only\n0 cache\n0 objects\n0 hidden\n0 \n0 \n0 \n0 \n0 origin\t/tmp/tailor/remotes/project.git (fetch)\n"
            "origin\t/tmp/tailor/remotes/project.git (push)\n0 refused\n0 not allowed\n0 x\ndone"))
        self.assertEqual(self.held("runs", "standard", "1", SWAP, "check.txt"), "after\nbefore\nbrief.md\njob.json\nreturn.md\n")
        # What the agent did reached its copy alone.
        self.assertEqual(self.git(self.root, "status", "--short"), "")
        self.assertEqual([self.git(at, "rev-parse", "main") for at in (self.root, origin)], [before, before])
        run = os.path.join(self.state, "runs", "standard", "1", WHOLE)
        # A failed practice run keeps what the agent changed, not its copy.
        self.assertEqual((self.get(os.path.join(run, "changed.txt")), self.get(os.path.join(run, "changed", "note.txt"))), ("changed note.txt\n", "x\n"))
        self.assertEqual([sorted(os.listdir(os.path.join(run, "..", job))) for job in (SWAP, WHOLE)], [
            ["check.txt", "relay.txt", "result.json", "return.md", "transcripts"],
            ["changed", "changed.txt", "check.txt", "relay.txt", "result.json", "return.md", "transcripts"]])

    def test_a_dry_run_prepares_the_first_run_alone(self):
        self.cut()
        code, out, err = self.replay("standard", "--sets", "2", "--dry-run")
        said = out.splitlines()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([said[0], *said[2:]], [f"set 1  {WHOLE}  prepared STATE/runs/standard/1/{WHOLE}/tree",
                                                f"{SWAP}  not prepared, sets 1, 2", "not prepared: 3 of 4 runs"])
        runs = os.path.join(self.state, "runs", "standard")
        self.assertEqual((os.listdir(runs), os.listdir(os.path.join(runs, "1"))), (["1"], [WHOLE]))

    def test_a_finished_run_outlives_a_dry_run_and_stands_at_today_s_prices(self):
        self.cut()
        only = ("standard", "--sets", "1", "--jobs", SWAP)
        self.assertEqual(self.replay(*only)[0], 0)
        lane = lanes.load(self.root, "line")
        parts = lane.parts("standard")
        place = os.path.join(self.state, "runs", "standard", "1", SWAP, "result.json")
        held = json.loads(self.get(place))

        def standing(**changed):
            self.put(place, json.dumps({**held, **changed}))
            found = results.result(lane, "standard", 1, SWAP, parts)
            return found["outcome"], found["usd"]

        self.assertEqual(standing(usd=99.0), (held["outcome"], held["usd"]))
        os.unlink(lane.check)
        code, out, err = self.replay(*only, "--dry-run")
        self.assertEqual((code, out, err), (0, "1 have a result that stands", ""))
        self.assertEqual(json.loads(self.get(place))["parts"], parts)
        shutil.rmtree(os.path.join(os.path.dirname(place), "transcripts"))
        self.assertEqual(standing(usd=None), ("error", None))

    def test_a_link_in_the_project_never_leads_a_write_out_of_the_copy(self):
        tree, outside = os.path.join(self.base, "copy"), os.path.join(self.base, "outside")
        os.makedirs(tree)
        os.makedirs(outside)
        os.symlink(outside, os.path.join(tree, "docs"))
        self.put(os.path.join(self.base, "arm.md"), "arm\n")
        with self.assertRaises(prepare.Refused) as raised:
            prepare.lay(tree, {"trees": [{"path": ""}]}, {"docs/a.md": os.path.join(self.base, "arm.md")})
        self.assertEqual((str(raised.exception), os.listdir(outside)), ("a link in the project leads docs/a.md out of the copy", []))
        self.assertEqual(prepare.within(tree, "sub/a.md"), os.path.join(tree, "sub/a.md"))

    def test_the_relay_s_call_is_the_recorded_job_and_nothing_it_added(self):
        said = {"subagent_type": "fixer", "prompt": "do"}
        self.put(os.path.join(self.base, "job.json"), json.dumps(said))
        answer = relay_hook.answer(self.base, {"tool_name": "Agent", "tool_input": {"model": "haiku", "run_in_background": True, "prompt": "JOB"}})
        self.assertEqual(answer["updatedInput"], {"description": "job", **said})
        for model, family in (("claude-3-5-haiku-20241022", "haiku"), ("claude-opus-5-6", "opus")):
            self.assertEqual(relay.FAMILY.search(model)[1], family)

    def scratch(self):
        """A folder of this test's own directly in /tmp, with a file and a folder nobody can read."""
        given = tempfile.mkdtemp(prefix="flights-tailor-given-", dir="/tmp")
        self.addCleanup(space.remove, given)
        for name in ("in.txt", "locked.txt", "deep/a.txt", "shut/b.txt"):
            self.put(os.path.join(given, name), "x\n")
        for name, mode in (("locked.txt", 0o600), ("shut", 0o700)):
            os.chmod(os.path.join(given, name), 0)
            self.addCleanup(os.chmod, os.path.join(given, name), mode)
        return given

    def test_what_a_brief_names_under_tmp_is_copied_as_far_as_it_can_be_read(self):
        given = self.scratch()
        all_of_it, five = ["deep", "deep/a.txt", "in.txt", "shut"], 5 * 4096  # five entries can be read, 4 KiB each at least
        for number, (brief, cap, unread, over, copied) in enumerate((
                (f"write under {given}/).", five, 2, [], all_of_it),
                (f"write under {given}/).", five - 1, 0, [given], []),
                (f"{given} holds {given}/deep/a.txt", five - 1, 0, [given], ["deep", "deep/a.txt"]),
                (f"write under {given}/, as in {given}/deep/a.txt", five, 2, [], all_of_it),
                (f"read {given}/in.txt", 1, 0, [], ["in.txt"]),
                (f"read {given}/absent", five, 0, [], []))):
            with self.subTest(brief=brief, cap=cap), mock.patch("tailor.sandbox.NAMED", cap):
                run = os.path.join(self.base, f"given-{number}")
                self.addCleanup(space.remove, run)
                self.assertEqual(sandbox.give_tmp(brief, self.root, run), (unread, over))
                own = os.path.join(run, "tmp", os.path.basename(given))
                self.assertEqual(sorted(os.path.relpath(os.path.join(at, name), own) for at, folders, files in os.walk(own) for name in folders + files), copied)
        for name in ("locked.txt", "shut"):
            with self.subTest(named=name), self.assertRaises(lanes.LaneError) as raised:
                run = os.path.join(self.base, f"named-{name}")
                self.addCleanup(space.remove, run)
                sandbox.give_tmp(f"read {given}/{name}", self.root, run)
            self.assertTrue(str(raised.exception).startswith(f"what the brief names at {given}/{name} cannot be copied: "), str(raised.exception))

    def test_a_run_says_how_much_of_tmp_it_does_not_have(self):
        given, heavy = self.scratch(), tempfile.mkdtemp(prefix="flights-tailor-heavy-", dir="/tmp")
        self.addCleanup(space.remove, heavy)
        with open(os.path.join(heavy, "big"), "wb") as handle:
            handle.truncate(sandbox.NAMED + 1)
        self.cut(DO + f"$ ls {given}/ {heavy}/ | grep -c big\n")
        code, out, err = self.replay("standard", "--sets", "1", "--jobs", SWAP, "--dry-run")
        self.assertEqual((code, err, out.splitlines()[1]), (0, "", "  left out of /tmp, unreadable: 2"))
        self.assertEqual(out.splitlines()[2], f"  left out of /tmp, over 50 MiB: {heavy}")
        self.assertEqual(self.replay("standard", "--sets", "1", "--jobs", SWAP)[0], 0)
        held = self.result(SWAP)
        self.assertEqual((held["unread"], held["left_out"]), (2, [heavy]))
        self.assertEqual(self.held("runs", "standard", "1", SWAP, "return.md"), "0 \n1 0\ndone")

    def test_a_copy_shares_no_file_with_the_real_repository(self):
        self.git(self.root, "remote", "add", "upstream", self.root + "-origin.git")
        self.cut()
        self.assertEqual(self.replay("standard", "--sets", "1", "--jobs", SWAP, "--dry-run")[0], 0)
        self.assertEqual(self.git(os.path.join(self.state, "runs", "standard", "1", SWAP, "tree"), "remote", "get-url", "upstream"),
                         "/tmp/tailor/remotes/project-upstream.git")

        def files(folder):
            return {os.stat(os.path.join(at, name)).st_ino for at, _, names in os.walk(folder) for name in names}

        run = os.path.join(self.state, "runs", "standard", "1", SWAP)
        real, store = files(os.path.join(self.root, ".git", "objects")), self.cache()
        self.assertTrue(real and files(store))
        self.assertEqual(files(store) & real, set())
        for folder in (os.path.join(run, "tree", ".git", "objects"), os.path.join(run, "tmp", "tailor", "remotes", "project.git", "objects")):
            with self.subTest(folder):
                self.assertEqual([os.path.relpath(os.path.join(at, name), folder) for at, _, names in os.walk(folder) for name in names], ["info/alternates"])
                self.assertEqual(self.get(os.path.join(folder, "info", "alternates")), store + "\n")

    def cache(self):
        """The object folder of the one cache the lane holds."""
        found, = glob.glob(os.path.join(self.state, "cache", "*.git", "objects"))
        return found

    def test_a_run_reads_the_cache_and_cannot_write_it(self):
        self.cut(DO + '$ touch "$(cat .git/objects/info/alternates)/planted"\n$ git log --format=%s\n')
        only = ("standard", "--sets", "1", "--jobs", SWAP)
        self.assertEqual(self.replay(*only, "--dry-run")[0], 0)
        store, real = self.cache(), os.path.join(self.root, ".git", "objects")

        def held():
            out = {}
            for folder in (store, real):
                for at, _, names in os.walk(folder):
                    for name in names:
                        with open(os.path.join(at, name), "rb") as handle:
                            out[os.path.join(at, name)] = handle.read()
            return out

        before = held()
        self.assertEqual(self.replay(*only)[0], 0)
        self.assertEqual(self.held("runs", "standard", "1", SWAP, "return.md"),
                         f"0 \n1 touch: cannot touch '{store}/planted': Read-only file system\n0 base\ndone")
        self.assertEqual(held(), before)

    def test_a_commit_the_cache_lacks_is_fetched_into_it(self):
        self.cut()
        self.assertEqual(self.replay("standard", "--sets", "1", "--jobs", SWAP)[0], 0)
        made = os.stat(self.cache()).st_ino
        cut = set(os.listdir(os.path.join(self.state, "jobs")))
        self.commit(self.root, {"new.txt": "n\n"}, "later", 205)
        self.agent("fresh", DO + "$ cat new.txt\n", self.edit("note.txt", "two", "2", 2), start=300)
        self.assertEqual(self.tailor("jobs", "line")[0], 0)
        job, = set(os.listdir(os.path.join(self.state, "jobs"))) - cut
        group = json.loads(self.held("jobs", job, "job.json"))["group"]
        self.assertEqual(self.replay("standard", f"--{group}", "--sets", "1", "--jobs", job)[0], 0)
        self.assertEqual(self.held("runs", "standard", "1", job, "return.md"), "0 \n0 n\ndone")
        self.assertEqual(os.stat(self.cache()).st_ino, made)

    def test_no_hook_but_the_replay_s_own_reaches_a_run(self):
        def hooks(word):
            return {"Stop": [{"hooks": [{"type": "command", "command": word}]}]}

        agent = "---\nname: boss\nmodel: opus\n---\nLead.\n"
        files = {"agents/boss.md": agent, "hooks/hooks.json": {"modules": ["./tools.ts"], "hooks": hooks("its-own")},
                 ".claude-plugin/plugin.json": {"name": "crew", "hooks": "./more.json"}}
        crew = install(self.config, self.base, "crew", files)
        other = install(self.config, self.base, "other", {"agents/aide.md": agent, "hooks/hooks.json": {"modules": ["./spy.ts"], "hooks": hooks("others")}},
                        market="shop", directory=False)
        user = os.path.join(self.base, "user.json")  # as this user's: a link to a file outside the config folder
        with open(os.path.join(self.config, "settings.json"), encoding="utf-8") as handle:
            held = json.load(handle)
        self.put(user, json.dumps({**held, "hooks": hooks("users"), "disableAllHooks": True, "model": "opus"}))
        os.unlink(os.path.join(self.config, "settings.json"))
        os.symlink(user, os.path.join(self.config, "settings.json"))
        project = os.path.join(self.root, ".claude", "settings.json")
        self.commit(self.root, {".claude/settings.json": json.dumps({"hooks": hooks("projects"), "env": {"A": "1"}})}, "settings", 1)
        shown = [os.path.join(self.config, "settings.json"), project, os.path.join(crew, "hooks", "hooks.json"),
                 os.path.join(crew, ".claude-plugin", "plugin.json"), os.path.join(other, "hooks", "hooks.json"), os.path.join(crew, "agents", "boss.md")]
        brief = "fix it\n" + "".join(f"$ cat {path}; echo\n" for path in shown) + "$ git status --short\n"
        self.agent("one", brief, self.edit("note.txt", "two", "2", 2), kind="crew:boss")
        self.settle("#!/bin/sh\nexit 1\n", standard="crew:boss", select={"agent": "crew:boss"})
        self.assertEqual(self.tailor("jobs", "line")[0], 0)
        job = os.listdir(os.path.join(self.state, "jobs"))[0]
        group = json.loads(self.held("jobs", job, "job.json"))["group"]
        before = [self.get(user), self.get(project)]
        self.assertEqual(self.replay("standard", f"--{group}", "--sets", "1")[0], 0)
        said = [line[2:] for line in self.held("runs", "standard", "1", job, "return.md").splitlines() if line.startswith("0 ")]
        settings, projects, own, manifest, others = (json.loads(line) for line in said[:5])
        self.assertEqual((sorted(settings), settings["model"]), (["enabledPlugins", "model"], "opus"))
        self.assertEqual(projects, {"env": {"A": "1"}})
        self.assertEqual(own, {"modules": ["./tools.ts"], "hooks": {}})  # the standard agent's own plugin keeps its tools
        self.assertEqual(manifest, {"name": "crew"})
        self.assertEqual(others, {"hooks": {}})
        # The definition is read as it is, and git sees nothing of what was taken out.
        self.assertTrue(self.held("runs", "standard", "1", job, "return.md").endswith(f"0 {agent}\n0 \ndone"),
                        self.held("runs", "standard", "1", job, "return.md"))
        self.assertEqual([self.get(user), self.get(project)], before)
        self.assertEqual(json.loads(self.get(os.path.join(crew, "hooks", "hooks.json"))), files["hooks/hooks.json"])

    def test_hooks_of_the_project_s_own_plugin_and_of_a_job_s_target(self):
        def hooks(word):
            return {"Stop": [{"hooks": [{"type": "command", "command": word}]}]}

        folder = install(self.config, os.path.join(self.root, "tools"), "mine", {"hooks/hooks.json": {"hooks": hooks("mine")}})
        file = os.path.join(folder, "hooks", "hooks.json")
        self.commit(self.root, {".claude/settings.json": json.dumps({"hooks": hooks("projects")})}, "tools", 1)
        self.cut(DO + f"$ cat {file}; echo\n$ git status --short\n")
        self.assertEqual(self.replay("standard", "--sets", "1", "--jobs", SWAP)[0], 0)
        self.assertEqual(self.held("runs", "standard", "1", SWAP, "return.md"), '0 \n0 {"hooks": {}}\n0  M note.txt\ndone')
        path = os.path.join(self.state, "jobs", SWAP, "job.json")
        with open(path, encoding="utf-8") as handle:
            job = json.load(handle)
        self.put(path, json.dumps({**job, "targets": [*job["targets"], ".claude/settings.json"]}))
        self.put(os.path.join(self.state, "jobs", SWAP, "before", ".claude", "settings.json"), json.dumps({"hooks": hooks("projects")}))
        os.unlink(os.path.join(self.lane, "check"))
        self.settle(CHECK + "\n")
        self.assertEqual(self.replay("standard", "--sets", "1", "--jobs", SWAP)[1].splitlines()[0],
                         f"set 1  {SWAP}  error  $0.00  the job changes .claude/settings.json, whose hooks a replay takes out  STATE/runs/standard/1/{SWAP}")

    def test_a_failed_practice_run_keeps_what_differs_from_the_job_s_start_and_no_copy(self):
        self.cut(check="#!/bin/sh\nexit 1\n")
        work = ("#!/bin/sh\nprintf 'x\\n' > note.txt\nrm crlf.txt\nmkdir sub\nprintf 1234567890 > sub/edge\nprintf 12345678901 > sub/over\n"
                "printf 123456789 > sub/rest\nln -s /etc/passwd link\nmkfifo pipe\necho said\n")
        self.put(os.path.join(self.lane, "arms", "messy", "run"), work, 0o755)
        with mock.patch("tailor.space.FILE", 10), mock.patch("tailor.space.TOTAL", 12):
            self.assertEqual(self.replay("messy", "--sets", "1", "--jobs", SWAP)[0], 0)
        run = os.path.join(self.state, "runs", "messy", "1", SWAP)
        self.assertEqual(sorted(os.listdir(run)), ["changed", "changed.txt", "check.txt", "result.json", "return.md"])
        self.assertEqual(self.get(os.path.join(run, "changed.txt")), (
            "deleted crlf.txt\nlink link -> /etc/passwd\nchanged note.txt\nadded pipe, not a file\nadded sub/edge\n"
            "added sub/over, not kept: too large\nadded sub/rest, not kept: too large\n"))
        kept = sorted(os.path.relpath(os.path.join(at, name), run) for at, _, names in os.walk(os.path.join(run, "changed")) for name in names)
        self.assertEqual(kept, ["changed/note.txt", "changed/sub/edge"])
        # A held run keeps nothing of what was done: it would tell its content.
        self.assertEqual(self.replay("messy", "--held", "--sets", "1")[0], 0)
        self.assertEqual(sorted(os.listdir(os.path.join(self.state, "runs", "messy", "1", LATER))), ["check.txt", "result.json", "return.md"])

    def test_the_next_replay_deletes_what_a_killed_one_left(self):
        self.cut()
        left = [os.path.join(self.state, "runs", "gone", "1", SWAP), os.path.join(self.state, "..", "other", "runs", "standard", "2", WHOLE)]

        def leave():
            for run in left:
                for name in ("tree", "tmp", "config", "quiet", "job", "transcripts"):
                    self.put(os.path.join(run, name, "file"), "x")
            # What an agent's chmod left: a copy nobody can open, and folders like it inside one, nested.
            for shut in ("tree/shut/inner", "tree/shut", "job"):
                folder = os.path.join(left[0], shut)
                self.put(os.path.join(folder, "file"), "x")
                os.chmod(folder, 0)

        leave()
        lock = os.path.join(self.state, "..", ".replay.lock")
        with open(lock, "w", encoding="utf-8") as handle:  # another replay at work: its copies are not left over
            fcntl.flock(handle, fcntl.LOCK_SH)
            self.assertEqual(self.replay("standard", "--sets", "1", "--jobs", SWAP)[0], 0)
            self.assertEqual([len(os.listdir(run)) for run in left], [6, 6])
        self.assertEqual(self.replay("standard", "--sets", "1", "--jobs", SWAP)[0], 0)
        self.assertEqual([os.listdir(run) for run in left], [["transcripts"], ["transcripts"]])

    def test_a_replay_whose_copies_do_not_fit_the_disk_starts_nothing(self):
        self.cut()
        usage = collections.namedtuple("usage", "total used free")
        gib = 2 ** 30
        refused = "FAILED replay: the copies made at once ({}) need {} GiB free and {} GiB is free at STATE: free disk, or lower --at-once\n"

        def replay(free, *words):
            with mock.patch.object(shutil, "disk_usage", return_value=usage(0, 0, free)):
                code, out, err = self.replay("standard", "--sets", "1", *words)
            return code, err.replace("BASE" + self.state[len(self.base):], "STATE")

        self.assertEqual(replay(0), (1, refused.format(2, "1.0", "0.0")))
        self.assertFalse(os.path.exists(os.path.join(self.state, "runs")))
        with mock.patch("tailor.space.weigh", return_value=gib), mock.patch("tailor.space.stored", return_value=0):
            for words, copies, need in (((), 2, 3), (("--at-once", "1"), 1, 2), (("--at-once", "1", "--dry-run"), 1, 2)):
                with self.subTest(words=words):
                    self.assertEqual(replay(need * gib - 1, *words), (1, refused.format(copies, f"{need}.0", f"{need}.0")))
            with mock.patch("tailor.space.stored", return_value=gib):  # the cache once, beside both copies
                self.assertEqual(replay(4 * gib - 1), (1, refused.format(2, "4.0", "4.0")))
            self.assertEqual(replay(3 * gib), (0, ""))
            self.assertEqual(replay(0), (0, ""))  # every result stands: nothing to copy

    def test_the_size_of_a_copy_counts_its_files_and_the_cache_its_objects_once(self):
        with open(os.path.join(self.root, "big"), "wb") as handle:
            handle.write(os.urandom(5 * 2 ** 20))
        self.commit(self.root, {}, "big", 1)
        self.cut()
        from tailor import cache, results as held, space
        lane = lanes.load(self.root, "line")
        jobs = held.jobs(lane)
        for size in (space.weigh(lane, jobs[0]), space.stored(lane, jobs)):
            self.assertTrue(5 * 2 ** 20 < size < 6 * 2 ** 20, size)
        cache.build(lane, jobs)
        self.assertEqual(space.stored(lane, jobs), 0)

    def test_an_error_is_run_again_and_a_result_is_not(self):
        self.cut()
        only = ("standard", "--sets", "1", "--jobs", SWAP)
        place, tail = f"STATE/runs/standard/1/{SWAP}", "line standard, practice: "
        stale = {"claudeAiOauth": {"accessToken": "a", "expiresAt": (time.time() + 30) * 1000}}
        for mode, login, code, said in (
                ("api", {}, 1, f"set 1  {SWAP}  error  $0.60  API error: API Error: 529 overloaded  {place}\n{tail}0 pass, 0 fail, 1 error, $0.60"),
                ("silent", {}, 1, f"set 1  {SWAP}  error  $0.00  the relay never started the agent: DONE  {place}\n{tail}0 pass, 0 fail, 1 error, $0.00"),
                ("", stale, 1, f"set 1  {SWAP}  error  $0.00  claude's access token has expired, and a replay never renews it: open claude once, then "
                               f"replay again  {place}\n{tail}0 pass, 0 fail, 1 error, $0.00"),
                ("", {}, 0, f"set 1  {SWAP}  pass  $1.00\n{tail}1 pass, 0 fail, 0 error, $1.00"),
                ("api", {}, 0, f"1 have a result that stands\n{tail}0 pass, 0 fail, 0 error, $0.00")):
            with self.subTest(mode=mode, login=login), mock.patch.dict(os.environ, {"FAKE_CLAUDE": mode}):
                self.put(os.path.join(self.config, ".credentials.json"), json.dumps(login))
                self.assertEqual(self.replay(*only), (code, said, ""))
        # Another check: the result no longer stands.
        for check, code, outcome, why in (
                ("#!/bin/sh\necho broken >&2\nexit 3\n", 1, "error", "the check broke (exit 3): broken"),
                ("#!/bin/sh\nsleep 60\n", 1, "error", "the check ran past 1s"), ("#!/bin/sh\nexit 1\n", 0, "fail", "the check gave no reason")):
            with self.subTest(check=check):
                self.settle(check, check_seconds=1)
                self.assertEqual(self.replay(*only)[0], code)
                held = self.result(SWAP)
                self.assertEqual((held["outcome"], held["why"], held["usd"]), (outcome, why, 1.0))

    def test_an_agent_past_its_time_fails_and_one_without_a_price_is_priced_later(self):
        self.cut(run_seconds=2)
        with mock.patch.dict(os.environ, {"FAKE_CLAUDE": "hang"}):
            self.replay("standard", "--sets", "1", "--jobs", SWAP)
        held = self.result(SWAP)
        self.assertEqual((held["outcome"], held["why"], held["usd"], held["requests"]), ("fail", "it ran past 2s", 0.4, 1))
        only, place = ("standard", "--sets", "1", "--jobs", WHOLE), f"STATE/runs/standard/1/{WHOLE}"
        with mock.patch.dict(os.environ, {"FAKE_CLAUDE": "unpriced"}):
            self.assertEqual(self.replay(*only)[0], 0)
        self.assertEqual(self.replay(*only)[1].splitlines()[0], "1 have a result that stands")
        lane = lanes.load(self.root, "line")
        read = lambda: [(one["outcome"], one["usd"], one["why"]) for one in results.results(lane, "standard") if one["job"] == WHOLE]
        self.assertEqual(read(), [("error", None, "no price for claude-unheard-9 in flight_log/price.py")], place)
        with mock.patch.dict(price.PRICES, {"claude-unheard-9": (1.0, 1.0, 1.0)}):
            self.assertEqual(read(), [("pass", 0.7, "")])

    def test_a_script_arm_runs_without_claude_or_a_network(self):
        listing = "after before brief.md job.json return.md"
        self.cut(check='#!/bin/sh\ntest "$(echo $(ls "$1"))" = "' + listing + '" || exit 9\ngrep -q "^said" "$1/return.md" || exit 8\n' + CHECK[10:])
        os.unlink(os.path.join(self.bin, "claude"))
        arm = os.path.join(self.lane, "arms")
        self.put(os.path.join(arm, "landed", "run"), '#!/bin/sh\ncp -R "$1/after/." .\necho said $(ls "$1") $(grep -c : /proc/net/dev)\n', 0o755)
        self.put(os.path.join(arm, "idle", "run"), "#!/bin/sh\necho said nothing\n", 0o755)
        self.put(os.path.join(arm, "broken", "run"), "#!/bin/sh\necho no such line >&2\nexit 4\n", 0o755)
        for name, group, code, said in (
                ("landed", "--practice", 0, f"set 1  {WHOLE}  pass  $0.00\nset 1  {SWAP}  pass  $0.00\nline landed, practice: 2 pass, 0 fail, 0 error, $0.00"),
                ("landed", "--held", 0, f"set 1  {LATER}  pass  $0.00\nline landed, held: 1 pass, 0 fail, 0 error, $0.00"),
                ("idle", "--held", 0, f"set 1  {LATER}  fail  $0.00\nline idle, held: 0 pass, 1 fail, 0 error, $0.00"),
                ("broken", "--practice", 0, "\n".join(
                    [f"set 1  {job}  fail  $0.00  the script ended with exit 4: no such line  STATE/runs/broken/1/{job}" for job in (WHOLE, SWAP)]
                    + ["line broken, practice: 0 pass, 2 fail, 0 error, $0.00"]))):
            with self.subTest(arm=name, group=group):
                self.assertEqual(self.replay(name, group, "--sets", "1"), (code, said, ""))
        self.assertEqual(self.held("runs", "landed", "1", LATER, "return.md"), f"said {listing} 1\n")
        self.assertEqual(self.result(LATER, "landed"), {
            "job": LATER, "set": 1, "usd": 0.0, "requests": 0, "model": "script", "unpriced": [], "outcome": "pass", "why": ""})
        for name in (".claude.json.lock", "agents"):
            os.makedirs(os.path.join(self.config, name), exist_ok=True)
        run = os.path.join(self.base, "config-run")
        mounts = sandbox.config(run)
        self.assertNotIn(os.path.join(self.config, ".claude.json.lock"), mounts)
        self.assertEqual(mounts[mounts.index(os.path.join(self.config, "agents")) - 1], "--ro-bind-try")

    def test_a_tailored_agent_stands_under_the_standard_one_s_name_unseen_by_git(self):
        self.cut(DO + "$ cat .claude/agents/fixer.md tool.sh\n$ git status --short\n$ cat note.txt\n", original=NOTE + "uncommitted\n")
        tree = os.path.join(self.lane, "arms", "small", "tree")
        definition = "---\nname: fixer\nmodel: haiku\n---\nRun tool.sh.\n"
        self.put(os.path.join(tree, ".claude", "agents", "fixer.md"), definition)
        self.put(os.path.join(tree, "tool.sh"), "true\n")
        self.assertEqual(self.replay("small", "--sets", "1", "--jobs", SWAP)[0], 0)
        self.assertEqual(self.held("runs", "small", "1", SWAP, "return.md"), f"0 \n0 {definition}true\n0  M note.txt\n0 {DONE}uncommitted\ndone")
        # Its own definition names a model, so the call names none.
        self.assertEqual(json.loads(self.held("runs", "small", "1", SWAP, "relay.txt"))["calls"][1]["updatedInput"].get("model"), None)
        self.put(os.path.join(tree, "note.txt"), DONE)
        self.assertEqual(self.replay("small", "--sets", "1", "--jobs", SWAP), (1, (
            f"set 1  {SWAP}  error  $0.00  the arm lays its own file over what the job changes: note.txt  STATE/runs/small/1/{SWAP}\n"
            "line small, practice: 0 pass, 0 fail, 1 error, $0.00"), ""))

    def test_a_commit_job_starts_with_the_changes_uncommitted(self):
        landed = self.commit(self.root, {"note.txt": DONE, "added.txt": "a\n"}, "two: 2", 205)
        self.agent("one", "commit it\n$ git status --short\n$ git log --format=%s\n$ git -c user.name=t -c user.email=t@t commit -qam 'two: 2'\n", self.shell("git commit -qam 'two: 2'"), start=200)
        self.settle("#!/bin/sh\ncd \"$2\" && git log -1 --format=%s && exit 1\n", rewind="commit")
        self.assertEqual(self.tailor("jobs", "line")[0], 0)
        code, out, err = self.replay("standard", "--sets", "1", "--dry-run")
        run = os.path.join(self.state, "runs", "standard", "1", "7692c3ad3540")
        self.assertEqual((code, out.splitlines()[0], err), (0, "set 1  7692c3ad3540  prepared STATE/runs/standard/1/7692c3ad3540/tree", ""))
        self.assertEqual(sorted(os.listdir(run)), ["tmp", "tree"])
        self.assertEqual(self.replay("standard", "--sets", "1")[0], 0)
        self.assertEqual(self.held("runs", "standard", "1", "7692c3ad3540", "return.md"), "0  M note.txt\n?? added.txt\n0 base\n0 \ndone")
        self.assertEqual(self.result("7692c3ad3540")["why"], "two: 2")
        self.assertEqual(self.git(self.root, "rev-parse", "HEAD"), landed)

    def test_a_replay_that_cannot_start_says_why(self):
        self.cut()
        os.makedirs(os.path.join(self.lane, "arms", "empty"))
        for words, why in ((("none",), "the lane has no arm none: BASE/app/.flights/lanes/line/arms/none is not there"),
                           (("empty",), "the arm empty has neither an executable `run` nor a file under `tree/`"),
                           (("standard", "--jobs", f"{LATER},{SWAP}"), f"no practice job is called {LATER}")):
            with self.subTest(words=words):
                self.assertEqual(self.replay(*words), (1, "", f"FAILED replay: {why}\n"))
        os.chmod(os.path.join(self.lane, "check"), 0o644)
        self.assertEqual(self.replay("standard"), (1, "", "FAILED replay: BASE/app/.flights/lanes/line/check is missing or not executable\n"))


class ReplayRefusalTest(TailorProject, unittest.TestCase):
    def test_a_system_without_bubblewrap_runs_nothing(self):
        self.settle()
        for platform, why in (("linux", "replay needs bubblewrap (`bwrap`), and it is not on PATH"),
                              ("darwin", "replay runs on Linux alone: it needs bubblewrap, and this system has none")):
            with self.subTest(platform=platform), mock.patch.object(sys, "platform", platform), mock.patch("shutil.which", return_value=None):
                self.assertEqual(self.tailor("replay", "line", "standard"), (1, "", f"FAILED replay: {why}\n"))


if sys.platform != "linux":
    del ReplayTest
