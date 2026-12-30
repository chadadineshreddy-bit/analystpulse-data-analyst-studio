"""Python OLS regression salary & skill-uplift estimator trained on SQLite warehouse data."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

ROLES = ["Data Analyst", "BI Analyst", "Product Analyst", "Analytics Engineer"]
SENIORITIES = ["Entry", "Mid", "Senior", "Lead"]
WORK_MODES = ["Remote", "Hybrid", "Onsite"]
REGIONS = ["North America", "Europe", "Asia-Pacific", "Global Remote"]


def train_salary_model(base_dir: Path) -> dict:
    db_path = base_dir / "data" / "warehouse" / "data_jobs.db"
    out_path = base_dir / "data" / "processed" / "salary_model.json"

    with sqlite3.connect(db_path) as conn:
        jobs = pd.read_sql_query(
            """
            SELECT f.job_id, f.role_family, f.seniority_level, f.work_mode, l.region, f.salary_mid_usd
            FROM fact_job_postings f
            JOIN dim_locations l ON f.location_id = l.location_id
            """,
            conn,
        )
        skills = pd.read_sql_query("SELECT skill_id, skill_name FROM dim_skills ORDER BY skill_id;", conn)
        bridge = pd.read_sql_query("SELECT job_id, skill_id FROM bridge_job_skills;", conn)

    skill_names = skills["skill_name"].tolist()
    bridge_named = bridge.merge(skills, on="skill_id")
    skill_matrix = (
        bridge_named.assign(val=1)
        .pivot_table(index="job_id", columns="skill_name", values="val", fill_value=0)
        .reindex(columns=skill_names, fill_value=0)
    )
    df = jobs.merge(skill_matrix, on="job_id", how="left").fillna(0)

    # Build design matrix with explicit reference baselines:
    # Reference: Data Analyst, Mid, Hybrid, North America
    feature_cols: list[str] = []
    X_parts: list[np.ndarray] = [np.ones((len(df), 1))]
    feature_cols.append("intercept")

    for r in ROLES[1:]:
        X_parts.append((df["role_family"] == r).astype(float).to_numpy()[:, None])
        feature_cols.append(f"role:{r}")
    for s in SENIORITIES:
        if s == "Mid":
            continue
        X_parts.append((df["seniority_level"] == s).astype(float).to_numpy()[:, None])
        feature_cols.append(f"seniority:{s}")
    for wm in WORK_MODES:
        if wm == "Hybrid":
            continue
        X_parts.append((df["work_mode"] == wm).astype(float).to_numpy()[:, None])
        feature_cols.append(f"work_mode:{wm}")
    for reg in REGIONS[1:]:
        X_parts.append((df["region"] == reg).astype(float).to_numpy()[:, None])
        feature_cols.append(f"region:{reg}")
    for sk in skill_names:
        X_parts.append(df[sk].astype(float).to_numpy()[:, None])
        feature_cols.append(f"skill:{sk}")

    X = np.hstack(X_parts)
    y = df["salary_mid_usd"].to_numpy(dtype=float)

    # OLS solution via numpy lstsq
    beta, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
    y_pred = X @ beta
    ss_res = float(np.sum((y - y_pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = round(1.0 - ss_res / ss_tot, 4)
    rmse = round(float(np.sqrt(np.mean((y - y_pred) ** 2))), 0)

    weights = {col: round(float(val), 2) for col, val in zip(feature_cols, beta)}
    model_artifact = {
        "r2": r2,
        "rmse_usd": rmse,
        "sample_size": int(len(df)),
        "skills": skill_names,
        "weights": weights,
    }
    out_path.write_text(json.dumps(model_artifact, indent=2), encoding="utf-8")
    return model_artifact


def predict_salary(
    model_artifact: dict,
    role_family: str,
    seniority_level: str,
    work_mode: str,
    region: str,
    selected_skills: list[str],
) -> dict:
    weights = model_artifact["weights"]
    est = weights["intercept"]
    est += weights.get(f"role:{role_family}", 0.0)
    est += weights.get(f"seniority:{seniority_level}", 0.0)
    est += weights.get(f"work_mode:{work_mode}", 0.0)
    est += weights.get(f"region:{region}", 0.0)

    selected_set = set(selected_skills)
    skill_contributions = []
    missing_uplifts = []
    for sk in model_artifact["skills"]:
        w = weights.get(f"skill:{sk}", 0.0)
        if sk in selected_set:
            est += w
            skill_contributions.append({"skill": sk, "impact_usd": round(w)})
        else:
            missing_uplifts.append({"skill": sk, "potential_uplift_usd": round(w)})

    est = max(28000.0, round(est / 500.0) * 500.0)
    rmse = model_artifact["rmse_usd"]
    missing_uplifts.sort(key=lambda x: x["potential_uplift_usd"], reverse=True)

    return {
        "estimated_salary_usd": est,
        "band_low_usd": max(24000.0, round((est - rmse * 0.65) / 500.0) * 500.0),
        "band_high_usd": round((est + rmse * 0.65) / 500.0) * 500.0,
        "model_r2": model_artifact["r2"],
        "skill_contributions": sorted(skill_contributions, key=lambda x: x["impact_usd"], reverse=True),
        "recommended_skills": [m for m in missing_uplifts if m["potential_uplift_usd"] > 0][:5],
    }
