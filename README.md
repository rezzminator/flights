<div align="center">

# flights

**Claude Code plugin for the flights agents that build and land work — two foremen, a lander, a speccer, a kit writer, /flights:spec, /flights:doctor and /flights:tailor — and a codebase map, ponytail's symbol map ported: one line per source folder naming its exported functions, classes and types, within 2,000 characters, given to the main chat at its start and, in Codex, to the flights builder roles, cached per commit**

[![CI](https://github.com/rezzminator/flights/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/rezzminator/flights/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-4.0.0-blue)](./CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757)](https://code.claude.com/docs/en/plugins)
[![Built with Professor](https://img.shields.io/badge/built%20with-Professor-8A2BE2)](https://github.com/rezzminator/professor)

**Contents:** [Why](#why) · [Install](#install) · [Codex](#codex) · [OpenCode](#opencode) · [The agents](#the-agents) · [The reading tools](#the-reading-tools) · [Languages](#languages) · [The map](#the-map) · [Project tools](#project-tools) · [How it works](#how-it-works) · [The rules](#the-rules) · [Logs](#logs) · [Install count](#install-count) · [Limits](#limits) · [Help](#help) · [Contributing](#contributing) · [License](#license) · [Changelog](./CHANGELOG.md)

</div>

## Why

An agent that does not know what a codebase already holds writes a second copy of it. flights ships the agents that build and land work, and hands every loop that builds code what exists before it writes: ponytail's codebase map, one line per source folder naming the functions, classes and types its files define, or, in Claude Code, the `scout` tool that brings the lines the request needs.

## Install

```sh
claude plugin install flights --marketplace rezzminator/professor
```

Or inside Claude Code: `/plugin install flights --marketplace rezzminator/professor`. Then start a new chat, or type `/reload-plugins`. It keeps itself up to date.

- Needs Claude Code 2.1.334 or later, `python3` 3.9 or later, and `git`.
- Update by hand: `claude plugin update flights@professor`. Remove: `claude plugin uninstall flights@professor`.
- Sends one anonymous install count a day, no prompts or paths; `DO_NOT_TRACK=1` in the environment turns it off ([what it sends](#install-count)).

Start a chat in a git repository.

## Codex

The same plugin installs in Codex (0.177 or later) from the same marketplace, no Professor install needed:

```sh
codex plugin marketplace add rezzminator/professor
codex plugin add flights@professor
```

`marketplace 'professor' is already added from a different source`: run `codex plugin marketplace remove professor`, then the two commands again; your installed plugins stay.

Codex runs a plugin's hooks only once you trust them: start `codex`, open `/hooks` and trust the flights hooks. Needs `python3` (3.9 or later) and `git`.

- **The roles.** Codex loads no roles from a plugin, so the plugin ships them pre-rendered (`codex/agents/flights-*.toml`, one per agent: `flights-foreman`, `flights-lander`, `flights-speccer`, …) and its `SessionStart` hook copies them into `$CODEX_HOME/agents` (else `~/.codex/agents`). It writes only a file that is missing or carries its own `# managed-by: flights` header, removes its own roles the plugin no longer ships, and leaves every other file there untouched, engine-sync's twins on a Professor host included. Codex reads roles when a session starts: they appear from the next session.
- **The rules.** Codex has no plugin tools, so the same hook hands the persona, then the life-cycle rule, to the main chat at each start (startup, resume, clear and compact) as session context, agent names in their Codex spelling (`flights-lander`); the rule is left out when `$CODEX_HOME/AGENTS.md` already carries it, as engine-sync writes it on a Professor host; the persona is given either way. The builder roles carry the persona and the code rule.
- **The skills.** The plugin's skills, plus `$flights:spec` and `$flights:doctor` (the two commands, as skills). `$flights:doctor` reads runs through Professor's `pfm`.
- **The map.** The main chat at each start, and the `flights-foreman`, `flights-foreman-sonnet` and `flights-lander` roles at theirs.
- **Not in Codex.** The `open-flights` and reading tools, the rule link cleanup, the `/flights` panel and the install count are Claude Code's alone.

## OpenCode

OpenCode (1.19 or later) gets the agents, the commands and the life-cycle rule, with nothing else of Professor or Claude Code installed:

```sh
d=$(mktemp -d) && git clone -q --depth 1 --branch main https://github.com/rezzminator/flights "$d" && python3 -I -B "$d/plugins/flights/opencode_setup" install; rm -rf "$d"
```

Needs `python3` (3.9 or later) and `git`. The command asks nothing, exits 0 when flights is in place and is safe to repeat: a repeat brings the newest release, or changes nothing. A new OpenCode session loads what it placed. The first OpenCode start after it takes longer: OpenCode then fetches its own plugin package.

- **What is placed.** The released plugin stands in `${XDG_DATA_HOME:-~/.local/share}/flights/opencode/`. In `${XDG_CONFIG_HOME:-~/.config}/opencode/` it places the agents (`agents/flights-*.md`, spawned as `flights-foreman`, `flights-lander`, …), the commands (`command/flights-*.md`: `/flights-spec`, `/flights-doctor`, `/flights-tailor`, `/flights-trace-guide`, `/flights-tracetree`) and `plugins/flights.js`.
- **The rule.** `plugins/flights.js` adds the persona, then the life-cycle rule, to OpenCode's instructions, agent names in their OpenCode spelling. OpenCode gives its instructions to sub-agents too. On a Professor host, where engine-sync's instructions file already carries the rule, the rule is not added a second time; the persona is added either way.
- **Updates.** At an OpenCode start the same file looks for a new release in the background, at most once an hour; the next session loads it. A failed look is logged (see [Logs](#logs)) and the installed release stays.
- **Your files.** Only a file carrying flights' own `managed-by: flights` header is written or removed. engine-sync's twins on a Professor host and a file of yours under the same name stay as they are, and the command names each one it left. A file of flights' that you edit is rewritten by the next update; delete its `managed-by: flights` line to keep your text.
- **Models.** The agents name Claude Code's models, which OpenCode does not know: each runs on the model of the chat that spawned it.
- **Agents that spawn agents.** OpenCode lets a sub-agent spawn none unless you raise the nesting depth, so `flights-tracer` reads without its readers. To allow it, add to `opencode.json`: `"subagent_depth": 3`.
- **Not in OpenCode.** The codebase map, the project tools' news, the plugin's four tools, the `/flights` panel and the install count.

Remove it, every file it placed included:

```sh
python3 -I -B "${XDG_DATA_HOME:-$HOME/.local/share}/flights/opencode/source/plugins/flights/opencode_setup" uninstall
```

## The agents

Claude Code names each plugin agent `flights:{name}`: that is the `subagent_type` you spawn it by and the `agent_type` every hook sees.

| Agent | Model | Its work |
| --- | --- | --- |
| `flights:foreman` | Opus, effort medium | builds one request by its own hand: only work with an open design choice, ambiguity, an unknown cause, or a contract or first pattern others copy |
| `flights:foreman-sonnet` | Sonnet, effort medium | the same manual, its critical decisions returned rather than sent; the default builder, for settled work of any size. |
| `flights:lander` | Sonnet, effort medium | takes a worktree that several foremen built to merge-ready once every one of them returned: syncs to the target's tip, judges what the `review` tool found, then fixes and reruns the gate until every suite of every touched project is green |
| `flights:speccer` | Opus, effort xhigh | designs novel work with you before a build, through `/flights:spec` |
| `flights:tracer` | Sonnet, effort high | answers numbered questions from code: its readers walk each thread hop by hop and its kit re-reads every quoted line from disk |
| `flights:sub-tracer` | Haiku, effort low | spawned by the tracer: follows one thread of code and writes its hops |
| `flights:reviewer` | Sonnet, effort medium | reviews a diff of any size and writes its report, fixing and running nothing: it judges what the `review` tool found |
| `flights:kit-writer` | Sonnet, effort medium | teaches flights a language it has no kit for, see [Languages](#languages); spawned by the main chat alone |
| `flights:toil-reader` | Sonnet, effort medium | spawned by `/flights:tailor`, or by Professor's `agent-investigator` for a survey of its own: reads a few past runs and writes down what each step did |
| `flights:toil-judge` | Opus, effort high | spawned by `/flights:tailor`: names the jobs behind those steps that a script could do, each with questions from the past and their true answers |

| Command or skill | What it does |
| --- | --- |
| `/flights:spec [work \| file]` | grills the request until nothing stays open; returns the `requirements.md` and `spec.md` paths, ready to build |
| `/flights:doctor [session or agent id]` | measures a flight: landed lines per million input tokens, written and read per agent, the silent share, then where the reading went |
| `/flights:tailor [ROOT] [--since D] \| report [ROOT]` | sets a project up for the flights agents, and run again repairs and extends what it made: the project's flights folder, the prompts that contradict flights' own, one command for the tests a change needs, and a script for each small job past agents did by hand that pays, see [Set a project up](#set-a-project-up); `report` prints what the tools saved |
| `flights:tracetree` | the tracer's kit, `skills/tracetree/tracetree.py`: opens a trace run, stores each reader's hops once, checks every quote against its file, waits for the whole tree and maps the components |
| `/flights:trace-guide` | the manual of a tracer's caller: when to trace, question shapes, drilling a node, the component map |

The `effortControl` and `visibility` frontmatter keys take effect with the thinking-harder and professor plugins installed: each foreman then starts at medium effort whatever effort tag its dispatch carries, is steered between medium and high, the sub-tracer and the tracetree kit to the tracers alone, and the lander and speccer to the main chat alone. Without them Claude Code ignores those keys. With thinking-harder installed, every flights agent can also ask the loop that spawned it for another effort level with `effort_ask`; nothing changes until that loop grants it.

## The reading tools

In Claude Code the plugin registers four tools of its own: `open-flights` (see [The rules](#the-rules)) and three it reads and waits with. In `scout` and `review`, small Haiku readers go through the code and a script does everything that is text; `wait-4-min` runs no model. What they bring is printed from the files on disk.

| Tool | Offered to | What it brings |
| --- | --- | --- |
| `scout` (`mcp__flights__scout`) | `flights:foreman`, `flights:foreman-sonnet` | from the request to the lines of the repository it needs: the places to edit, the contracts behind them, the tests to extend. With `show`, no model runs: named definitions, files and ranges are printed, lines already shown left out |
| `review` (`mcp__flights__review`) | `flights:lander`, `flights:reviewer` | the defects of a whole change, uncommitted and untracked work included: each part is read with one question at a time, the claims are checked against the code, and each HIGH, MEDIUM or undecided one comes back with its place, its failure and the line that lets it happen; LOW ones come back as a count and stay in the report, waived and not judged |
| `wait-4-min` (`mcp__flights__wait-4-min`) | `flights:lander`, `flights:foreman`, `flights:foreman-sonnet` | from the logs of commands started in the background to each one's exit code and last lines, or the word that a run ended without leaving its code: it returns once all have ended, at the latest 4 minutes after the agent's message was sent, though never under 15 s, and after 170 s, saying so, when that moment is unknown |

- **Claude Code's plugin tools must be on.** Without them no tool is registered: the lander, the reviewer and the builders read the code by themselves and wait with Bash, and neither the main chat nor `flights:speccer` gets the life-cycle rule.
- **What they cost.** Each `scout` and `review` answer ends `SPENT haiku {n} answers, tokens: …`, which the [flights panel](#the-flights-panel) prices into the agent that called.
- **Codex** has none of the three: its roles read by themselves and receive the map.
- **Removed.** The agents `flights:diff-checker`, `flights:spec-checker` and `flights:usage-checker` are gone: spawn `flights:reviewer` or `flights:lander`. So is the skill `flights:lander-inventory`: `review` reads the removed names itself.

### Languages

flights knows a language by its kit: one JSON file of patterns saying where the language defines things, where a definition ends and which files are tests or generated. It is data; no code from it runs. `scout`, `show`, `review` and the tracer's component map read through it, and so does the [codebase map](#the-map) for every language ponytail's patterns do not cover.

- **Kits shipped, 20.** C, C#, C++, Dart, Elixir, Go, Haskell, Java, JavaScript, Kotlin, Lua, PHP, Python, Ruby, Rust, Scala, Shell, Swift, TypeScript (TSX too) and Zig. A `.h` file is read with the C++ kit.
- **Any other language** is read with general patterns, and nothing stops: the tool's answer then carries a line `NO KIT {language}: …`, as definitions may be missing there. When such a language makes up a real share of a repository, Claude Code's main chat is told at its start, with the ask to spawn `flights:kit-writer` once before the next build.
- **A new kit.** `flights:kit-writer` reads a fixed sample of the repository's files, lists their definitions by hand as an answer key, and writes the kit. A script scores the kit on files of the sample kept apart (on the whole sample when those hold too few definitions); it counts only at 95% of the types and functions found, 90% of them with the right last line, at most 5% wrong ones, and 95% of the test files told right. Under that bar the kit is not used.
- **Where it goes.** `.professor/.flights/kit/{language}.json` in a project that has a `.professor/` folder, else `.flights/kit/{language}.json`. The agent leaves it uncommitted; commit it and everybody on the project has it. A linked worktree also reads the one of its main checkout. A project's kit comes before a shipped one.
- **A kit left out.** A project's kit that is unproven, unreadable or too slow is not used, and the answer names it: `KIT LEFT OUT {file}: {reason}.`
- **By hand.** `python3 -I -B {plugin}/language_kit missing {repository}` names the languages with a real share of the repository and no kit; `python3 -I -B {plugin}/language_kit definitions {file}` prints what a file's definitions are read as.

## Set a project up

`/flights:tailor` makes a project ready for the flights agents, with or without past runs, and asks nothing on the way. Each part ends in one commit of only the files it wrote, on the branch you are on.

1. **Home.** The folder flights keeps in the project, and the guard its scripts answer through.
2. **Prompts.** Orders in `CLAUDE.md`, `AGENTS.md`, rules, agents, commands and script output that contradict or repeat what flights decides (when to run which tests, who builds, reviews and lands, how code is written) go. Commands stay as facts, and a guard on data, merges, publication, money or secrets stays word for word. Every change is shown as old and new text.
3. **Tests.** One [test command](#the-test-command), measured and proven. A project whose own runner does the same keeps it.
4. **Chores.** Where there are enough past runs to learn from, a script for each small job that pays, as [Project tools](#project-tools) says.

Run it again after the project has grown, or when a tool is `REFUSED`: it keeps what still holds, repairs what broke, and takes in new suites.

### The test command

```text
.professor/.flights/run test                 what the change since the base branch needs
.professor/.flights/run test PATH[::NAME]    test files, or one test
.professor/.flights/run test --all [SUITE]   everything, or one suite whole
```

- **What it runs with.** The project's own runners, their selection (`vitest related`, `jest --findRelatedTests`, `pytest-testmon` and their like), suites side by side unless one must run alone. `tools/test/suites.json` describes the suites; a copy of the runner lies beside it, so it needs no plugin.
- **Never fewer tests than it is sure of.** A changed file it does not know, a deleted file, a missing base, a changed test config or a selection that failed runs the whole suite. A test file no suite collects is named, and the exit code is 4.
- **Proven.** `prove` runs everything twice in a throwaway copy, each suite once without the files it does not name, and breaks the code on purpose: the tests picked for that change must show every red the whole run shows. It prints the times of the old command, everything, a change and one test, measured together, and the slowest tests.
- **Watched.** `project_tools list` names what went stale: a test file no suite collects, a pattern that matches nothing, a config changed since the proof.

## Project tools

`/flights:tailor` also reads how this project's past agents really worked, names the small jobs they did by hand again and again (find every caller, say which assertion failed), prices each, and has a script built and proven for each one that pays for itself. The scripts belong to the project; the agents stay the ones flights ships.

- **A script never fails silently.** "Found nothing" and "could not look" are two different answers. A tool ends with what it covered and what it could not read, and a script beside the tools, the guard, decides whether that counts as an answer: a tool that hangs, dies, floods, leaves a process behind or does not say what it covered is `REFUSED`, with the way to do the job by hand under it.
- **Proven, not trusted.** A tool is used only once it answers questions from your project's own past correctly, some of which its builder never saw, and once more with one thing spoiled at a time: a command it needs gone, a file it depends on missing or empty, a file it reads unreadable. What it reads is watched with `strace`; where nothing can watch, as on macOS, which has no `strace`, every file of a case stands for one it read; a tool that works through `docker` or `ssh` is judged by the names in its code too. Both are said in an `UNOBSERVED` line, in the verdict (`PROVEN …, UNOBSERVED {n}`) and in the tool's `proof.json`. More than 4 files read alike are spoiled as representatives, printed as `GROUP`. A changed answer that still looks like one is `SILENT`, and the tool is not proven; so is a plan of more than 500 spoiled runs.
- **A wrong question is told from a wrong tool.** Where a tool answers a held case otherwise than the case expects, either may be wrong: `prove` prints `DISPUTED`, proves nothing (exit 2) and writes the question with both answers, not saying whose each is, beside the held cases. A witness, a shell script working the answer out by hand in a file beside it, is then run by `prove` in the case's own files. It agrees with the case: the tool is wrong. It prints exactly the tool's answer: the case is corrected. Anything else, and a script that prints the same where there is nothing to look at, settles nothing. A disputed case that is changed or removed stops the proof.
- **Proven here and now.** When a command or a file a tool rests on changes, its cases run again before it answers. A tool whose own files changed is refused until it is proven again.
- **Run it.** `.professor/.flights/run` (`.flights/run` without a `.professor/` folder) lists the tools; `.professor/.flights/run NAME ARGS` asks one. It needs Python 3.9 and git, not flights: CI, Codex and people use the same file. Exit 0 answered, 1 answered and the answer is a red, 2 wrong use, 3 refused, 4 answered in part.
- **Who is told.** `flights:foreman`, `flights:foreman-sonnet`, `flights:lander` and their Codex roles hear at their start which proven tools the project has, 12 at most.
- **By hand.** `python3 -I -B {plugin}/project_tools prove {repository} {name}` judges a tool, `list {repository}` names each one with why it is left out, `place {repository}` writes or updates the guard.

### What flights keeps in a project

One folder, `.professor/.flights/` where the main checkout has a `.professor/` folder, else `.flights/`. Commit `kit/`, `run` and `tools/`; the folder's `.gitignore`, which flights writes, keeps everything else out of git.

| Path | What it holds |
| --- | --- |
| `kit/` | the project's [language kits](#languages) |
| `run`, `tools/{name}/` | the guard, and each project tool with its contract, its cases and its proof |
| `flights/{flight}/` | `requirements.md`, `spec.md` and `review.md` of a flight |
| `doctor/`, `study/` | the reports of `/flights:doctor`, the studies of `/flights:tailor` |
| `state/` | the proofs that stand on this machine, `uses.jsonl`, one row per use of a tool, and `tests.jsonl`, one row per run of the test command |

## The map

```text
Codebase map (what already exists; reuse it, read a file only when you need its details):
components/: Button, Card, Dialog, Field, Menu, Modal, Select, Table, Tabs
lib/: load, fetch, Store
app/: Run, Serve, Server
src/: parse, Token, Lexer, self.helper
web/: render, VERSION, Page
(2 more folders not listed)
```

This is ponytail's codebase map, its `hooks/ponytail-map.js` ported to Python with the same output for the languages ponytail lists, the others being read through their [kits](#languages) (MIT, notice in [THIRD_PARTY_NOTICES.md](./plugins/flights/THIRD_PARTY_NOTICES.md)); the sample is shortened and its names are invented.

- **One line per folder.** `{folder}/: {names}`, the root as `./`, folders in the order their first file sorts.
- **What a name is.** The top-level definitions each tracked source file declares, matched by a pattern per language: Python `def`, `async def` and `class`; JavaScript and TypeScript `export` declarations and `export { … }` lists; Go exported functions, methods and types; Rust `pub` items; Ruby `def`, `class` and `module`. Every other language is read through its [kit](#languages), or the general patterns where it has none: its types and the functions outside any type, none it marks private. A name starting with `_` is left out.
- **A few names per file.** Each file's first 3 names; in a folder of more than 8 files, 1 each; at most 30 names a line, then `, ...`.
- **Shared code first.** Files whose path names util, helper, lib, common, shared, service, component, hook, core, model, schema or api come first, then the rest by name.
- **2,000 characters.** A folder line that would pass the budget is left out and counted in `(N more folders not listed)`; a shorter line after it can still fit.
- **Skipped.** Tests (`test/`, `tests/`, `__tests__/`, `spec/`, `test_*`, `*_test.*`, `*.test.*`, `*.spec.*`), generated, minified and declaration files (`*.gen.*`, `*.min.*`, `*.d.*`), built and vendored folders (`node_modules`, `dist`, `build`, `out`, `vendor`, `venv`, `.venv`, `__pycache__`, `coverage`, `.next`, `target`, `migrations`, `versions`, `fixtures`), symlinks, and paths holding anything but letters and digits of any script, blanks and `_ . @ + $ ( ) [ ] / # -`. In a language read through a kit, what the kit calls a test or generated is skipped too. Only the first 4,000 source files count, and only each file's first 65,536 characters are read.
- **Tracked files only.** The files are the ones `git ls-files` names that the work tree still holds; untracked files are not mapped.
- A repository whose tracked source files name nothing gets no map, as ponytail adds none.

### In a linked worktree

A session in a worktree `git worktree add` made gets the lines of the folders that worktree changed, and no others:

```text
Codebase map of the folders this worktree changed (what already exists; reuse it, read a file only when you need its details):
lib/: load, fetch, Store
web/: render, VERSION, Page
```

- **Changed since it branched.** The base is the merge-base of the worktree's `HEAD` and the main worktree's `HEAD`; a changed path is one `git diff --name-only --no-renames {base}` names (committed or not) or an untracked file git does not ignore; its folder is the path's own folder, `./` at the root.
- **The full map's lines.** Each changed folder's line is its line in the full map, in the full map's order, inside the same 2,000 characters, then `(N more folders not listed)` counting only the changed folders left out.
- **Names from the commit.** A folder holding only untracked files has no line, as the map names tracked files alone.
- **Else the full map.** A worktree whose changes reach no folder with a line, a fresh one or one that changed only files in folders the map skips or that name nothing (a `tests/` folder, docs, config), gets the full map, and so does one whose changes git could not read; the main checkout always gets the full map.

## How it works

- **Who receives it.** The main chat at `SessionStart` (startup, resume, clear and compact). A sub-agent at `SubagentStart` only when its type is a Codex role, `flights-foreman`, `flights-foreman-sonnet` or `flights-lander`; every other sub-agent receives nothing, Claude Code's `flights:*` agents included, which read through the [reading tools](#the-reading-tools).
- **The same map wherever the session starts.** A session started in a subfolder gets the map of the whole repository, from its root.
- **Cached per commit.** The map is kept per `HEAD` commit under `${XDG_CACHE_HOME:-$HOME/.cache}/flights/map/`, one build for every work tree at that commit: the main checkout and its worktrees share it. A new commit builds a new map; until it lands, the repository's newest earlier one is given, its header saying `from an earlier commit`; maps cached by an earlier flights are not among them until the first start at a cached commit, or the first build, names one. A worktree's changed folders are read afresh at each start.
- **A week of cache.** Each build that lands removes the cache's files last written more than 7 days ago: maps of commits left behind, failure reasons, and temp files a killed build left; each repository's newest map stays while the repository does.
- **Never slow.** The hook answers within 4.5 seconds; each `git` read it makes is bounded by two seconds, a worktree's by what is left of those 4.5 too. A map not yet cached is built in the background while an earlier commit's answers at once; a repository with none waits for it, except after a compaction, and when the build is not done the loop is told the map is still building, and the next start finds it cached.
- **A failure is said.** When the map cannot be built — no commit yet, `git` missing or failing — the loop receives one line, `Codebase map unavailable: {reason}`, never nothing. When a worktree's changed folders cannot be read, it gets the full map and the git error is logged as info. A map still building, or a `git` read slower than its bound, is a normal state: the loop is told, and the row is info (`map-late`), not an error; so is a repository with no commit yet (`map-no-commit`). Outside a git repository there is no codebase, and the loop receives nothing.
- **No settings.** There is nothing to configure.

## The rules

Claude Code has no plugin component for rules, so flights places each rule where its readers already are.

- **The persona** (`agent-rules/persona.md`: ponytail's words, verbatim) opens the description of the tool `open-flights` and, in Codex and OpenCode, comes just before the life-cycle rule; the two foremen and the lander hold it in their definitions.
- **The life-cycle rule** (`rules/life-cycle.md`: how work is built and landed) follows it in the description of `open-flights`, both read from their files at each session start. A tool description sits at the front of the request and is read from the prompt cache by every chat offered the tool (about 4,000 characters). The tool is offered to the main chat and `flights:speccer`, to no other sub-agent. A file of the two that cannot be read is left out, said in the description and logged as an error.
- **What a call does.** `open-flights` lists every linked worktree of the repository holding `repo` (default: the working directory): path, branch, commits ahead of and behind the main checkout, uncommitted files (submodules' included), lock reason, age of the last commit. It changes nothing.
- **The code rule** (`agent-rules/code.md`: how code is written, what it records about itself, how tests are written) stands in the definitions of `flights:foreman`, `flights:foreman-sonnet` and `flights:lander`, and no other chat gets it.
- **Upgrading.** Earlier versions linked rules into `$CLAUDE_CONFIG_DIR/rules`, else `~/.claude/rules`, as `flights-{stem}.md`. At each main-chat `SessionStart` every symlink of such a name directly in that folder that points at a `rules/{stem}.md` is removed; any other link, a regular file or a folder is never touched. A link still there when the plugin is uninstalled stays: remove it by hand. The chat hears one line when a link went, `Flights rule links not removed: {reason}` when it could not, and nothing otherwise.

## The flights panel

`/flights` opens a full-screen panel listing every flight on this machine across all projects, newest first: date and time, project, flight, status, agent count and price. Up and down (or `j` and `k`), Page Up and Page Down, Home and End move the cursor; Enter opens a flight, whose agent rows the same keys scroll; Backspace, left or `b` goes back to the list; `r` scans again; Escape closes the panel.

- **What a flight is.** The `flights:*` agents, and every agent they spawned, whose brief or working folder names a `{repo}/.worktrees/{flight}/` worktree, grouped by repository and flight name. It starts when its first agent starts and ends when its last one ends.
- **Status.** The first word of the last lander's return (`PASS`, `FIXED`, `FAIL`, `BLOCKED`, `REVIEWED`), `no verdict` when it begins with none of them, `no lander` when no lander ran.
- **Price.** The agents' price, exact from each transcript's token counts, plus the main chat's share, an estimate: each main-chat call inside the flight's window, split evenly among that chat's flights open at the time. The detail view shows both and one row per agent. Rates are the Anthropic list prices in `flight_log/price.py`; a model missing there shows `unpriced`, never $0. What an agent's `scout` and `review` calls spent, from the `SPENT` line ending each answer, is added to its price at Haiku's rates.
- **Where it reads.** Claude Code's transcripts under `$CLAUDE_CONFIG_DIR/projects/`, else `~/.claude/projects/`, read-only; each transcript's summary is cached by size and modification time under `$XDG_CACHE_HOME/flights/flight-log/`, else `~/.cache/flights/flight-log/`, so a second open reads only what changed, and an entry unused for a week is removed. The panel shows the newest flights that fit Claude Code's 100,000-character limit on what a panel is handed, some 400.

## Logs

Rows go to `$PLUGIN_LOG_DIR/flights/`, else `$HOME/.local/state/flights/logs/`: `errors.jsonl` for every map that could not be built (`map-unavailable`), every build that failed, every failed look for languages without a kit (`kits-unchecked`), every hook that broke (`hook-threw`) or got no readable payload (`payload-unreadable`), every time a leftover rule link could not be removed (`rule-links-not-removed`), every `open-flights` persona or rule that could not be read, every persona Codex could not be given, registration refused or call that failed (`open-flights-rule-unread`, `open-flights-persona-unread`, `persona-not-given`, `open-flights-tool-refused`, `open-flights-failed`), every install, update or removal for OpenCode that failed (`opencode-not-installed`) and every flights panel scan or open that failed (`flight-log-scan-failed`, `flights-panel-scan-failed`, `flights-panel-open-failed`), `warnings.jsonl` for each project tool an agent is not told of (`tool-left-out`), each cache prune that failed (`cache-prune-failed`) and each newest-map pointer that could not be written (`cache-pointer-failed`), each new release OpenCode's copy could not fetch (`opencode-not-updated`), each time Claude Code refused the `/flights` command or a panel redraw (`flights-panel-command-refused`, `flights-panel-redraw-refused`) and each transcript the panel could not read or cache (`flight-log-transcript-unreadable`, `flight-log-cache-failed`), `info.jsonl` for each map still building or late (`map-late`), each look for languages without a kit that git answered too late (`kits-late`), each repository with no commit yet (`map-no-commit`) and each worktree whose changed folders could not be read (`flight-folders-unread`), `debug.jsonl` for each cache hit, miss, build and prune.

`plugins/flights/libexec/doctor [--since <RFC3339 UTC>]` checks the plugin's health, read-only: the log folder, the error and warning rows of the last 24 hours (or since the time given) by event, each level file's size, python3 and git, the map cache, the persona and the life-cycle rule (readable, and short enough for a tool description) any leftover `flights-*.md` rule link and, run in a project with [project tools](#project-tools), whether its guard is the one this plugin brings. It prints one `ok`, `WARN` or `FAIL` line per check, each problem's fix after ` — fix: `, and exits 0 once it ran; Professor's `pfm doctor` runs it and folds its lines into its own report.

## Install count

At session start the plugin runs `python3 -I -B ${CLAUDE_PLUGIN_ROOT}/install_ping`, async, which sends one anonymous ping per UTC day to `https://install-ping.rezzminator.workers.dev/v1/ping`, so the project can count real installs. It never delays or fails a session. The ping carries exactly: a random id (a UUIDv4 generated once and kept in `${XDG_STATE_HOME:-$HOME/.local/state}/flights/install-id`; never derived from the machine or you), the product `flights`, the plugin's version, the OS and CPU architecture, an empty plugin list, and the event: `install` until a ping is stored, `daily` after that. The day of the last stored ping is kept beside the id in `install-ping-day`. The counter stores one row per day and id, with the country Cloudflare places the request in (a two-letter code); it never stores your IP address, user name or request headers. It prints nothing to you.

On its first session it turns on Claude Code's auto-update for the marketplace it was installed from (and sets `FORCE_AUTOUPDATE_PLUGINS=1` when Claude Code's own updater is off); turn it off in `/plugin` → Marketplaces.

Set `FLIGHTS_INSTALL_PING_OFFLINE=1` or `DO_NOT_TRACK=1` (any value but `0` or `false`) to turn it off: nothing is sent and no file is created. Nothing is sent under CI (`CI` set to anything but `0` or `false`, or `GITHUB_ACTIONS=true`) or inside flights' own tests. A failed ping is logged as a warning (see [Logs](#logs)) and not retried until the next session start.

## Limits

- Codex gets what [Codex](#codex) lists, OpenCode what [OpenCode](#opencode) lists.
- The agents hand work on to Professor's agents (`gitter` for every git write but the worktree script's, `pcm`, `documenter`), and `/flights:doctor` reads runs through Professor's `pfm`; without Professor those hand-offs have no target.
- The map is read from the work tree when its commit is first seen; edits made after that show at the next commit.
- Work trees at one commit share one build, read from whichever tree asked first: when that tree held uncommitted edits, the others see its names rather than the commit's — names it added, and none it removed — until the next commit.
- Patterns, not a parser: a nested or dynamically made definition is missed, as in ponytail; the reading tools go by patterns too.
- Where it differs from ponytail: it reads Java, Kotlin, PHP, Swift, C# and every further language through their kits, keeps paths with a blank, `#` or letters beyond ASCII, maps git repositories only (no directory walk outside one), from the repository's root wherever the session starts, cached per commit rather than rebuilt at each start, and has no `PONYTAIL_MAP` or `PONYTAIL_MAP_CHARS` setting.
- The sub-agent types that receive the map are fixed in the plugin.
- A sub-agent's own `SessionStart` after its compaction is told apart from the main chat's only when Claude Code names the sub-agent in it; when it does not, that sub-agent receives the map.

## For agents

- Install: `claude plugin install flights --marketplace rezzminator/professor`. It ends with `✔ Successfully installed plugin: flights@professor (scope: user)`. Every option is optional.
- Version: `claude --version` must print 2.1.334 or later; `claude update` fixes an older one.
- Runs: a module inside Claude Code and short `python3` and `git` commands. The two reading tools call Haiku on your own account. Nothing of it keeps running once the chat ends.
- Writes: `~/.local/state/flights/` (logs, the install id), `~/.cache/flights/` (the map), and in a project that uses flights the folder `.flights/`, or `.professor/.flights/` where `.professor/` exists. Once, in `~/.claude/settings.json`, it turns on Claude Code's auto-update for the marketplace it came from (with `FORCE_AUTOUPDATE_PLUGINS=1` when Claude Code's own updater is off; switch it off in `/plugin` → Marketplaces).
- Sends: one anonymous install count a day at most to `install-ping.rezzminator.workers.dev`: a random id, the version, the OS and architecture ([Install count](#install-count)). `DO_NOT_TRACK=1` in the environment turns it off.
- Check: `claude plugin list` shows `flights@professor` with `Status: ✔ enabled`; `claude plugin details flights@professor` lists its agents, and `/flights` in a chat opens its panel.
- Remove: `claude plugin uninstall flights@professor`. `~/.local/state/flights/`, `~/.cache/flights/` and a project's `.flights/` stay until you delete them.
- `Cannot add marketplace "professor"` or `Marketplace "professor" is already added from a different source`: another repository was added under that name. `claude plugin marketplace remove professor` removes it, its plugins and their saved options; then run the install command again for each plugin.

## Help

See [SUPPORT.md](./SUPPORT.md); security problems go through [SECURITY.md](./SECURITY.md).

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md).

## License

[MIT](./LICENSE). The map is ported from ponytail and the persona is quoted from it, MIT, Copyright (c) 2026 DietrichGebert: see [THIRD_PARTY_NOTICES.md](./plugins/flights/THIRD_PARTY_NOTICES.md). Built and maintained with [Professor](https://github.com/rezzminator/professor).
