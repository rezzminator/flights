"""Whether a project's tool may be used, decided by what it answers to its cases, whole and spoiled, never by what is said
about it. `prove` alone writes a tool's `proof.json`."""
import collections
import concurrent.futures
import json
import os
import sys
import tempfile
import time

import project_home

from . import contract, observe
from .guard import Project, Refused, Unlooked, Wrong, fault, inside, matching, read, short
from .plan import plan

FEWEST_ANSWERS, FEWEST_RUNS, FEWEST_BROKEN = 3, 2, 1
MOST_SPOILED = 500  # a plan above it is not run
# `is_held`: its faults name their kind alone; `is_new`: it comes from --held and is not stored yet
Case = collections.namedtuple("Case", "label is_held raw is_new")
Right = collections.namedtuple("Right", "case answer files depends seen")


def at_once(cpus):
    """Runs side by side: a quarter of the CPUs at most, one at least."""
    return max(1, min(8, (cpus or 1) // 4))


def progress(text):
    print(f"prove: {text}", file=sys.stderr, flush=True)


def wrong(case, kind, detail):
    """One fault's line; a held case's names its kind alone, for these lines reach the tool's builder."""
    return f"{case.label}: {kind}" if case.is_held else short(f"{case.label}: {kind}: {detail}", 1500)


def came(answer):
    return f"came exit {answer.exit}{f' ({answer.why})' if answer.why else ''}: {short(' | '.join(answer.lines))}"


def body(answer):
    """The answer without the two lines on what it covered, in no order."""
    return sorted(answer.lines[:-2])


def reshape(path):
    """The file stays, its lines no longer what they were."""
    with open(path, "rb") as handle:
        lines = handle.read().splitlines(True)
    if os.path.islink(path):
        os.unlink(path)
    with open(path, "wb") as handle:
        handle.write(b"".join(b"?! " + line for line in lines or [b"\n"]))


class Trial:
    """One tool put to its cases."""
    def __init__(self, project, name, tool):
        self.project, self.name, self.tool = project, name, tool
        folder = os.path.join(project.tools, name)
        texts = [json.dumps(tool["run"], ensure_ascii=False)]
        for place, folders, files in os.walk(folder):
            folders[:] = [one for one in folders if one != "__pycache__" and (place, one) != (folder, "cases")]
            texts += [read(os.path.join(place, one), one).decode("utf-8", "replace") for one in files
                      if place != folder or one not in ("tool.json", "proof.json")]
        self.code = "\n".join(texts)
        self.strace, self.blind = observe.tracer()
        self.unseen = {}  # case label: why its reads are not all observed

    def put(self, case):
        """A case as it stands: its fault's line, or Right."""
        files, depends, trees = [], {}, []

        def look(tree):
            trees.append(tree)
            for place, folders, names in os.walk(tree):
                folders[:] = [one for one in folders if os.path.join(place, one) not in (os.path.join(tree, ".git"), os.path.join(tree, self.project.inside))]
                files.extend(os.path.relpath(os.path.join(place, one), tree) for one in names)
            depends.update((glob, [os.path.relpath(path, tree) for path in matching(tree, glob)]) for glob in self.tool["depends"])

        def run(tool):
            files.clear()
            try:
                answer = self.project.run_case(tool, self.name, case.raw, look=look)
                return answer, fault(case.raw, answer)
            except Wrong as error:
                return None, error.args
        seen = None
        if self.strace and contract.answers(case.raw):
            with tempfile.TemporaryDirectory(prefix="flights-trace-") as folder:
                answer, found = run({**self.tool, "run": [*observe.command(self.strace, folder), *self.tool["run"]]})
                seen = None if found else observe.seen(folder, trees[-1])
            if found:  # the tracer may be why: the case is judged without it
                answer, found = run(self.tool)
            if not found:
                if seen is None:
                    self.unseen[case.label] = "its traced run gave no record"
                elif seen[2]:
                    self.unseen[case.label] = f"the tool ran {', '.join(seen[2])}: what is read there is not seen; inputs were taken by name too"
        else:
            answer, found = run(self.tool)
        return wrong(case, *found) if found else Right(case, answer, sorted(files), depends, seen)

    def notes(self):
        """What was not observed, said before any verdict: nothing unobserved counts as proven."""
        if self.blind:
            return [f"UNOBSERVED every read: {self.blind}; inputs were taken by the names in the tool's code and answers, "
                    "so a file it reads without naming was not spoiled"]
        return [f"UNOBSERVED {label}: {why}" for label, why in sorted(self.unseen.items())]

    def spoil(self, right, told, spoil, may_refuse):
        """(the fault's line or None, whether the answer stayed the same) of a case run with one thing spoiled."""
        spoils, look = [spoil], None
        if "reshape" in spoil:  # here, not in the guard: only `prove` asks for it
            spoils, look = [], lambda tree: reshape(inside(tree, spoil["reshape"]))
        answer = self.project.run_case(self.tool, self.name, right.case.raw, spoils=spoils, look=look)
        if answer.exit == right.answer.exit and body(answer) == body(right.answer):
            return None, True
        if not may_refuse:
            return wrong(right.case, "UNDECLARED", f"{told} the answer changes: the tool's code names that file, \"depends\" does not; {came(answer)}"), False
        if answer.exit not in (0, 1):
            return None, False
        lost = [line for line in right.answer.lines[:-2] if line not in answer.lines]
        return wrong(right.case, "SILENT", f"{told}: expected {short(lost[0]) if lost else 'the same answer'} or a refusal, {came(answer)}"), False


def gathered(project, name, held_file):
    """([Case], [faults]) of the tool's own cases and the held ones."""
    folder, cases, faults = os.path.join(project.tools, name, "cases"), [], []
    rows = []
    for file in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        try:
            rows.append(Case(f"case {file}", file.startswith("held-"), read(os.path.join(folder, file), f"the case {file}", True), False))
        except Refused as error:
            faults.append(str(error))
    if held_file:
        try:
            with open(held_file, "rb") as handle:
                held = json.loads(handle.read())
        except (OSError, ValueError) as error:
            raise Unlooked(f"the held cases in {held_file} cannot be read: {error}") from None
        if not isinstance(held, list) or not all(isinstance(one, dict) for one in held):
            raise Unlooked(f"{held_file} is no list of cases")
        rows += [Case(f"held case {at}", True, one, True) for at, one in enumerate(held, 1)]
    for one in rows:
        try:
            cases.append(one._replace(raw=contract.case(one.raw)))
        except Wrong as error:
            faults.append(wrong(one, *error.args))
    own = [one.raw for one in cases if not one.is_held]
    answering, broken = [raw for raw in own if contract.answers(raw)], [raw for raw in own if raw.get("break")]
    for found, fewest, what in ((len(answering), FEWEST_ANSWERS, "answering cases"), (len(broken), FEWEST_BROKEN, "cases with \"break\""),
                                (len({raw["from"].split()[0] for raw in answering}), FEWEST_RUNS, "past runs behind the answering cases")):
        if found < fewest:
            faults.append(f"{what}: expected at least {fewest}, found {found}")
    stored = [one.raw for one in cases if not one.is_new]
    return [one for one in cases if not one.is_new or one.raw not in stored], faults


def judge(project, name, held_file):
    """([notes], [lines], is it proven); Unlooked when nothing can be said about the tool."""
    if not os.path.isdir(os.path.join(project.tools, name)):
        raise Unlooked(f"there is no tool {name} in {project.tools}")
    try:
        tool, found = contract.tool(name, read(os.path.join(project.tools, name, "tool.json"), "its tool.json", True)), project.files_hash(name)
        project.fingerprint(tool, found)
        trial = Trial(project, name, tool)
    except Unlooked:
        raise
    except Refused as error:
        return [], [str(error)], False
    cases, faults = gathered(project, name, held_file)
    progress(f"plan: {len(cases)} cases")
    with concurrent.futures.ThreadPoolExecutor(at_once(os.cpu_count())) as pool:
        running = {pool.submit(trial.put, case): at for at, case in enumerate(cases)}
        put = [None] * len(cases)
        for done, future in enumerate(concurrent.futures.as_completed(running), 1):
            at = running[future]
            put[at] = future.result()
            progress(f"case {done} of {len(cases)}: {cases[at].label.removeprefix('case ')} {'a fault' if isinstance(put[at], str) else 'right'}")
        faults += [one for one in put if isinstance(one, str)]
        rights = [one for one in put if isinstance(one, Right)]
        tried = {glob for one in rights for glob, files in one.depends.items() if files}
        faults += [f"depends {glob}: NOT TRIED: no case that came out right holds a file it matches" for glob in tool["depends"] if glob not in tried]
        jobs, groups = plan([one for one in rights if contract.answers(one.case.raw)], tool["needs"], trial.code)
        notes = trial.notes() + groups
        left = collections.Counter(job.group for job in jobs)
        progress(f"plan: {len(jobs)} spoiled runs in {len(left)} groups")
        if len(jobs) > MOST_SPOILED:
            return notes, faults + [f"plan: {len(jobs)} spoiled runs are more than MOST_SPOILED {MOST_SPOILED}: nothing was spoiled"], False
        running = {pool.submit(trial.spoil, *job[:4]): at for at, job in enumerate(jobs)}
        spoiled, total = [None] * len(jobs), len(left)
        for future in concurrent.futures.as_completed(running):
            at = running[future]
            spoiled[at], group = future.result(), jobs[at].group
            left[group] -= 1
            if not left[group]:
                del left[group]
                shown = any(job.group == group and not job.right.case.is_held for job in jobs)  # held files are named nowhere
                progress(f"group {total - len(left)} of {total} done: {group[0]} {group[1] if shown else 'of held cases'}")
    faults += [line for line, _ in spoiled if line]
    if faults:
        return notes, faults, False
    held = [one.raw for one in cases if one.is_held]
    if project.files_hash(name) != found:
        raise Unlooked("its files changed while it was proven: prove it again")
    counts = {"cases": len(cases) - len(held), "held": len(held), "spoiled": len(spoiled)}
    write(project, name, [one.raw for one in cases if one.is_new], counts)
    same = sum(is_same for _, is_same in spoiled)
    return notes, [f"{same} of {len(spoiled)} spoiled runs gave the same answer: what was spoiled was not needed there",
                   f"PROVEN {counts['cases']} cases, {counts['held']} held, {counts['spoiled']} spoiled"], True


def write(project, name, held, counts):
    from codebase_map.cache import write_file
    from codebase_map.plugin_log import plugin_version

    folder = os.path.join(project.tools, name)
    for raw in held:
        at = next(at for at in range(1, 10_000) if not os.path.lexists(os.path.join(folder, "cases", f"held-{at}.json")))
        write_file(os.path.join(folder, "cases", f"held-{at}.json"), json.dumps(raw, indent=1, ensure_ascii=False) + "\n")
    proof = {"hash": project.files_hash(name), **counts, "date": time.strftime("%Y-%m-%d", time.gmtime()), "flights": plugin_version(dict(os.environ))}
    write_file(os.path.join(folder, "proof.json"), json.dumps(proof, indent=1) + "\n")


def prove(root, name, held_file=None):
    """Prints the verdict; 0 proven, 1 not, 2 when it could not judge."""
    project = Project(project_home.tracked(root))
    try:
        notes, lines, is_proven = judge(project, name, held_file)
        if not is_proven:
            lines.append(f"NOT PROVEN {len(lines)} faults")
            if os.path.lexists(os.path.join(project.tools, name, "proof.json")):  # an earlier proof stands for nothing now
                os.unlink(os.path.join(project.tools, name, "proof.json"))
    except (Refused, OSError) as error:
        print(f"NOT JUDGED: {error}")
        return 2
    print("\n".join(notes + lines))
    return 0 if is_proven else 1
