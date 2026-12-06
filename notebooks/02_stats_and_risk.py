import sqlite3
import pandas as pd
from scipy.stats import chi2_contingency
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

with sqlite3.connect("data/processed/churn.db") as conn:
    df = pd.read_sql_query("SELECT * FROM customers", conn)

categorical_cols = ["contract", "payment_method", "internet_service", "tech_support", "online_security"]
print("--- Chi-Square Tests vs churn_value ---")
for col in categorical_cols:
    if col in df.columns:
        ct = pd.crosstab(df[col].fillna("Missing"), df["churn_value"])
        chi2, p_val, dof, _ = chi2_contingency(ct)
        sig = "SIGNIFICANT (p < 0.05)" if p_val < 0.05 else "Not significant"
        print(f"{col:18s} | chi2={chi2:8.2f} | p={p_val:.4e} | {sig}")

feature_cols = [
    c for c in [
        "tenure_months", "monthly_charges", "total_charges", "cltv",
        "contract", "payment_method", "internet_service", "tech_support",
        "online_security", "paperless_billing", "dependents", "senior_citizen"
    ] if c in df.columns
]

num_cols = [c for c in feature_cols if pd.api.types.is_numeric_dtype(df[c])]
cat_cols = [c for c in feature_cols if c not in num_cols]

preprocessor = ColumnTransformer([
    ("num", StandardScaler(), num_cols),
    ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
])

model = Pipeline([
    ("prep", preprocessor),
    ("clf", LogisticRegression(max_iter=2000)),
])

model.fit(df[feature_cols], df["churn_value"])
df["churn_risk_prob"] = model.predict_proba(df[feature_cols])[:, 1]
df["churn_risk_tier"] = pd.cut(
    df["churn_risk_prob"],
    bins=[-0.01, 0.30, 0.60, 1.01],
    labels=["Low", "Medium", "High"],
)

active_high_risk = df[(df["churn_value"] == 0) & (df["churn_risk_tier"] == "High")]
print("\n--- Active High-Risk Summary ---")
print(f"Active High-Risk Customers: {len(active_high_risk)}")
print(f"Active High-Risk Monthly Revenue at Stake: ${active_high_risk['monthly_charges'].sum():,.2f}")

df.to_csv("data/processed/customers_scored.csv", index=False)
with sqlite3.connect("data/processed/churn.db") as conn:
    df.to_sql("customers_scored", conn, if_exists="replace", index=False)

print("Saved data/processed/customers_scored.csv and table 'customers_scored' in churn.db")
