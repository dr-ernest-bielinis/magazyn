"""Climate drivers that are known for any date: day length and solar radiation.

The M5 files hold no weather, and a plan for the next 52 weeks could not use
weather anyway: nobody knows it a year ahead. What is known in advance is the
climate, the part of the weather that repeats every year. Its two astronomical
drivers are computed here from the calendar date and the latitude alone, with
the standard formulas of FAO Irrigation and Drainage Paper 56
(Allen, Pereira, Raes & Smith 1998, equations 21 and 23-25, 34):

    day length                 hours between sunrise and sunset
    extraterrestrial radiation solar energy reaching the top of the atmosphere, MJ per m2 per day

California lies between about 32.5 and 42 degrees north; the middle of that
range is used because the M5 files do not say where in the state a store is.
"""

from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd

LATITUDE_CA = 37.0  # degrees north, middle of California's latitude range
SOLAR_CONSTANT = 0.0820  # MJ per m2 per minute (FAO-56)


def _declination(day_of_year: int) -> float:
    return 0.409 * math.sin(2 * math.pi * day_of_year / 365 - 1.39)


def _sunset_angle(day_of_year: int, latitude: float) -> float:
    x = -math.tan(math.radians(latitude)) * math.tan(_declination(day_of_year))
    return math.acos(min(1.0, max(-1.0, x)))


def day_length(day: dt.date, latitude: float = LATITUDE_CA) -> float:
    """Hours of daylight (FAO-56 equation 34)."""
    return 24 / math.pi * _sunset_angle(day.timetuple().tm_yday, latitude)


def radiation(day: dt.date, latitude: float = LATITUDE_CA) -> float:
    """Extraterrestrial radiation in MJ per m2 per day (FAO-56 equation 21)."""
    j = day.timetuple().tm_yday
    phi, delta, ws = math.radians(latitude), _declination(j), _sunset_angle(j, latitude)
    dr = 1 + 0.033 * math.cos(2 * math.pi * j / 365)
    return (
        24 * 60 / math.pi * SOLAR_CONSTANT * dr
        * (ws * math.sin(phi) * math.sin(delta) + math.cos(phi) * math.cos(delta) * math.sin(ws))
    )


def climate_features(weeks: pd.DataFrame, latitude: float = LATITUDE_CA) -> pd.DataFrame:
    """Weekly means of day length and radiation, and the change of day length within the week."""
    day_len, rad, change = [], [], []
    for start in weeks["week_start"]:
        days = [start + dt.timedelta(days=k) for k in range(7)]
        lengths = [day_length(d, latitude) for d in days]
        day_len.append(float(np.mean(lengths)))
        rad.append(float(np.mean([radiation(d, latitude) for d in days])))
        change.append(lengths[-1] - lengths[0])  # positive while days are getting longer
    return pd.DataFrame(
        {
            "day_length": np.array(day_len, dtype=np.float32),
            "radiation": np.array(rad, dtype=np.float32),
            "day_length_change": np.array(change, dtype=np.float32),
        }
    )


def season_features(weeks: pd.DataFrame) -> pd.DataFrame:
    """Position of each week in the year: harmonics of the mid-week date, month, day of month at the week start."""
    mid = [s + dt.timedelta(days=3) for s in weeks["week_start"]]
    doy = np.array([d.timetuple().tm_yday for d in mid], dtype=np.float64)
    out = {"day_of_year": doy.astype(np.float32)}
    for k in (1, 2, 3):
        out[f"sin{k}"] = np.sin(2 * np.pi * k * doy / 365.25).astype(np.float32)
        out[f"cos{k}"] = np.cos(2 * np.pi * k * doy / 365.25).astype(np.float32)
    out["month"] = np.array([d.month for d in mid], dtype=np.float32)
    out["day_of_month"] = np.array([s.day for s in weeks["week_start"]], dtype=np.float32)
    return pd.DataFrame(out)
