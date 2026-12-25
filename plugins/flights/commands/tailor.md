---
name: flights:tailor
description: 'USER-ONLY — /flights:tailor [ROOT] [--since D]: finds the small jobs this project''s agents do by hand in every flight, prices them, and builds and proves a script for each that pays; `report [ROOT]` prints what the tools saved. /flights:tailor → flights:toil-reader → flights:toil-judge → flights:foreman, flights:foreman-sonnet → flights:lander.'
argument-hint: '[ROOT] [--since D] | report [ROOT]'
disable-model-invocation: true
---

# Tailor — this project's own tools, out of its own past

Your context is the costly one here: files travel by path. You read what the steps print, never a digest, a row, a case or a chore's brief.

Input: $ARGUMENTS. ROOT is the project's main checkout, absolute; none given, the one of the working directory. `TOIL` stands for `python3 -I -B ${CLAUDE_PLUGIN_ROOT}/toil`, `TOOLS` for `python3 -I -B ${CLAUDE_PLUGIN_ROOT}/project_tools`; write both out in full in every call. A verb that fails for a reason no step names ends the study with its error, never with "nothing found".

`report` → run `TOIL report ROOT`, reply with its lines, stop.

## 1 Survey

`TOIL survey ROOT`, with `--since D` when given. `NO HISTORY {n} runs` → say that this project has too few past runs to learn from, and stop. Otherwise its output names the study folder, STUDY below, and the batch files. Tell the user in one line how many runs are read and the readers' estimated price, and go on.

## 2 Read

One `flights:toil-reader` per batch file, all in one message, each prompt one line: `BATCH: {path}`. End your message; the returns arrive on their own. `grep -H . STUDY/batches/*.txt` prints each batch's runs: a return that names any other run, or leaves one of them out, is a fault, given in the reply. Every `NO ROWS` run, and every run missing from its own reader's return or whose reader never returned, goes by name, one a line, into `STUDY/batches/again.txt`, for one fresh reader, its prompt and check the same; wait for its return before § 3. A run without rows after that is left out and named in the reply.

## 3 Price

`TOIL price STUDY --totals` prints the totals and the gaps; every row goes to `STUDY/priced.json`. More than half of the runs read stand under `NO ROWS` → stop and say so.

## 4 Judge

One `flights:toil-judge`: `STUDY: {path}`, `ROOT: {path}`. `NOT ACCEPTED`, `NOT SAVED`, `FAILED`, or no return → one fresh judge given that line; again → stop, and give the totals of step 3 and what failed.

## 5 Choose

`TOIL chores STUDY` prints, per chore and for all together, the dollars and minutes saved. Its first line says how far the rebuilt bill is from the real one: a saving smaller than that gap is none.

Take a chore when its saving, at the pace of the surveyed days, repays its building within a month: one foreman's run and its share of one lander, each at the median `TOIL report ROOT` prints for its type. Minutes count beside dollars where agents wait on them. A tool that stands already (`TOOLS list ROOT`) is not built twice: a chore it should have answered is a change to that tool.

Open the reply with the table: chore, saving, building cost, taken or left and why, then the judge's causes with their owners. Go on without asking. None taken → that table is the result: go to § Reply.

## 6 Build

1. One worktree for all tools, as the flights life-cycle rule makes it: WORKTREE. Then `TOOLS place WORKTREE`, which writes the guard.
2. Per chore: `TOIL brief STUDY {chore} WORKTREE > STUDY/brief-{chore}.md`. The held cases go to `STUDY/held/{chore}.json`; no builder's prompt names that folder.
3. Where `TOOLS list ROOT` shows no tool yet, the dearest chore goes first and alone to one `flights:foreman`: the others copy it and start once § 7 finds it `PROVEN`. Every other chore gets a `flights:foreman-sonnet`, all side by side. Prompt: the brief's path as the work, WORKTREE, the tool's own folder and the door's file as all it writes, `prove` as the acceptance, the finished tool to copy, and the agents whose tool goes behind the same door.

## 7 Prove

Per tool, by you, never taken from a return: `TOOLS prove WORKTREE {chore} --held STUDY/held/{chore}.json`.

- `PROVEN` → it lands.
- `NOT PROVEN` → its builder gets the fault lines once, as printed (`SendMessage`): a held case's line names only the kind of its fault, and you add nothing to it. Prove again. Still `NOT PROVEN` → the tool is dropped: the builder deletes its folder and takes back its change to the door. Where that was the first tool, the next chore takes its place.
- Exit 2 with `DISPUTED {case}: {file}.json` → the tool or the held case is wrong. Per such line, one fresh `general-purpose` agent, neither the tool's builder nor the judge, gets that file's path and the next bullet, nothing more: never whose answer is whose, never the tool. Then prove again: `prove` runs its script and settles the case. `NOT JUDGED: the witness … settles nothing` → delete that `.sh`, one more fresh agent; again → the tool is dropped. A disputed case is never changed or removed.
- The witness: write `{file}.sh` beside `{file}.json`, opening nothing else in that folder: `sh` text that works the answer out by hand from the files in the working directory (the question's arguments are `$1`, `$2`, …), prints it as the two answers are written, one line each, and ends with exit 0, or 1 where the answer is a red. It neither handles nor mentions what the question's `break` spoils: `prove` runs it on the whole files too and compares.
- Any other exit 2: it could not judge. Mend what it names and prove again.
- No exit 2 is a try of the builder's, and none of its lines goes to the builder.

## 8 Land

One `flights:lander` for WORKTREE, INTENT the paths of the briefs and the foremen's returns. A file of a tool it changed voids the proof, so after its return run `TOOLS prove WORKTREE {chore}` for every tool: one that fails goes through § 7 again, and the merge, as the rule says, waits until each that is left is `PROVEN`. No tool proven → no lander: close the worktree unmerged as the rule says.

## Reply

```text
TAILORED {n} tools | NOTHING BUILT: {why} · {STUDY}
TOOL {name}: {the question it answers} · saves ${n} and {n} min in {the surveyed days} · {n} cases, {n} held{, UNOBSERVED {n}: what it read was not fully watched}, as § 7 printed them
DROPPED {name}: {the fault that stood after the second try, or the dispute no witness settled}
LEFT {chore}: {why no tool pays}
CAUSE {what} · {what its rows cost} · {who can end it}
NOT READ {runs left out, and why} | none
FAULT {batch file}: {the runs its reader named beyond the batch, or left out} | none
COST ${n} the readers, as the survey estimated, and {n} agents that judged, built, settled disputes and landed
```

End with the day from which `/flights:tailor report` can say what the tools really saved: after about 10 flights.
