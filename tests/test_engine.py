"""Engine + model tests using the mock transport (no hardware required)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from psv.engine.runner import Status, run  # noqa: E402
from psv.model.loader import load_model  # noqa: E402
from psv.model.schema import Access, Check, Expectation  # noqa: E402
from psv.engine.runner import evaluate_check  # noqa: E402
from psv.transport.mock_transport import MockTransport  # noqa: E402

DATASHEET = Path(__file__).resolve().parents[1] / "datasheets" / "stm32f103c8t6.yaml"


def _check(**kw):
    defaults = dict(id="t", name="t", access=Access("read32", 0x1000),
                    expect=Expectation(equals=1), citation="c")
    defaults.update(kw)
    return Check(**defaults)


def test_bitfield_extraction():
    a = Access("read32", 0xE0042000, shift=16, mask=0xFFFF)
    assert a.extract(0x10000410) == 0x1000
    assert a.extract(0x00006410) == 0x0000


def test_pass_fail_indeterminate():
    t = MockTransport({0x1000: 1})
    t.connect()
    assert evaluate_check(t, _check(expect=Expectation(equals=1))).status is Status.PASS
    assert evaluate_check(t, _check(expect=Expectation(equals=2))).status is Status.FAIL
    # address with no mock value -> read fails -> INDETERMINATE
    miss = _check(access=Access("read32", 0xDEAD))
    assert evaluate_check(t, miss).status is Status.INDETERMINATE


def test_expectation_forms():
    assert Expectation(one_of=(1, 2, 3)).matches(2)
    assert not Expectation(one_of=(1, 2, 3)).matches(9)
    assert Expectation(in_range=(10, 20)).matches(15)
    assert not Expectation(in_range=(10, 20)).matches(21)


def test_genuine_part_all_pass():
    model = load_model(DATASHEET)
    t = MockTransport({
        0xE0042000: (0x2000 << 16) | 0x410,  # valid rev + dev id
        0x1FFFF7E0: 64,
    })
    with t:
        result = run(t, model)
    assert result.passed
    assert result.counts["PASS"] == 3


def test_clone_part_flags_mismatch():
    """A clone with rev 0x0000 and 128 KB flash must FAIL the C8 model."""
    model = load_model(DATASHEET)
    t = MockTransport({
        0xE0042000: (0x0000 << 16) | 0x410,
        0x1FFFF7E0: 128,
    })
    with t:
        result = run(t, model)
    assert not result.passed
    assert result.counts["FAIL"] == 2
    assert result.counts["PASS"] == 1  # dev_id still matches


if __name__ == "__main__":
    import traceback
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}")
                traceback.print_exc()
    raise SystemExit(1 if failures else 0)
