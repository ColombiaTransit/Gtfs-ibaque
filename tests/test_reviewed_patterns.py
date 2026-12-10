import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from reviewed_patterns import apply_reviewed_patterns, provisional_direction_correction
from test_build_gtfs import source

class ReviewTests(unittest.TestCase):
    def fixture(self):
        data=source()
        data["stops.txt"][0].update(stop_lat="4.4",stop_lon="-75.2")
        data["stops.txt"][1].update(stop_lat="4.41",stop_lon="-75.21")
        patch={"trip_id":"SRC_0","expected_shape_id":"SH1","expected_stop_ids":["1","2"],
               "approved":True,"source_url":"https://example.org/map","review_note":"synthetic fixture",
               "shape_lon_lat":[[-75.2,4.4],[-75.21,4.41]],
               "stop_times":[{"stop_id":"1","arrival_time":"00:00:00","departure_time":"00:00:00"},
                             {"stop_id":"2","arrival_time":"00:08:00","departure_time":"00:08:00"}]}
        return data,{"source_sha256":"test","patterns":[patch]}
    def test_apply_and_preserve_original(self):
        data,review=self.fixture()
        before=copy.deepcopy(data)
        out,applied=apply_reviewed_patterns(data,review,"test")
        self.assertEqual(data,before)
        self.assertEqual(out["trips.txt"][0]["shape_id"],"CT_IBG_REVIEW_SRC_0")
        self.assertEqual(len(applied),1)
    def test_wrong_order_rejected(self):
        data,review=self.fixture()
        rows=review["patterns"][0]["stop_times"]
        rows[0]["stop_id"],rows[1]["stop_id"]=rows[1]["stop_id"],rows[0]["stop_id"]
        with self.assertRaisesRegex(ValueError,"order"):
            apply_reviewed_patterns(data,review,"test")
    def test_bad_provenance(self):
        data,review=self.fixture()
        review["patterns"][0]["approved"]=False
        with self.assertRaises(ValueError):
            apply_reviewed_patterns(data,review,"test")
    def test_source_sequence_mismatch(self):
        data,review=self.fixture()
        review["patterns"][0]["expected_stop_ids"]=["2","1"]
        with self.assertRaisesRegex(ValueError,"sequence"):
            apply_reviewed_patterns(data,review,"test")
    def test_route8_direction(self):
        data=source(4)
        data["routes.txt"][0]["route_short_name"]="RUTA 8"
        for t,tid,direction in zip(data["trips.txt"],["TRIP_R9","TRIP_R10","TRIP_R11","TRIP_R12"],["0","1","1","1"]):
            t.update(trip_id=tid,direction_id=direction)
        out,report=provisional_direction_correction(data)
        self.assertEqual([t["direction_id"] for t in out["trips.txt"]],["0","1","0","1"])
        self.assertEqual(data["trips.txt"][2]["direction_id"],"1")
        self.assertEqual(len(report),1)
