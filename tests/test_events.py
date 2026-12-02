"""Event rules, SNAP days and the weekly calendar, checked against known dates and the real M5 calendar."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from magazyn import events

CALENDAR = Path(__file__).parent / "data" / "calendar.csv"


@pytest.fixture(scope="module")
def cal() -> pd.DataFrame:
    return pd.read_csv(CALENDAR, parse_dates=["date"])


def test_easter_dates_known_from_almanacs():
    western = {2011: (4, 24), 2012: (4, 8), 2013: (3, 31), 2014: (4, 20), 2015: (4, 5), 2016: (3, 27), 2017: (4, 16), 2019: (4, 21), 2024: (3, 31)}
    orthodox = {2011: (4, 24), 2012: (4, 15), 2013: (5, 5), 2014: (4, 20), 2015: (4, 12), 2016: (5, 1), 2017: (4, 16), 2019: (4, 28), 2024: (5, 5)}
    for year, (m, d) in western.items():
        assert events.easter(year) == dt.date(year, m, d)
    for year, (m, d) in orthodox.items():
        assert events.orthodox_easter(year) == dt.date(year, m, d)


def test_nth_weekday_holidays_of_the_plan_year():
    assert events.nth_weekday(2016, 11, events.THU, 4) == dt.date(2016, 11, 24)  # Thanksgiving
    assert events.nth_weekday(2016, 5, events.MON, -1) == dt.date(2016, 5, 30)  # Memorial Day
    assert events.nth_weekday(2017, 5, events.MON, -1) == dt.date(2017, 5, 29)
    assert events.nth_weekday(2016, 9, events.MON, 1) == dt.date(2016, 9, 5)  # Labor Day
    assert events.nth_weekday(2017, 1, events.MON, 3) == dt.date(2017, 1, 16)  # Martin Luther King Day
    assert events.nth_weekday(2017, 2, events.SUN, 1) == dt.date(2017, 2, 5)  # Super Bowl LI
    assert events.nth_weekday(2017, 5, events.SUN, 2) == dt.date(2017, 5, 14)  # Mother's Day
    assert events.nth_weekday(2016, 12, events.SAT, -1) == dt.date(2016, 12, 31)  # last weekday of December rolls the year


def test_rules_reproduce_the_real_m5_calendar(cal):
    v = events.validate(cal)
    assert v["events_in_file"] == 155  # 167 listed events minus the 12 NBA finals dates, which are not rules
    assert v["same_week"] == v["events_in_file"], v["week_mismatches"]
    assert v["same_day"] == 154
    assert v["only_in_file"] == ["2014-10-04 EidAlAdha"] and v["only_in_rules"] == ["2014-10-05 EidAlAdha"]
    assert v["types_match"] is True
    assert v["snap_rule_matches"] == {"CA": True, "TX": True, "WI": True}


def test_every_event_name_of_the_file_is_known(cal):
    names = set(events.file_events(cal)["name"])
    assert names == set(events.EVENT_TYPE)
    assert set(events.MAJOR) <= names


def test_week_table_covers_history_and_the_plan_year(cal):
    weeks = events.week_table(dt.date(2011, 1, 29), 329, cal)
    assert len(weeks) == 329 and list(weeks["t"]) == list(range(1, 330))
    assert all(d.weekday() == events.SAT for d in weeks["week_start"])
    assert weeks["week_start"].iloc[277] == dt.date(2016, 5, 21) and weeks["week_end"].iloc[328] == dt.date(2017, 5, 19)
    assert weeks["snap_days"].between(0, 7).all()
    # every week holds 7 days of which those with day-of-month 1..10 are SNAP days in California
    w = weeks.iloc[300]
    expected = sum((w["week_start"] + dt.timedelta(days=k)).day <= 10 for k in range(7))
    assert w["snap_days"] == expected
    closed = weeks[weeks["closed_days"] > 0]
    assert len(closed) == 6  # Christmas 2011 .. 2016
    assert all(any(n == "Christmas" for _, n, _ in ev) for ev in closed["events"])
    plan = weeks.iloc[277:]
    found = {name: day for ev in plan["events"] for day, name, _ in ev}
    assert found["Thanksgiving"] == dt.date(2016, 11, 24) and found["Easter"] == dt.date(2017, 4, 16)
    assert found["SuperBowl"] == dt.date(2017, 2, 5) and found["NBAFinalsEnd"] == dt.date(2016, 6, 19)  # NBA dates come from the file
    assert "Ramadan starts" in found and found["Chanukah End"] == dt.date(2017, 1, 1) and found["Purim End"] == dt.date(2017, 3, 12)
    with pytest.raises(ValueError):
        events.week_table(dt.date(2011, 1, 30), 10, cal)  # a Sunday


def test_event_features_are_flags_counts_and_positions(cal):
    weeks = events.week_table(dt.date(2011, 1, 29), 329, cal)
    feats = events.event_features(weeks)
    assert len(feats) == 329 and feats.notna().all().all()
    flags = [c for c in feats.columns if c.startswith("ev_")]
    assert len(flags) == 30 and set(np.unique(feats[flags])) <= {0.0, 1.0}
    assert feats["ev_Christmas"].sum() == 6 and feats["ev_SuperBowl"].sum() == 7
    n_events = np.array([len(ev) for ev in weeks["events"]])
    assert (feats[["n_sporting", "n_cultural", "n_national", "n_religious"]].sum(axis=1).to_numpy() == n_events).all()
    rel = feats["rel_Christmas"].to_numpy()
    assert set(np.unique(rel)) <= {-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 9.0}
    hit = np.flatnonzero(feats["ev_Christmas"].to_numpy() == 1)[0]
    assert rel[hit] == 0 and rel[hit - 1] == -1 and rel[hit + 2] == 2 and rel[hit + 4] == 9
