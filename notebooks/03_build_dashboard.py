import json
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_CSV = BASE_DIR / "data" / "processed" / "customers_scored.csv"
DIAGNOSTICS_JSON = BASE_DIR / "data" / "processed" / "model_diagnostics.json"
OUTPUT_HTML = BASE_DIR / "dashboard.html"
PREVIEW_SVG = BASE_DIR / "assets" / "dashboard_preview.svg"


def assign_tenure_bucket(series: pd.Series) -> pd.Series:
    """Bucket tenure_months into the same ordered cohorts used in SQL."""
    return pd.cut(
        series,
        bins=[-1, 6, 12, 24, 48, 10_000],
        labels=[
            "0-6 months",
            "7-12 months",
            "13-24 months",
            "25-48 months",
            "49+ months",
        ],
    ).astype(str)


def build_aggregates(df: pd.DataFrame) -> list[dict]:
    """Aggregate customer metrics by (contract, payment_method, tenure_bucket)."""
    records = []
    group_cols = ["contract", "payment_method", "tenure_bucket"]
    for (contract, payment, tenure), grp in df.groupby(group_cols, dropna=False):
        churned_mask = grp["churn_value"] == 1
        high_risk_mask = (grp["churn_value"] == 0) & (grp["churn_risk_tier"] == "High")
        records.append({
            "contract": str(contract),
            "payment_method": str(payment),
            "tenure_bucket": str(tenure),
            "total_customers": int(len(grp)),
            "churned_customers": int(churned_mask.sum()),
            "revenue_lost": round(float(grp.loc[churned_mask, "monthly_charges"].sum()), 2),
            "high_risk_users": int(high_risk_mask.sum()),
            "revenue_at_risk": round(float(grp.loc[high_risk_mask, "monthly_charges"].sum()), 2),
        })
    return records


def build_reason_aggregates(df: pd.DataFrame) -> list[dict]:
    """Aggregate churned customers by (contract, payment_method, tenure_bucket, churn_reason)."""
    churned = df[df["churn_value"] == 1].copy()
    churned["churn_reason"] = churned["churn_reason"].fillna("Not Specified")
    records = []
    group_cols = ["contract", "payment_method", "tenure_bucket", "churn_reason"]
    for (contract, payment, tenure, reason), grp in churned.groupby(group_cols, dropna=False):
        records.append({
            "contract": str(contract),
            "payment_method": str(payment),
            "tenure_bucket": str(tenure),
            "churn_reason": str(reason),
            "churned_customers": int(len(grp)),
            "revenue_lost": round(float(grp["monthly_charges"].sum()), 2),
        })
    return records


def build_bundle_stickiness(df: pd.DataFrame) -> list[dict]:
    """Measure churn rate across internet_service and security/support add-on bundles."""
    internet_df = df[df["internet_service"].isin(["Fiber optic", "DSL"])].copy()

    def bundle_label(row: pd.Series) -> str:
        sec = row.get("online_security") == "Yes"
        sup = row.get("tech_support") == "Yes"
        if sec and sup:
            return "Both Security & Support"
        if sec or sup:
            return "One Add-On (Sec or Sup)"
        return "No Security / Support"

    internet_df["bundle"] = internet_df.apply(bundle_label, axis=1)
    records = []
    for (service, bundle), grp in internet_df.groupby(["internet_service", "bundle"]):
        churned = int((grp["churn_value"] == 1).sum())
        total = int(len(grp))
        records.append({
            "internet_service": str(service),
            "bundle": str(bundle),
            "total_customers": total,
            "churned_customers": churned,
            "churn_rate": round((churned / total) * 100, 2) if total > 0 else 0.0,
            "revenue_lost": round(float(grp.loc[grp["churn_value"] == 1, "monthly_charges"].sum()), 2),
        })
    return records


def derive_drivers_and_playbook(row: pd.Series) -> tuple[str, str]:
    """Generate human-readable risk drivers and next-best retention action."""
    drivers = []
    if row["contract"] == "Month-to-month":
        drivers.append("Month-to-month")
    if row["payment_method"] == "Electronic check":
        drivers.append("Electronic check")
    if row["internet_service"] == "Fiber optic":
        drivers.append("Fiber optic")
    if row["tech_support"] == "No":
        drivers.append("No Tech Support")
    if row["online_security"] == "No":
        drivers.append("No Online Security")
    if int(row["tenure_months"]) <= 6:
        drivers.append(f"{int(row['tenure_months'])}m tenure")

    if row["payment_method"] == "Electronic check" and row["contract"] == "Month-to-month":
        playbook = "1-Yr Contract + $5 Auto-Pay Credit"
    elif row["internet_service"] == "Fiber optic" and row["tech_support"] == "No":
        playbook = "Free Tech Support + Speed Check"
    elif row["contract"] == "Month-to-month":
        playbook = "1-Yr Upgrade Loyalty Discount"
    elif row["payment_method"] == "Electronic check":
        playbook = "Auto-Pay Migration ($5/mo Credit)"
    else:
        playbook = "Proactive Account Check-In"

    return " · ".join(drivers[:4]) if drivers else "High spend / profile risk", playbook


def build_watchlist(df: pd.DataFrame) -> list[dict]:
    """Extract active high-risk customers sorted by churn probability and monthly charges."""
    active_high = df[(df["churn_value"] == 0) & (df["churn_risk_tier"] == "High")].copy()
    active_high = active_high.sort_values(
        by=["churn_risk_prob", "monthly_charges"],
        ascending=[False, False],
    )
    records = []
    for _, row in active_high.iterrows():
        drivers, playbook = derive_drivers_and_playbook(row)
        records.append({
            "customer_id": str(row["customer_id"]),
            "contract": str(row["contract"]),
            "payment_method": str(row["payment_method"]),
            "tenure_bucket": str(row["tenure_bucket"]),
            "tenure_months": int(row["tenure_months"]),
            "internet_service": str(row["internet_service"]),
            "tech_support": str(row["tech_support"]),
            "monthly_charges": round(float(row["monthly_charges"]), 2),
            "churn_risk_prob": round(float(row["churn_risk_prob"]) * 100, 1),
            "risk_drivers": drivers,
            "playbook": playbook,
        })
    return records


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Telco Customer Churn &amp; Revenue Risk Analysis</title>
  <style>
    :root {
      --bg-page: #FFFFFF;
      --bg-card: #F8FAFC;
      --border-card: #E2E8F0;
      --text-primary: #0F172A;
      --text-secondary: #64748B;
      --accent-risk: #E11D48;
      --accent-risk-hover: #BE123C;
      --accent-safe: #0F766E;
      --bar-muted: #94A3B8;
      --bar-muted-hover: #64748B;
      --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: var(--font-sans);
      background-color: #F1F5F9;
      color: var(--text-primary);
      padding: 16px;
      min-height: 100vh;
    }

    .dashboard-canvas {
      max-width: 1320px;
      margin: 0 auto;
      background-color: var(--bg-page);
      border: 1px solid var(--border-card);
      border-radius: 12px;
      padding: 20px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
      display: flex;
      flex-direction: column;
      gap: 16px;
    }

    .header-banner {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 8px 8px 12px 8px;
      border-bottom: 1px solid var(--border-card);
    }

    .header-titles h1 {
      font-size: 26px;
      font-weight: 700;
      letter-spacing: -0.02em;
      color: var(--text-primary);
      line-height: 1.25;
    }

    .header-titles p {
      margin-top: 4px;
      font-size: 14px;
      color: var(--text-secondary);
    }

    .header-controls {
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .filter-pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background-color: #FFF1F2;
      color: #BE123C;
      border: 1px solid #FECDD3;
      border-radius: 9999px;
      padding: 6px 12px;
      font-size: 12px;
      font-weight: 600;
    }

    .filter-pill.hidden { display: none; }

    .reset-btn {
      background: #BE123C;
      color: #FFFFFF;
      border: none;
      border-radius: 9999px;
      padding: 2px 8px;
      font-size: 11px;
      font-weight: 600;
      cursor: pointer;
    }

    .reset-btn:hover { background: #9F1239; }

    .kpi-row {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      padding: 8px;
    }

    .kpi-card {
      background-color: var(--bg-card);
      border: 1px solid var(--border-card);
      border-radius: 8px;
      padding: 18px 16px;
      display: flex;
      flex-direction: column;
      justify-content: center;
      align-items: flex-start;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }

    .kpi-card:hover {
      border-color: #CBD5E1;
      box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
    }

    .kpi-value {
      font-size: 33px;
      font-weight: 700;
      letter-spacing: -0.02em;
      color: var(--text-primary);
      line-height: 1.15;
      font-variant-numeric: tabular-nums;
    }

    .kpi-value.accent { color: var(--accent-risk); }
    .kpi-value.safe { color: var(--accent-safe); }

    .kpi-subtitle {
      margin-top: 6px;
      font-size: 14px;
      font-weight: 500;
      color: var(--text-secondary);
    }

    .kpi-meta {
      margin-top: 4px;
      font-size: 11.5px;
      color: #94A3B8;
      font-variant-numeric: tabular-nums;
    }

    .charts-row {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
      padding: 0 8px;
    }

    .chart-card {
      background-color: var(--bg-card);
      border: 1px solid var(--border-card);
      border-radius: 8px;
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .chart-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }

    .chart-title {
      font-size: 16px;
      font-weight: 700;
      color: var(--text-primary);
    }

    .chart-hint {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 11.5px;
      color: var(--text-secondary);
      background: #FFFFFF;
      border: 1px solid var(--border-card);
      border-radius: 6px;
      padding: 3px 8px;
      user-select: none;
    }

    .chart-hint svg {
      width: 12px;
      height: 12px;
      color: var(--accent-risk);
    }

    .chart-body {
      display: flex;
      flex-direction: column;
      gap: 9px;
    }

    .bar-row {
      display: grid;
      grid-template-columns: 185px 1fr;
      align-items: center;
      gap: 12px;
      padding: 4px 6px;
      border-radius: 6px;
      cursor: pointer;
      transition: background-color 0.15s ease, opacity 0.15s ease;
    }

    .bar-row.compact {
      grid-template-columns: 115px 1fr;
      padding: 2px 6px;
    }

    .bar-row.static { cursor: default; }
    .bar-row:hover { background-color: #EEF2F7; }
    .bar-row.dimmed { opacity: 0.45; }
    .bar-row.selected { background-color: #FFF1F2; outline: 1px solid #FECDD3; }

    .bar-label {
      font-size: 12.5px;
      font-weight: 600;
      color: var(--text-primary);
      text-align: right;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .bar-track {
      position: relative;
      height: 28px;
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .bar-row.compact .bar-track {
      height: 22px;
    }

    .bar-fill {
      height: 100%;
      border-radius: 4px;
      transition: width 0.3s ease, background-color 0.2s ease;
      min-width: 4px;
    }

    .bar-fill.high-risk { background-color: var(--accent-risk); }
    .bar-row:hover .bar-fill.high-risk { background-color: var(--accent-risk-hover); }
    .bar-fill.muted { background-color: var(--bar-muted); }
    .bar-row:hover .bar-fill.muted { background-color: var(--bar-muted-hover); }
    .bar-fill.safe { background-color: #14B8A6; }

    .bar-metrics {
      font-size: 12px;
      font-weight: 600;
      color: var(--text-primary);
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }

    .bar-metrics span.pct { color: var(--text-secondary); font-weight: 500; }
    .bar-metrics.is-top span.pct { color: var(--accent-risk); font-weight: 700; }

    .chart-footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 11.5px;
      color: var(--text-secondary);
      padding-top: 6px;
      border-top: 1px solid var(--border-card);
      margin-top: auto;
    }

    .legend { display: inline-flex; align-items: center; gap: 14px; }
    .legend-item { display: inline-flex; align-items: center; gap: 6px; }
    .legend-dot { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }

    .metrics-strip {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 8px;
    }

    .mini-stat {
      background: #FFFFFF;
      border: 1px solid var(--border-card);
      border-radius: 6px;
      padding: 10px;
    }

    .mini-stat-val {
      font-size: 18px;
      font-weight: 700;
      color: var(--text-primary);
      font-variant-numeric: tabular-nums;
    }

    .mini-stat-lbl {
      font-size: 11px;
      color: var(--text-secondary);
      margin-top: 2px;
    }

    .sim-controls {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }

    .slider-box {
      background: #FFFFFF;
      border: 1px solid var(--border-card);
      border-radius: 6px;
      padding: 10px 12px;
    }

    .slider-head {
      display: flex;
      justify-content: space-between;
      font-size: 12px;
      font-weight: 600;
      margin-bottom: 6px;
    }

    .slider-box input[type="range"] {
      width: 100%;
      accent-color: var(--accent-risk);
      cursor: pointer;
    }

    .sim-outputs {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
    }

    .watchlist-section { padding: 0 8px; }
    .watchlist-card {
      background-color: var(--bg-card);
      border: 1px solid var(--border-card);
      border-radius: 8px;
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }

    .watchlist-controls {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .input-filter, .select-filter {
      background: #FFFFFF;
      color: var(--text-primary);
      border: 1px solid var(--border-card);
      border-radius: 6px;
      padding: 5px 10px;
      font-size: 12px;
      font-family: var(--font-sans);
      outline: none;
    }

    .input-filter:focus, .select-filter:focus {
      border-color: #94A3B8;
    }

    .btn-secondary {
      background: #FFFFFF;
      color: var(--text-primary);
      border: 1px solid var(--border-card);
      border-radius: 6px;
      padding: 5px 10px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }

    .btn-secondary:hover { background: #F1F5F9; border-color: #CBD5E1; }

    .table-wrap {
      overflow-x: auto;
      border: 1px solid var(--border-card);
      border-radius: 6px;
      background: #FFFFFF;
    }

    table { width: 100%; border-collapse: collapse; font-size: 12.5px; text-align: left; }
    thead th {
      background: #F8FAFC;
      color: var(--text-secondary);
      font-weight: 600;
      padding: 9px 12px;
      border-bottom: 1px solid var(--border-card);
      white-space: nowrap;
    }
    tbody td {
      padding: 8px 12px;
      border-bottom: 1px solid #F1F5F9;
      color: var(--text-primary);
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }
    tbody tr:last-child td { border-bottom: none; }
    tbody tr:hover { background: #F8FAFC; }

    .risk-badge {
      display: inline-block;
      background: #FFF1F2;
      color: #BE123C;
      border: 1px solid #FECDD3;
      border-radius: 9999px;
      padding: 2px 8px;
      font-size: 11px;
      font-weight: 700;
    }

    .playbook-pill {
      display: inline-block;
      background: #F0FDFA;
      color: #0F766E;
      border: 1px solid #CCFBF1;
      border-radius: 6px;
      padding: 2px 8px;
      font-size: 11px;
      font-weight: 600;
    }

    .selected-tag {
      display: inline-block;
      background: #EFF6FF;
      color: #1D4ED8;
      border: 1px solid #BFDBFE;
      border-radius: 9999px;
      padding: 1px 7px;
      font-size: 10.5px;
      font-weight: 700;
      margin-left: 6px;
    }

    .insights-row {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
      padding: 0 8px 4px 8px;
    }

    .insight-card {
      background: #FFFFFF;
      border: 1px solid var(--border-card);
      border-left: 3px solid var(--accent-risk);
      border-radius: 8px;
      padding: 12px 14px;
    }

    .insight-tag {
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--accent-risk);
      margin-bottom: 4px;
    }

    .insight-title { font-size: 13.5px; font-weight: 700; color: var(--text-primary); margin-bottom: 4px; }
    .insight-body { font-size: 12px; line-height: 1.45; color: var(--text-secondary); }

    .tooltip {
      position: fixed;
      pointer-events: none;
      background: #0F172A;
      color: #F8FAFC;
      padding: 10px 12px;
      border-radius: 8px;
      font-size: 12px;
      line-height: 1.5;
      box-shadow: 0 8px 20px rgba(15, 23, 42, 0.22);
      z-index: 1000;
      opacity: 0;
      transition: opacity 0.1s ease;
      min-width: 210px;
    }
    .tooltip.visible { opacity: 1; }
    .tooltip-title { font-weight: 700; font-size: 13px; margin-bottom: 4px; color: #FFFFFF; }

    @media (max-width: 960px) {
      .kpi-row, .metrics-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .charts-row, .insights-row, .sim-controls, .sim-outputs { grid-template-columns: 1fr; }
      .bar-row { grid-template-columns: 140px 1fr; }
    }

    @media (max-width: 540px) {
      .kpi-row, .metrics-strip { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="dashboard-canvas">
    <!-- Band 1: Header Banner -->
    <header class="header-banner">
      <div class="header-titles">
        <h1>Telco Customer Churn &amp; Revenue Risk Analysis</h1>
        <p id="header-subtitle">7,043 Customers | Contract, Payment, Tenure, Service Bundles &amp; Predictive Lift</p>
      </div>
      <div class="header-controls">
        <div id="active-filter-pill" class="filter-pill hidden">
          <span id="active-filter-text">Filter: None</span>
          <button class="reset-btn" id="reset-filter-btn" type="button">Reset</button>
        </div>
      </div>
    </header>

    <!-- Band 2: Top KPI Row -->
    <section class="kpi-row" aria-label="Key Performance Indicators">
      <div class="kpi-card">
        <div class="kpi-value accent" id="kpi-churn-rate">—</div>
        <div class="kpi-subtitle">Overall Churn Rate</div>
        <div class="kpi-meta" id="kpi-churn-meta">—</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-value" id="kpi-revenue-lost">—</div>
        <div class="kpi-subtitle">Monthly Revenue Lost</div>
        <div class="kpi-meta" id="kpi-arr-lost">—</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-value" id="kpi-high-risk">—</div>
        <div class="kpi-subtitle">Active High-Risk Users</div>
        <div class="kpi-meta">Model Prob &ge; 60%</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-value" id="kpi-revenue-at-risk">—</div>
        <div class="kpi-subtitle">Active Revenue at Risk</div>
        <div class="kpi-meta" id="kpi-arr-risk">—</div>
      </div>
    </section>

    <!-- Band 3: Contract & Payment Churn -->
    <section class="charts-row" aria-label="Contract and Payment Drivers">
      <div class="chart-card">
        <div class="chart-header">
          <h2 class="chart-title">Contract Churn</h2>
          <span class="chart-hint">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"></polygon>
            </svg>
            Click bar to filter
          </span>
        </div>
        <div class="chart-body" id="contract-chart"></div>
        <div class="chart-footer">
          <div class="legend">
            <span class="legend-item"><span class="legend-dot" style="background: #E11D48;"></span>Top Risk Driver</span>
            <span class="legend-item"><span class="legend-dot" style="background: #94A3B8;"></span>Lower Churn Segment</span>
          </div>
          <span>Bar width: Churn Rate (%)</span>
        </div>
      </div>

      <div class="chart-card">
        <div class="chart-header">
          <h2 class="chart-title">Payment Churn</h2>
          <span class="chart-hint">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"></polygon>
            </svg>
            Click bar to filter
          </span>
        </div>
        <div class="chart-body" id="payment-chart"></div>
        <div class="chart-footer">
          <div class="legend">
            <span class="legend-item"><span class="legend-dot" style="background: #E11D48;"></span>Top Risk Driver</span>
            <span class="legend-item"><span class="legend-dot" style="background: #94A3B8;"></span>Lower Churn Segment</span>
          </div>
          <span>Bar width: Churn Rate (%)</span>
        </div>
      </div>
    </section>

    <!-- Band 4: Tenure Cliff & Top Churn Reasons -->
    <section class="charts-row" aria-label="Tenure Cliff and Churn Reasons">
      <div class="chart-card">
        <div class="chart-header">
          <h2 class="chart-title">Tenure Cliff (Churn by Cohort)</h2>
          <span class="chart-hint">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"></polygon>
            </svg>
            Click bar to filter
          </span>
        </div>
        <div class="chart-body" id="tenure-chart"></div>
        <div class="chart-footer">
          <div class="legend">
            <span class="legend-item"><span class="legend-dot" style="background: #E11D48;"></span>Peak Churn Cohort</span>
            <span class="legend-item"><span class="legend-dot" style="background: #94A3B8;"></span>Other Cohorts</span>
          </div>
          <span>Ordered by lifecycle tenure</span>
        </div>
      </div>

      <div class="chart-card">
        <div class="chart-header">
          <h2 class="chart-title">Top Stated Churn Reasons</h2>
          <span class="chart-hint">Top 6 by Churned Customers</span>
        </div>
        <div class="chart-body" id="reason-chart"></div>
        <div class="chart-footer">
          <div class="legend">
            <span class="legend-item"><span class="legend-dot" style="background: #E11D48;"></span>#1 Root Cause</span>
            <span class="legend-item"><span class="legend-dot" style="background: #94A3B8;"></span>Other Reasons</span>
          </div>
          <span>Share of filtered churn</span>
        </div>
      </div>
    </section>

    <!-- Band 5: Service-Bundle Stickiness & Effect Size -->
    <section class="charts-row" aria-label="Bundle Stickiness and Effect Size">
      <div class="chart-card">
        <div class="chart-header">
          <h2 class="chart-title">Service-Bundle Stickiness (Internet &times; Add-Ons)</h2>
          <span class="chart-hint">Online Security &amp; Tech Support</span>
        </div>
        <div class="chart-body" id="bundle-chart"></div>
        <div class="chart-footer">
          <div class="legend">
            <span class="legend-item"><span class="legend-dot" style="background: #E11D48;"></span>Highest Churn</span>
            <span class="legend-item"><span class="legend-dot" style="background: #14B8A6;"></span>Bundled Retention</span>
          </div>
          <span>All customers with internet</span>
        </div>
      </div>

      <div class="chart-card">
        <div class="chart-header">
          <h2 class="chart-title">Statistical Driver Strength (Cram&eacute;r&rsquo;s V)</h2>
          <span class="chart-hint">Effect Size &amp; 5-Fold CV</span>
        </div>
        <div class="metrics-strip" id="cv-metrics-strip"></div>
        <div class="chart-body" id="cramers-chart"></div>
        <div class="chart-footer">
          <span>Effect Size: Cram&eacute;r&rsquo;s V (0&ndash;1)</span>
          <span>All Chi-Square p &lt; 0.001</span>
        </div>
      </div>
    </section>

    <!-- Band 6: Out-of-Sample Decile Lift & Model Benchmark -->
    <section class="charts-row" aria-label="Decile Lift and Model Benchmark">
      <div class="chart-card">
        <div class="chart-header">
          <h2 class="chart-title">Outreach Efficiency: Out-of-Sample Decile Lift</h2>
          <span class="chart-hint" id="lift-highlight-pill">Top 20% Captures 56.5% Lost MRR</span>
        </div>
        <div class="chart-body" id="lift-chart"></div>
        <div class="chart-footer">
          <div class="legend">
            <span class="legend-item"><span class="legend-dot" style="background: #E11D48;"></span>Top 20% Priority Outreach</span>
            <span class="legend-item"><span class="legend-dot" style="background: #94A3B8;"></span>Lower Risk Deciles</span>
          </div>
          <span>5-Fold Out-of-Sample Predictions</span>
        </div>
      </div>

      <div class="chart-card">
        <div class="chart-header">
          <h2 class="chart-title">5-Fold CV Classifier Benchmark</h2>
          <span class="chart-hint">Accuracy vs. Latency &amp; Explainability</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Classifier</th>
                <th>ROC-AUC</th>
                <th>PR-AUC</th>
                <th>Brier</th>
                <th>Prec@60%</th>
                <th>CV Time</th>
              </tr>
            </thead>
            <tbody id="benchmark-body"></tbody>
          </table>
        </div>
        <p style="font-size: 12px; color: var(--text-secondary); line-height: 1.45;">
          <strong>Selection Rationale:</strong> Calibrated Logistic Regression matches tree ensembles within <strong>0.0046 ROC-AUC</strong> while running <strong>~15&times; faster</strong> and providing direct feature Odds Ratios for CRM playbooks.
        </p>
        <div class="chart-footer">
          <span>Stratified 5-Fold CV (N = 7,043)</span>
          <span>Collinearity-free feature set</span>
        </div>
      </div>
    </section>

    <!-- Band 7: Interactive Retention ROI Simulator -->
    <section class="watchlist-section" aria-label="Retention ROI Simulator">
      <div class="watchlist-card">
        <div class="chart-header">
          <div>
            <h2 class="chart-title">What-If Retention ROI Simulator</h2>
            <p id="sim-scope-note" style="font-size: 12px; color: var(--text-secondary); margin-top: 2px;">
              Simulate net monthly &amp; annual revenue saved on the filtered Active High-Risk pool
            </p>
          </div>
        </div>
        <div class="sim-controls">
          <div class="slider-box">
            <div class="slider-head">
              <span>Expected Save Rate on High-Risk Pool</span>
              <span id="sim-save-rate-label">25%</span>
            </div>
            <input type="range" id="sim-save-rate" min="5" max="60" step="5" value="25" />
          </div>
          <div class="slider-box">
            <div class="slider-head">
              <span>Monthly Retention Incentive per Saved User</span>
              <span id="sim-incentive-label">$10.00 / mo</span>
            </div>
            <input type="range" id="sim-incentive" min="0" max="30" step="2.5" value="10" />
          </div>
        </div>
        <div class="sim-outputs">
          <div class="mini-stat">
            <div class="mini-stat-val" id="sim-saved-users">—</div>
            <div class="mini-stat-lbl">Projected Customers Retained</div>
          </div>
          <div class="mini-stat">
            <div class="mini-stat-val" style="color: var(--accent-safe);" id="sim-net-mrr">—</div>
            <div class="mini-stat-lbl">Net Monthly MRR Saved (After Incentive)</div>
          </div>
          <div class="mini-stat">
            <div class="mini-stat-val" style="color: var(--accent-safe);" id="sim-net-arr">—</div>
            <div class="mini-stat-lbl">Net Annual ARR Impact &amp; ROI</div>
          </div>
        </div>
      </div>
    </section>

    <!-- Band 8: Actionable High-Risk Watchlist -->
    <section class="watchlist-section" aria-label="Active High-Risk Watchlist">
      <div class="watchlist-card">
        <div class="chart-header">
          <div>
            <h2 class="chart-title">Actionable High-Risk Customer Watchlist</h2>
            <p id="watchlist-subtitle" style="font-size: 12px; color: var(--text-secondary); margin-top: 2px;">
              Prioritized active accounts (churn probability &ge; 60%) with drivers &amp; next-best offer
            </p>
          </div>
          <div class="watchlist-controls">
            <input
              type="search"
              id="watchlist-search"
              class="input-filter"
              placeholder="Search ID or driver..."
              aria-label="Search watchlist by customer ID or driver"
            />
            <select id="playbook-filter" class="select-filter" aria-label="Filter by recommended playbook">
              <option value="ALL">All Playbooks</option>
            </select>
            <button class="btn-secondary" id="toggle-watchlist-btn" type="button">Show All</button>
            <button class="btn-secondary" id="export-csv-btn" type="button">Export Campaign CSV</button>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Customer ID</th>
                <th>Risk Prob</th>
                <th>Monthly Charges</th>
                <th>Tenure</th>
                <th>Primary Risk Drivers</th>
                <th>Recommended Playbook</th>
              </tr>
            </thead>
            <tbody id="watchlist-body"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- Band 9: Executive Recommendations -->
    <section class="insights-row" aria-label="Analyst Recommendations">
      <div class="insight-card">
        <div class="insight-tag">Priority 1 &middot; Onboarding Cliff</div>
        <div class="insight-title">Protect Months 0&ndash;6 (52.94% Churn)</div>
        <div class="insight-body">
          41.9% of all churn occurs in the first 6 months ($49.9K/mo lost). Deploy proactive onboarding check-ins and bundled Tech Support trials in months 1&ndash;3.
        </div>
      </div>
      <div class="insight-card">
        <div class="insight-tag">Priority 2 &middot; Pareto Leakage</div>
        <div class="insight-title">Migrate Electronic Check to Auto-Pay</div>
        <div class="insight-body">
          Month-to-month &times; Electronic check alone drives 55.6% of all lost MRR ($77.3K/mo). Offer a $5/mo autopay credit to convert active accounts.
        </div>
      </div>
      <div class="insight-card">
        <div class="insight-tag">Priority 3 &middot; Targeted Lift</div>
        <div class="insight-title">Focus Outreach on Top 20% Risk Tier</div>
        <div class="insight-body">
          Top-decile accounts churn at 2.84&times; the baseline rate, and top-20% outreach captures 56.5% of lost MRR—maximizing retention ROI per agent call.
        </div>
      </div>
    </section>
  </div>

  <div id="tooltip" class="tooltip" role="tooltip"></div>

  <script>
    const RAW_AGGREGATES = __AGGREGATES_JSON__;
    const RAW_REASONS = __REASONS_JSON__;
    const RAW_BUNDLES = __BUNDLES_JSON__;
    const RAW_DIAGNOSTICS = __DIAGNOSTICS_JSON__;
    const RAW_WATCHLIST = __WATCHLIST_JSON__;

    const TENURE_ORDER = ["0-6 months", "7-12 months", "13-24 months", "25-48 months", "49+ months"];

    const state = {
      selectedContract: null,
      selectedPayment: null,
      selectedTenure: null,
      selectedPlaybook: "ALL",
      searchQuery: "",
      showAllWatchlist: false,
      saveRatePct: 25,
      incentiveMonthly: 10,
    };

    const fmtInt = (n) => n.toLocaleString("en-US");
    const fmtCurrency = (n) =>
      "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const fmtPct = (n) => n.toFixed(2) + "%";

    function matchesFilters(row, ignoreKey = null) {
      if (ignoreKey !== "contract" && state.selectedContract !== null && row.contract !== state.selectedContract) return false;
      if (ignoreKey !== "payment_method" && state.selectedPayment !== null && row.payment_method !== state.selectedPayment) return false;
      if (ignoreKey !== "tenure_bucket" && state.selectedTenure !== null && row.tenure_bucket !== state.selectedTenure) return false;
      return true;
    }

    function summarize(rows) {
      return rows.reduce(
        (acc, r) => {
          acc.total += r.total_customers;
          acc.churned += r.churned_customers;
          acc.revLost += r.revenue_lost;
          acc.highRisk += r.high_risk_users;
          acc.revAtRisk += r.revenue_at_risk;
          return acc;
        },
        { total: 0, churned: 0, revLost: 0, highRisk: 0, revAtRisk: 0 }
      );
    }

    function groupByDimension(rows, key, customOrder = null) {
      const map = new Map();
      for (const r of rows) {
        const k = r[key];
        if (!map.has(k)) {
          map.set(k, { name: k, total_customers: 0, churned_customers: 0, revenue_lost: 0, high_risk_users: 0, revenue_at_risk: 0 });
        }
        const entry = map.get(k);
        entry.total_customers += r.total_customers;
        entry.churned_customers += r.churned_customers;
        entry.revenue_lost += r.revenue_lost;
        entry.high_risk_users += r.high_risk_users;
        entry.revenue_at_risk += r.revenue_at_risk;
      }
      const list = Array.from(map.values()).map((d) => ({
        ...d,
        churn_rate: d.total_customers > 0 ? (d.churned_customers / d.total_customers) * 100 : 0,
      }));
      if (customOrder) return list.sort((a, b) => customOrder.indexOf(a.name) - customOrder.indexOf(b.name));
      return list.sort((a, b) => b.churn_rate - a.churn_rate);
    }

    function groupReasons(rows) {
      const map = new Map();
      let totalChurned = 0;
      for (const r of rows) {
        totalChurned += r.churned_customers;
        if (!map.has(r.churn_reason)) {
          map.set(r.churn_reason, { name: r.churn_reason, churned_customers: 0, revenue_lost: 0 });
        }
        const entry = map.get(r.churn_reason);
        entry.churned_customers += r.churned_customers;
        entry.revenue_lost += r.revenue_lost;
      }
      return Array.from(map.values())
        .map((d) => ({ ...d, share_pct: totalChurned > 0 ? (d.churned_customers / totalChurned) * 100 : 0 }))
        .sort((a, b) => b.churned_customers - a.churned_customers)
        .slice(0, 6);
    }

    const tooltipEl = document.getElementById("tooltip");
    function showTooltip(event, html) {
      tooltipEl.innerHTML = html;
      tooltipEl.classList.add("visible");
      moveTooltip(event);
    }
    function moveTooltip(event) {
      const offset = 14;
      let x = event.clientX + offset;
      let y = event.clientY + offset;
      const rect = tooltipEl.getBoundingClientRect();
      if (x + rect.width > window.innerWidth - 8) x = event.clientX - rect.width - offset;
      if (y + rect.height > window.innerHeight - 8) y = event.clientY - rect.height - offset;
      tooltipEl.style.left = `${x}px`;
      tooltipEl.style.top = `${y}px`;
    }
    function hideTooltip() { tooltipEl.classList.remove("visible"); }

    function renderBarChart(containerId, items, selectedValue, onSelect) {
      const container = document.getElementById(containerId);
      container.innerHTML = "";
      const maxRate = Math.max(...items.map((d) => d.churn_rate), 1);
      const topRate = Math.max(...items.map((d) => d.churn_rate), 0);

      for (const item of items) {
        const isTopDriver = item.churn_rate === topRate && item.churn_rate > 0;
        const isSelected = selectedValue === item.name;
        const isDimmed = selectedValue !== null && !isSelected;

        const row = document.createElement("div");
        row.className = "bar-row" + (isSelected ? " selected" : "") + (isDimmed ? " dimmed" : "");
        row.setAttribute("role", "button");
        row.setAttribute("tabindex", "0");
        row.setAttribute("aria-pressed", String(isSelected));

        const label = document.createElement("div");
        label.className = "bar-label";
        label.textContent = item.name;
        label.title = item.name;

        const track = document.createElement("div");
        track.className = "bar-track";

        const fill = document.createElement("div");
        fill.className = "bar-fill " + (isTopDriver ? "high-risk" : "muted");
        fill.style.width = `${Math.max((item.churn_rate / maxRate) * 58, 1.5)}%`;

        const metrics = document.createElement("div");
        metrics.className = "bar-metrics" + (isTopDriver ? " is-top" : "");
        metrics.innerHTML = `${fmtCurrency(item.revenue_lost)} <span class="pct">/ ${fmtPct(item.churn_rate)}</span>`;

        track.appendChild(fill);
        track.appendChild(metrics);
        row.appendChild(label);
        row.appendChild(track);

        row.addEventListener("click", () => onSelect(item.name));
        row.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(item.name); }
        });
        row.addEventListener("mouseenter", (e) =>
          showTooltip(
            e,
            `<div class="tooltip-title">${item.name}</div>
             <div>Customers: <strong>${fmtInt(item.total_customers)}</strong></div>
             <div>Churned: <strong>${fmtInt(item.churned_customers)}</strong> (${fmtPct(item.churn_rate)})</div>
             <div>Monthly Rev Lost: <strong>${fmtCurrency(item.revenue_lost)}</strong></div>
             <div>Active High-Risk: <strong>${fmtInt(item.high_risk_users)}</strong> (${fmtCurrency(item.revenue_at_risk)})</div>`
          )
        );
        row.addEventListener("mousemove", moveTooltip);
        row.addEventListener("mouseleave", hideTooltip);
        container.appendChild(row);
      }
    }

    function renderReasonsChart(items) {
      const container = document.getElementById("reason-chart");
      container.innerHTML = "";
      if (items.length === 0) {
        container.innerHTML = `<div style="font-size: 13px; color: var(--text-secondary);">No churned customers in this filter.</div>`;
        return;
      }
      const maxCount = Math.max(...items.map((d) => d.churned_customers), 1);
      const topCount = items[0].churned_customers;

      for (const item of items) {
        const isTop = item.churned_customers === topCount && topCount > 0;
        const row = document.createElement("div");
        row.className = "bar-row static";

        const label = document.createElement("div");
        label.className = "bar-label";
        label.textContent = item.name;
        label.title = item.name;

        const track = document.createElement("div");
        track.className = "bar-track";

        const fill = document.createElement("div");
        fill.className = "bar-fill " + (isTop ? "high-risk" : "muted");
        fill.style.width = `${Math.max((item.churned_customers / maxCount) * 58, 1.5)}%`;

        const metrics = document.createElement("div");
        metrics.className = "bar-metrics" + (isTop ? " is-top" : "");
        metrics.innerHTML = `${fmtInt(item.churned_customers)} <span class="pct">(${item.share_pct.toFixed(1)}% · ${fmtCurrency(item.revenue_lost)})</span>`;

        track.appendChild(fill);
        track.appendChild(metrics);
        row.appendChild(label);
        row.appendChild(track);
        row.addEventListener("mouseenter", (e) =>
          showTooltip(
            e,
            `<div class="tooltip-title">${item.name}</div>
             <div>Churned Customers: <strong>${fmtInt(item.churned_customers)}</strong> (${item.share_pct.toFixed(1)}%)</div>
             <div>Monthly Rev Lost: <strong>${fmtCurrency(item.revenue_lost)}</strong></div>`
          )
        );
        row.addEventListener("mousemove", moveTooltip);
        row.addEventListener("mouseleave", hideTooltip);
        container.appendChild(row);
      }
    }

    function renderBundles() {
      const container = document.getElementById("bundle-chart");
      container.innerHTML = "";
      const sorted = [...RAW_BUNDLES].sort((a, b) => b.churn_rate - a.churn_rate);
      const maxRate = Math.max(...sorted.map((d) => d.churn_rate), 1);
      const topRate = sorted[0]?.churn_rate ?? 0;

      for (const d of sorted) {
        const isTop = d.churn_rate === topRate;
        const isBundled = d.bundle === "Both Security & Support";
        const row = document.createElement("div");
        row.className = "bar-row static";

        const label = document.createElement("div");
        label.className = "bar-label";
        label.textContent = `${d.internet_service} · ${d.bundle.replace(" (Sec or Sup)", "")}`;
        label.title = `${d.internet_service} · ${d.bundle}`;

        const track = document.createElement("div");
        track.className = "bar-track";

        const fill = document.createElement("div");
        fill.className = "bar-fill " + (isTop ? "high-risk" : isBundled ? "safe" : "muted");
        fill.style.width = `${Math.max((d.churn_rate / maxRate) * 58, 1.5)}%`;

        const metrics = document.createElement("div");
        metrics.className = "bar-metrics" + (isTop ? " is-top" : "");
        metrics.innerHTML = `${fmtPct(d.churn_rate)} <span class="pct">(${fmtInt(d.churned_customers)}/${fmtInt(d.total_customers)})</span>`;

        track.appendChild(fill);
        track.appendChild(metrics);
        row.appendChild(label);
        row.appendChild(track);
        row.addEventListener("mouseenter", (e) =>
          showTooltip(
            e,
            `<div class="tooltip-title">${d.internet_service} — ${d.bundle}</div>
             <div>Customers: <strong>${fmtInt(d.total_customers)}</strong></div>
             <div>Churned: <strong>${fmtInt(d.churned_customers)}</strong> (${fmtPct(d.churn_rate)})</div>
             <div>Monthly Rev Lost: <strong>${fmtCurrency(d.revenue_lost)}</strong></div>`
          )
        );
        row.addEventListener("mousemove", moveTooltip);
        row.addEventListener("mouseleave", hideTooltip);
        container.appendChild(row);
      }
    }

    function renderDiagnosticsAndBenchmark() {
      const cv = RAW_DIAGNOSTICS.cv_metrics;
      document.getElementById("cv-metrics-strip").innerHTML = `
        <div class="mini-stat"><div class="mini-stat-val">${cv.roc_auc.toFixed(3)}</div><div class="mini-stat-lbl">ROC-AUC (5-Fold)</div></div>
        <div class="mini-stat"><div class="mini-stat-val">${cv.pr_auc.toFixed(3)}</div><div class="mini-stat-lbl">PR-AUC</div></div>
        <div class="mini-stat"><div class="mini-stat-val">${(cv.precision_at_060 * 100).toFixed(1)}%</div><div class="mini-stat-lbl">Precision @ 60%</div></div>
        <div class="mini-stat"><div class="mini-stat-val">${cv.brier_score.toFixed(3)}</div><div class="mini-stat-lbl">Brier Score</div></div>
      `;

      const cramersContainer = document.getElementById("cramers-chart");
      cramersContainer.innerHTML = "";
      const items = RAW_DIAGNOSTICS.chi_square;
      const maxV = Math.max(...items.map((d) => d.cramers_v), 0.1);
      const topV = items[0]?.cramers_v ?? 0;

      for (const d of items) {
        const isTop = d.cramers_v === topV;
        const row = document.createElement("div");
        row.className = "bar-row static";

        const label = document.createElement("div");
        label.className = "bar-label";
        label.textContent = d.feature;

        const track = document.createElement("div");
        track.className = "bar-track";

        const fill = document.createElement("div");
        fill.className = "bar-fill " + (isTop ? "high-risk" : "muted");
        fill.style.width = `${Math.max((d.cramers_v / maxV) * 58, 2)}%`;

        const metrics = document.createElement("div");
        metrics.className = "bar-metrics" + (isTop ? " is-top" : "");
        metrics.innerHTML = `V = ${d.cramers_v.toFixed(3)} <span class="pct">(&chi;&sup2; = ${d.chi2.toFixed(0)})</span>`;

        track.appendChild(fill);
        track.appendChild(metrics);
        row.appendChild(label);
        row.appendChild(track);
        cramersContainer.appendChild(row);
      }

      // Render Decile Lift Chart
      const liftContainer = document.getElementById("lift-chart");
      liftContainer.innerHTML = "";
      const deciles = RAW_DIAGNOSTICS.decile_lift || [];
      const maxLift = Math.max(...deciles.map((d) => d.lift), 1);
      if (deciles.length >= 2) {
        document.getElementById("lift-highlight-pill").textContent =
          `Top 20% Captures ${deciles[1].cum_rev_captured_pct.toFixed(1)}% Lost MRR`;
      }

      for (const d of deciles) {
        const isPriority = d.decile <= 2;
        const row = document.createElement("div");
        row.className = "bar-row compact static";

        const label = document.createElement("div");
        label.className = "bar-label";
        label.textContent = `Decile ${d.decile} (Top ${d.decile * 10}%)`;

        const track = document.createElement("div");
        track.className = "bar-track";

        const fill = document.createElement("div");
        fill.className = "bar-fill " + (isPriority ? "high-risk" : "muted");
        fill.style.width = `${Math.max((d.lift / maxLift) * 52, 2)}%`;

        const metrics = document.createElement("div");
        metrics.className = "bar-metrics" + (isPriority ? " is-top" : "");
        metrics.innerHTML = `${d.lift.toFixed(2)}&times; lift <span class="pct">(${d.cum_rev_captured_pct.toFixed(1)}% cum MRR)</span>`;

        track.appendChild(fill);
        track.appendChild(metrics);
        row.appendChild(label);
        row.appendChild(track);
        row.addEventListener("mouseenter", (e) =>
          showTooltip(
            e,
            `<div class="tooltip-title">Decile ${d.decile} (Top ${d.decile * 10}% Risk)</div>
             <div>Decile Churn Rate: <strong>${d.churn_rate_pct.toFixed(1)}%</strong> (${d.lift.toFixed(2)}&times; lift)</div>
             <div>Cumulative Churners Captured: <strong>${d.cum_churn_captured_pct.toFixed(1)}%</strong></div>
             <div>Cumulative Lost MRR Captured: <strong>${d.cum_rev_captured_pct.toFixed(1)}%</strong></div>`
          )
        );
        row.addEventListener("mousemove", moveTooltip);
        row.addEventListener("mouseleave", hideTooltip);
        liftContainer.appendChild(row);
      }

      // Render Classifier Benchmark Table
      const benchBody = document.getElementById("benchmark-body");
      const models = RAW_DIAGNOSTICS.model_benchmark || [];
      benchBody.innerHTML = models
        .map((m) => {
          const isSelected = m.model === cv.selected_model;
          return `
            <tr>
              <td><strong>${m.model}</strong>${isSelected ? '<span class="selected-tag">Deployed</span>' : ""}</td>
              <td>${m.roc_auc.toFixed(4)}</td>
              <td>${m.pr_auc.toFixed(4)}</td>
              <td>${m.brier_score.toFixed(4)}</td>
              <td>${(m.precision_at_060 * 100).toFixed(1)}%</td>
              <td>${m.cv_runtime_ms.toFixed(0)} ms</td>
            </tr>`;
        })
        .join("");
    }

    function populatePlaybookOptions() {
      const select = document.getElementById("playbook-filter");
      const playbooks = Array.from(new Set(RAW_WATCHLIST.map((r) => r.playbook))).sort();
      for (const pb of playbooks) {
        const opt = document.createElement("option");
        opt.value = pb;
        opt.textContent = pb;
        select.appendChild(opt);
      }
    }

    function getFilteredWatchlist() {
      const q = state.searchQuery.trim().toLowerCase();
      return RAW_WATCHLIST.filter((r) => {
        if (!matchesFilters(r)) return false;
        if (state.selectedPlaybook !== "ALL" && r.playbook !== state.selectedPlaybook) return false;
        if (q && !r.customer_id.toLowerCase().includes(q) && !r.risk_drivers.toLowerCase().includes(q)) return false;
        return true;
      });
    }

    function renderSimulator(filteredWatchlist) {
      const poolCount = filteredWatchlist.length;
      const poolMrr = filteredWatchlist.reduce((s, r) => s + r.monthly_charges, 0);
      const saveFrac = state.saveRatePct / 100;
      const savedUsers = Math.round(poolCount * saveFrac);
      const grossMrrSaved = poolMrr * saveFrac;
      const incentiveCost = savedUsers * state.incentiveMonthly;
      const netMrrSaved = Math.max(grossMrrSaved - incentiveCost, 0);
      const netArrSaved = netMrrSaved * 12;
      const roiPct = incentiveCost > 0 ? ((grossMrrSaved - incentiveCost) / incentiveCost) * 100 : null;

      document.getElementById("sim-save-rate-label").textContent = `${state.saveRatePct}%`;
      document.getElementById("sim-incentive-label").textContent = `${fmtCurrency(state.incentiveMonthly)} / mo`;
      document.getElementById("sim-scope-note").textContent =
        `Simulating retention on ${fmtInt(poolCount)} filtered High-Risk accounts (${fmtCurrency(poolMrr)}/mo at stake)`;

      document.getElementById("sim-saved-users").textContent = `${fmtInt(savedUsers)} / ${fmtInt(poolCount)}`;
      document.getElementById("sim-net-mrr").textContent = `${fmtCurrency(netMrrSaved)} / mo`;
      document.getElementById("sim-net-arr").textContent =
        roiPct !== null ? `${fmtCurrency(netArrSaved)} (${roiPct.toFixed(0)}% ROI)` : `${fmtCurrency(netArrSaved)} / yr`;
    }

    function renderWatchlist(filteredRows) {
      const tbody = document.getElementById("watchlist-body");
      const subtitle = document.getElementById("watchlist-subtitle");
      const toggleBtn = document.getElementById("toggle-watchlist-btn");

      const visibleRows = state.showAllWatchlist ? filteredRows : filteredRows.slice(0, 15);
      const totalRiskSpend = filteredRows.reduce((s, r) => s + r.monthly_charges, 0);
      subtitle.textContent = `Showing ${visibleRows.length} of ${fmtInt(filteredRows.length)} matching high-risk accounts (${fmtCurrency(totalRiskSpend)}/mo at risk)`;
      toggleBtn.textContent = state.showAllWatchlist ? "Show Top 15" : `Show All (${filteredRows.length})`;
      toggleBtn.style.display = filteredRows.length <= 15 ? "none" : "inline-block";

      if (visibleRows.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color: var(--text-secondary);">No active high-risk customers match the active filters.</td></tr>`;
        return;
      }

      tbody.innerHTML = visibleRows
        .map(
          (r) => `
          <tr>
            <td><strong>${r.customer_id}</strong></td>
            <td><span class="risk-badge">${r.churn_risk_prob.toFixed(1)}%</span></td>
            <td>${fmtCurrency(r.monthly_charges)}</td>
            <td>${r.tenure_months} mo</td>
            <td>${r.risk_drivers}</td>
            <td><span class="playbook-pill">${r.playbook}</span></td>
          </tr>`
        )
        .join("");
    }

    function render() {
      const kpiRows = RAW_AGGREGATES.filter((r) => matchesFilters(r));
      const kpi = summarize(kpiRows);
      const churnRate = kpi.total > 0 ? (kpi.churned / kpi.total) * 100 : 0;

      document.getElementById("kpi-churn-rate").textContent = fmtPct(churnRate);
      document.getElementById("kpi-churn-meta").textContent = `${fmtInt(kpi.churned)} of ${fmtInt(kpi.total)} customers`;
      document.getElementById("kpi-revenue-lost").textContent = fmtCurrency(kpi.revLost);
      document.getElementById("kpi-arr-lost").textContent = `${fmtCurrency(kpi.revLost * 12)} annualized`;
      document.getElementById("kpi-high-risk").textContent = fmtInt(kpi.highRisk);
      document.getElementById("kpi-revenue-at-risk").textContent = fmtCurrency(kpi.revAtRisk);
      document.getElementById("kpi-arr-risk").textContent = `${fmtCurrency(kpi.revAtRisk * 12)} annualized`;

      const subtitleEl = document.getElementById("header-subtitle");
      const pillEl = document.getElementById("active-filter-pill");
      const pillTextEl = document.getElementById("active-filter-text");

      const activeFilters = [];
      if (state.selectedContract) activeFilters.push(`Contract: ${state.selectedContract}`);
      if (state.selectedPayment) activeFilters.push(`Payment: ${state.selectedPayment}`);
      if (state.selectedTenure) activeFilters.push(`Tenure: ${state.selectedTenure}`);

      if (activeFilters.length > 0) {
        subtitleEl.textContent = `${fmtInt(kpi.total)} Customers (${activeFilters.join(" · ")}) | Contract, Payment, Tenure, Service Bundles & Predictive Lift`;
        pillTextEl.textContent = activeFilters.join(" · ");
        pillEl.classList.remove("hidden");
      } else {
        subtitleEl.textContent = `${fmtInt(kpi.total)} Customers | Contract, Payment, Tenure, Service Bundles & Predictive Lift`;
        pillEl.classList.add("hidden");
      }

      renderBarChart(
        "contract-chart",
        groupByDimension(RAW_AGGREGATES.filter((r) => matchesFilters(r, "contract")), "contract"),
        state.selectedContract,
        (name) => { state.selectedContract = state.selectedContract === name ? null : name; render(); }
      );
      renderBarChart(
        "payment-chart",
        groupByDimension(RAW_AGGREGATES.filter((r) => matchesFilters(r, "payment_method")), "payment_method"),
        state.selectedPayment,
        (name) => { state.selectedPayment = state.selectedPayment === name ? null : name; render(); }
      );
      renderBarChart(
        "tenure-chart",
        groupByDimension(RAW_AGGREGATES.filter((r) => matchesFilters(r, "tenure_bucket")), "tenure_bucket", TENURE_ORDER),
        state.selectedTenure,
        (name) => { state.selectedTenure = state.selectedTenure === name ? null : name; render(); }
      );

      renderReasonsChart(groupReasons(RAW_REASONS.filter((r) => matchesFilters(r))));
      const filteredWatchlist = getFilteredWatchlist();
      renderSimulator(filteredWatchlist);
      renderWatchlist(filteredWatchlist);
    }

    document.getElementById("reset-filter-btn").addEventListener("click", () => {
      state.selectedContract = null;
      state.selectedPayment = null;
      state.selectedTenure = null;
      render();
    });

    document.getElementById("watchlist-search").addEventListener("input", (e) => {
      state.searchQuery = e.target.value;
      const filtered = getFilteredWatchlist();
      renderSimulator(filtered);
      renderWatchlist(filtered);
    });

    document.getElementById("playbook-filter").addEventListener("change", (e) => {
      state.selectedPlaybook = e.target.value;
      const filtered = getFilteredWatchlist();
      renderSimulator(filtered);
      renderWatchlist(filtered);
    });

    document.getElementById("toggle-watchlist-btn").addEventListener("click", () => {
      state.showAllWatchlist = !state.showAllWatchlist;
      renderWatchlist(getFilteredWatchlist());
    });

    document.getElementById("sim-save-rate").addEventListener("input", (e) => {
      state.saveRatePct = Number(e.target.value);
      renderSimulator(getFilteredWatchlist());
    });

    document.getElementById("sim-incentive").addEventListener("input", (e) => {
      state.incentiveMonthly = Number(e.target.value);
      renderSimulator(getFilteredWatchlist());
    });

    document.getElementById("export-csv-btn").addEventListener("click", () => {
      const rows = getFilteredWatchlist();
      const headers = [
        "customer_id", "churn_risk_prob_pct", "monthly_charges",
        "tenure_months", "contract", "payment_method",
        "primary_risk_drivers", "recommended_playbook",
      ];
      const csvLines = [
        headers.join(","),
        ...rows.map((r) =>
          [
            r.customer_id, r.churn_risk_prob, r.monthly_charges,
            r.tenure_months, `"${r.contract}"`, `"${r.payment_method}"`,
            `"${r.risk_drivers}"`, `"${r.playbook}"`,
          ].join(",")
        ),
      ];
      const blob = new Blob([csvLines.join("\n")], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "active_high_risk_campaign.csv";
      a.click();
      URL.revokeObjectURL(url);
    });

    populatePlaybookOptions();
    renderBundles();
    renderDiagnosticsAndBenchmark();
    render();
  </script>
</body>
</html>
"""


def write_preview_svg(diagnostics: dict) -> None:
    """Generate a crisp, data-driven SVG preview card of the dashboard for README.md."""
    PREVIEW_SVG.parent.mkdir(parents=True, exist_ok=True)
    s = diagnostics["summary"]
    cv = diagnostics["cv_metrics"]
    top2 = diagnostics["decile_lift"][1]

    churn_rate = f"{s['churn_rate_pct']:.2f}%"
    rev_lost = f"${s['monthly_revenue_lost']:,.2f}"
    arr_lost = f"${s['monthly_revenue_lost'] * 12:,.0f} annualized"
    high_risk = f"{s['active_high_risk_users']:,}"
    rev_risk = f"${s['active_revenue_at_risk']:,.2f}"
    arr_risk = f"${s['active_revenue_at_risk'] * 12:,.0f} annualized"
    roc_auc = f"{cv['roc_auc']:.4f}"
    top20_mrr = f"{top2['cum_rev_captured_pct']:.1f}%"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 520" width="1120" height="520" role="img" aria-label="Telco Customer Churn Dashboard Preview">
  <rect width="1120" height="520" fill="#F1F5F9" rx="14"/>
  <rect x="20" y="20" width="1080" height="480" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5" rx="12"/>

  <!-- Header Banner -->
  <text x="48" y="62" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="22" font-weight="700" fill="#0F172A">Telco Customer Churn &amp; Revenue Risk Analysis</text>
  <text x="48" y="84" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="13" fill="#64748B">7,043 Customers | Contract, Payment, Tenure, Service Bundles &amp; Predictive Lift</text>
  <rect x="868" y="46" width="204" height="28" fill="#FFF1F2" stroke="#FECDD3" rx="14"/>
  <text x="970" y="64" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#BE123C">5-Fold CV ROC-AUC: {roc_auc}</text>
  <line x1="48" y1="100" x2="1072" y2="100" stroke="#E2E8F0" stroke-width="1"/>

  <!-- 4 Equal KPI Cards -->
  <g transform="translate(48, 116)">
    <rect width="244" height="102" fill="#F8FAFC" stroke="#E2E8F0" rx="8"/>
    <text x="18" y="44" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="28" font-weight="700" fill="#E11D48">{churn_rate}</text>
    <text x="18" y="68" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="13" font-weight="600" fill="#64748B">Overall Churn Rate</text>
    <text x="18" y="86" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#94A3B8">1,869 of 7,043 customers</text>
  </g>
  <g transform="translate(308, 116)">
    <rect width="244" height="102" fill="#F8FAFC" stroke="#E2E8F0" rx="8"/>
    <text x="18" y="44" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="28" font-weight="700" fill="#0F172A">{rev_lost}</text>
    <text x="18" y="68" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="13" font-weight="600" fill="#64748B">Monthly Revenue Lost</text>
    <text x="18" y="86" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#94A3B8">{arr_lost}</text>
  </g>
  <g transform="translate(568, 116)">
    <rect width="244" height="102" fill="#F8FAFC" stroke="#E2E8F0" rx="8"/>
    <text x="18" y="44" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="28" font-weight="700" fill="#0F172A">{high_risk}</text>
    <text x="18" y="68" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="13" font-weight="600" fill="#64748B">Active High-Risk Users</text>
    <text x="18" y="86" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#94A3B8">Calibrated Prob &gt;= 60%</text>
  </g>
  <g transform="translate(828, 116)">
    <rect width="244" height="102" fill="#F8FAFC" stroke="#E2E8F0" rx="8"/>
    <text x="18" y="44" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="28" font-weight="700" fill="#0F172A">{rev_risk}</text>
    <text x="18" y="68" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="13" font-weight="600" fill="#64748B">Active Revenue at Risk</text>
    <text x="18" y="86" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#94A3B8">{arr_risk}</text>
  </g>

  <!-- Left Chart Card: Contract Churn -->
  <g transform="translate(48, 236)">
    <rect width="504" height="204" fill="#F8FAFC" stroke="#E2E8F0" rx="8"/>
    <text x="18" y="30" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="15" font-weight="700" fill="#0F172A">Contract Churn</text>
    <text x="486" y="30" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#64748B">Interactive Cross-Filter</text>

    <text x="132" y="72" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="12" font-weight="600" fill="#0F172A">Month-to-month</text>
    <rect x="144" y="54" width="210" height="26" fill="#E11D48" rx="4"/>
    <text x="362" y="72" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="12" font-weight="700" fill="#0F172A">$120,847.10 <tspan fill="#E11D48">/ 42.71%</tspan></text>

    <text x="132" y="114" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="12" font-weight="600" fill="#0F172A">One year</text>
    <rect x="144" y="96" width="56" height="26" fill="#94A3B8" rx="4"/>
    <text x="208" y="114" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="12" font-weight="600" fill="#0F172A">$14,118.45 <tspan fill="#64748B">/ 11.27%</tspan></text>

    <text x="132" y="156" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="12" font-weight="600" fill="#0F172A">Two year</text>
    <rect x="144" y="138" width="16" height="26" fill="#94A3B8" rx="4"/>
    <text x="168" y="156" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="12" font-weight="600" fill="#0F172A">$4,165.30 <tspan fill="#64748B">/ 2.83%</tspan></text>

    <text x="18" y="188" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#64748B">86.9% of all lost MRR concentrated in Month-to-month contracts</text>
  </g>

  <!-- Right Chart Card: Payment Churn -->
  <g transform="translate(568, 236)">
    <rect width="504" height="204" fill="#F8FAFC" stroke="#E2E8F0" rx="8"/>
    <text x="18" y="30" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="15" font-weight="700" fill="#0F172A">Payment Churn</text>
    <text x="486" y="30" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#64748B">Top 20% Outreach Captures {top20_mrr} Lost MRR</text>

    <text x="158" y="66" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#0F172A">Electronic check</text>
    <rect x="170" y="50" width="196" height="22" fill="#E11D48" rx="4"/>
    <text x="374" y="66" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#0F172A">$84,288.75 <tspan fill="#E11D48">/ 45.29%</tspan></text>

    <text x="158" y="98" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#0F172A">Mailed check</text>
    <rect x="170" y="82" width="83" height="22" fill="#94A3B8" rx="4"/>
    <text x="261" y="98" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#0F172A">$16,803.60 <tspan fill="#64748B">/ 19.11%</tspan></text>

    <text x="158" y="130" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#0F172A">Bank transfer (auto)</text>
    <rect x="170" y="114" width="72" height="22" fill="#94A3B8" rx="4"/>
    <text x="250" y="130" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#0F172A">$20,091.90 <tspan fill="#64748B">/ 16.71%</tspan></text>

    <text x="158" y="162" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#0F172A">Credit card (auto)</text>
    <rect x="170" y="146" width="66" height="22" fill="#94A3B8" rx="4"/>
    <text x="244" y="162" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#0F172A">$17,946.60 <tspan fill="#64748B">/ 15.24%</tspan></text>

    <text x="18" y="188" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#64748B">Month-to-month x Electronic check drives 55.6% ($77.3K/mo) of total lost revenue</text>
  </g>

  <!-- Footer Callout -->
  <text x="48" y="474" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="12" font-weight="600" fill="#0F766E">+ Interactive Tenure Cliff, Service-Bundle Stickiness, 5-Fold CV Benchmark, Decile Lift, What-If ROI Simulator &amp; Campaign CSV Export</text>
</svg>
"""
    PREVIEW_SVG.write_text(svg, encoding="utf-8")


def main() -> None:
    df = pd.read_csv(INPUT_CSV)
    df["tenure_bucket"] = assign_tenure_bucket(df["tenure_months"])
    aggregates = build_aggregates(df)
    reasons = build_reason_aggregates(df)
    bundles = build_bundle_stickiness(df)
    diagnostics = json.loads(DIAGNOSTICS_JSON.read_text(encoding="utf-8"))
    watchlist = build_watchlist(df)

    html = (
        HTML_TEMPLATE
        .replace("__AGGREGATES_JSON__", json.dumps(aggregates))
        .replace("__REASONS_JSON__", json.dumps(reasons))
        .replace("__BUNDLES_JSON__", json.dumps(bundles))
        .replace("__DIAGNOSTICS_JSON__", json.dumps(diagnostics))
        .replace("__WATCHLIST_JSON__", json.dumps(watchlist))
    )
    OUTPUT_HTML.write_text(html, encoding="utf-8")
    write_preview_svg(diagnostics)
    print(
        f"Generated {OUTPUT_HTML} and {PREVIEW_SVG} with {len(aggregates)} segments, "
        f"{len(reasons)} reason slices, {len(bundles)} bundle slices, "
        f"and {len(watchlist)} high-risk accounts."
    )


if __name__ == "__main__":
    main()
