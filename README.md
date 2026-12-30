# AnalystPulse — Data Analyst Market Intelligence & Analytics Studio

A full-stack Data Analyst project built with **Python**, **SQL (SQLite Star Schema)**, **Power BI (DAX, Power Query M, Excel)**, and an interactive **Web Application**.

## Core Capabilities
1. **Market Intelligence Dashboard**: Interactive exploration of 12,000+ Data Analyst, BI Analyst, Product Analyst, and Analytics Engineer job postings with dynamic slicers (`Year`, `Role`, `Seniority`, `Work Mode`, `Region`).
2. **Python Salary & Skill-Uplift Estimator**: Trained **NumPy OLS Regression** model (`R² = 0.9438`) predicting compensation bands and quantifying marginal dollar uplift for skills like `Python`, `SQL`, `Power BI`, `Snowflake`, and `dbt`.
3. **Self-Service CSV Studio**: Upload any `.csv` (or load sample datasets) -> Python cleans duplicates & whitespace, profiles columns, loads an in-memory SQLite table (`uploaded_data`) for live SQL queries, and auto-generates Power BI DAX measures.
4. **SQL Market Explorer**: Read-only SQLite sandbox with 10 curated SQL queries (CTEs, `DENSE_RANK()`, `LAG()`, rolling 3-month windows) and CSV export.
5. **Power BI Integration**: Exportable Star Schema workbook (`powerbi/data/data_analyst_market.xlsx`), DAX measure library (`powerbi/dax/measures.dax`), Power Query M script, and custom JSON theme.

## Quick Start
```powershell
pip install -r requirements.txt
python run_all.py
```
Open **http://127.0.0.1:8000** in your browser.

## Run Tests
```powershell
python -m unittest discover -s tests -v
```
