"""Command-line boundary for normal updates and the individual maintenance steps."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
import time

from api_client import FeedError, fetch
from configuration import get_config
import eco_indicator
from feeds import selected_feeds, readings
from reading_cache import connect, display_slots, save, series


ROOT = Path(__file__).resolve().parent
REFRESH_SECONDS = 20


def refresh(db, feeds, now, *, force=False, verbose=False):
    """Limit the whole refresh, including both independent Tracker feeds."""
    deadline = time.monotonic() + REFRESH_SECONDS
    boundary = now.replace(minute=now.minute // 30 * 30, second=0, microsecond=0)
    failures = []
    for index, feed in enumerate(feeds):
        if not force:
            _, fetched = series(db, feed, now)
            if fetched and boundary <= fetched <= now:
                continue
        # Leave time for gas if the electricity endpoint stalls.
        start = time.monotonic()
        limit = start + (deadline - start) / (len(feeds) - index)
        try:
            payload = fetch(feed.url(now), limit)
            if verbose:
                print(json.dumps(payload))
            rows = readings(feed, payload)
        except (FeedError, ValueError) as error:
            failures.append(f"{feed.source} ({feed.product}, {feed.region}): {error}")
            continue
        save(db, feed, rows, now)
        end = max(row.end for row in rows)
        print(f"{feed.source}: saved {len(rows)} readings through {end.isoformat()}")
    return failures


def run(action, args):
    config = get_config(str(ROOT / args.conf))
    if action == "clear":
        eco_indicator.clear_display(config)
        return

    feeds = selected_feeds(config)
    path = ROOT / "eco_indicator.sqlite"
    if action == "display" and not path.exists():
        raise ValueError("Database not found. Run store_data.py or update.py first.")
    with connect(path) as db:
        failures = []
        if action in ("store", "update"):
            failures = refresh(db, feeds, datetime.now(timezone.utc),
                               force=action == "store", verbose=args.print)
        if action == "store":
            if failures:
                raise FeedError(", ".join(failures))
            return
        # Recheck validity after network waits, especially across a slot boundary.
        rows = display_slots(db, feeds, datetime.now(timezone.utc))

    for failure in failures:
        print(f"Refresh failed for {failure}", file=sys.stderr)
    if not rows:
        message = f"No data found for {config['Mode']} in {config['DNORegion']}. Run update.py."
        if action == "update":
            try:
                eco_indicator.show_unavailable(config)
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                raise ValueError(f"{message} Display unavailable: {error}") from error
        raise ValueError(message)
    if failures:
        print("Using valid cached readings.", file=sys.stderr)
    if config["DisplayType"] == "blinkt":
        eco_indicator.update_blinkt(config, rows, args.demo)
    elif config["Mode"] == "tracker":
        eco_indicator.update_inky_tracker(config, rows, args.demo)
    else:
        eco_indicator.update_inky(config, rows, args.demo)


def main(action):
    parser = argparse.ArgumentParser(description=f"Pi Eco Indicator: {action}")
    parser.add_argument("--conf", "-c", default="config.yaml", help="configuration file")
    parser.set_defaults(demo=False, print=False)
    if action in ("store", "update"):
        parser.add_argument("--print", "-p", action="store_true", help="print API responses")
    if action == "display":
        parser.add_argument("--demo", "-d", action="store_true", help="display demo data")
    args = parser.parse_args()
    try:
        run(action, args)
    except (OSError, sqlite3.Error, FeedError, ValueError, ImportError, KeyError,
            TypeError, RuntimeError) as error:
        raise SystemExit(f"Error: {error}") from error
