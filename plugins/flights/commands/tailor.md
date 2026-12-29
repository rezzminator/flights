---
name: flights:tailor
description: 'USER-ONLY — /flights:tailor [ROOT] [--since D]: sets a project up for the flights agents, and run again repairs and extends what it made: its home and guard, the prompts that conflict with flights'' own, one test command that runs what a change needs, measured and proven, and a script for each small job past flights did by hand; `report [ROOT]` prints what the tools saved. /flights:tailor → flights:foreman, flights:foreman-sonnet, pcm → flights:toil-reader → flights:toil-judge → flights:lander.'
argument-hint: '[ROOT] [--since D] | report [ROOT]'
disable-model-invocation: true
---

# Tailor — a project made ready for flights

Your context is the costly one here: files travel by path. You read what the steps print, never a digest, a row, a case, a chore's brief or a project's test code.

Input: $ARGUMENTS. ROOT is the project's main checkout, absolute; none given, the one of the working directory. `TOIL` stands for `python3 -I -B ${CLAUDE_PLUGIN_ROOT}/toil`, `TOOLS` for `python3 -I -B ${CLAUDE_PLUGIN_ROOT}/project_tools`; write both out in full in every call. A verb that fails for a reason no step names ends its section with its error, never with "nothing found"; the next section still runs, but one that fails in § 1 ends the run: nothing after it works without the home. Every prompt you give a builder or a lander opens with the line `SET UP BY THE TAILOR COMMAND`, which keeps their runs out of the history § 4 studies.

`report` → run `TOIL report ROOT`, reply with its lines, stop. ROOT is no git repository → say so, stop.

§ 1 to § 3 write scripts and prompts: on ROOT's current branch, no worktree, no lander. Each ends in one commit of only the files it wrote; of HOME only `run` and `tools/`, the rest of it being local: by `gitter`, given their paths; no such agent → `git commit -m "{what}" -- {paths}`, the new ones `git add`ed first. Files the user had changed already: your edit goes in, the commit leaves that file out, and the reply names it.

Go on without asking, from section to section.

## 1 Home

`TOOLS place ROOT` makes the home, HOME below (`.professor/.flights` where ROOT has a `.professor/`, else `.flights`), and writes or updates its guard, `run`. Then `TOOLS list ROOT`: what stands. A `LEFT OUT` or `STALE` line of the tool `test` is § 3's. Every other tool it names, listed or `LEFT OUT`: `TOOLS prove ROOT {name}`, since the list checks only a tool's own files and one can stand there and be broken; a proof is all that a tool needs whose surroundings changed; `NOT PROVEN` → one `flights:foreman-sonnet`, given ROOT, the tool's folder as all it writes, the fault lines, `${CLAUDE_PLUGIN_ROOT}/toil/contract.md` and `PROVEN` as its acceptance. You prove it again; a second `NOT PROVEN` → the reply says `BROKEN`, and the guard goes on refusing it.

## 2 Prompts

Flights' own prompts decide how work runs: the life-cycle rule (in the description of `open-flights`, else `${CLAUDE_PLUGIN_ROOT}/rules/life-cycle.md`) and `${CLAUDE_PLUGIN_ROOT}/agent-rules/code.md`. Read both. Then read every text of ROOT that orders an agent:

- each `CLAUDE.md`, `CLAUDE.local.md` and `AGENTS.md` at any depth, and the files they import; `.claude/{rules,agents,commands,skills}`, `.codex/`, `.opencode/`, `.cursor/rules`, `.github/copilot-instructions.md`;
- what its scripts, git hooks and Claude Code hooks print: grep them for sentences that tell the reader what to run or do next.

Judge each order, not each file:

| The order | What becomes of it |
| --- | --- |
| when to run which tests ("the full suite before every commit") | the order goes; its command stays, as a fact labelled by what it covers: `Full suite, every package: make test` |
| who builds, reviews, tests, commits or lands, in which tree, with which agents | goes where flights decides it otherwise or the same; a project's own place to build stays |
| how code and tests are written, and it says what `code.md` says, or the reverse | goes |
| a convention of this project's code, a fact, a command | stays |
| a guard on data, merges, publication, money or secrets ("never merge while the data check is red") | stays word for word |

In doubt it stays, and the reply names it. A line that holds two of these is split, and only its first part changes. Nothing else in the file is touched: no tidying, no new structure. A generated file (`AGENTS.md` beside an engine-sync, a render) is changed in its source, then rendered by the project's own command. A script's printed order changes in its text alone.

Is there a `pcm` agent, one `pcm` makes all changes to prompt files, given each file with its exact old and new text; else you make them yourself. Read each changed line from disk before you report it. Where the project has a check that its rendered prompt files (`AGENTS.md`, `.codex/`, `.opencode/`) match their sources, it passes before this section's commit, faults that stood before included.

## 3 Tests

No test file and no runner in ROOT → `NO TESTS`, go to § 4.

- **A runner of the project's own** that already runs what a change needs, one test and everything, each by one command: run the three, time them, build nothing. The facts of § 3's last paragraph name its commands.
- **No `HOME/tools/test/suites.json`** → one `flights:foreman`. Its brief: `ASKED`: a `suites.json` for ROOT, made as `${CLAUDE_PLUGIN_ROOT}/project_tools/suites.md` says, every suite of the project in it or named with why not, `PROVEN` as its acceptance; it writes on ROOT's current branch and in no worktree: `HOME/tools/test/`, and what the runners need for picking and reports (a package, a config line, an ignore line); it changes no test. `GUESSED`: which runners you saw.
- **One stands, and § 1 named it `LEFT OUT` or `STALE`** → `TOOLS prove ROOT test` first: it brings the runner up to date and is all that a changed config needs. `NOT PROVEN`, or a `STALE` line that `TOOLS list ROOT` still prints → one `flights:foreman-sonnet`: the same brief, those lines, and the order to repair and extend that file, never to start anew.
- **One stands and nothing is named** → a suite can still be new without a file that looks like a test: compare the project's test commands with the file's suites. All there → nothing to do; one missing → the `flights:foreman-sonnet` of the bullet above, that suite named.

After a builder's return you prove it yourself: `TOOLS prove ROOT test`, in the background, its output to a file, which you read once the run has ended. `PROVEN` → keep its `TIME`, `SLOWER` and `SLOWEST` lines for the reply; a `SLOWER` suite goes back to its builder once, for a cheaper selection or none. `NOT PROVEN` → the fault lines go to the builder once (`SendMessage`), then prove again; still → `BROKEN`: the guard refuses the tool and names the commands by hand.

Then, where the tool `test` is `PROVEN`, ROOT's root `CLAUDE.md` (`AGENTS.md` where only that stands) gets these facts, by § 2's hand, in the section that names its test commands, each once; a rerun changes what is no longer so:

```text
- Tests of a change: `HOME/run test` · one file or test: `HOME/run test PATH[::NAME]` · full gate, every suite: `HOME/run test --all`
- Not in it: {suite}, {its command}, {why}
```

A check that is no test and that the old full command held (types, lint, a build) stays named beside them by its own command: the full gate is both.

A runner of the project's own: its three commands stand there instead. `BROKEN`: no `run test` line is written, and those a former run wrote give way to the commands by hand.

## 4 Chores

The small jobs past flights did by hand, each priced; a script for every one that pays.

### 4.1 Survey

`TOIL survey ROOT`, with `--since D` when given. `NO HISTORY {n} runs` → too few past runs to learn from: `NOTHING BUILT` says so, and only this section ends. Otherwise its output names the study folder, STUDY below, and the batch files. Tell the user in one line how many runs are read and the readers' estimated price, and go on.

### 4.2 Read

One `flights:toil-reader` per batch file, all in one message, each prompt one line: `BATCH: {path}`. End your message; the returns arrive on their own. `grep -H . STUDY/batches/*.txt` prints each batch's runs: a return that names any other run, or leaves one of them out, is a fault, given in the reply. Every `NO ROWS` run, and every run missing from its own reader's return or whose reader never returned, goes by name, one a line, into `STUDY/batches/again.txt`, for one fresh reader, its prompt and check the same; wait for its return before § 4.3. A run without rows after that is left out and named in the reply.

### 4.3 Price

`TOIL price STUDY --totals` prints the totals and the gaps; every row goes to `STUDY/priced.json`. More than half of the runs read stand under `NO ROWS` → end this section and say so.

### 4.4 Judge

One `flights:toil-judge`: `STUDY: {path}`, `ROOT: {path}`. `NOT ACCEPTED`, `NOT SAVED`, `FAILED`, or no return → one fresh judge given that line; again → end this section, and give the totals of § 4.3 and what failed.

### 4.5 Choose

`TOIL chores STUDY` prints, per chore and for all together, the dollars and minutes saved. Its first line says how far the rebuilt bill is from the real one: a saving smaller than that gap is none.

Take a chore when its saving, at the pace of the surveyed days, repays its building within a month: one foreman's run and its share of one lander, each at the median `TOIL report ROOT` prints for its type. Minutes count beside dollars where agents wait on them. A tool that stands already (`TOOLS list ROOT`) is not built twice: a chore it should have answered is a change to that tool.

The reply's table: chore, saving, building cost, taken or left and why, then the judge's causes with their owners. Go on without asking. None taken → that table is the result: go to § Reply.

### 4.6 Build

1. One worktree for all tools, as the flights life-cycle rule makes it: WORKTREE. Then `TOOLS place WORKTREE`, which writes the guard.
2. Per chore: `TOIL brief STUDY {chore} WORKTREE > STUDY/brief-{chore}.md`. The held cases go to `STUDY/held/{chore}.json`; no builder's prompt names that folder.
3. Where `TOOLS list ROOT` shows no tool but `test` yet, the dearest chore goes first and alone to one `flights:foreman`: the others copy it and start once § 4.7 finds it `PROVEN`. Every other chore gets a `flights:foreman-sonnet`, all side by side. Prompt: the brief's path as the work, WORKTREE, the tool's own folder and the door's file as all it writes, `prove` as the acceptance, the finished tool to copy, and the agents whose tool goes behind the same door.

### 4.7 Prove

Per tool, by you, never taken from a return: `TOOLS prove WORKTREE {chore} --held STUDY/held/{chore}.json`.

- `PROVEN` → it lands.
- `NOT PROVEN` → its builder gets the fault lines once, as printed (`SendMessage`): a held case's line names only the kind of its fault, and you add nothing to it. Prove again. Still `NOT PROVEN` → the tool is dropped: the builder deletes its folder and takes back its change to the door. Where that was the first tool, the next chore takes its place.
- Exit 2 with `DISPUTED {case}: {file}.json` → the tool or the held case is wrong. Per such line, one fresh `general-purpose` agent, neither the tool's builder nor the judge, gets that file's path and the next bullet, nothing more: never whose answer is whose, never the tool. Then prove again: `prove` runs its script and settles the case. `NOT JUDGED: the witness … settles nothing` → delete that `.sh`, one more fresh agent; again → the tool is dropped. A disputed case is never changed or removed.
- The witness: write `{file}.sh` beside `{file}.json`, opening nothing else in that folder: `sh` text that works the answer out by hand from the files in the working directory (the question's arguments are `$1`, `$2`, …), prints it as the two answers are written, one line each, and ends with exit 0, or 1 where the answer is a red. It neither handles nor mentions what the question's `break` spoils: `prove` runs it on the whole files too and compares.
- Any other exit 2: it could not judge. Mend what it names and prove again.
- No exit 2 is a try of the builder's, and none of its lines goes to the builder.

### 4.8 Land

One `flights:lander` for WORKTREE, INTENT the paths of the briefs and the foremen's returns. A file of a tool it changed voids the proof, so after its return run `TOOLS prove WORKTREE {chore}` for every tool: one that fails goes through § 4.7 again, and the merge, as the rule says, waits until each that is left is `PROVEN`. No tool proven → no lander: close the worktree unmerged as the rule says.

## Reply

```text
READY {ROOT}: home {HOME}, guard {n} · commits {hashes}
OLD {file}: {text as it stood}
NEW {the text now, or "gone"} · {which of flights' decisions it met}
KEPT {file}: {a guard, or an order left in doubt} · {why} | none
TESTS {n} suites · before {n}s, everything {n}s, a change {n}s ({n} of {n} tests){, or "its whole suites" where no suite has an `affected` command}, one test {n}s | NO TESTS | OWN RUNNER {its three commands}
SLOWEST {seconds} {suite} {test}
REPAIRED {tool}: {what had broken or gone stale, what was added} | none
BROKEN {tool}: {the fault that stands} | none
TAILORED {n} tools | NOTHING BUILT: {why} · {STUDY}
TOOL {name}: {the question it answers} · saves ${n} and {n} min in {the surveyed days} · {n} cases, {n} held{, UNOBSERVED {n}: what it read was not fully watched}, as § 4.7 printed them
DROPPED {name}: {the fault that stood after the second try, or the dispute no witness settled}
LEFT {chore}: {why no tool pays}
CAUSE {what} · {what its rows cost} · {who can end it}
NOT READ {runs left out, and why} | none
FAULT {batch file}: {the runs its reader named beyond the batch, or left out} | none
COST ${n} the readers, as the survey estimated, and {n} agents that built, judged, settled disputes and landed
```

One `OLD` and `NEW` pair per change, every change, whole. The lines of a section that did not run stay out, but its reason. Times are `prove`'s, measured in one sitting. Where tools were built, end with the day from which `/flights:tailor report` can say what they really saved: after about 10 flights. Then say in one line that running it again repairs and extends all this.
