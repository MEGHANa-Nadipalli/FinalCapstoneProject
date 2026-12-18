from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile

router = APIRouter(prefix="/pipeline", tags=["pipeline"])

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
SLA_DIR = PROJECT_ROOT / "data" / "sla_docs"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
FABRIC_EXPORT_DIR = PROJECT_ROOT / "fabric" / "export"
DBT_DIR = PROJECT_ROOT / "dbt_supply_chain"

ALLOWED_CSV_NAMES = {
    "inventory_movements.csv",
    "products.csv",
    "purchase_orders.csv",
    "shipments.csv",
    "suppliers.csv",
    "warehouses.csv",
}


def _iter_data_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in {".csv", ".parquet"}]


@router.post("/upload")
async def upload_raw_files(
    csv_files: Annotated[list[UploadFile] | None, File()] = None,
    sla_files: Annotated[list[UploadFile] | None, File()] = None,
) -> dict[str, object]:
    """Save uploaded raw CSVs and SLA markdown docs into project folders."""
    csv_list = csv_files or []
    sla_list = sla_files or []

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    SLA_DIR.mkdir(parents=True, exist_ok=True)

    saved_csv: list[str] = []
    saved_sla: list[str] = []
    rejected: list[str] = []

    for f in csv_list:
        name = Path(f.filename or "").name
        if not name.lower().endswith(".csv"):
            rejected.append(f"{name} (not a .csv file)")
            continue
        dest = RAW_DIR / name
        content = await f.read()
        dest.write_bytes(content)
        saved_csv.append(name)

    for f in sla_list:
        name = Path(f.filename or "").name
        if not name.lower().endswith((".md", ".txt")):
            rejected.append(f"{name} (must be .md or .txt)")
            continue
        dest = SLA_DIR / name
        content = await f.read()
        dest.write_bytes(content)
        saved_sla.append(name)

    if not saved_csv and not saved_sla:
        raise HTTPException(
            status_code=400,
            detail={"message": "No valid files uploaded.", "rejected": rejected},
        )

    return {
        "status": "uploaded",
        "saved_csv": saved_csv,
        "saved_sla": saved_sla,
        "rejected": rejected,
        "expected_csv_names": sorted(ALLOWED_CSV_NAMES),
    }


@router.post("/run")
def run_full_pipeline() -> dict[str, object]:
    """Run cleaning, dbt build, and export processed tables for Microsoft Fabric."""
    steps: list[dict[str, object]] = []
    python_exe = sys.executable

    pipeline_script = PROJECT_ROOT / "flows" / "run_pipeline.py"
    clean_script = PROJECT_ROOT / "src" / "data" / "clean_data.py"

    if pipeline_script.exists():
        cmd = [python_exe, "-m", "flows.run_pipeline"]
        step_name = "flows.run_pipeline"
    elif clean_script.exists():
        cmd = [python_exe, "-m", "src.data.clean_data"]
        step_name = "src.data.clean_data"
    else:
        raise HTTPException(status_code=500, detail="No pipeline script found.")

    res = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    steps.append(
        {
            "step": step_name,
            "returncode": res.returncode,
            "stdout_tail": res.stdout[-1500:],
            "stderr_tail": res.stderr[-1000:],
        }
    )

    if DBT_DIR.exists():
        dbt_cmd = [
            "dbt",
            "build",
            "--project-dir",
            str(DBT_DIR),
            "--profiles-dir",
            str(DBT_DIR),
        ]
        try:
            dbt_res = subprocess.run(
                dbt_cmd,
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            steps.append(
                {
                    "step": "dbt build",
                    "returncode": dbt_res.returncode,
                    "stdout_tail": dbt_res.stdout[-1500:],
                    "stderr_tail": dbt_res.stderr[-1000:],
                }
            )
        except FileNotFoundError:
            steps.append(
                {
                    "step": "dbt build",
                    "returncode": -1,
                    "stdout_tail": "",
                    "stderr_tail": "dbt executable not found on PATH.",
                }
            )

    FABRIC_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    exported_files: list[str] = []
    for data_path in _iter_data_files(PROCESSED_DIR):
        target_name = (
            f"{data_path.parent.name}_{data_path.name}"
            if data_path.parent != PROCESSED_DIR
            else data_path.name
        )
        shutil.copy2(data_path, FABRIC_EXPORT_DIR / target_name)
        exported_files.append(target_name)

    overall_ok = all(s["returncode"] == 0 for s in steps if s["step"] != "dbt build")
    return {
        "status": "completed" if overall_ok else "completed_with_errors",
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "steps": steps,
        "fabric_export_dir": str(FABRIC_EXPORT_DIR),
        "exported_for_fabric": sorted(exported_files),
    }


@router.get("/status")
def get_pipeline_status() -> dict[str, object]:
    """Return current raw, processed, and Fabric-exported file counts."""
    raw_files = sorted(p.name for p in RAW_DIR.glob("*.csv")) if RAW_DIR.exists() else []
    sla_files = sorted(p.name for p in SLA_DIR.glob("*")) if SLA_DIR.exists() else []
    processed_files = sorted(
        str(p.relative_to(PROCESSED_DIR)) for p in _iter_data_files(PROCESSED_DIR)
    )
    fabric_files = sorted(p.name for p in _iter_data_files(FABRIC_EXPORT_DIR))
    return {
        "raw_csv_files": raw_files,
        "sla_docs": sla_files,
        "processed_csv_files": processed_files,
        "fabric_export_files": fabric_files,
    }
