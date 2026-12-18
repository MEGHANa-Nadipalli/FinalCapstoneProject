from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

DB_PATH = Path("data/processed/supply_chain.duckdb")
OUT_DIR = Path("artifacts/ml")


def load_training_frame(db_path: Path = DB_PATH) -> pd.DataFrame:
    query = """
    SELECT
        fs.shipment_id,
        fs.po_id,
        fs.supplier_key,
        ds.region,
        ds.tier,
        ds.sla_tier,
        ds.contracted_lead_days,
        dw.warehouse_name,
        fs.carrier,
        fs.transport_mode,
        fs.sla_grace_days,
        fs.shipped_qty,
        fs.damage_flag,
        fs.delay_reason_clean,
        fs.rolling_10_otif_pct,
        CAST(NOT fs.is_on_time AS INT) AS is_delayed_risk
    FROM main_marts.fact_shipments fs
    LEFT JOIN main_marts.dim_supplier ds ON fs.supplier_key = ds.supplier_key
    LEFT JOIN main_marts.dim_warehouse dw ON fs.warehouse_key = dw.warehouse_key
    WHERE fs.actual_delivery_date IS NOT NULL
    """
    with duckdb.connect(str(db_path), read_only=True) as con:
        return con.execute(query).df()


def train_and_evaluate(
    db_path: Path = DB_PATH,
    out_dir: Path = OUT_DIR,
) -> dict[str, float]:
    out_dir.mkdir(parents=True, exist_ok=True)
    df = load_training_frame(db_path)

    cat_cols = [
        "region",
        "tier",
        "sla_tier",
        "warehouse_name",
        "carrier",
        "transport_mode",
        "delay_reason_clean",
    ]
    num_cols = ["contracted_lead_days", "sla_grace_days", "shipped_qty", "rolling_10_otif_pct"]
    bool_cols = ["damage_flag"]

    for col in bool_cols:
        df[col] = df[col].astype(int)

    feature_cols = cat_cols + num_cols + bool_cols
    x_data = df[feature_cols]
    y_data = df["is_delayed_risk"].astype(int)

    x_train, x_test, y_train, y_test = train_test_split(
        x_data,
        y_data,
        test_size=0.25,
        random_state=42,
        stratify=y_data if y_data.nunique() > 1 else None,
    )

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "cat",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                cat_cols,
            ),
            (
                "num",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                num_cols + bool_cols,
            ),
        ]
    )

    clf = Pipeline(
        steps=[
            ("prep", preprocessor),
            ("model", LogisticRegression(max_iter=1000, random_state=42)),
        ]
    )
    clf.fit(x_train, y_train)

    y_pred = clf.predict(x_test)
    y_prob = (
        clf.predict_proba(x_test)[:, 1] if len(np.unique(y_test)) > 1 else np.zeros(len(y_test))
    )

    metrics = {
        "train_rows": len(x_train),
        "test_rows": len(x_test),
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4)
        if len(np.unique(y_test)) > 1
        else 0.5,
    }

    preds_df = df.loc[
        x_test.index, ["shipment_id", "supplier_key", "transport_mode", "delay_reason_clean"]
    ].copy()
    preds_df["y_true"] = y_test.values
    preds_df["sk_pred"] = y_pred
    preds_df["sk_prob_delayed"] = np.round(y_prob, 4)

    (out_dir / "sk_eval.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    preds_df.to_parquet(out_dir / "sk_predictions.parquet", index=False)
    return metrics


if __name__ == "__main__":
    print(json.dumps(train_and_evaluate(), indent=2))
