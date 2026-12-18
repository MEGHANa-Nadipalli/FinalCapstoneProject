from __future__ import annotations

from pathlib import Path

import pandas as pd

REASON_MAP = {
    "": "NONE",
    "NONE": "NONE",
    "PORT CONGESTION": "PORT_CONGESTION",
    "PORT_CONGESTION": "PORT_CONGESTION",
    "WEATHER": "WEATHER",
    "CUSTOMS_HOLD": "CUSTOMS_HOLD",
    "CARRIER DELAY": "CARRIER_DELAY",
}


def clean_suppliers(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["supplier_id"] = out["supplier_id"].astype(str).str.strip().str.upper()
    out["supplier_name"] = out["supplier_name"].astype(str).str.strip()
    out["region"] = out["region"].astype(str).str.strip().str.upper()
    out["tier"] = out["tier"].astype(str).str.strip().str.upper()
    out["sla_tier"] = out["sla_tier"].astype(str).str.strip().str.upper()
    out["contracted_lead_days"] = pd.to_numeric(
        out["contracted_lead_days"], errors="coerce"
    ).astype("int64")
    out["on_time_target_pct"] = pd.to_numeric(out["on_time_target_pct"], errors="coerce").fillna(
        90.0
    )
    out["active_flag"] = out["active_flag"].astype(bool)
    return out.drop_duplicates(subset=["supplier_id"]).reset_index(drop=True)


def clean_products(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["product_id"] = out["product_id"].astype(str).str.strip().str.upper()
    out["sku"] = out["sku"].astype(str).str.strip().str.upper()
    out["category"] = out["category"].astype(str).str.strip().str.upper()
    out["unit_cost_usd"] = pd.to_numeric(out["unit_cost_usd"], errors="coerce").clip(lower=0.01)
    out["weight_kg"] = pd.to_numeric(out["weight_kg"], errors="coerce").clip(lower=0.01)
    out["shelf_life_days"] = pd.to_numeric(out["shelf_life_days"], errors="coerce").astype("int64")
    out["criticality"] = out["criticality"].astype(str).str.strip().str.upper()
    return out.drop_duplicates(subset=["product_id"]).reset_index(drop=True)


def clean_warehouses(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in ["warehouse_id", "warehouse_name", "city", "country", "timezone"]:
        out[col] = out[col].astype(str).str.strip()
    out["warehouse_id"] = out["warehouse_id"].str.upper()
    out["max_capacity_units"] = pd.to_numeric(out["max_capacity_units"], errors="coerce").astype(
        "int64"
    )
    return out.drop_duplicates(subset=["warehouse_id"]).reset_index(drop=True)


def clean_purchase_orders(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    out = df.drop_duplicates().copy()
    out["order_date"] = pd.to_datetime(out["order_date"])
    out["promised_delivery_date"] = pd.to_datetime(out["promised_delivery_date"])
    out["ordered_qty"] = pd.to_numeric(out["ordered_qty"], errors="coerce").astype("int64")
    out["unit_price_usd"] = pd.to_numeric(out["unit_price_usd"], errors="coerce")

    bad_mask = (out["promised_delivery_date"] < out["order_date"]) | (out["ordered_qty"] <= 0)
    quarantined = out[bad_mask].copy()
    clean = out[~bad_mask].drop_duplicates(subset=["po_id"]).reset_index(drop=True)
    return clean, quarantined.reset_index(drop=True)


def clean_shipments(
    df: pd.DataFrame, valid_po_ids: set[str] | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    out = df.drop_duplicates().copy()
    out["ship_date"] = pd.to_datetime(out["ship_date"])
    out["actual_delivery_date"] = pd.to_datetime(out["actual_delivery_date"], errors="coerce")
    out["shipped_qty"] = pd.to_numeric(out["shipped_qty"], errors="coerce").astype("int64")
    out["received_qty"] = pd.to_numeric(out["received_qty"], errors="coerce")
    out["damage_flag"] = out["damage_flag"].astype(bool)

    normalized_reason = (
        out["delay_reason_raw"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
        .map(REASON_MAP)
        .fillna("OTHER")
    )
    out["delay_reason_clean"] = normalized_reason

    inv_date = out["actual_delivery_date"].notna() & (
        out["actual_delivery_date"] < out["ship_date"]
    )
    over_recv = out["received_qty"].notna() & (out["received_qty"] > out["shipped_qty"])
    orphan_po = (
        ~out["po_id"].astype(str).isin(valid_po_ids)
        if valid_po_ids is not None
        else pd.Series(False, index=out.index)
    )

    quarantined = out[inv_date | over_recv | orphan_po].copy()
    clean = (
        out[~(inv_date | over_recv | orphan_po)]
        .drop_duplicates(subset=["shipment_id"])
        .reset_index(drop=True)
    )
    clean["received_qty"] = clean["received_qty"].astype("Int64")
    return clean, quarantined.reset_index(drop=True)


def clean_inventory_movements(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    out = df.drop_duplicates().copy()
    out["movement_date"] = pd.to_datetime(out["movement_date"])
    out["qty_delta"] = pd.to_numeric(out["qty_delta"], errors="coerce").astype("int64")

    zero_mask = out["qty_delta"] == 0
    quarantined = out[zero_mask].copy()
    clean = out[~zero_mask].drop_duplicates(subset=["movement_id"]).reset_index(drop=True)
    return clean, quarantined.reset_index(drop=True)


def run_cleaning(
    raw_dir: Path = Path("data/raw"),
    interim_dir: Path = Path("data/interim"),
    processed_dir: Path = Path("data/processed"),
) -> dict[str, Path]:
    interim_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    suppliers = clean_suppliers(pd.read_csv(raw_dir / "suppliers.csv", keep_default_na=False))
    products = clean_products(pd.read_csv(raw_dir / "products.csv", keep_default_na=False))
    warehouses = clean_warehouses(pd.read_csv(raw_dir / "warehouses.csv", keep_default_na=False))
    pos, pos_q = clean_purchase_orders(
        pd.read_csv(raw_dir / "purchase_orders.csv", keep_default_na=False)
    )
    valid_po_ids = set(pos["po_id"].astype(str))
    shps, shps_q = clean_shipments(
        pd.read_csv(raw_dir / "shipments.csv", keep_default_na=False),
        valid_po_ids=valid_po_ids,
    )
    movs, movs_q = clean_inventory_movements(
        pd.read_csv(raw_dir / "inventory_movements.csv", keep_default_na=False)
    )

    pos_q.to_parquet(interim_dir / "purchase_orders_quarantine.parquet", index=False)
    shps_q.to_parquet(interim_dir / "shipments_quarantine.parquet", index=False)
    movs_q.to_parquet(interim_dir / "inventory_movements_quarantine.parquet", index=False)

    outputs = {
        "suppliers_clean": processed_dir / "suppliers_clean.parquet",
        "products_clean": processed_dir / "products_clean.parquet",
        "warehouses_clean": processed_dir / "warehouses_clean.parquet",
        "purchase_orders_clean": processed_dir / "purchase_orders_clean.parquet",
        "shipments_clean": processed_dir / "shipments_clean.parquet",
        "inventory_movements_clean": processed_dir / "inventory_movements_clean.parquet",
    }

    suppliers.to_parquet(outputs["suppliers_clean"], index=False)
    products.to_parquet(outputs["products_clean"], index=False)
    warehouses.to_parquet(outputs["warehouses_clean"], index=False)
    pos.to_parquet(outputs["purchase_orders_clean"], index=False)
    shps.to_parquet(outputs["shipments_clean"], index=False)
    movs.to_parquet(outputs["inventory_movements_clean"], index=False)

    print(
        f"Cleaned rows -> POs: {len(pos)} (quarantined {len(pos_q)}), "
        f"Shipments: {len(shps)} (quarantined {len(shps_q)}), "
        f"Movements: {len(movs)} (quarantined {len(movs_q)})"
    )
    return outputs


if __name__ == "__main__":
    run_cleaning()
