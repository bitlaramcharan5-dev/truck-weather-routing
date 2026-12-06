from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from . import geo, risk, service


class RiskTests(SimpleTestCase):
    def test_wind_bands(self):
        self.assertEqual([risk.wind_level(v) for v in (10, 25, 34.9, 35, 44.9, 45, 54.9, 55)], [0, 1, 1, 2, 2, 3, 3, 4])

    def test_rain_bands(self):
        self.assertEqual([risk.rain_level(v) for v in (0.05, 0.10, 0.25, 0.50, 1.00, 1.01)], [0, 1, 2, 3, 3, 4])

    def test_snow_bands(self):
        self.assertEqual([risk.snow_level(v) for v in (0.2, 0.5, 1.0, 2.0, 3.0, 3.1)], [0, 1, 2, 3, 3, 4])

    def test_load_rules(self):
        self.assertEqual(risk.checkpoint_risk(56, 0, 0, 1000)[0], risk.NO_TRAVEL)
        self.assertEqual(risk.checkpoint_risk(50, 0, 0, 30001)[0], risk.NO_TRAVEL)
        self.assertEqual(risk.checkpoint_risk(50, 0, 0, 30000)[0], risk.SEVERE)
        self.assertEqual(risk.checkpoint_risk(40, 0, 0, 40001)[0], risk.SEVERE)
        self.assertEqual(risk.checkpoint_risk(40, 0, 0, 40000)[0], risk.HIGH)

    def test_worst_condition_wins(self):
        self.assertEqual(risk.checkpoint_risk(5, 0.3, 0.6, 1000)[0], risk.HIGH)


class GeoTests(SimpleTestCase):
    def test_interval_rule(self):
        self.assertEqual([geo.sample_interval_mi(d) for d in (50, 100, 101, 500, 501)], [10, 10, 25, 25, 50])

    def test_checkpoints_cover_route(self):
        coords = [(40.0, -100.0 + i * 0.1) for i in range(400)]  # about 2,100 mi east-west
        cps, total = geo.checkpoints(coords, geo.cumulative_miles(coords)[-1])
        self.assertEqual(cps[0][0], 0.0)
        self.assertAlmostEqual(cps[-1][0], total)
        gaps = [b[0] - a[0] for a, b in zip(cps, cps[1:])]
        self.assertTrue(all(g <= 50 + 1e-6 for g in gaps))


def route(id_, severe, high, avg, hours, no_travel=False):
    return {"id": id_, "severe_miles": severe, "high_miles": high, "avg_risk": avg, "duration_h": hours, "has_no_travel": no_travel}


class RecommendationTests(SimpleTestCase):
    def test_fewest_severe_wins_over_speed(self):
        self.assertEqual(service.pick_best([route(0, 10, 0, 0.1, 5), route(1, 0, 90, 1.5, 9)]), 1)

    def test_high_miles_break_severe_ties(self):
        self.assertEqual(service.pick_best([route(0, 0, 40, 0.5, 5), route(1, 0, 20, 0.9, 7)]), 1)

    def test_avg_then_time(self):
        self.assertEqual(service.pick_best([route(0, 0, 0, 0.4, 5), route(1, 0, 0, 0.2, 9)]), 1)
        self.assertEqual(service.pick_best([route(0, 0, 0, 0.2, 9), route(1, 0, 0, 0.2, 5)]), 1)

    def test_no_travel_route_loses(self):
        self.assertEqual(service.pick_best([route(0, 0, 0, 0.0, 4, no_travel=True), route(1, 5, 5, 1.0, 8)]), 1)
