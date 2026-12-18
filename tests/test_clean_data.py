from pathlib import Path

import pandas as pd

from src.data.clean_data import run_cleaning
from src.data.generate_synthetic import generate_all
from src.data.validate_schema import validate_shipments


def test_clean_and_validate_shipments(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    interim = tmp_path / "interim"
    processed = tmp_path / "processed"
    generate_all(raw)
    outputs = run_cleaning(raw, interim, processed)

    shipments = pd.read_parquet(outputs["shipments_clean"])
    validated = validate_shipments(shipments)
    assert len(validated) > 0
    assert (interim / "shipments_quarantine.parquet").exists()
