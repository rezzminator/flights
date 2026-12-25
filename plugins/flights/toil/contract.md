## The contract your tool keeps

The one law: a tool never fails silently. "Found nothing" and "could not look" are two different answers, and code tells them apart.

### The files

`{tool_folder}/tool.json`; the name `{name}` matches `[a-z][a-z0-9-]{1,31}`:

```json
{"says": "the question it answers, one line, 160 characters at most",
 "use": "{name} ARG [ARG ...]",
 "run": ["python3", "-I", "-B", "{tool}/{name}.py"],
 "seconds": 60,
 "needs": ["git"],
 "depends": ["go.mod"],
 "by_hand": "what an agent does instead when the tool refuses",
 "chore": "the job, as a verb and its object",
 "built": "YYYYMMDD-HHMM"}
```

- `{tool}` in `run` is written as it stands: the guard fills it in.
- `needs`: the commands the tool starts. `depends`: globs of the files whose shape it relies on (a runner it parses, a config it reads), never the files it answers about. A glob that matches nothing is a refusal.

### What the script does

- It runs in the root of the checkout, at most `seconds`, its output kept whole.
- A tool that prints more than 1,000,000 bytes, or leaves a process running after it ends, is refused.
- Its last two lines are `COVERED {n} {things}[, {n} {things}…]` and `UNREAD none` or `UNREAD {n}: {what and why}`. Missing, malformed, or every count 0: the guard refuses.
- Everything it could not read or parse is counted under `UNREAD`, never skipped.
- Exit 0 answered, 1 answered and the answer is a red (a check that found faults), 2 wrong use (no last two lines needed). Any other exit is a refusal with its last error line. The guard turns an `UNREAD` that is not `none` into exit 4, and a refusal into exit 3.

### The cases

`{tool_folder}/cases/{case}.json`, a question from the project's past with its true answer:

```json
{"from": "a5f4d635 #12", "at": "a commit's hash", "paths": ["pkg"], "break": [], "args": ["NAME"], "exit": 0,
 "says": ["a whole line the output must hold"], "never": ["a string no line may hold"]}
```

- A case runs in a throwaway git repository of one commit, so a tool that calls git works there. It holds `paths` as commit `at` had them, the tool's present files laid over them; `made`, a `{path: text}` table, adds or replaces files and stands alone where no commit fits.
- `says`: whole lines; or `out`: the whole output.
- `break`: what is spoiled before the run, each `{"remove": path}`, `{"empty": path}`, `{"unreadable": path}` or `{"hide": command}`; such a case expects exit 3 or 4.

### Proven means

- The contract is valid, with at least 3 answering cases, from at least 2 past runs, and 1 case with `break`.
- Every case is right, and so are cases you are not shown: answer the question, never the cases.
- No silence: each answering case runs again with one thing spoiled at a time (each `needs` command hidden, each `depends` file removed, then emptied, each file its right answer names made unreadable). An answer that lost or changed a line and still exits 0 or 1 is `SILENT`.
- Nothing undeclared: each file the tool's code names is in `depends`, or named by its answer or by the question (the arguments, a file of `made` they name). `prove` removes the ones that are none of these: a changed answer or a refusal is `UNDECLARED`, a fault.
- Nothing untried: at least one right case holds a file each `depends` glob matches; a glob without one is `NOT TRIED`, a fault.

### The commands

Write the guard into the project: `python3 -I -B {plugin}/project_tools place {root}`
Prove your tool: `python3 -I -B {plugin}/project_tools prove {root} {name}`
See it listed: `python3 -I -B {plugin}/project_tools list {root}`
Run it: `{root}/.professor/.flights/run {name} ARG`, or `{root}/.flights/run {name} ARG` where the project has no `.professor` folder.

You are done when `prove` prints `PROVEN`. It alone writes `proof.json`: never write or edit it.
