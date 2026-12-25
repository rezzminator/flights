"""What is spoiled for which case: every input a case read, files read alike in one folder spoiled as representatives."""
import collections
import os
import re

WHOLE_GROUP = 4  # a group of more files than this is spoiled as representatives, one run for each way
EACH = {"declared": ("remove", "empty"), "named": ("remove",), "answered": ("unreadable",), "read": ("unreadable",)}
# A file the answer names is only made unreadable: without it, or with another content, a true answer changes too.
CUT = {"declared": ("remove", "empty", "reshape"), "named": ("remove", "empty", "reshape"), "answered": ("unreadable",),
       "read": ("remove", "empty", "reshape", "unreadable")}
TOLD = {"remove": "without {}", "empty": "with {} empty", "reshape": "with {} reshaped", "unreadable": "with {} unreadable"}
Job = collections.namedtuple("Job", "right told spoil may_refuse group")


def pattern(path):
    """The group a file belongs to: its first two folders and its ending, its whole name when it has none."""
    *folders, name = path.split("/")
    ending = os.path.splitext(name)[1]
    kind = f"*{ending}" if ending else name
    return "/".join([*folders[:2], "**", kind]) if folders else kind


def names(text, word):
    return bool(re.search(r"(?<![\w.-])" + re.escape(word) + r"(?![\w-]|\.\w)", text))


def question(raw):
    """The case's arguments, with the text of each file they name that the case brings along."""
    return "\n".join([*raw["args"], *(raw["made"][one] for one in raw["args"] if one in raw.get("made", {}))])


def roles(path, right, declared, said, code):
    """What the file is to this case; none when it is no input of it."""
    found = ["declared"] if path in declared else []
    if path in said and re.search(r"(?<![\w./-])" + re.escape(path) + r"(?![\w/-]|\.\w)", said):
        return found + ["answered"]
    if found:
        return found
    by_name = names(code, os.path.basename(path))
    # What the question names is what the tool answers about, never an input to declare, however common the word is in its code.
    named = "read" if names(question(right.case.raw), path) else "named"
    if right.seen is None:
        return [named if by_name else "read"]  # nobody saw what it read: any file may be an input
    read, looked, far = right.seen
    if by_name and (path in read or path in looked or far):
        return [named]
    return ["read"] if path in read else []


def plan(rights, needs, code):
    """([Job], [a line for each group cut to representatives])."""
    jobs, groups = [], collections.defaultdict(list)  # (role, pattern): [(right, its files of the group)]
    for right in rights:
        jobs += [Job(right, f"without the command {one}", {"hide": one}, True, ("command", one)) for one in needs]
        declared = {path for found in right.depends.values() for path in found}
        said, mine = "\n".join(right.answer.lines[:-2]), collections.defaultdict(list)
        for path in right.files:
            for role in roles(path, right, declared, said, code):
                mine[role, pattern(path)].append(path)
        for key, files in mine.items():
            groups[key].append((right, files))
    notes = []
    for key, reading in sorted(groups.items()):
        role, label = key
        files = sorted({path for _, mine in reading for path in mine})

        def job(right, kind, path, more=""):
            return Job(right, TOLD[kind].format(path) + more, {kind: path}, role != "named", key)

        if len(files) <= WHOLE_GROUP:
            jobs += [job(right, kind, path) for right, mine in reading for path in mine for kind in EACH[role]]
            continue
        reading = sorted(reading, key=lambda one: one[0].case.is_held)
        chosen = []
        for at, kind in enumerate(CUT[role]):
            right, mine = reading[at % len(reading)]
            path = mine[at % len(mine)]
            jobs.append(job(right, kind, path, f" (one of {len(files)} {label})"))
            chosen.append(TOLD[kind].format("a file of a held case" if right.case.is_held else path))
        shown = "of held cases" if all(right.case.is_held for right, _ in reading) else label
        notes.append(f"GROUP {shown} ({role}): {len(files)} files, spoiled only as representatives: {', '.join(chosen)}")
    return jobs, notes
