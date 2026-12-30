"""Unit and API integration tests for AnalystPulse."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import unittest
from pathlib import Path

from app.server import app, DB_PATH, DQ_REPORT_PATH, SALARY_MODEL_PATH


async def _asgi_request(method: str, path: str, query_string: str = "", body: bytes = b"") -> tuple[int, dict, bytes]:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": query_string.encode("utf-8"),
        "headers": [(b"content-type", b"application/json")] if body else [],
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
    }
    sent = False
    status_code = 500
    headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg):
        nonlocal status_code, headers
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in msg.get("headers", [])}
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))

    await app(scope, receive, send)
    return status_code, headers, b"".join(chunks)


def call_app(method: str, url: str, payload: dict | None = None) -> tuple[int, dict]:
    path, qs = url.split("?", 1) if "?" in url else (url, "")
    body = json.dumps(payload).encode("utf-8") if payload is not None else b""
    status, headers, raw = asyncio.run(_asgi_request(method, path, qs, body))
    if "application/json" in headers.get("content-type", ""):
        return status, json.loads(raw.decode("utf-8"))
    return status, {"raw": raw}


class TestAnalystPulse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parent.parent

    def test_warehouse_and_model_exist(self):
        self.assertTrue(DB_PATH.exists())
        self.assertTrue(DQ_REPORT_PATH.exists())
        self.assertTrue(SALARY_MODEL_PATH.exists())

        dq = json.loads(DQ_REPORT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(dq["status"], "PASSED")
        self.assertEqual(dq["foreign_key_violations"], 0)
        self.assertGreater(dq["total_issues_remediated"], 0)

        model = json.loads(SALARY_MODEL_PATH.read_text(encoding="utf-8"))
        self.assertGreater(model["r2"], 0.85)

    def test_sqlite_views_and_fk_integrity(self):
        with sqlite3.connect(DB_PATH) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check;").fetchall(), [])
            for view in [
                "vw_market_kpis",
                "vw_skill_demand_and_pay",
                "vw_monthly_hiring_trends",
                "vw_role_seniority_salary",
                "vw_industry_hiring",
                "vw_location_benchmarks",
            ]:
                rows = conn.execute(f"SELECT * FROM {view} LIMIT 5;").fetchall()
                self.assertGreater(len(rows), 0)

    def test_powerbi_assets_exist(self):
        pbi = self.root / "powerbi"
        self.assertTrue((pbi / "data" / "data_analyst_market.xlsx").exists())
        self.assertTrue((pbi / "dax" / "measures.dax").exists())
        self.assertTrue((pbi / "power_query" / "load_market_data.m").exists())
        self.assertTrue((pbi / "theme" / "analyst_theme.json").exists())

    def test_api_market_estimator_and_csv_studio(self):
        self.assertEqual(call_app("GET", "/")[0], 200)
        self.assertEqual(call_app("GET", "/api/health")[1]["warehouse_ready"], True)

        st, dash = call_app("GET", "/api/market-dashboard?year=2026&role=Data%20Analyst")
        self.assertEqual(st, 200)
        self.assertGreater(dash["kpis"]["total_postings"], 0)
        self.assertGreater(len(dash["skills"]), 0)

        st, est = call_app("POST", "/api/salary-estimate", {
            "role_family": "Data Analyst",
            "seniority_level": "Mid",
            "work_mode": "Remote",
            "region": "North America",
            "skills": ["SQL", "Python", "Power BI"],
        })
        self.assertEqual(st, 200)
        self.assertGreater(est["estimated_salary_usd"], 50000)

        st, prof = call_app("POST", "/api/csv/analyze", {"sample": "job_postings"})
        self.assertEqual(st, 200)
        self.assertGreater(prof["clean_rows"], 0)
        self.assertIn("COUNTROWS(uploaded_data)", prof["generated_dax"])

        st, csv_sql = call_app("POST", "/api/csv/sql", {"sql": "SELECT work_mode, COUNT(*) AS cnt FROM uploaded_data GROUP BY work_mode;"})
        self.assertEqual(st, 200)
        self.assertGreater(csv_sql["row_count"], 0)

    def test_sql_presets_and_readonly_guard(self):
        st, presets = call_app("GET", "/api/sql/presets")
        self.assertEqual(st, 200)
        self.assertEqual(len(presets["presets"]), 10)
        for p in presets["presets"]:
            pst, _ = call_app("POST", "/api/sql/execute", {"sql": p["sql"]})
            self.assertEqual(pst, 200, f"Preset {p['id']} failed")

        for bad in ["DROP TABLE fact_job_postings;", "DELETE FROM dim_skills;", "PRAGMA table_info(dim_skills);"]:
            bst, _ = call_app("POST", "/api/sql/execute", {"sql": bad})
            self.assertEqual(bst, 400)


if __name__ == "__main__":
    unittest.main()
