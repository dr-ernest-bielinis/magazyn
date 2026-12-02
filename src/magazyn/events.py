"""Events, SNAP days and store closures for any date, past or future.

The M5 calendar file ends on 2016-06-19, so a plan for the following year
needs the same calendar information for dates the file does not hold. This
module rebuilds every event of the M5 calendar from its rule (a fixed date,
the n-th weekday of a month, the date of Easter, the Hebrew or the Islamic
calendar). `validate` compares the rules with the file on the dates the file
does cover; the plan is only as good as that comparison, so it is part of the
test suite and of the results file.

Two things are not rules and come straight from the file: the dates of the
NBA finals (set by the league each year) and nothing else.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
from convertdate import hebrew, islamic

MON, TUE, WED, THU, FRI, SAT, SUN = range(7)

# name -> (month, day)
FIXED = {
    "NewYear": (1, 1),
    "OrthodoxChristmas": (1, 7),
    "ValentinesDay": (2, 14),
    "StPatricksDay": (3, 17),
    "Cinco De Mayo": (5, 5),
    "IndependenceDay": (7, 4),
    "Halloween": (10, 31),
    "VeteransDay": (11, 11),
    "Christmas": (12, 25),
}
# name -> (month, weekday, n); n = -1 is the last such weekday of the month
NTH_WEEKDAY = {
    "MartinLutherKingDay": (1, MON, 3),
    "SuperBowl": (2, SUN, 1),  # first Sunday of February in every season from 2011 to 2017
    "PresidentsDay": (2, MON, 3),
    "Mother's day": (5, SUN, 2),
    "MemorialDay": (5, MON, -1),
    "Father's day": (6, SUN, 3),
    "LaborDay": (9, MON, 1),
    "ColumbusDay": (10, MON, 2),
    "Thanksgiving": (11, THU, 4),
}
EVENT_TYPE = {
    "SuperBowl": "Sporting",
    "NBAFinalsStart": "Sporting",
    "NBAFinalsEnd": "Sporting",
    "ValentinesDay": "Cultural",
    "StPatricksDay": "Cultural",
    "Cinco De Mayo": "Cultural",
    "Mother's day": "Cultural",
    "Father's day": "Cultural",
    "Halloween": "Cultural",
    "Easter": "Cultural",
    "PresidentsDay": "National",
    "MemorialDay": "National",
    "IndependenceDay": "National",
    "LaborDay": "National",
    "ColumbusDay": "National",
    "VeteransDay": "National",
    "Thanksgiving": "National",
    "Christmas": "National",
    "NewYear": "National",
    "MartinLutherKingDay": "National",
    "LentStart": "Religious",
    "LentWeek2": "Religious",
    "Purim End": "Religious",
    "OrthodoxEaster": "Religious",
    "Pesach End": "Religious",
    "Ramadan starts": "Religious",
    "Eid al-Fitr": "Religious",
    "EidAlAdha": "Religious",
    "Chanukah End": "Religious",
    "OrthodoxChristmas": "Religious",
}
EVENT_NAMES = sorted(EVENT_TYPE)
FROM_FILE_ONLY = ("NBAFinalsStart", "NBAFinalsEnd")
# Events whose weeks around them get their own position feature (weeks before / after).
MAJOR = ("Christmas", "Thanksgiving", "Easter", "SuperBowl", "IndependenceDay", "Halloween")
# Days of the month on which SNAP benefits are paid out, as coded in the M5 calendar.
SNAP_DAYS = {
    "CA": frozenset(range(1, 11)),
    "TX": frozenset((1, 3, 5, 6, 7, 9, 11, 12, 13, 15)),
    "WI": frozenset((2, 3, 5, 6, 8, 9, 11, 12, 14, 15)),
}
# Walmart stores are closed on Christmas Day; the M5 sales of that day are (close to) zero.
CLOSED = ((12, 25),)


def easter(year: int) -> dt.date:
    """Western Easter Sunday (Gregorian computus, Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return dt.date(year, month, day + 1)


def orthodox_easter(year: int) -> dt.date:
    """Orthodox Easter Sunday as a Gregorian date (Julian computus; valid 1900-2099)."""
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    return dt.date(year, month, day + 1) + dt.timedelta(days=13)


def nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    """The n-th `weekday` of a month (Monday = 0); n = -1 gives the last one."""
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def _hebrew(year: int, month: int, day: int) -> dt.date:
    return dt.date(*hebrew.to_gregorian(year, month, day))


def _islamic(year: int, month: int, day: int) -> dt.date:
    return dt.date(*islamic.to_gregorian(year, month, day))


def rule_events(start: dt.date, end: dt.date) -> pd.DataFrame:
    """Every rule-based event between `start` and `end` (inclusive): date, name, type."""
    rows: list[tuple[dt.date, str]] = []
    for year in range(start.year - 1, end.year + 2):
        for name, (month, day) in FIXED.items():
            rows.append((dt.date(year, month, day), name))
        for name, (month, weekday, n) in NTH_WEEKDAY.items():
            rows.append((nth_weekday(year, month, weekday, n), name))
        e = easter(year)
        rows.append((e, "Easter"))
        rows.append((e - dt.timedelta(days=46), "LentStart"))  # Ash Wednesday
        rows.append((e - dt.timedelta(days=39), "LentWeek2"))
        rows.append((orthodox_easter(year), "OrthodoxEaster"))
        hy = year + 3760  # the Hebrew year that holds this spring
        rows.append((_hebrew(hy, 13 if hebrew.leap(hy) else 12, 14), "Purim End"))
        rows.append((_hebrew(hy, 1, 22), "Pesach End"))
        rows.append((_hebrew(hy + 1, 9, 25) + dt.timedelta(days=7), "Chanukah End"))  # eighth day
        for iy in (year - 580, year - 579, year - 578):  # Islamic years that can touch this year
            rows.append((_islamic(iy, 9, 1), "Ramadan starts"))
            rows.append((_islamic(iy, 10, 1), "Eid al-Fitr"))
            rows.append((_islamic(iy, 12, 10), "EidAlAdha"))
    out = pd.DataFrame(rows, columns=["date", "name"]).drop_duplicates()
    out = out[(out["date"] >= start) & (out["date"] <= end)].sort_values(["date", "name"]).reset_index(drop=True)
    out["type"] = out["name"].map(EVENT_TYPE)
    return out


def file_events(cal: pd.DataFrame) -> pd.DataFrame:
    """Events listed in the M5 calendar file (both event columns): date, name, type."""
    parts = []
    for k in (1, 2):
        part = cal[["date", f"event_name_{k}", f"event_type_{k}"]].dropna()
        part.columns = ["date", "name", "type"]
        parts.append(part)
    out = pd.concat(parts, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"]).dt.date
    return out.sort_values(["date", "name"]).reset_index(drop=True)


def week_start(day: dt.date) -> dt.date:
    """Saturday that opens the Walmart week of `day`."""
    return day - dt.timedelta(days=(day.weekday() - SAT) % 7)


def validate(cal: pd.DataFrame) -> dict:
    """Compare the rules with the calendar file on the dates the file covers."""
    truth = file_events(cal)
    start, end = truth["date"].min(), pd.to_datetime(cal["date"]).dt.date.max()
    first_day = pd.to_datetime(cal["date"]).dt.date.min()
    truth = truth[~truth["name"].isin(FROM_FILE_ONLY)]
    rules = rule_events(first_day, end)
    t_day = set(zip(truth["date"], truth["name"]))
    r_day = set(zip(rules["date"], rules["name"]))
    t_week = {(week_start(d), n) for d, n in t_day}
    r_week = {(week_start(d), n) for d, n in r_day}
    types_ok = all(EVENT_TYPE[n] == t for n, t in zip(truth["name"], truth["type"]))
    snap = {}
    days = pd.to_datetime(cal["date"]).dt.day
    for state, pay_days in SNAP_DAYS.items():
        col = f"snap_{state}"
        if col in cal:
            snap[state] = bool((days.isin(pay_days).astype(int) == cal[col]).all())
    return {
        "first_day": str(first_day),
        "last_day": str(end),
        "first_event": str(start),
        "events_in_file": len(t_day),
        "same_day": len(t_day & r_day),
        "same_week": len(t_week & r_week),
        "only_in_file": sorted(f"{d} {n}" for d, n in t_day - r_day),
        "only_in_rules": sorted(f"{d} {n}" for d, n in r_day - t_day),
        "week_mismatches": sorted(f"{d} {n}" for d, n in t_week ^ r_week),
        "types_match": bool(types_ok),
        "snap_rule_matches": snap,
    }


def week_table(first_start: dt.date, n_weeks: int, cal: pd.DataFrame, state: str = "CA") -> pd.DataFrame:
    """One row per Walmart week (Saturday to Friday) from `first_start` on.

    Events come from the calendar file for the days it covers and from the
    rules after its last day. Columns: t (1-based), week_start, week_end,
    in_file, snap_days, closed_days, events (list of (date, name, type)).
    """
    if first_start.weekday() != SAT:
        raise ValueError("a Walmart week starts on a Saturday")
    cal_days = pd.to_datetime(cal["date"]).dt.date
    file_last = cal_days.max()
    last_day = first_start + dt.timedelta(days=7 * n_weeks - 1)
    from_file = file_events(cal)
    from_rules = rule_events(file_last + dt.timedelta(days=1), max(last_day, file_last + dt.timedelta(days=1)))
    events = pd.concat([from_file, from_rules], ignore_index=True)
    events = events[(events["date"] >= first_start) & (events["date"] <= last_day)]
    by_week: dict[int, list] = {}
    for d, name, typ in zip(events["date"], events["name"], events["type"]):
        by_week.setdefault((d - first_start).days // 7, []).append((d, name, typ))
    pay_days = SNAP_DAYS[state]
    rows = []
    for w in range(n_weeks):
        start = first_start + dt.timedelta(days=7 * w)
        days = [start + dt.timedelta(days=k) for k in range(7)]
        rows.append(
            {
                "t": w + 1,
                "week_start": start,
                "week_end": days[-1],
                "in_file": days[-1] <= file_last,
                "snap_days": sum(d.day in pay_days for d in days),
                "closed_days": sum((d.month, d.day) in CLOSED for d in days),
                "events": sorted(by_week.get(w, [])),
            }
        )
    return pd.DataFrame(rows)


def event_features(weeks: pd.DataFrame) -> pd.DataFrame:
    """Numeric calendar features per week: one flag per event, counts per type, position around major events."""
    n = len(weeks)
    out = {}
    names = [[e[1] for e in ev] for ev in weeks["events"]]
    types = [[e[2] for e in ev] for ev in weeks["events"]]
    for name in EVENT_NAMES:
        out["ev_" + name.replace(" ", "_").replace("'", "")] = np.array([name in w for w in names], dtype=np.float32)
    for typ in ("Sporting", "Cultural", "National", "Religious"):
        out["n_" + typ.lower()] = np.array([w.count(typ) for w in types], dtype=np.float32)
    for name in MAJOR:
        hits = np.flatnonzero([name in w for w in names])
        rel = np.full(n, 9.0, dtype=np.float32)  # 9 = no such event within three weeks
        for i in range(n):
            if len(hits):
                d = i - hits[np.argmin(np.abs(hits - i))]
                if abs(d) <= 3:
                    rel[i] = d
        out["rel_" + name] = rel
    out["snap_days"] = weeks["snap_days"].to_numpy(dtype=np.float32)
    out["closed_days"] = weeks["closed_days"].to_numpy(dtype=np.float32)
    return pd.DataFrame(out)
