"""The throwaway repository and the transcript the tests of the reading kits (review, scout, show) share. A flow runs a
kit's entry over the repository with recorded answers and writes down every command, what it printed and the files that
matter; the test holds that transcript equal to its golden file under `golden/reading/`."""
import json
import os
import subprocess
import sys
import tempfile
import shutil
from pathlib import Path

KITS = Path(__file__).resolve().parent.parent / "plugins" / "flights" / "skills"
GOLDEN = Path(__file__).resolve().parent / "golden" / "reading"

CALC = """def scale(value):
    return value * 2


def total(values):
    \"\"\"The sum of what `scale` was given.\"\"\"
    return sum(values)
"""
BASE = {
    "app/calc.py": CALC,
    "app/use.py": "from app.calc import scale\n\n\ndef double_all(values):\n    return [scale(value) for value in values]\n",
    "app/old.py": "def legacy_helper():\n    return 1\n",
    "app/main.py": "from app.old import legacy_helper\n\nprint(legacy_helper())\n",
    "tests/test_calc.py": "from app.calc import total\n\n\ndef test_total():\n    assert total([1, 2]) == 3\n",
    "README.md": "# calc\n",
}
# Production code changed, a file deleted, a test changed and one file git does not track yet.
CHANGE = {
    "app/calc.py": CALC.replace("def scale(value):", "def scaled(value):"),
    "app/old.py": None,
    "tests/test_calc.py": BASE["tests/test_calc.py"] + "\n\ndef test_total_of_nothing():\n    assert total([]) == 0\n",
}
UNTRACKED = {"app/extra.py": "def extra():\n    return 3\n"}


class Repository:
    """A git repository in a temporary folder, its base commit made, and a folder beside it for a kit's output."""

    def __init__(self, files=BASE):
        self.folder = os.path.realpath(tempfile.mkdtemp(prefix="flights-reading-"))
        self.root = os.path.join(self.folder, "repo")
        self.out = os.path.join(self.folder, "out")
        os.makedirs(self.out)
        os.makedirs(self.root)
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": self.folder, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
                    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
        try:
            self.git("init", "-q")
            self.write(files)
            self.git("add", "-A")
            self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
            self.base = self.git("rev-parse", "HEAD").strip()
        except BaseException:
            self.close()
            raise
        self.log = []

    def close(self):
        shutil.rmtree(self.folder)

    def git(self, *args):
        return subprocess.run(["git", "-C", self.root, *args], env=self.env, check=True, capture_output=True, text=True,
                              timeout=60).stdout

    def write(self, files, folder=None):
        for name, text in files.items():
            path = os.path.join(folder or self.root, name)
            if text is None:
                os.remove(path)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)

    def answer(self, **answers):
        """Recorded answers: `read1_1="…"` is the file answers/read1-1.txt."""
        self.write({f"answers/{name.replace('_', '-')}.txt": text for name, text in answers.items()}, self.out)

    def run(self, script, *args, stdin=None):
        ran = subprocess.run([sys.executable, "-I", "-B", str(KITS / script), *args], input=stdin, env=self.env,
                             capture_output=True, text=True, timeout=300, cwd=self.folder)
        said = ran.stdout
        if said.startswith('{"system"'):
            step = json.loads(said)
            asks = "".join(f"{ask['id']} · {ask['prefix']} · {ask['ask'][:50]!r}\n" for ask in step.pop("asks"))
            said = json.dumps(step) + "\n" + asks
        self.log.append(f"$ {script} {' '.join(args)} -> {ran.returncode}\n{said}{ran.stderr}")
        return ran

    def show_file(self, name):
        with open(os.path.join(self.out, name), encoding="utf-8") as handle:
            self.log.append(f"--- {name}\n{handle.read()}")

    def transcript(self):
        text = "\n".join(self.log).replace(self.out, "OUT").replace(self.root, "ROOT").replace(self.base, "BASE")
        return text.replace(self.folder, "FOLDER").replace(str(KITS), "KITS")


class GoldenCase:
    def assert_golden(self, name, transcript):
        path = GOLDEN / f"{name}.txt"
        self.assertEqual(transcript, path.read_text(encoding="utf-8"), f"the kit's transcript differs from {path}")
