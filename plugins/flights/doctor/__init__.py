"""doctor: flights' health check per the plugin doctor contract, one `ok|WARN|FAIL {check}: {text}` line per finding.

`libexec/doctor [--since <RFC3339 UTC>]` restarts itself as `python3 -I -B`, puts the plugin root on sys.path and calls
`main`; read-only, it writes, moves and deletes nothing. The log folder, the map cache, the rule and the leftover rule links are
resolved by the code the hooks run (codebase_map.plugin_log, codebase_map.cache, open_flights.description,
link_cleanup.links), never a copy.

- __init__.py: main, the shared base checks (log-dir, errors, warnings, lock, log-size), the line and the time.
- hooks.py: what the hooks need: python, git, the map cache, the rule, the leftover rule links; the guard of the current folder's
  project, where it has one or tools.
"""

import json
import os
import stat
import unicodedata
from datetime import datetime, timedelta, timezone

PLUGIN = "flights"
DEFAULT_WINDOW = timedelta(hours=24)
MSG_CHARS = 200
SIZE_SHARE = 0.8
LOCK_LINE = "flights takes no lock file: its log appends rows unlocked and its map cache lands files by rename"

# The errors.jsonl events this plugin still writes, each (status, fix); an event not named here is WARN with no fix.
ERROR_EVENTS = {
    "map-unavailable": ("WARN", "the reason names the cause: a session folder deleted under the chat, git missing or"
                                " failing, a repository with no commit; the next session start tries again"),
    "map-build-failed": ("WARN", "the reason names the cause; the next session start at that commit builds again"),
    "payload-unreadable": ("WARN", "Claude Code sends a JSON object on stdin: a hand run of the hook pipes one"),
    "rule-links-not-removed": ("WARN", "the reason names the cause: make the rules folder writable, or remove its"
                                       " flights-*.md links by hand"),
    "open-flights-rule-unread": ("FAIL", "the reason names the cause: reinstall the flights plugin"),
    "open-flights-persona-unread": ("FAIL", "the reason names the cause: reinstall the flights plugin"),
    "open-flights-tool-refused": ("FAIL", "the reason says why Claude Code refused the tool: report it to the flights"
                                          " plugin"),
    "open-flights-failed": ("WARN", "the reason names the git command that failed"),
    "roles-not-installed": ("WARN", "the reason names the cause: make the Codex home writable, then start a session"),
    "agents-md-unread": ("WARN", "the reason names the cause: make the Codex home's AGENTS.md readable"),
    "opencode-not-installed": ("WARN", "the reason names the cause: make what it names readable and writable, then run"
                                       " README's OpenCode install command again"),
    "opencode-not-removed": ("WARN", "the reason names the cause: make what it names writable, then run the uninstall"
                                     " command again"),
    "rules-not-given": ("FAIL", "the reason names the cause: reinstall the flights plugin"),
    "persona-not-given": ("FAIL", "the reason names the cause: reinstall the flights plugin"),
    "hook-threw": ("FAIL", "a bug in the hook: report the traceback in errors.jsonl to the flights plugin"),
    "plugin-log-rows-dropped": ("FAIL", "rows were lost: make the log folder writable"),
}
# The warnings.jsonl events worth a line of their own; every other warning is summed into one ok line.
WARNING_EVENTS = {
    "run-prune-failed": ("WARN", "make the /tmp/flights-review or /tmp/flights-scout folder the row names removable, or"
                                 " remove it by hand"),
    "cache-prune-failed": ("WARN", "make the cache folder the row names writable; until then old cache files stay"),
    "opencode-not-updated": ("WARN", "the reason names the git command that failed; the installed release stays, and the"
                                     " next OpenCode start an hour later tries again"),
    "log-capped": ("WARN", None),
}


class Usage(Exception):
    """The command line is wrong; the message says how."""


def clean(text):
    """One line: every control or line-separator character a space."""
    return "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in str(text))


def say(status, check, text, fix=None):
    print(clean(f"{status} {check}: {text}" + (f" — fix: {fix}" if fix else "")), flush=True)


def parse_stamp(text):
    """An RFC3339 UTC time ending in Z as an aware datetime; ValueError for anything else."""
    if not isinstance(text, str) or not text.endswith("Z") or "T" not in text:
        raise ValueError(f"not an RFC3339 UTC time: {text!r}")
    return datetime.fromisoformat(text[:-1] + "+00:00")


def stamp(when):
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def since_of(argv, now):
    if not argv:
        return now - DEFAULT_WINDOW
    if len(argv) == 2 and argv[0] == "--since":
        try:
            return parse_stamp(argv[1])
        except ValueError:
            pass
    raise Usage("usage: libexec/doctor [--since <RFC3339 UTC, e.g. 2026-11-30T12:00:00Z>]")


def writable_ancestor(path):
    """The nearest existing ancestor of an absent path, and whether a folder can be made in it."""
    parent = os.path.dirname(os.path.abspath(path))
    while not os.path.lexists(parent) and os.path.dirname(parent) != parent:
        parent = os.path.dirname(parent)
    return parent, os.path.isdir(parent) and os.access(parent, os.W_OK | os.X_OK)


def check_folder(check, directory, absent_text, purpose):
    """A folder the plugin writes: True when it can be read for rows (it exists as a folder)."""
    try:
        mode = os.stat(directory).st_mode
    except FileNotFoundError:
        parent, ok = writable_ancestor(directory)
        if ok:
            say("ok", check, f"{directory} absent: {absent_text}")
        else:
            say("FAIL", check, f"{directory} absent and {parent} is not a writable folder: {purpose}", f"chmod u+rwx {parent}")
        return False
    except OSError as error:
        say("WARN", check, f"could not read {directory}: {error.strerror}")
        return False
    if not stat.S_ISDIR(mode):
        say("FAIL", check, f"{directory} is not a directory: {purpose}", f"move {directory} aside")
        return False
    if not os.access(directory, os.W_OK | os.X_OK):
        say("FAIL", check, f"{directory} is not writable: {purpose}", f"chmod u+rwx {directory}")
        return True
    return None


def read_rows(directory, name):
    """The rows of name and its rotated .1 as (ts, row); then the files that could not be read and the lines that are
    no row, each a sentence."""
    rows, problems = [], []
    for path in (os.path.join(directory, name + ".1"), os.path.join(directory, name)):
        bad = 0
        try:
            with open(path, "rb") as handle:
                for raw in handle:
                    if not raw.strip():
                        continue
                    try:
                        row = json.loads(raw)
                        rows.append((parse_stamp(row["ts"]), row))
                    except (ValueError, TypeError, KeyError):
                        bad += 1
        except FileNotFoundError:
            continue
        except OSError as error:
            problems.append(f"could not read {path}: {error.strerror}")
            continue
        if bad:
            problems.append(f"not counted: {bad} {'line' if bad == 1 else 'lines'} of {path} holding no log row")
    return rows, problems


def check_level(check, directory, name, kind, table, listed_only, since):
    """The errors or warnings base check: rows since `since` grouped by event, one line each, by the plugin's table."""
    if directory is None:
        say("WARN", check, f"could not read the {kind} rows: logging is off, neither PLUGIN_LOG_DIR nor HOME is set")
        return
    rows, problems = read_rows(directory, name)
    for problem in problems:
        say("WARN", check, problem)
    groups = {}
    for when, row in rows:
        if when < since:
            continue
        event = str(row.get("event") or "unnamed")
        count, last_when, last = groups.get(event, (0, None, None))
        if last_when is None or when >= last_when:
            last_when, last = when, row
        groups[event] = (count + 1, last_when, last)
    others = 0
    for event, (count, last_when, last) in sorted(groups.items(), key=lambda item: (-item[1][0], item[0])):
        if listed_only and event not in table:
            others += count
            continue
        status, fix = table.get(event, ("WARN", None))
        msg = clean(last.get("msg", ""))[:MSG_CHARS]
        say(status, check, f"{count} {event} rows since {stamp(since)}, last {stamp(last_when)}: {msg}", fix)
    if others:
        say("ok", check, f"{others} other {kind} rows since {stamp(since)}")
    elif not groups and not problems:
        say("ok", check, f"no {kind} rows since {stamp(since)}")


def check_log_size(directory, level_files, cap):
    if directory is None:
        say("WARN", "log-size", "could not read the level files: logging is off, neither PLUGIN_LOG_DIR nor HOME is set")
        return
    largest, problem = None, False
    for name in level_files:
        if name == "debug.jsonl":  # a bounded ring: its size is no finding
            continue
        path = os.path.join(directory, name)
        try:
            size = os.stat(path).st_size
        except FileNotFoundError:
            continue
        except OSError as error:
            say("WARN", "log-size", f"could not read {path}: {error.strerror}")
            problem = True
            continue
        if size > cap * SIZE_SHARE:
            say("WARN", "log-size", f"{path} is {size / 1048576:.1f} MiB of its {cap // 1048576} MiB cap; it moves aside to"
                                    f" {name}.1 at the cap")
            problem = True
        elif largest is None or size > largest[1]:
            largest = (name, size)
    if problem:
        return
    if largest is None:
        say("ok", "log-size", "no level file yet")
    else:
        say("ok", "log-size", f"largest level file {largest[0]} {largest[1] / 1048576:.1f} MiB of {cap // 1048576} MiB")


def main(argv, plugin_root):
    """Every check, in the contract's order, for the plugin at plugin_root; 0 once it ran."""
    env = dict(os.environ)
    since = since_of(argv, datetime.now(timezone.utc))
    from codebase_map import plugin_log

    from . import hooks

    directory = plugin_log.log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), PLUGIN)
    if directory is None:
        say("FAIL", "log-dir", "logging is off: neither PLUGIN_LOG_DIR nor HOME is set", "set HOME")
    elif check_folder("log-dir", directory, "no rows yet", "every row is lost") is None:
        say("ok", "log-dir", f"{directory} writable")
    check_level("errors", directory, plugin_log.LEVEL_FILES["error"], "error", ERROR_EVENTS, False, since)
    check_level("warnings", directory, plugin_log.LEVEL_FILES["warning"], "warning", WARNING_EVENTS, True, since)
    say("ok", "lock", LOCK_LINE)
    check_log_size(directory, plugin_log.LEVEL_FILES.values(), plugin_log.CAP_BYTES)
    hooks.check_tools(env)
    hooks.check_map_cache(env)
    hooks.check_rule(plugin_root)
    hooks.check_rule_links(env)
    hooks.check_project_guard(os.getcwd())
    return 0
