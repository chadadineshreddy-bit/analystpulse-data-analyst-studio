"""Self-Service Python CSV Profiler, Cleaner & Auto-DAX Generator."""

from __future__ import annotations

import io
import sqlite3
import pandas as pd
import numpy as np


def profile_and_clean_csv(raw_bytes: bytes, dataset_name: str = "uploaded_dataset") -> tuple[dict, pd.DataFrame]:
    """Read CSV bytes, clean duplicates/whitespace, compute EDA profile, and generate DAX."""
    df_raw = pd.read_csv(io.BytesIO(raw_bytes))
    raw_rows, raw_cols = df_raw.shape

    df = df_raw.drop_duplicates().copy()
    duplicates_removed = int(raw_rows - len(df))

    # Strip leading/trailing whitespace in string columns
    obj_cols = df.select_dtypes(include=["object", "string"]).columns.tolist()
    trimmed_cells = 0
    for c in obj_cols:
        s = df[c].astype(str)
        stripped = s.str.strip()
        trimmed_cells += int((s != stripped).sum())
        df[c] = df[c].where(df[c].isna(), stripped)

    # Normalize column names for clean SQL & Power BI compatibility
    clean_cols = [
        str(c).strip().lower().replace(" ", "_").replace("-", "_")
        for c in df.columns
    ]
    df.columns = clean_cols

    col_profiles = []
    numeric_cols = []
    categorical_cols = []
    for col in df.columns:
        ser = df[col]
        null_cnt = int(ser.isna().sum())
        null_pct = round(null_cnt * 100.0 / max(len(df), 1), 1)
        nunique = int(ser.nunique(dropna=True))
        is_num = bool(pd.api.types.is_numeric_dtype(ser))
        if is_num:
            numeric_cols.append(col)
            col_profiles.append({
                "column": col,
                "dtype": str(ser.dtype),
                "kind": "Numeric",
                "nulls": null_cnt,
                "null_pct": null_pct,
                "unique": nunique,
                "mean": round(float(ser.mean()), 2) if nunique > 0 else None,
                "min": round(float(ser.min()), 2) if nunique > 0 else None,
                "max": round(float(ser.max()), 2) if nunique > 0 else None,
            })
        else:
            categorical_cols.append(col)
            top_val = str(ser.mode().iloc[0]) if nunique > 0 else "—"
            col_profiles.append({
                "column": col,
                "dtype": str(ser.dtype),
                "kind": "Categorical",
                "nulls": null_cnt,
                "null_pct": null_pct,
                "unique": nunique,
                "top_value": top_val,
            })

    # Compute top correlations if >= 2 numeric columns
    correlations = []
    if len(numeric_cols) >= 2:
        corr_df = df[numeric_cols].corr(numeric_only=True)
        for i in range(len(numeric_cols)):
            for j in range(i + 1, len(numeric_cols)):
                val = corr_df.iloc[i, j]
                if pd.notna(val):
                    correlations.append({
                        "col_a": numeric_cols[i],
                        "col_b": numeric_cols[j],
                        "pearson_r": round(float(val), 3),
                    })
        correlations.sort(key=lambda x: abs(x["pearson_r"]), reverse=True)

    # Auto-generate Power BI DAX Measures for this dataset
    table_ref = "uploaded_data"
    dax_lines = [f"// Auto-generated Power BI DAX Measures for {dataset_name}", f"Row Count = COUNTROWS({table_ref})"]
    for nc in numeric_cols[:4]:
        pretty = nc.replace("_", " ").title()
        dax_lines.append(f"Total {pretty} = SUM({table_ref}[{nc}])")
        dax_lines.append(f"Avg {pretty} = AVERAGE({table_ref}[{nc}])")
    if categorical_cols:
        first_cat = categorical_cols[0]
        dax_lines.append(f"Distinct {first_cat.replace('_', ' ').title()} = DISTINCTCOUNT({table_ref}[{first_cat}])")

    sample_sql = f"SELECT * FROM uploaded_data LIMIT 25;"
    if categorical_cols and numeric_cols:
        sample_sql = (
            f"SELECT {categorical_cols[0]},\n"
            f"       COUNT(*) AS row_count,\n"
            f"       ROUND(AVG({numeric_cols[0]}), 2) AS avg_{numeric_cols[0]},\n"
            f"       ROUND(SUM({numeric_cols[0]}), 2) AS total_{numeric_cols[0]}\n"
            f"FROM uploaded_data\n"
            f"GROUP BY {categorical_cols[0]}\n"
            f"ORDER BY total_{numeric_cols[0]} DESC\n"
            f"LIMIT 20;"
        )

    profile = {
        "dataset_name": dataset_name,
        "raw_rows": raw_rows,
        "clean_rows": len(df),
        "columns_count": raw_cols,
        "duplicates_removed": duplicates_removed,
        "whitespace_trimmed": trimmed_cells,
        "total_nulls": int(df.isna().sum().sum()),
        "numeric_columns": numeric_cols,
        "categorical_columns": categorical_cols,
        "column_profiles": col_profiles,
        "correlations": correlations[:8],
        "generated_dax": "\n\n".join(dax_lines),
        "suggested_sql": sample_sql,
        "preview_rows": df.head(20).fillna("").to_dict(orient="records"),
    }
    return profile, df


def query_dataframe_sql(df: pd.DataFrame, sql: str) -> dict:
    """Execute read-only SQL against a DataFrame loaded as table `uploaded_data`."""
    cleaned = sql.strip().rstrip(";").strip()
    if ";" in cleaned:
        raise ValueError("Only a single SELECT or WITH statement is allowed.")
    first = cleaned.lstrip("(").split(None, 1)[0].upper() if cleaned else ""
    if first not in ("SELECT", "WITH"):
        raise ValueError("Only SELECT or WITH queries are permitted.")
    with sqlite3.connect(":memory:") as conn:
        df.to_sql("uploaded_data", conn, index=False, if_exists="replace")
        cur = conn.execute(cleaned)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = [list(r) for r in cur.fetchmany(200)]
    return {"columns": cols, "rows": rows, "row_count": len(rows)}
