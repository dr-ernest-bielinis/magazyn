"""The weekly shape of a plan year: last year's weeks moved to the new calendar, averaged with the model.

The model (yearmodel) says how much of every product sells in a year. Its
weekly curve is smooth: a forecast a year ahead cannot know which weeks will
run hot. The weeks of the year just ended show the real rhythm of the store,
but on last year's calendar. This module joins the two, department by
department:

    1. calendar effects   a regression of the department's weekly sales (log,
                          relative to their centred 52-week mean) on the season
                          curve, the number of SNAP days, closed days, one flag
                          per event and the weeks around the major holidays;
                          the event effects are shrunk (ridge)
    2. calendar change    for every week of the plan year, the effect of its
                          own calendar divided by the effect of the calendar of
                          the same week one year earlier: exactly 1 where the
                          two weeks have the same events, SNAP days and opening
                          days
    3. copy of last year  last year's weekly sales of the department times the
                          calendar change, scaled to the model's yearly total
    4. the plan line      the average of the copy and the model's weekly curve
    5. products           every product keeps the model's own weekly curve,
                          multiplied week by week by plan line / model curve of
                          its department, so the products add up to the line

Averaging two forecasts with equal weights is the standard, hard-to-beat way
of combining them; nothing here is tuned on the test folds. Whether the joint
line is better than its parts is measured on those folds (planrun).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import events
from .yearmodel import HORIZON, Drivers

FOURIER = 4  # harmonics of the yearly season curve
LEADS = (-2, -1, 1)  # weeks around a major event with an effect of their own
RIDGE = 3.0  # shrinkage of the event effects
HALF = HORIZON // 2  # half-width of the centred yearly mean
MIN_WEEKS = 78  # usable weeks a department needs before it gets calendar effects of its own
WEIGHT = 0.5  # share of the copy of last year in the plan line


@dataclass
class CalendarDesign:
    D: np.ndarray  # (weeks, k): season curve and calendar columns for every week, past and future
    penalty: np.ndarray  # (k,) 1 for the shrunk columns
    names: list[str]
    calendar: np.ndarray  # (k,) True for the columns that describe the calendar, False for the season curve


def calendar_design(drivers: Drivers) -> CalendarDesign:
    names = drivers.names

    def col(name: str) -> np.ndarray:
        return drivers.X[:, names.index(name)].astype(float)

    doy = col("day_of_year")
    cols, labels, penalty, is_calendar = [], [], [], []

    def add(values, label, shrunk, calendar):
        cols.append(values); labels.append(label); penalty.append(float(shrunk)); is_calendar.append(calendar)

    for k in range(1, FOURIER + 1):
        add(np.sin(2 * np.pi * k * doy / 365.25), f"sin{k}", False, False)
        add(np.cos(2 * np.pi * k * doy / 365.25), f"cos{k}", False, False)
    add(col("snap_days"), "snap_days", False, True)
    add(col("closed_days"), "closed_days", False, True)
    for name in names:
        if name.startswith("ev_"):
            add(col(name), name, True, True)
    for major in events.MAJOR:
        rel = col("rel_" + major)
        for r in LEADS:
            add((rel == r).astype(float), f"{major}{r:+d}", True, True)
    return CalendarDesign(np.column_stack(cols), np.array(penalty), labels, np.array(is_calendar))


def fit_calendar(series: np.ndarray, upto: int, design: CalendarDesign, ridge: float = RIDGE) -> np.ndarray | None:
    """Coefficients (intercept first) from the weeks before `upto`; None when the history is too short.

    The target of week t is log(sales) - log(mean sales of the 52 weeks centred
    on t), so level and trend are out and only season and calendar remain.
    Nothing at or after `upto` is read.
    """
    series = np.asarray(series, dtype=float)[:upto]
    idx = np.arange(HALF, upto - HALF)
    if len(idx) == 0:
        return None
    cs = np.r_[0.0, np.cumsum(series)]
    centred = (cs[idx + HALF] - cs[idx - HALF]) / (2 * HALF)
    ok = (series[idx] > 0) & (centred > 0)
    if ok.sum() < MIN_WEEKS:
        return None
    idx, centred = idx[ok], centred[ok]
    target = np.log(series[idx]) - np.log(centred)
    A = np.column_stack([np.ones(len(idx)), design.D[idx]])
    P = np.diag(np.r_[0.0, design.penalty]) * ridge
    return np.linalg.solve(A.T @ A + P, A.T @ target)


def calendar_effect(beta: np.ndarray, design: CalendarDesign, t: np.ndarray) -> np.ndarray:
    """Log effect of the calendar columns (SNAP days, closed days, events) in the weeks `t`."""
    return design.D[np.asarray(t)][:, design.calendar] @ beta[1:][design.calendar]


def calendar_change(beta: np.ndarray | None, design: CalendarDesign, t_new: np.ndarray, shift: int = HORIZON) -> np.ndarray:
    """Factor per week: effect of its calendar over the effect of the calendar `shift` weeks earlier."""
    t_new = np.asarray(t_new)
    if beta is None:
        return np.ones(len(t_new))
    return np.exp(calendar_effect(beta, design, t_new) - calendar_effect(beta, design, t_new - shift))


def department_changes(y: np.ndarray, dept: np.ndarray, n_dept: int, origin: int, design: CalendarDesign,
                       ridge: float = RIDGE) -> tuple[np.ndarray, list]:
    """Calendar change of the 52 weeks after `origin` for every department, from the weeks before `origin`."""
    t_new = np.arange(origin, origin + HORIZON)
    change = np.ones((n_dept, HORIZON))
    betas = []
    for j in range(n_dept):
        beta = fit_calendar(y[dept == j][:, :origin].sum(axis=0), origin, design, ridge)
        betas.append(beta)
        change[j] = calendar_change(beta, design, t_new)
    return change, betas


def shape_year(model: np.ndarray, last_year: np.ndarray, in_plan: np.ndarray, comparable: np.ndarray,
               dept: np.ndarray, change: np.ndarray, weight: float = WEIGHT) -> tuple[np.ndarray, dict]:
    """Weekly forecasts per product whose department totals follow the plan line.

    model       (n, 52) weekly forecasts of the model; rows outside `in_plan` are ignored
    last_year   (n, 52) sales of the 52 weeks before the plan year
    comparable  products of the plan with a full year of history: only they are copied
    change      (n_dept, 52) calendar change per department

    Returns the shaped forecasts (NaN outside the plan) and, per department,
    the three lines: model, copy, plan.
    """
    n_dept = change.shape[0]
    out = np.full(model.shape, np.nan)
    lines = {"model": np.zeros((n_dept, HORIZON)), "copy": np.zeros((n_dept, HORIZON)), "plan": np.zeros((n_dept, HORIZON))}
    for j in range(n_dept):
        m = in_plan & (dept == j)
        if not m.any():
            continue
        mc, my = m & comparable, m & ~comparable
        g = model[m].sum(axis=0)
        copy = g.copy()
        if mc.any():
            moved = last_year[mc].sum(axis=0) * change[j]
            if moved.sum() > 0:
                copy = moved * (model[mc].sum() / moved.sum()) + model[my].sum(axis=0)
        line = (1 - weight) * g + weight * copy
        factor = np.divide(line, g, out=np.ones(HORIZON), where=g > 0)
        out[m] = model[m] * factor
        lines["model"][j], lines["copy"][j], lines["plan"][j] = g, copy, line
    return out, lines
