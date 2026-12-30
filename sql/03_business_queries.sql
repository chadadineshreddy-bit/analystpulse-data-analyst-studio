-- ============================================================================
-- AnalystPulse: 10 Real-World Data Analyst SQL Queries
-- ============================================================================

-- [Q1] Overall Data Analyst Job Market KPIs
SELECT * FROM vw_market_kpis;

-- [Q2] Skill Demand Ranking & Average Compensation
SELECT
    demand_rank,
    skill_name,
    skill_category,
    job_count,
    demand_pct,
    avg_salary_usd,
    remote_avg_salary_usd,
    salary_rank
FROM vw_skill_demand_and_pay
ORDER BY demand_rank;

-- [Q3] Salary Uplift of Python + SQL + Power BI Stack vs Single-Tool Roles
WITH job_skill_flags AS (
    SELECT
        f.job_id,
        f.seniority_level,
        f.salary_mid_usd,
        MAX(CASE WHEN s.skill_name = 'Python' THEN 1 ELSE 0 END) AS has_python,
        MAX(CASE WHEN s.skill_name = 'SQL' THEN 1 ELSE 0 END) AS has_sql,
        MAX(CASE WHEN s.skill_name = 'Power BI' THEN 1 ELSE 0 END) AS has_powerbi
    FROM fact_job_postings f
    LEFT JOIN bridge_job_skills b ON f.job_id = b.job_id
    LEFT JOIN dim_skills s ON b.skill_id = s.skill_id
    GROUP BY f.job_id, f.seniority_level, f.salary_mid_usd
)
SELECT
    seniority_level,
    CASE
        WHEN has_python = 1 AND has_sql = 1 AND has_powerbi = 1 THEN 'Python + SQL + Power BI'
        WHEN has_sql = 1 AND (has_python = 1 OR has_powerbi = 1) THEN 'SQL + One Core Tool'
        ELSE 'Other Stack'
    END AS skill_bundle,
    COUNT(*) AS postings,
    ROUND(AVG(salary_mid_usd), 0) AS avg_salary_usd
FROM job_skill_flags
GROUP BY seniority_level, skill_bundle
ORDER BY seniority_level, avg_salary_usd DESC;

-- [Q4] Monthly Hiring Trends, MoM Growth & 3-Month Rolling Volume
SELECT
    year_month,
    postings,
    avg_salary_usd,
    remote_pct,
    mom_postings_pct,
    rolling_3m_postings
FROM vw_monthly_hiring_trends
ORDER BY year_month;

-- [Q5] Role Family & Seniority Compensation Ladder
SELECT * FROM vw_role_seniority_salary;

-- [Q6] Top 15 Cities Ranked by Cost-of-Living Adjusted Salary
SELECT
    city,
    country,
    region,
    postings,
    avg_salary_usd,
    cost_index,
    col_adjusted_salary_usd
FROM vw_location_benchmarks
ORDER BY col_adjusted_salary_usd DESC
LIMIT 15;

-- [Q7] Remote vs Hybrid vs Onsite Compensation & Competition
SELECT
    work_mode,
    seniority_level,
    COUNT(*) AS postings,
    ROUND(AVG(salary_mid_usd), 0) AS avg_salary_usd,
    ROUND(AVG(applicants_count), 1) AS avg_applicants
FROM fact_job_postings
GROUP BY work_mode, seniority_level
ORDER BY seniority_level, avg_salary_usd DESC;

-- [Q8] Top Co-Occurring Skill Pairs in Data Analyst Postings
SELECT
    s1.skill_name AS skill_a,
    s2.skill_name AS skill_b,
    COUNT(*) AS jobs_requiring_both,
    ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd
FROM bridge_job_skills b1
JOIN bridge_job_skills b2 ON b1.job_id = b2.job_id AND b1.skill_id < b2.skill_id
JOIN dim_skills s1 ON b1.skill_id = s1.skill_id
JOIN dim_skills s2 ON b2.skill_id = s2.skill_id
JOIN fact_job_postings f ON b1.job_id = f.job_id
GROUP BY s1.skill_name, s2.skill_name
ORDER BY jobs_requiring_both DESC
LIMIT 15;

-- [Q9] Industry Hiring Share & Average Pay
SELECT
    industry,
    postings,
    companies,
    avg_salary_usd,
    remote_pct,
    ROUND(postings * 100.0 / SUM(postings) OVER (), 1) AS market_share_pct
FROM vw_industry_hiring
ORDER BY postings DESC;

-- [Q10] Top 20 Companies Hiring for Python + SQL + Power BI
SELECT
    c.company_name,
    c.industry,
    c.company_size,
    COUNT(DISTINCT f.job_id) AS matching_jobs,
    ROUND(AVG(f.salary_mid_usd), 0) AS avg_salary_usd
FROM fact_job_postings f
JOIN dim_companies c ON f.company_id = c.company_id
WHERE f.job_id IN (
    SELECT b.job_id
    FROM bridge_job_skills b
    JOIN dim_skills s ON b.skill_id = s.skill_id
    WHERE s.skill_name IN ('Python', 'SQL', 'Power BI')
    GROUP BY b.job_id
    HAVING COUNT(DISTINCT s.skill_name) = 3
)
GROUP BY c.company_id, c.company_name, c.industry, c.company_size
ORDER BY matching_jobs DESC, avg_salary_usd DESC
LIMIT 20;
