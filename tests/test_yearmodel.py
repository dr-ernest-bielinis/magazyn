"""The plan model: features without look-ahead, training rows inside the cutoff, reproducible forecasts."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from magazyn import yearmodel as ym

CALENDAR = Path(__file__).parent / "data" / "calendar.csv"
T, N = 150, 40
FAST = ym.ModelConfig(max_iter=25, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5)


@pytest.fixture(scope="module")
def drivers() -> ym.Drivers:
    cal = pd.read_csv(CALENDAR, parse_dates=["date"])
    return ym.build_drivers(dt.date(2011, 1, 29), T + ym.HORIZON, cal)


def _panel(seed: int = 11):
    rng = np.random.default_rng(seed)
    week = np.arange(T)
    season = 1 + 0.4 * np.sin(2 * np.pi * week / 52)
    base = rng.uniform(0.3, 30, size=(N, 1))
    units = rng.poisson(base * season[None, :]).astype(float)
    launch = np.where(np.arange(N) % 4 == 0, rng.integers(5, 90, size=N), 0)
    units[week[None, :] < launch[:, None]] = 0
    price = np.tile(rng.uniform(1, 20, size=(N, 1)), (1, T))
    price[week[None, :] < launch[:, None]] = np.nan
    return units, price, np.arange(N) % 3, np.arange(N) % 2


@pytest.fixture(scope="module")
def fb(drivers) -> ym.FeatureBuilder:
    return ym.FeatureBuilder(*_panel(), drivers)


def test_drivers_cover_history_and_plan_year(drivers):
    assert drivers.X.shape == (T + ym.HORIZON, len(drivers.names))
    assert np.isfinite(drivers.X).all()
    for name in ("day_length", "radiation", "snap_days", "closed_days", "ev_Christmas", "rel_Easter", "sin1", "month"):
        assert name in drivers.names


def test_block_shapes_names_and_target(fb):
    o, horizons = 100, np.arange(1, 53)
    X, level, target, rows, h = fb.block(o, horizons)
    n_e = int(fb.eligible(o).sum())
    assert X.shape == (n_e * 52, len(fb.names)) and X.dtype == np.float32
    assert len(set(fb.names)) == len(fb.names)
    assert len(level) == len(target) == len(rows) == len(h) == n_e * 52
    known = np.isfinite(target)
    assert known.sum() == n_e * (T - o)  # only target weeks inside the data have a target
    i, hh = rows[known][7], h[known][7]
    assert target[known][7] * level[known][7] == pytest.approx(fb.y[i, o + hh - 1])
    assert level[0] == pytest.approx(fb.y[rows[0], max(fb.first[rows[0]], o - 52) : o].mean())
    assert (X[:, fb.names.index("horizon")] == h).all()


def test_eligibility_needs_history_and_recent_sales(fb):
    o = 100
    ok = fb.eligible(o)
    assert (fb.first[ok] <= o - ym.MIN_HISTORY).all()
    assert (fb.y[ok, o - 52 : o].sum(axis=1) > 0).all()
    young = fb.first > o - ym.MIN_HISTORY
    assert not ok[young].any()


def test_features_do_not_see_the_future(drivers):
    """Whatever happens from the origin on must leave every feature of that origin unchanged."""
    units, price, dept, cat = _panel()
    o = 98
    a = ym.FeatureBuilder(units, price, dept, cat, drivers)
    changed_units, changed_price = units.copy(), price.copy()
    changed_units[:, o:] = changed_units[:, o:] * 7 + 3
    changed_price[:, o:] = 99.0
    b = ym.FeatureBuilder(changed_units, changed_price, dept, cat, drivers)
    assert (a.eligible(o) == b.eligible(o)).all()
    Xa, la, ta, ra, _ = a.block(o, np.arange(1, 53))
    Xb, lb, tb, rb, _ = b.block(o, np.arange(1, 53))
    assert (ra == rb).all() and np.array_equal(la, lb)
    assert np.array_equal(Xa, Xb, equal_nan=True)
    assert not np.array_equal(ta, tb, equal_nan=True)  # the targets, of course, did change


def test_training_rows_stay_inside_the_cutoff(drivers):
    """A model for a fold must not train on anything from the fold's test weeks."""
    units, price, dept, cat = _panel()
    cutoff = 98
    poisoned = units.copy()
    poisoned[:, cutoff:] = 1e9
    X1, y1, w1 = ym.training_set(ym.FeatureBuilder(units, price, dept, cat, drivers), cutoff, FAST)
    X2, y2, w2 = ym.training_set(ym.FeatureBuilder(poisoned, price, dept, cat, drivers), cutoff, FAST)
    assert np.array_equal(X1, X2, equal_nan=True) and np.array_equal(y1, y2) and np.array_equal(w1, w2)
    assert np.isfinite(y1).all() and (y1 >= 0).all() and w1.mean() == pytest.approx(1.0)
    horizon = X1[:, ym.FeatureBuilder(units, price, dept, cat, drivers).names.index("horizon")]
    assert horizon.min() == 1 and horizon.max() == 52


def test_fold_forecast_ignores_later_data(drivers):
    units, price, dept, cat = _panel()
    o = 98
    later = units.copy()
    later[:, o:] = 0
    rows_a, pred_a = ym.predict(ym.fit(ym.FeatureBuilder(units, price, dept, cat, drivers), o, FAST), ym.FeatureBuilder(units, price, dept, cat, drivers), o)
    fb_b = ym.FeatureBuilder(later, price, dept, cat, drivers)
    rows_b, pred_b = ym.predict(ym.fit(fb_b, o, FAST), fb_b, o)
    assert (rows_a == rows_b).all() and np.array_equal(pred_a, pred_b)


def test_fit_is_reproducible_and_forecasts_are_sane(fb):
    m1, m2 = ym.fit(fb, T, FAST), ym.fit(fb, T, FAST)
    rows, pred = ym.predict(m1, fb, T)
    _, again = ym.predict(m2, fb, T)
    assert np.array_equal(pred, again)
    assert pred.shape == (len(rows), 52) and np.isfinite(pred).all() and (pred >= 0).all()
    level = fb.level(T, rows)
    assert np.corrcoef(pred.mean(axis=1), level)[0, 1] > 0.9  # big sellers stay big sellers
    assert 0.5 < pred.sum() / (level.sum() * 52) < 2.0


def test_one_week_fitted_values(fb):
    model = ym.fit(fb, T, FAST)
    fitted = ym.fitted_one_week(model, fb, FAST.first_origin, T - 1)
    assert fitted.shape == fb.y.shape
    assert np.isnan(fitted[:, : FAST.first_origin]).all()
    ok = np.isfinite(fitted)
    assert ok[:, FAST.first_origin :].mean() > 0.7
    for t in (40, 90, 149):  # exactly the products that are forecast from that origin
        assert (ok[:, t] == fb.eligible(t)).all()
    weekly_actual, weekly_fit = np.where(ok, fb.y, 0).sum(axis=0)[60:], np.where(ok, fitted, 0).sum(axis=0)[60:]
    assert np.corrcoef(weekly_actual, weekly_fit)[0, 1] > 0.8
