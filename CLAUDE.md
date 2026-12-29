# flights — a Claude Code, Codex and OpenCode plugin: the flights agent family that builds and lands work, the tools it reads code with in Claude Code, the language kits that say how each language is read, and a codebase map, ponytail's symbol map ported (one line per source folder naming its exported functions, classes and types, within 2,000 characters; a linked worktree's lists only the folders it changed), injected in Claude Code and Codex into the main chat at its start and, in Codex, into the flights builder roles

Every user installs from `main`: a map that silently goes missing leaves an agent writing a second copy of code that exists.

Where Vocabulary, Runtime or On demand disagrees with the code on a path, command or convention, follow the code and name each mismatch in your reply; `# Rules` binds regardless.

# Vocabulary

- spec: the plugin's promised behaviour · `README.md`
- installable plugin: the folder the install copies whole, Claude Code's and Codex's alike · `plugins/flights/`
- Codex manifest: what Codex reads instead of `plugins/flights/.claude-plugin/plugin.json`: no commands, skills from `plugins/flights/skills/` and `plugins/flights/codex/skills/`, the Codex hooks · `plugins/flights/.codex-plugin/plugin.json`
- marketplace: this repository's listings of its one plugin: Claude Code's named `flights`, Codex's named `professor`, since Codex refuses to upgrade a renamed marketplace · `.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json`
- flights family: the `flights:*` agents, the `/flights:{spec|doctor|tailor}` commands and the `flights:{tracetree|trace-guide}` skills · `plugins/flights/agents/`, `plugins/flights/commands/`, `plugins/flights/skills/`
- life-cycle rule: how work is built and landed, in Claude Code in `open-flights`' description, on Codex the `SessionStart` hook's context, on OpenCode an instructions file `opencode_setup` places, on both left out where engine-sync delivers it · `plugins/flights/rules/life-cycle.md`
- persona: ponytail's words, verbatim, never reworded; ahead of the code rule in the definitions of the two foremen and the lander, and ahead of the life-cycle rule in the main chat; where engine-sync delivers that rule, flights still gives the persona, which then stands apart from it · `plugins/flights/agent-rules/persona.md` · copied in by `scripts/agent-rules.py`
- code rule: how code is written, what it records about itself, how tests are written; verbatim at the end of the two foremen's and the lander's definitions, no other loop's · `plugins/flights/agent-rules/code.md` · copied in by `scripts/agent-rules.py`
- open-flights: the tool whose description is the persona, the life-cycle rule, then what a call does; a call lists a repository's open worktrees; only the main chat and `flights:speccer` are offered it · `plugins/flights/open_flights/`, `plugins/flights/hooks/open-flights.ts`
- link cleanup: the package removing the `flights-{stem}.md` symlinks to a `rules/{stem}.md` that earlier versions left in `{config}/rules/` (`{config}` = `$CLAUDE_CONFIG_DIR`, else `~/.claude`), never another link, file or folder of that name · `plugins/flights/link_cleanup/`
- hooks: the `SessionStart` and `SubagentStart` command hooks, both running the map package; `SessionStart` runs the link cleanup and the anonymous install count (`install_ping`) too, and says when Claude Code is older than the plugin needs (`old-claude-code.sh`), `SubagentStart` the project tools (`project_tools hook`) for the builders and the lander; the map package answers a Claude Code sub-agent with nothing · `plugins/flights/hooks/hooks.json`
- hooks module: the one module Claude Code takes from the plugin, registering `/flights`, `open-flights` and the reading tools · `plugins/flights/hooks/flights.ts`
- reading tools: Claude Code only — `scout`, a builder's opening read; `review`, a whole change read and its defects returned; `wait-4-min`, a wait for background commands; `ask.ts` holds what `scout` and `review` share, `show` is `scout`'s model-free print · `plugins/flights/hooks/{scout|review|wait-4-min|ask}.ts`, Python kits `plugins/flights/skills/{review|scout|show|wait-4-min}/`
- Codex hooks: what Codex reads instead of the hooks, run with `PLUGIN_ROOT` set: the map package at `SessionStart` and `SubagentStart`, `codex_setup` at `SessionStart`, `project_tools hook` at `SubagentStart` · `plugins/flights/codex/hooks.json`
- Codex render: a Codex role per agent and a Codex skill per command, never edited by hand · `plugins/flights/codex/agents/flights-{agent}.toml`, `plugins/flights/codex/skills/{command}/SKILL.md` · generated from `plugins/flights/agents/` and `plugins/flights/commands/` by `scripts/codex-render.sh` (engine-sync)
- OpenCode render: an OpenCode agent per agent and a command per command and skill, never edited by hand · `plugins/flights/opencode/agents/flights-{agent}.md`, `plugins/flights/opencode/command/flights-{name}.md` · generated from `plugins/flights/agents/`, `plugins/flights/commands/` and `plugins/flights/skills/` by `scripts/opencode-render.sh` (engine-sync); placed, updated and removed by `plugins/flights/opencode_setup`
- codex_setup: the Codex-only `SessionStart` package: installs the Codex render's roles into `$CODEX_HOME/agents` (else `~/.codex/agents`), owning only a role headed `# managed-by: flights`, and gives as session context the persona, then the life-cycle rule where the Codex home's `AGENTS.md` lacks it; without `PLUGIN_ROOT`, which Claude Code never sets, it does nothing · `plugins/flights/codex_setup/`
- flights panel: the `/flights` full-screen panel listing every past flight on the machine, newest first, with its price (agents exact, main-chat share estimated), Enter for one flight's agents · `plugins/flights/flight_log/` (stdlib Python scan, pricing table `price.py`, views), `plugins/flights/hooks/flights-panel.ts`, `plugins/flights/hooks/flights-panel-surface.ts`
- map package: the codebase map, stdlib-only Python; `__init__.py`'s menu names every other file · `plugins/flights/codebase_map/__init__.py`
- map agent types: the sub-agent types that receive the map, the one list, Codex spellings alone (`flights-foreman`, `flights-foreman-sonnet`, `flights-lander`) · `plugins/flights/codebase_map/hook.py` (`MAP_AGENT_TYPES`)
- unavailable line: `Codebase map unavailable: {reason}`, what a loop receives when the map cannot be built · `plugins/flights/codebase_map/command.py` (`UNAVAILABLE`)
- language kit: what flights knows of one language, a JSON data file: how its definitions start and end, which files are tests or generated; `general.json` reads a language without one · `plugins/flights/language_kit/kits/{language}.json`
- project home: the one folder for everything flights makes for a project, `{main checkout}/.professor/.flights/` where the main checkout has a `.professor` folder, else `{main checkout}/.flights/`; `kit`, `run` and `tools` are tracked, so a worktree carries its branch's own; `flights/{flight}/` (`requirements.md`, `spec.md`, `review.md`), `doctor`, `study` and `state` are ignored and the main checkout's alone; every package and prompt gets its path from here · `plugins/flights/project_home/`
- project kit: a language kit a repository brings, written by `flights:kit-writer` into the project home's `kit`; untrusted data, left out until the score the kit package wrote into it reaches `BAR` · `plugins/flights/language_kit/find.py` (`folders`), `plugins/flights/language_kit/kit.py` (`BAR`)
- project tool: a script that answers one question this project's agents keep asking, in the project home's `tools/{name}/` with its contract `tool.json`, its cases and its `proof.json`, which `prove` alone writes; builders and the lander are told of the proven ones when they start · `plugins/flights/project_tools/` (verbs `place`, `prove`, `list`, `hook`)
- guard: the project home's `run`, the one way a project tool is called: it checks the proof, reruns the cases when something the tool rests on changed, and prints `REFUSED` with the way by hand in place of a doubtful answer · copied from `plugins/flights/project_tools/guard.py` by `project_tools place`
- study: one `toil survey` of past runs, `/flights:tailor`'s in the project home's `study/{YYYYMMDD-HHMM}/`, another caller's where its `--into` says: digests, `flights:toil-reader`'s rows, the priced rows, `flights:toil-judge`'s `chores.json`, the held cases no builder sees (`held/{chore}.json`); one the tool answers otherwise is a dispute (`{chore}.disputed-{hash}.json`), settled by its witness (`….sh`), which `prove` runs · `plugins/flights/toil/`, `plugins/flights/commands/tailor.md`
- kit package: the one door `scout`, `show`, `review`, the codebase map and the tracer's map ask about a language; `__init__.py`'s menu names every other file · `plugins/flights/language_kit/__init__.py`
- kit notice: beside the map, in Claude Code's main chat alone, a line per language with a real share of the repository and no kit, or `Language kits unchecked: {reason}` when the count failed · `plugins/flights/language_kit/census.py` (`NOTICE`), `plugins/flights/codebase_map/hook.py` (`KITS_UNCHECKED`)
- cache: the map cache, a commit's folder lines per `HEAD`, one build shared by every work tree at that commit, and `{repository}.latest` naming each repository's newest map, served while `HEAD`'s builds, under `${XDG_CACHE_HOME:-$HOME/.cache}/flights/map/` · `plugins/flights/codebase_map/cache.py`
- port: ponytail's `{ponytail}/hooks/ponytail-map.js` map, ported behaviour-identical to stdlib Python; beyond it, paths with a blank, `#` or a letter outside ASCII are mapped, and a language the port holds no pattern of is read through the kit package; its MIT notice ships beside it · `plugins/flights/codebase_map/build.py`, `plugins/flights/THIRD_PARTY_NOTICES.md`
- plugin-log: the logging library: level files, bounded rows, rotation · `plugins/flights/codebase_map/plugin_log.py`
- tests: one unittest file per concern; `test_hook.py` runs the real entry point and git in a throwaway repository; its expected full map and `test_build.py`'s expected values are ponytail's own output on the same input, captured once, except what ponytail has no counterpart for: flight folders and what the port maps beyond it · `tests/`
- release check: the version agrees in `plugins/flights/.claude-plugin/plugin.json`, the Codex manifest and the README badge, and `CHANGELOG.md` has its dated section · `scripts/release-check.sh`, `Makefile`
- CI workflows: the check on the `develop → main` pull request, the publish on its merge · `.github/workflows/ci.yml`, `.github/workflows/publish.yml`

# Runtime

## Claude

- Live check: `claude --plugin-dir plugins/flights`, any installed copy of flights disabled for that run.
- By hand: `python3 -I -B plugins/flights/codebase_map < payload.json` prints the hook's JSON for a `SessionStart` or `SubagentStart` payload.

## Codex

- By hand: `CODEX_HOME=/tmp/flights/codex PLUGIN_ROOT=$PWD/plugins/flights python3 -I -B plugins/flights/codex_setup < payload.json` installs the roles into that scratch home and prints the hook's JSON; without `CODEX_HOME` it writes into `~/.codex/agents`.

## Local

- Python 3.9 or later, git, node 22.18 or later and, on Linux, `strace` on `PATH`; a missing one fails the tests, never skips them.
- Full check: `make check` (the tests, `make validate` with the `claude` CLI, `make codex-check` and `make opencode-check` with `engine-sync`, `make agent-rules-check`); version places: `scripts/release-check.sh`.
- Narrowest test: `python3 -B -m unittest tests.{file}.{Class}.{test}`.

## CI

- `ci.yml`'s `check` (`make check`, on Linux and macOS) and `release` (`make release`) gate the `develop → main` pull request through its `ci` job, rendering with the engine-sync pinned by its `ENGINE_SYNC_REF`; no CI runs on a push. Its merge runs `publish.yml`'s `publish`, which tags the merge commit `flights--v{X.Y.Z}` and publishes the GitHub release from the CHANGELOG section.

# Rules

## Publication

- **Nothing identifying ships:** NEVER a machine-absolute path (`/home/…`, `/Users/…`), personal data or a private project name in a tracked file, a commit message or a pull request body.
- **`main` is release-only:** it moves only by merging the `develop → main` pull request with a merge commit, after `ci` passes; NEVER a direct push, a squash or an admin override.
- **`develop` keeps its history:** NEVER force-push or delete it.
- **Every commit on `develop` or a work branch is pushed at once, unasked; a release is cut only on the owner's ask.**

## Code

- A failure never reads as absence: a loop that should receive the map receives it or the unavailable line, Claude Code's main chat the kit notice too, and each reason is logged; only outside a git repository, or in one whose tracked source files name nothing (ponytail adds no map there either), does it receive no map.
- No hook command blocks the session: each exits 0 on every path; the map package answers within `CAP_SECONDS` and finishes a slow build in the background.
- The map package, the kit package, `project_home`, `project_tools`, `toil`, `open_flights`, `link_cleanup`, `codex_setup` and `opencode_setup` are stdlib Python only, run as `python3 -I -B`; each source file at most 240 lines, named in its `__init__.py`'s menu; a skill's kit (`skills/*/`) is stdlib Python too.
- A pattern of a language goes into its language kit, not into a tool; the port keeps its own for Python, JavaScript, TypeScript, Go, Rust and Ruby.
- A project tool never fails silently: "found nothing" and "could not look" are two answers, told apart by the guard and `prove`, never by a prompt.
- The guard is one stdlib Python file importing nothing of the plugin, since it runs where no plugin is; a change to it raises the `N` of its second line, `# flights guard {N}`.
- A new shipped kit brings its row in `SHIPPED` (`tests/test_language_kit.py`) and takes its endings out of `plugins/flights/language_kit/languages.json`; an ending belongs to one shipped kit, `.h` to the C++ kit, which reads C headers too.
- After adding, editing, renaming or removing a file in `plugins/flights/agents/`, `plugins/flights/commands/` or `plugins/flights/skills/`, run `scripts/codex-render.sh` and `scripts/opencode-render.sh`, else `make codex-check` or `make opencode-check` fails on the stale render; render with CI's `ENGINE_SYNC_REF` engine-sync when another version's render differs. An edit of the life-cycle rule needs none: `open-flights` and `codex_setup` read it at each session start, `opencode_setup` at each install and update.
- After editing a file in `plugins/flights/agent-rules/`, run `scripts/agent-rules.py`, then the render, else `make agent-rules-check` fails; the copy between a definition's `agent-rules` markers is never edited by hand.
- The `open-flights` description stays within 4,095 characters, since Claude Code cuts it at 4,096; about 15 are spare, so a sentence added to the life-cycle rule needs one cut from it. `/flights:doctor` and the tests report the length.
- A new behaviour comes with a test in `tests/`; a test asserts the whole output string.
- A tracked dev file stays outside `plugins/flights/`.

## Branches and releases

- `develop` is the default branch: every change lands there, by a commit or a pull request.
- A release, in order:
  1. On `develop`: bump the version in `plugins/flights/.claude-plugin/plugin.json`, the Codex manifest and the README badge, and move `## [Unreleased]` in `CHANGELOG.md` to `## [X.Y.Z] — {date}`.
  2. `make release-check` passes, after `git fetch origin main`.
  3. Open the `develop → main` pull request.
  4. Merge it once `ci` is green; `publish` tags and releases, and no tag is pushed by hand.
- Semantic versioning: a fix is a patch; a new behaviour a minor; a removed behaviour a major, its CHANGELOG entry saying how to migrate.
