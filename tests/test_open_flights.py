"""Tests for the `open-flights` tool: its description and its worktree listing through the package the tool runs, over
throwaway repositories and real git; and the hooks module itself, run by node against a stand-in for Claude Code's
engine that runs the real processes."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests import PLUGIN_DIR

if PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)
from codebase_map.command import Unavailable  # noqa: E402
from open_flights import description, worktrees  # noqa: E402

ENTRY = os.path.join(PLUGIN_DIR, "open_flights")
NONE_OPEN = "No open worktree: the repository has no linked worktree."

# Loads hooks/flights.ts as Claude Code does, starts a session, then answers each ask read from stdin.
HARNESS = """
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
const { root, cwd, refuse, unbound, offers, calls } = JSON.parse(readFileSync(0, 'utf8'));
const registered = [], commands = [], logged = [], hooks = [];
let bound = !unbound;
const needsSession = (noun) => { if (!bound) throw new Error(`$.${noun}.register is not available in this mode: no session is bound in this process`); };
const $ = {
  plugin: { root },
  process: {
    run: async (argv, options = {}) => {
      if (argv[4] === 'log') { logged.push(argv.slice(5)); return { exitCode: 0, stdout: '', stderr: '' }; }
      const ran = spawnSync(argv[0], argv.slice(1), { cwd: options.cwd, encoding: 'utf8' });
      return { exitCode: ran.status, stdout: ran.stdout, stderr: ran.stderr };
    },
  },
  tool: { register: async (tool) => { needsSession('tool'); if (tool.name === refuse) throw new Error('name taken'); registered.push(tool); } },
  command: { register: async (command) => { needsSession('command'); commands.push(command.name); } },
  ui: { log: () => {}, register: async () => {}, invalidate: () => {} },
  session: { cwd: async () => cwd, info: async () => ({}), id: async () => 's' },
};
const { register } = await import(`${root}/hooks/flights.ts`);
register((name, filter, hook) => { hooks.push({ name, tool: hook ? filter.tool : undefined, hook: hook ?? filter }); return { catch: () => {} }; });
const next = async () => ({ isOffered: true });
next.signal = new AbortController().signal;
for (const h of hooks.filter((h) => h.name === 'session.start')) await h.hook($, {}, next);
const atStart = [registered.length, commands.length];
bound = true;
if (unbound) for (let i = 0; i < 2; i++) for (const h of hooks.filter((h) => h.name === 'prompt.submit')) await h.hook($, {}, next);
const on = (name) => hooks.find((h) => h.name === name && h.tool === 'mcp__flights__open-flights').hook;
const offered = [], results = [];
for (const e of offers) offered.push((await on('tool.offer')($, e, next)).isOffered);
for (const e of calls) results.push(await on('tool.run')($, e, next));
await new Promise((done) => setImmediate(done));
console.log(JSON.stringify({ registered, commands, atStart, logged, offered, results }));
"""


# The persona, word for word as the user gave it.
PERSONA = ("You are a lazy senior developer. The best code is the code ne"
           "ver written. You solve the whole problem with the least new code. End your reply with one"
           " or two lines: what you skipped or did not check, and any risk the user must know.")


def rule_body(plugin=PLUGIN_DIR):
    with open(os.path.join(plugin, "rules", "life-cycle.md"), encoding="utf-8") as f:
        text = f.read()
    if text.startswith("---\n"):
        text = text.split("\n---\n", 1)[1]
    return text.strip()


class Case(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="flights-open-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": os.path.join(self.root, "home"),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com",
                    "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com"}
        os.makedirs(self.env["HOME"])

    def plugin(self, rule, persona="Persona.\n"):
        """A copy of the shipped package and hooks beside a rule and a persona of this test's own; None leaves one out."""
        root = tempfile.mkdtemp(prefix="plugin-", dir=self.root)
        for folder in ("open_flights", "codebase_map", "hooks"):
            shutil.copytree(os.path.join(PLUGIN_DIR, folder), os.path.join(root, folder))
        if rule is not None:
            os.makedirs(os.path.join(root, "rules"))
            with open(os.path.join(root, "rules", "life-cycle.md"), "w", encoding="utf-8") as out:
                out.write(rule)
        if persona is not None:
            self.write(os.path.join(root, "agent-rules", "persona.md"), persona)
        return root

    def write(self, path, text="x\n"):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as out:
            out.write(text)


class DescriptionTest(Case):
    def describe(self, plugin):
        done = subprocess.run([sys.executable, "-I", "-B", os.path.join(plugin, "open_flights"), "describe"],
                              env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def test_the_shipped_description_is_the_persona_the_rule_then_what_a_call_does_and_is_not_cut(self):
        told = self.describe(PLUGIN_DIR)
        self.assertEqual({"description": f"{PERSONA}\n\n{rule_body()}\n\n{description.CALL}", "fault": None,
                          "personaFault": None}, told)
        with open(os.path.join(PLUGIN_DIR, "agent-rules", "persona.md"), "rb") as f:
            self.assertEqual(PERSONA.encode() + b"\n", f.read())
        size = description.length(told["description"])
        self.assertLess(size, 4096, f"the open-flights description is {size} characters, {size - 4095} too many:"
                                    f" shorten {PLUGIN_DIR}/rules/life-cycle.md")

    def test_the_rule_is_read_from_disk_less_its_frontmatter_and_is_the_same_from_every_folder(self):
        rule = "---\nvisible-to:\n  include: [main]\n---\n\n# A rule\n\nBody → here.\n"
        want = {"description": f"Persona.\n\n# A rule\n\nBody → here.\n\n{description.CALL}", "fault": None, "personaFault": None}
        self.assertEqual([want, want], [self.describe(self.plugin(rule)), self.describe(self.plugin(rule))])

    def test_a_rule_that_cannot_be_read_or_is_empty_leaves_the_call_paragraph_and_says_why(self):
        for name, rule, why in (("missing", None, "cannot be read: No such file or directory"), ("empty", "", "is empty"),
                                ("only frontmatter", "---\na: b\n---\n", "is empty"), ("blank", " \n\n", "is empty")):
            with self.subTest(name):
                plugin = self.plugin(rule)
                self.assertEqual({"description": f"Persona.\n\n{description.CALL}", "personaFault": None,
                                  "fault": f"{plugin}/rules/life-cycle.md {why}"}, self.describe(plugin))

    def test_a_persona_that_cannot_be_read_or_is_empty_still_gives_the_rule_and_says_why(self):
        for name, persona, why in (("missing", None, "cannot be read: No such file or directory"), ("empty", "", "is empty"),
                                   ("blank", " \n", "is empty")):
            with self.subTest(name):
                plugin = self.plugin("# A rule\n", persona)
                self.assertEqual({"description": f"# A rule\n\n{description.CALL}", "fault": None,
                                  "personaFault": f"{plugin}/agent-rules/persona.md {why}"}, self.describe(plugin))

    def test_length_counts_as_claude_code_does(self):
        self.assertEqual(4, description.length("a→\U0001F600"))


class ListingTest(Case):
    def setUp(self):
        super().setUp()
        self.repo = os.path.join(self.root, "repo")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.commit(self.repo, "a")

    def git(self, *args, cwd=None):
        done = subprocess.run(["git", "-c", "protocol.file.allow=always", *args], cwd=cwd or self.repo, env=self.env,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        return done.stdout

    def commit(self, cwd, name):
        self.write(os.path.join(cwd, name), f"{name}\n")
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "-m", name, cwd=cwd)

    def tree(self, name, *args):
        path = os.path.join(self.root, name)
        self.git("worktree", "add", "-q", *args, path)
        return path

    def listing(self, *args):
        done = subprocess.run([sys.executable, "-I", "-B", ENTRY, "list", *(args or (self.repo,))], env=self.env,
                              capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout, done.stderr

    def test_no_linked_worktree_is_said_plainly(self):
        self.assertEqual((0, NONE_OPEN + "\n", ""), self.listing())

    def test_each_linked_worktree_with_its_branch_distance_files_lock_and_age(self):
        one = self.tree("one", "-b", "work")
        detached = self.tree("two", "--detach")
        gone = self.tree("gone", "-b", "lost")
        self.commit(one, "b")
        self.commit(one, "c")
        self.commit(self.repo, "d")
        self.write(os.path.join(one, "a"), "changed\n")
        self.write(os.path.join(one, "new", "one"))
        self.write(os.path.join(one, "new", "two"))
        self.git("mv", "b", "b2", cwd=one)
        self.git("worktree", "lock", "--reason", "keep: the user\nasked", detached)
        shutil.rmtree(gone)
        head = self.git("rev-parse", "HEAD", cwd=detached).strip()[:8]
        want = (f"{gone} | branch lost | ahead 0, behind 1 | folder missing, uncommitted unknown | last commit 0m ago\n"
                f"{one} | branch work | ahead 2, behind 1 | uncommitted 4 | last commit 0m ago\n"
                f"{detached} | detached at {head} | ahead 0, behind 1 | uncommitted 0 | locked: keep: the user asked"
                " | last commit 0m ago\n")
        os.utime(os.path.join(detached, "a"), (1, 1))  # a stale stat makes `git status` want to rewrite the index
        index = os.path.join(self.repo, ".git", "worktrees", "two", "index")
        with open(index, "rb") as f:
            before = f.read()
        code, out, err = self.listing()
        self.assertEqual((0, "", sorted(want.splitlines())), (code, err, sorted(out.splitlines())))
        with open(index, "rb") as f:
            self.assertEqual(before, f.read(), "the listing rewrote the index: " + index)
        # The repository holding the path: a folder or a file inside a linked worktree, or a path relative to the base.
        for args in ((os.path.join(one, "new"),), (os.path.join(one, "a"),), (self.root, "repo")):
            with self.subTest(args):
                self.assertEqual(out, self.listing(*args)[1])

    def test_an_old_commit_reads_in_days_and_a_bare_lock_is_said(self):
        self.env["GIT_COMMITTER_DATE"] = "@1000000000 +0000"
        old = self.tree("old", "-b", "old")
        self.commit(old, "b")
        self.git("worktree", "lock", old)
        line = self.listing()[1].strip()
        self.assertRegex(line, r"\| locked, no reason given \| last commit \d{4,}d ago$")

    def test_files_in_submodules_are_counted_though_the_repository_ignores_them(self):
        inner = os.path.join(self.root, "inner")
        os.makedirs(inner)
        self.git("init", "-q", "-b", "main", cwd=inner)
        self.commit(inner, "f")
        self.git("submodule", "add", "-q", inner, "sub")
        self.git("config", "-f", ".gitmodules", "submodule.sub.ignore", "all")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "sub")
        tree = self.tree("one", "-b", "work")
        self.git("submodule", "update", "--init", "-q", cwd=tree)
        sub = os.path.join(tree, "sub")
        for name, step, want in (("clean", lambda: None, 0),
                                 ("two files in it", lambda: [self.write(os.path.join(sub, n)) for n in ("f", "g")], 2),
                                 ("and one beside it", lambda: self.write(os.path.join(tree, "h")), 3),
                                 ("its commit moved too", lambda: (self.git("add", "g", cwd=sub),
                                                                   self.git("commit", "-q", "-m", "g", cwd=sub)), 3),
                                 ("only its commit", lambda: self.git("checkout", "-q", "f", cwd=sub), 2)):
            with self.subTest(name):
                step()
                self.assertIn(f"| uncommitted {want} |", self.listing()[1])

    def test_a_tree_removed_while_it_is_read_is_marked_missing_not_a_failed_listing(self):
        tree = self.tree("one", "-b", "work")
        record = {"worktree": tree, "HEAD": self.git("rev-parse", "HEAD").strip(), "branch": "refs/heads/work"}

        def removed(path, env):
            shutil.rmtree(path)
            raise Unavailable(f"the directory {path} does not exist")

        with mock.patch.object(worktrees, "uncommitted", removed):
            line = worktrees.line(record, record["HEAD"], self.repo, self.env, 0.0)
        self.assertEqual(f"{tree} | branch work | ahead 0, behind 0 | folder missing, uncommitted unknown | last commit"
                         " 0m ago", line)

    def test_a_git_failure_is_an_error_naming_the_command_never_an_empty_list(self):
        bare = os.path.join(self.root, "bare")
        self.git("init", "-q", "--bare", bare)
        plain = os.path.join(self.root, "plain")
        os.makedirs(plain)
        self.env["GIT_CEILING_DIRECTORIES"] = self.root
        for name, path, said in (
                ("no repository", plain, "git worktree list failed (exit 128): fatal: not a git repository (or any of the"
                                         " parent directories): .git\n"),
                ("no folder", plain + "/nope", f"the directory {plain}/nope does not exist\n")):
            with self.subTest(name):
                self.assertEqual((1, "", said), self.listing(path))
        broken = self.tree("broken", "-b", "broken")
        self.write(os.path.join(self.repo, ".git", "worktrees", "broken", "index"), "no index")
        code, out, err = self.listing()
        self.assertEqual((1, ""), (code, out), broken)
        self.assertTrue(err.startswith("git status --porcelain=v2 failed (exit 128): "), err)


class HooksModuleTest(Case):
    """The hooks module in node, which runs TypeScript as written."""

    def session(self, plugin=PLUGIN_DIR, offers=(), calls=(), cwd=None, refuse=None, unbound=False):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is not on PATH: the hooks module cannot be run")
        ask = {"root": plugin, "cwd": cwd or self.root, "refuse": refuse, "unbound": unbound, "offers": list(offers), "calls": list(calls)}
        done = subprocess.run([node, "--input-type=module", "-e", HARNESS], input=json.dumps(ask), env=self.env,
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def test_the_session_registers_the_tool_beside_the_others_with_the_rule_as_its_description(self):
        said = self.session()
        self.assertEqual(["open-flights", "review", "scout", "wait-4-min"],
                         sorted(tool["name"] for tool in said["registered"]))
        tool = next(t for t in said["registered"] if t["name"] == "open-flights")
        self.assertEqual((f"{PERSONA}\n\n{rule_body()}\n\n{description.CALL}", False, ["repo"], []),
                         (tool["description"], tool["isDeferred"], list(tool["inputSchema"]["properties"]), said["logged"]))

    def test_an_unreadable_rule_still_registers_the_tool_and_logs_an_error(self):
        plugin = self.plugin(None)
        said = self.session(plugin)
        told = (f"Persona.\n\n{description.CALL}\n\nThe build-and-land rule could not be loaded ({plugin}/rules/life-cycle.md"
                " cannot be read: No such file or directory): tell the user.")
        self.assertEqual([told], [t["description"] for t in said["registered"] if t["name"] == "open-flights"])
        self.assertEqual([["error", "open-flights-rule-unread",
                           "the open-flights tool is offered without the build-and-land rule: "
                           f"{plugin}/rules/life-cycle.md cannot be read: No such file or directory"]], said["logged"])

    def test_an_unreadable_persona_still_registers_the_rule_and_logs_an_error(self):
        plugin = self.plugin("# A rule\n", None)
        said = self.session(plugin)
        why = f"{plugin}/agent-rules/persona.md cannot be read: No such file or directory"
        told = f"The persona could not be loaded ({why}): tell the user.\n\n# A rule\n\n{description.CALL}"
        self.assertEqual([told], [t["description"] for t in said["registered"] if t["name"] == "open-flights"])
        self.assertEqual([["error", "open-flights-persona-unread",
                           f"the open-flights tool is offered without the persona: {why}"]], said["logged"])

    def test_a_package_that_cannot_run_says_both_the_persona_and_the_rule_are_missing(self):
        plugin = self.plugin("# A rule\n")
        self.write(os.path.join(plugin, "open_flights", "__main__.py"), "raise SystemExit('boom')\n")
        said = self.session(plugin)
        told = ("The persona could not be loaded (boom): tell the user.\n\nLists the open worktrees of a repository."
                "\n\nThe build-and-land rule could not be loaded (boom): tell the user.")
        self.assertEqual([told], [t["description"] for t in said["registered"] if t["name"] == "open-flights"])
        self.assertEqual(["open-flights-rule-unread", "open-flights-persona-unread"], [row[1] for row in said["logged"]])

    def test_a_refused_registration_is_logged(self):
        said = self.session(refuse="open-flights")
        self.assertEqual([["error", "open-flights-tool-refused", "Claude Code refused the open-flights tool: name taken;"
                           " the chat has no build-and-land rule"]], said["logged"])

    def test_a_start_with_no_session_bound_offers_everything_at_the_next_prompt_and_says_so_once(self):
        said = self.session(unbound=True)
        self.assertEqual(([0, 0], ["flights"]), (said["atStart"], said["commands"]))
        self.assertEqual(["open-flights", "review", "scout", "wait-4-min"],
                         sorted(tool["name"] for tool in said["registered"]))
        self.assertEqual([["warning", "registration-waits", "no session is bound yet (the chat is starting or leaving):"
                           " /flights and the tools are offered at the next prompt"]], said["logged"])

    def test_only_the_main_chat_and_the_speccer_are_offered_it(self):
        rows = [({}, True), ({"agentId": "a1", "subagentType": "flights:speccer"}, True),
                ({"agentId": "a1", "subagentType": "flights:foreman"}, False),
                ({"agentId": "a1", "subagentType": "flights:foreman-sonnet"}, False),
                ({"agentId": "a1", "subagentType": "flights:lander"}, False),
                ({"agentId": "a1", "subagentType": "speccer"}, False), ({"agentId": "a1"}, False)]
        self.assertEqual([want for _, want in rows], self.session(offers=[e for e, _ in rows])["offered"])

    def test_a_call_lists_the_working_directorys_repository_or_names_the_failure(self):
        repo = os.path.join(self.root, "repo")
        subprocess.run(["git", "init", "-q", repo], env=self.env, check=True, timeout=30)
        said = self.session(cwd=repo, calls=[{}, {"repo": "."}, {"repo": "nope"}, {"repo": 7}])
        failed = lambda why: {"result": f"OPEN FLIGHTS FAILED: {why}", "isError": True}
        self.assertEqual([{"result": NONE_OPEN}, {"result": NONE_OPEN},
                          failed(f"the directory {repo}/nope does not exist"), failed("`repo` must be a path")],
                         said["results"])
        self.assertEqual(["open-flights-failed", "open-flights-failed"], [row[1] for row in said["logged"]])


if __name__ == "__main__":
    unittest.main()
