"""Mock memory builder tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from psv.engine.runner import Status, run  # noqa: E402
from psv.mock_memory import build_mock_memory  # noqa: E402
from psv.model.loader import load_model  # noqa: E402
from psv.transport.mock_transport import MockTransport  # noqa: E402

MODEL = Path(__file__).resolve().parents[1] / "projects" / "postsiliconf1" / "model.yaml"


def test_mock_memory_all_pass():
    model = load_model(MODEL)
    transport = MockTransport(build_mock_memory(model))
    with transport:
        result = run(transport, model)
    assert result.passed
    assert result.counts["FAIL"] == 0
    print("PASS test_mock_memory_all_pass")


if __name__ == "__main__":
    test_mock_memory_all_pass()
