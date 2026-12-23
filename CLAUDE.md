# flights — a Claude Code and Codex plugin: the flights agent family that builds and lands work, the tools it reads code with in Claude Code, and a codebase map, ponytail's symbol map ported (one line per source folder naming its exported functions, classes and types, within 2,000 characters; a linked worktree's lists only the folders it changed), injected into the main chat at its start and, in Codex, into the flights builder roles

Every user installs from `main`: a map that silently goes missing leaves an agent writing a second copy of code that exists.

Where Vocabulary, Runtime or On demand disagrees with the code on a path, command or convention, follow the code and name each mismatch in your reply; `# Rules` binds regardless.

# Vocabulary

- spec: the plugin's promised behaviour · `README.md`
- installable plugin: the folder the install copies whole, Claude Code's and Codex's alike · `plugins/flights/`
- Codex manifest: what Codex reads instead of `plugins/flights/.claude-plugin/plugin.json`: no commands, skills from `plugins/flights/skills/` and `plugins/flights/codex/skills/`, the Codex hooks · `plugins/flights/.codex-plugin/plugin.json`
- marketplace: this repository's own listing of its one plugin, named `professor` · `.claude-plugin/marketplace.json`
- flights family: the `flights:*` agents, the `/flights:{spec|doctor}` commands and the `flights:{tracetree|trace-guide}` skills · `plugins/flights/agents/`, `plugins/flights/commands/`, `plugins/flights/skills/`
- rules: the persona, testing and life-cycle rules the plugin ships · `plugins/flights/rules/`
- rule links: the package linking each rule as `{config}/rules/flights-{stem}.md` (`{config}` = `$CLAUDE_CONFIG_DIR`, else `~/.claude`), owner of every `flights-*.md` symlink there and nothing else; a rule linked loads from the next chat · `plugins/flights/rule_links/`
- hooks: the `SessionStart` and `SubagentStart` command hooks, both running the package, `SessionStart` the rule links too; the package answers a Claude Code sub-agent with nothing · `plugins/flights/hooks/hooks.json`
- hooks module: the one module Claude Code takes from the plugin, registering `/flights` and the reading tools · `plugins/flights/hooks/flights.ts`
- reading tools: Claude Code only — `scout`, a builder's opening read; `review`, a whole change read and its defects returned; `wait-4-min`, a wait for background commands; `ask.ts` holds what `scout` and `review` share, `show` is `scout`'s model-free print · `plugins/flights/hooks/{scout|review|wait-4-min|ask}.ts`, Python kits `plugins/flights/skills/{review|scout|show|wait-4-min}/`
- Codex hooks: what Codex reads instead of the hooks, run with `PLUGIN_ROOT` set: the package at `SessionStart` and `SubagentStart`, `codex_setup` at `SessionStart` · `plugins/flights/codex/hooks.json`
- Codex render: a Codex role per agent and a Codex skill per command, never edited by hand · `plugins/flights/codex/agents/flights-{agent}.toml`, `plugins/flights/codex/skills/{command}/SKILL.md` · generated from `plugins/flights/agents/` and `plugins/flights/commands/` by `scripts/codex-render.sh` (engine-sync)
- codex_setup: the Codex-only `SessionStart` package: installs the Codex render's roles into `$CODEX_HOME/agents` (else `~/.codex/agents`), owning only a role headed `# managed-by: flights`, and gives the rules as session context, each one the Codex home's `AGENTS.md` lacks; without `PLUGIN_ROOT`, which Claude Code never sets, it does nothing · `plugins/flights/codex_setup/`
- flights panel: the `/flights` full-screen panel listing every past flight on the machine, newest first, with its price (agents exact, main-chat share estimated), Enter for one flight's agents · `plugins/flights/flight_log/` (stdlib Python scan, pricing table `price.py`, views), `plugins/flights/hooks/flights-panel.ts`, `plugins/flights/hooks/flights-panel-surface.ts`
- package: the map, stdlib-only Python; `__init__.py`'s menu names every other file · `plugins/flights/codebase_map/__init__.py`
- map agent types: the sub-agent types that receive the map, the one list, Codex spellings alone (`flights-foreman`, `flights-foreman-sonnet`, `flights-lander`) · `plugins/flights/codebase_map/hook.py` (`MAP_AGENT_TYPES`)
- unavailable line: `Codebase map unavailable: {reason}`, what a loop receives when the map cannot be built · `plugins/flights/codebase_map/command.py` (`UNAVAILABLE`)
- cache: the map cache, a commit's folder lines per `HEAD`, one build shared by every work tree at that commit, under `${XDG_CACHE_HOME:-$HOME/.cache}/flights/map/` · `plugins/flights/codebase_map/cache.py`
- port: ponytail's `{ponytail}/hooks/ponytail-map.js` map, ported behaviour-identical to stdlib Python; its MIT notice ships beside it · `plugins/flights/codebase_map/build.py`, `plugins/flights/THIRD_PARTY_NOTICES.md`
- plugin-log: the logging library: level files, bounded rows, rotation · `plugins/flights/codebase_map/plugin_log.py`
- tests: one unittest file per concern; `test_hook.py` builds a throwaway git repository and runs the real entry point and git; its expected full map and `test_build.py`'s expected values are ponytail's own output on the same input, captured once, except the flight-folder expectations, which ponytail has no counterpart for · `tests/`
- release check: the version agrees in `plugins/flights/.claude-plugin/plugin.json`, the Codex manifest and the README badge, and `CHANGELOG.md` has its dated section · `scripts/release-check.sh`, `Makefile`
- CI workflows: the check, run on the `develop → main` pull request, and the publish on its merge · `.github/workflows/ci.yml`, `.github/workflows/publish.yml`

# Runtime

## Claude

- Live check: `claude --plugin-dir plugins/flights`, any installed copy of flights disabled for that run.
- By hand: `python3 -I -B plugins/flights/codebase_map < payload.json` prints the hook's JSON for a `SessionStart` or `SubagentStart` payload.

## Codex

- By hand: `CODEX_HOME=/tmp/flights/codex PLUGIN_ROOT=$PWD/plugins/flights python3 -I -B plugins/flights/codex_setup < payload.json` installs the roles into that scratch home and prints the hook's JSON; without `CODEX_HOME` it writes into `~/.codex/agents`.

## Local

- Python 3.9 or later and git on `PATH`; a missing one fails the tests, never skips them.
- Done gate, green before every commit: `make check` (the tests, `make validate` with the `claude` CLI, `make codex-check` with `engine-sync`), `scripts/release-check.sh`.
- Narrowest test: `python3 -B -m unittest tests.{file}.{Class}.{test}`.

## CI

- `ci.yml`'s `check` (`make check`, on Linux and macOS) and `release` (`make release`) gate the `develop → main` pull request through its `ci` job, rendering with the engine-sync pinned by its `ENGINE_SYNC_REF`; no CI runs on a push. Its merge runs `publish.yml`'s `publish`, which tags the merge commit `flights--v{X.Y.Z}` and publishes the GitHub release from the CHANGELOG section.

# Rules

## Publication

- **Nothing identifying ships:** NEVER a machine-absolute path (`/home/…`, `/Users/…`), personal data or a private project name in a tracked file, a commit message or a pull request body.
- **`main` is release-only:** it moves only by merging the `develop → main` pull request with a merge commit, after `ci` passes; NEVER a direct push, a squash or an admin override.
- **`develop` keeps its history:** NEVER force-push or delete it.
- **Code is pushed, and a release cut, only on the owner's ask.**

## Code

- A failure never reads as absence: a loop that should receive the map receives it or the unavailable line, and the reason is logged; only outside a git repository, or in one whose tracked source files name nothing (ponytail adds no map there either), does it receive nothing.
- No hook command blocks the session: each exits 0 on every path; the package answers within `CAP_SECONDS` and finishes a slow build in the background.
- The package, the rule links and `codex_setup` are stdlib Python only, run as `python3 -I -B`; each source file at most 240 lines, named in its `__init__.py`'s menu; a skill's kit (`skills/*/`) is stdlib Python too.
- After adding, editing, renaming or removing a file in `plugins/flights/agents/` or `plugins/flights/commands/`, run `scripts/codex-render.sh`, else `make codex-check` fails on the stale Codex render; render with CI's `ENGINE_SYNC_REF` engine-sync when another version's render differs. A rule edit needs no render: `codex_setup` reads `plugins/flights/rules/` at each session start.
- A new behaviour comes with a test in `tests/` watched failing first; a test asserts the whole output string.
- A tracked dev file stays outside `plugins/flights/`.

## Branches and releases

- `develop` is the default branch: every change lands there, by a commit or a pull request.
- A release, in order:
  1. On `develop`: bump the version in `plugins/flights/.claude-plugin/plugin.json`, the Codex manifest and the README badge, and move `## [Unreleased]` in `CHANGELOG.md` to `## [X.Y.Z] — {date}`.
  2. `make release-check` passes, after `git fetch origin main`.
  3. Open the `develop → main` pull request.
  4. Merge it once `ci` is green; `publish` tags and releases, and no tag is pushed by hand.
- Semantic versioning: a fix is a patch; a new behaviour a minor; a removed behaviour a major, its CHANGELOG entry saying how to migrate.
