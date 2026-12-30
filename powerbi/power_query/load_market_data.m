// ============================================================================
// AnalystPulse: Power Query M Ingestion Script
// Update BasePath to your local folder: ...\pbi\powerbi\data\
// ============================================================================

let
    BasePath = "C:\Users\chada dinesh reddy\Downloads\pbi\powerbi\data\",

    LoadTable = (fileName as text, types as list) as table =>
        let
            Raw = Csv.Document(File.Contents(BasePath & fileName), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
            Promoted = Table.PromoteHeaders(Raw, [PromoteAllScalars=true]),
            Typed = Table.TransformColumnTypes(Promoted, types)
        in
            Typed,

    dim_date = LoadTable("dim_date.csv", {
        {"date_key", type date},
        {"year", Int64.Type},
        {"quarter", Int64.Type},
        {"month", Int64.Type},
        {"month_name", type text},
        {"year_month", type text}
    }),

    dim_locations = LoadTable("dim_locations.csv", {
        {"location_id", type text},
        {"city", type text},
        {"country", type text},
        {"region", type text},
        {"cost_index", type number}
    }),

    dim_companies = LoadTable("dim_companies.csv", {
        {"company_id", type text},
        {"company_name", type text},
        {"industry", type text},
        {"company_size", type text}
    }),

    dim_skills = LoadTable("dim_skills.csv", {
        {"skill_id", type text},
        {"skill_name", type text},
        {"skill_category", type text}
    }),

    fact_job_postings = LoadTable("fact_job_postings.csv", {
        {"job_id", type text},
        {"job_title", type text},
        {"role_family", type text},
        {"seniority_level", type text},
        {"work_mode", type text},
        {"employment_type", type text},
        {"posted_date", type date},
        {"location_id", type text},
        {"company_id", type text},
        {"salary_min_usd", Currency.Type},
        {"salary_max_usd", Currency.Type},
        {"salary_mid_usd", Currency.Type},
        {"applicants_count", Int64.Type}
    }),

    bridge_job_skills = LoadTable("bridge_job_skills.csv", {
        {"job_id", type text},
        {"skill_id", type text}
    })
in
    [
        dim_date = dim_date,
        dim_locations = dim_locations,
        dim_companies = dim_companies,
        dim_skills = dim_skills,
        fact_job_postings = fact_job_postings,
        bridge_job_skills = bridge_job_skills
    ]
