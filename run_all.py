"""One-command runner to build AnalystPulse warehouse & launch the web app."""

from __future__ import annotations

import argparse
from pathlib import Path
import uvicorn
from src.build_warehouse import build_all


def main() -> None:
    parser = argparse.ArgumentParser(description="AnalystPulse Runner")
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    db_file = root / "data" / "warehouse" / "data_jobs.db"

    if not args.skip_build or not db_file.exists():
        print("[AnalystPulse] Building SQLite Star Schema, OLS salary model & Power BI assets...")
        res = build_all(root)
        dq = res["dq_report"]
        print(f"[AnalystPulse] Ready: QA={dq['status']}, Remediated={dq['total_issues_remediated']}, Model R2={res['salary_model']['r2']}")

    if not args.build_only:
        print(f"[AnalystPulse] Serving at http://{args.host}:{args.port}")
        uvicorn.run("app.server:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
