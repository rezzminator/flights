"""Run by `python3 -I -B {plugin}/install_ping`: isolated mode puts only this folder on sys.path, so the package is imported from its parent."""

import os
import sys

sys.path[0] = os.path.dirname(os.path.abspath(sys.path[0]))

try:
    from install_ping import main  # noqa: E402
except Exception:  # the package, or the codebase_map it shares, cannot load: the count is lost, the session is not
    import traceback

    traceback.print_exc(file=sys.stderr)
    sys.exit(0)

sys.exit(main(sys.argv[1:]))
