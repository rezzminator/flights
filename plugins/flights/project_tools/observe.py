"""What a tool's run read, seen with strace: the files under its tree it opened or looked at, and what it asked of others."""
import os
import re
import shutil
import subprocess
import tempfile

FAR = ("docker", "podman", "nerdctl", "kubectl", "ssh")  # what these read is read by another process, out of sight
OPENS, LOOKS = ("open", "openat", "openat2"), ("stat", "lstat", "newfstatat", "statx", "access", "faccessat", "faccessat2", "readlink", "readlinkat")
TEXT = r'"((?:[^"\\]|\\.)*)"'


def command(strace, folder):
    """What goes before a tool's argv. `-D` leaves the tool the guard's own child, so its end is judged as without a tracer."""
    return [strace, "-D", "-ff", "-qq", "-y", "--seccomp-bpf", "-e", "trace=%file,connect", "-e", "signal=none", "-o", os.path.join(folder, "log"), "--"]


def tracer():
    """(the strace that traces here, None), or (None, why none does)."""
    if not (strace := shutil.which("strace")):
        return None, "there is no strace on PATH"
    with tempfile.TemporaryDirectory(prefix="flights-trace-") as folder:
        try:
            done = subprocess.run([*command(strace, folder), "true"], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as error:
            return None, f"strace cannot trace here: {error}"
        if done.returncode or not os.listdir(folder):
            said = " ".join(done.stderr.split())[:200]
            return None, f"strace cannot trace here: it ended with exit {done.returncode}{f': {said}' if said else ''}"
    return strace, None


def plain(text):
    """A path as strace prints it, its octal escapes undone."""
    return os.fsdecode(text.encode("utf-8", "surrogateescape").decode("unicode_escape").encode("latin-1"))


def seen(folder, tree):
    """(files of the tree it read, those it only looked at, what it ran or reached out of sight); None when nothing was recorded."""
    logs = os.listdir(folder)
    if not logs:
        return None
    read, looked, far = set(), set(), set()

    def under(path, into):
        path = os.path.normpath(path)
        if path.startswith(tree + "/"):
            into.add(os.path.relpath(path, tree))

    for log in logs:
        with open(os.path.join(folder, log), encoding="utf-8", errors="surrogateescape") as handle:
            for line in handle:
                call = line.split("(", 1)[0]
                if call == "connect" and re.search(r'docker\.sock|containerd\.sock', line):
                    far.add("docker")
                elif call in OPENS and (found := re.search(r"= [0-9]+<(.*)>\s*$", line)):
                    if "O_WRONLY" not in line and "O_DIRECTORY" not in line:
                        under(plain(found[1]), read)
                elif call == "execve" and line.rstrip().endswith("= 0") and (found := re.match(r"execve\(" + TEXT, line)):
                    under(os.path.join(tree, plain(found[1])), read)
                    if os.path.basename(found[1]) in FAR:
                        far.add(os.path.basename(found[1]))
                elif call in LOOKS and not re.search(r"= -1 ", line):
                    if found := re.match(r"\w+\((?:(?:AT_FDCWD|[0-9]+)(?:<(.*?)>)?, )?" + TEXT, line):
                        if found[2]:
                            under(os.path.join(plain(found[1]) if found[1] else tree, plain(found[2])), looked)
    return read, looked, sorted(far)
