"""The macro-economic variables: the files that were read, the publication rule, no look-ahead, and a model
that does not choose them left exactly as it was."""

from __future__ import annotations

import datetime as dt
import hashlib
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from magazyn import macro as mc
from magazyn import yearmodel as ym

CALENDAR = Path(__file__).parent / "data" / "calendar.csv"
FIRST = dt.date(2011, 1, 29)  # the first Walmart week of the M5 data
T, N = 150, 40
FAST = ym.ModelConfig(max_iter=25, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5)
WITH_MACRO = ym.ModelConfig(max_iter=25, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5, groups=(*ym.BASE_GROUPS, "macro"))


def month(year: int, m: int) -> int:
    return mc.month_index(dt.date(year, m, 1))


def _panel(seed: int = 11):
    rng = np.random.default_rng(seed)
    week = np.arange(T)
    base = rng.uniform(0.3, 30, size=(N, 1))
    units = rng.poisson(base * (1 + 0.4 * np.sin(2 * np.pi * week / 52))[None, :]).astype(float)
    price = np.tile(rng.uniform(1, 20, size=(N, 1)), (1, T))
    return units, price, np.arange(N) % 3, np.arange(N) % 2


@pytest.fixture(scope="module")
def drivers() -> ym.Drivers:
    return ym.build_drivers(FIRST, T + ym.HORIZON, pd.read_csv(CALENDAR, parse_dates=["date"]))


@pytest.fixture(scope="module")
def table() -> np.ndarray:
    return mc.origin_table(FIRST, T + 1)


# ------------------------------------------------------------------ the files
def test_the_files_are_the_ones_recorded():
    src = mc.sources()
    assert [entry["id"] for entry in src["series"]] == list(mc.SERIES) and src["lag_months"] == mc.LAG_MONTHS
    series = mc.load_series()
    for entry in src["series"]:
        data = (mc._folder() / f"{entry['id']}.csv").read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"] and len(data) == entry["bytes"]
        values = series[entry["id"]]
        assert len(values) == entry["rows"] and all(math.isfinite(v) and v > 0 for v in values.values())
        months = sorted(values)
        assert months == list(range(months[0], months[-1] + 1))  # every month once, none missing
        first, last = dt.date.fromisoformat(entry["first"]), dt.date.fromisoformat(entry["last"])
        assert (months[0], months[-1]) == (mc.month_index(first), mc.month_index(last))
        assert "Not Seasonally Adjusted" in entry["units"] and entry["page"].endswith("/" + entry["id"])


def test_a_file_that_was_changed_is_refused(tmp_path, monkeypatch):
    for name in ("sources.json", *(f"{s}.csv" for s in mc.SERIES)):
        (tmp_path / name).write_bytes((mc._folder() / name).read_bytes())
    monkeypatch.setattr(mc, "_folder", lambda: tmp_path)
    assert set(mc.load_series()) == set(mc.SERIES)
    text = (tmp_path / "CPIAUCNS.csv").read_text()
    (tmp_path / "CPIAUCNS.csv").write_text(text.replace("238.132", "238.133"))
    with pytest.raises(ValueError, match="CPIAUCNS.csv is not the file recorded"):
        mc.load_series()


# ------------------------------------------------------------------ the rule
def test_a_month_is_used_from_the_first_day_of_the_second_month_after_it():
    assert mc.latest_usable(dt.date(2016, 3, 1)) == month(2016, 1)  # January's value: from 1 March
    assert mc.latest_usable(dt.date(2016, 2, 29)) == month(2015, 12)  # a day earlier: December's
    assert mc.latest_usable(dt.date(2016, 5, 21)) == month(2016, 3)  # the day of the published plan
    assert mc.latest_usable(dt.date(2016, 1, 2)) == month(2015, 11)  # across the turn of a year


def test_values_on_the_day_of_the_plan_by_hand():
    """21 May 2016: the last usable month is March 2016. The figures are those of the three files."""
    expected = [
        (5.3 + 5.2 + 5.1) / 3 - (6.1 + 5.8 + 5.6) / 3,  # unemployment, January to March 2016 against 2015
        238.132 / 236.119 - 1,  # price index, March 2016 over March 2015
        math.log(1.969 / 2.464),  # fuel, March 2016 over March 2015
        math.log(((1.949 + 1.764 + 1.969) / 3) / ((2.290 + 2.158 + 2.038) / 3)),  # January to March over October to December
    ]
    assert mc.indicators(dt.date(2016, 5, 21)) == pytest.approx(expected, rel=1e-12)
    assert len(mc.NAMES) == len(expected)


def test_no_value_of_a_month_that_was_not_published():
    """Whatever the later months hold, the variables of a day do not move; the last usable month does move them."""
    day = dt.date(2014, 8, 23)
    last = mc.latest_usable(day)
    series = mc.load_series()
    before = mc.indicators(day, series)
    later = {name: {m: (v if m <= last else v * 9 + 5) for m, v in values.items()} for name, values in series.items()}
    assert np.array_equal(mc.indicators(day, later), before)
    at_edge = {name: {m: (v if m != last else v * 1.5) for m, v in values.items()} for name, values in series.items()}
    assert (mc.indicators(day, at_edge) != before).all()


def test_the_table_of_origins_follows_the_weeks(table):
    assert table.shape == (T + 1, len(mc.NAMES)) and np.isfinite(table).all()
    for o in (0, 1, 57, T):
        assert np.array_equal(table[o], mc.indicators(FIRST + dt.timedelta(days=7 * o)))
    # a month has four or five Saturdays: the values change with the month, not with the week
    changes = (np.abs(np.diff(table, axis=0)).sum(axis=1) > 0).sum()
    assert T / 5 - 1 <= changes <= T / 4 + 1


def test_a_day_the_files_do_not_cover_is_an_error():
    with pytest.raises(ValueError, match="read the series from FRED again"):
        mc.indicators(dt.date(2019, 6, 1))
    with pytest.raises(ValueError, match="2008-"):
        mc.indicators(dt.date(2010, 2, 1))


# ------------------------------------------------------------------ in the model
def test_macro_columns_come_last_and_leave_the_others_as_they_were(drivers, table):
    panel = _panel()
    plain, wide = ym.FeatureBuilder(*panel, drivers), ym.FeatureBuilder(*panel, drivers, table)
    assert plain.macro is None and plain.names == wide.names[: len(plain.names)] and wide.names[len(plain.names) :] == list(mc.NAMES)
    assert ym.group_columns(plain.names)["macro"] == []
    assert ym.group_columns(wide.names)["macro"] == list(range(len(plain.names), len(wide.names)))
    for o in (60, T):
        Xp, lp, tp, rp, hp = plain.block(o, np.arange(1, 53))
        Xw, lw, tw, rw, hw = wide.block(o, np.arange(1, 53))
        assert np.array_equal(Xp, Xw[:, : len(plain.names)], equal_nan=True) and np.array_equal(tp, tw, equal_nan=True)
        assert np.array_equal(lp, lw) and (rp == rw).all() and (hp == hw).all()
        assert np.array_equal(Xw[:, len(plain.names) :], np.tile(table[o].astype(np.float32), (len(Xw), 1)))


def test_macro_table_is_checked(drivers, table):
    panel = _panel()
    for bad in (table[:T], table[:, :3], np.where(np.arange(T + 1)[:, None] == 5, np.nan, table)):
        with pytest.raises(ValueError, match="macro must hold"):
            ym.FeatureBuilder(*panel, drivers, bad)


def test_choosing_macro_without_its_columns_is_an_error(drivers):
    with pytest.raises(ValueError, match="uses macro"):
        ym.fit(ym.FeatureBuilder(*_panel(), drivers), 98, WITH_MACRO)


def test_a_fold_never_reads_macro_values_of_a_later_plan(drivers, table):
    """The forecast from an origin depends on the macro values up to that origin and on nothing after it."""
    panel, o = _panel(), 98
    later = table.copy()
    later[o + 1 :] = later[o + 1 :] * -3 + 7
    a, b = ym.FeatureBuilder(*panel, drivers, table), ym.FeatureBuilder(*panel, drivers, later)
    Xa, ya, wa = ym.training_set(a, o, WITH_MACRO)
    Xb, yb, wb = ym.training_set(b, o, WITH_MACRO)
    assert np.array_equal(Xa, Xb, equal_nan=True) and np.array_equal(ya, yb) and np.array_equal(wa, wb)
    rows_a, pred_a = ym.predict(ym.fit(a, o, WITH_MACRO), a, o)
    rows_b, pred_b = ym.predict(ym.fit(b, o, WITH_MACRO), b, o)
    assert (rows_a == rows_b).all() and np.array_equal(pred_a, pred_b)
    earlier = table.copy()
    earlier[:o] = earlier[:o] * -3 + 7  # while what was known before the origin is what the model learns from
    Xc, yc, _ = ym.training_set(ym.FeatureBuilder(*panel, drivers, earlier), o, WITH_MACRO)
    macro = ym.group_columns(a.names)["macro"]
    rest = [j for j in range(len(a.names)) if j not in macro]
    assert np.array_equal(Xc[:, rest], Xa[:, rest], equal_nan=True) and np.array_equal(yc, ya)
    assert (Xc[:, macro] != Xa[:, macro]).all()


@pytest.mark.parametrize("learner", ym.LEARNERS)
def test_a_model_that_does_not_choose_macro_is_the_model_without_it(drivers, table, learner):
    panel = _panel()
    cfg = ym.ModelConfig(max_iter=25, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5, learner=learner)
    plain, wide = ym.FeatureBuilder(*panel, drivers), ym.FeatureBuilder(*panel, drivers, table)
    assert ym.used_columns(plain.names, cfg) is None and ym.used_columns(wide.names, cfg) == list(range(len(plain.names)))
    rows_p, pred_p = ym.predict(ym.fit(plain, 98, cfg), plain, 98)
    rows_w, pred_w = ym.predict(ym.fit(wide, 98, cfg), wide, 98)
    assert (rows_p == rows_w).all() and np.array_equal(pred_p, pred_w)


@pytest.mark.parametrize("learner", ym.LEARNERS)
def test_every_learner_can_be_given_macro(drivers, table, learner):
    cfg = ym.ModelConfig(max_iter=25, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5, learner=learner,
                         groups=("level", "season", "macro"))
    wide = ym.FeatureBuilder(*_panel(), drivers, table)
    model = ym.fit(wide, T, cfg)
    columns = ym.group_columns(wide.names)
    assert model.columns_ == sorted(columns["level"] + columns["season"] + columns["macro"])
    rows, pred = ym.predict(model, wide, T)
    assert np.isfinite(pred).all() and (pred >= 0).all()


def test_macro_is_a_choice_and_never_the_default():
    assert ym.ModelConfig().groups == ym.BASE_GROUPS == tuple(g for g in ym.GROUPS if g != "macro")
    assert "groups" not in ym.cache_identity(ym.ModelConfig())
    chosen = ym.ModelConfig(groups=("macro", "level"))
    assert chosen.groups == ("level", "macro") and ym.cache_identity(chosen)["groups"] == ["level", "macro"]
