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


# ----------------------------------------------------------------------------- the choices of a calibration
def test_default_choices_leave_the_cache_identity_as_it_was():
    """Forecasts cached before the algorithm and the groups could be chosen must stay valid."""
    identity = ym.cache_identity(ym.ModelConfig())
    assert list(identity) == ["max_iter", "learning_rate", "max_leaf_nodes", "min_samples_leaf", "l2_regularization",
                              "origin_step", "dense_horizons", "long_share", "first_origin", "seed"]
    chosen = ym.cache_identity(ym.ModelConfig(learner="glm_poisson", groups=("season", "level")))
    assert chosen["learner"] == "glm_poisson" and chosen["groups"] == ["level", "season"]
    assert {k: v for k, v in chosen.items() if k not in ("learner", "groups")} == identity


def test_choices_are_checked_and_put_in_one_order():
    assert ym.ModelConfig().learner == ym.LEARNERS[0] and ym.ModelConfig().groups == tuple(ym.GROUPS)
    assert ym.ModelConfig(groups=("events", "level")).groups == ("level", "events")
    for bad in ({"learner": "lightgbm"}, {"groups": ()}, {"groups": ("level", "weather")}, {"groups": ("level", "level")}):
        with pytest.raises(ValueError):
            ym.ModelConfig(**bad)


def test_every_variable_is_in_one_group(fb):
    columns = ym.group_columns(fb.names)
    assert set(columns) == set(ym.GROUPS)
    assert sorted(j for cols in columns.values() for j in cols) == list(range(len(fb.names)))
    assert ym.used_columns(fb.names, ym.ModelConfig()) is None
    kept = ym.used_columns(fb.names, ym.ModelConfig(groups=("season", "calendar")))
    assert kept == sorted(columns["season"] + columns["calendar"])


@pytest.mark.parametrize("learner", ym.LEARNERS)
def test_a_group_left_out_is_never_shown_to_the_learner(fb, learner):
    cfg = ym.ModelConfig(max_iter=25, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5, learner=learner, groups=("level", "season"))
    model = ym.fit(fb, T, cfg)
    columns = ym.group_columns(fb.names)
    assert model.columns_ == sorted(columns["level"] + columns["season"])
    X, level, _, _, _ = fb.block(T, np.arange(1, 53))
    scrambled = X.copy()
    dropped = [j for g in ("assortment", "climate", "events", "calendar") for j in columns[g]]
    scrambled[:, dropped] = np.random.default_rng(3).normal(size=(len(X), len(dropped))) * 1e6  # whatever stands there
    assert np.array_equal(ym.raw_predict(model, X), ym.raw_predict(model, scrambled))
    kept = scrambled.copy()
    kept[:, columns["level"]] = X[::-1][:, columns["level"]]  # while a group it was given does matter
    assert not np.array_equal(ym.raw_predict(model, X), ym.raw_predict(model, kept))


def test_every_learner_trains_on_the_same_rows_and_never_forecasts_below_zero(fb):
    rows_used, plans = [], {}
    for learner in ym.LEARNERS:
        model = ym.fit(fb, T, ym.ModelConfig(max_iter=25, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5, learner=learner))
        rows, pred = ym.predict(model, fb, T)
        assert pred.shape == (len(rows), 52) and np.isfinite(pred).all() and (pred >= 0).all(), learner
        level = fb.level(T, rows)
        assert np.corrcoef(pred.mean(axis=1), level)[0, 1] > 0.9, learner  # big sellers stay big sellers
        rows_used.append(model.n_rows_)
        plans[learner] = pred
    assert len(set(rows_used)) == 1
    assert not np.array_equal(plans["boosting_poisson"], plans["boosting_squared"])
    assert not np.array_equal(plans["boosting_poisson"], plans["glm_poisson"])


def test_poisson_regression_prepares_new_rows_with_what_it_learned_in_training():
    rng = np.random.default_rng(5)
    n = 4000
    X = np.column_stack([rng.normal(10, 2, n), rng.exponential(1.0, n), rng.integers(0, 3, n).astype(float), rng.normal(0, 1, n)]).astype(np.float32)
    X[rng.random(n) < 0.1, 1] = np.nan  # a variable with gaps
    y = np.exp(0.1 * (X[:, 0] - 10) + 0.3 * (X[:, 2] == 1) + 0.2 * X[:, 3])
    model = ym.PoissonGLM(categorical=[2]).fit(X, y, sample_weight=np.ones(n))
    known = X[np.isfinite(X[:, 1]), 1]
    assert model.numeric_ == [0, 1, 3] and model.flagged_ == [1] and [list(v) for v in model.levels_] == [[0.0, 1.0, 2.0]]
    assert model.median_[1] == pytest.approx(np.quantile(known, 0.5)) and model.high_[1] == pytest.approx(np.quantile(known, 1 - ym.GLM_TAIL))
    assert model.n_columns_ == 3 + 1 + 3 and model.n_iter_ >= 1
    design = model._design(X, learn=False)
    assert np.abs(design[:, :3].mean(axis=0)).max() < 1e-3 and np.abs(design[:, :3].std(axis=0) - 1).max() < 1e-3
    assert set(np.unique(design[:, 3])) == {0.0, 1.0} and design[:, 3].sum() == np.isnan(X[:, 1]).sum()
    assert (design[:, 4:].sum(axis=1) == 1).all()
    # new rows: an extreme value is pulled in to the edge seen in training, a gap becomes the training median,
    # and a level never seen in training gets no column of its own
    new = np.array([[10.0, 1e9, 1.0, 0.0], [10.0, np.nan, 7.0, 0.0]], dtype=np.float32)
    again = model._design(new, learn=False)
    assert again[0, 1] == pytest.approx((model.high_[1] - model.mean_[1]) / model.spread_[1], rel=1e-5)
    assert again[1, 1] == pytest.approx((model.median_[1] - model.mean_[1]) / model.spread_[1], rel=1e-5) and again[1, 3] == 1.0
    assert again[1, 4:].sum() == 0 and again[0, 4:].tolist() == [0.0, 1.0, 0.0]
    stats = (model.median_.copy(), model.low_.copy(), model.high_.copy(), model.mean_.copy(), model.spread_.copy())
    model.predict(new)
    for before, after in zip(stats, (model.median_, model.low_, model.high_, model.mean_, model.spread_)):
        assert np.array_equal(before, after)  # forecasting teaches it nothing
    truth = np.exp(0.3)
    assert model.predict(np.array([[10.0, 1.0, 1.0, 0.0]], dtype=np.float32))[0] == pytest.approx(truth, rel=0.03)
    assert model.predict(np.array([[10.0, 1.0, 0.0, 0.0]], dtype=np.float32))[0] == pytest.approx(1.0, rel=0.03)


def test_poisson_regression_that_does_not_converge_is_an_error(monkeypatch):
    import warnings

    from sklearn.exceptions import ConvergenceWarning

    def fit(self, X, y, sample_weight=None):
        warnings.warn("did not converge", ConvergenceWarning)
        return self

    monkeypatch.setattr(ym.PoissonRegressor, "fit", fit)
    rng = np.random.default_rng(1)
    with pytest.raises(ConvergenceWarning):
        ym.PoissonGLM(categorical=[]).fit(rng.normal(size=(50, 2)).astype(np.float32), np.ones(50))
