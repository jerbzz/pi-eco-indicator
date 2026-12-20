"""Cache identity and interval boundaries."""
from datetime import datetime, timedelta, timezone
import unittest

from feeds import Feed, Reading, HALF_HOUR, selected_feeds
from reading_cache import connect, display_slots, save


NOW = datetime(2026, 1, 12, tzinfo=timezone.utc)


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(connect(":memory:"))
        self.feed = Feed("agile_import", "A1", "B")

    def test_isolation_and_repeated_imports(self):
        feeds = [self.feed, Feed("agile_export", "A1", "B"),
                 Feed("agile_import", "A1", "C"), Feed("agile_import", "A2", "B")]
        for index, feed in enumerate(feeds):
            for value in (100, index, index):
                save(self.db, feed, [Reading(NOW, NOW + HALF_HOUR, value)], NOW)
        for index, feed in enumerate(feeds):
            row, = display_slots(self.db, [feed], NOW)
            self.assertEqual(row.value, index)

    def test_boundary_gap_and_order(self):
        rows = [Reading(NOW + i * HALF_HOUR, NOW + (i + 1) * HALF_HOUR, i)
                for i in (3, 1, -1, 0)]
        save(self.db, self.feed, rows, NOW)
        self.assertEqual([r.value for r in display_slots(self.db, [self.feed], NOW)], [0, 1])
        self.assertFalse(display_slots(self.db, [self.feed], NOW + 2 * HALF_HOUR))

    def test_late_response_cannot_overwrite_newer_one(self):
        save(self.db, self.feed, [Reading(NOW, NOW + HALF_HOUR, 15)], NOW)
        save(self.db, self.feed, [Reading(NOW, NOW + HALF_HOUR, 10)], NOW - HALF_HOUR)
        row, = display_slots(self.db, [self.feed], NOW)
        self.assertEqual(row.value, 15)

    def test_partial_tracker(self):
        feeds = selected_feeds(dict(Mode="tracker", DNORegion="B"))
        day = timedelta(days=1)
        save(self.db, feeds[0], [Reading(NOW, NOW + day, 22)], NOW)
        self.assertFalse(display_slots(self.db, feeds, NOW))
        save(self.db, feeds[1], [Reading(NOW, NOW + day, 7),
                                 Reading(NOW + day, NOW + 2 * day, 6)], NOW)
        tomorrow, today = display_slots(self.db, feeds, NOW)
        self.assertEqual((today.value, today.gas), (22, 7))
        self.assertEqual((tomorrow.value, tomorrow.gas), (None, 6))
