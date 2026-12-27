"""Tests for the flights family the plugin ships: each agent, command and skill under its plugin name; the cast's
tiers; the one long-command wait; the lander's and the reviewer's computed review spawn and their kit; critical decisions to main; the
Sonnet foreman carrying the foreman manual whole; the tracer running the tracetree kit from the plugin;
and the codebase map reaching the agents it names."""

import os
import re
import unittest
from pathlib import Path

from codebase_map import hook
from tests import PLUGIN_DIR

PLUGIN = Path(PLUGIN_DIR)
AGENTS = PLUGIN / "agents"
COMMANDS = PLUGIN / "commands"
SKILLS = PLUGIN / "skills"

# Claude Code names a plugin agent `flights:{frontmatter name}`, a command `flights:{file name}` shown as its
# frontmatter name when that already starts with `flights:`, a skill `flights:{folder}`.
AGENT_NAMES = ["foreman", "foreman-sonnet", "kit-writer", "lander", "reviewer", "speccer", "sub-tracer", "toil-judge", "toil-reader",
               "tracer"]
COMMAND_NAMES = {"doctor": "flights:doctor", "spec": "flights:spec", "tailor": "flights:tailor"}
SKILL_NAMES = {"trace-guide": "trace-guide", "tracetree": "tracetree"}

# The frontmatter lines in which the Sonnet foreman differs from the foreman, whole.
SONNET_FOREMAN_LINES = {
    "name": "name: foreman-sonnet\n",
    "description": "description: 'The default builder: builds settled work of any size or module count — the requirements "
                   "are decided and the code, a rule or a finished core has the pattern: ports, renames, conversions, "
                   "fixes whose cause is named. Pass what flights:foreman takes. main chat → here → main chat → "
                   "flights:lander → gitter. Returns DONE or PARTIAL, decisions, files, test lines, outside changes.'\n",
    "model": "model: sonnet\n",
    # It has no SendMessage, so a critical decision leaves in its return.
    "tools": "tools: Read, Write, Edit, Bash, mcp__flights__scout, mcp__flights__wait-4-min, "
             "mcp__handoff-compaction__handoff_compaction, "
             "mcp__handoff-compaction__look_back, mcp__thinking-harder__effort_ask\n",
}
# The one body line that differs, the foreman's and the Sonnet foreman's ending of it.
CRITICAL_ENDING = (", or that others will build on, goes to `SendMessage(to: \"main\")` with the choice you go on with; "
                   "an answer that differs is adopted when it comes.", " is the first of DECISIONS.")
FOREMAN_KEYS = ["name", "description", "model", "effort", "effortControl", "tools", "engines"]
EFFORT_CONTROL = "effortControl:\n  floor: medium\n  ceiling: high\n  parentTag: ignore\n"
FOREMAN_TOOLS = ("tools: Read, Write, Edit, Bash, mcp__flights__scout, mcp__flights__wait-4-min, SendMessage, "
                 "mcp__handoff-compaction__handoff_compaction, mcp__handoff-compaction__look_back, "
                 "mcp__thinking-harder__effort_ask\n")
MARK_CALL = "python3 -I ${CLAUDE_PLUGIN_ROOT}/skills/review/review.py mark {REPORT_PATH}"
PROJECT_HOME_CALL = "python3 -I -B ${CLAUDE_PLUGIN_ROOT}/project_home"
TRACETREE_CALL = "python3 ${CLAUDE_PLUGIN_ROOT}/skills/tracetree/tracetree.py"
EFFORT_ASK = "mcp__thinking-harder__effort_ask"


def parts(path):
    """The frontmatter and the body of a markdown file that opens with a `---` block."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise AssertionError(f"{path}: no frontmatter block")
    _, head, body = text.split("---\n", 2)
    return head, body


def blocks(head):
    """Each top-level frontmatter key, in order, with its whole block: the key's line and its indented lines."""
    out = {}
    key = None
    for line in head.splitlines(keepends=True):
        if line[:1] not in (" ", "\t"):
            key = line.split(":", 1)[0]
            out[key] = ""
        out[key] += line
    return out


def tiers(path):
    return dict(re.findall(r"(?m)^(model|effort): (\S+)$", parts(path)[0]))


def agent(name):
    return AGENTS / f"{name}.md"


def text(name):
    return agent(name).read_text(encoding="utf-8")


class ShippedNamesTest(unittest.TestCase):
    def test_family_under_plugin_names(self):
        self.assertEqual(sorted(p.stem for p in AGENTS.glob("*.md")), AGENT_NAMES, f"{AGENTS}: the agent roster")
        for name in AGENT_NAMES:
            with self.subTest(name):
                self.assertEqual(blocks(parts(agent(name))[0])["name"], f"name: {name}\n", f"{agent(name)}: name")
        self.assertEqual(sorted(p.stem for p in COMMANDS.glob("**/*.md")), sorted(COMMAND_NAMES), f"{COMMANDS}: commands")
        for stem, want in COMMAND_NAMES.items():
            with self.subTest(stem):
                path = COMMANDS / f"{stem}.md"
                self.assertEqual(blocks(parts(path)[0])["name"], f"name: {want}\n", f"{path}: name")
        self.assertEqual(sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md")), sorted(SKILL_NAMES), f"{SKILLS}: skills")
        for folder, want in SKILL_NAMES.items():
            with self.subTest(folder):
                path = SKILLS / folder / "SKILL.md"
                self.assertEqual(blocks(parts(path)[0])["name"], f"name: {want}\n", f"{path}: name")

    def test_map_reaches_shipped_agents(self):
        # Codex has no plugin tools, so its roles keep the map; the Claude types read through `scout` instead.
        want = {"flights-foreman", "flights-foreman-sonnet", "flights-lander"}
        self.assertEqual(hook.MAP_AGENT_TYPES, want)
        shipped = {p.stem for p in (AGENTS.parent / "codex" / "agents").glob("flights-*.toml")}
        self.assertEqual(hook.MAP_AGENT_TYPES - shipped, set(), f"{AGENTS}: a map agent type no agent carries")


class OpenCodeRenderTest(unittest.TestCase):
    def test_every_agent_is_a_subagent_and_only_the_spawning_ones_may_spawn(self):
        rendered = {p.stem: p.read_text(encoding="utf-8").split("\n---\n")[0] for p in
                    (AGENTS.parent / "opencode" / "agents").glob("flights-*.md")}
        self.assertEqual(sorted(f"flights-{p.stem}" for p in AGENTS.glob("*.md")), sorted(rendered))
        self.assertTrue(rendered, f"no render beside {AGENTS}")
        self.assertEqual([], [name for name, front in rendered.items() if "\nmode: subagent\n" not in front])
        self.assertEqual(["flights-lander", "flights-speccer", "flights-sub-tracer", "flights-tracer"],
                         sorted(name for name, front in rendered.items() if "\npermission:\n  task: allow" in front))

    def test_an_agent_that_writes_files_is_not_denied_edit(self):
        # OpenCode's `edit: false` takes its write tool too.
        writers = [p.stem for p in AGENTS.glob("*.md") if re.search(r"^tools:.*\bWrite\b", p.read_text(encoding="utf-8"), re.M)]
        self.assertTrue(writers, f"no agent under {AGENTS} writes")
        renders = AGENTS.parent / "opencode" / "agents"
        self.assertEqual([], [name for name in writers
                              if "\n  edit: false\n" in (renders / f"flights-{name}.md").read_text(encoding="utf-8")])

    def test_no_render_names_what_opencode_would_not_read_as_meant(self):
        renders = list((AGENTS.parent / "opencode").glob("*/flights-*.md"))
        self.assertTrue(renders, f"no render beside {AGENTS}")
        self.assertEqual([], [p.name for p in renders if "/flights:" in p.read_text(encoding="utf-8")])
        commands = [p for p in renders if p.parent.name == "command"]
        self.assertEqual([], [p.name for p in commands if re.search(r"\$\d", p.read_text(encoding="utf-8"))])


class FlightContractsTest(unittest.TestCase):
    def test_cast_tiers(self):
        cast = {
            "foreman": ("opus", "medium"), "foreman-sonnet": ("sonnet", "medium"), "lander": ("sonnet", "medium"),
            "speccer": ("opus", "xhigh"), "reviewer": ("sonnet", "medium"), "kit-writer": ("sonnet", "medium"),
            "tracer": ("sonnet", "high"), "sub-tracer": ("haiku", "low"), "toil-reader": ("sonnet", "medium"),
            "toil-judge": ("opus", "high"),
        }
        self.assertEqual(sorted(cast), AGENT_NAMES, "every shipped agent has its tier")
        for name, (model, effort) in cast.items():
            with self.subTest(name):
                want = {"model": model, **({"effort": effort} if effort else {})}
                self.assertEqual(tiers(agent(name)), want, f"{agent(name)}: tier")

    def test_every_agent_can_ask_its_spawner_for_effort(self):
        # The ask stands once, right after the handoff-compaction tools where the agent has them; an agent with no
        # tools line inherits it. The buttons that move an agent's own effort are on no flights agent.
        for name in AGENT_NAMES:
            with self.subTest(name):
                line = blocks(parts(agent(name))[0]).get("tools")
                if line is None:
                    continue
                tools = line.removeprefix("tools: ").strip().split(", ")
                self.assertEqual([t for t in tools if "effort" in t], [EFFORT_ASK], f"{agent(name)}: the ask alone, once")
                compaction = [i for i, t in enumerate(tools) if t.startswith("mcp__handoff-compaction__")]
                if compaction:
                    self.assertEqual(tools.index(EFFORT_ASK), compaction[-1] + 1, f"{agent(name)}: the ask's place")

    def test_sonnet_foreman_carries_the_foreman_manual(self):
        foreman_head, foreman_body = parts(agent("foreman"))
        sonnet_head, sonnet_body = parts(agent("foreman-sonnet"))
        self.assertEqual(foreman_body.count(CRITICAL_ENDING[0]), 1, f"{agent('foreman')}: the critical decision line")
        self.assertEqual(sonnet_body, foreman_body.replace(*CRITICAL_ENDING),
                         f"{agent('foreman-sonnet')}: the body drifted from {agent('foreman')}")
        foreman, sonnet = blocks(foreman_head), blocks(sonnet_head)
        for name, keys in (("foreman", list(foreman)), ("foreman-sonnet", list(sonnet))):
            # effortControl lets thinking-harder steer it at a failing test run and starts it at its own effort whatever
            # tag the dispatch carries; its tools line is the whole list it may call, with no Agent tool and no effort
            # buttons, only the ask to its parent.
            self.assertEqual(keys, FOREMAN_KEYS, f"{agent(name)}: frontmatter keys")
        for key in FOREMAN_KEYS:
            with self.subTest(key):
                want = SONNET_FOREMAN_LINES.get(key, foreman[key])
                self.assertEqual(sonnet[key], want, f"{agent('foreman-sonnet')}: {key}")
        self.assertEqual(foreman["effortControl"], EFFORT_CONTROL, f"{agent('foreman')}: effortControl")
        self.assertEqual(foreman["tools"], FOREMAN_TOOLS, f"{agent('foreman')}: tools")

    def test_waits_end_before_the_harness_backgrounds_them(self):
        for name in ("foreman", "foreman-sonnet", "lander"):
            with self.subTest(name):
                body = text(name)
                self.assertIn("Wait with `mcp__flights__wait-4-min` and their logs, alone in its message, again while one is "
                              "RUNNING or UNKNOWN; at a run's second UNKNOWN never call it passed from its log: a run passed only when its `{log}.rc` holds 0; with no such file, wait again, and once no process of the run lives report it ended with no exit code; "
                              "without that tool: `timeout 170 bash -c 'until [ -s \"$1\" ]; do sleep 5; done; "
                              "cat \"$1\"; tail -n 15 \"$2\"' _ {log}.rc {log}` (Bash `timeout` 175000).", body,
                              f"{agent(name)}: the tool wait, and a Bash wait ending before the harness backgrounds it")

    def test_lander_and_reviewer_review_through_the_plugin_kit(self):
        kit = Path(MARK_CALL.split()[2].replace("${CLAUDE_PLUGIN_ROOT}", PLUGIN_DIR))
        self.assertTrue(kit.is_file(), f"{kit}: the review kit ships")
        for name, tools in (("lander", "tools: Read, Write, Edit, Bash, Agent, mcp__flights__review, mcp__flights__wait-4-min, "),
                            ("reviewer", "tools: Read, Write, Bash, mcp__flights__review, ")):
            with self.subTest(name):
                head, body = parts(agent(name))
                self.assertEqual(blocks(head)["tools"], tools + "mcp__handoff-compaction__handoff_compaction, "
                                 "mcp__handoff-compaction__look_back, mcp__thinking-harder__effort_ask\n", f"{agent(name)}: tools")
                self.assertIn(MARK_CALL, body, f"{agent(name)}: the judgment goes through the plugin's kit")
                self.assertNotRegex(body, r"/(Users|home)/", f"{agent(name)}: no machine-absolute path")

    def test_lander_report_lives_in_the_flight_directory(self):
        self.assertIn("- REPORT_PATH (optional): default `review.md` in the folder that `" + PROJECT_HOME_CALL
                      + " {WORKTREE} flights/{flight}` makes in the main checkout and prints, ", text("lander"),
                      f"{agent('lander')}: the review defaults into the flight directory")

    def test_prompts_make_the_flight_and_doctor_folders_through_the_project_home(self):
        for path, part in ((agent("speccer"), "flights/{flight}"), (COMMANDS / "spec.md", "flights/{flight}"),
                           (COMMANDS / "doctor.md", "doctor")):
            with self.subTest(path.name):
                self.assertIn(f"`{PROJECT_HOME_CALL} {{the checkout}} {part}`", path.read_text(encoding="utf-8"),
                              f"{path}: its folder comes from the project home")
        for path in sorted([*AGENTS.glob("*.md"), *COMMANDS.glob("*.md"), *(PLUGIN / "rules").glob("*.md")]):
            with self.subTest(path.name):
                self.assertNotRegex(path.read_text(encoding="utf-8"),
                                    r"state/pfm/flights|/tmp/\{project\}/doctor|\.professor/flights",
                                    f"{path}: a folder flights no longer writes")

    def test_tracer_runs_the_plugin_kit(self):
        kit = Path(TRACETREE_CALL.split()[1].replace("${CLAUDE_PLUGIN_ROOT}", PLUGIN_DIR))
        self.assertTrue(kit.is_file(), f"{kit}: the tracetree kit ships")
        for path in (agent("tracer"), agent("sub-tracer"), SKILLS / "tracetree" / "SKILL.md", SKILLS / "trace-guide" / "SKILL.md"):
            with self.subTest(path.name):
                body = path.read_text(encoding="utf-8")
                self.assertIn(TRACETREE_CALL, body, f"{path}: the kit runs from the plugin")
                self.assertNotRegex(body, r"\$HOME/\.claude|/(Users|home)/", f"{path}: no path outside the plugin")
        self.assertIn('subagent_type: "flights:sub-tracer"', text("tracer"), f"{agent('tracer')}: spawns flights:sub-tracer")
        self.assertIn('subagent_type: "flights:sub-tracer"', text("sub-tracer"), f"{agent('sub-tracer')}: splits to flights:sub-tracer")
        for path in (agent("sub-tracer"), SKILLS / "tracetree" / "SKILL.md"):
            with self.subTest(path.name):
                self.assertIn("include: [flights:tracer, flights:sub-tracer]", parts(path)[0], f"{path}: visible to the tracers alone")
        # Every spawn of a shipped agent, in any agent or command, names it by its plugin name.
        spawns = [(path.name, name) for path in sorted([*AGENTS.glob("*.md"), *COMMANDS.glob("*.md")])
                  for name in re.findall(r'subagent_type: "?([\w:-]+)', path.read_text(encoding="utf-8"))]
        self.assertIn(("speccer.md", "flights:tracer"), spawns, "the speccer spawns the tracer")
        self.assertEqual([spawn for spawn in spawns if spawn[1] in AGENT_NAMES], [], "a shipped agent spawned by a bare name")

    def test_critical_decisions_go_to_main(self):
        body = text("foreman")
        self.assertIn("never ask. A choice whose error costs data, privacy, money or security", body, f"{agent('foreman')}: decides")
        self.assertIn('SendMessage(to: "main")', body, f"{agent('foreman')}: a critical decision goes to main")
        self.assertIn("Decide what is open and never ask; ", text("lander"), f"{agent('lander')}: decides, never asks")


if __name__ == "__main__":
    unittest.main()
