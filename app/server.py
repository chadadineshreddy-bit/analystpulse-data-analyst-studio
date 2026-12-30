"""Starlette backend API for AnalystPulse: Data Analyst Market Intelligence & CSV Studio."""

from __future__ import annotations

import io
import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

import pandas as pd
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from src.analytics.csv_profiler import profile_and_clean_csv, query_dataframe_sql
from src.analytics.salary_model import predict_salary

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "warehouse" / "data_jobs.db"
DQ_REPORT_PATH = BASE_DIR / "data" / "processed" / "dq_report.json"
SALARY_MODEL_PATH = BASE_DIR / "data" / "processed" / "salary_model.json"
SQL_QUERIES_PATH = BASE_DIR / "sql" / "03_business_queries.sql"
STATIC_DIR = Path(__file__).resolve().parent / "static"
PBI_DIR = BASE_DIR / "powerbi"

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|VACUUM|REINDEX|PRAGMA)\b",
    re.IGNORECASE,
)

# In-memory store for the latest uploaded/sample DataFrame in the Self-Service CSV Studio
_CSV_SESSION: dict[str, pd.DataFrame] = {}


def _get_ro_connection() -> sqlite3.Connection:
    uri = f"file:{DB_PATH.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


def _parse_sql_presets() -> list[dict[str, str]]:
    if not SQL_QUERIES_PATH.exists():
        return []
    text = SQL_QUERIES_PATH.read_text(encoding="utf-8")
    pattern = re.compile(r"-- \[(Q\d+)\] (.+?)\r?\n(.*?)(?=\r?\n-- \[Q\d+\]|\Z)", re.DOTALL)
    return [
        {"id": m.group(1), "title": m.group(2).strip(), "sql": m.group(3).strip()}
        for m in pattern.finditer(text)
    ]


async def index(request):
    return FileResponse(STATIC_DIR / "index.html")


async def health(request):
    return JSONResponse({"status": "ok", "warehouse_ready": DB_PATH.exists()})


async def filters_endpoint(request):
    with _get_ro_connection() as conn:
        years = [r[0] for r in conn.execute("SELECT DISTINCT year FROM dim_date ORDER BY year;").fetchall()]
        roles = [r[0] for r in conn.execute("SELECT DISTINCT role_family FROM fact_job_postings ORDER BY role_family;").fetchall()]
        seniorities = ["Entry", "Mid", "Senior", "Lead"]
        work_modes = ["Remote", "Hybrid", "Onsite"]
        regions = [r[0] for r in conn.execute("SELECT DISTINCT region FROM dim_locations ORDER BY region;").fetchall()]
        skills = [r[0] for r in conn.execute("SELECT skill_name FROM dim_skills ORDER BY skill_id;").fetchall()]
    return JSONResponse({
        "years": years,
        "roles": roles,
        "seniorities": seniorities,
        "work_modes": work_modes,
        "regions": regions,
        "skills": skills,
    })


def _build_where(qp) -> tuple[str, list[Any]]:
    clauses = ["1=1"]
    args: list[Any] = []
    if qp.get("year") and qp["year"] != "All":
        clauses.append("d.year = ?")
        args.append(int(qp["year"]))
    if qp.get("role") and qp["role"] != "All":
        clauses.append("f.role_family = ?")
        args.append(qp["role"])
    if qp.get("seniority") and qp["seniority"] != "All":
        clauses.append("f.seniority_level = ?")
        args.append(qp["seniority"])
    if qp.get("work_mode") and qp["work_mode"] != "All":
        clauses.append("f.work_mode = ?")
        args.append(qp["work_mode"])
    if qp.get("region") and qp["region"] != "All":
        clauses.append("l.region = ?")
        args.append(qp["region"])
    return " AND ".join(clauses), args


async def market_dashboard(request):
    where_sql, args = _build_where(request.query_params)
    base_join = """
        FROM fact_job_postings f
        JOIN dim_date d ON f.posted_date = d.date_key
        JOIN dim_locations l ON f.location_id = l.location_id
        JOIN dim_companies c ON f.company_id = c.company_id
    """

    with _get_ro_connection() as conn:
        kpi_row = dict(
            conn.execute(
                f"""
                SELECT
                    COUNT(DISTINCT f.job_id) AS total_postings,
                    COUNT(DISTINCT f.company_id) AS hiring_companies,
                    ROUND(COALESCE(AVG(f.salary_mid_usd), 0), 0) AS avg_salary_usd,
                    ROUND(COALESCE(SUM(CASE WHEN f.work_mode = 'Remote' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0), 0), 1) AS remote_share_pct,
                    ROUND(COALESCE(AVG(f.applicants_count), 0), 1) AS avg_applicants
                {base_join}
                WHERE {where_sql};
                """,
                args,
            ).fetchone()
        )

        core_cnt = conn.execute(
            f"""
            SELECT COUNT(*) FROM (
                SELECT f.job_id
                {base_join}
                JOIN bridge_job_skills b ON f.job_id = b.job_id
                JOIN dim_skills s ON b.skill_id = s.skill_id
                WHERE {where_sql}
                  AND s.skill_name IN ('Python', 'SQL', 'Power BI')
                GROUP BY f.job_id
                HAVING COUNT(DISTINCT s.skill_name) = 3
            );
            """,
            args,
        ).fetchone()[0]

        kpi_row["core_stack_jobs"] = core_cnt
        kpi_row["core_stack_pct"] = round((core_cnt * 100.0 / kpi_row["total_postings"]), 1) if kpi_row["total_postings"] else 0.0

        monthly = _rows_to_dicts(
            conn.execute(
                f"""
                WITH m AS (
                    SELECT
                        d.year_month,
                        COUNT(DISTINCT f.job_id) AS postings,
                        ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd
                    {base_join}
                    WHERE {where_sql}
                    GROUP BY d.year_month
                )
                SELECT
                    year_month,
                    postings,
                    avg_salary_usd,
                    ROUND(AVG(postings) OVER (ORDER BY year_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1) AS rolling_3m_postings
                FROM m
                ORDER BY year_month;
                """,
                args,
            ).fetchall()
        )

        total_n = max(kpi_row["total_postings"], 1)
        skills = _rows_to_dicts(
            conn.execute(
                f"""
                SELECT
                    s.skill_name,
                    s.skill_category,
                    COUNT(DISTINCT f.job_id) AS job_count,
                    ROUND(COUNT(DISTINCT f.job_id) * 100.0 / ?, 1) AS demand_pct,
                    ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd
                {base_join}
                JOIN bridge_job_skills b ON f.job_id = b.job_id
                JOIN dim_skills s ON b.skill_id = s.skill_id
                WHERE {where_sql}
                GROUP BY s.skill_id, s.skill_name, s.skill_category
                ORDER BY job_count DESC;
                """,
                [total_n] + args,
            ).fetchall()
        )

        roles_matrix = _rows_to_dicts(
            conn.execute(
                f"""
                SELECT
                    f.role_family,
                    f.seniority_level,
                    COUNT(*) AS postings,
                    ROUND(AVG(f.salary_min_usd), 0) AS avg_min_salary,
                    ROUND(AVG(f.salary_mid_usd), 0) AS avg_mid_salary,
                    ROUND(AVG(f.salary_max_usd), 0) AS avg_max_salary
                {base_join}
                WHERE {where_sql}
                GROUP BY f.role_family, f.seniority_level
                ORDER BY f.role_family, avg_mid_salary;
                """,
                args,
            ).fetchall()
        )

        industries = _rows_to_dicts(
            conn.execute(
                f"""
                SELECT
                    c.industry,
                    COUNT(DISTINCT f.job_id) AS postings,
                    ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd,
                    ROUND(SUM(CASE WHEN f.work_mode = 'Remote' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) AS remote_pct
                {base_join}
                WHERE {where_sql}
                GROUP BY c.industry
                ORDER BY postings DESC;
                """,
                args,
            ).fetchall()
        )

        cities = _rows_to_dicts(
            conn.execute(
                f"""
                SELECT
                    l.city,
                    l.country,
                    l.region,
                    l.cost_index,
                    COUNT(DISTINCT f.job_id) AS postings,
                    ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd,
                    ROUND(AVG(f.salary_mid_usd) / NULLIF(l.cost_index, 0), 0) AS col_adjusted_salary_usd
                {base_join}
                WHERE {where_sql}
                GROUP BY l.location_id, l.city, l.country, l.region, l.cost_index
                ORDER BY postings DESC
                LIMIT 10;
                """,
                args,
            ).fetchall()
        )

    dq = json.loads(DQ_REPORT_PATH.read_text(encoding="utf-8")) if DQ_REPORT_PATH.exists() else {}
    return JSONResponse({
        "kpis": kpi_row,
        "monthly": monthly,
        "skills": skills,
        "roles_matrix": roles_matrix,
        "industries": industries,
        "cities": cities,
        "dq_summary": {
            "status": dq.get("status", "PASSED"),
            "issues_remediated": dq.get("total_issues_remediated", 0),
            "fk_violations": dq.get("foreign_key_violations", 0),
        },
    })


async def salary_estimate_endpoint(request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON payload."}, status_code=400)

    model_artifact = json.loads(SALARY_MODEL_PATH.read_text(encoding="utf-8"))
    result = predict_salary(
        model_artifact=model_artifact,
        role_family=body.get("role_family", "Data Analyst"),
        seniority_level=body.get("seniority_level", "Mid"),
        work_mode=body.get("work_mode", "Remote"),
        region=body.get("region", "North America"),
        selected_skills=body.get("skills", ["SQL", "Python", "Power BI"]),
    )
    return JSONResponse(result)


def _load_sample_bytes(sample_key: str) -> tuple[bytes, str] | None:
    if sample_key == "job_postings":
        df_s = pd.read_csv(BASE_DIR / "powerbi" / "data" / "fact_job_postings.csv").head(600)
        return df_s.to_csv(index=False).encode("utf-8"), "sample_data_analyst_jobs.csv"
    if sample_key == "locations":
        df_s = pd.read_csv(BASE_DIR / "powerbi" / "data" / "dim_locations.csv")
        return df_s.to_csv(index=False).encode("utf-8"), "sample_locations_cost_index.csv"
    return None


async def csv_analyze_endpoint(request):
    content_type = request.headers.get("content-type", "")
    sample_key = None
    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file")
        if upload is None:
            return JSONResponse({"error": "Please select a CSV file to upload."}, status_code=400)
        raw_bytes = await upload.read()
        name = getattr(upload, "filename", "uploaded.csv")
    else:
        body = await request.json()
        sample_key = body.get("sample")
        loaded = _load_sample_bytes(sample_key)
        if loaded is None:
            return JSONResponse({"error": "Provide a CSV upload or valid sample key."}, status_code=400)
        raw_bytes, name = loaded

    try:
        profile, clean_df = profile_and_clean_csv(raw_bytes, name)
    except Exception as exc:
        return JSONResponse({"error": f"Failed to parse CSV: {exc}"}, status_code=400)

    _CSV_SESSION["latest"] = clean_df
    if sample_key is None and len(clean_df) <= 3000:
        profile["cleaned_csv"] = clean_df.to_csv(index=False)
    profile["sample_key"] = sample_key
    return JSONResponse(profile)


async def csv_sql_endpoint(request):
    body = await request.json()
    sql = body.get("sql", "")
    if FORBIDDEN_SQL_PATTERN.search(sql):
        return JSONResponse({"error": "Only read-only SELECT or WITH queries are permitted."}, status_code=400)

    target_df = _CSV_SESSION.get("latest")
    if target_df is None:
        if body.get("sample_key"):
            loaded = _load_sample_bytes(body["sample_key"])
            if loaded is not None:
                _, target_df = profile_and_clean_csv(loaded[0], loaded[1])
        elif body.get("csv_text"):
            target_df = pd.read_csv(io.StringIO(body["csv_text"]))

    if target_df is None:
        return JSONResponse({"error": "Upload or load a CSV dataset first."}, status_code=400)

    try:
        res = query_dataframe_sql(target_df, sql)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse(res)


async def csv_download_cleaned(request):
    if "latest" not in _CSV_SESSION:
        return JSONResponse({"error": "No analyzed CSV in session."}, status_code=400)
    csv_text = _CSV_SESSION["latest"].to_csv(index=False)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="cleaned_powerbi_ready.csv"'},
    )


async def sql_presets(request):
    presets = _parse_sql_presets()
    with _get_ro_connection() as conn:
        schema_objects = _rows_to_dicts(
            conn.execute(
                """
                SELECT name, type
                FROM sqlite_master
                WHERE type IN ('table', 'view')
                  AND name NOT LIKE 'sqlite_%'
                ORDER BY type, name;
                """
            ).fetchall()
        )
    return JSONResponse({"presets": presets, "schema_objects": schema_objects})


async def sql_execute(request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON body."}, status_code=400)

    raw_sql = (body.get("sql") or "").strip()
    cleaned = raw_sql.rstrip(";").strip()
    if not cleaned:
        return JSONResponse({"error": "SQL query cannot be empty."}, status_code=400)
    if ";" in cleaned:
        return JSONResponse({"error": "Only a single SELECT or WITH statement is allowed."}, status_code=400)

    first_token = cleaned.lstrip("(").split(None, 1)[0].upper()
    if first_token not in ("SELECT", "WITH"):
        return JSONResponse({"error": "Only SELECT or WITH queries are permitted."}, status_code=400)
    if FORBIDDEN_SQL_PATTERN.search(cleaned):
        return JSONResponse({"error": "Mutating or DDL SQL keywords are not permitted."}, status_code=400)

    t0 = time.perf_counter()
    try:
        with _get_ro_connection() as conn:
            cur = conn.execute(cleaned)
            columns = [d[0] for d in cur.description] if cur.description else []
            rows_raw = cur.fetchmany(501)
            truncated = len(rows_raw) > 500
            rows = [list(r) for r in rows_raw[:500]]
    except sqlite3.Error as exc:
        return JSONResponse({"error": f"SQLite error: {exc}"}, status_code=400)

    return JSONResponse({
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    })


async def powerbi_assets(request):
    return JSONResponse({
        "star_schema": json.loads((PBI_DIR / "model" / "star_schema_spec.json").read_text(encoding="utf-8")),
        "dax_measures": (PBI_DIR / "dax" / "measures.dax").read_text(encoding="utf-8"),
        "power_query_m": (PBI_DIR / "power_query" / "load_market_data.m").read_text(encoding="utf-8"),
        "theme_json": (PBI_DIR / "theme" / "analyst_theme.json").read_text(encoding="utf-8"),
    })


async def download_powerbi_excel(request):
    return FileResponse(
        PBI_DIR / "data" / "data_analyst_market.xlsx",
        filename="analystpulse_powerbi_star_schema.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


async def download_powerbi_dax(request):
    return FileResponse(
        PBI_DIR / "dax" / "measures.dax",
        filename="analystpulse_measures.dax",
        media_type="text/plain",
    )


async def download_powerbi_theme(request):
    return FileResponse(
        PBI_DIR / "theme" / "analyst_theme.json",
        filename="analyst_theme.json",
        media_type="application/json",
    )


routes = [
    Route("/", endpoint=index),
    Route("/api/health", endpoint=health),
    Route("/api/filters", endpoint=filters_endpoint),
    Route("/api/market-dashboard", endpoint=market_dashboard),
    Route("/api/salary-estimate", endpoint=salary_estimate_endpoint, methods=["POST"]),
    Route("/api/csv/analyze", endpoint=csv_analyze_endpoint, methods=["POST"]),
    Route("/api/csv/sql", endpoint=csv_sql_endpoint, methods=["POST"]),
    Route("/api/csv/download-cleaned", endpoint=csv_download_cleaned),
    Route("/api/sql/presets", endpoint=sql_presets),
    Route("/api/sql/execute", endpoint=sql_execute, methods=["POST"]),
    Route("/api/powerbi/assets", endpoint=powerbi_assets),
    Route("/api/download/powerbi-excel", endpoint=download_powerbi_excel),
    Route("/api/download/powerbi-dax", endpoint=download_powerbi_dax),
    Route("/api/download/powerbi-theme", endpoint=download_powerbi_theme),
    Mount("/static", app=StaticFiles(directory=STATIC_DIR), name="static"),
]

app = Starlette(debug=False, routes=routes)
