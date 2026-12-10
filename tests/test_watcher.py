import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ypp_watcher as w  # noqa: E402

THRESHOLDS = json.loads((ROOT / "thresholds.json").read_text())


def tier(tier_id, on):
    return next(t for t in w.active_tiers(THRESHOLDS, on) if t["id"] == tier_id)


class ThresholdDates(unittest.TestCase):
    def test_current_rules_before_feb_2027(self):
        t = tier("ad_revenue", date(2027, 1, 31))
        self.assertEqual((t["watch_hours_365d"], t["shorts_views_90d"]), (4000, 10_000_000))

    def test_new_rules_from_feb_2027(self):
        t = tier("ad_revenue", date(2027, 2, 1))
        self.assertEqual((t["watch_hours_365d"], t["shorts_views_90d"]), (8000, 20_000_000))

    def test_upcoming_change_listed(self):
        changes = w.upcoming_changes(THRESHOLDS, date(2026, 12, 10))
        self.assertEqual([c["effective_from"] for c in changes], ["2027-02-01"])


class Eligibility(unittest.TestCase):
    def test_one_route_is_enough(self):
        s = w.Stats(subscribers=1200, public_uploads_90d=5, watch_hours_365d=4100, shorts_views_90d=0)
        self.assertTrue(w.evaluate(tier("ad_revenue", date(2026, 12, 10)), s)["eligible"])

    def test_same_stats_fail_after_rule_change(self):
        s = w.Stats(subscribers=1200, public_uploads_90d=5, watch_hours_365d=4100, shorts_views_90d=0)
        self.assertFalse(w.evaluate(tier("ad_revenue", date(2027, 2, 1)), s)["eligible"])

    def test_fan_funding_needs_uploads(self):
        s = w.Stats(subscribers=600, public_uploads_90d=2, watch_hours_365d=3500, shorts_views_90d=0)
        self.assertFalse(w.evaluate(tier("fan_funding", date(2026, 12, 10)), s)["eligible"])

    def test_missing_data_is_unknown(self):
        s = w.Stats(subscribers=1200, public_uploads_90d=5)
        self.assertIsNone(w.evaluate(tier("ad_revenue", date(2026, 12, 10)), s)["eligible"])


if __name__ == "__main__":
    unittest.main()
