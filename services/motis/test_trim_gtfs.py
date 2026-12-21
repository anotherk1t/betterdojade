import csv
import io
import tempfile
import unittest
import zipfile
from collections import defaultdict
from pathlib import Path

import trim_gtfs


class TrimGtfsTests(unittest.TestCase):
    def setUp(self):
        trips = {
            "longest": ("outside", "a", "b", "outside", "c", "d", "e"),
            "tie": ("a", "b", "outside", "c", "d"),
            "removed": ("a", "outside", "b"),
        }
        self.tables = {
            "stops.txt": (
                "stop_id,stop_lat,stop_lon,location_type,parent_station\n"
                "a,54.4,18.6,0,station\nb,54.4,18.6,0,\n"
                "c,54.4,18.6,0,\nd,54.4,18.6,0,\ne,54.4,18.6,0,\n"
                "outside,55,18.6,0,\nstation,55,18.6,1,\n"
            ),
            "routes.txt": "route_id,route_type\nkept_route,3\nremoved_route,3\n",
            "trips.txt": (
                "route_id,service_id,trip_id\n"
                "kept_route,weekday,longest\nkept_route,weekday,tie\nremoved_route,weekday,removed\n"
            ),
            "stop_times.txt": (
                "trip_id,stop_id,stop_sequence,arrival_time,departure_time,timepoint\n"
                + "".join(
                    f"{trip},{stop},{(i + 1) * 10},00:{i * 5:02}:00,00:{i * 5:02}:00,1\n"
                    for trip, stops in trips.items()
                    for i, stop in reversed(list(enumerate(stops)))
                )
            ),
        }

    def trim(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / "source.zip"
            dst = Path(directory) / "trimmed.zip"
            with zipfile.ZipFile(src, "w") as archive:
                for name, content in self.tables.items():
                    archive.writestr(name, content)
            trim_gtfs.main(src, dst)
            with zipfile.ZipFile(dst) as archive:
                return {
                    name: list(csv.DictReader(io.StringIO(archive.read(name).decode())))
                    for name in archive.namelist()
                }

    def test_selects_longest_contiguous_run_and_renumbers_stops(self):
        tables = self.trim()
        stops_by_trip = defaultdict(list)
        for row in tables["stop_times.txt"]:
            stops_by_trip[row["trip_id"]].append((row["stop_id"], row["stop_sequence"]))
        self.assertEqual(
            stops_by_trip,
            {"longest": [("c", "1"), ("d", "2"), ("e", "3")], "tie": [("a", "1"), ("b", "2")]},
        )
        self.assertEqual({row["trip_id"] for row in tables["trips.txt"]}, {"longest", "tie"})
        self.assertEqual({row["route_id"] for row in tables["routes.txt"]}, {"kept_route"})
        self.assertNotIn("frequencies.txt", tables)
        self.assertNotIn("transfers.txt", tables)

    def test_filters_frequencies_and_shifts_service_at_the_new_first_stop(self):
        self.tables["frequencies.txt"] = (
            "trip_id,start_time,end_time,headway_secs,exact_times\n"
            "longest,23:50:00,24:50:00,600,1\n"
            "longest,24:50:00,25:50:00,900,0\n"
            "tie,8:00:00,9:00:00,1200,0\n"
            "removed,08:00:00,09:00:00,600,0\n"
        )
        self.tables["stop_times.txt"] = self.tables["stop_times.txt"].replace(
            "longest,c,50,00:20:00,00:20:00,1", "longest,c,50,00:19:00,00:20:00,1"
        )
        rows = self.trim()["frequencies.txt"]
        self.assertEqual(
            [(row["trip_id"], row["start_time"], row["end_time"], row["headway_secs"], row["exact_times"])
             for row in rows],
            [
                ("longest", "24:10:00", "25:10:00", "600", "1"),
                ("longest", "25:10:00", "26:10:00", "900", "0"),
                ("tie", "8:00:00", "9:00:00", "1200", "0"),
            ],
        )

    def test_filters_each_transfer_reference_and_preserves_optional_empty_ids(self):
        self.tables["transfers.txt"] = (
            "from_stop_id,to_stop_id,from_route_id,to_route_id,from_trip_id,to_trip_id,"
            "transfer_type,min_transfer_time\n"
            "station,b,,,,,2,90\n"
            "a,b,kept_route,kept_route,,,0,\n"
            "e,a,,,longest,tie,1,\n"
            ",,,,longest,tie,4,\n"
            "outside,b,,,,,0,\n"
            "a,outside,,,,,0,\n"
            "a,b,removed_route,,,,0,\n"
            "a,b,,removed_route,,,0,\n"
            "a,b,,,removed,,0,\n"
            "a,b,,,,removed,0,\n"
        )
        rows = self.trim()["transfers.txt"]
        expected = list(csv.DictReader(io.StringIO(
            "from_stop_id,to_stop_id,from_route_id,to_route_id,from_trip_id,to_trip_id,"
            "transfer_type,min_transfer_time\n"
            "station,b,,,,,2,90\n"
            "a,b,kept_route,kept_route,,,0,\n"
            "e,a,,,longest,tie,1,\n"
            ",,,,longest,tie,4,\n"
        )))
        self.assertEqual(rows, expected)

    def test_omits_optional_tables_when_every_row_is_removed(self):
        self.tables["frequencies.txt"] = (
            "trip_id,start_time,end_time,headway_secs\nremoved,08:00:00,09:00:00,600\n"
        )
        self.tables["transfers.txt"] = "from_stop_id,to_stop_id,transfer_type\na,outside,0\n"
        tables = self.trim()
        self.assertNotIn("frequencies.txt", tables)
        self.assertNotIn("transfers.txt", tables)

    def test_fails_when_the_new_frequency_start_has_no_time(self):
        self.tables["frequencies.txt"] = (
            "trip_id,start_time,end_time,headway_secs\nlongest,08:00:00,09:00:00,600\n"
        )
        self.tables["stop_times.txt"] = self.tables["stop_times.txt"].replace(
            "longest,c,50,00:20:00,00:20:00,1", "longest,c,50,,,0"
        )
        with self.assertRaisesRegex(ValueError, "Cannot shift frequencies for trip longest"):
            self.trim()


if __name__ == "__main__":
    unittest.main()
