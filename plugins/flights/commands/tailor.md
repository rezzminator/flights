---
name: flights:tailor
description: 'USER-ONLY — /flights:tailor [lane | status]: finds a job this project''s agents keep repeating, builds a cheaper way to do it, and keeps that only when it beats the standard agent on real past runs. No argument picks the lane from the transcripts; a lane''s name resumes or rechecks it; status lists every lane. Returns KEPT or DROPPED with both prices.'
argument-hint: '[lane | status]'
disable-model-invocation: true
---

# Tailor — a cheaper way, proven on the past

A lane is a job that repeats; a job is one past run of it; an arm is one way of doing it, `standard` or yours. You choose the lane, write its check and its arm, and let the code replay and rule. Held jobs are past runs kept out of your sight: you learn their number and their scores, never their briefs or files, before the verdict.

Input: $ARGUMENTS. `TAILOR` stands for `python3 -I -B ${CLAUDE_PLUGIN_ROOT}/tailor`, `ROOT` for the project's main checkout, absolute; write both out in full in every call. `status` → run `TAILOR status ROOT`, reply with its lines, stop. A lane's name → `TAILOR status ROOT` first, then go on at the first step whose result is missing; a stale lane at step 5.

## 1 Pick the lane

`TAILOR mine ROOT --days 60`. A lane is worth a study when all four hold:

- It repeats: 20 runs or more, and still running in the last two weeks.
- It costs: what it could save in two months exceeds the study's price (step 5).
- Its brief fixes the outcome: the run looks up and applies, it decides nothing others build on.
- A script can tell a right result from a wrong one. "Reads well" is no check: leave such a job alone.

Take the one with the most dollars. None → say which condition each candidate fails and stop: no lane is a result.

## 2 Cut the jobs

Write `lane.json` in `.professor/flights/lanes/{lane}/` where the project has a `.professor` folder, else `.flights/lanes/{lane}/`:

```json
{"lane": "prompt-line", "job": "replace one sentence of a prompt file", "standard": "editor",
 "select": {"agent": "editor", "since": "2026-01-31", "match": "regex on the brief", "skip": "regex", "most_files": 1, "most_held": 12},
 "rewind": "edit", "check_seconds": 120, "run_seconds": 1800, "verdict": null}
```

`rewind` is `edit` for a run that changed files with the edit tools, `commit` for one that made one commit. `TAILOR jobs ROOT {lane}` rebuilds each run's starting state and prints the practice jobs, the number of held ones and why the rest could not be rewound; `most_held` (optional, at least 3) caps the held jobs, picked by id, so the study's price has a ceiling. Read every practice brief: one that is another kind of job means `match` or `skip` is wrong; fix it and run `jobs` again. A run that leaned on somebody's uncommitted work, such as one inside an open build worktree, is no job either, nor is one whose brief points at a file the rebuilt copy lacks (a scratch file under `/tmp`, a log, another worktree): a careful agent refuses it and a careless one passes. Nor is one whose brief orders more than the lane's job. Skip all of these by what their brief says, before any held replay. Fewer than 3 held jobs, or one reason dropping most runs → the lane cannot be judged: stop and say so.

## 3 Write the check

`check`, executable, in the lane folder: called as `check JOBDIR TREE`, exit 0 pass, 1 fail with the reason on its last line, anything else means the check broke. JOBDIR holds `job.json`, `brief.md`, `before/`, `after/` and `return.md`, the agent's last message; TREE is the project as the arm left it. It judges what the brief asked for, never likeness to the recorded result: another wording that holds every fact passes, a changed line nobody asked for fails.

Prove it with two script arms, which cost nothing: `arms/landed/run` puts the recorded result in place, `arms/idle/run` does nothing. `TAILOR replay ROOT {lane} landed --sets 1` and `idle` alike, once with `--practice`, once with `--held`: landed passes every job, idle fails every job. Then break one practice result by hand the way a careless agent would, and see the check fail it. Delete both arms.

## 4 Build the arm

Take the first rung that can do the practice jobs whole:

1. A script alone, `arms/{arm}/run`, called with JOBDIR in the project's root: the brief already holds every value the job needs. From JOBDIR it uses only what the brief holds: a value of `job.json` that records the result (`message`, `paths`, `targets`, `landed`) only where every job's brief, practice and held, states it word for word.
2. The cheapest model with a script that finds, applies and verifies, so the model only reads the brief and calls it.
3. The next model up with that script.

An agent arm is `arms/{arm}/tree/`, laid over the project's root: its definition at the standard agent's own path and name, its scripts where the project keeps scripts. Write the definition from the practice briefs and the standard agent's rules that bear on this job alone. A small model's cost rises with its context and its rounds: give it one command per step, never a manual to read. When the job turns out bigger than the lane, the arm returns `NOT THIS LANE: {why}` with nothing changed.

`TAILOR replay ROOT {lane} {arm} --practice --sets 1`, read each failure's transcript, fix the cause, repeat: 3 rounds at most, then the next rung. A fix names the kind of job, never the one job that failed.

## 5 Price it, then judge

The held replay costs `held jobs × 3 sets × (the standard's median dollars + the arm's)`. Tell the user that figure and what the lane costs a month, and go on at their word; under god speed go on when a month's saving covers it.

`TAILOR replay ROOT {lane} standard --held`, the same for the arm, then `TAILOR verdict ROOT {lane} {arm}`. A replay picks up where it stopped; an `error` is run again, never counted. The verdict judges twice, over all held jobs and without the suspects (a held job no standard run passes in any set: its rebuilt start probably lacks what the original had), and KEPT needs both; it gives no ruling when half or more of the held jobs are suspects or fewer than 3 are left without them. Before an arm is kept, read the standard's failed runs: a refusal that was right is no win but a `skip` in `lane.json` and a study on new unseen jobs. Of two KEPT arms the one with more passes without the suspects is installed, the cheaper one only on a tie.

A dropped arm is not tuned on what the held jobs showed. A new try needs held jobs recorded after this verdict.

## 6 Keep or drop

- KEPT: put the arm where the project's next real job meets it. An agent goes to `.claude/agents/{lane}.md` under its own name, its `description` naming the job and `Not for {the rest} → {standard}`; a script goes to the project's scripts. Then change the one sentence that sends this job to the standard agent today. A file the project reserves for another agent is written by that agent. The lane folder is committed with it.
- DROPPED: nothing is installed. Delete the arm, keep `lane.json` with its verdict: it stops the next study of the same idea.

## Return

```text
{KEPT | DROPPED | NO LANE: the reason} · {lane}: {the job in one phrase}
STANDARD {passes} of {runs} · ${a set} a set · ARM {passes} of {runs} · ${a set} a set, {model or script}
SAVES ${a month} a month at the last two months' pace · STUDY COST ${n}
WHERE {what was installed and what sends the job there | nothing}
UNCHECKED {jobs that could not be rewound and why; what the check cannot see}
```
