#!/usr/bin/env python
"""Application entry point.

Placeholder host for a future service/API layer (see `frontend/`). For now it
runs the same validation flow as the CLI so `python app.py ...` behaves like
`python -m psv ...`. Replace `main()` with a web/service bootstrap when the
frontend layer lands.
"""
from psv.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
