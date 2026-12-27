"""Who may still write a log: one look at this machine's processes, through /proc on Linux, else `ps` and `lsof` (macOS).

What it cannot see it raises as `CannotLook`; a process is only ever named by pid and program: its arguments and the one
variable read of its environment, `CLAUDE_PID`, never leave here.

shortcut: a live run stays unseen while it holds no log open and neither its arguments nor its script name the log, if its
stdout goes to another file, or it is older than the agent's terminal or its Claude Code process. Upgrade when one is met."""
import functools
import os
import re
import shutil
import stat
import subprocess
import time
from collections import namedtuple

PROC = "/proc"
PS = "ps"
LSOF = shutil.which("lsof") or "/usr/sbin/lsof"  # where macOS keeps it, not always on PATH
LOOK = 15  # seconds one `ps` or `lsof` may take
SCRIPT = 256_000  # characters read of a script to see whether it names the log
YOUNG = 60  # seconds before the wait within which a run may not have made its log yet
READERS = {"tail", "less", "more", "cat", "grep", "ugrep", "rg", "watch", "lsof"}  # they name a log and never write it
INTERPRETER = re.compile(r"-?(ba|z|da|k|a)?sh|python[\d.]*|node|perl|ruby|make")

# born: the start as the system tells it, naming the process with its pid; started: the same in seconds since the epoch.
Process = namedtuple("Process", "pid parent group tty born started argv")


class CannotLook(Exception):
    """Which processes run, or what they hold open, could not be found out; says why."""


def text_of(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def told(*argv):
    """(exit code, stdout, stderr) of a system tool."""
    try:
        ran = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=LOOK,
                             stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        raise CannotLook(f"{os.path.basename(argv[0])} gave no answer in {LOOK} s") from None
    except OSError as error:
        raise CannotLook(f"{os.path.basename(argv[0])} did not start: {error.strerror}") from None
    return ran.returncode, ran.stdout, ran.stderr.strip()


def program(process):
    return os.path.basename(process.argv[0]) if process.argv else "?"


@functools.lru_cache(maxsize=None)
def booted():
    """When the machine booted, read once: a wall clock stepped during the wait must not move the starts told before it."""
    return time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)


def _from_proc():
    ticks = os.sysconf("SC_CLK_TCK")
    table = {}
    for pid in filter(str.isdigit, os.listdir(PROC)):
        try:
            head, _, rest = text_of(f"{PROC}/{pid}/stat").rpartition(")")
            state, parent, group, _, tty, *more = rest.split()
            argv = text_of(f"{PROC}/{pid}/cmdline").rstrip("\0").split("\0")
        except (OSError, ValueError):
            continue  # it ended while it was read
        if state not in "ZX":
            table[int(pid)] = Process(int(pid), int(parent), int(group), "" if tty == "0" else tty, more[14],
                                      booted() + int(more[14]) / ticks, argv if argv[0] else [head.partition("(")[2]])
    return table


def _from_ps():
    code, out, errors = told(PS, "-axww", "-o", "pid=,ppid=,pgid=,tty=,stat=,lstart=,command=")
    table = {}
    for line in out.splitlines():
        try:
            pid, parent, group, tty, state, *more = line.split()
            born = " ".join(more[:5])
            started = time.mktime(time.strptime(born, "%a %b %d %H:%M:%S %Y"))
            if state[0] != "Z":
                table[int(pid)] = Process(int(pid), int(parent), int(group), "" if tty[0] in "?-" else tty, born, started,
                                          more[5:])
        except ValueError:
            raise CannotLook("ps answered in a form that is not known here") from None
    if code or not table:
        raise CannotLook(f"{os.path.basename(PS)} exited {code}: {errors[:200]}")
    return table


class Look:
    """The processes of one moment."""

    def __init__(self, logs):
        self.logs = logs
        self.proc = os.path.isdir(f"{PROC}/self/fd")
        self.table = _from_proc() if self.proc else _from_ps()
        me = self.table.get(os.getpid())
        if me is None:
            raise CannotLook("the process list lacks this tool itself")
        self.caller, self.tty = me.parent, me.tty
        self.above = {1}  # this tool and all it descends from: the agent, its terminal, init; none of them is a run
        pid = me.pid
        while pid in self.table and pid not in self.above - {1}:
            self.above.add(pid)
            pid = self.table[pid].parent
        claude = os.environ.get("CLAUDE_PID", "")
        self.ours = self.above | {int(claude) if claude.isdigit() else 1}  # which `CLAUDE_PID` a run of this agent has
        self.terminal = 0  # when the agent's terminal began, if it has one: what is older is no run of this agent
        tty = me.tty
        pid = me.pid
        while pid > 1 and pid in self.table and (not tty or self.table[pid].tty == tty):
            tty = tty or self.table[pid].tty
            self.terminal, pid = self.table[pid].started if tty else 0, self.table[pid].parent
        self.held = {}
        self.trees = {}  # the topmost process of each tree beside this tool: all its members
        for process in self.table.values():
            chain = self.chain(process)
            if chain and chain[-1].parent in self.above - {me.pid} and all(
                    one.tty in ("", self.tty) and "wait-4-min.py" not in " ".join(one.argv[:5]) for one in chain):
                self.trees.setdefault(chain[-1].pid, []).append(process)
        self.agents = self.agents_of(self.trees)
        services = {top for top in self.trees if self.proc and self.service(top) not in ("", self.service("self"))}
        self.trees = {top: tree for top, tree in self.trees.items() if top not in services}
        self.open = self.files([one.pid for top, tree in self.trees.items() for one in tree
                                if not self.another_agents(top)])

    def service(self, pid):
        """The systemd service a process is part of. Other cgroups tell nothing: a host may move a live run between them."""
        try:
            group = text_of(f"{PROC}/{pid}/cgroup").strip()
        except OSError:
            return ""
        return group if group.endswith(".service") else ""

    def agents_of(self, pids):
        """{pid: the `CLAUDE_PID` in its environment}, the Claude Code process whose agent started it, where that is told."""
        found = {}
        if self.proc:
            for pid in pids:
                try:
                    found[pid] = re.search(r"(?:\A|\0)CLAUDE_PID=(\d+)", text_of(f"{PROC}/{pid}/environ"))
                except OSError:
                    pass
        elif pids:
            _, out, _ = told(PS, "-Eww", "-o", "pid=,command=", "-p", ",".join(map(str, pids)))  # not all of macOS's own tell
            for line in out.splitlines():
                pid = line.split(None, 1)[0] if line.strip() else ""
                if pid.isdigit():
                    found[int(pid)] = re.search(r"\sCLAUDE_PID=(\d+)", line)
        return {pid: int(said[1]) for pid, said in found.items() if said}

    def another_agents(self, top):
        return self.agents.get(top, 1) not in self.ours

    def chain(self, process):
        """The process and all above it, up to the agent or init."""
        chain = []
        while process and process.pid not in self.above and process not in chain:
            chain.append(process)
            process = self.table.get(process.parent)
        return chain

    def files(self, pids):
        """{pid: {"cwd" or "1": (whether it is a regular file, its name)}}; what cannot be read is left out."""
        found = {pid: {} for pid in pids}
        if self.proc:
            for pid in pids:
                for name, link in (("cwd", "cwd"), ("1", "fd/1")):
                    try:
                        path = f"{PROC}/{pid}/{link}"
                        found[pid][name] = stat.S_ISREG(os.stat(path).st_mode), os.readlink(path)
                    except OSError:
                        pass
        elif pids:
            _, out, _ = told(LSOF, "-w", "-n", "-P", "-a", "-p", ",".join(map(str, pids)), "-d", "cwd,1", "-F", "pftn")
            pid = name = kind = None
            for line in out.splitlines():
                field, value = line[:1], line[1:]
                if field == "p":
                    pid = int(value)
                elif field == "f":
                    name, kind = value, ""
                elif field == "t":
                    kind = value
                elif field == "n" and pid in found:
                    found[pid][name] = kind == "REG", "socket" if kind.lower() in ("unix", "sock") else value
        return found

    def holders(self, log):
        """The processes that have the log open for writing."""
        if log not in self.held:
            pids = {log: self._holders_proc(log)} if self.proc else self._holders_lsof()
            self.held.update({one: [self.table.get(pid) for pid in dict.fromkeys(found) if pid not in self.above]
                              for one, found in pids.items()})
        return self.held[log]

    def _holders_proc(self, log):
        try:
            want = os.stat(log)
        except FileNotFoundError:
            return []
        pids = []
        for pid in filter(str.isdigit, os.listdir(PROC)):
            try:
                for fd in os.listdir(f"{PROC}/{pid}/fd"):
                    try:
                        if not os.path.samestat(os.stat(f"{PROC}/{pid}/fd/{fd}"), want):
                            continue
                        flags = re.search(r"flags:\s*(\d+)", text_of(f"{PROC}/{pid}/fdinfo/{fd}"))
                    except OSError:
                        continue  # closed meanwhile
                    if flags is None or int(flags[1], 8) & os.O_ACCMODE != os.O_RDONLY:
                        pids.append(int(pid))
                        break
            except OSError:
                pass  # ended, or another user's: that one stands in `trees`
        return pids

    def _holders_lsof(self):
        """{log: pids} for every log of the wait, in one call: `lsof` goes through all processes each time."""
        paths = {os.path.realpath(log): log for log in self.logs if os.path.isfile(log)}
        found = {log: [] for log in self.logs}
        if not paths:
            return found
        mine = ["-a", "-u", str(os.getuid())] if os.getuid() else []  # no others are visible to a user, and it is faster
        code, out, errors = told(LSOF, "-w", "-n", "-P", *mine, "-F", "pfan", "--", *paths)
        pid = mode = None
        for line in out.splitlines():
            field, value = line[:1], line[1:]
            if field == "p":
                pid = int(value)
            elif field == "f":
                mode = ""
            elif field == "a":
                mode = value.strip()
            elif field == "n" and mode != "r":
                log = paths.get(value, self.logs[0] if len(self.logs) == 1 else None)
                if log is None:
                    raise CannotLook("lsof named a file that was not asked for")
                found[log].append(pid)
        if code and errors:  # exit 1 in silence: a log nobody has open
            raise CannotLook(f"lsof exited {code}: {errors[:200]}")
        return {log: found[paths.get(os.path.realpath(log), log)] for log in self.logs}

    def naming(self, log):
        """The processes whose arguments or script name the log, readers left out."""
        return [one for top, tree in self.trees.items() for one in tree
                if self._names(one, log) and (not self.another_agents(top) or log in " ".join(one.argv))]

    def _names(self, one, log):
        if program(one) in READERS:
            return False
        said = " ".join(one.argv)
        if redirects(said, log):
            return True
        shell = INTERPRETER.fullmatch(program(one)) is not None
        if shell and any(re.fullmatch(r"-\w*c", word) for word in one.argv[1:4]):
            return False  # a command line that names the log without writing it; what it starts is looked at by itself
        if any(same(path, log) for path, _ in mentions(said, log)):
            return True
        where = self.open.get(one.pid, {}).get("cwd", (False, "/"))[1]
        for word in one.argv[1:4] if shell else ():
            script = os.path.join(where, word)
            try:
                if os.path.isfile(script):
                    with open(script, encoding="utf-8", errors="replace") as f:
                        return any(same(path, log) for path, _ in mentions(f.read(SCRIPT), log))
            except (OSError, ValueError):
                pass  # its name stays unknown, and with it the process stays in `others`
        return False

    def others(self, log, since, until):
        """The topmost processes of runs, started between the two moments, that neither hold nor name the log and yet may
        write it: not another agent's, not the agent's own servers, and not a run whose output goes to another file."""
        found = []
        for top, tree in self.trees.items():
            first = self.table[top]
            whole = 0 if self.proc else 1  # `ps` cuts a start down to its second
            if not max(since, self.terminal) - whole <= first.started <= until or program(first) in READERS or self.another_agents(top):
                continue
            orphan = first.group not in self.table  # the shell that started it is gone
            own_group = first.group == top and first.parent == 1 and INTERPRETER.fullmatch(program(first))
            if not (orphan or own_group or (first.parent == self.caller and self.caller > 1)):
                continue
            if "socket" in self.open[top].get("1", (False, ""))[1] or self._logs_elsewhere(first, tree, log):
                continue
            children = [one for one in tree if one.pid != top]
            if children and all(program(one) in READERS for one in children):
                continue
            found.append(first)
        return found

    def _logs_elsewhere(self, first, tree, log):
        for one in tree:
            regular, name = self.open[one.pid].get("1", (False, ""))
            if (regular and not name.endswith((".output", ".output (deleted)", "/nohup.out"))  # .output: Claude Code's own
                    and os.path.realpath(name) != os.path.realpath(log)
                    and (one is first or redirects(" ".join(first.argv), name))):
                return True
        return False


def mentions(said, log):
    """(path, where it starts) for every path in a text that ends in the log's file name."""
    name = os.path.basename(log)
    for found in re.finditer(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-]|\.\w)", said):
        folder = re.search(r"[^\s'\"=;|&<>()]*\Z", said[max(0, found.start() - 4096):found.start()])[0]
        yield folder + name, found.start() - len(folder)


def redirects(said, log):
    return any(re.search(r"(>[>|]?|\btee( -a)?)\s*['\"]?\Z", said[max(0, start - 20):start]) and same(path, log)
               for path, start in mentions(said, log))


def same(path, log):
    """Whether a written path can be the log: an absolute one is compared, of a relative one the name is all there is."""
    return not os.path.isabs(path) or os.path.realpath(path) == os.path.realpath(log)
