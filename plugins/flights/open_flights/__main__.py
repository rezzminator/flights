"""Run by `python3 -I -B {plugin}/open_flights`: isolated mode puts only this folder on sys.path, so the package is imported from its parent."""

import os
import sys

sys.path[0] = os.path.dirname(os.path.abspath(sys.path[0]))

from open_flights import main  # noqa: E402

# A file name git prints may hold bytes no encoding names: replaced, never a crash.
sys.stdout.reconfigure(errors="replace")
sys.exit(main(sys.argv[1:], sys.path[0]))
