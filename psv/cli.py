"""Command-line entry point for the post-silicon validation tool.

Example:
    python -m psv --datasheet datasheets/stm32f103c8t6.yaml
    python -m psv --datasheet datasheets/stm32f103c8t6.yaml --group identification
    python -m psv --datasheet datasheets/stm32f103c8t6.yaml --mock
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from .engine.runner import Status, run
from .mock_memory import build_mock_memory
from .model.loader import ModelError, load_model
from .report.reporter import render_markdown, write_json, write_markdown
from .transport.base import TransportError

_STATUS_ICON = {"PASS": "✅", "FAIL": "❌", "INDETERMINATE": "⚠️"}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="psv", description="Post-silicon validation against a datasheet model.")
    p.add_argument("--datasheet", required=True, help="Path to the YAML datasheet model.")
    p.add_argument("--group", action="append", dest="groups",
                   help="Only run this group id (repeatable). Default: all groups.")
    p.add_argument("--target-override", default="cortex_m",
                   help="pyOCD target type (default: cortex_m).")
    p.add_argument("--unique-id", default=None, help="Probe unique ID to select a specific ST-Link.")
    p.add_argument("--report-dir", default="reports", help="Directory for JSON + Markdown reports.")
    p.add_argument("--mock", action="store_true",
                   help="Use the in-memory mock transport instead of real hardware.")
    p.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging.")
    return p


def _make_transport(args):
    if args.mock:
        from .transport.mock_transport import MockTransport
        model = load_model(args.datasheet)
        return MockTransport(build_mock_memory(model)), "mock"
    from .transport.pyocd_transport import PyocdTransport
    return PyocdTransport(target_override=args.target_override, unique_id=args.unique_id), "ST-Link (pyOCD)"


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # Windows consoles default to cp1252; status icons are UTF-8.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    try:
        model = load_model(args.datasheet)
    except ModelError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    selected = model.select(args.groups)
    if not selected:
        print(f"error: no matching groups for {args.groups}", file=sys.stderr)
        return 2

    transport, probe_label = _make_transport(args)

    try:
        with transport:
            result = run(transport, model, groups=selected)
    except TransportError as exc:
        print(f"error: could not validate target: {exc}", file=sys.stderr)
        return 3

    # Console summary
    print(render_markdown(result, probe=probe_label))

    # Persist timestamped artifacts (FR4.3/FR4.4)
    ts = datetime.now(timezone.utc)
    stamp = ts.strftime("%Y%m%dT%H%M%SZ")
    iso = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    slug = model.target_name.replace("/", "_").replace(" ", "_")
    report_dir = Path(args.report_dir)
    json_path = write_json(result, report_dir / f"{slug}_{stamp}.json", timestamp=iso, probe=probe_label)
    md_path = write_markdown(result, report_dir / f"{slug}_{stamp}.md", timestamp=iso, probe=probe_label)
    print(f"\nReports written:\n  {json_path}\n  {md_path}")

    # Exit non-zero if anything failed or was indeterminate, so this is CI-usable.
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
