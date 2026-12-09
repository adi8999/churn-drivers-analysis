import sqlite3
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_PATH = BASE_DIR / "data" / "raw" / "Telco_customer_churn.xlsx"
PROCESSED_DIR = BASE_DIR / "data" / "processed"


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load Excel workbook
    df = pd.read_excel(RAW_PATH)

    # 2. Standardize column names to snake_case
    df.columns = (
        df.columns.str.strip()
        .str.replace(r"[^a-zA-Z0-9]+", "_", regex=True)
        .str.replace(r"([a-z0-9])([A-Z])", r"\1_\2", regex=True)
        .str.strip("_")
        .str.lower()
    )

    # 3. Validate primary key uniqueness & coerce total_charges cleanly
    duplicate_ids = int(df["customer_id"].duplicated().sum()) if "customer_id" in df.columns else 0
    coerced_charges = 0
    if "total_charges" in df.columns:
        numeric_total = pd.to_numeric(df["total_charges"], errors="coerce")
        coerced_charges = int(numeric_total.isna().sum())
        df["total_charges"] = numeric_total.fillna(0.0)

    # 4. Derive churn_flag from churn_value or churn_label
    if "churn_value" in df.columns:
        df["churn_flag"] = pd.to_numeric(df["churn_value"], errors="coerce").fillna(0).astype(int)
    elif "churn_label" in df.columns:
        df["churn_flag"] = (df["churn_label"].astype(str).str.strip().str.lower() == "yes").astype(int)
    elif "churn" in df.columns:
        df["churn_flag"] = (df["churn"].astype(str).str.strip().str.lower() == "yes").astype(int)

    print(f"Audited {len(df):,} rows ({len(df.columns)} columns) | Duplicate IDs: {duplicate_ids} | Blank total_charges imputed: {coerced_charges}")

    if "churn_flag" in df.columns:
        print(f"Overall Churn Rate: {df['churn_flag'].mean():.2%}")

    for charge_col in ["monthly_charges", "monthly_charge"]:
        if charge_col in df.columns and "churn_flag" in df.columns:
            lost_rev = df.loc[df["churn_flag"] == 1, charge_col].sum()
            print(f"Monthly Revenue Lost ({charge_col}): ${lost_rev:,.2f}")
            break

    # 5. Save processed CSV and SQLite database
    clean_csv = PROCESSED_DIR / "telco_churn_clean.csv"
    db_path = PROCESSED_DIR / "churn.db"
    df.to_csv(clean_csv, index=False)
    with sqlite3.connect(db_path) as conn:
        df.to_sql("customers", conn, if_exists="replace", index=False)

    print(f"Saved {clean_csv} and {db_path}")


if __name__ == "__main__":
    main()
