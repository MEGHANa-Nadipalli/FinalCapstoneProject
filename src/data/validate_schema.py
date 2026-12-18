from __future__ import annotations

from pathlib import Path

import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Check, Column, DataFrameSchema

SHIPMENTS_SCHEMA = DataFrameSchema(
    {
        "shipment_id": Column(str, Check.str_matches(r"^SHP-\d{6}$"), unique=True, nullable=False),
        "po_id": Column(str, Check.str_matches(r"^PO-\d{6}$"), nullable=False),
        "supplier_id": Column(str, Check.str_matches(r"^SUP-\d{4}$"), nullable=False),
        "warehouse_id": Column(str, Check.str_matches(r"^WH-\d{2}$"), nullable=False),
        "transport_mode": Column(str, Check.isin(["AIR", "SEA", "ROAD", "RAIL"]), nullable=False),
        "ship_date": Column(pa.DateTime, nullable=False),
        "actual_delivery_date": Column(pa.DateTime, nullable=True),
        "shipped_qty": Column(int, Check.ge(1), nullable=False),
        "received_qty": Column("Int64", Check.ge(0), nullable=True),
        "damage_flag": Column(bool, nullable=False),
        "delay_reason_clean": Column(str, nullable=False),
    },
    checks=[
        Check(
            lambda df: bool(
                (
                    df.loc[df["actual_delivery_date"].notna(), "actual_delivery_date"]
                    >= df.loc[df["actual_delivery_date"].notna(), "ship_date"]
                ).all()
            ),
            error="actual_delivery_date must be on or after ship_date",
        ),
        Check(
            lambda df: bool(
                (
                    df.loc[df["received_qty"].notna(), "received_qty"]
                    <= df.loc[df["received_qty"].notna(), "shipped_qty"]
                ).all()
            ),
            error="received_qty must not exceed shipped_qty after cleaning",
        ),
    ],
    coerce=True,
    strict=False,
)


def validate_shipments(df: pd.DataFrame) -> pd.DataFrame:
    """Validate cleaned shipments DataFrame against Pandera schema."""
    return SHIPMENTS_SCHEMA.validate(df, lazy=True)


def main(processed_dir: Path = Path("data/processed")) -> None:
    shipments_path = processed_dir / "shipments_clean.parquet"
    df = pd.read_parquet(shipments_path)
    validate_shipments(df)
    print(f"Validated {len(df)} shipment rows successfully.")


if __name__ == "__main__":
    main()
