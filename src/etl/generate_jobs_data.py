"""Deterministic generator for Data Analyst job market raw dataset."""

from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 108
START_DATE = pd.Timestamp("2025-01-01")
END_DATE = pd.Timestamp("2026-12-30")


def _make_locations() -> pd.DataFrame:
    rows = [
        ("LOC-01", "New York", "United States", "North America", 1.32),
        ("LOC-02", "San Francisco", "United States", "North America", 1.42),
        ("LOC-03", "Austin", "United States", "North America", 1.06),
        ("LOC-04", "Chicago", "United States", "North America", 1.08),
        ("LOC-05", "Seattle", "United States", "North America", 1.24),
        ("LOC-06", "Toronto", "Canada", "North America", 1.05),
        ("LOC-07", "London", "United Kingdom", "Europe", 1.22),
        ("LOC-08", "Berlin", "Germany", "Europe", 0.96),
        ("LOC-09", "Amsterdam", "Netherlands", "Europe", 1.08),
        ("LOC-10", "Dublin", "Ireland", "Europe", 1.12),
        ("LOC-11", "Bengaluru", "India", "Asia-Pacific", 0.42),
        ("LOC-12", "Hyderabad", "India", "Asia-Pacific", 0.39),
        ("LOC-13", "Mumbai", "India", "Asia-Pacific", 0.45),
        ("LOC-14", "Singapore", "Singapore", "Asia-Pacific", 1.18),
        ("LOC-15", "Sydney", "Australia", "Asia-Pacific", 1.14),
        ("LOC-16", "Remote Hub", "Global", "Global Remote", 1.00),
    ]
    return pd.DataFrame(rows, columns=["location_id", "city", "country", "region", "cost_index"])


def _make_companies(rng: np.random.Generator, n: int = 120) -> pd.DataFrame:
    prefixes = ["Apex", "Nova", "Vertex", "Pulse", "Quant", "Strata", "Lumen", "Core", "Velo", "Cloud", "Nimbus", "Bright"]
    suffixes = ["Analytics", "Systems", "Tech", "Financial", "Health", "Commerce", "Labs", "Insights", "Digital", "Networks"]
    industries = ["FinTech", "SaaS & Cloud", "E-Commerce", "Healthcare", "Banking", "Consulting", "Retail", "Telecom"]
    sizes = ["Startup (1-100)", "Mid-Market (101-1000)", "Enterprise (1000+)"]

    rows = []
    used = set()
    for i in range(n):
        while True:
            name = f"{rng.choice(prefixes)} {rng.choice(suffixes)}"
            if name not in used:
                used.add(name)
                break
        rows.append({
            "company_id": f"COMP-{101 + i}",
            "company_name": name,
            "industry": str(rng.choice(industries)),
            "company_size": str(rng.choice(sizes, p=[0.25, 0.38, 0.37])),
        })
    return pd.DataFrame(rows)


def _make_skills() -> pd.DataFrame:
    rows = [
        ("SK-01", "SQL", "Database"),
        ("SK-02", "Python", "Language"),
        ("SK-03", "Power BI", "BI & Viz"),
        ("SK-04", "Excel", "Core"),
        ("SK-05", "Tableau", "BI & Viz"),
        ("SK-06", "Statistics & A/B Testing", "Core"),
        ("SK-07", "Snowflake", "Database"),
        ("SK-08", "ETL / Airflow", "Cloud & ETL"),
        ("SK-09", "dbt", "Cloud & ETL"),
        ("SK-10", "Azure / AWS", "Cloud & ETL"),
        ("SK-11", "Looker", "BI & Viz"),
        ("SK-12", "R", "Language"),
    ]
    return pd.DataFrame(rows, columns=["skill_id", "skill_name", "skill_category"])


def generate_raw_jobs_dataset(raw_dir: Path, n_postings: int = 12000) -> dict[str, int]:
    """Generate raw job market CSVs with intentional data quality anomalies."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    locations_df = _make_locations()
    companies_df = _make_companies(rng)
    skills_df = _make_skills()

    role_families = ["Data Analyst", "BI Analyst", "Product Analyst", "Analytics Engineer"]
    role_probs = [0.46, 0.24, 0.17, 0.13]
    role_base_pay = {
        "Data Analyst": 78000,
        "BI Analyst": 82000,
        "Product Analyst": 92000,
        "Analytics Engineer": 102000,
    }
    title_variants = {
        "Data Analyst": ["Data Analyst", "Senior Data Analyst", "Marketing Data Analyst", "Operations Data Analyst"],
        "BI Analyst": ["Power BI Analyst", "Business Intelligence Analyst", "BI Developer", "Reporting Analyst"],
        "Product Analyst": ["Product Data Analyst", "Growth Data Analyst", "Customer Analytics Specialist"],
        "Analytics Engineer": ["Analytics Engineer", "BI & SQL Engineer", "Data & Analytics Engineer"],
    }

    seniorities = ["Entry", "Mid", "Senior", "Lead"]
    seniority_probs = [0.22, 0.41, 0.27, 0.10]
    seniority_mult = {"Entry": 0.74, "Mid": 1.00, "Senior": 1.29, "Lead": 1.54}

    work_modes = ["Remote", "Hybrid", "Onsite"]
    work_probs = [0.34, 0.42, 0.24]
    work_adj = {"Remote": 1.05, "Hybrid": 1.01, "Onsite": 0.97}

    loc_ids = locations_df["location_id"].to_numpy()
    loc_regions = locations_df["region"].to_numpy()
    loc_probs = np.array([0.11, 0.08, 0.07, 0.06, 0.06, 0.05, 0.09, 0.05, 0.04, 0.03, 0.11, 0.08, 0.05, 0.04, 0.04, 0.04])
    loc_probs = loc_probs / loc_probs.sum()

    region_pay_mult = {
        "North America": 1.12,
        "Europe": 0.92,
        "Asia-Pacific": 0.54,
        "Global Remote": 1.04,
    }

    comp_ids = companies_df["company_id"].to_numpy()
    skill_ids = skills_df["skill_id"].to_numpy()
    skill_names = skills_df["skill_name"].to_numpy()
    skill_uplift = {
        "SQL": 3500,
        "Python": 6800,
        "Power BI": 4900,
        "Excel": -1200,
        "Tableau": 3800,
        "Statistics & A/B Testing": 5400,
        "Snowflake": 6500,
        "ETL / Airflow": 7200,
        "dbt": 7600,
        "Azure / AWS": 6400,
        "Looker": 4200,
        "R": 2100,
    }

    total_days = (END_DATE - START_DATE).days
    jobs_rows = []
    bridge_rows = []

    for i in range(n_postings):
        jid = f"JOB-{100001 + i}"
        role = str(rng.choice(role_families, p=role_probs))
        sen = str(rng.choice(seniorities, p=seniority_probs))
        mode = str(rng.choice(work_modes, p=work_probs))
        loc_idx = int(rng.choice(len(loc_ids), p=loc_probs))
        loc_id = str(loc_ids[loc_idx])
        region = str(loc_regions[loc_idx])
        if region == "Global Remote":
            mode = "Remote"
        comp_id = str(rng.choice(comp_ids))

        day_offset = int(rng.integers(0, total_days + 1))
        pdate = (START_DATE + pd.Timedelta(days=day_offset)).strftime("%Y-%m-%d")

        # Skill probabilities tailored by role
        skill_probs_map = {
            "SQL": 0.86,
            "Python": 0.72 if role != "BI Analyst" else 0.56,
            "Power BI": 0.74 if role in ("Data Analyst", "BI Analyst") else 0.45,
            "Excel": 0.62 if sen in ("Entry", "Mid") else 0.40,
            "Tableau": 0.36,
            "Statistics & A/B Testing": 0.55 if role == "Product Analyst" else 0.32,
            "Snowflake": 0.34 if role == "Analytics Engineer" else 0.22,
            "ETL / Airflow": 0.45 if role == "Analytics Engineer" else 0.18,
            "dbt": 0.58 if role == "Analytics Engineer" else 0.16,
            "Azure / AWS": 0.30,
            "Looker": 0.18,
            "R": 0.14,
        }

        chosen_skills = []
        for sk_id, sk_name in zip(skill_ids, skill_names):
            if rng.random() < skill_probs_map[str(sk_name)]:
                chosen_skills.append((str(sk_id), str(sk_name)))
        if len(chosen_skills) < 2:
            chosen_skills = [("SK-01", "SQL"), ("SK-03", "Power BI")]

        for sk_id, _ in chosen_skills:
            bridge_rows.append({"job_id": jid, "skill_id": sk_id})

        uplift = sum(skill_uplift[sn] for _, sn in chosen_skills)
        base = role_base_pay[role] * seniority_mult[sen] * work_adj[mode] * region_pay_mult[region]
        noise = rng.normal(0, 4800)
        mid_sal = max(28000.0, round((base + uplift + noise) / 500.0) * 500.0)
        spread = rng.uniform(0.10, 0.18)
        min_sal = round((mid_sal * (1 - spread / 2)) / 500.0) * 500.0
        max_sal = round((mid_sal * (1 + spread / 2)) / 500.0) * 500.0

        base_title = str(rng.choice(title_variants[role]))
        if sen in ("Senior", "Lead") and "Senior" not in base_title:
            title = f"{sen} {base_title}"
        elif sen == "Entry":
            title = f"Junior {base_title}"
        else:
            title = base_title

        applicants = int(max(4, rng.poisson(48 if mode == "Remote" else 29)))

        jobs_rows.append({
            "job_id": jid,
            "job_title": title,
            "role_family": role,
            "seniority_level": sen,
            "work_mode": mode,
            "employment_type": str(rng.choice(["Full-Time", "Contract"], p=[0.91, 0.09])),
            "posted_date": pdate,
            "location_id": loc_id,
            "company_id": comp_id,
            "salary_min_usd": float(min_sal),
            "salary_max_usd": float(max_sal),
            "salary_mid_usd": float(mid_sal),
            "applicants_count": applicants,
        })

    jobs_df = pd.DataFrame(jobs_rows)
    bridge_df = pd.DataFrame(bridge_rows).drop_duplicates()

    # Inject realistic raw data quality issues for ETL cleaning audit
    # 1. 45 duplicate job rows
    dup_jobs = jobs_df.sample(n=45, random_state=SEED + 1)
    jobs_df = pd.concat([jobs_df, dup_jobs], ignore_index=True)

    # 2. Missing salary_mid_usd on 120 rows
    miss_idx = jobs_df.sample(n=120, random_state=SEED + 2).index
    jobs_df.loc[miss_idx, "salary_mid_usd"] = np.nan

    # 3. Casing / whitespace noise on work_mode
    wm_idx = jobs_df.sample(n=90, random_state=SEED + 3).index
    jobs_df.loc[wm_idx, "work_mode"] = jobs_df.loc[wm_idx, "work_mode"].apply(lambda x: f" {x.lower()} ")

    # 4. Inverted min/max salary on 18 rows
    inv_idx = jobs_df.sample(n=18, random_state=SEED + 4).index
    tmp_min = jobs_df.loc[inv_idx, "salary_min_usd"].copy()
    jobs_df.loc[inv_idx, "salary_min_usd"] = jobs_df.loc[inv_idx, "salary_max_usd"]
    jobs_df.loc[inv_idx, "salary_max_usd"] = tmp_min

    locations_df.to_csv(raw_dir / "raw_locations.csv", index=False)
    companies_df.to_csv(raw_dir / "raw_companies.csv", index=False)
    skills_df.to_csv(raw_dir / "raw_skills.csv", index=False)
    jobs_df.to_csv(raw_dir / "raw_job_postings.csv", index=False)
    bridge_df.to_csv(raw_dir / "raw_job_skills.csv", index=False)

    manifest = {
        "raw_locations": len(locations_df),
        "raw_companies": len(companies_df),
        "raw_skills": len(skills_df),
        "raw_job_postings": len(jobs_df),
        "raw_job_skills": len(bridge_df),
    }
    (raw_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
