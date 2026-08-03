"""Extraction tests with mocked Claude (no API key)."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from psv.extract.scan import scan_documents  # noqa: E402

SAMPLE_YAML = """
target:
  name: TESTMCU
  family: Test
  reference: doc
metadata:
  summary: test
groups:
  - id: id
    name: ID
    category: System
    peripheral_id: identification
    checks:
      - id: id.x
        name: Test
        access:
          op: read32
          address: 0x1000
        expect:
          equals: 1
        citation: test doc
"""


def test_scan_writes_valid_draft():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        doc = tmp_path / "ref.txt"
        doc.write_text("Device ID register at 0x1000 equals 1", encoding="utf-8")
        draft = tmp_path / "draft.yaml"
        with patch("psv.extract.scan.draft_model_path", return_value=draft), patch(
            "psv.extract.scan.active_model_path", return_value=tmp_path / "missing.yaml"
        ), patch("psv.extract.scan.call_claude_for_yaml", return_value=SAMPLE_YAML):
            _text, summary = scan_documents([doc])
        assert summary["checks"] == 1
        assert draft.exists()
    print("PASS test_scan_writes_valid_draft")


if __name__ == "__main__":
    test_scan_writes_valid_draft()
