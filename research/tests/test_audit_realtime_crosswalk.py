import importlib.util
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

spec = importlib.util.spec_from_file_location("crosswalk", Path(__file__).parents[1] / "tools/audit_realtime_crosswalk.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class CrosswalkTest(unittest.TestCase):
    def make_feed(self, path, routes, stop_lat):
        with ZipFile(path, "w") as z:
            z.writestr("routes.txt", "route_id,route_short_name\n" + "".join(f"{r},{s}\n" for r, s in routes))
            z.writestr("stops.txt", f"stop_id,stop_lat,stop_lon\n1,{stop_lat},-75.2\n")
            z.writestr("trips.txt", "trip_id,route_id\n" + "".join(f"t{r},{r}\n" for r, _ in routes))
            z.writestr("stop_times.txt", "trip_id,stop_id\n" + "".join(f"t{r},1\n" for r, _ in routes))
            z.writestr("frequencies.txt", "trip_id\n" + "".join(f"t{r}\n" for r, _ in routes))
            z.writestr("calendar.txt", "service_id\ns\n")
            z.writestr("feed_info.txt", "feed_version\nv\n")

    def test_numeric_id_collision_and_combined_label(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d)/"a.zip", Path(d)/"b.zip"
            self.make_feed(a, [("2", "RUTA 11"), ("20", "RUTA 4/7")], 4.4)
            self.make_feed(b, [("11", "11"), ("7", "7"), ("2", "2")], 4.4)
            result = m.audit(a, b)
            self.assertEqual(result["exact_unique_label_matches"], 1)
            self.assertEqual(result["same_id_among_matched_labels"], 0)
            self.assertEqual(result["route_crosswalk"][0]["target_route_id"], "11")
            self.assertIsNone(result["route_crosswalk"][1]["target_route_id"])

    def test_duplicate_label_has_no_automatic_match(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d)/"a.zip", Path(d)/"b.zip"
            self.make_feed(a, [("1", "RUTA 7")], 4.4)
            self.make_feed(b, [("7", "7"), ("7b", "7")], 4.4)
            result = m.audit(a, b)
            self.assertEqual(result["exact_unique_label_matches"], 0)
            self.assertEqual(result["route_crosswalk"][0]["candidate_count"], 2)

    def test_stop_id_with_different_location_is_not_near(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d)/"a.zip", Path(d)/"b.zip"
            self.make_feed(a, [("1", "RUTA 1")], 4.4)
            self.make_feed(b, [("1", "1")], 4.41)
            result = m.audit(a, b)
            self.assertEqual(result["shared_stop_ids"], 1)
            self.assertEqual(result["shared_stop_ids_within_10m"], 0)
