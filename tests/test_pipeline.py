import json
import sqlite3
import unittest
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
SCORED_CSV = BASE_DIR / "data" / "processed" / "customers_scored.csv"
DB_PATH = BASE_DIR / "data" / "processed" / "churn.db"
DIAGNOSTICS_JSON = BASE_DIR / "data" / "processed" / "model_diagnostics.json"
DASHBOARD_HTML = BASE_DIR / "dashboard.html"
PREVIEW_SVG = BASE_DIR / "assets" / "dashboard_preview.svg"


class TestChurnPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.df = pd.read_csv(SCORED_CSV)
        cls.diagnostics = json.loads(DIAGNOSTICS_JSON.read_text(encoding="utf-8"))

    def test_row_count_uniqueness_and_no_missing_charges(self) -> None:
        self.assertEqual(len(self.df), 7043)
        self.assertEqual(int(self.df["customer_id"].duplicated().sum()), 0)
        self.assertEqual(int(self.df["total_charges"].isna().sum()), 0)
        self.assertEqual(int(self.df["monthly_charges"].isna().sum()), 0)

    def test_probabilities_and_tiers(self) -> None:
        probs = self.df["churn_risk_prob"]
        self.assertTrue((probs >= 0.0).all() and (probs <= 1.0).all())
        self.assertSetEqual(set(self.df["churn_risk_tier"].unique()), {"Low", "Medium", "High"})

    def test_sqlite_indexes_and_analytical_views(self) -> None:
        with sqlite3.connect(DB_PATH) as conn:
            for tbl in ["customers_scored", "dim_customers", "fact_subscriptions", "fact_risk_scores"]:
                count = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                self.assertEqual(count, len(self.df))

            indexes = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'index'"
                ).fetchall()
            }
            self.assertTrue(
                {
                    "idx_customers_pk",
                    "idx_customers_churn_segment",
                    "idx_scored_pk",
                    "idx_scored_active_risk",
                }.issubset(indexes)
            )

            kpi_row = conn.execute(
                "SELECT total_customers, churn_rate_pct, active_high_risk_users FROM vw_executive_kpis"
            ).fetchone()
            self.assertEqual(kpi_row[0], 7043)
            self.assertAlmostEqual(kpi_row[1], 26.54, places=2)
            self.assertEqual(kpi_row[2], self.diagnostics["summary"]["active_high_risk_users"])

            top_leakage = conn.execute(
                "SELECT contract, payment_method, share_of_lost_mrr_pct FROM vw_segment_leakage WHERE leakage_rank = 1"
            ).fetchone()
            self.assertEqual(top_leakage[0], "Month-to-month")
            self.assertEqual(top_leakage[1], "Electronic check")
            self.assertGreater(top_leakage[2], 50.0)

            watchlist_count = conn.execute("SELECT COUNT(*) FROM vw_priority_watchlist").fetchone()[0]
            self.assertEqual(watchlist_count, self.diagnostics["summary"]["active_high_risk_users"])

    def test_model_benchmark_and_decile_lift(self) -> None:
        benchmark = self.diagnostics["model_benchmark"]
        self.assertEqual(len(benchmark), 3)
        for m in benchmark:
            self.assertGreater(m["roc_auc"], 0.84)
            self.assertGreater(m["pr_auc"], 0.64)

        deciles = self.diagnostics["decile_lift"]
        self.assertEqual(len(deciles), 10)
        self.assertGreater(deciles[0]["lift"], 2.5)
        self.assertGreater(deciles[1]["cum_rev_captured_pct"], 50.0)
        self.assertAlmostEqual(deciles[-1]["cum_rev_captured_pct"], 100.0, places=1)

    def test_dashboard_hydration_and_controls(self) -> None:
        self.assertTrue(DASHBOARD_HTML.exists())
        html = DASHBOARD_HTML.read_text(encoding="utf-8")
        for placeholder in [
            "__AGGREGATES_JSON__",
            "__REASONS_JSON__",
            "__BUNDLES_JSON__",
            "__DIAGNOSTICS_JSON__",
            "__WATCHLIST_JSON__",
        ]:
            self.assertNotIn(placeholder, html)
        self.assertIn("playbook-filter", html)
        self.assertIn("lift-chart", html)
        self.assertIn("benchmark-body", html)

        # Verify leakage-free feature guard & README SVG preview
        or_features = {item["feature"] for item in self.diagnostics["top_odds_ratios"]}
        self.assertNotIn("cltv", or_features)
        self.assertNotIn("total_charges", or_features)
        self.assertTrue(PREVIEW_SVG.exists())
        self.assertIn("<svg", PREVIEW_SVG.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
