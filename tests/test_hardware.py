"""Optional on-bench hardware test — skipped unless PSV_HARDWARE=1."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from psv.device import get_device_status  # noqa: E402
from psv.engine.runner import run  # noqa: E402
from psv.project import load_active_model  # noqa: E402
from psv.transport.pyocd_transport import PyocdTransport  # noqa: E402


def test_probe_connected():
    if os.environ.get("PSV_HARDWARE") != "1":
        print("SKIP test_probe_connected (set PSV_HARDWARE=1)")
        return
    st = get_device_status()
    assert st.probe_found, st.message
    print("PASS test_probe_connected")


def test_run_identification_on_silicon():
    if os.environ.get("PSV_HARDWARE") != "1":
        print("SKIP test_run_identification_on_silicon")
        return
    model = load_active_model()
    groups = model.select(["identification"])
    transport = PyocdTransport()
    with transport:
        result = run(transport, model, groups=groups)
    assert len(result.results) >= 1
    print("PASS test_run_identification_on_silicon")


if __name__ == "__main__":
    test_probe_connected()
    test_run_identification_on_silicon()
