"""Starts the dashboard.  The same as ``python -m warehouse_sim``, which has other commands too."""

import sys

if sys.version_info < (3, 11):  # noqa: UP036 - says so, instead of failing on an import
    sys.exit("Robot Warehouse Sim needs Python 3.11 or newer.")

from warehouse_sim.__main__ import main

if __name__ == "__main__":  # comparing methods starts more of these, which must not run it again
    sys.exit(main())
