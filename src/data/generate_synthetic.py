from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42


def generate_suppliers(rng: np.random.Generator, n: int = 40) -> pd.DataFrame:
    regions = ["NA", "EU", "APAC"]
    tiers = ["TIER_1", "TIER_2"]
    sla_tiers = ["SLA_TIER1", "SLA_TIER2"]

    rows = []
    for i in range(1, n + 1):
        sid = f"SUP-{i:04d}"
        region = str(rng.choice(regions, p=[0.4, 0.3, 0.3]))
        tier = str(rng.choice(tiers, p=[0.45, 0.55]))
        sla_tier = "SLA_TIER1" if tier == "TIER_1" else str(rng.choice(sla_tiers, p=[0.2, 0.8]))
        lead_days = int(rng.integers(3, 28))
        target_pct = round(float(rng.uniform(82.0, 99.0)), 1)
        name = f"Supplier {i:02d} Logistics"

        # Inject controlled edge cases: whitespace, casing drift, missing target_pct
        if i % 7 == 0:
            name = f"  {name}  "
        if i % 5 == 0:
            region = region.lower()
            sla_tier = sla_tier.lower()
        if i in (4, 19, 33):
            target_pct = np.nan

        rows.append(
            {
                "supplier_id": sid,
                "supplier_name": name,
                "region": region,
                "tier": tier,
                "sla_tier": sla_tier,
                "contracted_lead_days": lead_days,
                "on_time_target_pct": target_pct,
                "active_flag": bool(i % 13 != 0),
            }
        )
    return pd.DataFrame(rows)


def generate_products(rng: np.random.Generator, n: int = 120) -> pd.DataFrame:
    categories = ["ELECTRONICS", "INDUSTRIAL", "PACKAGING", "COMPONENTS"]
    criticalities = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]

    rows = []
    for i in range(1, n + 1):
        pid = f"PRD-{i:04d}"
        unit_cost = round(float(rng.uniform(5.0, 450.0)), 2)
        if i in (17, 84):
            unit_cost = 0.0 if i == 17 else -12.50

        rows.append(
            {
                "product_id": pid,
                "sku": f"SKU-{10000 + i}",
                "category": str(rng.choice(categories)),
                "unit_cost_usd": unit_cost,
                "weight_kg": round(float(rng.uniform(0.2, 85.0)), 2),
                "shelf_life_days": int(rng.choice([30, 90, 180, 365, 999])),
                "criticality": str(rng.choice(criticalities, p=[0.2, 0.35, 0.3, 0.15])),
            }
        )
    return pd.DataFrame(rows)


def generate_warehouses() -> pd.DataFrame:
    records = [
        ("WH-01", "Dallas Hub", "Dallas", "US", "America/Chicago", 50000),
        ("WH-02", "Newark Hub", "Newark", "US", "America/New_York", 45000),
        ("WH-03", "Rotterdam Hub", "Rotterdam", "NL", "Europe/Amsterdam", 60000),
        ("WH-04", "Hamburg Hub", "Hamburg", "DE", "Europe/Berlin", 40000),
        ("WH-05", "Singapore Hub", "Singapore", "SG", "Asia/Singapore", 65000),
        ("WH-06", "Tokyo Hub", "Tokyo", "JP", "Asia/Tokyo", 38000),
        ("WH-07", "Los Angeles Hub", "Los Angeles", "US", "America/Los_Angeles", 55000),
        ("WH-08", "Chennai Hub", "Chennai", "IN", "Asia/Kolkata", 42000),
    ]
    return pd.DataFrame(
        records,
        columns=[
            "warehouse_id",
            "warehouse_name",
            "city",
            "country",
            "timezone",
            "max_capacity_units",
        ],
    )


def generate_purchase_orders(
    rng: np.random.Generator,
    suppliers: pd.DataFrame,
    products: pd.DataFrame,
    warehouses: pd.DataFrame,
    n: int = 2500,
) -> pd.DataFrame:
    sup_ids = suppliers["supplier_id"].tolist()
    prod_ids = products["product_id"].tolist()
    wh_ids = warehouses["warehouse_id"].tolist()
    statuses = ["OPEN", "PARTIAL", "RECEIVED", "CANCELLED"]
    base_date = pd.Timestamp("2025-01-01")

    rows = []
    for i in range(1, n + 1):
        po_id = f"PO-{i:06d}"
        order_offset = int(rng.integers(0, 300))
        lead_offset = int(rng.integers(3, 35))
        order_dt = base_date + pd.Timedelta(days=order_offset)
        promised_dt = order_dt + pd.Timedelta(days=lead_offset)
        ordered_qty = int(rng.integers(10, 500))

        # Inject ~1% inverted dates and ~0.5% non-positive quantities
        if i % 100 == 0:
            promised_dt = order_dt - pd.Timedelta(days=2)
        if i % 200 == 0:
            ordered_qty = 0

        rows.append(
            {
                "po_id": po_id,
                "supplier_id": str(rng.choice(sup_ids)),
                "product_id": str(rng.choice(prod_ids)),
                "warehouse_id": str(rng.choice(wh_ids)),
                "order_date": order_dt.strftime("%Y-%m-%d"),
                "promised_delivery_date": promised_dt.strftime("%Y-%m-%d"),
                "ordered_qty": ordered_qty,
                "unit_price_usd": round(float(rng.uniform(4.0, 420.0)), 2),
                "po_status": str(rng.choice(statuses, p=[0.15, 0.2, 0.6, 0.05])),
            }
        )

    df = pd.DataFrame(rows)
    # Append 15 exact duplicate PO rows for deduplication testing
    dups = df.sample(n=15, random_state=SEED)
    return pd.concat([df, dups], ignore_index=True).iloc[:n].reset_index(drop=True)


def generate_shipments(
    rng: np.random.Generator,
    pos: pd.DataFrame,
    n: int = 4000,
) -> pd.DataFrame:
    modes = ["AIR", "SEA", "ROAD", "RAIL"]
    carriers = ["Maersk", "DHL Global", "FedEx Freight", "DB Schenker", "NYK Line"]
    raw_reasons = [
        "NONE",
        "port congestion",
        "PORT_CONGESTION",
        "weather",
        "CUSTOMS_HOLD",
        "carrier delay",
        "",
    ]
    po_ids = pos["po_id"].tolist()
    sup_ids = pos["supplier_id"].tolist()
    wh_ids = pos["warehouse_id"].tolist()
    base_date = pd.Timestamp("2025-01-05")

    rows = []
    for i in range(1, n + 1):
        idx = int(rng.integers(0, len(pos)))
        ship_dt = base_date + pd.Timedelta(days=int(rng.integers(0, 310)))
        in_transit = bool(i % 12 == 0)
        transit_days = int(rng.integers(1, 25))
        actual_dt = (
            "" if in_transit else (ship_dt + pd.Timedelta(days=transit_days)).strftime("%Y-%m-%d")
        )

        shipped_qty = int(rng.integers(10, 400))
        received_qty = (
            "" if in_transit else int(max(0, shipped_qty - int(rng.choice([0, 0, 0, 5, 15]))))
        )
        damage_flag = bool(rng.random() < 0.06)
        reason = str(rng.choice(raw_reasons, p=[0.45, 0.12, 0.08, 0.1, 0.08, 0.09, 0.08]))

        # Inject inverted delivery date and over-receipt anomalies for cleaning/testing
        if not in_transit and i % 125 == 0:
            actual_dt = (ship_dt - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        if not in_transit and i % 160 == 0:
            received_qty = shipped_qty + 25

        rows.append(
            {
                "shipment_id": f"SHP-{i:06d}",
                "po_id": po_ids[idx],
                "supplier_id": sup_ids[idx],
                "warehouse_id": wh_ids[idx],
                "carrier": str(rng.choice(carriers)),
                "transport_mode": str(rng.choice(modes)),
                "ship_date": ship_dt.strftime("%Y-%m-%d"),
                "actual_delivery_date": actual_dt,
                "shipped_qty": shipped_qty,
                "received_qty": received_qty,
                "damage_flag": damage_flag,
                "delay_reason_raw": reason,
            }
        )
    return pd.DataFrame(rows)


def generate_inventory_movements(
    rng: np.random.Generator,
    warehouses: pd.DataFrame,
    products: pd.DataFrame,
    shipments: pd.DataFrame,
    n: int = 5000,
) -> pd.DataFrame:
    wh_ids = warehouses["warehouse_id"].tolist()
    prod_ids = products["product_id"].tolist()
    shp_ids = shipments["shipment_id"].tolist()
    mv_types = ["RECEIPT", "ISSUE", "ADJUSTMENT"]
    base_date = pd.Timestamp("2025-01-06")

    rows = []
    for i in range(1, n + 1):
        mv_type = str(rng.choice(mv_types, p=[0.45, 0.45, 0.10]))
        delta = int(rng.integers(5, 350))
        if mv_type == "ISSUE":
            delta = -delta
        elif mv_type == "ADJUSTMENT":
            delta = int(rng.integers(-30, 30))

        # Inject zero-delta rows and unlinked non-receipt movement IDs
        if i % 250 == 0:
            delta = 0
        shipment_id = str(rng.choice(shp_ids)) if mv_type == "RECEIPT" else ""

        rows.append(
            {
                "movement_id": f"MOV-{i:06d}",
                "warehouse_id": str(rng.choice(wh_ids)),
                "product_id": str(rng.choice(prod_ids)),
                "shipment_id": shipment_id,
                "movement_date": (
                    base_date + pd.Timedelta(days=int(rng.integers(0, 320)))
                ).strftime("%Y-%m-%d"),
                "movement_type": mv_type,
                "qty_delta": delta,
            }
        )
    return pd.DataFrame(rows)


def generate_all(raw_dir: Path = Path("data/raw")) -> dict[str, Path]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    suppliers = generate_suppliers(rng)
    products = generate_products(rng)
    warehouses = generate_warehouses()
    purchase_orders = generate_purchase_orders(rng, suppliers, products, warehouses)
    shipments = generate_shipments(rng, purchase_orders)
    inventory_movements = generate_inventory_movements(rng, warehouses, products, shipments)

    outputs = {
        "suppliers": raw_dir / "suppliers.csv",
        "products": raw_dir / "products.csv",
        "warehouses": raw_dir / "warehouses.csv",
        "purchase_orders": raw_dir / "purchase_orders.csv",
        "shipments": raw_dir / "shipments.csv",
        "inventory_movements": raw_dir / "inventory_movements.csv",
    }

    suppliers.to_csv(outputs["suppliers"], index=False)
    products.to_csv(outputs["products"], index=False)
    warehouses.to_csv(outputs["warehouses"], index=False)
    purchase_orders.to_csv(outputs["purchase_orders"], index=False)
    shipments.to_csv(outputs["shipments"], index=False)
    inventory_movements.to_csv(outputs["inventory_movements"], index=False)
    return outputs


if __name__ == "__main__":
    written = generate_all()
    for name, path in written.items():
        print(f"Wrote {name}: {path}")
