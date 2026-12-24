#!/usr/bin/env python3
"""The scout kit's one entry: everything of a scouting that is no model call.

seek.py      ranks the files a brief points at and asks which to open
opening.py   opens them in packs, then what their readers named and did not see
check.py     lays the kept lines out for the two checking asks
handover.py  prints what stays, in pages
common.py    the tree's files, a reader's rows, numbered lines
prompts.py   what the small readers are told
"""
import json
import os
import sys
import traceback

# `python3 -I` leaves the script's folder off the path; the review and show kits are read from theirs.
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "review"), os.path.join(HERE, "..", "show")]
sys.path.append(os.path.join(HERE, "..", ".."))  # language_kit

import language_kit  # noqa: E402
from check import check  # noqa: E402
from handover import lines  # noqa: E402
from opening import more, read  # noqa: E402
from seek import seek  # noqa: E402

USAGE = """scout.py: everything of a scouting that is no model call: from a request to the lines of the repository its builder needs.

seek ROOT OUT BRIEF  finds what the brief names, ranks the files, prints the asks that choose what to open
read OUT             opens the chosen files whole, prints the asks that keep line ranges
more OUT             the same for what those readers named and did not see
check OUT            lays the kept lines out as he would get them, prints the asks that take places out and name what is missing
lines OUT [SEEN]     prints what is left, with what was missing, in pages parted by a form feed, and names what did not fit; SEEN, when given, then holds what he has been shown

An ask is {id, prefix, ask}, as in ../review/review.py. Any failure exits 1 with FAILED and the cause.
"""


def _step(said, out):
    language_kit.carry(out)
    print(json.dumps(said))


def main():
    args = sys.argv[1:]
    verb = args[:1]
    try:
        if verb == ["seek"] and len(args) == 4:
            _step(seek(args[1], os.path.abspath(args[2]), args[3]), args[2])
        elif verb == ["read"] and len(args) == 2:
            _step(read(os.path.abspath(args[1])), args[1])
        elif verb == ["more"] and len(args) == 2:
            _step(more(os.path.abspath(args[1])), args[1])
        elif verb == ["check"] and len(args) == 2:
            _step(check(os.path.abspath(args[1])), args[1])
        elif verb == ["lines"] and len(args) in (2, 3):
            first, *rest = lines(os.path.abspath(args[1]), *args[2:]).split("\f")
            print("\f".join(["\n".join([first, *language_kit.carry(args[1])]), *rest]))
        else:
            sys.exit(USAGE)
    except Exception as error:
        if not isinstance(error, (OSError, ValueError, KeyError)):  # not a cause the kit foresaw: keep where it arose
            traceback.print_exc()
        sys.exit(f"FAILED {args[0]}: {type(error).__name__}: {' '.join(str(error).split())}")


if __name__ == "__main__":
    main()
