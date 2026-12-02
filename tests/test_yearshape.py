"""The weekly shape of a plan year: calendar effects, calendar change, and the reconciliation of products."""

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
    n, H = 6, ys.HORIZON
    rng = np.random.default_rng(2)
    model = rng.uniform(1, 20, size=(n, H))
    last = rng.poisson(8, size=(n, H)).astype(float)
    dept = np.array([0, 0, 0, 1, 1, 2])
    in_plan = np.array([True, True, True, True, False, True])
    comparable = np.array([True, True, False, True, False, False])
    change = np.ones((3, H))
    change[0, 10], change[0, 11] = 0.8, 1.3
    return model, last, in_plan, comparable, dept, change


def test_shape_year_products_add_up_to_the_plan_line():
    model, last, in_plan, comparable, dept, change = _toy()
    out, lines = ys.shape_year(model, last, in_plan, comparable, dept, change)
    assert np.isnan(out[~in_plan]).all() and np.isfinite(out[in_plan]).all()
    for j in range(3):
        m = in_plan & (dept == j)
        assert np.allclose(out[m].sum(axis=0), lines["plan"][j])
        assert np.allclose(lines["plan"][j], 0.5 * (lines["model"][j] + lines["copy"][j]))
        assert np.allclose(lines["model"][j], model[m].sum(axis=0))
        assert lines["copy"][j].sum() == pytest.approx(lines["model"][j].sum())  # the year keeps the model's total
        assert lines["plan"][j].sum() == pytest.approx(model[m].sum())
    # within a week every product of a department is scaled by the same factor
    factor = out[:3] / model[:3]
    assert np.allclose(factor, factor[0])
    # department 0: comparable products 0 and 1 are copied, the young product 2 enters with the model's curve
    moved = last[:2].sum(axis=0) * change[0]
    copy0 = moved * model[:2].sum() / moved.sum() + model[2]
    assert np.allclose(lines["copy"][0], copy0)
    # a department without a comparable product keeps the model
    assert np.allclose(out[5], model[5]) and np.allclose(lines["copy"][2], model[5])


def test_shape_year_weights():
    model, last, in_plan, comparable, dept, change = _toy()
    as_model, _ = ys.shape_year(model, last, in_plan, comparable, dept, change, weight=0.0)
    assert np.allclose(as_model[in_plan], model[in_plan])
    as_copy, lines = ys.shape_year(model, last, in_plan, comparable, dept, change, weight=1.0)
    assert np.allclose(as_copy[:3].sum(axis=0), lines["copy"][0])
    # the calendar change moves the copy and nothing else
    flat, flat_lines = ys.shape_year(model, last, in_plan, comparable, dept, np.ones_like(change), weight=1.0)
    ratio = lines["copy"][1] / flat_lines["copy"][1]
    assert np.allclose(ratio, 1.0)  # department 1 has no calendar change
    assert not np.allclose(lines["copy"][0], flat_lines["copy"][0])


def test_shape_year_by_hand():
    H = ys.HORIZON
    model = np.vstack([np.full(H, 10.0), np.full(H, 30.0)])  # the model: 40 a week, 2080 a year
    last = np.vstack([np.tile([6.0, 14.0], H // 2), np.tile([18.0, 42.0], H // 2)])  # last year: 24 and 56 alternating
    out, lines = ys.shape_year(model, last, np.array([True, True]), np.array([True, True]), np.array([0, 0]), np.ones((1, H)))
    # copy = last year's weeks scaled to 2080 a year: 24 * 2080 / 2080 = 24 and 56; plan line = (40 + 24) / 2, (40 + 56) / 2
    assert np.allclose(lines["copy"][0][:2], [24.0, 56.0]) and np.allclose(lines["plan"][0][:2], [32.0, 48.0])
    assert np.allclose(out[0][:2], [8.0, 12.0]) and np.allclose(out[1][:2], [24.0, 36.0])


def test_department_changes_use_only_the_past(design):
    rng = np.random.default_rng(4)
    base = _series(design, seed=1)
    y = np.vstack([base * s for s in (1.0, 0.5, 2.0)]) * rng.lognormal(0, 0.01, size=(3, N_WEEKS))
    dept = np.array([0, 0, 1])
    change, betas = ys.department_changes(y[:, :277], dept, 2, 225, design)
    later = y[:, :277].copy()
    later[:, 225:] = 1.0
    again, _ = ys.department_changes(later, dept, 2, 225, design)
    assert np.array_equal(change, again)
    assert change.shape == (2, 52) and all(b is not None for b in betas)
