from __future__ import annotations

import logging
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from src.data.clean_data import run_cleaning
from src.data.generate_synthetic import generate_all
from src.data.profile_eda import main as run_eda
from src.data.validate_schema import main as run_validation

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("supply_chain_pipeline")

RETRYABLE_ERRORS = (
    OSError,
    RuntimeError,
    ValueError,
    subprocess.CalledProcessError,
)


def run_with_retry(
    step_name: str,
    fn: Callable[[], object],
    attempts: int = 3,
    delay_sec: float = 1.0,
) -> None:
    last_err: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            logger.info("Starting step '%s' (attempt %d/%d)", step_name, attempt, attempts)
            fn()
            logger.info("Completed step '%s'", step_name)
            return
        except RETRYABLE_ERRORS as exc:
            last_err = exc
            logger.warning("Step '%s' failed on attempt %d: %s", step_name, attempt, exc)
            if attempt < attempts:
                time.sleep(delay_sec * attempt)
    raise RuntimeError(f"Step '{step_name}' failed after {attempts} attempts") from last_err


def run_dbt_build(project_dir: Path, profiles_dir: Path) -> None:
    cmd = [
        sys.executable,
        "-m",
        "dbt.cli.main",
        "build",
        "--project-dir",
        str(project_dir),
        "--profiles-dir",
        str(profiles_dir),
    ]
    subprocess.run(cmd, check=True)


def main(force_regenerate: bool = False) -> None:
    raw_dir = Path("data/raw")
    interim_dir = Path("data/interim")
    processed_dir = Path("data/processed")
    dbt_project_dir = Path("dbt_supply_chain")
    dbt_profiles_dir = Path("dbt_supply_chain")

    raw_exists = all((raw_dir / f).exists() for f in ["suppliers.csv", "shipments.csv"])
    if force_regenerate or not raw_exists:
        run_with_retry("generate_synthetic", lambda: generate_all(raw_dir))
    else:
        logger.info("Idempotency check: raw datasets already exist; skipping generation.")

    run_with_retry("profile_eda", lambda: run_eda(raw_dir, interim_dir))
    run_with_retry("clean_data", lambda: run_cleaning(raw_dir, interim_dir, processed_dir))
    run_with_retry("validate_schema", lambda: run_validation(processed_dir))
    run_with_retry("dbt_build", lambda: run_dbt_build(dbt_project_dir, dbt_profiles_dir))


if __name__ == "__main__":
    main()
