"""Macro-economic indicators as they were known on the day a plan is drawn.

Three monthly series of U.S. statistical agencies, read from FRED (Federal Reserve Bank of
St. Louis) and kept in the package as the exact files FRED served (assets/macro; sources.json
holds their checksums, and a file that does not match its checksum is refused):

    UNRATENSA   unemployment rate, percent (Bureau of Labor Statistics, Employment Situation)
    CPIAUCNS    consumer price index for all urban consumers, all items (Bureau of Labor Statistics)
    GASREGM     retail price of regular gasoline, dollars per gallon, end of month
                (Energy Information Administration, Gasoline and Diesel Fuel Update)

All three are the series that are not seasonally adjusted: what the agencies recompute year after
year is the seasonal adjustment, and a back-test must not read a value that was revised later.

A value enters a forecast only after it has been published. One rule for all series, on the safe
side of the release calendars: the value of a month may be used from the first day of the second
month after it (January's from 1 March). For a plan drawn on day D that makes L, the month two
before D's, the latest usable month. The variables, each a change so that none is a clock:

    macro_unemployment_yoy   mean rate of the three months to L minus the same three months a year earlier (points)
    macro_inflation_yoy      price index of L over the index twelve months earlier, minus 1
    macro_fuel_yoy           log of the fuel price of L over the price twelve months earlier
    macro_fuel_quarter       log of the mean fuel price of the three months to L over the mean of the three before them

They describe the day of the plan, so every product and every week ahead of one plan gets the
same four values.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from importlib import resources

import numpy as np

NAMES = ("macro_unemployment_yoy", "macro_inflation_yoy", "macro_fuel_yoy", "macro_fuel_quarter")
SERIES = ("UNRATENSA", "CPIAUCNS", "GASREGM")
LAG_MONTHS = 2  # a month's value may be used from the first day of the second month after it


def _folder():
    return resources.files("magazyn") / "assets" / "macro"


def sources() -> dict:
    """Where the series come from: one entry per file, with its checksum, and the day they were read from FRED."""
    return json.loads((_folder() / "sources.json").read_text(encoding="utf-8"))


def month_index(day: dt.date) -> int:
    return day.year * 12 + day.month - 1


def latest_usable(day: dt.date) -> int:
    """The last month whose value may enter a plan drawn on `day` (as a month index)."""
    return month_index(day) - LAG_MONTHS


def load_series() -> dict[str, dict[int, float]]:
    """The three series as {month index: value}. A file that is not the one recorded in sources.json is an error."""
    recorded = {entry["id"]: entry for entry in sources()["series"]}
    out = {}
    for name in SERIES:
        data = (_folder() / f"{name}.csv").read_bytes()
        if hashlib.sha256(data).hexdigest() != recorded[name]["sha256"]:
            raise ValueError(f"{name}.csv is not the file recorded in sources.json")
        rows = [line.split(",") for line in data.decode("utf-8").strip().splitlines()[1:]]
        out[name] = {month_index(dt.date.fromisoformat(day)): float(value) for day, value in rows}
    return out


def indicators(day: dt.date, series: dict[str, dict[int, float]] | None = None) -> np.ndarray:
    """The four variables for a plan drawn on `day`, from values published before that day only."""
    series = load_series() if series is None else series
    last = latest_usable(day)
    rate, prices, fuel = (series[name] for name in SERIES)

    def mean(values: dict[int, float], end: int, months: int = 3) -> float:
        return sum(values[m] for m in range(end - months + 1, end + 1)) / months

    try:
        return np.array([
            mean(rate, last) - mean(rate, last - 12),
            prices[last] / prices[last - 12] - 1,
            math.log(fuel[last] / fuel[last - 12]),
            math.log(mean(fuel, last) / mean(fuel, last - 3)),
        ])
    except KeyError as missing:
        month = int(missing.args[0])
        raise ValueError(f"a plan drawn on {day} needs the month {month // 12}-{month % 12 + 1:02d}, which the files in "
                         "assets/macro do not hold; read the series from FRED again (checks/fetch_macro.py)") from None


def origin_table(first_start: dt.date, n_origins: int, series: dict[str, dict[int, float]] | None = None) -> np.ndarray:
    """Row o: the variables of a plan drawn when o weeks are known, on the day week o starts. Shape (n_origins, 4)."""
    series = load_series() if series is None else series
    return np.vstack([indicators(first_start + dt.timedelta(days=7 * o), series) for o in range(n_origins)])
