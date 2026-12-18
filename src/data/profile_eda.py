from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

TABLES = [
    "suppliers",
    "products",
    "warehouses",
    "purchase_orders",
    "shipments",
    "inventory_movements",
]


def build_eda_report(raw_dir: Path = Path("data/raw")) -> dict:
    report: dict[str, dict] = {}
    for name in TABLES:
        df = pd.read_csv(raw_dir / f"{name}.csv", keep_default_na=False)
        empty_counts = {
            col: int((df[col].astype(str).str.strip() == "").sum()) for col in df.columns
        }
        report[name] = {
            "row_count": len(df),
            "column_count": len(df.columns),
            "duplicate_rows": int(df.duplicated().sum()),
            "empty_or_blank_cells": empty_counts,
        }
    return report


def main(
    raw_dir: Path = Path("data/raw"),
    interim_dir: Path = Path("data/interim"),
) -> None:
    interim_dir.mkdir(parents=True, exist_ok=True)
    report = build_eda_report(raw_dir)
    out_path = interim_dir / "eda_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved EDA profile to {out_path}")


if __name__ == "__main__":
    main()
