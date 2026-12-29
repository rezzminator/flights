"""A throwaway repository with two suites: `unit`, whose runner `mini.py` picks tests by what they import and writes a JUnit report, and
`smoke`, a shell script without one."""
import json
import os
import re

from tests.tool_project import Tools

MINI = '''"""mini.py REPORT {all | related FILE... | file PATH [NAME]}: runs each test_* function of the tests, picks by their `from src.X import`."""
import os, re, sys, time, traceback
from xml.sax.saxutils import quoteattr
sys.path.insert(0, os.getcwd())
report, mode, *rest = sys.argv[1:]
files = sorted("tests/" + one for one in os.listdir("tests") if one.startswith("test_"))
if mode == "related":
    if "src/crash.py" in rest:
        sys.exit("the selection crashed")
    if "src/narrow.py" in rest:
        files = files[:1]
    else:
        files = [one for one in files if one in rest or any(f"src/{name}.py" in rest for name in re.findall(r"from src[.](\\w+)", open(one).read()))]
if mode == "file":
    files = rest[:1]
rows, bad = [], 0
for path in files:
    space = {}
    exec(compile(open(path).read(), path, "exec"), space)
    for name in [one for one in space if one.startswith("test_") and (len(rest) < 2 or mode != "file" or one == rest[1])]:
        try:
            space[name]()
            said = ""
        except Exception as error:
            said, bad = f"<failure message={quoteattr(repr(error))}/>", 1
        rows.append(f'<testcase classname={quoteattr(path)} name={quoteattr(name)} time="{2 if name == "test_slow" else 0.5}">{said}</testcase>')
open(report, "w").write("<testsuite>" + "".join(rows) + "</testsuite>")
sys.exit(bad)
'''
FILES = {"mini.py": MINI, "src/__init__.py": "", "src/a.py": "def one():\n    return 1\n", "src/b.py": "def two():\n    return 2\n",
         "tests/test_a.py": "from src.a import one\n\n\ndef test_one():\n    assert one() == 1, 'one is wrong'\n\n\ndef test_slow():\n    assert one() < 5\n",
         "tests/test_b.py": "from src.b import two\n\n\ndef test_two():\n    assert two() == 2\n",
         "smoke/check.sh": "grep -q 'return 1' src/a.py || { echo 'a lost its one'; exit 1; }\n", "README.md": "hi\n", ".gitignore": "/ready\n"}
PY = ["python3", "-B", "mini.py", "{report}"]
UNIT = {"name": "unit", "sources": ["src/**", "tests/**"], "tests": ["tests/test_*.py"], "depends": ["mini.py"], "all": [*PY, "all"],
        "file": [*PY, "file", "{file}"], "one": [*PY, "file", "{file}", "{name}"], "affected": [*PY, "related", "{files}"], "selects": ["**/*.py"],
        "breaks": [{"file": "src/a.py", "old": "return 1", "new": "return 3", "test": "tests/test_a.py::test_one"},
                   {"file": "src/b.py", "old": "return 2", "new": "return 0", "test": "tests/test_b.py"}]}
SMOKE = {"name": "smoke", "sources": ["src/a.py", "smoke/*"], "tests": ["smoke/*.sh"], "all": ["sh", "smoke/check.sh"], "file": ["sh", "{file}"],
         "alone": True, "breaks": [{"file": "src/a.py", "old": "return 1", "new": "return 9", "test": "smoke/check.sh"}]}


class Suites(Tools):
    def __init__(self, **files):
        super().__init__({**FILES, **files})
        self.branch = self.git("rev-parse", "--abbrev-ref", "HEAD").strip()

    def config(self, unit=None, smoke=None, **more):
        """The suites.json, with some fields of it otherwise; None takes a field away."""
        suites = [{key: value for key, value in {**one, **(change or {})}.items() if value is not None}
                  for one, change in ((UNIT, unit), (SMOKE, smoke)) if change is not False]
        self.write({".flights/tools/test/suites.json": json.dumps({"base": self.branch, "seconds": 60, "ignored": ["*.md", ".gitignore", *([] if smoke is not False else ["smoke/*"])],
                                                                     "suites": suites, **more})})

    def test(self, *args, **more):
        """(exit, its lines, stderr) of a question to the test tool; what it took is told as T."""
        code, out, err = self.call("test", *args, **more)
        return code, re.sub(r"(tests,|counted,) [0-9.]+s", r"\1 T", out).splitlines(), err

    def commit(self, text="work"):
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", text)

    def runs(self):
        with open(os.path.join(self.home, "state", "tests.jsonl"), encoding="utf-8") as handle:
            return [json.loads(line) for line in handle]
