"""Catalog aggregation tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from psv.catalog import build_peripheral_categories, group_ids_for_peripheral  # noqa: E402
from psv.model.loader import load_model  # noqa: E402

MODEL = Path(__file__).resolve().parents[1] / "projects" / "postsiliconf1" / "model.yaml"


def test_peripheral_categories_from_model():
    model = load_model(MODEL)
    cats = build_peripheral_categories(model)
    assert len(cats) >= 3
    total_items = sum(len(c["items"]) for c in cats)
    assert total_items == len(model.groups)
    flash = next(i for c in cats for i in c["items"] if i["id"] == "flash")
    assert flash["check_count"] == 1
    print("PASS test_peripheral_categories_from_model")


def test_group_ids_for_i2c():
    model = load_model(MODEL)
    ids = group_ids_for_peripheral(model, "i2c")
    assert ids == ["i2c_reset"]
    print("PASS test_group_ids_for_i2c")


if __name__ == "__main__":
    test_peripheral_categories_from_model()
    test_group_ids_for_i2c()
