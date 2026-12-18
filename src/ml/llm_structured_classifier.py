from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

import duckdb
import pandas as pd
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from sklearn.metrics import accuracy_score, f1_score

DB_PATH = Path("data/processed/supply_chain.duckdb")
OUT_DIR = Path("artifacts/ml")


class DelayRiskAssessment(BaseModel):
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    predicted_delayed: bool = Field(description="True if shipment is likely delayed past SLA grace")
    primary_driver: str
    recommended_action: str
    confidence: float = Field(ge=0.0, le=1.0)


def _heuristic_fallback(row: dict[str, object]) -> DelayRiskAssessment:
    reason = str(row.get("delay_reason_clean") or "NONE").strip().upper()
    mode = str(row.get("transport_mode") or "UNKNOWN").strip().upper()
    otif_raw = row.get("rolling_10_otif_pct")
    rolling_otif = (
        float(otif_raw)
        if isinstance(otif_raw, (int, float, str)) and str(otif_raw).strip()
        else 100.0
    )
    damage = bool(row.get("damage_flag"))
    has_reason = reason not in {"", "NONE", "NULL", "N/A"}

    severity = 0
    if has_reason:
        severity += 2
    if reason in {"PORT_CONGESTION", "CUSTOMS_HOLD"}:
        severity += 1
    if damage:
        severity += 2
    if rolling_otif < 65.0:
        severity += 3
    elif rolling_otif < 75.0:
        severity += 2
    elif rolling_otif < 85.0:
        severity += 1

    delayed = has_reason or rolling_otif < 75.0 or damage

    if severity >= 5 or (has_reason and rolling_otif < 65.0):
        level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "CRITICAL"
        confidence = 0.88
        action = (
            f"Immediate ops escalation for {mode} shipment ({reason or 'SLA breach'}); "
            "evaluate expedite/reroute and human approval if >$2,500"
        )
    elif delayed or severity >= 3:
        level = "HIGH"
        confidence = round(min(0.84, 0.68 + 0.03 * severity), 2)
        if "CUSTOMS" in reason:
            action = "Verify customs clearance docs & broker ETA; escalate if >3d past grace"
        elif "PORT" in reason or "CONGESTION" in reason:
            action = "Check berth/feeder schedule & alternate routing; monitor delay past grace"
        elif damage:
            action = "Flag cargo inspection & log damage claim while tracking delivery ETA"
        else:
            action = f"Escalate with carrier ({mode}) & monitor ETA closely"
    elif severity >= 1 or rolling_otif < 85.0:
        level = "MEDIUM"
        confidence = 0.72
        action = f"Watch rolling OTIF ({rolling_otif:.1f}%) & monitor {mode} transit milestones"
    else:
        level = "LOW"
        confidence = 0.82
        action = "Standard monitoring; within SLA expectations"

    if has_reason:
        primary_driver = reason
    elif damage:
        primary_driver = "DAMAGE_FLAG"
    elif rolling_otif < 85.0:
        primary_driver = "ROLLING_OTIF_TREND"
    else:
        primary_driver = "NORMAL_OPERATIONS"

    return DelayRiskAssessment(
        risk_level=level,
        predicted_delayed=delayed,
        primary_driver=primary_driver,
        recommended_action=action,
        confidence=confidence,
    )


def classify_shipment_row(
    row: dict[str, object],
    client: genai.Client | None,
    model_name: str = "gemini-2.5-flash",
) -> DelayRiskAssessment:
    if client is None or not os.getenv("GEMINI_API_KEY"):
        return _heuristic_fallback(row)

    prompt = f"Assess shipment delay risk from these fields:\n{json.dumps(row, default=str)}"
    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_json_schema=DelayRiskAssessment.model_json_schema(),
        ),
    )
    return DelayRiskAssessment.model_validate_json(response.text or "{}")


def compare_models(
    sample_size: int = 25,
    db_path: Path = DB_PATH,
    out_dir: Path = OUT_DIR,
) -> dict[str, object]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sk_pred_path = out_dir / "sk_predictions.parquet"
    if not sk_pred_path.exists():
        raise FileNotFoundError(
            "Run src.ml.train_delay_risk first to generate sk_predictions.parquet"
        )

    sk_df = pd.read_parquet(sk_pred_path).head(sample_size)
    with duckdb.connect(str(db_path), read_only=True) as con:
        detail_df = con.execute(
            """
            SELECT shipment_id, carrier, transport_mode, sla_grace_days, shipped_qty, damage_flag, rolling_10_otif_pct
            FROM main_marts.fact_shipments
            """
        ).df()

    merged = sk_df.merge(detail_df, on="shipment_id", how="left")
    client = genai.Client() if os.getenv("GEMINI_API_KEY") else None

    llm_preds: list[int] = []
    llm_records: list[dict[str, object]] = []
    for _, r in merged.iterrows():
        payload = r.to_dict()
        assessment = classify_shipment_row(payload, client=client)
        pred_int = int(assessment.predicted_delayed)
        llm_preds.append(pred_int)
        llm_records.append(
            {
                "shipment_id": r["shipment_id"],
                "y_true": int(r["y_true"]),
                "sk_pred": int(r["sk_pred"]),
                "llm_pred": pred_int,
                "risk_level": assessment.risk_level,
                "primary_driver": assessment.primary_driver,
                "confidence": assessment.confidence,
            }
        )

    y_true = merged["y_true"].astype(int)
    sk_pred = merged["sk_pred"].astype(int)
    llm_series = pd.Series(llm_preds, dtype=int)

    summary: dict[str, object] = {
        "sample_evaluated": len(merged),
        "used_live_gemini_api": bool(client is not None and os.getenv("GEMINI_API_KEY")),
        "sk_accuracy": round(float(accuracy_score(y_true, sk_pred)), 4),
        "sk_f1": round(float(f1_score(y_true, sk_pred, zero_division=0)), 4),
        "llm_accuracy": round(float(accuracy_score(y_true, llm_series)), 4),
        "llm_f1": round(float(f1_score(y_true, llm_series, zero_division=0)), 4),
        "sk_vs_llm_agreement": round(
            float((sk_pred.reset_index(drop=True) == llm_series).mean()), 4
        ),
        "records": llm_records,
    }
    (out_dir / "model_comparison.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return {k: v for k, v in summary.items() if k != "records"}


if __name__ == "__main__":
    print(json.dumps(compare_models(), indent=2))
