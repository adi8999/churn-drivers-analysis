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


class TestChurnPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.df = pd.read_csv(SCORED_CSV)
        cls.diagnostics = json.loads(DIAGNOSTICS_JSON.read_text(encoding="utf-8"))

    def test_row_count_and_no_missing_charges(self) -> None:
        self.assertEqual(len(self.df), 7043)
        self.assertEqual(int(self.df["total_charges"].isna().sum()), 0)
        self.assertEqual(int(self.df["monthly_charges"].isna().sum()), 0)

    def test_probabilities_and_tiers(self) -> None:
        probs = self.df["churn_risk_prob"]
        self.assertTrue((probs >= 0.0).all() and (probs <= 1.0).all())
        self.assertSetEqual(set(self.df["churn_risk_tier"].unique()), {"Low", "Medium", "High"})

    def test_sqlite_matches_csv(self) -> None:
        with sqlite3.connect(DB_PATH) as conn:
            db_count = conn.execute("SELECT COUNT(*) FROM customers_scored").fetchone()[0]
        self.assertEqual(db_count, len(self.df))

    def test_diagnostics_and_dashboard_present(self) -> None:
        cv = self.diagnostics["cv_metrics"]
        self.assertGreater(cv["roc_auc"], 0.80)
        self.assertGreater(cv["pr_auc"], 0.60)
        self.assertTrue(DASHBOARD_HTML.exists())
        html = DASHBOARD_HTML.read_text(encoding="utf-8")
        self.assertNotIn("__AGGREGATES_JSON__", html)
        self.assertNotIn("__DIAGNOSTICS_JSON__", html)


if __name__ == "__main__":
    unittest.main()
