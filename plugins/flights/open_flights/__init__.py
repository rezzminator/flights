"""open_flights: what the `open-flights` tool is (hooks/open-flights.ts): its description, and the open worktrees a call
lists. Run as `python3 -I -B {plugin}/open_flights describe` or `... list BASE [REPO]`; it reads and never writes.

`describe` prints one JSON object {"description", "fault", "personaFault"}; `list` prints the worktrees of the repository holding REPO
(else BASE; a relative REPO is read from BASE), and a failure is exit 1 with the reason on stderr.

- __main__.py: puts the package's parent on sys.path, which `python3 -I` leaves out, and calls main.
- description.py: the description: agent-rules/persona.md and rules/life-cycle.md as they stand, then what a call does.
- worktrees.py: the linked worktrees, one line each, as git names them.
"""

from __future__ import annotations

import json
import os
import sys

from codebase_map.command import Unavailable

from .description import compose
from .worktrees import listing

USAGE = "usage: open_flights describe | list BASE [REPO]"


def main(argv: list[str], plugin_root: str) -> int:
    """One verb; 0 once answered, 1 when the listing failed, 2 for a wrong command line."""
    if argv == ["describe"]:
        description, fault, persona_fault = compose(plugin_root)
        print(json.dumps({"description": description, "fault": fault, "personaFault": persona_fault}))
        return 0
    if len(argv) in (2, 3) and argv[0] == "list":
        repo = os.path.join(argv[1], argv[2]) if len(argv) == 3 else argv[1]
        try:
            print(listing(repo, dict(os.environ)))
        except Unavailable as error:
            print(error, file=sys.stderr)
            return 1
        return 0
    print(USAGE, file=sys.stderr)
    return 2
