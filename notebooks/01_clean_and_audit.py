from pathlib import Path
import sqlite3
import pandas as pd

raw_path = Path("data/raw/Telco_customer_churn.xlsx")
processed_dir = Path("data/processed")
processed_dir.mkdir(parents=True, exist_ok=True)

# 1. Load Excel workbook
df = pd.read_excel(raw_path)

# 2. Standardize column names to snake_case
df.columns = (
    df.columns.str.strip()
    .str.replace(r"[^a-zA-Z0-9]+", "_", regex=True)
    .str.replace(r"([a-z0-9])([A-Z])", r"\1_\2", regex=True)
    .str.strip("_")
    .str.lower()
)

print("Columns:", df.columns.tolist())
print(f"Rows: {len(df)}")

# 3. Convert total_charges cleanly if present
if "total_charges" in df.columns:
    df["total_charges"] = pd.to_numeric(df["total_charges"], errors="coerce").fillna(0.0)

# 4. Derive churn_flag from churn_value or churn_label if present
if "churn_value" in df.columns:
    df["churn_flag"] = pd.to_numeric(df["churn_value"], errors="coerce").fillna(0).astype(int)
elif "churn_label" in df.columns:
    df["churn_flag"] = (df["churn_label"].astype(str).str.strip().str.lower() == "yes").astype(int)
elif "churn" in df.columns:
    df["churn_flag"] = (df["churn"].astype(str).str.strip().str.lower() == "yes").astype(int)

# 5. Print baseline churn & revenue metrics if available
if "churn_flag" in df.columns:
    print(f"Overall Churn Rate: {df['churn_flag'].mean():.2%}")

for charge_col in ["monthly_charges", "monthly_charge"]:
    if charge_col in df.columns and "churn_flag" in df.columns:
        lost_rev = df.loc[df["churn_flag"] == 1, charge_col].sum()
        print(f"Monthly Revenue Lost ({charge_col}): {lost_rev:,.2f}")
        break

# 6. Save processed CSV and SQLite database
df.to_csv(processed_dir / "telco_churn_clean.csv", index=False)
with sqlite3.connect(processed_dir / "churn.db") as conn:
    df.to_sql("customers", conn, if_exists="replace", index=False)

print("Saved data/processed/telco_churn_clean.csv and data/processed/churn.db")