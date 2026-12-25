"""`project_home ROOT PART`: makes the part of ROOT's flights folder and prints its path; exit 2 with the reason when it cannot."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import project_home  # noqa: E402


def main(args):
    if len(args) != 2 or not os.path.isdir(args[0]):
        print("usage: project_home ROOT PART, ROOT a folder of the project" if len(args) != 2 else f"{args[0]} is no folder", file=sys.stderr)
        return 2
    try:
        print(project_home.make(*args))
    except (OSError, ValueError) as error:
        print(f"the flights folder of {args[0]} could not be made: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
