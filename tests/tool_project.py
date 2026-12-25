"""A throwaway repository with project tools: `setters`, the worked example of an honest one, its three broken twins, and
`moody`, which is honest in its cases and misbehaves when its argument says so."""
import json
import os
import subprocess
import sys

from tests import PLUGIN_DIR
from tests.reading import Repository

DOOR = os.path.join(PLUGIN_DIR, "project_tools")
FILES = {"layout.txt": ".conf\n", "etc/api v2.conf": "port=1\nhost=a\n", "etc/böse.conf": "host=b\n", "etc/z.conf": "zone=1\n", "notes.txt": "host=no\n",
         ".gitattributes": "*.conf export-ignore\n"}

SETTERS = '''"""Which tracked file sets a key. layout.txt says what ending such a file has."""
import subprocess
import sys


def main(args):
    if len(args) != 1:
        print("usage: setters KEY", file=sys.stderr)
        return 2
    try:
        with open("layout.txt", encoding="utf-8") as handle:
            ending = handle.read().strip()
        listed = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout.decode().split("\\0")
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"could not look: {error}", file=sys.stderr)
        return 5
    if not ending:
        print("layout.txt names no ending", file=sys.stderr)
        return 5
    found, unread, files = [], [], [path for path in listed if path.endswith(ending)]
    for path in files:
        try:
            with open(path, encoding="utf-8") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as error:
            unread.append(f"{path} {type(error).__name__}")
            continue
        found += [f"{path}:{at} sets {args[0]}" for at, line in enumerate(lines, 1) if line.startswith(args[0] + "=")]
    print("\\n".join(found) or "none")
    print(f"COVERED {len(files) - len(unread)} files")
    print(f"UNREAD {len(unread)}: {', '.join(unread)}" if unread else "UNREAD none")
    return 0


sys.exit(main(sys.argv[1:]))
'''
READER = '''"""Says how many files it read. It prints to stdout."""
import os, sys
read, total = "{read}", 0
paths = [os.path.join(read, one) for one in sorted(os.listdir(read))] if os.path.isdir(read) else [read]
for path in paths:
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        if not text.startswith((".", "x")):
            sys.exit(f"{{path}} has another shape")
    except OSError as error:
        {on_error}
print("glad")
print(f"COVERED {{len(paths)}} files")
print("UNREAD none")
'''
MOODY = '''import os, signal, subprocess, sys, time
mood = sys.argv[1]
end = "COVERED 1 mood\\nUNREAD none\\n"
said = {"middle": "COVERED 1 mood\\nUNREAD none\\nand more\\n", "zero": "none\\nCOVERED 0 files, 0 moods\\nUNREAD none\\n",
        "half zero": "none\\nCOVERED 0 files, 2 moods\\nUNREAD none\\n", "part": "x\\nCOVERED 1 mood\\nUNREAD 2: a b, ü\\n",
        "malformed": "x\\nCOVERED some moods\\nUNREAD none\\n", "no unread": "x\\nCOVERED 1 mood\\n", "zero unread": "x\\nCOVERED 1 mood\\nUNREAD 0: none\\n",
        "silence": "", "flood": "x" * 1000000 + "\\n" + end}.get(mood, mood + "\\n" + end)
if mood in ("child", "done child"):
    child = subprocess.Popen(["sleep", "30" if mood == "child" else "0.1"])
print(said, end="", flush=True)
if mood == "hang":
    time.sleep(60)
if mood == "killed":
    os.kill(os.getpid(), signal.SIGKILL)
if mood == "seven":
    print("first\\nthe last word", file=sys.stderr)
sys.exit({"red": 1, "usage": 2, "seven": 7}.get(mood, 0))
'''


def contract(name, **more):
    return {"says": "which file sets a key", "use": f"{name} KEY", "run": ["python3", "-I", "-B", "{tool}/" + name + ".py"], "seconds": 20,
            "needs": ["git"], "depends": ["layout.txt"], "by_hand": "grep -rn '^KEY=' etc", "chore": "find who sets a key",
            "built": "20260101-1200", **more}


class Tools(Repository):
    def __init__(self, files=None):
        super().__init__(FILES if files is None else files)
        self.env.update(LANG="C.UTF-8", PLUGIN_LOG_DIR=os.path.join(self.folder, "logs"))
        self.home = os.path.join(self.root, ".flights")

    def add(self, name, code, cases, **more):
        self.write({f".flights/tools/{name}/{name}.py": code, f".flights/tools/{name}/tool.json": json.dumps(contract(name, **more)),
                    **{f".flights/tools/{name}/cases/{case}.json": json.dumps(raw) for case, raw in cases.items()}})

    def setters(self, name="setters", code=SETTERS, **more):
        """The worked example, or a twin of it."""
        real = {"at": self.base, "paths": ["etc", "layout.txt"], "args": ["port"], "exit": 0}
        self.add(name, code, {
            "port": {**real, "from": "a1b2c3d4 #1", "says": ["etc/api v2.conf:1 sets port"], "never": ["böse"]},
            "host": {**real, "from": "a1b2c3d4 #4", "args": ["host"],
                     "out": "etc/api v2.conf:2 sets host\netc/böse.conf:1 sets host\nCOVERED 3 files\nUNREAD none\n"},
            "nobody": {"from": "e5f6a7b8 #2", "made": {"layout.txt": ".ini", "a.ini": "b=1\n"}, "args": ["a"], "exit": 0, "says": ["none"]},
            "locked": {**real, "from": "e5f6a7b8 #9", "args": ["host"], "exit": 4, "break": [{"unreadable": "etc/böse.conf"}],
                       "says": ["etc/api v2.conf:2 sets host"]},
            "usage": {**real, "from": "e5f6a7b8 #9", "args": [], "exit": 2}}, **more)

    def reader(self, data, read, on_error="sys.exit(f'could not look: {error}')", needs=(), depends=()):
        """A tool that reads `read`, a file or a folder of them; `data` are the files its cases bring along."""
        if data:
            self.write(data)
            self.git("add", "-A")
            self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "data")
        real = {"at": self.git("rev-parse", "HEAD").strip(), "paths": ["layout.txt", *(["data"] if data else [])], "args": [], "exit": 0,
                "says": ["glad"]}
        self.add("reader", READER.format(read=read, on_error=on_error),
                 {"a": {**real, "from": "a1 #1"}, "b": {**real, "from": "a1 #2"}, "c": {**real, "from": "b2 #1"},
                  "stuck": {**real, "from": "b2 #2", "exit": 3, "says": [], "break": [{"hide": "python3"}]}}, needs=list(needs), depends=list(depends))

    def shim(self, name, body):
        """The environment with a shell script of this name first on PATH."""
        path = os.path.join(self.folder, "shim-" + name, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(f"#!/bin/sh\n{body}\n")
        os.chmod(path, 0o755)
        return {**self.env, "PATH": os.path.dirname(path) + os.pathsep + self.env.get("PATH", os.environ["PATH"])}

    def moody(self, **more):
        self.add("moody", MOODY, {mood: {"from": f"{mood} #1", "made": {"a": ""}, "args": [mood], "exit": 0, "says": [mood]} for mood in ("glad", "calm", "ö b")}
                 | {"stuck": {"from": "glad #2", "made": {"a": ""}, "args": ["part"], "exit": 4, "break": [{"remove": "a"}]}},
                 **{"needs": [], "depends": [], "seconds": 4, **more})

    def door(self, *args, stdin="", env=None):
        done = subprocess.run([sys.executable, "-I", "-B", DOOR, *args], input=stdin, env=env or self.env, cwd=self.folder, capture_output=True,
                              text=True, timeout=300)
        return done.returncode, done.stdout, done.stderr

    def ready(self, *names):
        """The guard placed, the tools proven."""
        for args in (("place", self.root), *(("prove", self.root, name) for name in names)):
            code, out, err = self.door(*args)
            assert code == 0, out + err

    def start(self, *args, root=None, env=None, cwd=None):
        return subprocess.Popen([os.path.join(root or self.root, ".flights", "run"), *args], env=env or self.env, cwd=cwd or self.folder,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def call(self, *args, **more):
        child = self.start(*args, **more)
        out, err = child.communicate(timeout=300)
        return child.returncode, out, err

    def uses(self):
        with open(os.path.join(self.home, "state", "uses.jsonl"), encoding="utf-8") as handle:
            return [json.loads(line) for line in handle]
