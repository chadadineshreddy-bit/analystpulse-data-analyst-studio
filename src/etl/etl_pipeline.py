"""Python ETL pipeline: cleans job market feeds, builds SQLite Star Schema & Power BI exports."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
import pandas as pd


def _build_dim_date(start: str = "2025-01-01", end: str = "2026-12-31") -> pd.DataFrame:
    dates = pd.date_range(start=start, end=end, freq="D")
    return pd.DataFrame({
        "date_key": dates.strftime("%Y-%m-%d"),
        "year": dates.year,
        "quarter": dates.quarter,
        "month": dates.month,
        "month_name": dates.strftime("%b"),
        "year_month": dates.strftime("%Y-%m"),
    })


def _clean_postings(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    initial = len(raw_df)
    df = raw_df.drop_duplicates(subset=["job_id"], keep="first").copy()
    deduped = initial - len(df)

    # Standardize work_mode casing/whitespace
    dirty_wm = df["work_mode"].astype(str).str.strip().ne(df["work_mode"].astype(str)) | ~df["work_mode"].isin(["Remote", "Hybrid", "Onsite"])
    df["work_mode"] = df["work_mode"].astype(str).str.strip().str.title()

    # Fix inverted salary_min_usd > salary_max_usd
    inverted_mask = df["salary_min_usd"] > df["salary_max_usd"]
    inverted_fixed = int(inverted_mask.sum())
    if inverted_fixed > 0:
        mins = df.loc[inverted_mask, "salary_min_usd"].copy()
        df.loc[inverted_mask, "salary_min_usd"] = df.loc[inverted_mask, "salary_max_usd"]
        df.loc[inverted_mask, "salary_max_usd"] = mins

    # Impute missing salary_mid_usd from midpoint or group median
    missing_sal = int(df["salary_mid_usd"].isna().sum())
    midpoint = ((df["salary_min_usd"] + df["salary_max_usd"]) / 2.0).round(0)
    df["salary_mid_usd"] = df["salary_mid_usd"].fillna(midpoint)
    group_med = df.groupby(["role_family", "seniority_level"])["salary_mid_usd"].transform("median")
    df["salary_mid_usd"] = df["salary_mid_usd"].fillna(group_med).round(0)

    return df, {
        "raw_rows": initial,
        "clean_rows": len(df),
        "duplicates_removed": deduped,
        "work_modes_standardized": int(dirty_wm.sum()),
        "inverted_salaries_fixed": inverted_fixed,
        "missing_salaries_imputed": missing_sal,
    }


def _export_powerbi_excel(tables: dict[str, pd.DataFrame], out_xlsx: Path) -> None:
    dict_rows = []
    for tname, df in tables.items():
        role = "Fact" if tname.startswith("fact_") else ("Bridge" if tname.startswith("bridge_") else "Dimension")
        for col in df.columns:
            dict_rows.append({
                "Table": tname,
                "Role": role,
                "Column": col,
                "Type": str(df[col].dtype),
                "Rows": len(df),
            })
    with pd.ExcelWriter(out_xlsx, engine="openpyxl") as writer:
        pd.DataFrame(dict_rows).to_excel(writer, sheet_name="Data_Dictionary", index=False)
        for tname, df in tables.items():
            df.to_excel(writer, sheet_name=tname[:31], index=False)


def run_etl(base_dir: Path) -> dict:
    raw_dir = base_dir / "data" / "raw"
    processed_dir = base_dir / "data" / "processed"
    warehouse_dir = base_dir / "data" / "warehouse"
    pbi_data_dir = base_dir / "powerbi" / "data"
    sql_dir = base_dir / "sql"

    for d in (processed_dir, warehouse_dir, pbi_data_dir):
        d.mkdir(parents=True, exist_ok=True)

    dim_locations = pd.read_csv(raw_dir / "raw_locations.csv").drop_duplicates(subset=["location_id"])
    dim_companies = pd.read_csv(raw_dir / "raw_companies.csv").drop_duplicates(subset=["company_id"])
    dim_skills = pd.read_csv(raw_dir / "raw_skills.csv").drop_duplicates(subset=["skill_id"])
    dim_date = _build_dim_date("2025-01-01", "2026-12-31")

    raw_jobs = pd.read_csv(raw_dir / "raw_job_postings.csv")
    fact_job_postings, jobs_audit = _clean_postings(raw_jobs)

    raw_bridge = pd.read_csv(raw_dir / "raw_job_skills.csv").drop_duplicates()
    valid_jobs = set(fact_job_postings["job_id"])
    valid_skills = set(dim_skills["skill_id"])
    bridge_job_skills = raw_bridge[
        raw_bridge["job_id"].isin(valid_jobs) & raw_bridge["skill_id"].isin(valid_skills)
    ].copy()

    tables = {
        "dim_date": dim_date,
        "dim_locations": dim_locations,
        "dim_companies": dim_companies,
        "dim_skills": dim_skills,
        "fact_job_postings": fact_job_postings,
        "bridge_job_skills": bridge_job_skills,
    }

    for name, df in tables.items():
        df.to_csv(processed_dir / f"{name}.csv", index=False)
        df.to_csv(pbi_data_dir / f"{name}.csv", index=False)

    _export_powerbi_excel(tables, pbi_data_dir / "data_analyst_market.xlsx")

    db_path = warehouse_dir / "data_jobs.db"
    if db_path.exists():
        db_path.unlink()

    ddl_sql = (sql_dir / "01_schema_ddl.sql").read_text(encoding="utf-8")
    views_sql = (sql_dir / "02_analytical_views.sql").read_text(encoding="utf-8")

    with sqlite3.connect(db_path) as conn:
        conn.executescript(ddl_sql)
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="append", index=False)
        conn.executescript(views_sql)
        fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()

    dq_report = {
        "status": "PASSED" if len(fk_violations) == 0 else "FAILED",
        "foreign_key_violations": len(fk_violations),
        "tables": {
            "dim_date": {"clean_rows": len(dim_date)},
            "dim_locations": {"clean_rows": len(dim_locations)},
            "dim_companies": {"clean_rows": len(dim_companies)},
            "dim_skills": {"clean_rows": len(dim_skills)},
            "fact_job_postings": jobs_audit,
            "bridge_job_skills": {"raw_rows": len(raw_bridge), "clean_rows": len(bridge_job_skills)},
        },
        "total_issues_remediated": (
            jobs_audit["duplicates_removed"]
            + jobs_audit["work_modes_standardized"]
            + jobs_audit["inverted_salaries_fixed"]
            + jobs_audit["missing_salaries_imputed"]
        ),
    }
    (processed_dir / "dq_report.json").write_text(json.dumps(dq_report, indent=2), encoding="utf-8")
    return dq_report
