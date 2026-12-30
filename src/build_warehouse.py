"""Build AnalystPulse SQLite Star Schema, OLS salary model, and Power BI assets."""

from __future__ import annotations

import json
from pathlib import Path
from src.etl.generate_jobs_data import generate_raw_jobs_dataset
from src.etl.etl_pipeline import run_etl
from src.analytics.salary_model import train_salary_model


def build_all(base_dir: Path | None = None) -> dict:
    root = base_dir or Path(__file__).resolve().parent.parent
    raw_manifest = generate_raw_jobs_dataset(root / "data" / "raw")
    dq_report = run_etl(root)
    model_info = train_salary_model(root)
    return {
        "raw_manifest": raw_manifest,
        "dq_report": dq_report,
        "salary_model": {
            "r2": model_info["r2"],
            "rmse_usd": model_info["rmse_usd"],
            "sample_size": model_info["sample_size"],
        },
    }


if __name__ == "__main__":
    print(json.dumps(build_all(), indent=2))
