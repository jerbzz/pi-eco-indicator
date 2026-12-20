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
from reading_cache import Slot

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


def slots(prices, mode="agile_import"):
    start = START.replace(tzinfo=timezone.utc)
    step = timedelta(minutes=30)
    return [Slot(start + index * step, start + (index + 1) * step,
                 100 + price * 4 if mode == "carbon" else price)
            for index, price in enumerate(prices)]


def tracker_day(day, electricity, gas):
    start = datetime(2026, 1, day, tzinfo=timezone.utc)
    return Slot(start, start + timedelta(days=1), electricity, gas)


def tracker_cases():
    for label, electricity, gas in (
        ("both", 27.5, 5.3), ("electricity", 27.5, None),
        ("gas", None, 5.3), ("neither", None, None),
    ):
        rows = [tracker_day(12, 23.4, 6.1)]
        if electricity is not None or gas is not None:
            rows.insert(0, tracker_day(13, electricity, gas))
        yield label, rows


def display_cases():
    for mode in ("carbon", "agile_import", "agile_export"):
        yield mode, mode, slots(PRICES * 2, mode)
    for label, rows in tracker_cases():
        yield "tracker", f"tracker-{label}", rows


class DisplayFixture(unittest.TestCase):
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

    def capture(self, mode, rows):
        self.config["Mode"] = mode
        self.screen.reset_mock()
        render = eco_indicator.update_inky_tracker if mode == "tracker" else eco_indicator.update_inky
        with redirect_stdout(io.StringIO()) as log:
            render(self.config, rows, False)
        self.screen.set_image.assert_called_once()
        self.screen.show.assert_called_once()
        image = self.screen.set_image.call_args.args[0].copy()
        self.assertEqual(image.size, self.screen.resolution)
        self.assertEqual(image.mode, "P")
        inks = {self.screen.WHITE: (255, 255, 255), self.screen.BLACK: (0, 0, 0),
                self.screen.RED: (255, 0, 0)}
        self.assertEqual(set(image.tobytes()), set(inks))
        self.assertGreater(image.histogram()[self.screen.WHITE], image.width * image.height // 2)
        palette = bytearray(768)
        for index, rgb in inks.items():
            palette[index * 3:index * 3 + 3] = bytes(rgb)
        image.putpalette(palette)
        return image, log.getvalue()

    def render(self, mode, rows, name, *, baseline=True):
        image, log = self.capture(mode, rows)
        image.save(OUTPUT / f"{name}.png")
        if not baseline:
            return image, log
        # Preserve native previews but match the reference font layout for comparison.
        comparison = image
        if features.check("raqm"):
            basic = partial(ImageFont.truetype, layout_engine=ImageFont.Layout.BASIC)
            with patch.object(ImageFont, "truetype", basic):
                comparison, _ = self.capture(mode, rows)
        self.check_preview(comparison, name)
        return image, log


class DisplayTests(DisplayFixture):
    def test_unavailable_replaces_stale_content(self):
        eco_indicator.show_unavailable(self.config)
        self.screen.show.assert_called_once()
        image = self.screen.set_image.call_args.args[0]
        self.assertEqual(set(image.tobytes()), {self.screen.BLACK, self.screen.WHITE})
        self.config["DisplayType"] = "blinkt"
        eco_indicator.show_unavailable(self.config)
        self.leds.clear.assert_called_once()
        self.leds.show.assert_called_once()

    def test_forecasts(self):
        for mode in ("carbon", "agile_import", "agile_export"):
            with self.subTest(mode=mode):
                _, log = self.capture(mode, slots(PRICES * 2, mode))
                self.assertIn("23 mins until next slot", log)
                self.screen.set_border.assert_called_once_with(2)
                if mode != "carbon":
                    self.assertIn("Lowest value slot: -2p at 13:00", log)

    def test_phat_layouts(self):
        for width, height in ((212, 104), (250, 122)):
            self.screen.WIDTH, self.screen.HEIGHT = self.screen.resolution = (width, height)
            for mode, label, rows in display_cases():
                with self.subTest(width=width, case=label):
                    name = label if width == 212 else f"{label}-250"
                    self.config["InkyPHAT"]["DisplayOrientation"] = "standard"
                    normal, _ = self.render(mode, rows, name,
                                            baseline=width == 212 or name == "carbon-250")
                    self.config["InkyPHAT"]["DisplayOrientation"] = "inverted"
                    inverted, _ = self.render(mode, rows, f"{name}-inverted",
                                              baseline=name == "carbon-250")
                    self.assertEqual(inverted.tobytes(), normal.rotate(180).tobytes())

    def test_four_colour_phat(self):
        # Inky JD79661 uses black=0, white=1, yellow=2, red=3. Compare
        # visible colours with the SSD1608, which uses white=0, black=1, red=2.
        self.screen.WIDTH, self.screen.HEIGHT = self.screen.resolution = (250, 122)
        for mode, label, rows in display_cases():
            with self.subTest(case=label):
                reference, _ = self.capture(mode, rows)
                with patch.multiple(self.screen, WHITE=1, BLACK=0, RED=3):
                    actual, _ = self.capture(mode, rows)
                    self.assertEqual(actual.convert("RGB").tobytes(),
                                     reference.convert("RGB").tobytes())

    def test_current_window_search_omits_last_two_starts(self):
        prices = [30, 35] + [30] * 6 + [1] * 6
        _, log = self.render("agile_import", slots(prices), "late-cheap-period")
        self.assertIn("Lowest 3 hours: average 10.7p/kWh at 12:00", log)
        self.screen.set_border.assert_called_once_with(0)

    def test_short_forecast_shows_current_value(self):
        for count in (1, 6):
            with self.subTest(count=count):
                _, log = self.capture("carbon", slots(PRICES[:count], "carbon"))
                self.assertIn("240g. Forecast unavailable", log)

    def test_tracker_date(self):
        for width, height in ((212, 104), (250, 122)):
            self.screen.WIDTH, self.screen.HEIGHT = self.screen.resolution = (width, height)
            for day in (5, 12):
                date = START.replace(day=day)
                rows = [tracker_day(day, 23.4, 6.1)]
                with self.subTest(width=width, day=day), patch.object(sys.modules[__name__],
                                                                     "START", date):
                    image, log = self.capture("tracker", rows)
                    self.assertIn(f"Today is {date:%a} {day} {date:%b %Y}", log)
                    # Exclude Gas, Elec and the vertical divider.
                    header = image.crop((50, 0, width - 50, 20))
                    left, top, right, bottom = header.getbbox()
                    self.assertLessEqual(abs(left + right - header.width), 2)
                    self.assertIn(top, range(2, 6))
                    self.assertLess(bottom, header.height)

    def test_tracker(self):
        for label, rows in tracker_cases():
            with self.subTest(label=label):
                _, log = self.capture("tracker", rows)
                self.assertEqual("No electricity data" in log, label in ("gas", "neither"))
                self.assertEqual("No gas data" in log, label in ("electricity", "neither"))

    def test_inky_demo_and_missing_hardware(self):
        self.eeprom.return_value = None
        for render in (eco_indicator.update_inky, eco_indicator.update_inky_tracker):
            with self.subTest(renderer=render.__name__):
                with self.assertRaisesRegex(ValueError, "Demo mode not implemented"):
                    render(self.config, [], True)
                with self.assertRaisesRegex(ValueError, "display not found"):
                    render(self.config, [], False)

    def test_unsupported_resolution_fails_before_refresh(self):
        self.screen.resolution = (400, 300)
        for render in (eco_indicator.update_inky, eco_indicator.update_inky_tracker):
            with self.subTest(renderer=render.__name__):
                with self.assertRaisesRegex(ValueError, "Unsupported Inky resolution"):
                    render(self.config, [], False)
        self.screen.show.assert_not_called()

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
        eco_indicator.update_blinkt(self.config, slots([25], 'carbon'), False)
        self.leds.set_pixel.assert_called_once_with(0, 180, 100, 0, 0.1)

    def test_blinkt_demo(self):
        eco_indicator.update_blinkt(self.config, [], True)
        self.assertEqual(self.leds.set_pixel.call_count, 7)
        self.leds.show.assert_called_once()

    def test_blinkt_unsupported_modes(self):
        self.config["Mode"] = "tracker"
        with self.assertRaisesRegex(ValueError, "Tracker not yet implemented"):
            eco_indicator.update_blinkt(self.config, [], False)
        # The supplied palette has Price and Carbon thresholds but no Export.
        self.config["Mode"] = "agile_export"
        with self.assertRaisesRegex(KeyError, "Export"):
            eco_indicator.update_blinkt(self.config, slots(PRICES), False)
