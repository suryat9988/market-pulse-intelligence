from datetime import datetime, timedelta, timezone
import unittest
from mpi.data import Bar, from_csv, validate
from mpi.engine import Config, analyze, features, detect_pulses, causal_filter, outcome


def fixture_bars(count=390):
    """Controlled unit-test inputs only, never offered as market data."""
    start = datetime(2026, 1, 5, 14, 30, tzinfo=timezone.utc)
    price = 100.
    bars = []
    from math import exp
    for i in range(count):
        price *= exp(.0015 if 50 <= i < 75 else .0001 * (-1 if i % 2 else 1))
        bars.append(Bar(start+timedelta(minutes=i), price, 7000.))
    return bars


class EngineTests(unittest.TestCase):

    def test_filter(self):
        self.assertEqual(causal_filter([1., 2., 3.], 1), [1., 2., 3.])
        result = causal_filter([1., 1., 1.], 3)
        self.assertEqual(result[:2], [None, None])
        self.assertAlmostEqual(result[2], 1.)

    def test_prefix_causality(self):
        bars = fixture_bars()
        cfg = Config()
        full = features(bars, cfg)
        prefix = features(bars[:153], cfg)
        self.assertEqual(prefix, full[:153])
        self.assertEqual(detect_pulses(prefix, cfg), [e for e in detect_pulses(full, cfg) if e["index"] < 153])

    def test_detection_once_and_confirmation(self):
        values = [0, 2, 2.5, 3, 4, 0, -2, -3, -4]
        rows = [{"score":v, "signal_bps":v, "time":str(i),"relative_volume":1.} for i,v in enumerate(values)]
        events = detect_pulses(rows, Config(confirmation=3))
        self.assertEqual([e["index"] for e in events], [3,8])
        self.assertEqual([e["direction"] for e in events],[1,-1])
        self.assertEqual(events[0]["shape"],"expanding")

    def test_next_bar_entry(self):
        bars = fixture_bars(count=120)
        from math import log
        self.assertAlmostEqual(outcome(bars, 10, 1, 5, 2), (log(bars[16].close)-log(bars[11].close))*10000-2)
        self.assertIsNone(outcome(bars, 118, -1, 5, 2))

    def test_flat_prices(self):
        bars = [Bar(b.timestamp,100,0) for b in fixture_bars(count=120)]
        analysis = analyze(bars)
        self.assertEqual(analysis["events"],[])
        self.assertEqual(analysis["study"][0]["pulse"]["n"],0)
        self.assertIsNone(analysis["study"][0]["pulse"]["mean_net_bps"])

    def test_csv_validation(self):
        bars = from_csv("timestamp,close,volume\n2026-01-05T14:30:00Z,100,12\n2026-01-05T14:31:00Z,101,17")
        self.assertEqual(len(bars),2)
        with self.assertRaises(ValueError): from_csv("timestamp,close,volume\n2026-01-05T14:30:00Z,NaN,12\n2026-01-05T14:31:00Z,101,17")
        with self.assertRaises(ValueError): validate([bars[0],Bar(bars[0].timestamp+timedelta(minutes=2),100,1)])
        with self.assertRaises(ValueError): from_csv("timestamp,close,volume\n2026-01-05T14:30:00,100,12\n2026-01-05T14:31:00,101,17")

    def test_config_validation(self):
        for config in ({"span":0},{"threshold":float("nan")},{"lookback":1},{"confirmation":1},{"cost_bps":-1}):
            with self.subTest(config=config), self.assertRaises(ValueError): Config(**config)

    def test_study(self):
        data = analyze(fixture_bars())
        self.assertTrue(data["events"])
        for stats in data["study"]:
            n = stats["pulse"]["n"]
            self.assertLessEqual(n,len(data["events"]))
            self.assertEqual(n,sum(s["n"] for s in stats["by_shape"].values()))


if __name__ == "__main__":
    unittest.main()
