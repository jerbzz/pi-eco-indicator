"""Run the update and maintenance commands in a disposable directory with offline API data."""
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
import indicator_cli

ROOT = Path(__file__).resolve().parents[1]


def rates(start, price, duration=timedelta(minutes=30)):
    return {"results": [{
        "valid_from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "valid_to": (start + duration).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "value_inc_vat": price,
    }]}


class ScriptTests(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load((ROOT / "config.yaml.default").read_text())
        self.start = datetime(2026, 1, 12, 9, tzinfo=timezone.utc)
        self.clock = self.enterContext(patch("indicator_cli.datetime"))
        self.clock.now.return_value = self.start
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(folder))
        self.get = self.enterContext(patch("requests.get"))
        self.sleep = self.enterContext(patch("time.sleep"))

    def script(self, name, *args):
        Path("config.yaml").write_text(yaml.safe_dump(self.config, sort_keys=False))

        with patch.object(indicator_cli, "ROOT", Path.cwd()), \
                patch.object(sys, "argv", [name, *args]):
            runpy.run_path(str(ROOT / name), run_name="__main__")

    def fetch(self, mode, *payloads):
        self.config["Mode"] = mode
        self.get.side_effect = [
            Mock(status_code=200, **{"json.return_value": data}) for data in payloads
        ]
        self.script("store_data.py")

    def rows(self):
        with closing(sqlite3.connect("eco_indicator.sqlite")) as db:
            return db.execute("SELECT source, region, value FROM readings "
                              "ORDER BY start_utc, source, region").fetchall()

    def test_import_and_export_are_independent(self):
        self.fetch("agile_import", rates(self.start, -1.25))
        self.fetch("agile_export", rates(self.start, 12.5))
        self.assertIn("OUTGOING", self.get.call_args.args[0])
        self.assertEqual(self.rows(), [("agile_export", "B", 12.5), ("agile_import", "B", -1.25)])
        for mode, price in (("agile_import", -1.25), ("agile_export", 12.5)):
            self.config["Mode"] = mode
            with patch.object(eco_indicator, "update_inky") as render:
                self.script("update_display.py")
                row, = render.call_args.args[1]
                self.assertEqual(row.value, price)

    def test_tracker_combines_electricity_and_gas(self):
        day = timedelta(days=1)
        self.fetch("tracker", rates(self.start, 24.1, day), rates(self.start, 6.2, day))
        self.assertIn("gas-tariffs", self.get.call_args.args[0])
        with patch.object(eco_indicator, "update_inky_tracker") as render:
            self.script("update_display.py")
            row, = render.call_args.args[1]
            self.assertEqual((row.value, row.gas), (24.1, 6.2))

    @patch.object(eco_indicator, "update_inky_tracker")
    def test_tracker_retries_only_the_failed_fuel(self, render):
        day = timedelta(days=1)
        self.fetch("tracker", rates(self.start, 20, day), rates(self.start, 6, day))
        self.clock.now.return_value += timedelta(minutes=30)
        response = Mock(status_code=200)
        response.json.return_value = rates(self.start, 7, day)
        self.get.side_effect = [Mock(status_code=404), response]
        self.script("update.py")
        row, = render.call_args.args[1]
        self.assertEqual((row.value, row.gas), (20, 7))
        self.get.reset_mock()
        response.json.return_value = rates(self.start, 22, day)
        self.get.side_effect = [response]
        self.script("update.py")
        self.get.assert_called_once()
        self.assertIn("electricity-tariffs", self.get.call_args.args[0])
        row, = render.call_args.args[1]
        self.assertEqual((row.value, row.gas), (22, 7))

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
        self.assertEqual(len(self.rows()), 96)
        self.assertEqual(self.rows()[0][2], 50)

    def test_pruning_and_display_filter(self):
        for days in (5, 1, 0):
            self.fetch("agile_import", rates(self.start - timedelta(days=days), 14.2))
        self.assertEqual(len(self.rows()), 2)
        with patch.object(eco_indicator, "update_inky") as render:
            self.script("update_display.py")
            row, = render.call_args.args[1]
            self.assertEqual(row.start, self.start)

    def test_demo_still_requires_database(self):
        with self.assertRaisesRegex(SystemExit, "Database not found"):
            self.script("update_display.py", "--demo")

    def test_mode_change_without_matching_data(self):
        self.fetch("agile_import", rates(self.start, 30))
        self.config["Mode"] = "carbon"
        with self.assertRaisesRegex(SystemExit, "No data found"):
            self.script("update_display.py")

    def test_timeout_then_success(self):
        self.config["Mode"] = "agile_import"
        response = Mock(status_code=200)
        response.json.return_value = rates(self.start, 12)
        self.get.side_effect = [requests.Timeout(), response]
        self.script("store_data.py")
        self.sleep.assert_called_once_with(1)
        self.assertEqual(self.rows()[0][2], 12)

    @patch.object(eco_indicator, "update_inky")
    def test_one_command_refreshes_once_per_slot(self, render):
        self.config["Mode"] = "agile_import"
        self.get.return_value.status_code = 200
        self.get.return_value.json.return_value = rates(self.start, 15)
        self.script("update.py")
        self.script("update.py")
        self.get.assert_called_once()
        self.assertEqual(render.call_count, 2)
        self.clock.now.return_value += timedelta(minutes=30)
        self.get.return_value.json.return_value = rates(self.clock.now.return_value, 16)
        self.script("update.py")
        self.assertEqual(self.get.call_count, 2)
        self.assertEqual(render.call_args.args[1][0].value, 16)

    @patch.object(eco_indicator, "update_inky")
    def test_failed_refresh_keeps_current_reading(self, render):
        next_slot = self.start + timedelta(minutes=30)
        self.fetch("agile_import", rates(next_slot, -2))
        self.clock.now.return_value = next_slot
        self.get.side_effect = requests.ConnectionError("offline")
        self.script("update.py")
        self.assertEqual(render.call_args.args[1][0].value, -2)
        self.assertEqual(self.get.call_count, 4)

    @patch.object(eco_indicator, "show_unavailable")
    @patch.object(eco_indicator, "update_inky")
    def test_offline_switch_never_borrows_another_dataset(self, render, unavailable):
        self.fetch("agile_import", rates(self.start, 32))
        self.get.side_effect = requests.ConnectionError("offline")
        for change in (dict(Mode="agile_export"), dict(DNORegion="C"),
                       dict(AgileImportProduct="OTHER-01")):
            with self.subTest(change=change), patch.dict(self.config, change):
                with self.assertRaisesRegex(SystemExit, "No data found"):
                    self.script("update.py")
        render.assert_not_called()
        self.assertEqual(unavailable.call_count, 3)
        self.script("update.py")
        self.assertEqual(render.call_args.args[1][0].value, 32)

    @patch.object(eco_indicator, "show_unavailable")
    @patch.object(eco_indicator, "update_inky")
    def test_expiry_during_refresh(self, render, unavailable):
        self.config["Mode"] = "agile_import"
        self.clock.now.side_effect = [self.start, self.start + timedelta(minutes=30)]
        self.get.return_value.status_code = 200
        self.get.return_value.json.return_value = rates(self.start, 17)
        with self.assertRaisesRegex(SystemExit, "No data found"):
            self.script("update.py")
        render.assert_not_called()
        unavailable.assert_called_once()

    @patch.object(eco_indicator, "update_inky")
    def test_short_carbon_response_and_custom_config(self, render):
        alternate = dict(self.config, DNORegion="Z")
        Path("national.yaml").write_text(yaml.safe_dump(alternate))
        self.get.return_value.status_code = 200
        self.get.return_value.json.return_value = {"data": [
            {"from": "2026-01-12T09:00Z", "intensity": {"forecast": 80}}, {}]}
        self.script("update.py", "--conf", "national.yaml")
        self.assertEqual(render.call_args.args[1][0].value, 80)
        self.get.return_value.json.return_value = {"data": []}
        with self.assertRaisesRegex(SystemExit, "No usable readings"):
            self.script("store_data.py", "-c", "national.yaml")
        self.assertEqual(self.rows(), [("carbon", "Z", 80)])

    def test_clear_uses_selected_config(self):
        with patch.object(eco_indicator, "clear_display") as clear:
            self.script("clear_display.py")
            clear.assert_called_once_with(self.config)
