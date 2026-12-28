"""Targeted checks against the local private evidence. No database writes."""
import unittest
from datetime import date, timedelta
from decimal import Decimal
from collections import Counter, defaultdict

from sqlalchemy.orm import Session


class LocalForecastEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import local_backend as local
        if not (local.HOME / "base_uom_evidence.csv").is_file():
            raise unittest.SkipTest("Local unit evidence is unavailable")
        local.prepare(None)
        from api.active_forecast import evidence
        from api.forecast_context import unit_mapping
        from sqlalchemy import create_engine
        cls.rows, cls.products, cls.weeks, cls.metrics, cls.shares = evidence()
        cls.raw = (local.HOME / "base_uom_evidence.csv").read_bytes()
        cls.units = unit_mapping(cls.raw, cls.products)
        cls.engine = create_engine("sqlite://", creator=local.readonly_connection)
        cls.addClassCleanup(cls.engine.dispose)

    def test_cohort_units_and_duplicate_guards(self):
        from api.forecast_context import unit_mapping
        self.assertEqual(len(self.products), 758)
        self.assertEqual(sum(bool(code) for code in self.units.values()), 691)
        with self.assertRaises(ValueError):
            unit_mapping(self.raw + b"\n" + self.raw.splitlines()[1], self.products)
        with self.assertRaises(ValueError):
            unit_mapping(self.raw, dict(list(self.products.items())[1:]))

    def test_observed_coverage_and_category_ambiguity(self):
        from api.forecast_context import observed
        with Session(self.engine) as db:
            summary = observed(db, self.products, "All Regions", False)
            self.assertEqual(summary["observedProducts"], 758)
            self.assertFalse(summary["missing"])
            self.assertEqual(summary["history"], [])
            result = observed(db, {next(iter(self.products))}, "All Regions", True)
            self.assertEqual(len(result["history"]), 53)
            self.assertEqual([w["period"] for w in result["history"] if w["historical"] is None],
                             result["missing"])
            categories = {}
            for sku, label in db.connection().exec_driver_sql(
                "SELECT DISTINCT product_id, subcategory FROM sales_fact "
                "WHERE forecast_eligible=1 AND invoice_date BETWEEN '2025-01-01' AND '2025-12-31'"
            ):
                categories.setdefault(sku, set()).add(label)
            from api.forecast_context import classify_sales
            rows = [(sku, label) for sku, labels in categories.items() for label in labels]
            classified = classify_sales(rows)
            self.assertEqual(classify_sales(rows + rows), classified)
            self.assertEqual(Counter(item["status"] for item in classified.values()),
                             {"Provisional": 697, "Unclassified": 50, "Conflicting": 11})
            self.assertEqual(categories.keys(), self.products.keys())
            self.assertEqual(sum(len(v) > 1 for v in categories.values()), 11)
            self.assertEqual(sum(v == {"Unclassified"} for v in categories.values()), 50)

    def test_selection_and_final_fit(self):
        from api.active_forecast import model_assignment_counts
        counts = model_assignment_counts(self.products)
        self.assertEqual(counts["selected"], {"SARIMA": 661, "EXPONENTIAL_SMOOTHING": 97})
        self.assertEqual(counts["final"], {"SARIMA": 651, "EXPONENTIAL_SMOOTHING": 107})
        self.assertEqual(counts["fallbacks"], 10)
        self.assertEqual(sum(not m["SARIMA_MAPE"] and not m["ES_MAPE"]
                             for m in self.metrics.values()), 3)

    def test_calendar_and_rounded_example(self):
        self.assertEqual(self.weeks, [(date(2026, 1, 4) + timedelta(weeks=i)).isoformat()
                                      for i in range(52)])
        self.assertEqual(len(self.rows), 758 * 52)
        totals = defaultdict(Decimal)
        for row in self.rows:
            sku = row["Product_ID"]
            week = row["Forecast_Week"]
            for region, share in {"All Regions": Decimal(1), **self.shares.get(sku, {})}.items():
                for length in (10, 7, 4):
                    totals[sku, week[:length], region] += Decimal(row["Forecast_Qty"]) * share
        self.assertNotIn(Decimal(329), totals.values())
        candidates = [key for key, value in totals.items() if round(value) == 329]
        self.assertEqual(sorted(len(key[1]) for key in candidates), [7, 7, 10])
        self.assertTrue(all(self.units[key[0]] == "KIT" for key in candidates))


if __name__ == "__main__":
    unittest.main()
