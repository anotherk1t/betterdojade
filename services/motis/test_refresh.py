import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from subprocess import CalledProcessError
from unittest.mock import patch

import refresh


class RefreshTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "data"
        self.data.mkdir()
        (self.data / "tricity.osm.pbf").touch()
        (self.root / "config.yml").touch()
        for folder in ("gtfs", "motis-data"):
            (self.data / folder).mkdir()
            (self.data / folder / "old").touch()

    def test_calendar_exceptions_and_feed_expiry(self):
        path = self.root / "feed.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for table in ("trips", "routes", "stops", "stop_times"):
                archive.writestr(table + ".txt", "id\n1\n")
            archive.writestr("calendar_dates.txt", "date,exception_type\n20261217,1\n20261220,1\n20261224,2\n")
            archive.writestr("feed_info.txt", "feed_end_date\n20261219\n")
        self.assertEqual(refresh.validate(path, date(2026, 12, 17))["end"], "20261219")
        with self.assertRaises(ValueError):
            refresh.validate(path, date(2026, 12, 20))

    def test_missing_tables(self):
        path = self.root / "feed.zip"
        with zipfile.ZipFile(path, "w"):
            pass
        with self.assertRaises(ValueError):
            refresh.validate(path, date.today())

    def stage(self, stage):
        (stage / "data" / "gtfs").mkdir(parents=True)
        (stage / "data" / "gtfs" / "new").touch()

    def import_data(self, command, cwd, check):
        directory = cwd / "data" / "motis-data"
        directory.mkdir()
        for name in ("config.yml", "matches.bin", "tt.bin"):
            (directory / name).write_bytes(b"fixture")

    def test_failed_import_leaves_previous_data(self):
        with patch.object(refresh, "prepare", self.stage), patch.object(
            refresh.subprocess, "run", side_effect=CalledProcessError(1, ["motis"])
        ), self.assertRaises(CalledProcessError):
            refresh.refresh("motis", self.root)
        for folder in ("gtfs", "motis-data"):
            self.assertTrue((self.data / folder / "old").exists())

    def test_successful_swap_keeps_backup(self):
        with patch.object(refresh, "prepare", self.stage), patch.object(refresh.subprocess, "run", self.import_data):
            refresh.refresh("motis", self.root)
        self.assertTrue((self.data / "gtfs" / "new").exists())
        self.assertTrue((self.data / "motis-data" / "tt.bin").exists())
        backup, = self.data.glob("previous-*")
        for folder in ("gtfs", "motis-data"):
            self.assertTrue((backup / folder / "old").exists())

    def test_failed_second_move_restores_both_folders(self):
        rename = Path.rename

        def fail_second_move(src, dst):
            if dst == self.data / "motis-data" and not src.parent.name.startswith("previous-"):
                raise PermissionError
            return rename(src, dst)

        with patch.object(refresh, "prepare", self.stage), patch.object(
            refresh.subprocess, "run", self.import_data
        ), patch.object(Path, "rename", fail_second_move), self.assertRaises(PermissionError):
            refresh.refresh("motis", self.root)
        for folder in ("gtfs", "motis-data"):
            self.assertTrue((self.data / folder / "old").exists())
