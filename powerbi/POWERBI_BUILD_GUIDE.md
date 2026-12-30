# AnalystPulse — Power BI Desktop Build Guide

1. **Load Data**: Open **Power BI Desktop** -> **Get Data -> Excel workbook** -> select `powerbi/data/data_analyst_market.xlsx` and load all 6 tables (`fact_job_postings`, `bridge_job_skills`, `dim_skills`, `dim_locations`, `dim_companies`, `dim_date`).
2. **Configure Star Schema**:
   - Mark `dim_date` as Date Table (`date_key`).
   - Set `bridge_job_skills[job_id]` <-> `fact_job_postings[job_id]` cross-filter to **Both** so slicing by `dim_skills[skill_name]` dynamically filters job postings and salary measures.
3. **Apply Theme & Measures**:
   - **View -> Themes -> Browse for themes** -> select `powerbi/theme/analyst_theme.json`.
   - Create a `_Measures` table and paste measures from `powerbi/dax/measures.dax`.
4. **Report Pages**:
   - **Market Overview**: KPI Cards (`Total Job Postings`, `Average Mid Salary (USD)`, `Remote Share %`, `Core Stack Penetration %`), Monthly Trend Line, Industry Breakdown.
   - **Skill Demand & Pay**: Horizontal Bar of `Skill Demand %` vs `Average Mid Salary (USD)`, Role x Seniority Matrix.
   - **Geo & Remote Benchmarks**: `COL Adjusted Salary` by City, Remote vs Hybrid vs Onsite comparison.
