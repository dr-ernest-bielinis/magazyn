"""The weekly shape of a plan year: calendar effects, calendar change, the season line, and the reconciliation of products."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from magazyn import yearmodel as ym, yearshape as ys

CAL = pd.read_csv(Path(__file__).parent / "data" / "calendar.csv", parse_dates=["date"])
N_WEEKS = 277 + 52


@pytest.fixture(scope="module")
def design():
    return ys.calendar_design(ym.build_drivers(dt.date(2011, 1, 29), N_WEEKS, CAL, "CA"))


def _col(design, name):
    return design.D[:, design.names.index(name)]


def test_design_columns(design):
    assert design.D.shape == (N_WEEKS, 2 * ys.FOURIER + 2 + 30 + 6 * len(ys.LEADS))
    assert design.calendar.sum() == 2 + 30 + 6 * len(ys.LEADS) and not design.calendar[: 2 * ys.FOURIER].any()
    # the season curve, the SNAP days and the closed day are estimated freely; event effects are shrunk
    free = [n for n, pen in zip(design.names, design.penalty) if pen == 0]
    assert free == [f"{f}{k}" for k in range(1, ys.FOURIER + 1) for f in ("sin", "cos")] + ["snap_days", "closed_days"]
    assert _col(design, "closed_days").sum() == 6  # 25 December of 2011 to 2016
    assert set(np.unique(_col(design, "snap_days"))) <= set(range(8))
    assert _col(design, "Christmas-1").sum() == 6 and _col(design, "ev_Thanksgiving").sum() == 6


def _series(design, seed=0, noise=0.02):
    """Weekly sales with known effects: +2% per SNAP day, -12% in the week with the closed day, -8% at Thanksgiving."""
    rng = np.random.default_rng(seed)
    t = np.arange(N_WEEKS)
    log = (np.log(1000) + 0.001 * t + 0.10 * _col(design, "sin1") + 0.02 * _col(design, "snap_days")
           - 0.12 * _col(design, "closed_days") - 0.08 * _col(design, "ev_Thanksgiving") + rng.normal(0, noise, N_WEEKS))
    return np.exp(log)


def test_fit_recovers_known_calendar_effects(design):
    series = _series(design)
    beta = ys.fit_calendar(series, 277, design)
    coef = dict(zip(design.names, beta[1:]))
    assert coef["snap_days"] == pytest.approx(0.02, abs=0.003)
    assert coef["sin1"] == pytest.approx(0.10, abs=0.01)
    # the closed day and the Christmas flag share one week: only their sum is identified
    assert coef["closed_days"] + coef["ev_Christmas"] == pytest.approx(-0.12, abs=0.03)
    assert -0.08 < coef["ev_Thanksgiving"] < -0.02  # five occurrences, shrunk towards zero


def test_fit_does_not_read_the_future(design):
    series = _series(design)
    changed = series.copy()
    changed[200:] *= 3.0
    assert np.array_equal(ys.fit_calendar(series, 200, design), ys.fit_calendar(changed, 200, design))
    assert not np.array_equal(ys.fit_calendar(series, 230, design), ys.fit_calendar(changed, 230, design))  # the check can fail


def test_short_or_empty_history_gives_no_effects(design):
    series = _series(design)
    assert ys.fit_calendar(series, ys.MIN_WEEKS + 2 * ys.HALF - 1, design) is None
    assert ys.fit_calendar(series, ys.MIN_WEEKS + 2 * ys.HALF, design) is not None
    assert ys.fit_calendar(np.zeros(N_WEEKS), 277, design) is None
    assert np.array_equal(ys.calendar_change(None, design, np.arange(277, 329)), np.ones(52))


def test_calendar_change_is_one_where_the_calendar_repeats(design):
    beta = ys.fit_calendar(_series(design), 277, design)
    t_new = np.arange(277, 329)
    change = ys.calendar_change(beta, design, t_new)
    same = (design.D[t_new][:, design.calendar] == design.D[t_new - 52][:, design.calendar]).all(axis=1)
    assert same.sum() > 5 and (~same).sum() > 10
    assert (change[same] == 1.0).all()
    assert (change[~same] != 1.0).any() and (change > 0.5).all() and (change < 2.0).all()
    # Christmas 2015 fell on a Friday, Christmas 2016 on a Sunday: the closed day moves one Walmart week later
    closed_new, closed_old = _col(design, "closed_days")[t_new], _col(design, "closed_days")[t_new - 52]
    gains, loses = np.flatnonzero((closed_old == 1) & (closed_new == 0)), np.flatnonzero((closed_new == 1) & (closed_old == 0))
    assert len(gains) == 1 and len(loses) == 1 and loses[0] == gains[0] + 1
    assert change[loses[0]] < 1.0


def _toy():
    """Four departments: all three forecasts, no season line, no copy, and the model alone."""
    n, H = 7, ys.HORIZON
    rng = np.random.default_rng(2)
    model = rng.uniform(1, 20, size=(n, H))
    last = rng.poisson(8, size=(n, H)).astype(float)
    dept = np.array([0, 0, 0, 1, 1, 2, 3])
    in_plan = np.array([True, True, True, True, False, True, True])
    comparable = np.array([True, True, False, True, False, False, False])
    change = np.ones((4, H))
    change[0, 10], change[0, 11] = 0.8, 1.3
    profile = np.full((4, H), np.nan)
    for j in (0, 2):
        shares = rng.uniform(0.5, 1.5, H)
        profile[j] = shares / shares.sum()
    return model, last, in_plan, comparable, dept, change, profile


def test_shape_year_products_add_up_to_the_plan_line():
    model, last, in_plan, comparable, dept, change, profile = _toy()
    out, lines = ys.shape_year(model, last, in_plan, comparable, dept, change, profile)
    assert np.isnan(out[~in_plan]).all() and np.isfinite(out[in_plan]).all()
    assert lines["members"].tolist() == [3, 2, 2, 1]
    for j in range(4):
        m = in_plan & (dept == j)
        assert np.allclose(out[m].sum(axis=0), lines["plan"][j])
        assert np.allclose(lines["model"][j], model[m].sum(axis=0))
        for name in ("copy", "season", "plan"):  # every line keeps the model's yearly total
            assert lines[name][j].sum() == pytest.approx(model[m].sum())
    # the plan line is the mean of the forecasts a department has
    assert np.allclose(lines["plan"][0], (lines["model"][0] + lines["copy"][0] + lines["season"][0]) / 3)
    assert np.allclose(lines["plan"][1], (lines["model"][1] + lines["copy"][1]) / 2)
    assert np.allclose(lines["plan"][2], (lines["model"][2] + lines["season"][2]) / 2)
    assert np.allclose(lines["plan"][3], lines["model"][3]) and np.allclose(out[6], model[6])
    # within a week every product of a department is scaled by the same factor
    factor = out[:3] / model[:3]
    assert np.allclose(factor, factor[0])
    # department 0: comparable products 0 and 1 are copied, the young product 2 enters with the model's curve
    moved = last[:2].sum(axis=0) * change[0]
    copy0 = moved * model[:2].sum() / moved.sum() + model[2]
    assert np.allclose(lines["copy"][0], copy0)
    # the season line is the model's yearly total laid out by the season profile
    assert np.allclose(lines["season"][0], model[:3].sum() * profile[0])
    # a forecast a department does not have is shown as the model's curve
    assert np.allclose(lines["season"][1], lines["model"][1]) and np.allclose(lines["copy"][2], lines["model"][2])


def test_shape_year_members():
    model, last, in_plan, comparable, dept, change, profile = _toy()
    nobody, nothing = np.zeros(len(model), dtype=bool), np.full_like(profile, np.nan)
    as_model, lines = ys.shape_year(model, last, in_plan, nobody, dept, change, nothing)
    assert np.allclose(as_model[in_plan], model[in_plan]) and lines["members"].tolist() == [1, 1, 1, 1]
    _, lines = ys.shape_year(model, last, in_plan, comparable, dept, change, profile)
    # the calendar change moves the copy and nothing else
    _, flat = ys.shape_year(model, last, in_plan, comparable, dept, np.ones_like(change), profile)
    assert np.allclose(lines["copy"][1], flat["copy"][1])  # department 1 has no calendar change
    assert not np.allclose(lines["copy"][0], flat["copy"][0])
    assert np.allclose(lines["season"], flat["season"]) and np.allclose(lines["model"], flat["model"])
    # the season profile moves the season line and nothing else
    other = profile.copy()
    other[0] = np.roll(profile[0], 7)
    _, turned = ys.shape_year(model, last, in_plan, comparable, dept, change, other)
    assert np.allclose(lines["copy"], turned["copy"]) and not np.allclose(lines["season"][0], turned["season"][0])
    assert not np.allclose(lines["plan"][0], turned["plan"][0]) and np.allclose(lines["plan"][1:], turned["plan"][1:])
    # a profile with a missing week is no profile
    broken = profile.copy()
    broken[0, 5] = np.nan
    _, two = ys.shape_year(model, last, in_plan, comparable, dept, change, broken)
    assert two["members"].tolist() == [2, 2, 2, 1] and np.allclose(two["plan"][0], (two["model"][0] + two["copy"][0]) / 2)


def test_shape_year_by_hand():
    H = ys.HORIZON
    model = np.vstack([np.full(H, 10.0), np.full(H, 30.0)])  # the model: 40 a week, 2080 a year
    last = np.vstack([np.tile([6.0, 14.0], H // 2), np.tile([18.0, 42.0], H // 2)])  # last year: 24 and 56 alternating
    both, one = np.array([True, True]), np.array([0, 0])
    profile = np.tile([20.0, 60.0], H // 2)[None, :] / 2080  # the season line: 20 and 60 alternating
    out, lines = ys.shape_year(model, last, both, both, one, np.ones((1, H)), profile)
    # copy = last year's weeks scaled to 2080 a year: 24 and 56; season line = 2080 x profile: 20 and 60
    assert np.allclose(lines["copy"][0][:2], [24.0, 56.0]) and np.allclose(lines["season"][0][:2], [20.0, 60.0])
    # plan line = (40 + 24 + 20) / 3 = 28 and (40 + 56 + 60) / 3 = 52; products keep their shares of 1/4 and 3/4
    assert np.allclose(lines["plan"][0][:2], [28.0, 52.0])
    assert np.allclose(out[0][:2], [7.0, 13.0]) and np.allclose(out[1][:2], [21.0, 39.0])
    # without a season line the plan line is the mean of the two that are left: (40 + 24) / 2, (40 + 56) / 2
    out, lines = ys.shape_year(model, last, both, both, one, np.ones((1, H)), np.full((1, H), np.nan))
    assert np.allclose(lines["plan"][0][:2], [32.0, 48.0])
    assert np.allclose(out[0][:2], [8.0, 12.0]) and np.allclose(out[1][:2], [24.0, 36.0])


def test_season_profile_follows_season_and_calendar(design):
    beta = ys.fit_calendar(_series(design, noise=0.005), 277, design)
    t_new = np.arange(277, 329)
    profile = ys.season_profile(beta, design, t_new)
    assert profile.shape == (52,) and (profile > 0).all() and profile.sum() == pytest.approx(1.0)
    # the series was built with a season of 0.10 x sin1, +2% per SNAP day and a dip in the week of the closed day
    truth = np.exp(0.10 * _col(design, "sin1")[t_new] + 0.02 * _col(design, "snap_days")[t_new])
    plain = (_col(design, "closed_days")[t_new] == 0) & (_col(design, "ev_Thanksgiving")[t_new] == 0)
    ratio = profile[plain] / truth[plain]
    assert ratio.max() / ratio.min() < 1.03
    closed = int(np.flatnonzero(_col(design, "closed_days")[t_new] == 1)[0])
    assert profile[closed] < 0.95 * profile[closed - 3]
    # no regression, no profile
    assert np.isnan(ys.season_profile(None, design, t_new)).all()


def test_department_changes_use_only_the_past(design):
    rng = np.random.default_rng(4)
    base = _series(design, seed=1)
    y = np.vstack([base * s for s in (1.0, 0.5, 2.0)]) * rng.lognormal(0, 0.01, size=(3, N_WEEKS))
    dept = np.array([0, 0, 1])
    change, profile, betas = ys.department_changes(y[:, :277], dept, 2, 225, design)
    later = y[:, :277].copy()
    later[:, 225:] *= rng.uniform(0.5, 2.0, size=(3, 52))
    again, again_profile, _ = ys.department_changes(later, dept, 2, 225, design)
    assert np.array_equal(change, again) and np.array_equal(profile, again_profile)
    assert change.shape == (2, 52) and profile.shape == (2, 52) and all(b is not None for b in betas)
    assert np.allclose(profile.sum(axis=1), 1.0)
    # hindsight reads the weeks after the origin: it is a limit to compare with, never a forecast
    _, known, known_betas = ys.department_changes(y[:, :277], dept, 2, 225, design, upto=277)
    _, known_later, _ = ys.department_changes(later, dept, 2, 225, design, upto=277)
    assert not np.array_equal(known, profile) and not np.array_equal(known, known_later)
    assert np.array_equal(known_betas[1], ys.fit_calendar(y[2, :277], 277, design))
    # a department with too short a history has neither a calendar change nor a season profile
    short, none, no_betas = ys.department_changes(y[:, :277], dept, 2, 100, design)
    assert (short == 1.0).all() and np.isnan(none).all() and no_betas == [None, None]


def test_residual_memory_tells_last_week_from_last_year(design):
    rng = np.random.default_rng(11)
    noise = np.zeros(N_WEEKS)
    for t in range(1, N_WEEKS):  # deviations that carry over from week to week and are gone after a year
        noise[t] = 0.7 * noise[t - 1] + rng.normal(0, 0.03)
    t = np.arange(N_WEEKS)
    series = np.exp(np.log(1000) + 0.001 * t + 0.10 * _col(design, "sin1") + 0.02 * _col(design, "snap_days") + noise)
    out = ys.residual_memory(series, 277, design)
    assert out["weeks"] == 277 - 2 * ys.HALF and set(out["autocorrelation"]) == {"1", "4", "13", "52"}
    assert 0.3 < out["r2"] < 1.0
    assert out["autocorrelation"]["1"] > 0.4 and abs(out["autocorrelation"]["52"]) < 0.2
    assert out["autocorrelation"]["1"] > out["autocorrelation"]["4"]
    # the regression explains a clean series almost fully, and what it leaves has no memory
    clean = ys.residual_memory(_series(design, noise=0.001), 277, design)
    assert clean["r2"] > 0.97
    # a week without a sale takes no part, and the lags still pair weeks that far apart
    gap = series.copy()
    gap[120] = 0.0
    with_gap = ys.residual_memory(gap, 277, design)
    assert with_gap["weeks"] == out["weeks"] - 1
    assert with_gap["autocorrelation"]["1"] == pytest.approx(out["autocorrelation"]["1"], abs=0.08)
    # nothing after `upto` is read, and too short a history gives nothing
    changed = series.copy()
    changed[230:] *= 2.0
    assert ys.residual_memory(series, 230, design) == ys.residual_memory(changed, 230, design)
    assert ys.residual_memory(series, ys.MIN_WEEKS + 2 * ys.HALF - 1, design) is None
