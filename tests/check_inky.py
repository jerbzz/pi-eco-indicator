"""Exercise real Inky image conversion without accessing a Pi or refreshing a panel."""
import sys
from unittest.mock import Mock, patch

import test_displays


class DriverTests(test_displays.DisplayFixture):
    def setUp(self):
        # Import the drivers before the renderer fixture substitutes inky.auto.
        with patch.dict(sys.modules, {name: Mock() for name in
                                      ("gpiod", "gpiod.line", "gpiodevice")}):
            from inky.inky_jd79661 import Inky
            from inky.phat import InkyPHAT, InkyPHAT_SSD1608

            with patch("inky.eeprom.read_eeprom", return_value=None):
                self.displays = (InkyPHAT("red"), InkyPHAT_SSD1608("red"), Inky())
        super().setUp()

    def test_display_buffers(self):
        screen = self.screen
        for driver in self.displays:
            screen.WIDTH, screen.HEIGHT = screen.resolution = driver.resolution
            screen.WHITE, screen.BLACK, screen.RED = driver.WHITE, driver.BLACK, driver.RED
            for mode, label, rows in test_displays.display_cases():
                for orientation in ("standard", "inverted"):
                    with self.subTest(driver=type(driver).__name__, case=label,
                                      orientation=orientation):
                        self.config["InkyPHAT"]["DisplayOrientation"] = orientation
                        self.capture(mode, rows)
                        # Use the untouched frame, before the preview palette is attached.
                        frame = screen.set_image.call_args.args[0]
                        expected = frame.tobytes()
                        driver.set_image(frame)
                        # The SSD1608 stores extra rows above and below the visible area.
                        y = getattr(driver, "offset_y", 0)
                        visible = driver.buf[y:y + frame.height, :]
                        self.assertEqual(visible.tobytes(), expected)
