"""Day length and extraterrestrial radiation against the worked examples of FAO-56 and their own geometry."""

from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from magazyn import climate


def test_fao56_worked_examples():
    # FAO Irrigation and Drainage Paper 56, examples 8 and 9: 3 September at 20 degrees south
    day = dt.date(2015, 9, 3)
    assert day.timetuple().tm_yday == 246
    assert climate.radiation(day, -20.0) == pytest.approx(32.2, abs=0.05)
    assert climate.day_length(day, -20.0) == pytest.approx(11.7, abs=0.05)


def test_day_length_geometry():
    june, december, march = dt.date(2016, 6, 21), dt.date(2016, 12, 21), dt.date(2016, 3, 20)
    assert climate.day_length(march) == pytest.approx(12.0, abs=0.1)
    assert climate.day_length(june) > 14 and climate.day_length(december) < 10
    assert climate.day_length(june, 0.0) == pytest.approx(12.0)  # the equator has 12 hours all year
    for day in (june, december, march):  # the two hemispheres share the 24 hours
        assert climate.day_length(day, 37.0) + climate.day_length(day, -37.0) == pytest.approx(24.0)
    assert climate.day_length(june, 42.0) > climate.day_length(june, 32.5)  # longer summer days further north
    assert climate.radiation(june) > climate.radiation(december) > 0


def test_weekly_features():
    weeks = pd.DataFrame({"week_start": [dt.date(2016, 5, 21) + dt.timedelta(days=7 * k) for k in range(52)]})
    cf = climate.climate_features(weeks)
    assert list(cf.columns) == ["day_length", "radiation", "day_length_change"]
    assert cf["day_length"].idxmax() in (4, 5) and cf["day_length"].idxmin() in (30, 31)  # weeks of the solstices
    assert (cf["day_length_change"].iloc[6:30] < 0).all() and (cf["day_length_change"].iloc[32:] > 0).all()
    sf = climate.season_features(weeks)
    assert sf["month"].between(1, 12).all() and sf["day_of_month"].between(1, 31).all()
    assert ((sf["sin1"] ** 2 + sf["cos1"] ** 2).round(5) == 1).all()
