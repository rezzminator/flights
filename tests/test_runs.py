"""skills/runs.py: the review and scout tools' old run folders and seen records removed, and both tools' hooks starting it."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests import PLUGIN_DIR

RUNS = os.path.join(PLUGIN_DIR, "skills", "runs.py")
OLD, YOUNG = 24 * 3600 + 60, 24 * 3600 - 60
STAMP = "1797968688146"

# Loads hooks/review.ts and hooks/scout.ts and calls each tool once, its removal hanging for ever, then failing.
HARNESS = """
const root = process.argv[1];
const tools = { review: (await import(`${root}/hooks/review.ts`)).registerReview, scout: (await import(`${root}/hooks/scout.ts`)).registerScout };
const out = [];
for (const [name, register] of Object.entries(tools)) for (const mode of ['hangs', 'fails']) {
  const handlers = {}, ran = [], logged = [];
  register((event, _filter, handler) => { handlers[event] = handler; });
  const $ = { plugin: { root }, session: { id: async () => 's1' }, clock: { now: async () => 1 }, ui: { log() {} }, process: { run: async (argv) => {
    if (argv[3].endsWith('/skills/runs.py')) { ran.push(argv.slice(4)); if (mode === 'hangs') return new Promise(() => {}); return { exitCode: 1, stdout: '', stderr: 'boom' }; }
    logged.push(argv.slice(5, 7).join(' '));
    return { exitCode: 0, stdout: '', stderr: '' };
  } } };
  const said = await handlers['tool.run']($, {}, { signal: new AbortController().signal });
  await new Promise((done) => setImmediate(done));
  out.push({ name, mode, ran, answered: said.result.split(':')[0], pruneRows: logged.filter((row) => row.includes('prune')) });
}
console.log(JSON.stringify(out));
"""


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.root = os.path.join(self.folder, "flights-scout")
        self.outside = os.path.join(self.folder, "outside")
        os.makedirs(self.root)
        self.file(os.path.join(self.outside, "kept.txt"), OLD)
        self.age(self.outside, OLD)

    def age(self, path, seconds):
        then = time.time() - seconds
        os.utime(path, (then, then), follow_symlinks=False)

    def file(self, path, seconds):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("x")
        self.age(path, seconds)

    def run_folder(self, name, seconds, root=None):
        path = os.path.join(root or self.root, name)
        self.file(os.path.join(path, "answers", "a.txt"), seconds)
        self.age(path, seconds)
        return path

    def command(self, root):
        env = {**os.environ, "HOME": self.folder, "PLUGIN_LOG_DIR": os.path.join(self.folder, "logs")}
        return {"args": [sys.executable, "-I", "-B", RUNS, root, "s1"], "env": env}

    def prune(self, root=None):
        done = subprocess.run(**self.command(root or self.root), capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def rows(self, level):
        try:
            with open(os.path.join(self.folder, "logs", "flights", level + ".jsonl"), encoding="utf-8") as handle:
                return [json.loads(line) for line in handle]
        except FileNotFoundError:
            return []

    def counts(self):
        return [{key: row["detail"][key] for key in ("outcome", "removed", "kept", "failed")} for row in self.rows("info")]


class PruneTest(Case):
    def test_what_is_older_than_a_day_goes_and_everything_else_stays(self):
        self.run_folder(f"tree-{STAMP}-y3ocpn", OLD)
        self.run_folder(f"admin-csv-export-{STAMP}", OLD)  # the name of a run made before the random ending
        self.run_folder(f"tree-{STAMP}-young1", YOUNG)
        self.run_folder("notes", OLD)  # no run of ours
        self.file(os.path.join(self.root, f"file-{STAMP}-abc"), OLD)  # a file where only folders are runs
        os.symlink(self.outside, os.path.join(self.root, f"link-{STAMP}-abc"))
        self.age(os.path.join(self.root, f"link-{STAMP}-abc"), OLD)
        inner = self.run_folder(f"inner-{STAMP}-abc", OLD)
        os.symlink(self.outside, os.path.join(inner, "out"))
        self.age(inner, OLD)
        seen = os.path.join(self.root, "seen")
        self.file(os.path.join(seen, "old.json"), OLD)
        self.file(os.path.join(seen, "young.json"), YOUNG)
        os.symlink(os.path.join(self.outside, "kept.txt"), os.path.join(seen, "link.json"))
        self.age(os.path.join(seen, "link.json"), OLD)
        self.age(seen, OLD)
        self.prune()
        self.assertEqual(sorted(os.listdir(self.root)),
                         [f"file-{STAMP}-abc", f"link-{STAMP}-abc", "notes", "seen", f"tree-{STAMP}-young1"])
        self.assertEqual(sorted(os.listdir(seen)), ["link.json", "young.json"])
        self.assertEqual(os.listdir(self.outside), ["kept.txt"])
        self.assertEqual(self.counts(), [{"outcome": "done", "removed": 4, "kept": 2, "failed": 0}])
        self.assertEqual(self.rows("info")[0]["session"], "s1")
        self.assertEqual(self.rows("warnings"), [])

    def test_no_folder_and_an_empty_one_are_nothing_to_do(self):
        self.prune()
        self.prune(os.path.join(self.folder, "never-made"))
        self.assertEqual(self.counts(), [{"outcome": "nothing", "removed": 0, "kept": 0, "failed": 0}] * 2)
        self.assertEqual(self.rows("warnings"), [])

    def test_a_folder_that_is_a_link_is_not_followed(self):
        self.run_folder(f"tree-{STAMP}-abc", OLD, self.outside)
        link = os.path.join(self.folder, "linked")
        os.symlink(self.outside, link)
        self.prune(link)
        self.assertEqual(sorted(os.listdir(self.outside)), ["kept.txt", f"tree-{STAMP}-abc"])
        self.assertEqual([row["event"] for row in self.rows("warnings")], ["run-prune-failed"])

    @unittest.skipIf(os.getuid() == 0, "root removes what a mode forbids")
    def test_an_unremovable_folder_is_logged_and_the_rest_still_go(self):
        stuck = self.run_folder(f"stuck-{STAMP}-abc", OLD)
        os.chmod(os.path.join(stuck, "answers"), 0o500)
        self.addCleanup(os.chmod, os.path.join(stuck, "answers"), 0o700)
        self.run_folder(f"other-{STAMP}-abc", OLD)
        self.prune()
        self.assertEqual(os.listdir(self.root), [f"stuck-{STAMP}-abc"])
        self.assertEqual(self.counts(), [{"outcome": "failed", "removed": 1, "kept": 0, "failed": 1}])
        [row] = self.rows("warnings")
        self.assertEqual((row["event"], row["detail"]["cause"]), ("run-prune-failed", "PermissionError"))
        self.assertIn(stuck, row["msg"])

    def test_calls_cleaning_at_once_do_no_harm(self):
        for n in range(150):
            self.run_folder(f"tree{n}-{STAMP}-abc", OLD)
            self.file(os.path.join(self.root, "seen", f"{n}.json"), OLD)
        calls = [subprocess.Popen(**self.command(self.root), stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(4)]
        said = [(call.communicate(timeout=60)[1], call.returncode) for call in calls]
        self.assertEqual(said, [(b"", 0)] * 4)
        self.assertEqual((os.listdir(self.root), os.listdir(os.path.join(self.root, "seen"))), (["seen"], []))
        self.assertEqual((len(self.rows("info")), self.rows("warnings")), (4, []))


class HooksTest(unittest.TestCase):
    def test_each_tool_starts_the_removal_of_its_own_folder_and_waits_for_none(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is not on PATH: the hooks modules cannot be run")
        done = subprocess.run([node, "--input-type=module", "-e", HARNESS, PLUGIN_DIR], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        got = [(row["name"], row["mode"], row["ran"], row["answered"], row["pruneRows"]) for row in json.loads(done.stdout)]
        self.assertEqual(got, [
            ("review", "hangs", [["/tmp/flights-review", "s1"]], "REVIEW FAILED", []),
            ("review", "fails", [["/tmp/flights-review", "s1"]], "REVIEW FAILED", ["warning run-prune-failed"]),
            ("scout", "hangs", [["/tmp/flights-scout", "s1"]], "SCOUT FAILED", []),
            ("scout", "fails", [["/tmp/flights-scout", "s1"]], "SCOUT FAILED", ["warning run-prune-failed"]),
        ])


if __name__ == "__main__":
    unittest.main()
