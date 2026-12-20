"""Persist disposable, source-specific readings with UTC validity intervals."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import sqlite3


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        db.execute("""
            CREATE TABLE IF NOT EXISTS readings (
                source TEXT NOT NULL, product TEXT NOT NULL, region TEXT NOT NULL,
                start_utc INTEGER NOT NULL, end_utc INTEGER NOT NULL,
                value REAL NOT NULL, fetched_utc INTEGER NOT NULL,
                PRIMARY KEY (source, product, region, start_utc),
                CHECK (start_utc < end_utc)
            )""")
        yield db


def save(db, feed, rows, now):
    """Commit one response atomically. Missing rows never erase good data."""
    with db:
        db.executemany("""
            INSERT INTO readings
            (source, product, region, start_utc, end_utc, value, fetched_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source, product, region, start_utc) DO UPDATE SET
                end_utc=excluded.end_utc, value=excluded.value, fetched_utc=excluded.fetched_utc
            WHERE excluded.fetched_utc >= readings.fetched_utc""",
            ((feed.source, feed.product, feed.region, int(row.start.timestamp()),
              int(row.end.timestamp()), row.value, int(now.timestamp())) for row in rows))
        db.execute("DELETE FROM readings WHERE end_utc <= ?",
                   (int((now - timedelta(days=3)).timestamp()),))


@dataclass(frozen=True)
class Slot:
    """A display interval. Tracker may have just one fuel available tomorrow."""
    start: datetime
    end: datetime
    value: float | None
    gas: float | None = None


def series(db, feed, now):
    """Start at the active interval and stop at the first gap."""
    records = db.execute("""
        SELECT start_utc, end_utc, value, fetched_utc FROM readings
        WHERE source=? AND product=? AND region=? AND end_utc > ?
        ORDER BY start_utc""", (feed.source, feed.product, feed.region, now.timestamp()))
    slots = []
    fetched = None
    for row in records:
        start = datetime.fromtimestamp(row["start_utc"], timezone.utc)
        end = datetime.fromtimestamp(row["end_utc"], timezone.utc)
        if not slots:
            if start > now:
                break
            fetched = datetime.fromtimestamp(row["fetched_utc"], timezone.utc)
        elif start != slots[-1].end:
            break
        slots.append(Slot(start, end, row["value"]))
    return slots, fetched


def display_slots(db, feeds, now):
    electricity, _ = series(db, feeds[0], now)
    if len(feeds) == 1:
        return electricity
    gas, _ = series(db, feeds[1], now)
    if not electricity or not gas:
        return []
    today = Slot(max(electricity[0].start, gas[0].start),
                 min(electricity[0].end, gas[0].end), electricity[0].value, gas[0].value)
    # The Tracker renderer expects tomorrow (if available) before today.
    next_elec = electricity[1] if len(electricity) > 1 else None
    next_gas = gas[1] if len(gas) > 1 else None
    tomorrow = next_elec or next_gas
    if tomorrow is None or (next_elec and next_gas and next_elec.start != next_gas.start):
        return [today]
    return [Slot(tomorrow.start, tomorrow.end, next_elec.value if next_elec else None,
                 next_gas.value if next_gas else None), today]
