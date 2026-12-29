# The test tool: how a `suites.json` is made

You describe how this project's tests run; the runner is shipped. Write `{tool}/suites.json`, `{tool}` being the `tools/test` folder of the project home, and glue scripts beside it where § Picking needs them. `prove` writes the rest: the runner `suites/`, `tool.json`, `proof.json`. The project's tests, their code and its CI stay as they are; a config line or a package its runner needs for picking or for a report is yours to add.

What the agents then call, from any checkout, `{home}` being the project home:

```text
{home}/run test                 what the change since the base branch needs, uncommitted work too
{home}/run test PATH[::NAME] …  test files, or one test of a file
{home}/run test --all [SUITE …] everything, or these suites whole
```

Exit 0 green, 1 red, 2 nothing changed or a wrong call, 3 refused, 4 something was not run.

## 1 Look

1. Every runner and suite: package scripts, Makefile, CI files, test configs, folders of test files. A runner of the project's own that picks and proves already is a suite's command, never rewritten.
2. Each suite run once whole with its time and its slowest tests; run twice where it touches a database, a port or a shared folder, once beside the others: what fails only then is `alone`.
3. What each suite reads beside its own sources: fixtures, files of other folders, generated code, the environment.

A suite that needs a service nobody can start here, a secret or a paid call is left out: its files go under `ignored`, its name and reason into your return.

## 2 Write

```json
{"base": "main", "seconds": 900, "before": "npm test", "ignored": ["docs/**", "*.md"],
 "suites": [{
  "name": "web", "cwd": "web",
  "sources": ["web/src/**", "web/test/**", "shared/**"], "tests": ["web/test/**/*.test.ts"],
  "depends": ["web/package.json", "web/vitest.config.ts"],
  "all": ["npx", "vitest", "run", "--reporter=junit", "--outputFile={report}"],
  "file": ["npx", "vitest", "run", "{file}", "--reporter=junit", "--outputFile={report}"],
  "one": ["npx", "vitest", "run", "{file}", "-t", "{name}", "--reporter=junit", "--outputFile={report}"],
  "affected": ["npx", "vitest", "related", "{files}", "--run", "--reporter=junit", "--outputFile={report}"],
  "selects": ["web/src/**/*.ts", "web/test/**/*.ts"],
  "setup": {"makes": "web/node_modules", "run": ["npm", "ci"]},
  "breaks": [{"file": "web/src/price.ts", "old": "* 1.21", "new": "* 1.12", "test": "web/test/price.test.ts::adds the tax"},
             {"file": "web/src/date.ts", "old": "getUTCDay", "new": "getDay", "test": "web/test/date.test.ts"}]}]}
```

Of the file:

- `base`: the branch that work starts from. `seconds`: the most all suites may take together, 3,600 at most; about three times what they take.
- `before`: the shell command that ran these same tests until now; `prove` times it beside the new one.
- `ignored`: globs of files no test reads. A file in no suite and not ignored is a fault: say who reads it.

Of a suite, paths and globs from the root of the checkout (`*` stays in one folder, `**` crosses them), commands lists of texts run in `cwd`:

- `sources`: all it reads, its tests too. A change outside them leaves the suite out, so too wide costs time and too narrow is `HIDDEN INPUT`.
- `tests`: the test files its runner collects, no helper.
- `depends`: what decides which tests are found and picked: runner config, manifest. A change there runs the suite whole until `prove` ran again, so no file that changes weekly.
- `all`, `file`, `one`, `affected`: `{report}` is where the JUnit report goes, a file or a folder; `{file}` and `{dir}` the test file and its folder, `{name}` the test, `{files}` the changed files, each its own argument.
- `selects`: the globs whose change `affected` really follows: code it reads the imports of, never data, styles or templates. A change to any other source runs the suite whole.
- `setup`: what a fresh checkout lacks: `run` is run where the path `makes` is missing. It must work in a copy that has the project's files alone.
- `alone`: true for a suite that no other may run beside.
- `breaks`: code broken on purpose, 1 per suite, 2 with `affected`: `old`, a text that stands once in `file`, becomes `new`, which changes a value and still compiles; `test` is the test that must show it. Take files from different corners, one of them read by many tests through other files.

## 3 Picking

Use the runner's own selection, or a package that does it; install what the project lacks. Several workers inside a suite come first: often they beat any picking.

| Runner | All, side by side | A change |
| --- | --- | --- |
| vitest | its default | `vitest related {files} --run` |
| jest | its default; `env JEST_JUNIT_OUTPUT_FILE={report}` with `jest-junit` | `jest --findRelatedTests {files}` |
| pytest | `pytest-xdist`, `-n auto`; `--junitxml={report}` | `pytest-testmon`, `--testmon-nocollect`, its data made by `setup` |
| unittest | run it with pytest, as above, or `unittest-xml-reporting` | as pytest |
| go | `gotestsum --junitfile {report} -- ./...` | the packages `go list -deps -test` says rest on the changed ones |
| node:test | its default; `--test-reporter=junit --test-reporter-destination={report}` | none of its own: glue over `esbuild`'s `metafile` |
| nx, turbo, bazel | the tool's own | its `affected` |
| cargo, gradle, maven, dotnet | `cargo nextest`; the build tool's workers | by crate or module |

- Glue is a script in `{tool}`, called as `{home}/tools/test/{script}` relative to `cwd`. It exits non-zero when it did not see a changed file: an answer it is not sure of runs the suite whole, a wrong one is a red nobody sees.
- Without a report, `affected` is not allowed, and one red says no more than that the suite is red.
- A selection that starts slowly can cost more than it saves: `prove` prints `SLOWER`. Then a cheaper one, or no `affected`.
- A suite of a few seconds needs none.

## 4 Prove

`python3 -I -B {plugin}/project_tools prove {root} test`, in the background when the suites take minutes: it runs everything several times, in a throwaway copy. You are done when it prints `PROVEN`. Its faults:

- `HIDDEN INPUT`: name the file in `sources`.
- `MISSED`: `affected` left out a test that shows the break. Narrow `selects`, or mend the glue; never take another break instead.
- `NARROWS NOTHING`, `nothing was picked`, `no test notices it`, `does not show it`: the selection, or the break, does not do what the file says.
- `RED ALREADY`, `UNSTEADY`: the project's own red or flaky tests, no fault of yours: name them in your return.

A test run must leave no file behind that git sees: what tests write belongs in the project's ignore file.

Return the `TIME`, `SLOWER` and `SLOWEST` lines as printed, the packages you added, the suites left out, and tests worth making faster, which you leave as they are.
