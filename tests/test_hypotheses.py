"""Controlled unit-test fixtures only; never loaded as market observations."""
from datetime import datetime, timedelta, timezone
import unittest
from mpi.data import Bar
from mpi.hypotheses import freeze_predictions, label_event, summarize, bar_extremes, VERSION


class IntradayTests(unittest.TestCase):
    def setUp(self):
        # 15:50 ET in January; 10 one-minute timestamps through the standard endpoint.
        self.start=datetime(2026,1,5,20,50,tzinfo=timezone.utc)
        self.series=[{"time":self.start+timedelta(minutes=i),"segment":1,
                      "close":100+i,"low":99+i,"high":102+i} for i in range(10)]
        self.pulse={"detected_at":(self.start+timedelta(minutes=1,seconds=1)).isoformat(),
                    "hypotheses":{"version":VERSION,"directions":{"continuation":1,"reversal":-1,"raw_momentum":-1}}}

    def test_frozen_prefix_and_flat_baseline(self):
        bars=[Bar(self.start+timedelta(minutes=i),p,1) for i,p in enumerate([100,99,100])]
        first=freeze_predictions(bars,1,2)
        self.assertIsNone(first["directions"]["raw_momentum"])
        self.assertEqual(first, freeze_predictions((bars+[Bar(self.start+timedelta(minutes=3),1,1)])[:3],1,2))
        self.assertEqual(first["directions"]["reversal"],-1)

    def test_direction_and_extent_no_reference_bar_extrema(self):
        self.series[1]["high"]=10000
        label=label_event(self.series,0,self.pulse)
        five=label["labels"]["5"]
        self.assertEqual(five["actual_direction"],1)
        self.assertEqual(five["exit_price"],106)
        self.assertEqual(five["range"]["high_price"],108)
        self.assertEqual(five["range"]["low_price"],101)
        self.assertEqual(label["labels"]["close"]["exit_price"],109)
        self.assertIsNone(label["labels"]["15"])

    def test_missing_invalid_ranges_and_gaps(self):
        self.series[4]["high"]=None
        label=label_event(self.series,0,self.pulse)
        self.assertIsNotNone(label["labels"]["5"])
        self.assertIsNone(label["labels"]["5"]["range"])
        for bar in self.series[4:]: bar["segment"]=2
        self.assertIsNone(label_event(self.series,0,self.pulse)["labels"]["close"])
        self.assertEqual(bar_extremes({"l":120,"h":90},100),(None,None))

    def test_late_and_unregistered_not_scored(self):
        late={**self.pulse,"detected_at":(self.start+timedelta(minutes=2)).isoformat()}
        self.assertEqual(label_event(self.series,0,late)["status"],"late_or_uncertain_detection")
        unregistered=label_event(self.series,0,{})
        self.assertEqual(unregistered["status"],"not_registered")
        report=summarize([{"intraday":unregistered}])
        self.assertEqual(report["status"],"insufficient_evidence")
        self.assertEqual(report["unregistered_events"],1)

    def test_matched_comparison_excludes_abstention_and_flats(self):
        valid=label_event(self.series,0,self.pulse)
        abstained={**valid,"directions":{**valid["directions"],"raw_momentum":None}}
        flat={**valid,"labels":{**valid["labels"],"5":{**valid["labels"]["5"],"actual_direction":0}}}
        report=summarize([{"intraday":e} for e in (valid,abstained,flat)])
        h=report["summary"][0]
        self.assertEqual((h["labeled"],h["matched"],h["unmatched_decisive"],h["flat_outcomes"]),(3,1,1,1))
        self.assertEqual(h["models"]["continuation"]["accuracy"],1)
        self.assertEqual(h["models"]["raw_momentum"]["accuracy"],0)
        self.assertEqual(h["range_samples"],3)

    def test_no_crossing_standard_session(self):
        self.series.extend([{"time":self.start+timedelta(minutes=i),"segment":1,"close":110,
                             "low":109,"high":111} for i in range(10,20)])
        result=label_event(self.series,0,self.pulse)
        self.assertIsNone(result["labels"]["15"])
        self.assertEqual(result["labels"]["close"]["exit_price"],109)
