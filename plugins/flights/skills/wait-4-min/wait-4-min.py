"""Waits for commands started as `rm -f {log}.rc; ({command}) > {log} 2>&1; echo $? > {log}.rc`, `{log}` a name no earlier
run used, or moved to Claude Code's background, whose log closes with `[exited with code N]`, then says how each one stands.
Agents start runs in other forms too: `{stem}.rc` beside `{stem}.log` is read as well, and a run that left no exit code has
ended once no live process can be found that writes its log (writers.py); a doubt is `UNKNOWN`, never `ENDED`.

    wait-4-min.py SECONDS [AGE] LOG...

Returns once every log has ended, at the latest SECONDS after the caller's message was sent, AGE seconds ago (`budget`);
never less than 15 s from now, and 170 s when AGE is `unknown`; a log with no file at all is waited for only while a run
that may still make it lives.
AGE may be left out and is then `unknown`: a chat keeps the hook it loaded at its start, and an older one passes none."""
import math
import os
import re
import sys
import time
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # `python3 -I` leaves the script's folder out
import writers  # noqa: E402

TAIL = 15  # lines of an ended log
WIDTH = 300  # characters of a printed line of a log
HEAD = 1200  # characters of the line that says how a log stands
MOST = 20_000  # characters of the whole answer, which stays under it
STALE = 2  # seconds a log may be newer than the exit code beside it
LEAST = 15  # seconds waited however old the message is
UNSEEN = 170  # seconds waited when the message's age is unknown
SURE = 1  # seconds between the two looks that must both find no writer: an exit file is written just after the log closes
APPEARS = 5  # seconds a log with no file is given to appear
SAME = 0.05  # seconds by which the clocks of processes and of files may differ
FORM = "rm -f {log}.rc; ({command}) > {log} 2>&1; echo $? > {log}.rc"
NOTED = re.compile(rb"\[exited with code (-?\d{1,3})\]")  # the line closing a Claude Code background log
CODE = re.compile(r"-?\d{1,3}")
# A live start whose `echo $?` a double-quoted `bash -c` already turned into a number; `%s`: the exit files' names.
FILLED = r"[;\n][ \t]*echo[ \t]+\d{1,3}[ \t]*>[ \t]*['\"]?[^\s'\";]*(?<![\w.-])(?:%s)(?![\w.-])"
USAGE = ("usage: wait-4-min.py SECONDS [AGE] LOG... (a positive number, the message's age in seconds or unknown, then "
         "absolute log paths; AGE may be left out, as by an older hook that an open chat still runs)")


def budget(seconds, age):
    """Seconds still to wait, so that the wait ends SECONDS after the message was sent, inside its prompt cache."""
    if age is None:
        return min(seconds, UNSEEN)
    return max(min(seconds, LEAST), seconds - age)


def cut(line, width=WIDTH):
    return line if len(line) <= width else line[:width - 1] + "…"


def exit_files(log):
    """Where a run's exit code may stand: `{log}.rc`, and `{stem}.rc` unless a file `{stem}` owns that name."""
    stem, ending = os.path.splitext(log)
    return [f"{log}.rc"] + ([f"{stem}.rc"] if ending and not os.path.isfile(stem) else [])


def exit_file(log, rc):
    """(what the exit file holds, when it was written, whether the log grew after it); ("", 0, False) without one."""
    try:
        with open(rc, encoding="utf-8", errors="replace") as f:
            left, written = f.read().strip(), os.fstat(f.fileno()).st_mtime
    except FileNotFoundError:
        return "", 0, False
    if rc != f"{log}.rc" and not CODE.fullmatch(left):
        return "", 0, False  # a name the documented form does not own: only a plain exit code is taken from it
    try:
        return left, written, os.stat(log).st_mtime > written + STALE
    except FileNotFoundError:
        return left, written, False


def noted_exit(log):
    """(N, when the log last grew) when the last line of a log with no `.rc` is exactly `[exited with code N]`; else
    ("", None)."""
    if os.path.exists(f"{log}.rc"):
        return "", None
    try:
        with open(log, "rb") as f:
            written = os.fstat(f.fileno())
            f.seek(max(0, written.st_size - 64))  # longer than the line: a cut longer one cannot match
            lines = f.read().splitlines()
    except FileNotFoundError:
        return "", None
    found = NOTED.fullmatch(lines[-1]) if lines else None
    return (found[1].decode(), written.st_mtime) if found else ("", None)


def ago(moment):
    return f"{max(0, int(time.time() - moment))} s ago"


def missing(log):
    return not os.path.exists(log) and not os.path.exists(f"{log}.rc")


class Watch:
    """One log over the whole wait. After each `update`: `stands`, `why` behind it, and `done`, whether waiting is over."""

    def __init__(self, log):
        self.log, self.began = log, time.time()
        self.seen = {}  # (pid, born) of every process that held the log open, and of those above it
        self.whole = True  # whether `seen` has all of them
        self.alone = None  # when a look first found no writer, with none found since
        self.filled = False  # whether a live run of this log was seen with its exit code filled in before it ran
        self.stands, self.why, self.done = "RUNNING", "", False

    def settle(self, stands, why="", done=False):
        self.stands, self.why, self.done = stands, why, done

    def update(self, look):
        """`look()` gives the processes of this moment or raises `CannotLook`."""
        try:
            self._update(look)
        except OSError:
            self.settle("CANNOT READ", done=True)  # its block says why

    def _update(self, look):
        log, left_over = self.log, ""
        for rc in exit_files(log):  # read before the log: an exit code means the log is complete
            if not os.path.exists(log) and rc != f"{log}.rc":
                continue
            left, written, outgrown = exit_file(log, rc)
            if not left:
                continue
            if outgrown:
                left_over += (f" · {rc} holds exit {left} from {ago(written)} and the log grew after it: a new run, or a "
                              "child still writing")
            else:
                try:
                    newer = self.later_run(look, written)
                except writers.CannotLook as error:
                    if rc != f"{log}.rc":  # only the documented form removes its exit file before the run
                        return self.settle("UNKNOWN", f" · {rc} holds exit {left} from {ago(written)}, and whether a "
                                                      f"newer run lives could not be checked: {error}")
                    newer = False
                if newer:
                    left_over += f" · {rc} holds exit {left} from {ago(written)}, before this run started"
                    continue
                if self.filled:
                    return self.settle("ENDED", f"exit code unknown: this run's start stood in double quotes, where `$?` "
                                                f"is filled in before the run, so the {left} in {rc} is not its code · "
                                                f"{ago(written)}", True)
                how = "" if rc == f"{log}.rc" else (
                    f", read from {rc}: not this run's code if its start stood in double quotes, where `$?` is filled in "
                    "before the run")
                return self.settle("ENDED", f"exit {left}{how} · {ago(written)}", True)
        noted, noted_at = noted_exit(log)
        if noted:
            return self.settle("ENDED", f"exit {noted}, read from its last line · {ago(noted_at)}", True)
        try:
            stands, why = self.writers(look())
        except writers.CannotLook as error:
            stands, why = "UNKNOWN", f" · whether a process still writes it could not be checked: {error}"
        if stands != "ENDED":
            self.alone = None
            return self.settle(stands, left_over + why)
        now = time.monotonic()
        self.alone = now if self.alone is None else self.alone
        if missing(log):
            return self.settle("NO SUCH LOG", done=now - self.alone >= APPEARS)
        self.settle(stands, "exit code unknown: no process was found that still writes it, and no exit file of this run; "
                            f"the form that keeps the code: {FORM}{left_over}", now - self.alone >= SURE)

    def later_run(self, look, written):
        """Whether the run that lives now started after an exit file was written, which is then an earlier run's. `ps` tells
        a start to the second, and on Linux adds it to a boot time cut to the second too, so there a start told up to two
        seconds before the file counts as the later one: it is alive and writes the log."""
        now = look()
        written += SAME if now.proc else -2
        holders = now.holders(self.log)
        started = [one.started for one in holders if one]
        return (bool(started) and len(started) == len(holders) and min(started) > written
                or any(one.started > written for one in now.naming(self.log)))

    def writers(self, look):
        """(`RUNNING`, `UNKNOWN` or `ENDED`, why) by the processes of one look."""
        holders = look.holders(self.log)
        for one in holders:
            chain = look.chain(one) if one else []
            self.whole = self.whole and bool(chain) and chain[-1].parent in look.above
            self.seen.update({(above.pid, above.born): above for above in chain})
        names = "|".join(re.escape(os.path.basename(rc)) for rc in exit_files(self.log))
        filled = re.compile(FILLED % names)
        self.filled = self.filled or any(filled.search(" ".join(one.argv))
                                         for one in [*self.seen.values(), *look.naming(self.log)])
        if holders:
            return "RUNNING", ""
        gone = "no process holds it open" if os.path.exists(self.log) else "it is not there yet"
        known = look.naming(self.log) + [one for one in look.table.values() if (one.pid, one.born) in self.seen]
        if known:
            return "RUNNING", f" · {gone}, but {named(known)}, which names it or wrote it, still lives"
        if self.seen and self.whole:
            return "ENDED", ""  # all that wrote it are gone
        try:
            since, until = 0, os.stat(self.log).st_mtime + 1
        except FileNotFoundError:
            since, until = self.began - writers.YOUNG, self.began + APPEARS
        others = look.others(self.log, since, until)
        if others:
            return "UNKNOWN", (f" · {gone}, but {named(others)} lives and may still write it: look at that process, or wait "
                               "again")
        return "ENDED", ""


def named(processes):
    one = processes[0]
    more = len({process.pid for process in processes}) - 1
    return f"pid {one.pid} ({writers.program(one)})" + (f" or one of {more} more" if more else "")


def state(watch):
    """One log's head line and the lines under it, the newest last."""
    log = watch.log
    if watch.stands == "NO SUCH LOG":
        return f"NO SUCH LOG {log}", []
    count, last, grew = 0, deque(maxlen=TAIL if watch.stands == "ENDED" else 1), None
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            for line in f:
                count += 1
                last.append(line.rstrip("\n"))
            grew = os.fstat(f.fileno()).st_mtime
    except FileNotFoundError:
        pass  # an exit file with no log beside it, or a run that has not made its log: no lines to show
    except OSError as error:
        return f"CANNOT READ {log}: {error.strerror}", []
    if watch.stands == "ENDED":
        return f"ENDED {log} · {watch.why}", list(last)
    grown = "" if grew is None else f" · {count} lines, last grew {ago(grew)}"
    return f"{watch.stands} {log}{grown}{watch.why}", list(last)


def once(make):
    """`make()` at the first call, and the same result or `CannotLook` at every later one."""
    kept = []

    def give():
        if not kept:
            try:
                kept.append(make())
            except writers.CannotLook as error:
                kept.append(error)
        if isinstance(kept[0], writers.CannotLook):
            raise kept[0]
        return kept[0]
    return give


def wait(watches, limit):
    """Until every log is done, at the latest after `limit` seconds, those a sleeping machine lost counted too; the last
    look is always taken after the last pause, so that what is said is true when it is said."""
    began, began_wall = time.monotonic(), time.time()
    while True:
        looked = time.monotonic()
        open_yet = [watch.log for watch in watches if not watch.done]
        look = once(lambda: writers.Look(open_yet))
        for watch in watches:
            if not watch.done:
                watch.update(look)
        now = time.monotonic()
        left = limit - max(now - began, time.time() - began_wall)
        if all(watch.done for watch in watches):
            return
        if left <= 0:
            if not any(watch.stands == "ENDED" and not watch.done for watch in watches):
                return
            left = SURE  # one more look settles it
        time.sleep(min(max(1.0, min(10 * (now - looked), 5.0)), left))  # a look costs `lsof` a second


def answer(states, most=MOST):
    """Every log's block; too long for one answer, all tails shorten alike, and past that the last logs are counted."""
    for tail in range(TAIL, -1, -1):
        blocks = ["".join([f"{cut(head, HEAD)}\n", *(f"{cut(line)}\n" for line in lines[max(0, len(lines) - tail):])])
                  for head, lines in states]
        if sum(map(len, blocks)) < most:
            return "".join(blocks)
    kept, size = [], 0
    for block in blocks:
        if size + len(block) > most - 100:
            break
        kept.append(block)
        size += len(block)
    return "".join(kept) + f"NOT SHOWN: {len(blocks) - len(kept)} more logs; ask for them in another call\n"


def main(argv):
    try:
        seconds = float(argv[0])
    except (IndexError, ValueError):
        seconds = 0.0
    if argv[1:] and os.path.isabs(argv[1]):  # the previous form, SECONDS LOG...
        argv = [argv[0], "unknown", *argv[1:]]
    try:
        age = None if argv[1] == "unknown" else float(argv[1])
    except (IndexError, ValueError):
        age = -1.0
    logs = argv[2:]
    if not (math.isfinite(seconds) and seconds > 0 and (age is None or (math.isfinite(age) and age >= 0))
            and logs and all(os.path.isabs(log) for log in logs)):
        print(USAGE, file=sys.stderr)
        return 2
    limit = budget(seconds, age)
    note = "" if age is not None else (f"WAIT CAPPED at {limit:g} s, not {seconds:g}: when your message was sent is "
                                       "unknown\n")
    watches = [Watch(log) for log in logs]
    wait(watches, limit)
    sys.stdout.buffer.write((note + answer([state(watch) for watch in watches], MOST - len(note))).encode("utf-8", "replace"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
