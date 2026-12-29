#!/usr/bin/env python3
"""The review kit's one entry: everything of a review that is no model call.

plan.py       cuts the change into packs and words the readers' asks
settle.py     groups the claims by place for a second pass, and again for those left open
report.py     writes what stands
judgment.py   writes the lander's judgment into the report
questions.py  what the readers and the settlers are asked
gitread.py    the change's files, as git names them, and the changed submodules
layout.py     numbered code around a diff or a place
definitions.py  where a definition starts and ends
far.py        definitions, uses and cited places elsewhere in the tree
sweep.py      removed names still standing, unchanged users of what changed
inventory.py  the names and files a change removed
textfile.py   files as text, and the paths a text names
"""
import json
import os
import sys
import traceback

# `python3 -I` leaves the script's folder off the path.
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "..", ".."))  # language_kit

import language_kit  # noqa: E402
from judgment import mark  # noqa: E402
from plan import plan  # noqa: E402
from report import report  # noqa: E402
from settle import again, settle  # noqa: E402

USAGE = """review.py: everything of a review that is no model call.

plan WORKTREE BASE OUT [INTENT FILE…]  cuts the change into packs, prints the readers' asks
settle OUT                             groups the readers' claims by place, prints one ask per file with the code that decides them
again OUT                              the same for the claims that round left open, with the code their own words name
report OUT [REPORT]                    prints what stands, for the lander; REPORT gets it with a status for each finding, LOW ones counted and waived
mark REPORT < ORDERS                   writes the lander's judgment into REPORT: `F1, F2 fixed|out|waived|open {why}`, `F3 same F1`, `NEW HIGH file:line`, `VERDICT …`

An ask is {id, prefix, ask}: the prefix is a file many asks share, so the prompt cache serves it; the answer goes to OUT/answers/{id}.txt.
plan, settle and again print {"system": file, "asks": [...], "say": one line}. Any failure exits 1 with FAILED and the cause.
"""


def _step(said, out):
    language_kit.carry(out)
    print(json.dumps(said))


def main():
    args = sys.argv[1:]
    verb = args[:1]
    try:
        if verb == ["plan"] and len(args) >= 4:
            _step(plan(args[1], args[2], os.path.abspath(args[3]), args[4:]), args[3])
        elif verb == ["settle"] and len(args) == 2:
            _step(settle(os.path.abspath(args[1])), args[1])
        elif verb == ["again"] and len(args) == 2:
            _step(again(os.path.abspath(args[1])), args[1])
        elif verb == ["report"] and len(args) in (2, 3):
            print("\n".join([report(os.path.abspath(args[1]), args[2] if len(args) > 2 else None), *language_kit.carry(args[1])]))
        elif verb == ["mark"] and len(args) == 2:
            print(mark(args[1], sys.stdin.read()))
        else:
            sys.exit(USAGE)
    except Exception as error:
        if not isinstance(error, (OSError, ValueError, KeyError)):  # not a cause the kit foresaw: keep where it arose
            traceback.print_exc()
        sys.exit(f"FAILED {args[0]}: {type(error).__name__}: {' '.join(str(error).split())}")


if __name__ == "__main__":
    main()
