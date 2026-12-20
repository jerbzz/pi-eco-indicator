"""Characterise validation of the distributed configuration."""
import unittest
from pathlib import Path
from unittest.mock import mock_open, patch

import yaml

import configuration


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load(Path("config.yaml.default").read_text())

    def load(self):
        contents = yaml.safe_dump(self.config, sort_keys=False)
        with patch("builtins.open", mock_open(read_data=contents)):
            return configuration.get_config("config.yaml")

    def test_example(self):
        config = self.load()
        self.assertEqual(config, self.config)
        self.assertEqual(config["Mode"], "carbon")
        self.assertEqual(config["DNORegion"], "B")

    def test_invalid_options(self):
        for key in ("Mode", "DisplayType", "DNORegion"):
            with self.subTest(key=key), patch.dict(self.config):
                del self.config[key]
                with self.assertRaisesRegex(ValueError, key):
                    self.load()

    def test_unknown_mode(self):
        self.config["Mode"] = "unknown"
        with self.assertRaisesRegex(ValueError, "Unknown mode"):
            self.load()

    def test_blinkt_limits(self):
        self.config["DisplayType"] = "blinkt"
        for brightness, slots, expected in (
            (5, 1, (5, 1)), (100, 12, (100, 12)),
            (4, 0, (10, 1)), (101, 13, (10, 1)),
        ):
            with self.subTest(brightness=brightness, slots=slots):
                self.config["Blinkt"].update(Brightness=brightness, SlotsPerPixel=slots)
                settings = self.load()["Blinkt"]
                self.assertEqual((settings["Brightness"], settings["SlotsPerPixel"]), expected)

    def test_inky_defaults(self):
        settings = self.config["InkyPHAT"]
        del settings["DisplayOrientation"]
        settings.update(HighPrice=40, LowSlotDuration=1.25)
        result = self.load()["InkyPHAT"]
        self.assertEqual(result["DisplayOrientation"], "standard")
        self.assertEqual(result["HighPrice"], 30)
        self.assertEqual(result["LowSlotDuration"], 3)

    def test_current_duration_check_uses_price(self):
        self.config["InkyPHAT"].update(HighPrice=30, DataDuration=99)
        self.assertEqual(self.load()["InkyPHAT"]["DataDuration"], 99)
        self.config["InkyPHAT"].update(HighPrice=10, DataDuration=12)
        self.assertEqual(self.load()["InkyPHAT"]["DataDuration"], 24)
