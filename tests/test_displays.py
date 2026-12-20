"""Capture the real Pillow frames and LED commands without GPIO hardware."""
import io
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from unittest.mock import Mock, call, patch

import yaml
from PIL import Image, ImageDraw, ImageFont, features

import eco_indicator

OUTPUT = Path("test-images")
BASELINE = Path(__file__).with_name("baseline")
START = datetime(2026, 1, 12, 9, 0)
PRICES = [35, 32, 28, 22, 16, 12, 7, 4, -2, 3, 7, 12,
          15, 18, 22, 25, 29, 33, 40, 44, 38, 30, 23, 20]


class FixedClock(datetime):
    """Use a winter morning so the local time and UTC agree."""

    @classmethod
    def now(cls, tz=None):
        instant = START + timedelta(minutes=7)
        if tz is None:
            return instant
        return instant.replace(tzinfo=timezone.utc).astimezone(tz)


def slots(prices):
    return [
        (str(START + timedelta(minutes=30 * index)), price, 100 + price * 4, None)
        for index, price in enumerate(prices)
    ]


class DisplayTests(unittest.TestCase):
    def check_preview(self, image, name):
        with Image.open(BASELINE / f"{name}.png") as reference:
            self.assertEqual(image.size, reference.size)
            # Compare visible pixels, independent of PNG encoding or palette order.
            expected = reference.convert("RGB").tobytes()
            actual = image.convert("RGB").tobytes()
            changed = sum(actual[i:i+3] != expected[i:i+3] for i in range(0, len(actual), 3))
            # Allow small differences in glyph rasterisation between FreeType builds.
            self.assertLessEqual(changed, image.width * image.height * 0.01, name)

    def setUp(self):
        OUTPUT.mkdir(exist_ok=True)
        self.config = yaml.safe_load(Path("config.yaml.default").read_text())
        self.leds = Mock()
        self.screen = Mock(WHITE=0, BLACK=1, RED=2)
        self.screen.WIDTH, self.screen.HEIGHT = self.screen.resolution = (212, 104)
        self.eeprom = Mock()
        self.enterContext(patch.dict(sys.modules, {
            "blinkt": self.leds,
            "inky.auto": Mock(auto=Mock(return_value=self.screen)),
            "inky.eeprom": Mock(read_eeprom=self.eeprom),
        }))
        self.enterContext(patch("datetime.datetime", FixedClock))
        self.enterContext(patch("tzlocal.get_localzone", return_value=timezone.utc))

    def render(self, mode, rows, name=None):
        self.config["Mode"] = mode
        self.screen.reset_mock()
        render = eco_indicator.update_inky_tracker if mode == "tracker" else eco_indicator.update_inky
        with redirect_stdout(io.StringIO()) as log:
            render(self.config, rows, False)
        self.screen.set_image.assert_called_once()
        self.screen.show.assert_called_once()
        image = self.screen.set_image.call_args.args[0].copy()
        # The physical display maps palette indices to ink colours.
        image.putpalette([255, 255, 255, 0, 0, 0, 255, 0, 0])
        if name:
            image.save(OUTPUT / f"{name}.png")
            # Keep native previews. Compare with the Windows reference using the
            # same font layout on systems where Pillow defaults to RAQM.
            comparison = image
            if features.check("raqm"):
                basic = partial(ImageFont.truetype, layout_engine=ImageFont.Layout.BASIC)
                with patch.object(ImageFont, "truetype", basic):
                    comparison, _ = self.render(mode, rows)
            self.check_preview(comparison, name)
        self.assertEqual(image.size, self.screen.resolution)
        self.assertEqual(image.getextrema(), (0, 2))
        self.assertGreater(image.histogram()[1], 0)
        return image, log.getvalue()

    def test_forecasts(self):
        for mode in ("carbon", "agile_import", "agile_export"):
            with self.subTest(mode=mode):
                _, log = self.render(mode, slots(PRICES * 2), mode)
                self.assertIn("23 mins until next slot", log)
                self.screen.set_border.assert_called_once_with(2)
                if mode != "carbon":
                    self.assertIn("Lowest value slot: -2p at 13:00", log)

    def test_inverted(self):
        self.screen.WIDTH, self.screen.HEIGHT = self.screen.resolution = (250, 122)
        normal, _ = self.render("carbon", slots(PRICES * 2), "carbon-250")
        self.config["InkyPHAT"]["DisplayOrientation"] = "inverted"
        inverted, _ = self.render("carbon", slots(PRICES * 2), "carbon-250-inverted")
        self.assertEqual(inverted.tobytes(), normal.rotate(180).tobytes())

    def test_current_window_search_omits_last_two_starts(self):
        prices = [30, 35] + [30] * 6 + [1] * 6
        _, log = self.render("agile_import", slots(prices), "late-cheap-period")
        self.assertIn("Lowest 3 hours: average 10.7p/kWh at 12:00", log)
        self.screen.set_border.assert_called_once_with(0)

    def test_current_short_forecast_error(self):
        with self.assertRaisesRegex(ValueError, r"max\(\).*empty"):
            eco_indicator.update_inky(self.config, slots(PRICES[:6]), False)

    def test_tracker_date(self):
        for width, height in ((212, 104), (250, 122)):
            self.screen.WIDTH, self.screen.HEIGHT = self.screen.resolution = (width, height)
            for day in (5, 12):
                date = START.replace(day=day)
                rows = [(f"{date:%Y-%m-%d} 00:00:00", 23.4, None, 6.1)]
                with self.subTest(width=width, day=day), patch.object(sys.modules[__name__],
                                                                     "START", date):
                    image, log = self.render("tracker", rows)
                    self.assertIn(f"Today is {date:%a} {day} {date:%b %Y}", log)
                    # Exclude Gas, Elec and the vertical divider.
                    header = image.crop((50, 0, width - 50, 20))
                    left, top, right, bottom = header.getbbox()
                    self.assertLessEqual(abs(left + right - header.width), 2)
                    self.assertIn(top, range(2, 6))
                    self.assertLess(bottom, header.height)

    def test_tracker(self):
        today = ("2026-01-12 00:00:00", 23.4, None, 6.1)
        for label, electricity, gas in (
            ("both", 27.5, 5.3), ("electricity", 27.5, None),
            ("gas", None, 5.3), ("neither", None, None),
        ):
            with self.subTest(label=label):
                rows = [today]
                if electricity or gas:
                    rows.insert(0, ("2026-01-13 00:00:00", electricity, None, gas))
                _, log = self.render("tracker", rows, f"tracker-{label}")
                self.assertEqual("No electricity data" in log, electricity is None)
                self.assertEqual("No gas data" in log, gas is None)

    def test_inky_demo_and_missing_hardware(self):
        self.eeprom.return_value = None
        for render in (eco_indicator.update_inky, eco_indicator.update_inky_tracker):
            with self.subTest(renderer=render.__name__):
                with self.assertRaisesRegex(SystemExit, "Demo mode not implemented"):
                    render(self.config, [], True)
                with self.assertRaisesRegex(SystemExit, "display not found"):
                    render(self.config, [], False)

    def test_clear(self):
        frames = []
        self.screen.set_image.side_effect = lambda image: frames.append(image.getextrema())
        eco_indicator.clear_display(self.config)
        self.assertEqual(frames, [(2, 2), (1, 1), (0, 0)])
        self.assertEqual(self.screen.show.call_count, 3)
        self.config["DisplayType"] = "blinkt"
        eco_indicator.clear_display(self.config)
        self.assertEqual(self.leds.mock_calls, [call.clear(), call.show()])

    def test_blinkt(self):
        self.config["DisplayType"] = "blinkt"
        self.config["Blinkt"]["SlotsPerPixel"] = 2
        self.config["Mode"] = "agile_import"
        eco_indicator.update_blinkt(self.config, slots([30, 50, -2, 0] + PRICES), False)
        calls = self.leds.set_pixel.call_args_list
        self.assertEqual(len(calls), 8)
        self.assertEqual(calls[0], call(0, 155, 0, 200, 0.1))
        self.assertEqual(calls[1], call(1, 0, 0, 255, 0.1))
        self.leds.set_clear_on_exit.assert_called_once_with(False)
        self.leds.show.assert_called_once()
        # Show the commanded RGB colours at full brightness for inspection.
        image = Image.new("RGB", (320, 40), "black")
        draw = ImageDraw.Draw(image)
        for command in calls:
            index, red, green, blue, _ = command.args
            draw.ellipse((40*index+4, 4, 40*index+35, 35), fill=(red, green, blue))
        image.save(OUTPUT / "blinkt.png")
        self.check_preview(image, "blinkt")

    def test_blinkt_carbon_threshold(self):
        eco_indicator.update_blinkt(self.config, slots([25]), False)
        self.leds.set_pixel.assert_called_once_with(0, 180, 100, 0, 0.1)

    def test_blinkt_demo(self):
        eco_indicator.update_blinkt(self.config, [], True)
        self.assertEqual(self.leds.set_pixel.call_count, 7)
        self.leds.show.assert_called_once()

    def test_blinkt_unsupported_modes(self):
        self.config["Mode"] = "tracker"
        with self.assertRaisesRegex(SystemExit, "Tracker not yet implemented"):
            eco_indicator.update_blinkt(self.config, [], False)
        # The supplied palette has Price and Carbon thresholds but no Export.
        self.config["Mode"] = "agile_export"
        with self.assertRaisesRegex(KeyError, "Export"):
            eco_indicator.update_blinkt(self.config, slots(PRICES), False)
