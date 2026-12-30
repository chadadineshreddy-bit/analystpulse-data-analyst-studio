-- ============================================================================
-- AnalystPulse: Data Analyst Job Market Star Schema (SQLite)
-- ============================================================================
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS bridge_job_skills;
DROP TABLE IF EXISTS fact_job_postings;
DROP TABLE IF EXISTS dim_skills;
DROP TABLE IF EXISTS dim_companies;
DROP TABLE IF EXISTS dim_locations;
DROP TABLE IF EXISTS dim_date;

CREATE TABLE dim_date (
    date_key      TEXT PRIMARY KEY, -- YYYY-MM-DD
    year          INTEGER NOT NULL,
    quarter       INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    month_name    TEXT NOT NULL,
    year_month    TEXT NOT NULL     -- YYYY-MM
);

CREATE TABLE dim_locations (
    location_id   TEXT PRIMARY KEY,
    city          TEXT NOT NULL,
    country       TEXT NOT NULL,
    region        TEXT NOT NULL,
    cost_index    REAL NOT NULL
);

CREATE TABLE dim_companies (
    company_id    TEXT PRIMARY KEY,
    company_name  TEXT NOT NULL,
    industry      TEXT NOT NULL,
    company_size  TEXT NOT NULL
);

CREATE TABLE dim_skills (
    skill_id      TEXT PRIMARY KEY,
    skill_name    TEXT NOT NULL UNIQUE,
    skill_category TEXT NOT NULL -- Language, Database, BI & Viz, Cloud & ETL, Core
);

CREATE TABLE fact_job_postings (
    job_id           TEXT PRIMARY KEY,
    job_title        TEXT NOT NULL,
    role_family      TEXT NOT NULL, -- Data Analyst, BI Analyst, Product Analyst, Analytics Engineer
    seniority_level  TEXT NOT NULL, -- Entry, Mid, Senior, Lead
    work_mode        TEXT NOT NULL, -- Remote, Hybrid, Onsite
    employment_type  TEXT NOT NULL,
    posted_date      TEXT NOT NULL,
    location_id      TEXT NOT NULL,
    company_id       TEXT NOT NULL,
    salary_min_usd   REAL NOT NULL CHECK (salary_min_usd > 0),
    salary_max_usd   REAL NOT NULL CHECK (salary_max_usd >= salary_min_usd),
    salary_mid_usd   REAL NOT NULL CHECK (salary_mid_usd > 0),
    applicants_count INTEGER NOT NULL CHECK (applicants_count >= 0),
    FOREIGN KEY (posted_date) REFERENCES dim_date(date_key),
    FOREIGN KEY (location_id) REFERENCES dim_locations(location_id),
    FOREIGN KEY (company_id)  REFERENCES dim_companies(company_id)
);

CREATE TABLE bridge_job_skills (
    job_id        TEXT NOT NULL,
    skill_id      TEXT NOT NULL,
    PRIMARY KEY (job_id, skill_id),
    FOREIGN KEY (job_id)   REFERENCES fact_job_postings(job_id),
    FOREIGN KEY (skill_id) REFERENCES dim_skills(skill_id)
);

CREATE INDEX idx_jobs_date      ON fact_job_postings(posted_date);
CREATE INDEX idx_jobs_role      ON fact_job_postings(role_family);
CREATE INDEX idx_jobs_seniority ON fact_job_postings(seniority_level);
CREATE INDEX idx_jobs_location  ON fact_job_postings(location_id);
CREATE INDEX idx_jobs_company   ON fact_job_postings(company_id);
CREATE INDEX idx_bridge_skill   ON bridge_job_skills(skill_id);
