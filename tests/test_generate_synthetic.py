from pathlib import Path

from src.data.generate_synthetic import generate_all


def test_generate_synthetic_creates_expected_tables(tmp_path: Path) -> None:
    outputs = generate_all(tmp_path)
    expected = {
        "suppliers": 40,
        "products": 120,
        "warehouses": 8,
        "purchase_orders": 2500,
        "shipments": 4000,
        "inventory_movements": 5000,
    }
    for name, count in expected.items():
        path = outputs[name]
        assert path.exists()
        line_count = sum(1 for _ in path.open("r", encoding="utf-8")) - 1
        assert line_count == count
