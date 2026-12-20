"""Run the original scripts in a disposable directory with offline API data."""
import runpy
import sqlite3
import sys
import unittest
from contextlib import chdir, closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import requests
import yaml

import eco_indicator

ROOT = Path(__file__).resolve().parents[1]


def rates(start, price):
    return {"results": [{
        "valid_from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "valid_to": (start + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "value_inc_vat": price,
    }]}


class ScriptTests(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load((ROOT / "config.yaml.default").read_text())
        self.start = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(folder))
        self.get = self.enterContext(patch("requests.get"))
        self.sleep = self.enterContext(patch("time.sleep"))

    def script(self, name, *args):
        Path("config.yaml").write_text(yaml.safe_dump(self.config, sort_keys=False))
        # Both entry points change directory to sys.path[0].
        with patch.object(sys, "path", [str(Path.cwd()), *sys.path]), \
                patch.object(sys, "argv", [name, *args]):
            runpy.run_path(str(ROOT / name))

    def fetch(self, mode, *payloads):
        self.config["Mode"] = mode
        self.get.side_effect = [
            Mock(status_code=200, **{"json.return_value": data}) for data in payloads
        ]
        self.script("store_data.py")

    def rows(self):
        with closing(sqlite3.connect("eco_indicator.sqlite")) as db:
            return db.execute("SELECT * FROM eco ORDER BY valid_from").fetchall()

    def test_import_and_export_currently_overwrite_each_other(self):
        self.fetch("agile_import", rates(self.start, -1.25))
        self.assertEqual(self.rows()[0][1], -1.25)
        self.fetch("agile_export", rates(self.start, 12.5))
        self.assertIn("OUTGOING", self.get.call_args.args[0])
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0][1:], (12.5, None, None))

    def test_tracker_combines_electricity_and_gas(self):
        self.fetch("tracker", rates(self.start, 24.1), rates(self.start, 6.2))
        self.assertIn("gas-tariffs", self.get.call_args.args[0])
        self.assertEqual(self.rows()[0][1:], (24.1, None, 6.2))
        with patch.object(eco_indicator, "update_inky_tracker") as render:
            self.script("update_display.py")
            render.assert_called_once_with(self.config, self.rows(), False)

    def test_carbon_national_and_regional(self):
        forecast = [
            {"from": (self.start + timedelta(minutes=30*i)).strftime("%Y-%m-%dT%H:%MZ"),
             "intensity": {"forecast": 100+i, "actual": 200}}
            for i in range(48)
        ]
        self.config["DNORegion"] = "Z"
        self.fetch("carbon", {"data": forecast})
        self.assertEqual(len(self.rows()), 48)
        self.assertEqual(self.rows()[0][2], 100)
        self.config["DNORegion"] = "B"
        forecast[0]["intensity"]["forecast"] = 50
        self.fetch("carbon", {"data": {"data": forecast}})
        self.assertIn("regionid/9", self.get.call_args.args[0])
        self.assertEqual(len(self.rows()), 48)
        self.assertEqual(self.rows()[0][2], 50)

    def test_pruning_and_display_filter(self):
        for days in (5, 1, 0):
            self.fetch("agile_import", rates(self.start - timedelta(days=days), 14.2))
        self.assertEqual(len(self.rows()), 2)
        with patch.object(eco_indicator, "update_inky") as render:
            self.script("update_display.py")
            render.assert_called_once_with(self.config, self.rows()[-1:], False)

    def test_demo_still_requires_database(self):
        with self.assertRaisesRegex(SystemExit, "Database not found"):
            self.script("update_display.py", "--demo")

    def test_mode_change_without_matching_data(self):
        self.fetch("agile_import", rates(self.start, 30))
        self.config["Mode"] = "carbon"
        # SystemExit leaves the connection open. Close it before Windows removes the file.
        with closing(sqlite3.connect("eco_indicator.sqlite")) as db:
            with patch("sqlite3.connect", return_value=db):
                with self.assertRaisesRegex(SystemExit, "No data found"):
                    self.script("update_display.py")

    def test_timeout_then_success(self):
        self.config["Mode"] = "agile_import"
        response = Mock(status_code=200)
        response.json.return_value = rates(self.start, 12)
        self.get.side_effect = [requests.Timeout(), response]
        self.script("store_data.py")
        self.sleep.assert_called_once_with(1)
        self.assertEqual(self.rows()[0][1], 12)

    def test_clear_uses_selected_config(self):
        with patch.object(eco_indicator, "clear_display") as clear:
            self.script("clear_display.py")
            clear.assert_called_once_with(self.config)
