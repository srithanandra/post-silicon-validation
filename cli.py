#!/usr/bin/env python
"""Top-level CLI shim.

Delegates to `psv.cli` so the package stays the single source of truth while a
root-level `cli.py` matches the team's standard layout. Equivalent to
`python -m psv ...`.
"""
from psv.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
