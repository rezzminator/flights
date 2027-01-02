# Changelog

Every release of flights. Versions follow [semantic versioning](https://semver.org); each release is the `main` commit tagged `flights--v<version>`, with a GitHub release carrying the section below.

## [Unreleased]

### Changed

- the lander and the life-cycle rule do their own git (sync, commit, merge, worktree lock and removal) instead of handing it to Professor's `gitter` agent, which Professor has dropped; the lander no longer has the `Agent` tool.
- `flights:speccer` sends its outside research to `harvester:rr` and `harvester:rr-pro`: the research agents now ship with the harvester plugin.
- the persona is ponytail's words, verbatim, in its own file, `agent-rules/persona.md`, in place of the adapted opening line of the code rule. The two foremen and the lander hold it in their definitions, and the main chat now holds it too: it opens the description of `open-flights`, and in Codex and OpenCode the main chat gets it just before the life-cycle rule; where engine-sync delivers that rule, flights still gives the persona, which then stands apart from it. The Codex start hook puts persona and rules ahead of its role lines and is now listed before the codebase map; because the two start hooks swapped places, Codex may ask you to trust them again.
- the life-cycle rule and the call text of `open-flights` are shorter, so the persona fits the description; what they ask is unchanged but for the next two points.
- small work done by hand takes the full gate when it spans layers, no longer because a project's own done-gate says so.
- a flight that breaks or outdates a project's script, or meets a `REFUSED` line, repairs and re-proves that script itself; a grown project extends its scripts.
- `/flights:tailor` sets any project up for the flights agents, one without past runs too: the project's flights folder, then its prompts that contradict flights' own (every change shown as old and new text, guards on data, merges, publication, money and secrets left alone), then its tests, then the study of past chores. A rerun repairs and extends all of it, and its own runs are no history to study.
- the guard is version 2: it asks a tool to stop before it kills it, so a test run that is stopped or too long leaves nothing running. `project_tools place {repository}` updates one that stands.

### Added

- the project tool `test`: `.professor/.flights/run test` runs the tests the change since the base branch needs, `test PATH[::NAME]` a file or one test, `test --all` everything. It uses the project's own runners and their selection, runs suites side by side, and runs a whole suite wherever the selection is not sure. `prove` breaks the code on purpose to see that no red is missed, and prints the time of the old command beside the new ones; `list` names what went stale.
- the code rule of the foremen and the lander asks for libraries before code: a package that does the job is installed and used, and named under DECISIONS.

## [4.0.0] — 2026-12-29

### Changed

- an order to a foreman or the lander carries two lists: `ASKED`, what the user said or decided, and `GUESSED`, what the chat chose for them without seeing the code. The builder overturns a guess the code or an ask contradicts and names it first under DECISIONS; the lander and the review hold the work to `ASKED` alone.
- the codebase map makes no session start wait where the repository already has one (after this upgrade, from the first start or build that names it): while HEAD's map builds, the newest earlier one is given, its header saying `from an earlier commit`. After a compaction no build is waited for at all.
- the `review` and `scout` tools remove their own run folders under `/tmp/flights-review` and `/tmp/flights-scout`, and the records of what `scout` has shown, once unchanged for a day. Nothing waits for the removal and it fails no call; one that fails is a warning in the plugin log, which `/flights:doctor` names.
- settings files (`.rc`, `.cnf`, `.prefs`, `.settings`, `.pylintrc` and their like) are no code: no language kit is asked for them. A repository whose `.rc` files are Windows resource scripts gets no kit line for them either.

### Added

- one code rule, `agent-rules/code.md`, stands in the definitions of both foremen and the lander: how code is written, what it records about itself and how tests are written. Every piece of work the code does ends in one row of the project's own log, and a corner left without one is named under OPEN. A copy of a rule a foreman changes is changed with it, in files the request never named too. `flights:speccer` holds no code rule; it weighs signals where it weighs operability.
- `flights:lander` takes `LOW: fix` in its brief: the LOW findings are judged and fixed with the rest, before the full gate. Without it they stay counted and unjudged, as before.
- OpenCode installs flights (README § OpenCode): one command places the agents, the commands and the life-cycle rule for it, each new release is fetched in the background at an OpenCode start, and `uninstall` removes every file it placed. Files of engine-sync's or the user's are left as they are, and the rule is not given twice where engine-sync gives it.
- On a Claude Code older than 2.1.334 the chat's start says so in one line and names the fix, `claude update`.
- The README has a section for agents, and `llms.txt` points at it: the command, the minimum version, what the plugin runs, writes and sends, how to check it and how to remove it.
- Codex: `.agents/plugins/marketplace.json` names the marketplace `professor`, as Codex installs already have it, so `codex plugin marketplace upgrade` keeps working.
- `/flights:tailor`: reads how this project's past agents worked, prices the small jobs they did by hand, and gets a script built for each one that pays. Two agents of its own, `flights:toil-reader` and `flights:toil-judge`.
- project tools: a script of the project answers only through the guard, `.professor/.flights/run` (`.flights/run` without a `.professor/` folder), one Python file that works with no plugin present. A tool that is unproven, changed, late, killed or silent about what it covered is `REFUSED`, with the way by hand. `python3 -I -B {plugin}/project_tools prove {repository} {name}` proves one on cases from the project's past, whole and with one thing spoiled at a time.
- a held case a tool answers otherwise is `DISPUTED`: `prove` proves nothing until a witness, a script that works the answer out by hand, says whether the case or the tool is wrong; a disputed case cannot be changed or removed.
- without `strace`, as on macOS, `prove` cannot see what a tool reads: it spoils every kind of file a case holds instead and ends its verdict with `UNOBSERVED {n}`.
- at their start `flights:foreman`, `flights:foreman-sonnet`, `flights:lander` and their Codex roles hear which proven tools the project has.
- the plugin's doctor names a project's guard that is missing, older or edited, when it runs in a project with tools.
- the tool `open-flights`, offered to the main chat and `flights:speccer`: its description is the life-cycle rule, so each chat offered it reads it from the prompt cache, and a call lists the repository's open worktrees. It needs Claude Code's plugin tools.

### Removed

- the plugin links no rule into the user's rules folder. A session start removes the `flights-*.md` symlinks earlier versions made there, those pointing at a `rules/` file of the same stem, and leaves every other link, regular file and folder. The coding and testing rules are gone, the code rule in `agent-rules/code.md` replacing them in the two foremen and the lander alone: the main chat and other sub-agents get no code rule. In Codex the hook gives the main chat the life-cycle rule alone.

### Changed

- One command installs the plugin: `claude plugin install flights --marketplace rezzminator/professor`. This repository's own marketplace is now named `flights` (was `professor`), so it no longer blocks the `professor` one, or the other way round. An install made from this repository's address keeps updating. A machine that added this repository as `professor` earlier is still refused when it adds the family: `claude plugin marketplace remove professor` clears it, removing those plugins and their saved options, then install again.
- everything flights keeps for a project stands in one folder, `.professor/.flights/` where the main checkout has a `.professor/` folder, else `.flights/`: kits and tools for git, and flights, reports, studies and state ignored by a `.gitignore` flights writes there.
- **To do in a project with a `.professor/` folder and a language kit of its own:** move the kits, `mkdir -p .professor/.flights && git mv .professor/flights/kit .professor/.flights/kit`; kits in `.flights/kit/` of such a project move there too. The old places are no longer read. A project without `.professor/` moves nothing. Specs and reviews of earlier flights stay under `$HOME/.local/state/pfm/flights/` and are not looked for there: move a flight you still work on into `flights/` of the new folder.
- `review` puts only HIGH, MEDIUM and OPEN findings to its caller: LOW ones are counted in one line and stand in the report as `waived — LOW, not judged`.
- `wait-4-min` ends 4 minutes after the calling agent's request went out, not after the call began (never under 15 s; 170 s after the call, and saying so, when that moment is unknown), so calls before it in the same message no longer push the next request past the 5-minute prompt cache; it also reads the `[exited with code N]` line closing a Claude Code background log.
- `wait-4-min` no longer calls a finished run `RUNNING`: it also reads `{stem}.rc` beside `{stem}.log`, ends the wait with `exit code unknown` once no live process is found that writes the log, takes no exit code an earlier run left, waits for a run that has not made its log yet, and answers `UNKNOWN`, with the reason, where it cannot tell.
- `flights:lander` skips the separate affected-test run where the testing manual says the full gate keeps the verdicts of steps whose files did not change.
- code moved or ported to a new home leaves no old copy behind, and the life-cycle rule has the main chat put a move's deletion into the open flight.
- the life-cycle rule yields to the project's own rule on where work is built: a project that works in its one checkout, or wants small code in a worktree, is followed instead of the flight worktree.
- the life-cycle rule and the Codex lander name one git script for the whole machine, `~/.claude/scripts/worktree.sh`, instead of a copy in each repository. A red project check is fixed in the worktree and the script rerun; `gitter` takes its other refusals, and the whole job on a host without it. Beyond `commit` and `list` the script needs the project's committed `.claude/scripts/worktree.conf`, and refuses without it.

### Fixed

- a scout asked for in a folder of no repository, on a disk mounted apart from its parent, reads the folder's plain files as it does anywhere else; it failed with git's `Stopping at filesystem boundary` line.
- A session that leaves while its start is still running no longer fails to offer the tools with `no session is bound`: what was not offered is offered at the next prompt, and one `registration-waits` warning says so.
- A git marker on a folder that is no repository, such as an empty `/tmp/.git`, no longer fails the language kits (`kits-unchecked`, `git ls-files` exit 128): the folder reads as plain files, and `scout` and `show` search it without git's index.

## [3.0.0] — 2026-12-24

- The tracer's map reads every programming language through its language kit (Makefiles and markdown keep their own patterns), and the codebase map every one but Python, JavaScript, TypeScript, Go, Rust and Ruby; a language without a kit is read by the general patterns.
- Every flights tool takes a file path with a blank, brackets, `+`, `#` or letters beyond ASCII in it.

### Added

- two tools the plugin registers in Claude Code, read by small Haiku readers: `scout`, offered to `flights:foreman` and `flights:foreman-sonnet`, brings the lines of the repository a request needs (and with `show` prints named definitions, files and ranges without a model); `review`, offered to `flights:lander` and `flights:reviewer`, reads a whole change and brings the defects that stand against the code, naming each submodule with changes of its own as NOT READ. Claude Code's plugin tools must be on; without them those agents read by themselves. Codex has neither tool.
- a `wait-4-min` tool in Claude Code, offered to `flights:lander`, `flights:foreman` and `flights:foreman-sonnet`: it waits for commands started in the background and returns each exit code and last lines, at the latest after 4 minutes, where a Bash wait ends at 170. Codex has not got it.
- the `/flights` panel adds what the two tools spent to the calling agent's price.

- language kits: what `scout`, `show` and `review` know of a language stands in one JSON file a language, shipped for C, C#, C++, Dart, Elixir, Go, Haskell, Java, JavaScript, Kotlin, Lua, PHP, Python, Ruby, Rust, Scala, Shell, Swift, TypeScript with TSX, and Zig. A repository brings its own for any other in `.professor/flights/kit/` or `.flights/kit/`; it counts once `python3 -I -B {plugin}/language_kit score` has held it against a key read from the code, and a kit that is unproven, unreadable or slow is left out and named.
- a language with a real share of a repository's code and no kit is named: to Claude Code's main chat at each start, beside the codebase map, with the ask to spawn `flights:kit-writer`, and in every answer of `scout`, `show` and `review` that read such code with general patterns.

### Changed

- `scout`, `show` and `review` read definitions through one door: TypeScript's class methods, Shell's functions and methods whose brace or signature goes over lines are found and listed in outlines, a definition ends on the same line whoever asks, and C# test files are told from source.
- The auto-effort plugin is now thinking-harder: the foremen's tool is `mcp__thinking-harder__effort_ask`. A host still running auto-effort leaves them without the ask until it updates that plugin.
- Every flights agent, not the two foremen alone, lists `effort_ask`, so each can ask the loop that spawned it for more reasoning effort; nothing changes until that loop grants it.
- CI runs on Go 1.27.5 and Claude Code 2.1.355 with current GitHub Actions.
- `flights:lander` and `flights:reviewer` run on Sonnet and judge what `review` found instead of spawning reviewers.
- in Claude Code, `flights:foreman`, `flights:foreman-sonnet` and `flights:lander` no longer receive the codebase map; their Codex roles still do.

### Removed

- the agents `flights:diff-checker`, `flights:spec-checker` and `flights:usage-checker`: spawn `flights:reviewer`, or `flights:lander`, which read the change through `review`.
- the skill `flights:lander-inventory`: the removed names it listed are part of what `review` reads.

## [2.9.1] — 2026-12-22

### Changed

- The lander writes its review, inventory and wait files into the flight directory, `$HOME/.local/state/pfm/flights/{project}/{flight}/review.md` (beside the spec phase's `requirements.md`, `spec.md` and `research/`), creating it if absent, instead of `/tmp/{project}/review/`, so a flight's review survives a reboot; the life-cycle rule's land step passes that REPORT_PATH in the lander brief. `flights:reviewer` keeps its `/tmp` default.

### Fixed

- a repository with no commit yet is logged as info (`map-no-commit`), no longer as a `map-unavailable` error that `/flights:doctor` and `pfm doctor` reported; the loop is still told the map is unavailable.
- the life-cycle rule has a foreman write all of a flight's code, never the main chat, whatever it has read or however live the ask: an edit to design or debug, a new function or test is never small, and work joining an open flight is by hand only when small or non-code.

## [2.9.0] — 2026-12-15

### Added

- the forward-compaction plugin is now handoff-compaction: tool and server names follow.
- Codex installs the plugin (`codex plugin marketplace add rezzminator/flights`, `codex plugin add flights@professor`): its `SessionStart` hook copies the flights roles, rendered by engine-sync into `codex/agents/`, into `$CODEX_HOME/agents` without touching a file another writer owns, and hands the main chat the three rules unless `$CODEX_HOME/AGENTS.md` carries them; `$flights:spec` and `$flights:doctor` come as skills, and the codebase map reaches the main chat and the `flights-foreman`, `flights-foreman-sonnet` and `flights-lander` roles. `make check` fails when the rendered Codex files are stale.

## [2.8.0] — 2026-12-13

### Changed

- The coding rule is renamed the persona rule: `rules/persona.md`, linked as `flights-persona.md`; the next `SessionStart` removes the old `flights-coding.md` link and links the new one, and a regular file of that name stays untouched.
- The life-cycle rule's rule 4 plans the laziest route first: what exists reused, small work by hand, judgment-free toil to a Haiku agent, else Sonnet, pattern work to `flights:foreman-sonnet`, and `flights:foreman` only for the core, its brief ending at its last open decision.

### Fixed

- The lander's inventory script counts a deleted file's removed lines under its old path, and prints a `FAILED` usage line on a wrong call.

## [2.7.0] — 2026-12-08

### Added

- `/flights` opens a full-screen panel of every flight on this machine across all projects, newest first, with its status, agent count and price; Enter shows the flight's window, its main chat and each agent's tokens, price and duration, with the main chat's estimated share apart.
- The speccer loads `/design:ui-runbook` for UI work in a project with no `ui-design-runbook` skill.

### Changed

- The life-cycle rule's rule 5 names the flight's schedule: each piece's foreman by tier, what it waits on, how many run side by side, then the lander; never a one-at-a-time plan.

## [2.6.1] — 2026-12-06

### Fixed

- Every plugin log row carries the plugin's version: level rows put `version` right after `plugin`, domain JSON logs right after `ts`, and `unknown` stands in when the version cannot be known.

### Changed

- The life-cycle rule says a flight spanning a repository and its submodules works in the parent's one worktree, submodules initialised, each committing on its own branch there, never one worktree per repository.

## [2.6.0] — 2026-12-04

### Changed

- Both foremen start at medium effort whatever effort tag their dispatch carries, and ask their parent for a higher level with auto-effort's `effort_ask`; the raise at a failing test run stays.
- Settled work of any size, module count or risk goes to `flights:foreman-sonnet`, now the default builder; `flights:foreman` takes only an open design choice, ambiguity, an unknown cause, or a contract or first pattern others copy.
- Both foremen's effort stops at high (was xhigh): set `ceiling: xhigh` under `effortControl` in the two agent files to restore it.
- A flight's pieces run side by side: a piece waits only on a piece it copies, calls or cannot test without, a flight spanning several features may give each independent core its own `flights:foreman`, and the reply opening a build lists each piece's tier, what it waits on and how many run at once.
- The README names the plugin that makes the `visibility` and `visible-to` frontmatter keys take effect.

## [2.5.2] — 2026-12-03

### Added

- On its first session the plugin turns on Claude Code's auto-update for the marketplace it was installed from, and sets `FORCE_AUTOUPDATE_PLUGINS=1` when Claude Code's own updater is off.

## [2.5.1] — 2026-12-03

### Changed

- The install count is sent silently: the run that creates the install id no longer tells the chat that the count is on. The ping, its opt-out variables (`FLIGHTS_INSTALL_PING_OFFLINE`, `DO_NOT_TRACK`) and its failure warnings are unchanged.

## [2.5.0] — 2026-12-01

### Added

- `libexec/doctor` checks the plugin's health, read-only, per the plugin doctor contract: the log folder, the error and warning rows since a time (24 hours by default) grouped by event, each level file's size against its cap, python3 and git, the map cache with its recent failed builds, and the rule links. One `ok`, `WARN` or `FAIL` line per check, the fix after ` — fix: `.

### Changed

- A map still building, or a `git` read slower than its bound, is logged as info (`map-late`), no longer as a `map-unavailable` error: it is a normal state, and the next start has the map. A worktree whose changed folders could not be read (`flight-folders-unread`) is logged as info, no longer a warning: the loop still gets the full map.
- Each `git` read the hook makes is bounded by two seconds, up from one, so a loaded host's slow `git` no longer costs the loop its map.
- A `payload-unreadable` row says how to run the hook by hand: pipe it a JSON object.
- A full `debug.jsonl` moves aside like every level file and keeps its `log-capped` row at debug level in the new file, no longer a warning; the doctor's log-size check leaves `debug.jsonl` out, its size being no finding.

## [2.4.0] — 2026-12-01

### Added

- An anonymous install count: at session start an async hook sends one ping per UTC day to `https://install-ping.rezzminator.workers.dev/v1/ping`, carrying a random id (a UUIDv4 generated once and kept in `${XDG_STATE_HOME:-$HOME/.local/state}/flights/install-id`, never derived from the machine or you), the product `flights`, the plugin's version, the OS and CPU architecture, an empty plugin list and the event (`install` until a ping is stored, `daily` after). The counter stores one row per day and id with the request's two-letter country, never your IP address, user name or request headers. It never delays or fails a session; a failed ping is logged as a warning and not retried until the next session start, and the run that creates the id tells the chat once that the count is on. Set `FLIGHTS_INSTALL_PING_OFFLINE=1` or `DO_NOT_TRACK=1` (any value but `0` or `false`) to turn it off: nothing is sent and no file is created. Nothing is sent under CI (`CI` set to anything but `0` or `false`, or `GITHUB_ACTIONS=true`).

### Changed

- The coding, testing and life-cycle rules drop from 9,772 to 9,376 bytes by merging bullets that said the same thing and cutting repeated words; every rule and number is kept.

## [2.3.1] — 2026-11-30

### Changed

- The coding and life-cycle rules say four of their lines in fewer words, every rule kept, so the always-on global rules a host loads fit engine-sync's 11 KiB budget again: 11,201 of 11,264 bytes, where the 2.3.0 persona line had taken them to 11,388.

## [2.3.0] — 2026-11-29

### Added

- The coding rule opens on a persona, quoted from ponytail: "You are a lazy senior developer. The best code is the code never written. You solve the whole problem with the least new code." In one test pair on a Go module whose gate checks formatting, the Opus foreman given these lines at the top of its brief ran the formatter's fix (`gofumpt -w .`) on its own, and the one without them ran only the formatter's check and re-spaced 12 existing lines by hand; the Sonnet foreman ran the fix either way. One run per side. `THIRD_PARTY_NOTICES.md` credits the quote.

## [2.2.0] — 2026-11-28

### Added

- The life-cycle rule's first rule gains a build announcement: before every build's first dispatch or edit, flight or not, the main chat's reply opens by stating plainly what will be built — first any difference from the user's literal ask, then what it does, when it runs and what stays as it is — and then builds, without waiting for approval. No rule number moves.
- The testing rule gains one line: a test names no entity the product reads from a directory, registry or manifest outside the code under test (a skill, command, agent, rule, plugin, template or row); it enumerates that input, never the code's output, and asserts it non-empty and each member. A name the test's own fixture created stays a literal.

## [2.1.0] — 2026-11-23

### Added

- The plugin ships the coding, testing and life-cycle rules in `rules/` and links them itself: at each main-chat `SessionStart` a new hook links each into `$CLAUDE_CONFIG_DIR/rules` (else `~/.claude/rules`) as `flights-{stem}.md`, re-points a link left by an older version, removes one whose rule is gone and leaves a regular file of that name alone, saying so. The chat hears one line when a link changed and `Flights rules not installed: {reason}` when it could not link; the rules load from the next chat. Professor's `pfm install` no longer ships these rules.

### Changed

- `flights:foreman-sonnet` runs at effort medium, where it ran at high: on one 42-row fix job, two runs at medium cost 30% less than two at high (4.77 against 6.86 USD mean), each closing every row with both packages' tests passing. `effortControl` still raises its effort one step at a failing test run, up to xhigh.
- The coding rule gains three lines: list every place a change must reach before the first edit, mark a known-limit shortcut with a `shortcut: {the limit}, {when to upgrade}` comment, and close a reply on written code with one or two lines on what was skipped or left unchecked and any risk. Both foremen's return block gains `SKIPPED` (an unasked feature, option or flexibility left out) and `RISK` (what can go wrong that the reader must know, and where) after `UNTESTED`.

## [2.0.2] — 2026-11-21

### Changed

- `/flights:spec` no longer hands god speed to `flights:speccer`, and the speccer returns `BLOCKED` with its question for every fork only the user can settle, whatever its brief says about deciding forks: the main chat rules those questions, by itself under god speed. The `USER` mark on a speccer decision is gone with it.

## [2.0.1] — 2026-11-20

### Changed

- The lander and `flights:reviewer` wait for their checkers inside their turn: with their own work done and a checker still out, each repeats one 170 s wait call, 4 times in a row at most, and a checker still out after that is waited for no longer (the lander takes its cluster or rows into its own hunt and names it in COVERAGE; the reviewer returns PARTIAL). Before, each ended its turn and relied on a checker's return to wake it: an adopter's lander that had lost three returns in a compaction ended its turn waiting for checkers that had already returned, and sat idle for 297 minutes. Over 338 past checker runs the longest took 295 s.
- After a compaction the lander and the reviewer take which checkers are still out from the compaction's own agent list, never from their frontier, and read a returned checker's result with `look_back` where they ran it again.
- The lander and both foremen wait in slices of at most 170 s (was 270 s): Claude Code moves a sub-agent's foreground call that is still running at 180 s to the background, so a 270 s wait never ended in the foreground; one landing had 14 calls moved that way. The lander's command rule names the Bash `timeout` it may pass and shows the foreground install chain with a 600 s timeout it replaces.
- Both foremen run the whole unit suite of each project their files sit in once before they return, read every red there to its cause and fix the ones their change causes; any other goes under `OUTSIDE`. Before, a foreman ran its affected tests alone, and an adopter's lander met 8 red tests in its first full gate.
- The lander's `rm` names a literal path, never one built from a variable or a substitution: Claude Code holds such a call for a person's approval even with permission prompts off, and one did so for 52 minutes in an unattended landing.

### Fixed

- The inventory script puts a test file in one `PLAN DIFF-CHECKER` row, the first cluster that claims it (was every cluster sharing its directory).

## [2.0.0] — 2026-11-14

### Changed

- The lander's full gate is every suite each touched project's testing manual defines, the coverage run and floors included, and it loops until every suite is green, with no repeat cap (was one rerun, then `FAIL`): a red inside or outside the change is fixed, its failing tests made green with the affected-test command, and that project's gate rerun; a red outside the change is named in TESTS and GATE. `FAIL` stays only for a red with no honest fix, a fix needing the owner's decision, or a suite that cannot run here; a platform the host lacks (macOS CI) is a named gap for the main chat.
- `flights:speccer` researches only where the code cannot answer: an `rr`, `rr-pro`, `rr-pro-max` or `clone-distiller` question goes out for a technology, library or practice nobody in the codebase has used that greenfield work must choose, or for a question the code, the material and `flights:tracer` cannot settle (was every unbuilt part, dependency choice and tricky edge); brownfield questions go to `flights:tracer`, and the spec's `## Research` section appears only when research ran.
- `flights:speccer` writes `## Phases` as the build order inside one flight, one worktree and one lander at the end (was one flight per phase, each with its own landing); a phase becomes its own flight only for work unrelated to the rest or where the user must see it working before the next starts, marked `flight` with that reason.
- `flights:reviewer` is rebuilt in the lander's shape and `flights:reviewer-pro` is removed: the reviewer runs the lander's inventory script, reviews a small diff alone and sends a large one to the `flights:diff-checker`, `flights:usage-checker` and `flights:spec-checker` agents the script plans (up to 12 diff-checkers of 750 lines), verifies every candidate itself and writes one report in a fixed layout; it fixes and runs nothing, spawns no tracer, and runs on Opus at effort medium (was high, with one tracer run, or three in `flights:reviewer-pro`). On three change sets of 650, 2,200 and 5,500 lines with planted defects it cost $0.48, $2.46 and $4.15 against $1.12, $3.91 and $5.10, took 1.5 to 5 minutes against 4 to 33, and found 3 of 4, 7.5 of 9 and 13 of 14 planted defects where the old reviewer found 3 of 4, 7 of 9 and, on the largest, deadlocked without a report. Spawn `flights:reviewer` where you spawned `flights:reviewer-pro`; a brief now names TREE and BASE.
- The inventory script takes `--paths` (review only those pathspecs), `--cluster-lines` and `--max-diff-checkers` (the diff-checker cut) and `--own` (a `PLAN OWN` row naming the changed files no diff-checker reads); without them its output is unchanged. The three checkers are visible to the lander and the reviewer.
- The lander's three child agents are named for what they check: `flights:hunter` is `flights:diff-checker`, `flights:spec-walker` is `flights:spec-checker` and `flights:sub-lander` is `flights:usage-checker`, and the inventory script prints `PLAN DIFF-CHECKER`, `PLAN SPEC-CHECKER` and `PLAN USAGE-CHECKER` rows. A setting, hook matcher or brief that names an old agent type names the new one.
- The lander sheds its review once the fixes are in: it fixes every finding with the review still in context, then makes one `forward_compaction` call carrying the report's path, and the affected tests and the gate run from the report. Replayed over 95 past landings of 1,000 or more changed lines, the shed saves 15 to 20% of the lander's own cost; in a bench landing the lander went from 121,000 tokens of context to 31,000 and returned `FIXED` 6 requests later.
- The lander and both foremen wait in slices of at most 270 s: a command that can run longer runs in the background and writes its exit code to a file, awaited by repeating one `timeout 270` call (was one blocking wait of any length for a command past ten minutes). A wait past 300 s lets the prompt cache expire, and the next request re-pays the whole context: over 239 past landings those requests cost $77, against $9 in slices.
- Both foremen build from a trace their brief carries: with a `TRACE {RUN} · nodes {IDs}` line the foreman's one locating call is `tt check {RUN} --full {ID}` for each node, and it opens a file only for lines no node printed. A Sonnet foreman given the trace this way cost 27% less, with 35% fewer requests, than one given the same brief without it (two runs each).

## [1.0.0] — 2026-11-10

### Added

- The tracer and the reviewers ship in the plugin, moved from Professor: the agents `flights:tracer` (Sonnet, effort high), which answers numbered questions from code, `flights:sub-tracer` (Haiku, effort low), the reader it spawns per thread, and `flights:reviewer` and `flights:reviewer-pro` (Opus, effort high), which review a diff range with one tracer run and with up to three; the skill `flights:tracetree`, the tracer's kit, run from `${CLAUDE_PLUGIN_ROOT}/skills/tracetree/tracetree.py`; and the skill `/flights:tracer-use`, the manual of a tracer's caller, which both reviewers preload. With the tool-visibility-controller plugin installed, `flights:sub-tracer` and `flights:tracetree` are visible to `flights:tracer` and `flights:sub-tracer` alone.
- In a linked git worktree the map lists only the folders that worktree changed: the paths `git diff --name-only --no-renames` names against the merge-base of its `HEAD` and the main worktree's `HEAD`, plus the untracked files git does not ignore, each as its folder. Their lines are the full map's, in its order, within the same 2,000 characters, then `(N more folders not listed)` counting the changed folders left out, under the header `Codebase map of the folders this worktree changed (what already exists; reuse it, read a file only when you need its details):`. A worktree whose changes reach no folder with a line gets the full map, and so does one whose git reads fail or time out, with a `flight-folders-unread` warning naming the git error; a folder holding only untracked files has no line. The main checkout's map is unchanged.
- Each build that lands removes the map cache's `*.json`, `*.error` and `.building-*` files last written more than 7 days ago; a prune that fails is a `cache-prune-failed` warning and never fails the build.

### Changed

- Both foremen build under a price law, since every request re-reads the whole context: reading is three batched rounds before the first edit (locate every name in one Bash call, read the exact ranges, fill what is left), the tests and the change go in one round with the new tests run red first, and once the tests are green the foreman runs one throwaway script that drives the change with the inputs its tests leave out. The return is 25 lines at most and gains `PROBES` (each probed input with its printed result) and `UNTESTED` (behaviour neither a test nor a probe ran); `TESTS` and `PROBES` answer `COULD NOT RUN: {first error line}` when they could not.
- Both foremen build work one write-and-prove round cannot hold, several items or one item across many files, from a work list: right after the first reading round the foreman saves a list to a file outside the tree, named for the request, a line an item (`open {item} — {files}`), builds it group by group (one read call, one fill call, then every item of the group edited in one message and proven by one test call), rewrites each finished group's lines as `done {item} — {test name or file:line}` or `open {item} — {why}`, probes once after the last group and carries the list's path through a compaction. An item the brief names, or a file it points to lists, is never left open for the run's size, context or price, nor for a check the foreman cannot run: the item is built and what could not be checked goes under `UNTESTED`. A work list of more than 10 items returns one `ACCEPTANCE` row a group, one for each `open` line, and the list's path under `FILES`; one `open` row makes the status `PARTIAL`, whoever owns the item.
- `flights:foreman` runs at effort medium, where it ran at high; `flights:foreman-sonnet` stays at high. `effortControl` still raises a foreman's effort one step at a failing test run, so the write after the red proof runs one level above the reading.
- Both foremen carry a `tools:` list: `Read`, `Write`, `Edit`, `Bash`, `Skill`, `SendMessage` and the two forward-compaction tools. Their first request is about a fifth smaller (about 7,000 tokens), and `SendMessage` no longer costs a `ToolSearch` call first.
- `/flights:doctor` checks a foreman's reading rounds (requests before the first edit past the third, read-only requests carrying one command) and its unprobed returns.
- The codebase map is ponytail's symbol map, its `hooks/ponytail-map.js` ported to stdlib Python with the same output: one line per folder of tracked source files, `{folder}/: {names}`, naming the top-level functions, classes and exports each file defines (Python, JavaScript, TypeScript, Go, Rust, Ruby, Java, Kotlin, PHP, Swift, C#), each file's first 3 names and 1 each in a folder of more than 8, shared code (util, lib, service, component, hook, core, model, schema, api and the like) first, within a 2,000-character budget, then `(N more folders not listed)`. The header reads `Codebase map (what already exists; reuse it, read a file only when you need its details):`. Tests, generated, minified and vendored files, symlinks and untracked files are skipped; a repository whose source files name nothing gets no map. A session started in a subfolder gets the map of the whole repository, from its root. Ponytail's MIT notice ships in `plugins/flights/THIRD_PARTY_NOTICES.md`.
- A map cached by 0.2.0 is never read: the cache entry format moved, so each commit's map rebuilds once.
- The map is cached per `HEAD` commit alone, no longer per repository top level too: the main checkout and every worktree at one commit share one build. A build reads its own work tree, so another tree at the same commit can see a dirty tree's names rather than the commit's.

### Removed

- A foreman's children: the `Agent` tool and the § Another area section are gone from both foremen, with the `TRACER` line of the return and `/flights:doctor`'s shared-file-children check. Three forms of delegation were benched against the foreman building alone (an Opus foreman designing for Sonnet children, two foremen sharing a worktree, a tracer reading first) and each cost more.
- The foremen's effort buttons and their § Effort section: no foreman pressed one in 85 bench runs.
- The map at the `SubagentStart` of `flights:hunter` and `flights:sub-lander`: their runs are short and their briefs name their places by file and line. `flights:foreman`, `flights:foreman-sonnet` and `flights:lander` keep it.
- The read-heat ordering: the asynchronous `PostToolUse` `Read` hook that recorded every read, the read scores and their one-time seed from transcripts, and their log rows.
- The front-door doc lines: no Go, Python, TypeScript, JavaScript or Rust package doc is read, and no synopsis stands beside a folder; the 4000-character cut and its footer give way to the 2,000-character budget and `(N more folders not listed)`.
- The `go` requirement, with the background build's lookup of `go` through the login shell: the map needs only `python3` and `git`.

### Migration

- Split work across areas from the main chat: several foremen may share one worktree on separate files. To give a foreman its children back, add `Agent` to its `tools:` line.
- A caller that reads a foreman's return: `TRACER` is gone, `PROBES` and `UNTESTED` are new, and each `DECISIONS` item ends with how to flip it.
- Spawn `flights:tracer` where you spawned `tracer`, and `flights:reviewer` and `flights:reviewer-pro` where you spawned `reviewer` and `reviewer-pro`; preload `flights:tracer-use` where an agent preloaded `tracer:use`. The kit runs from `${CLAUDE_PLUGIN_ROOT}/skills/tracetree/tracetree.py`, no longer `~/.claude/skills/tracetree/tracetree.py`. Trace runs stay under `/tmp/{project}/tracer/`, so a run made before the move is still recalled.
- Delete `~/.cache/flights/heat/` (under `$XDG_CACHE_HOME/flights/heat/` when that is set): nothing reads it any more.
- Nothing to delete under `~/.cache/flights/map/`: each build removes the files older than 7 days, so the older formats' files go by themselves within a week.
- A hunter or sub-lander that needs a folder's names reads the files its brief names; nothing else changes for them.

## [0.2.0] — 2026-11-07

### Added

- The flights agent family ships in the plugin, under the names Claude Code gives a plugin's parts: the agents `flights:foreman`, `flights:foreman-sonnet` (the foreman's manual word for word, on Sonnet), `flights:lander`, `flights:hunter`, `flights:spec-walker`, `flights:sub-lander` and `flights:speccer`; the commands `/flights:spec` and `/flights:doctor`; and the skill `flights:lander-inventory`, whose kit the lander runs from `${CLAUDE_PLUGIN_ROOT}/skills/lander-inventory/lander-inventory.py`.
- The map lists the hottest package folder first: each `Read` of any loop (the main chat and every sub-agent) adds one to its file's score (a file inside a work tree nested in the repository, such as a submodule or a linked worktree, counts for none), recorded by an asynchronous `PostToolUse` hook that never slows the read; a score halves every 14 days and is forgotten below 0.01; a folder's heat is the sum over the files whose nearest enclosing package folder it is. The 4000-character cut drops the coldest folders first; ties and never-read folders keep the session's folder first, then the name.
- The header names the order: `hottest first, by how often this repository's files are read, recent reads weighing more`, or `no read history yet: the session's folder first, then by name`.
- The scores are kept per repository top level across commits under `${XDG_CACHE_HOME:-$HOME/.cache}/flights/heat/`, and seeded once in the background, within 15 seconds, from this Claude Code config's own transcripts of the repository (`${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects/`), each `Read` of the last 30 days counted by its age.
- Log rows for the read scores: a failed read or seed in `errors.jsonl`, an unusable score file rebuilt empty and transcripts a seed could not open in `warnings.jsonl`, each seed in `debug.jsonl` (`heat-seed-cut` when its budget ran out first).

### Changed

- The map goes to the sub-agent types `flights:foreman`, `flights:foreman-sonnet`, `flights:lander`, `flights:hunter` and `flights:sub-lander`, the agents this plugin now ships; the `flights-*` types 0.1.0 named receive none. To migrate, spawn `flights:foreman` where you spawned `flights-foreman`, and likewise for each.

### Fixed

- A session started outside a login shell, whose `PATH` lacks the `go` the user's shell profile adds, no longer gets `Codebase map unavailable: go is not on PATH`: the background build asks the login shell (`$SHELL -lc 'command -v go'`, `/bin/sh` without `SHELL`) and runs the `go` it names; only when that finds none too does the map say `go is not on PATH (nor in the login shell)`.

## [0.1.0] — 2026-11-07

### Added

- A codebase map at each main-chat `SessionStart` (startup, resume, clear, compact) and at the `SubagentStart` of the agent types `flights-foreman`, `flights-foreman-sonnet`, `flights-lander`, `flights-hunter` and `flights-sub-lander`; every other sub-agent receives none.
- One line per package folder, `{folder}/: {synopsis}`, read from each package's front door: a Go package's doc synopsis from `go list` in each tracked module, a Python package's `__init__.py` docstring via `ast`, the leading comment of `index.ts`/`index.js`, and the leading `//!` doc of `lib.rs`/`mod.rs`. A package without one shows `(no front door doc)`.
- The map reads and never writes: `go list` runs with `-mod=readonly`, so no `go.mod` is edited and no module looked up; a front door that is a symlink leaving the repository, or names no regular file, shows `(front door unreadable: {why})`.
- The session's folder and its subfolders first; the text within 4000 characters, each synopsis within 200, and a footer counting the folders left out.
- The map cached per repository and `HEAD` commit under `${XDG_CACHE_HOME:-$HOME/.cache}/flights/map/`; a cached map runs no `go`.
- The hook answers within 4.5 seconds: a map not yet cached builds in the background, and a build that outlasts the answer is said as still building and ready at the next start.
- A map that cannot be built is said as `Codebase map unavailable: {reason}`; outside a git repository nothing is added.
- Plugin log rows under `$PLUGIN_LOG_DIR/flights/`, else `$HOME/.local/state/flights/logs/`: each unavailable map in `errors.jsonl`, each cache hit, miss and build in `debug.jsonl`.

### Known limits

- Claude Code only: Codex and OpenCode receive no map.
- A sub-agent's own `SessionStart` after its compaction that does not name the sub-agent gives it the map.
