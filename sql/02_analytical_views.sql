-- ============================================================================
-- AnalystPulse: Analytical Views (CTEs & Window Functions)
-- ============================================================================

DROP VIEW IF EXISTS vw_market_kpis;
DROP VIEW IF EXISTS vw_skill_demand_and_pay;
DROP VIEW IF EXISTS vw_monthly_hiring_trends;
DROP VIEW IF EXISTS vw_role_seniority_salary;
DROP VIEW IF EXISTS vw_industry_hiring;
DROP VIEW IF EXISTS vw_location_benchmarks;

-- 1. Executive Market KPIs
CREATE VIEW vw_market_kpis AS
WITH base AS (
    SELECT
        COUNT(*) AS total_postings,
        COUNT(DISTINCT company_id) AS hiring_companies,
        ROUND(AVG(salary_mid_usd), 0) AS avg_salary_usd,
        ROUND(MIN(salary_mid_usd), 0) AS min_salary_usd,
        ROUND(MAX(salary_mid_usd), 0) AS max_salary_usd,
        ROUND(SUM(CASE WHEN work_mode = 'Remote' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) AS remote_share_pct,
        ROUND(AVG(applicants_count), 1) AS avg_applicants
    FROM fact_job_postings
),
core_stack AS (
    SELECT COUNT(DISTINCT b.job_id) AS python_sql_pbi_jobs
    FROM bridge_job_skills b
    JOIN dim_skills s ON b.skill_id = s.skill_id
    WHERE s.skill_name IN ('Python', 'SQL', 'Power BI')
    GROUP BY b.job_id
    HAVING COUNT(DISTINCT s.skill_name) = 3
)
SELECT
    b.*,
    (SELECT COUNT(*) FROM core_stack) AS full_core_stack_jobs,
    ROUND((SELECT COUNT(*) FROM core_stack) * 100.0 / NULLIF(b.total_postings, 0), 1) AS full_core_stack_pct
FROM base b;

-- 2. Skill Demand %, Average Salary & Salary Rank
CREATE VIEW vw_skill_demand_and_pay AS
WITH total_jobs AS (
    SELECT COUNT(*) AS n FROM fact_job_postings
),
skill_agg AS (
    SELECT
        s.skill_id,
        s.skill_name,
        s.skill_category,
        COUNT(DISTINCT b.job_id) AS job_count,
        ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd,
        ROUND(AVG(CASE WHEN f.work_mode = 'Remote' THEN f.salary_mid_usd END), 0) AS remote_avg_salary_usd
    FROM dim_skills s
    JOIN bridge_job_skills b ON s.skill_id = b.skill_id
    JOIN fact_job_postings f ON b.job_id = f.job_id
    GROUP BY s.skill_id, s.skill_name, s.skill_category
)
SELECT
    sa.skill_name,
    sa.skill_category,
    sa.job_count,
    ROUND(sa.job_count * 100.0 / (SELECT n FROM total_jobs), 1) AS demand_pct,
    sa.avg_salary_usd,
    sa.remote_avg_salary_usd,
    DENSE_RANK() OVER (ORDER BY sa.job_count DESC) AS demand_rank,
    DENSE_RANK() OVER (ORDER BY sa.avg_salary_usd DESC) AS salary_rank
FROM skill_agg sa
ORDER BY sa.job_count DESC;

-- 3. Monthly Hiring Volume, Avg Salary & MoM Growth
CREATE VIEW vw_monthly_hiring_trends AS
WITH monthly AS (
    SELECT
        d.year_month,
        d.year,
        d.month,
        COUNT(DISTINCT f.job_id) AS postings,
        ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd,
        ROUND(SUM(CASE WHEN f.work_mode = 'Remote' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) AS remote_pct
    FROM fact_job_postings f
    JOIN dim_date d ON f.posted_date = d.date_key
    GROUP BY d.year_month, d.year, d.month
)
SELECT
    year_month,
    year,
    month,
    postings,
    avg_salary_usd,
    remote_pct,
    ROUND((postings - LAG(postings) OVER (ORDER BY year_month)) * 100.0
          / NULLIF(LAG(postings) OVER (ORDER BY year_month), 0), 1) AS mom_postings_pct,
    ROUND(AVG(postings) OVER (ORDER BY year_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1) AS rolling_3m_postings
FROM monthly
ORDER BY year_month;

-- 4. Role Family & Seniority Compensation Matrix
CREATE VIEW vw_role_seniority_salary AS
SELECT
    role_family,
    seniority_level,
    COUNT(*) AS postings,
    ROUND(AVG(salary_min_usd), 0) AS avg_min_salary,
    ROUND(AVG(salary_mid_usd), 0) AS avg_mid_salary,
    ROUND(AVG(salary_max_usd), 0) AS avg_max_salary,
    ROUND(AVG(applicants_count), 1) AS avg_applicants
FROM fact_job_postings
GROUP BY role_family, seniority_level
ORDER BY role_family, avg_mid_salary;

-- 5. Industry Hiring & Compensation
CREATE VIEW vw_industry_hiring AS
SELECT
    c.industry,
    COUNT(DISTINCT f.job_id) AS postings,
    COUNT(DISTINCT c.company_id) AS companies,
    ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd,
    ROUND(SUM(CASE WHEN f.work_mode = 'Remote' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) AS remote_pct
FROM fact_job_postings f
JOIN dim_companies c ON f.company_id = c.company_id
GROUP BY c.industry
ORDER BY postings DESC;

-- 6. Location Benchmarks
CREATE VIEW vw_location_benchmarks AS
SELECT
    l.city,
    l.country,
    l.region,
    l.cost_index,
    COUNT(DISTINCT f.job_id) AS postings,
    ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd,
    ROUND(AVG(f.salary_mid_usd) / NULLIF(l.cost_index, 0), 0) AS col_adjusted_salary_usd
FROM fact_job_postings f
JOIN dim_locations l ON f.location_id = l.location_id
GROUP BY l.location_id, l.city, l.country, l.region, l.cost_index
ORDER BY postings DESC;
