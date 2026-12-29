"""What a tool's `tool.json` and a case file must hold; `prove` refuses the rest, so the guard need not ask again."""
import re

from .guard import Refused, Wrong

NAME, COMMAND, COMMIT = re.compile(r"[a-z][a-z0-9-]{1,31}"), re.compile(r"[\w.+-]+"), re.compile(r"[0-9a-f]{7,64}")
LINES = {"says": 160, "use": 160, "by_hand": 500, "chore": 160, "built": 40}
MOST_SUITES = 3600  # seconds a project's tests may take
SPOILS = ("remove", "empty", "unreadable", "hide")


def texts(value, may_be_empty=False):
    return isinstance(value, list) and all(isinstance(one, str) and "\0" not in one and (one or may_be_empty) for one in value)


def stays(path):
    return isinstance(path, str) and path.strip("/") != "" and not path.startswith("/") and ".." not in path.split("/") and "\0" not in path


def tool(name, raw):
    """The contract, checked; Refused names the first field that is wrong."""
    run, seconds, needs, depends = (raw.get(key) for key in ("run", "seconds", "needs", "depends"))
    most = MOST_SUITES + 20 if raw.get("suites") else 600  # suites end themselves first, so that what ran is told
    rows = [("name", NAME.fullmatch(name), "of the tool is no word of 2 to 32 small letters, digits and dashes, a letter first")]
    rows += [(key, isinstance(raw.get(key), str) and raw[key].strip() and len(raw[key]) <= size and raw[key].isprintable(),
              f"is no line of 1 to {size} characters") for key, size in LINES.items()]
    rows += [("use", str(raw.get("use")).split()[:1] == [name], "does not start with the tool's name"),
             ("built", re.fullmatch(r"[0-9]{8}-[0-9]{4}", str(raw.get("built"))), "is no time like 20261224-1530"),
             ("run", run and texts(run), "is no list of texts"),
             ("seconds", type(seconds) is int and 1 <= seconds <= most, f"is no whole number from 1 to {most}"),
             ("needs", texts(needs) and all(map(COMMAND.fullmatch, needs)), "is no list of command names"),
             ("depends", texts(depends) and all(map(stays, depends)), "is no list of globs inside the checkout")]
    for key, is_right, why in rows:
        if not is_right:
            raise Refused(f"its tool.json: \"{key}\" {why}")
    return raw


def case(raw):
    """The case, checked; Wrong names the first field that is wrong."""
    broken, paths, made, says = (raw.get(key, empty) for key, empty in (("break", []), ("paths", []), ("made", {}), ("says", [])))
    codes = (3, 4) if broken else (0, 1, 2, 3, 4)
    rows = (("from", isinstance(raw.get("from"), str) and raw["from"].strip(), "names no past run"),
            ("args", texts(raw.get("args"), True), "is no list of texts"),
            ("exit", type(raw.get("exit")) is int and raw["exit"] in codes, f"is none of {', '.join(map(str, codes))}"),
            ("made", isinstance(made, dict) and all(stays(path) and isinstance(text, str) for path, text in made.items()), "is no table of path and text"),
            ("paths", texts(paths) and all(map(stays, paths)) and (paths or made), "is no list of paths, and nothing is \"made\""),
            ("at", not paths or isinstance(raw.get("at"), str) and COMMIT.fullmatch(raw["at"]), "is no commit's hash"),
            ("out", isinstance(raw.get("out", ""), str), "is no text"),
            ("says", texts(says) and (says or raw.get("out") or broken or raw.get("exit") not in (0, 1)), "is no list of lines, and there is no \"out\""),
            ("never", texts(raw.get("never", [])), "is no list of texts"),
            ("break", isinstance(broken, list) and all(
                isinstance(one, dict) and one and all(kind in SPOILS and isinstance(what, str) and (COMMAND.fullmatch(what) if kind == "hide" else stays(what))
                                                      for kind, what in one.items()) for one in broken),
             f"is no list of {', '.join(SPOILS)}, each with what it spoils"))
    for key, is_right, why in rows:
        if not is_right:
            raise Wrong("case", f"\"{key}\" {why}")
    return {key: value for key, value in raw.items() if key != "held"}


def answers(raw):
    """Whether the case has a true answer, a red one too."""
    return not raw.get("break") and raw["exit"] in (0, 1)
