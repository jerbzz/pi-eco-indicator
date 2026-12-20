"""Map the selected mode to public feeds and normalise their validity intervals."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import re


PRODUCTS = {
    "agile_import": ("AgileImportProduct", "AGILE-24-10-01"),
    "agile_export": ("AgileExportProduct", "AGILE-OUTGOING-19-05-13"),
    "tracker": ("TrackerProduct", "SILVER-26-12-18"),
}
REGIONS = {"A": 10, "B": 9, "C": 13, "D": 6, "E": 8, "F": 4, "G": 3,
           "P": 1, "N": 2, "J": 14, "H": 12, "K": 7, "L": 11, "M": 5}
HALF_HOUR = timedelta(minutes=30)


@dataclass(frozen=True)
class Feed:
    source: str
    product: str
    region: str

    def url(self, now):
        """Request at most 48 hours plus the current interval in one page."""
        if self.source == "carbon":
            start = now.replace(minute=now.minute // 30 * 30)
            path = f"intensity/{start:%Y-%m-%dT%H:%MZ}/fw48h"
            if self.region != "Z":
                path = f"regional/{path}/regionid/{REGIONS[self.region]}"
            return f"https://api.carbonintensity.org.uk/{path}"

        fuel, prefix = ("gas", "G") if self.source == "tracker_gas" else ("electricity", "E")
        start = now - (timedelta(days=1) if self.source.startswith("tracker") else HALF_HOUR)
        end = now + timedelta(days=2)
        return (f"https://api.octopus.energy/v1/products/{self.product}/{fuel}-tariffs/"
                f"{prefix}-1R-{self.product}-{self.region}/standard-unit-rates/"
                f"?period_from={start:%Y-%m-%dT%H:%M:%SZ}&period_to={end:%Y-%m-%dT%H:%M:%SZ}"
                "&page_size=200")


def selected_feeds(config):
    mode, region = config["Mode"], config["DNORegion"]
    if region not in REGIONS and not (mode == "carbon" and region == "Z"):
        raise ValueError(f"Invalid DNO region {region} for {mode}")
    if mode == "carbon":
        return [Feed(mode, "forecast", region)]
    option, default = PRODUCTS[mode]
    product = config.get(option, default)
    if not isinstance(product, str) or not re.fullmatch(r"[A-Z0-9]+(?:-[A-Z0-9]+)*", product):
        raise ValueError(f"Invalid {option}")
    if "AgileCap" in config and mode == "agile_import":
        print(f"AgileCap is obsolete. Using {option} {product}.")
    sources = ["tracker_electricity", "tracker_gas"] if mode == "tracker" else [mode]
    return [Feed(source, product, region) for source in sources]


@dataclass(frozen=True)
class Reading:
    start: datetime
    end: datetime
    value: float


def utc_time(text):
    stamp = datetime.fromisoformat(text)
    if stamp.tzinfo is None:
        raise ValueError("Missing time zone")
    return stamp.astimezone(timezone.utc)


def readings(feed, payload):
    """Keep usable rows even when some forecasts are absent or malformed."""
    carbon = feed.source == "carbon"
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object")
    items = payload.get("data" if carbon else "results")
    if carbon and feed.region != "Z" and isinstance(items, dict):
        items = items.get("data")
    if not isinstance(items, list):
        raise ValueError("Missing readings list")
    result = []
    for item in items:
        try:
            if carbon:
                start = utc_time(item["from"])
                end = utc_time(item["to"]) if "to" in item else start + HALF_HOUR
                value = item["intensity"]["forecast"]
            else:
                start = utc_time(item["valid_from"])
                end = utc_time(item["valid_to"])
                value = item["value_inc_vat"]
            if isinstance(value, bool) or not math.isfinite(value) or end <= start:
                continue
            if not feed.source.startswith("tracker") and end - start != HALF_HOUR:
                continue
            result.append(Reading(start, end, value))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    if not result:
        raise ValueError("No usable readings returned")
    return result
