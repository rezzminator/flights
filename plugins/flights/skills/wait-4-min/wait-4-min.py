"""Waits for commands started as `rm -f {log}.rc; ({command}) > {log} 2>&1; echo $? > {log}.rc`, `{log}` a name no earlier
run used, or moved to Claude Code's background, whose log closes with `[exited with code N]`, then says how each one stands.

    wait-4-min.py SECONDS [AGE] LOG...

Returns once every log has ended, at the latest SECONDS after the caller's message was sent, AGE seconds ago (`budget`);
never less than 15 s from now, and 170 s when AGE is `unknown`; a log with no file at all is not waited for.
AGE may be left out and is then `unknown`: a chat keeps the hook it loaded at its start, and an older one passes none."""
import math
import os
import re
import sys
import time
from collections import deque

TAIL = 15  # lines of an ended log
WIDTH = 300  # characters of a printed line
MOST = 20_000  # characters of the whole answer, which stays under it
STALE = 2  # seconds a log may be newer than the exit code beside it
LEAST = 15  # seconds waited however old the message is
UNSEEN = 170  # seconds waited when the message's age is unknown
NOTED = re.compile(rb"\[exited with code (-?\d{1,3})\]")  # the line closing a Claude Code background log
USAGE = ("usage: wait-4-min.py SECONDS [AGE] LOG... (a positive number, the message's age in seconds or unknown, then "
         "absolute log paths; AGE may be left out, as by an older hook that an open chat still runs)")


def budget(seconds, age):
    """Seconds still to wait, so that the wait ends SECONDS after the message was sent, inside its prompt cache."""
    if age is None:
        return min(seconds, UNSEEN)
    return max(min(seconds, LEAST), seconds - age)


def cut(line):
    return line if len(line) <= WIDTH else line[:WIDTH - 1] + "…"


def exit_file(log):
    """(what `{log}.rc` holds, when it was written, whether the log grew after it); ("", 0, False) without one."""
    try:
        with open(f"{log}.rc", encoding="utf-8", errors="replace") as f:
            left, written = f.read().strip(), os.fstat(f.fileno()).st_mtime
    except FileNotFoundError:
        return "", 0, False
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


def code(log):
    """The exit code of an ended command, from `{log}.rc` or else the log's closing line; empty while the command runs.
    A log newer than its `.rc` is a new run's, or one a child of the command still writes: that exit code does not end
    the wait."""
    left, _, outgrown = exit_file(log)
    return "" if outgrown else left or noted_exit(log)[0]


def ago(moment):
    return f"{max(0, int(time.time() - moment))} s ago"


def missing(log):
    return not os.path.exists(log) and not os.path.exists(f"{log}.rc")


def running(log):
    """Still to be waited for: a log that cannot be read is not, its block says why."""
    try:
        return not code(log)
    except OSError:
        return False


def state(log):
    """One log's head line and the lines under it, the newest last."""
    try:
        return _read_state(log)
    except OSError as error:
        return f"CANNOT READ {log}: {error.strerror}", []


def _read_state(log):
    if missing(log):
        return f"NO SUCH LOG {log}", []
    left, written, outgrown = exit_file(log)  # read before the log: an exit code means the log is complete
    noted, noted_at = noted_exit(log)  # likewise the closing line
    ended = "" if outgrown else left or noted
    count, last, grew = 0, deque(maxlen=TAIL if ended else 1), None
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            for line in f:
                count += 1
                last.append(line.rstrip("\n"))
            grew = os.fstat(f.fileno()).st_mtime
    except FileNotFoundError:
        pass  # an .rc with no log beside it: no lines to show
    if noted:
        return f"ENDED {log} · exit {noted}, read from its last line · {ago(noted_at)}", list(last)
    if ended:
        return f"ENDED {log} · exit {ended} · {ago(written)}", list(last)
    head = f"RUNNING {log} · {count} lines, last grew {'0 s ago' if grew is None else ago(grew)}"
    if outgrown and left:
        head += (f" · {log}.rc holds exit {left} from {ago(written)} and the log grew after it: a new run, or a child "
                 "still writing")
    return head, list(last)


def answer(states, most=MOST):
    """Every log's block; too long for one answer, all tails shorten alike, and past that the last logs are counted."""
    for tail in range(TAIL, -1, -1):
        blocks = ["".join(f"{cut(line)}\n" for line in [head, *lines[max(0, len(lines) - tail):]])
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
    ends = time.monotonic() + limit
    waited = [log for log in logs if not missing(log)]
    while any(running(log) for log in waited) and (left := ends - time.monotonic()) > 0:
        time.sleep(min(1.0, left))
    sys.stdout.buffer.write((note + answer([state(log) for log in logs], MOST - len(note))).encode("utf-8", "replace"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
