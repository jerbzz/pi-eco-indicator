"""Exercise the public feed contracts without a network connection."""
from datetime import datetime, timezone
import time
import unittest
from unittest.mock import Mock, patch

import requests

from api_client import FeedError, fetch
from feeds import readings, selected_feeds


NOW = datetime(2026, 12, 20, 9, 7, tzinfo=timezone.utc)


class FeedTests(unittest.TestCase):
    def test_products(self):
        for mode, code in (("agile_import", "AGILE-24-10-01"),
                           ("agile_export", "AGILE-OUTGOING-19-05-13"),
                           ("tracker", "SILVER-26-12-18")):
            feeds = selected_feeds(dict(Mode=mode, DNORegion="B", AgileCap=35))
            self.assertIn(f"/{code}/electricity-tariffs/E-1R-{code}-B/", feeds[0].url(NOW))
            if mode == "tracker":
                self.assertIn(f"/{code}/gas-tariffs/G-1R-{code}-B/", feeds[1].url(NOW))
        with self.assertRaises(ValueError):
            selected_feeds(dict(Mode="tracker", DNORegion="Z"))

    def test_partial_carbon(self):
        feed, = selected_feeds(dict(Mode="carbon", DNORegion="B"))
        self.assertIn("T09:00Z/fw48h/regionid/9", feed.url(NOW))
        item = {"from": "2026-12-20T10:00+01:00", "to": "2026-12-20T09:30Z",
                "intensity": {"actual": 75, "forecast": 100}}
        row, = readings(feed, {"data": {"data": [None, {}, item]}})
        self.assertEqual((row.start.hour, row.end.minute, row.value), (9, 30, 100))
        for bad in ({}, None, {"data": []}, {"data": {"data": [dict(item, intensity={})]}}):
            with self.assertRaises(ValueError):
                readings(feed, bad)

    @patch("time.sleep")
    @patch("requests.get")
    def test_status_handling(self, get, sleep):
        for status, attempts in ((401, 1), (404, 1), (429, 3), (503, 3)):
            get.reset_mock()
            sleep.reset_mock()
            get.return_value.status_code = status
            with self.assertRaisesRegex(FeedError, str(status)):
                fetch("url", time.monotonic() + 20)
            self.assertEqual(get.call_count, attempts)
            self.assertEqual(get.return_value.close.call_count, attempts)
            self.assertEqual(sleep.call_count, attempts - 1)

    @patch("time.sleep")
    def test_deadline(self, sleep):
        with patch("requests.get", side_effect=requests.Timeout()) as get:
            with self.assertRaises(FeedError):
                fetch("url", time.monotonic() + 0.5)
            get.assert_called_once()
            sleep.assert_not_called()
        with patch("requests.get", return_value=Mock(status_code=200)) as get:
            with self.assertRaises(FeedError):
                fetch("url", time.monotonic() - 1)
            get.assert_not_called()

    def test_stalled_request_cannot_hold_up_display(self):
        # Simulate a worker that never delivers a result, even after the socket timeout.
        with patch("api_client.Thread") as worker:
            with self.assertRaisesRegex(FeedError, "deadline"):
                fetch("url", time.monotonic() + 0.1)
            worker.return_value.start.assert_called_once()

    def test_invalid_json_closes_response_without_retry(self):
        response = Mock(status_code=200)
        response.json.side_effect = ValueError("invalid JSON")
        with patch("requests.get", return_value=response) as get:
            with self.assertRaisesRegex(FeedError, "invalid JSON"):
                fetch("url", time.monotonic() + 20)
            get.assert_called_once()
            response.close.assert_called_once()
